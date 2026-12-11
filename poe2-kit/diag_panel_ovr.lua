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
-- ★ 基线面板（完整 BuildOutput）
build.mainSocketGroup = 11
-- 1.0 起武器组是数值型
build.itemsTab.activeItemSet.weaponSet = 1
build.itemsTab.activeItemSet.useSecondWeaponSet = false
build.buildFlag = true; runCallback("OnFrame")
build.calcsTab:BuildOutput()
local env1 = build.calcsTab.mainEnv
local mo1 = build.calcsTab.mainOutput or env1.player.output or {}
local base = { life = mo1.Life, es = mo1.EnergyShield, armour = mo1.Armour, evasion = mo1.Evasion }
-- ★ override 路径的面板
local it = nil
for k, v in pairs(main.uniqueDB and main.uniqueDB.list or {}) do if k:find("Andvarius") then it = v break end end
local out = { base = base, hasItem = it ~= nil }
if it then
	local o = calcFunc({ repSlotName = "Ring 1", repItem = it, mainSocketGroup = 11 }, true)
	if o then
		out.ovr = { life = rd(o, "Life"), es = rd(o, "EnergyShield"),
		           armour = rd(o, "Armour"), evasion = rd(o, "Evasion") }
	end
end
io.stdout:write(json.encode(out), "\n") io.stdout:flush()
