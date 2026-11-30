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

-- 扫描各技能组 DPS，选出最佳主技能组（独立进程，避免污染天赋状态）
local INPUT = (arg and arg[2]) or "char_data.json"
local json = require("dkjson")
local function readAll(path)
	local f = io.open(path, "rb")
	if not f then return nil end
	local t = f:read("*a"); f:close(); return t
end
local data = json.decode(readAll(INPUT))
local adapterPath = (arg and arg[3]) or "pob2_adapter.lua"
adapterPath = adapterPath:gsub("\\", "/")
local adapter = dofile(adapterPath)
adapter.apply(build, data)
build.importTab:ImportItemsAndSkills(data)
build.importTab:ImportPassiveTreeAndJewels(data)
-- ★ 分配天赋后再比较 DPS，否则各组 DPS 无意义
adapter.allocTree(build, data)
build.buildFlag = true
runCallback("OnFrame")
local groups = {}
for gi, sg in ipairs(build.skillsTab.socketGroupList or {}) do
	build.mainSocketGroup = gi
	adapter.allocTree(build, data)
	build.buildFlag = true
	runCallback("OnFrame")
	build.calcsTab:BuildOutput()
	local ws = build.calcsTab.mainEnv and build.calcsTab.mainEnv.weaponSet
	local d = (build.calcsTab.mainOutput and build.calcsTab.mainOutput.TotalDPS) or 0
	local swap = false
	local name = "?"
	for _, g in ipairs(sg.gemList or {}) do
		if g.nameSpec and g.nameSpec:find("Swap") then swap = true end
		if not name or name == "?" then name = g.nameSpec or g.name or "?" end
	end
	groups[#groups+1] = { gi = gi, dps = d, swap = swap, name = name, weaponSet = ws }
end
local best, bestDps = nil, -1
for gi, g in pairs(groups) do
	if not g.swap and g.dps > bestDps then bestDps = g.dps; best = gi end
end
-- ★ 按武器组过滤：游戏内面板反映的是【当前激活的武器组】。
--   同名技能组可能有不同 weaponSet（如 char1 的组3/组4 都是 Spear Throw，
--   但组4 是 weaponSet=2），选错会让所有防御数值改变。
local bestWs = nil
for gi, g in pairs(groups) do
	if gi == best then bestWs = g.weaponSet end
end
-- 优先选 weaponSet=1（与游戏内一致）的最高 DPS 组
local best1, best1Dps = nil, -1
for gi, g in pairs(groups) do
	if not g.swap and g.weaponSet == 1 and g.dps > best1Dps then best1Dps = g.dps; best1 = gi end
end
_RAW_STDOUT:write(json.encode({ best = best, bestDps = bestDps, bestWs = bestWs, best1 = best1, best1Dps = best1Dps, groups = groups }), "\n")
_RAW_STDOUT:flush()
