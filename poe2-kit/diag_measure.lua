-- ★ 收益测量探针 v2：摸清槽位与替换可行性
--   用法: python run_lua.py <engine> diag_measure.lua <char_data.json> <main_group> <adapter> <candidates.json>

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
local out = { slots = {}, swaps = {}, jewels = {}, errors = {} }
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
local baseDPS = rd(calcBase, "TotalDPS")
local baseEHP = rd(calcBase, "TotalEHP")
out.baseDPS = baseDPS; out.baseEHP = baseEHP

-- 1) 槽位清单
for name, slot in pairs(build.itemsTab.slots or {}) do
	local _cur = slot.selItemId and build.itemsTab.items[slot.selItemId]
	out.slots[#out.slots+1] = { name = name,
		currentName = _cur and _cur.name or nil,
		baseType = _cur and _cur.baseName or nil,
		weaponSet = slot.weaponSet or nil }
end

-- 2) 候选装备替换测试
local cands = json.decode(readAll((arg and arg[5]) or "")) or {}
local function mkItem(raw, name)
	local it = new("Item"):Item(raw, "UNIQUE")
	if it and it.name == "?" then it = nil end
	return it
end
local _eq = (cands.equip or {})[1]
if _eq and _eq.raw then
	local _item = mkItem(_eq.raw, _eq.name)
	out.madeItem = _item and { name = _item.name, base = _item.baseName } or nil
	if _item then
		for name, slot in pairs(build.itemsTab.slots or {}) do
			local ok, o = pcall(calcFunc, { repSlotName = name, repItem = _item }, true)
			if ok and o then
				local d = rd(o, "TotalDPS")
				out.swaps[#out.swaps+1] = { slot = name, dps = d, delta = d and (d - baseDPS) or nil }
			end
		end
	end
end

-- 3) 珠宝插槽名
for name, slot in pairs(build.itemsTab.slots or {}) do
	if name:find("Jewel") or name:find("Passive") then
		out.jewels[#out.jewels+1] = name
	end
end

-- 4) 全部可测量指标（给出名字，供上层选）
out.stats = {}
for i = 1, #data.powerStatList do
	local e = data.powerStatList[i]
	if e.stat then out.stats[#out.stats+1] = { stat = e.stat, label = e.label } end
end
out.ok = #out.errors == 0
_RAW_STDOUT:write(json.encode(out), "\n"); _RAW_STDOUT:flush()