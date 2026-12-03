-- ★ 收益测量器（正式版）：同一进程内换装备/珠宝 -> 立即测出收益。
--
-- 原理（全部用 PoB2 原生机制，不自造）：
--   Modules/Calcs.lua:92  calcs.getMiscCalculator(build) -> calcFunc(override), calcBase
--   override.repSlotName / override.repItem -> 换槽位重算（PoB2 自己的 ItemDB 也这么干：
--     Classes/ItemDBControl.lua:259）
--   data.powerStatList.GetFromOutput(output, {stat=...}) -> 读任意官方指标（87 个）
--   ItemsTab:IsItemValidForSlot(item, slotName) -> 槽位合法性（不猜）
--
-- 用法: python run_lua.py <engine> measure_value.lua <char_data.json> <main_group> <adapter> <plan.json>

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
function require(name)
	if name == "lcurl.safe" or name == "lcurl" then return nil end
	return orig_require(name)
end
local function readAll(path)
	local f = io.open(path, "rb"); if not f then return nil end
	local t = f:read("*a"); f:close(); return t
end
__callbackTable__ = __callbackTable__ or {}
function runCallback(name, ...)
	if __callbackTable__[name] then return __callbackTable__[name](...) end
	if __mainObject__ and __mainObject__[name] then return __mainObject__[name](__mainObject__, ...) end
end
dofile("Launch.lua")
__mainObject__.continuousIntegrationMode = os.getenv("CI")
runCallback("OnInit"); runCallback("OnFrame")
build = __mainObject__.main.modes["BUILD"]
local json = require("dkjson")
local out = { results = {}, errors = {} }
local chardata = json.decode(readAll((arg and arg[2]) or ""))
local adapter = dofile((arg and arg[4]) or "pob2_adapter.lua")
adapter.apply(build, chardata)
build.importTab:ImportItemsAndSkills(chardata)
build.importTab:ImportPassiveTreeAndJewels(chardata)
for _s, slot in pairs(build.itemsTab.slots or {}) do
	if slot.selItemId and slot.selItemId ~= 0 then
		local itm = build.itemsTab.items[slot.selItemId]
		if itm and itm.armourData then itm:BuildModList() end
	end
end
build.mainSocketGroup = tonumber((arg and arg[3]) or "") or 1
adapter.allocTree(build, chardata)
adapter.patchSkillOverrideAttrs(build, chardata)
build.buildFlag = true; runCallback("OnFrame"); build.calcsTab:BuildOutput()

local calcs = require("Modules.Calcs")
local calcFunc, calcBase = calcs.getMiscCalculator(build)
local function rd(o, s) return data.powerStatList.GetFromOutput(o, { stat = s }) end

-- 要测的指标（官方指标名）
local STATS = { "TotalDPS", "TotalEHP", "Life", "EnergyShield", "Evasion", "Armour", "Speed", "CritChance", "Mana", "Spirit" }
out.base = {}
for _, s in ipairs(STATS) do out.base[s] = rd(calcBase, s) end
out.baseStats = {}
for i = 1, #data.powerStatList do
	local e = data.powerStatList[i]
	if e.stat then out.baseStats[#out.baseStats+1] = { stat = e.stat, label = e.label } end
end

local plan = json.decode(readAll((arg and arg[5]) or "")) or { cands = {}, slots = {} }
local slots = plan.slots or {}
local cands = plan.cands or {}

-- 候选物品：优先用 plan 里给的 raw 文本现造
local function mkItem(c)
	if c.item and c.item.name then return c.item end
	if not c.raw then return nil end
	local it = new("Item"):Item(c.raw, c.rarity or "UNIQUE")
	if it and it.name == "?" then return nil end
	return it
end

local t0 = os.clock()
local nMeasured = 0
for _, c in ipairs(cands) do
	local item = mkItem(c)
	if not item then
		out.results[#out.results+1] = { id = c.id, slot = nil, error = "item build failed" }
		out.errors[#out.errors+1] = c.id .. ": item build failed"
		continue
	end
	for _, slotName in ipairs(slots) do
		local okSlot = pcall(build.itemsTab.IsItemValidForSlot, build.itemsTab, item, slotName)
		if not okSlot then goto continue end
		local valid = build.itemsTab:IsItemValidForSlot(item, slotName)
		if not valid then goto continue end
		local ok, o = pcall(calcFunc, { repSlotName = slotName, repItem = item }, true)
		if not ok or not o then goto continue end
		local rec = { id = c.id, slot = slotName, kind = c.kind, name = item.name }
		for _, s in ipairs(STATS) do
			local v = rd(o, s)
			rec[s] = v
			if out.base[s] then rec[s .. "Delta"] = v - out.base[s] end
		end
		out.results[#out.results+1] = rec
		nMeasured = nMeasured + 1
		::continue::
	end
end
out.measured = nMeasured
out.elapsedMs = math.floor((os.clock() - t0) * 1000)
out.ok = #out.errors == 0
_RAW_STDOUT:write(json.encode(out), "\n"); _RAW_STDOUT:flush()