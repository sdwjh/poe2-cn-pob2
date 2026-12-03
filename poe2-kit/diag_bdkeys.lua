-- 定位 damageTypes 为空的根因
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
local out = {}
local env = build.calcsTab.mainEnv
out.hasEnv = env ~= nil
out.buildBreakdown = env and env.buildBreakdown or nil
out.mode = env and env.mode or nil
local bd = env and env.player and env.player.breakdown or nil
out.hasBreakdown = bd ~= nil
if bd then
	out.bdKeys = {}
	for k, v in pairs(bd) do
		local t = type(v)
		if t == "table" then
			local n = 0; local first = nil
			for _k2, _v2 in pairs(v) do if type(_v2) == "table" then n = n + 1 end end
			for _i2 = 1, #v do first = tostring(v[_i2]); break end
			t = "table{" .. n .. " tables, [1]=" .. tostring(first) .. "}"
		end
		out.bdKeys[#out.bdKeys+1] = tostring(k) .. " : " .. t
	end
	table.sort(out.bdKeys)
end
-- MainHand 的结构（伤害类型乘区链在这里）
out.mainHand = {}
if bd and bd["MainHand"] then
	for k, v in pairs(bd["MainHand"]) do
		if type(v) == "table" then
			local n = 0
			for _k2, _v2 in pairs(v) do if type(_v2) == "table" then n = n + 1 end end
			out.mainHand[#out.mainHand+1] = { k = tostring(k), n = n, isArr = (v[1] ~= nil) }
		else
			out.mainHand[#out.mainHand+1] = { k = tostring(k), fn = true }
		end
	end
end
out.mainHandRows = {}
if bd and bd["MainHand"] then
	for _i = 1, 12 do
		local _v = bd["MainHand"][_i]
		if _v then out.mainHandRows[#out.mainHandRows+1] = tostring(_v) end
	end
end
out.mainHandDamageTypes = {}
if bd and bd["MainHand"] and bd["MainHand"].damageTypes then
	for _k, _v in pairs(bd["MainHand"].damageTypes) do
		out.mainHandDamageTypes[#out.mainHandDamageTypes+1] = _v
	end
end
-- 主技能信息
local ms = env and env.player and env.player.mainSkill or nil
if ms then
	out.skill = { name = ms.name, activeEffectName = ms.activeEffect and ms.activeEffect.name or nil };
	out.skill.dmgTypes = {};
	local sd = ms.skillData or {}
	for _k, _v in pairs(sd) do if _k == "damageType" or _k == "baseCritChance" then out.skill.dmgTypes[_k] = tostring(_v) end end
end
_RAW_STDOUT:write(json.encode(out) .. "\n"); _RAW_STDOUT:flush()