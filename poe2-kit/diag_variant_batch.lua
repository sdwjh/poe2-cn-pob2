local GAME_DIR = (arg and arg[1]) or "."
package.path = table.concat({
	GAME_DIR .. "/?.lua", GAME_DIR .. "/?/init.lua",
	GAME_DIR .. "/lua/?.lua", GAME_DIR .. "/lua/?/init.lua",
	package.path or "",
}, ";")
package.cpath = table.concat({ GAME_DIR .. "/?.dll", package.cpath or "" }, ";")

local _RAW_STDOUT, _RAW_STDERR = io.stdout, io.stderr
local _S, _E = io.stdout, io.stderr
function print(...)
	local t = {}
	for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end
	_RAW_STDERR:write(table.concat(t, "\t"), "\n")
	_RAW_STDERR:flush()
end

dofile("_SimpleGraphic.def.lua")

-- HeadlessWrapper 提供但 _SimpleGraphic.def.lua 没有的
function GetVirtualScreenSize() return 1920, 1080 end

local orig_require = require
function require(name)
	if name == "lcurl.safe" or name == "lcurl" then return nil end
	return orig_require(name)
end

-- _SimpleGraphic.def.lua 的 LoadModule/PLoadModule 是空桩，必须自己实现
local function _pob_loadfile(nm)
	local cands = { nm, nm .. ".lua" }
	for _, c in ipairs(cands) do
		local f = loadfile(c)
		if f then return f end
	end
	return nil, "cannot open " .. tostring(nm)
end
function LoadModule(nm, ...)
	local f, e = _pob_loadfile(nm)
	if f then return f(...) end
	error("LoadModule() error loading '" .. tostring(nm) .. "': " .. tostring(e))
end
function PLoadModule(nm, ...)
	local f, e = _pob_loadfile(nm)
	if f then return PCall(f, ...) end
	error("PLoadModule() error loading '" .. tostring(nm) .. "': " .. tostring(e))
end

__callbackTable__ = __callbackTable__ or {}
function runCallback(name, ...)
	if __callbackTable__[name] then return __callbackTable__[name](...)
	elseif __mainObject__ and __mainObject__[name] then return __mainObject__[name](__mainObject__, ...) end
end

dofile("Launch.lua")
__mainObject__.continuousIntegrationMode = os.getenv("CI")
runCallback("OnInit")
runCallback("OnFrame")
build = __mainObject__.main.modes["BUILD"]

local json = require("dkjson")
local function readAll(path) local f=io.open(path,"rb") if not f then return nil end local t=f:read("*a") f:close() return t end
local chardata = json.decode(readAll((arg and arg[2]) or ""))
local adapter = dofile((arg and arg[4]) or "pob2_adapter.lua")
adapter.apply(build, chardata)
build.importTab:ImportItemsAndSkills(chardata)
build.importTab:ImportPassiveTreeAndJewels(chardata)
for _s, slot in pairs(build.itemsTab.slots or {}) do
	if slot.selItemId and slot.selItemId ~= 0 then local itm = build.itemsTab.items[slot.selItemId]; if itm and itm.armourData then itm:BuildModList() end end
end
adapter.allocTree(build, chardata)
local gd = build.data.gems
local function gname(gem)
	if not gem then return "?" end
	if gem.nameSpec and gem.nameSpec ~= "" then return gem.nameSpec end
	if gem.gemId and gd[gem.gemId] then
		local sk = build.data.skills[gd[gem.gemId].grantedEffectId]
		return (sk and sk.name) or gd[gem.gemId].name
	end
	return "?"
end

-- ★ 批量变体扫描：一个进程内跑完所有变体（原来每个变体起 1~2 个进程 => 23 分钟）
--   ops.json = {"variants":[{"id":"...","ops":[{op,slot,raw,...}]}], "filter":"skill:<名>"}
local opsFile = (arg and arg[5]) or ""
local spec = json.decode(readAll(opsFile)) or { variants = {} }
local _flt = spec.filter or ""
local _fltKind, _fltVal = _flt:match("^([%w_]+):(.*)$")
local _fltSkill, _fltGroup = nil, nil
if _fltKind == "skill" then _fltSkill = _fltVal
elseif _fltKind == "group" then _fltGroup = tonumber(_fltVal) end

-- ★ 状态层：快照/恢复（PoB2 自带 undo 机制）
local BASE_STATE = {
	items = build.itemsTab:CreateUndoState(),
	spec = build.spec:CreateUndoState(),
	skills = build.skillsTab:CreateUndoState(),
}
-- ★ 轻量恢复：PoB2 自带的 undo 状态（物品/天赋/技能组都是深拷贝）
local function restoreLight()
	build.itemsTab:RestoreUndoState(BASE_STATE.items)
	build.spec:RestoreUndoState(BASE_STATE.spec)
	build.skillsTab:RestoreUndoState(BASE_STATE.skills)
	build.buildFlag = true
end

-- ★ 彻底恢复：重新导入基线（ProcessSocketGroup 的副作用不在 undo 覆盖范围内）
local function restoreFull()
	build.importTab:ImportItemsAndSkills(chardata)
	build.importTab:ImportPassiveTreeAndJewels(chardata)
	adapter.allocTree(build, chardata)
	build.buildFlag = true
end
local function applyOp(op)
	if not op then return false, "no op" end
	if op.op == "equip" then
		local item = nil
		if op.unique and op.unique ~= "" then
			local uniqDB = main.uniqueDB and main.uniqueDB.list or {}
			item = uniqDB[op.unique]
		elseif op.raw and op.raw ~= "" then
			item = new("Item"):Item(op.raw)
		end
		if not item then return false, "equip 缺物品" end
		build.itemsTab:AddItem(item, true)
		local setId = build.itemsTab.activeItemSet.id
		if op.slot and build.itemsTab.slots[op.slot] then
			build.itemsTab.slots[op.slot]:SetSelItemId(item.id)
			build.itemsTab.itemSets[setId][op.slot].selItemId = item.id
			build.itemsTab:PopulateSlots()
		else
			build.itemsTab:EquipItemInSet(item, setId)
		end
		build.buildFlag = true
		return true, "equipped " .. tostring(op.slot or "")
	end
	if op.op == "unequip" then
		local slotName = op.slot
		local slot = build.itemsTab.slots[slotName]
		if not slot then return false, "没有槽位 " .. tostring(slotName) end
		local _set = build.itemsTab.itemSets[build.itemsTab.activeItemSet.id]
		if _set and _set[slotName] then _set[slotName].selItemId = 0 end
		if slot.selItemId and slot.selItemId ~= 0 then slot.selItemId = 0 end
		build.itemsTab:PopulateSlots()
		build.buildFlag = true
		return true, "unequipped " .. tostring(slotName)
	end
	return false, "批量扫描只支持 equip/unequip（其它 kind 走原路径）"
end

-- ★ 扫描一组（逐武器组）
local function scanGroups(rows)
	for gi = 1, #(build.skillsTab.socketGroupList or {}) do
		local g = build.skillsTab.socketGroupList[gi]
		if not g then goto continueGroup end   -- ★ 变体导入后组数可能变化 -> 越界保护
		local nm = gname(g.gemList and g.gemList[1])
		if _fltSkill and nm ~= _fltSkill then goto continueGroup end
		if _fltGroup and gi ~= _fltGroup then goto continueGroup end
		for _, useSet2 in ipairs({false, true}) do
			build.itemsTab.activeItemSet.useSecondWeaponSet = useSet2
			build.mainSocketGroup = gi
			build.buildFlag = true; runCallback("OnFrame")
			build.calcsTab:BuildOutput()
			local env = build.calcsTab.mainEnv
			local mo = build.calcsTab.mainOutput or env.player.output or {}
			rows[#rows+1] = { gi = gi, skill = nm, useSet2 = useSet2, ws = env.weaponSet,
				dps = mo.TotalDPS or 0, hit = mo.AverageDamage or 0, spd = mo.Speed or 0, crit = mo.CritChance or 0 }
		end
		::continueGroup::
	end
end

local out = { variants = {} }
-- 基线（先扫一次，作为对比基准）
local baseRows = {}
scanGroups(baseRows)
out.base = { rows = baseRows }

for _, v in ipairs(spec.variants or {}) do
	local vrows = {}
	local ok = true
	local msg = ""
	if v.char then
		-- ★ 用**变体自己的 char_data** 重新导入（与原路径完全同一条转换链）
		--   => 数值与「改 char_data 再重跑」完全一致（范围值/确定值都不差）
		local vc = json.decode(readAll(v.char))
		if not vc then
			out.variants[#out.variants+1] = { id = v.id, ok = false, message = "读不到变体 char_data", rows = {} }
			goto nextVariant
		end
		adapter.apply(build, vc)
		build.importTab:ImportItemsAndSkills(vc)
		build.importTab:ImportPassiveTreeAndJewels(vc)
		adapter.allocTree(build, vc)
		for _s, slot in pairs(build.itemsTab.slots or {}) do
			if slot.selItemId and slot.selItemId ~= 0 then
				local itm = build.itemsTab.items[slot.selItemId]
				if itm and itm.armourData then itm:BuildModList() end
			end
		end
		build.buildFlag = true
	else
		for _i, _op in ipairs(v.ops or {}) do
			local _ok, _m = applyOp(_op)
			if not _ok then ok = false msg = _m break end
		end
	end
	if ok then scanGroups(vrows) end
	out.variants[#out.variants+1] = { id = v.id, ok = ok, message = msg, rows = vrows }
	::nextVariant::
end

io.stdout:write(json.encode(out), "\n") io.stdout:flush()
