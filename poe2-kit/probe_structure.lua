-- 伤害结构探针（设计文档 步骤1）：注入角色后取 MAIN 环境的 breakdown 与 modDB 结构化查询，
-- 产出 damage_structure 样本，供口径核对。
--
-- 取数口径（已源码确认）：
--   Classes/CalcsTab.lua:509  BuildOutput() 后 mainEnv = calcsTab.mainEnv（MAIN 模式）
--   Modules/CalcSetup.lua:872 MAIN 模式 env.buildBreakdown = true
--   Modules/CalcPerform.lua:1666 buildBreakdown 时生成 env.player.breakdown
--   Classes/ModStore.lua:202/261 modDB:Sum(modType, cfg, ...) / modDB:More(cfg, ...)，cfg.flags / cfg.keywordFlags
--   点伤 stat 名（ModParser.lua:6864-6886）：damageType .. "Min" / "Max"，BASE 形态
--
-- 用法: python run_lua.py <engine> probe_structure.lua <char_data.json> <main_group> <adapter> <out.json>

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
local out = { errors = {} }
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
local t0 = os.clock()

local mainEnv = build.calcsTab.mainEnv
if not mainEnv then
	out.errors[#out.errors+1] = "calcsTab.mainEnv 为空"
end

-- 递归清洗：跳过函数、跳过对象引用（item/actor/mod/env），只留标量与字符串数组。
local SKIP_KEYS = { item = true, actor = true, mod = true, env = true, actorDb = true, skill = true }
local function clean(v, depth)
	if depth > 5 then return nil end
	local tv = type(v)
	if tv == "number" or tv == "boolean" then return v end
	if tv == "string" then return v end
	if tv ~= "table" then return nil end
	local r, isArr = {}, false
	for k, val in pairs(v) do
		local tk = type(k)
		if tk == "number" then
			local vt = type(val)
			if vt == "string" or vt == "number" then r[#r+1] = val; isArr = true end
		elseif tk == "string" and not SKIP_KEYS[k] then
			local vt = type(val)
			if vt == "string" or vt == "number" or vt == "boolean" then
				r[k] = val
			elseif vt == "table" then
				local c = clean(val, depth + 1)
				if c ~= nil then r[k] = c end
			end
		end
	end
	if next(r) == nil then return nil end
	return r
end

-- 1) breakdown：UI 悬浮窗同源的人类可读分解串，做对照用。
if mainEnv and mainEnv.player and mainEnv.player.breakdown then
	local ok, res = pcall(clean, mainEnv.player.breakdown, 1)
	if ok then out.breakdown = res else out.errors[#out.errors+1] = "breakdown 清洗失败 " .. tostring(res) end
else
	out.errors[#out.errors+1] = "player.breakdown 不存在（buildBreakdown 未开？）"
end

-- 2) output：MAIN 环境最终数值（标量部分）。
if mainEnv and mainEnv.player and mainEnv.player.output then
	local r = {}
	for k, val in pairs(mainEnv.player.output) do
		local vt = type(val)
		if type(k) == "string" and (vt == "number" or vt == "boolean") then
			r[k] = val
		elseif type(k) == "string" and vt == "string" and #val < 200 then
			r[k] = val
		end
	end
	out.output = r
else
	out.errors[#out.errors+1] = "player.output 不存在"
end

-- 3) modDB 结构化查询：BASE/INC 求和 + MORE 乘区，权威数值。
local function query(modDB, stat, flagName, kwName)
	local cfg = {}
	if flagName then cfg.flags = ModFlag[flagName] or 0 end
	if kwName then cfg.keywordFlags = KeywordFlag[kwName] or 0 end
	if next(cfg) == nil then cfg = nil end
	local rec = { stat = stat, flag = flagName, kwflag = kwName }
	local ok1, v1 = pcall(function() return modDB:Sum("BASE", cfg, stat) end)
	local ok2, v2 = pcall(function() return modDB:Sum("INC", cfg, stat) end)
	local ok3, v3 = pcall(function() return modDB:More(cfg, stat) end)
	rec.BASE = ok1 and v1 or ("err:" .. tostring(v1))
	rec.INC = ok2 and v2 or ("err:" .. tostring(v2))
	rec.MORE = ok3 and v3 or ("err:" .. tostring(v3))
	return rec
end

if mainEnv and mainEnv.modDB then
	local QUERIES = {
		{ "Damage", nil, nil },
		{ "Damage", "Melee", nil }, { "Damage", "Projectile", nil },
		{ "Damage", "Attack", nil }, { "Damage", "Spell", nil },
		{ "Damage", "Hit", nil }, { "Damage", "Dot", nil }, { "Damage", "Ailment", nil },
		{ "PhysicalDamage", nil, nil }, { "FireDamage", nil, nil },
		{ "ColdDamage", nil, nil }, { "LightningDamage", nil, nil },
		{ "ChaosDamage", nil, nil }, { "ElementalDamage", nil, nil },
		{ "CritChance", nil, nil }, { "CritMultiplier", nil, nil },
		{ "Speed", nil, nil }, { "HitChance", nil, nil },
		{ "PhysicalMin", nil, nil }, { "PhysicalMax", nil, nil },
		{ "FireMin", nil, nil }, { "FireMax", nil, nil },
		{ "ColdMin", nil, nil }, { "ColdMax", nil, nil },
		{ "LightningMin", nil, nil }, { "LightningMax", nil, nil },
		{ "ChaosMin", nil, nil }, { "ChaosMax", nil, nil },
	}
	local rows = {}
	for _, q in ipairs(QUERIES) do
		rows[#rows+1] = query(mainEnv.modDB, q[1], q[2], q[3])
	end
	out.moddb = rows
else
	out.errors[#out.errors+1] = "mainEnv.modDB 不存在"
end

-- 4) 官方指标基线（powerStatList 口径）。
local function rd(o, s) return data.powerStatList.GetFromOutput(o, { stat = s }) end
if mainEnv and mainEnv.player and mainEnv.player.output then
	local base = {}
	for _, s in ipairs({ "CombinedDPS", "TotalDPS", "TotalEHP" }) do
		local ok, v = pcall(rd, mainEnv.player.output, s)
		base[s] = ok and v or ("err:" .. tostring(v))
	end
	out.base = base
end

out.elapsedMs = math.floor((os.clock() - t0) * 1000)
out.ok = #out.errors == 0

local encoded = json.encode(out)
local outPath = (arg and arg[5]) or ""
if outPath ~= "" then
	local f = io.open(outPath, "wb")
	if f then f:write(encoded); f:close() end
end
_RAW_STDOUT:write(#encoded .. "\n"); _RAW_STDOUT:flush()
