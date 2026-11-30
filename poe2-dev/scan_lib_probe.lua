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
-- 1) 辅助宝石库（颜色 + 家族）
local gems = {}
for _id, g in pairs(build.data.gems or {}) do
	if g.gemType == "Support" then
		local cols = {}
		if (g.reqStr or 0) > 0 then cols[#cols+1] = "S" end
		if (g.reqDex or 0) > 0 then cols[#cols+1] = "D" end
		if (g.reqInt or 0) > 0 then cols[#cols+1] = "I" end
		gems[#gems+1] = { name = g.name, cols = table.concat(cols, ""), family = g.gemFamily or "" }
	end
end
-- 2) 唯一库（运行时 main.uniqueDB）
local db = rawget(_G, "main") and main.uniqueDB
local uniques = {}
if db and db.list then
	for nm, it in pairs(db.list) do
		local slot = it.GetSlotName and it:GetSlotName() or (it.base and it.base.slot) or ""
		local base = it.base and it.base.name or ""
		uniques[#uniques+1] = { name = nm, slot = slot, base = base }
	end
end
local out = { supportGems = gems, uniques = uniques }
_RAW_STDOUT:write(json.encode(out), "\n")
_RAW_STDOUT:flush()
