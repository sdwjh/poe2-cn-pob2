-- 最小验证：注入 mod -> 重算 -> 测单位收益（PoE2 口径）
local GAME_DIR = (arg and arg[1]) or "."
package.path = table.concat({ GAME_DIR .. "/?.lua", GAME_DIR .. "/?/init.lua", GAME_DIR .. "/lua/?.lua", GAME_DIR .. "/lua/?/init.lua", package.path or "" }, ";")
package.cpath = table.concat({ GAME_DIR .. "/?.dll", package.cpath or "" }, ";")
local _RAW_STDOUT = io.stdout
local _R = io.stderr
function print(...) local t = {} for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end _R:write(table.concat(t, "\t"), "\n") end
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
local baseDPS = rd(calcBase, "TotalDPS")
local baseEHP = rd(calcBase, "TotalEHP")
local out = { baseDPS = baseDPS, baseEHP = baseEHP, tests = {} }
-- 用「假节点 + modList」注入（PoB2 的 addNodes 机制）
local FAKE_ID = 991001
local function probe(name, stat, tag, value, flags, kwflags)
	local ml = new("ModList"):ModList()
	ml:NewMod(stat, tag, value, "GradProbe", flags or 0, kwflags or 0)
	local node = { id = FAKE_ID, dn = 0, name = "GradProbe", type = "Normal",
		stats = { }, modList = ml, alloc = true, allocMode = 0 }
	local ok, o = pcall(calcFunc, { addNodes = { [node] = true } }, true)
	if not ok or not o then
		out.tests[#out.tests+1] = { name = name, error = tostring(o) }
		return
	end
	local dps = rd(o, "TotalDPS")
	local ehp = rd(o, "TotalEHP")
	out.tests[#out.tests+1] = { name = name, stat = stat, tag = tag, value = value,
		dps = dps, dDPS = dps and (dps - baseDPS) or nil,
		ehp = ehp, dEHP = ehp and (ehp - baseEHP) or nil }
end
probe("inc_damage", "Damage", "INC", 10)
probe("inc_melee_damage", "Damage", "INC", 10, ModFlag.Melee)
probe("inc_projectile_damage", "Damage", "INC", 10, ModFlag.Projectile)
probe("inc_crit_chance", "CritChance", "INC", 10)
probe("inc_speed", "Speed", "INC", 10)
probe("flat_life", "Life", "BASE", 100)
probe("inc_life", "Life", "INC", 10)
probe("flat_es", "EnergyShield", "BASE", 100)
probe("fire_res", "FireResist", "INC", 10)
_RAW_STDOUT:write(json.encode(out) .. "\n"); _RAW_STDOUT:flush()