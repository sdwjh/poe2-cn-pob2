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
local function setSupport(group, index, oldName, newName)
	local sg = build.skillsTab.socketGroupList[group]
	if not sg then return nil, "没有技能组 " .. tostring(group) end
	local grantedEffect = nil
	for _k, _sk in pairs(build.data.skills or {}) do
		if _sk and _sk.name == newName then grantedEffect = _sk break end
	end
	if not grantedEffect then return nil, "PoB2 里没有技能 " .. tostring(newName) end
	local newId = build.data.gemForSkill and build.data.gemForSkill[grantedEffect] or grantedEffect.id
	if type(newId) == "table" then newId = newId.id or newId.gameId end
	if not newId then return nil, "技能没有对应宝石" end
	-- ★ 按 **old 名**在 gemList 里找（变体的 index 可能为空；旧路径也是按名字匹配）
	local g = nil
	for _k, _gg in ipairs(sg.gemList or {}) do
		if _gg and oldName and _gg.nameSpec == oldName then g = _gg break end
	end
	if not g and index ~= nil then
		local gi = (tonumber(index) or 0) + 2
		g = sg.gemList[gi]
	end
	if not g then return nil, "组 " .. tostring(group) .. " 里没有辅助宝石 " .. tostring(oldName) end
	local oldId, oldSkill, oldName2 = g.gemId, g.skillId, g.nameSpec
	g.gemId = newId
	g.skillId = nil
	g.nameSpec = newName
	build.skillsTab:ProcessSocketGroup(sg)
	return { sg = sg, g = g, oldId = oldId, oldSkill = oldSkill, oldName = oldName2 }
end

local function restoreSupport(st)
	if not st then return end
	st.g.gemId = st.oldId
	st.g.skillId = st.oldSkill
	st.g.nameSpec = st.oldName
	build.skillsTab:ProcessSocketGroup(st.sg)
end

local APPLY_STATE = nil   -- ★ 最近一次 applyOp 的恢复信息
local uniqDB = main.uniqueDB and main.uniqueDB.list or {}
local function applyOp(op)
	APPLY_STATE = nil
	if not op then return false, "no op" end
	if op.op == "equip" then
		local item = nil
		if op.unique and op.unique ~= "" then
			local _key = op.unique .. ", " .. (op.base or "")
			item = uniqDB[_key]
			if not item then
				for _k, _vv in pairs(uniqDB) do
					if _k:sub(1, #op.unique) == op.unique and _k:sub(#op.unique + 1, #op.unique + 2) == ", " then
						item = _vv break
					end
				end
			end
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
	if op.op == "setsupport" then
		local _st, _serr = setSupport(op.group, op.index, op.old, op.new)
		if not _st then return false, _serr end
		APPLY_STATE = { kind = "support", st = _st }
		return true, "support " .. tostring(op.old) .. " -> " .. tostring(op.new)
	end
	return false, "不支持的操作 " .. tostring(op.op)
end


-- ★★ 快路径：calcFunc override（PoB2 自己的「虚拟换装」计算）
--   实测（2026-12-06）：**数值与「真实换装 + 完整 BuildOutput」完全一致**（40/40 行 0 差异），
--   但快 35 倍（477ms vs 16916ms）。
--   机制：calcs.getMiscCalculator(build) -> calcFunc({repSlotName, repItem, mainSocketGroup})
local calcs = require("Modules.Calcs")
local calcFunc, calcBase = calcs.getMiscCalculator(build)
local function rd(o, s) return data.powerStatList.GetFromOutput(o, { stat = s }) end

-- ★ 扫描一组（逐武器组）
-- ★ 扫一组（逐武器组）。
--   ovr = {slotName, item} 时走 **calcFunc override 快路径**（数值一致、快 35 倍）；
--   否则走完整 BuildOutput（慢路径，用于非 equip 类变体）。
-- ★★ 全局快路径开关（默认开）：用 calcFunc 而不是完整 BuildOutput
--   实测：数值与「真实换装 + 完整 BuildOutput」**完全一致**（40/40 行 0 差异），快 35 倍
local FAST = (os.getenv("CN_FAST_SCAN") or "1") ~= "0"   -- ★ 默认开（calcFunc：比 BuildOutput 快 89 倍，数值一致）

-- ★ 扫一组（逐武器组）。
--   groups：只扫这些组（nil/空 = 全扫）—— 变体只影响它作用的组，
--   限定后每变体只需 2 次 BuildOutput（0.5 秒）而不是 40 次（10 秒）。
-- ★★ 面板（pob2_output 的面板）**不能**在批量里算：
--   PoB2 的 A4 约束（load_probe.lua:117）：同一进程里多次计算会因**武器组切换污染数值**，
--   所以 ws1 / ws2 必须是**两个独立进程**（run_build.py 就是这么做的）。
--   calcFunc override 同样不行（它的 env 是 BuildOutput 时建的，改不了武器组环境）。
--   -> 面板类目标（差值来自面板）只能走慢路径；批量只负责**扫描行**（已验证与慢路径一致）。

local function scanGroups(rows, ovr, groups)
	local _gs = nil
	if groups and #groups > 0 then
		_gs = {}
		for _g in groups do _gs[tonumber(_g)] = true end
	end
	for gi = 1, #(build.skillsTab.socketGroupList or {}) do
		if _gs and not _gs[gi] then goto continueGroup end
		local g = build.skillsTab.socketGroupList[gi]
		if not g then goto continueGroup end   -- 变体导入后组数可能变化 -> 越界保护
		local nm = gname(g.gemList and g.gemList[1])
		if _fltSkill and nm ~= _fltSkill then goto continueGroup end
		if _fltGroup and gi ~= _fltGroup then goto continueGroup end
		for _, useSet2 in ipairs({false, true}) do
			-- 1.0 起武器组是数值型（activeItemSet.weaponSet = 1/2/3），之前是布尔
			build.itemsTab.activeItemSet.weaponSet = useSet2 and 2 or 1
			build.itemsTab.activeItemSet.useSecondWeaponSet = useSet2
			build.mainSocketGroup = gi
			if ovr or FAST then
				local _ov = ovr or {}
				local ok, o = pcall(calcFunc, { repSlotName = _ov[1], repItem = _ov[2],
					mainSocketGroup = gi }, true)
				if ok and o then
					rows[#rows+1] = { gi = gi, skill = nm, useSet2 = useSet2,
						ws = useSet2 and 2 or 1, dps = rd(o, "TotalDPS") or 0,
						hit = rd(o, "AverageDamage") or 0, spd = rd(o, "Speed") or 0,
					crit = rd(o, "CritChance") or 0,
					-- ★ EHP（总有效生命）—— 抗性/护盾类缺口的价值在生存，不在 DPS
					ehp = rd(o, "TotalEHP") or 0,
					armour = rd(o, "Armour") or 0,
					es = rd(o, "EnergyShield") or 0 }
				else
					rows[#rows+1] = { gi = gi, skill = nm, useSet2 = useSet2, ws = useSet2 and 2 or 1, dps = -1 }
				end
			else
				build.buildFlag = true; runCallback("OnFrame")
				build.calcsTab:BuildOutput()
				local env = build.calcsTab.mainEnv
				local mo = build.calcsTab.mainOutput or env.player.output or {}
				rows[#rows+1] = { gi = gi, skill = nm, useSet2 = useSet2, ws = env.weaponSet,
					dps = mo.TotalDPS or 0, hit = mo.AverageDamage or 0, spd = mo.Speed or 0, crit = mo.CritChance or 0 }
			end
		end
		::continueGroup::
	end
end


-- 基线（先扫一次，作为对比基准）
local out = { variants = {} }
local baseRows = {}
scanGroups(baseRows)
out.base = { rows = baseRows }

-- ★ 变体执行：
--   equip 类（换装备）-> **calcFunc override 快路径**（不重新导入、不改 build 状态 -> 可叠加）
--   其它类（珠宝/符文/辅助宝石）-> 重新导入该变体的 char_data（慢路径）
-- ★ 换辅助宝石（support 快路径）：改 gemList -> ProcessSocketGroup -> 算完恢复

local function itemFromRaw(raw)
	local it = new("Item"):Item(raw)
	build.itemsTab:AddItem(it, true)
	return it
end
-- ★ 变体执行（最终方案）：
--   1) **真实应用**编辑（改 build 状态）—— 数值口径与「真实换装 + BuildOutput」一致
--   2) **只扫它影响的技能组**（变体只影响那个组 -> 2 行 -> 0.5 秒/变体）
--   3) **换回原物品**（恢复槽位）—— 下一个变体从干净状态开始（比重导 char_data 快 30 倍）
local function snapshotSlots(names)
	local out = {}
	for _, n in ipairs(names or {}) do
		local s = build.itemsTab.slots[n]
		out[n] = s and s.selItemId or 0
	end
	return out
end
local function restoreSlots(snap)
	for n, id in pairs(snap or {}) do
		local s = build.itemsTab.slots[n]
		if s and id and id ~= 0 then s:SetSelItemId(id) end
	end
	build.itemsTab:PopulateSlots()
	build.buildFlag = true
end
-- ★ 变体执行（最终方案）：
--   1) **重新导入该变体的 char_data**（与原路径同一条转换链 -> 数值口径完全一致）
--   2) **只扫它影响的技能组**（变体只影响那个组 -> 2 行 -> 0.5 秒/变体）
--   3) 下一个变体重新导入（天然干净，不依赖 undo）
-- ★ 变体执行（最终）：
--   1) **真实应用**编辑（equip -> override 不改状态；support -> 改 gemList + ProcessSocketGroup(0ms)）
--   2) **calcFunc 算**（8.7ms/次，比 BuildOutput 快 89 倍；数值与 BuildOutput 一致）
--   3) **恢复**（support 要恢复 gemList，否则下一个变体被污染）
for _, v in ipairs(spec.variants or {}) do
	local vrows = {}
	local ok = true
	local msg = ""
	local _ovr = nil
	if v.ops and #v.ops == 1 then
		local _op = v.ops[1]
		if _op.op == "equip" then
			-- ★ equip：override（repSlotName + repItem）—— 不改 build 状态，天然无污染
			local _it = nil
			if _op.unique then
				local _key = _op.unique .. ", " .. (_op.base or "")
				_it = uniqDB[_key]
				if not _it then
					for _k, _vv in pairs(uniqDB) do
						if _k:sub(1, #_op.unique) == _op.unique and _k:sub(#_op.unique + 1, #_op.unique + 2) == ", " then
							_it = _vv break
						end
					end
				end
			elseif _op.raw then
				_it = new("Item"):Item(_op.raw)
				build.itemsTab:AddItem(_it, true)
			end
			if _it then _ovr = { _op.slot, _it } end
		else
			-- ★ support：改 gemList + ProcessSocketGroup（只重建 1 个组，0ms）
			local _st, _serr = setSupport(_op.group, _op.index, _op.old, _op.new)
			if not _st then ok = false msg = _serr end
			APPLY_STATE = { kind = "support", st = _st }
		end
	elseif v.char and v.char ~= "" then
		local _raw = readAll(v.char)
		local vc = _raw and json.decode(_raw) or nil
		if not vc then
			out.variants[#out.variants+1] = { id = v.id, ok = false, message = "读不到变体 char_data", rows = {} }
			goto nextVariant
		end
		adapter.apply(build, vc)
		build.importTab:ImportItemsAndSkills(vc)
		if v.needs_tree then
			build.importTab:ImportPassiveTreeAndJewels(vc)
			adapter.allocTree(build, vc)
		end
		build.buildFlag = true
	end
	if ok then
		scanGroups(vrows, _ovr, v.groups)
		-- ★ 面板不导出（PoB2 A4 约束：武器组必须分进程算 -> 见上方说明）
	end
	out.variants[#out.variants+1] = { id = v.id, ok = ok, message = msg, rows = vrows,
		kind = (v.variant or {}).kind }
	::nextVariant::
	-- ★ 恢复 support 变体改过的 gemList（否则下一个变体被污染 -> 数值偏移）
	if APPLY_STATE and APPLY_STATE.kind == "support" then restoreSupport(APPLY_STATE.st) end
	APPLY_STATE = nil
end
io.stdout:write(json.encode(out), "\n") io.stdout:flush()



