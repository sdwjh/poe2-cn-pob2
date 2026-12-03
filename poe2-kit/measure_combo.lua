-- ★ 组合实测：同时换多个部位，实测组合收益（PoB2 原生）。
--
-- ★ 为什么不能只用 override：CalcOverride 只有一个 repSlotName（单槽位），
--   而"一次换几个部位"需要多槽位同时生效。
--   PoB2 自己的原生机制是 **itemSet（整套装备）**：
--     ItemsTab:CopyItemSet(sourceId, name)  复制当前这套
--     ItemsTab:SetActiveItemSet(id)        切换到那一套（每个槽位换过去）
--     -> 组合 = 一套新装备 -> BuildOutput -> 读 -> 切回
--
-- 全部由 PoB2 算：我们只做「把东西装上去 / 切回来」的状态操作。
--
-- 用法: python run_lua.py <engine> measure_combo.lua <char_data.json> <main_group> <adapter> <plan.json>
local GAME_DIR = (arg and arg[1]) or "."
package.path = table.concat({
	GAME_DIR .. "/?.lua", GAME_DIR .. "/?/init.lua",
	GAME_DIR .. "/lua/?.lua", GAME_DIR .. "/lua/?/init.lua",
	package.path or "",
}, ";")
package.cpath = table.concat({ GAME_DIR .. "/?.dll", package.cpath or "" }, ";")
local _RAW_STDOUT, _RAW_STDERR = io.stdout, io.stderr
function print(...)
	local t = {}
	for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end
	_RAW_STDERR:write(table.concat(t, "\t"), "\n"); _RAW_STDERR:flush()
end
dofile("_SimpleGraphic.def.lua")
function GetVirtualScreenSize() return 1920, 1080 end
local orig_require = require
function require(name) if name == "lcurl.safe" or name == "lcurl" then return nil end return orig_require(name) end
local function readAll(path) local f = io.open(path, "rb"); if not f then return nil end local t = f:read("*a"); f:close(); return t end
__callbackTable__ = __callbackTable__ or {}
function runCallback(name, ...) if __callbackTable__[name] then return __callbackTable__[name](...) end if __mainObject__ and __mainObject__[name] then return __mainObject__[name](__mainObject__, ...) end end
dofile("Launch.lua")
__mainObject__.continuousIntegrationMode = os.getenv("CI")
runCallback("OnInit"); runCallback("OnFrame")
build = __mainObject__.main.modes["BUILD"]
local json = require("dkjson")
local out = { combos = {}, errors = {} }
local chardata = json.decode(readAll((arg and arg[2]) or ""))
local adapter = dofile((arg and arg[4]) or "pob2_adapter.lua")
adapter.apply(build, chardata)
build.importTab:ImportItemsAndSkills(chardata)
build.importTab:ImportPassiveTreeAndJewels(chardata)
build.mainSocketGroup = tonumber((arg and arg[3]) or "") or 1
adapter.allocTree(build, chardata)
adapter.patchSkillOverrideAttrs(build, chardata)
build.buildFlag = true; runCallback("OnFrame")
build.calcsTab:BuildOutput()
local calcs = require("Modules.Calcs")
local calcFunc, calcBase = calcs.getMiscCalculator(build)
local function rd(o, s) return data.powerStatList.GetFromOutput(o, { stat = s }) end

local TARGETS = { "CombinedDPS", "TotalDPS", "TotalEHP" }
local base = {}
for _, s in ipairs(TARGETS) do base[s] = rd(calcBase, s) end
out.base = base
out.baseMainSkill = build.calcsTab.mainEnv and build.calcsTab.mainEnv.player
	and build.calcsTab.mainEnv.player.mainSkill and build.calcsTab.mainEnv.player.mainSkill.name or nil

-- PoB2 自己的 itemSet 机制
local baseSetId = build.itemsTab.activeItemSetId or 1
local comboSet = build.itemsTab:CopyItemSet(baseSetId, "Combo")
out.comboSetId = comboSet.id

local uniqDB = main.uniqueDB and main.uniqueDB.list or {}
local plan = json.decode(readAll((arg and arg[5]) or "")) or { combos = {} }

-- 记录基线槽位映射（用于每次组合后复位）
local function baselineSlots()
	local m = {}
	for slotName, slot in pairs(build.itemsTab.slots or {}) do
		m[slotName] = slot.selItemId
	end
	return m
end
local baseSlots = baselineSlots()

local added = {}   -- 本次新增的物品（测完删除）

local function readBuild()
	build.buildFlag = true
	runCallback("OnFrame")
	build.calcsTab:BuildOutput()
	local outv = build.calcsTab.mainEnv and build.calcsTab.mainEnv.player and build.calcsTab.mainEnv.player.output or {}
	local r = {}
	for _, s in ipairs(TARGETS) do r[s] = rd(outv, s) end
	r.mainSkill = build.calcsTab.mainEnv and build.calcsTab.mainEnv.player
		and build.calcsTab.mainEnv.player.mainSkill and build.calcsTab.mainEnv.player.mainSkill.name or nil
	return r
end

local t0 = os.clock()
local nCombo = 0
for _, cb in ipairs(plan.combos or {}) do
	-- 复位到基线套装
	build.itemsTab:SetActiveItemSet(baseSetId)
	for slotName, id in pairs(baseSlots) do
		local s = build.itemsTab.slots[slotName]
		if s then s.selItemId = id end
	end
	comboSet = build.itemsTab:CopyItemSet(baseSetId, "Combo")
	-- 装上组合里的每一件
	local rec = { items = {} }
	-- 理论加总（单件之和）由 Python 侧算好后传进来，便于对比实测
	rec.sumSingle = cb.sumSingle
	rec.sumSingleEHP = cb.sumSingleEHP
	local bad = false
	for _, it in ipairs(cb.items or {}) do
		local src = uniqDB[it.en .. ", " .. (it.base or "")]
		if not src then
			for k, v in pairs(uniqDB) do
				if k:sub(1, #it.en) == it.en and k:sub(#it.en + 1, #it.en + 2) == ", " then src = v; break end
			end
		end
		if not src then bad = true; break end
		-- ★ 不能 copyTable(item)（Item 有循环引用 -> 深拷贝栈溢出）；
		--   直接用 uniqueDB 里的对象，测完 DeleteItem 并把 id 还原为 nil
		--   （否则下次 AddItem 会复用已被删除的 id）。
		local _origId = src.id
		build.itemsTab:AddItem(src, true)
		added[#added+1] = { item = src, origId = _origId }
		local sl = build.itemsTab.slots[it.slot]
		if not sl then bad = true; break end
		-- itemSet 里可能没有这个槽位的条目（没装备过的槽位）-> 补上
		if not comboSet[it.slot] then
			comboSet[it.slot] = { selItemId = 0, active = true, note = "" }
		end
		comboSet[it.slot].selItemId = src.id
		rec.items[#rec.items+1] = { cn = it.cn, en = it.en, slot = it.slot, id = src.id }
	end
	if bad then
		out.errors[#out.errors+1] = "组合里有物品没找到"
		goto nextCombo
	end
	-- 切到组合套装并重算（PoB2 自己算）
	build.itemsTab:SetActiveItemSet(comboSet.id)
	local r = readBuild()
	rec.TotalDPS = r.TotalDPS
	rec.CombinedDPS = r.CombinedDPS
	rec.TotalEHP = r.TotalEHP
	rec.mainSkill = r.mainSkill
	rec.mainSkillChanged = (r.mainSkill ~= out.baseMainSkill)
	if base.TotalDPS then rec.dTotalDPS = r.TotalDPS - base.TotalDPS end
	if base.CombinedDPS then rec.dCombinedDPS = r.CombinedDPS - base.CombinedDPS end
	if base.TotalEHP then rec.dTotalEHP = r.TotalEHP - base.TotalEHP end
	out.combos[#out.combos+1] = rec
	nCombo = nCombo + 1
	::nextCombo::
end

-- 恢复：切回基线套装，删掉新增物品
build.itemsTab:SetActiveItemSet(baseSetId)
for slotName, id in pairs(baseSlots) do
	local s = build.itemsTab.slots[slotName]
	if s then s.selItemId = id end
end
for _, a in ipairs(added) do
	pcall(function() build.itemsTab:DeleteItem(a.item) end)
	a.item.id = a.origId   -- 还原（uniqueDB 里的对象本来没有 id）
end
build.itemsTab:SetActiveItemSet(baseSetId)

-- 恢复后的基线复核（必须与最初一致）
local rb = readBuild()
out.restored = {}
for _, s in ipairs(TARGETS) do
	out.restored[s] = { before = base[s], after = rb[s], delta = rb[s] and base[s] and (rb[s] - base[s]) or nil }
end

out.comboCount = nCombo
out.elapsedMs = math.floor((os.clock() - t0) * 1000)
out.ok = #out.errors == 0
_RAW_STDOUT:write(json.encode(out) .. "\n"); _RAW_STDOUT:flush()
