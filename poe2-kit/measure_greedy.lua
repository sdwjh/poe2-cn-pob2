-- ★ 实测驱动的贪心帕累托：每一件都**实测**决定要不要加。
--
-- 为什么不能按单件收益加总（实测结论，20 个组合）：
--   组合实测 - 理论加总 的差值在 -147400 ~ +146188 之间（基线 DPS 227890）
--   20% 的组合实测低于加总 —— 互相抵消。
--   所以「加多少」只能靠实测。
--
-- 流程：
--   1) 单替换实测（override，快，~8ms/次）-> 按 ΔDPS 排序，取前 N 个候选
--   2) 贪心：从空组合开始，每轮把当前组合 + 每个候选都**真的装上去实测**，
--      选实测收益最大的那个加入；若没有提升就停。
--   3) 每一步的组合与收益都记录（可复现）。
--
-- 机制：PoB2 自己的 itemSet（整套装备）—— CopyItemSet + SetActiveItemSet。
--   CalcOverride 只有一个 repSlotName，撑不起多部位同时生效。
--
-- 用法: python run_lua.py <engine> measure_greedy.lua <char_data.json> <main_group> <adapter> <plan.json>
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
local out = { chain = {}, singles = {}, errors = {} }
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

local uniqDB = main.uniqueDB and main.uniqueDB.list or {}
local plan = json.decode(readAll((arg and arg[5]) or "")) or { cands = {}, slots = {} }
local candLimit = tonumber(plan.candLimit) or 12

-- ---------- 1) 单替换实测（override）----------
local _ws = build.calcsTab.mainEnv and build.calcsTab.mainEnv.weaponSet
	or (build.itemsTab.activeItemSet.weaponSet or (build.itemsTab.activeItemSet.useSecondWeaponSet and 2 or 1))
local function slotUsable(slotName, item)
	local s = build.itemsTab.slots[slotName]
	if not s then return false end
	if s.inactive then return false end
	if s.shown and not s.shown() then return false end
	if s.weaponSet and s.weaponSet ~= _ws then return false end
	local ok = pcall(build.itemsTab.IsItemValidForSlot, build.itemsTab, item, slotName)
	if not ok then return false end
	return build.itemsTab:IsItemValidForSlot(item, slotName)
end
local singles = {}
for _, c in ipairs(plan.cands or {}) do
	local src = uniqDB[c.en .. ", " .. (c.base or "")]
	if not src then
		for k, v in pairs(uniqDB) do
			if k:sub(1, #c.en) == c.en and k:sub(#c.en + 1, #c.en + 2) == ", " then src = v; break end
		end
	end
	if not src then goto nextCand end
	for _, slotName in ipairs(plan.slots or {}) do
		if not slotUsable(slotName, src) then goto nextSlot end
		local ok, o = pcall(calcFunc, { repSlotName = slotName, repItem = src,
			mainSocketGroup = build.mainSocketGroup }, true)
		if ok and o then
			local d = rd(o, "TotalDPS") - (base.TotalDPS or 0)
			if d > 0 then
				singles[#singles+1] = { cn = c.cn, en = c.en, base = c.base, slot = slotName,
					dTotalDPS = d, dTotalEHP = rd(o, "TotalEHP") - (base.TotalEHP or 0) }
			end
		end
		::nextSlot::
	end
	::nextCand::
end
table.sort(singles, function(a, b) return (a.dTotalDPS or 0) > (b.dTotalDPS or 0) end)
-- 每槽位只留最好的一个
local seenSlot = {}
local picked = {}
for _, s in ipairs(singles) do
	if not seenSlot[s.slot] then
		seenSlot[s.slot] = true
		picked[#picked+1] = s
	end
end
out.singles = picked
out.singleCount = #picked

-- ---------- 2) 贪心（每一步都实测）----------
local baseSetId = build.itemsTab.activeItemSetId or 1
local function baselineSlots()
	local m = {}
	for slotName, slot in pairs(build.itemsTab.slots or {}) do m[slotName] = slot.selItemId end
	return m
end
local baseSlots = baselineSlots()
local added = {}
local function resetToBase()
	build.itemsTab:SetActiveItemSet(baseSetId)
	for slotName, id in pairs(baseSlots) do
		local s = build.itemsTab.slots[slotName]
		if s then s.selItemId = id end
	end
	for _, a in ipairs(added) do
		pcall(function() build.itemsTab:DeleteItem(a.item) end)
		a.item.id = a.origId
	end
	added = {}
end
local function measureSet(items)
	-- items: {{cn,en,base,slot}}
	resetToBase()
	local comboSet = build.itemsTab:CopyItemSet(baseSetId, "Combo")
	for _, it in ipairs(items) do
		local src = uniqDB[it.en .. ", " .. (it.base or "")]
		if not src then
			for k, v in pairs(uniqDB) do
				if k:sub(1, #it.en) == it.en and k:sub(#it.en + 1, #it.en + 2) == ", " then src = v; break end
			end
		end
		if not src then return nil end
		local _origId = src.id
		build.itemsTab:AddItem(src, true)
		added[#added+1] = { item = src, origId = _origId }
		local sl = build.itemsTab.slots[it.slot]
		if not sl then return nil end
		-- itemSet 里可能没有这个槽位的条目（没装备过的槽位）-> 补上
		if not comboSet[it.slot] then
			comboSet[it.slot] = { selItemId = 0, active = true, note = "" }
		end
		comboSet[it.slot].selItemId = src.id
	end
	build.itemsTab:SetActiveItemSet(comboSet.id)
	build.buildFlag = true
	runCallback("OnFrame")
	build.calcsTab:BuildOutput()
	local ov = build.calcsTab.mainEnv and build.calcsTab.mainEnv.player and build.calcsTab.mainEnv.player.output or {}
	local r = {}
	for _, s in ipairs(TARGETS) do r[s] = rd(ov, s) end
	r.mainSkill = build.calcsTab.mainEnv and build.calcsTab.mainEnv.player
		and build.calcsTab.mainEnv.player.mainSkill and build.calcsTab.mainEnv.player.mainSkill.name or nil
	return r
end

local GOAL = plan.goal or "dps"     -- dps | ehp | balanced
-- 双约束的目标函数（仍是**实测值**的排序，不加总）：
--   dps      : 最大化 ΔDPS（生存不管）
--   ehp      : 在 ΔDPS >= 0 的前提下最大化 ΔEHP（"不掉伤害换生存"）
--   balanced : 最大化 ΔDPS + ΔEHP 的规范化和
local function score(d, de)
	if GOAL == "ehp" then
		if d < -0.01 then return -1e18 end          -- 掉伤害的组合直接排除
		return de
	elseif GOAL == "balanced" then
		return d / math.max(1, (base.TotalDPS or 1)) * 1000 + de / math.max(1, (base.TotalEHP or 1)) * 1000
	end
	return d
end
out.goal = GOAL
local cur = { items = {} }
local curDPS = base.TotalDPS or 0
local curEHP = base.TotalEHP or 0
out.chain[#out.chain+1] = { step = 0, items = {}, dTotalDPS = 0, dTotalEHP = 0,
	dCombinedDPS = 0 }
local usedSlots = {}
local t0 = os.clock()
for _round = 1, candLimit do
	local best = nil
	for _, c in ipairs(picked) do
		if not usedSlots[c.slot] then
			local _set = {}
			for _, x in ipairs(cur.items) do _set[#_set+1] = x end
			_set[#_set+1] = c
			local r = measureSet(_set)
			if r then
				local d = (r.TotalDPS or 0) - (base.TotalDPS or 0)
				local de = (r.TotalEHP or 0) - (base.TotalEHP or 0)
				local _sc = score(d, de)
				if not best or _sc > best.score then
					best = { score = _sc, item = c, dTotalDPS = d, dTotalEHP = de,
						dCombinedDPS = (r.CombinedDPS or 0) - (base.CombinedDPS or 0),
						mainSkillChanged = (r.mainSkill ~= out.baseMainSkill) }
				end
			end
		end
	end
	if not best then break end
	local _curScore = score(curDPS - (base.TotalDPS or 0), curEHP - (base.TotalEHP or 0))
	if best.score <= _curScore + 0.01 then break end   -- 没有提升 -> 停
	cur.items[#cur.items+1] = best.item
	usedSlots[best.item.slot] = true
	curDPS = base.TotalDPS + best.dTotalDPS
	curEHP = base.TotalEHP + best.dTotalEHP
	out.chain[#out.chain+1] = { step = #out.chain, items = {}, dTotalDPS = best.dTotalDPS,
		dTotalEHP = best.dTotalEHP, dCombinedDPS = best.dCombinedDPS,
		added = best.item.cn .. " (" .. best.item.slot .. ")",
		mainSkillChanged = best.mainSkillChanged }
end
-- 恢复
resetToBase()
build.buildFlag = true; runCallback("OnFrame"); build.calcsTab:BuildOutput()
local rb = build.calcsTab.mainEnv and build.calcsTab.mainEnv.player and build.calcsTab.mainEnv.player.output or {}
out.restored = {}
for _, s in ipairs(TARGETS) do
	out.restored[s] = { before = base[s], after = rd(rb, s),
		delta = rd(rb, s) and base[s] and (rd(rb, s) - base[s]) or nil }
end
out.elapsedMs = math.floor((os.clock() - t0) * 1000)
out.steps = #out.chain - 1
out.ok = #out.errors == 0
_RAW_STDOUT:write(json.encode(out) .. "\n"); _RAW_STDOUT:flush()
