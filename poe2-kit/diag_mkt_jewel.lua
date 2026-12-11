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
adapter.allocTree(build, chardata)
build.buildFlag = true; runCallback("OnFrame")
build.calcsTab:BuildOutput()
local calcs = require("Modules.Calcs")
local calcFunc = calcs.getMiscCalculator(build)
local function rd(o, s) return data.powerStatList.GetFromOutput(o, { stat = s }) end
local txt = readAll((arg and arg[6]) or "")
local out = { txt = txt }
local it = new("Item"):Item(txt)
out.parsed = { name = it.name, base = it.baseName, frameType = it.frameType,
               limit = it.limit, radius = it.jewelRadiusLabel, radiusIdx = it.jewelRadiusIndex,
               nMods = it.explicitModLines and #it.explicitModLines or 0,
               mods = {} }
for i, m in ipairs(it.explicitModLines or {}) do
	out.parsed.mods[i] = m.line or tostring(m)
end
-- 基线 DPS
build.mainSocketGroup = 11
-- 1.0 起武器组是数值型
build.itemsTab.activeItemSet.weaponSet = 1
build.itemsTab.activeItemSet.useSecondWeaponSet = false
local o0 = calcFunc({ mainSocketGroup = 11 }, true)
out.base = o0 and rd(o0, "TotalDPS") or -1
-- 装到 Jewel 2491（基线 Prism of Belief 的位置）
local slot = build.itemsTab.slots["Jewel 2491"]
out.slotExists = slot ~= nil
out.slotItem = slot and slot.selItemId or 0
if slot then
	local old = slot.selItemId
	build.itemsTab:AddItem(it, true)
	slot:SetSelItemId(it.id)
	build.itemsTab:PopulateSlots()
	build.buildFlag = true; runCallback("OnFrame")
	build.calcsTab:BuildOutput()
	local o1 = calcFunc({ mainSocketGroup = 11 }, true)
	out.after = o1 and rd(o1, "TotalDPS") or -1
	-- 恢复
	slot:SetSelItemId(old)
	build.itemsTab:PopulateSlots()
end
io.stdout:write(json.encode(out), "\n") io.stdout:flush()
