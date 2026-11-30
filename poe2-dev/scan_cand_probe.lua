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
local db = rawget(_G, "main") and main.uniqueDB
local want = {
	"Daevata's Wind, War Spear", "Skysliver, Winged Spear",
	"Beacon of Azis, Solar Amulet", "Fireflower, Solar Amulet",
	"The Taming, Prismatic Ring", "Death Rush, Emerald Ring",
	"Gifts from Above, Prismatic Ring", "Polcirkeln, Sapphire Ring",
	"Ingenuity, Utility Belt", "Cat O' Nine Tails, Utility Belt",
}
local out = { equip = {}, jewels = {} }
if db and db.list then
	for _, nm in ipairs(want) do
		local it = db.list[nm]
		if it then
			local ex, im = {}, {}
			for _, m in ipairs(it.explicitModLines or {}) do ex[#ex+1] = m.line end
			for _, m in ipairs(it.implicitModLines or {}) do im[#im+1] = m.line end
			out.equip[#out.equip+1] = { name = nm, explicitLines = ex, implicitLines = im, raw = it.raw }
		else
			out.equip[#out.equip+1] = { name = nm, missing = true }
		end
	end
	-- 珠宝唯一：type == Jewel
	for nm, it in pairs(db.list) do
		if it.type == "Jewel" then
			local ex = {}
			for _, m in ipairs(it.explicitModLines or {}) do ex[#ex+1] = m.line end
			out.jewels[#out.jewels+1] = { name = nm, baseName = it.baseName or "",
				jewelRadiusLabel = it.jewelRadiusLabel or "", jewelRadiusIndex = it.jewelRadiusIndex or 0,
				explicitLines = ex }
		end
	end
end
_RAW_STDOUT:write(json.encode(out), "\n")
_RAW_STDOUT:flush()
