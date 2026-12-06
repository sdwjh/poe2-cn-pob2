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
local calcFunc, calcBase = calcs.getMiscCalculator(build)
local function rd(o, s) return data.powerStatList.GetFromOutput(o, { stat = s }) end
local function dpsOf()
	local o = calcFunc({ mainSocketGroup = 11 }, true)
	if not o then return -1 end
	return rd(o, "TotalDPS") or 0
end
local base = dpsOf()
-- 找组 11 的辅助宝石（nameSpec）
local sg = build.skillsTab.socketGroupList[11]
local names = {}
for _i, _g in ipairs((sg and sg.gemList) or {}) do names[#names+1] = tostring(_g.nameSpec) end
-- 找一个 PoB2 里有的替代辅助宝石
local newName = nil
for _k, _sk in pairs(build.data.skills or {}) do
	if _sk and _sk.name == "Elemental Armament II" then newName = _sk.name break end
end
local newId = nil
if newName then
	for _k, _sk in pairs(build.data.skills or {}) do
		if _sk and _sk.name == newName then
			newId = build.data.gemForSkill and build.data.gemForSkill[_sk] or _sk.id
			break
		end
	end
end
local out = { base = base, gems = names, newName = newName, newId = newId }
-- 换第一个匹配的辅助宝石 -> 算
if sg and newId then
	for _i, _g in ipairs(sg.gemList) do
		if _g and _g.nameSpec == names[2] then
			local oldId, oldSkill, oldName = _g.gemId, _g.skillId, _g.nameSpec
			_g.gemId = newId
			_g.skillId = nil
			_g.nameSpec = newName
			build.skillsTab:ProcessSocketGroup(sg)
			out.afterSwap = dpsOf()
			-- ★ 恢复
			_g.gemId = oldId
			_g.skillId = oldSkill
			_g.nameSpec = oldName
			build.skillsTab:ProcessSocketGroup(sg)
			out.afterRestore = dpsOf()
			break
		end
	end
end
io.stdout:write(json.encode(out), "\n") io.stdout:flush()
