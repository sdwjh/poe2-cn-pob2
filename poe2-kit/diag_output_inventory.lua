-- 盘点 PoB2 计算结果的可用数据（决定第3层哪些要自己算）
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
build.buildFlag = true; runCallback("OnFrame"); build.calcsTab:BuildOutput()
local out = {}
local env = build.calcsTab.mainEnv
local o = env.player.output
-- 1) output 顶层全部键
out.outputKeys = {}
for k, v in pairs(o) do
	local t = type(v)
	if t == "table" then t = "table{" .. tostring(v[1] and type(v[1]) or "?") .. "}" end
	out.outputKeys[#out.outputKeys+1] = k .. " = " .. tostring(t)
end
table.sort(out.outputKeys)
-- 2) breakdown 表的段
out.breakdownKeys = {}
if env.player.breakdown then
	for k, v in pairs(env.player.breakdown) do
		local n = (type(v) == "table") and (#v) or 0
		out.breakdownKeys[#out.breakdownKeys+1] = k .. " (" .. type(v) .. ", " .. n .. ")"
	end
end
table.sort(out.breakdownKeys)
-- 3) 关键乘区链的样例（damageTypes / Speed / CritChance）
out.samples = {}
if env.player.breakdown then
	for _, k in ipairs({"damageTypes", "Speed", "CritChance", "CritMultiplier", "Duration", "TotalDPS", "Life", "EnergyShield", "Evasion", "Armour", "Mana"}) do
		local v = o.breakdown[k]
		if type(v) == "table" then
			local n = 0
			for _k2, _v2 in pairs(v) do
				if type(_v2) == "table" then n = n + 1 end
			end
			if n > 0 then
				local first = nil
				for _k2, _v2 in pairs(v) do if type(_v2) == "table" then first = _k2 break end end
				out.samples[k] = { key = tostring(first), lines = v[first] }
			end
		end
	end
end
_RAW_STDOUT:write(json.encode(out) .. "\n"); _RAW_STDOUT:flush()