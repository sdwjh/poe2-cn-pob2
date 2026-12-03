-- ★ 梯度表测量器（PoE2 口径）：注入一个已知量的 mod -> 同进程重算 -> 测单位收益。
--
-- 机制（全部 PoB2 原生）：
--   Modules/Calcs.lua:92   calcs.getMiscCalculator(build) -> calcFunc(override), calcBase
--   override.addNodes      加一个**假节点**，把 ModList 挂在 node.modList 上
--                         （CalcSetup.lua:1141 buildModListForNodeList -> :212 modList:AddList(node.modList)）
--   Modules/ModTools.lua:57 modLib.createMod(name, type, val, source, flags, keywordFlags)
--   Data/Global.lua:231    ModFlag 表（Melee/Projectile/Attack/Spell/Hit/Dot/Ailment …）
--   data.powerStatList.GetFromOutput -> 读 87 个官方指标
--
-- 用法: python run_lua.py <engine> measure_gradient.lua <char_data.json> <main_group> <adapter> <plan.json>

local GAME_DIR = (arg and arg[1]) or "."
package.path = table.concat({
	GAME_DIR .. "/?.lua", GAME_DIR .. "/?/init.lua",
	GAME_DIR .. "/lua/?.lua", GAME_DIR .. "/lua/?/init.lua",
	package.path or "",
}, ";")
package.cpath = table.concat({ GAME_DIR .. "/?.dll", package.cpath or "" }, ";")
local _RAW_STDOUT, _RAW_STDERR = io.stdout, io.stderr
function print(...) local t = {} for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end _RAW_STDERR:write(table.concat(t, "\t"), "\n") _RAW_STDERR:flush() end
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
local out = { results = {}, errors = {} }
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

-- 目标指标：DPS 用 CombinedDPS（多技能组角色的真实上限口径），另记 TotalDPS；
-- 生存用 TotalEHP。
local TARGETS = { "CombinedDPS", "TotalDPS", "TotalEHP" }
local base = {}
for _, s in ipairs(TARGETS) do base[s] = rd(calcBase, s) end
out.base = base

local plan = json.decode(readAll((arg and arg[5]) or "")) or { dims = {} }
local FAKE_BASE = 991001
local t0 = os.clock()

for i, d in ipairs(plan.dims or {}) do
	local ml = new("ModList"):ModList()
	local okBuild = pcall(function()
		if d.tag == "LIST" then
			ml:NewMod(d.stat, "LIST", { keywordList = { "skill" }, key = "level", value = d.value }, "GradProbe")
		else
			local fl = 0
			if d.flag then fl = ModFlag[d.flag] or 0 end
			local kw = 0
			if d.kwflag then kw = KeywordFlag[d.kwflag] or 0 end
			ml:NewMod(d.stat, d.tag, d.value, "GradProbe", fl, kw)
		end
	end)
	if not okBuild then
		out.errors[#out.errors+1] = (d.id or "?") .. ": build mod 失败"
		goto continue
	end
	local node = { id = FAKE_BASE + i, dn = 0, name = "GradProbe", type = "Normal",
		stats = { }, modList = ml, alloc = true, allocMode = 0 }
	local ok, o = pcall(calcFunc, { addNodes = { [node] = true } }, true)
	if not ok or not o then
		out.errors[#out.errors+1] = (d.id or "?") .. ": calc 失败 " .. tostring(o)
		goto continue
	end
	local rec = { id = d.id, stat = d.stat, tag = d.tag, unit = d.unit, flag = d.flag }
	for _, s in ipairs(TARGETS) do
		local v = rd(o, s)
		rec[s] = v
		if base[s] and v then rec[s .. "Delta"] = v - base[s] end
	end
	out.results[#out.results+1] = rec
	::continue::
end
out.elapsedMs = math.floor((os.clock() - t0) * 1000)
out.count = #out.results
out.ok = #out.errors == 0
_RAW_STDOUT:write(json.encode(out) .. "\n"); _RAW_STDOUT:flush()