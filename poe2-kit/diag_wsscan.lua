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
local out = { rows = {} }
local function readAll(path) local f=io.open(path,"rb") if not f then return nil end local t=f:read("*a"); f:close(); return t end
local chardata = json.decode(readAll((arg and arg[2]) or ""))
local adapter = dofile((arg and arg[4]) or "pob2_adapter.lua")
adapter.apply(build, chardata)
build.importTab:ImportItemsAndSkills(chardata)
build.importTab:ImportPassiveTreeAndJewels(chardata)
for _s, slot in pairs(build.itemsTab.slots or {}) do
	if slot.selItemId and slot.selItemId ~= 0 then local itm = build.itemsTab.items[slot.selItemId]; if itm and itm.armourData then itm:BuildModList() end end
end
local n = adapter.allocTree(build, chardata)
local gd = build.data.gems
local function gname(gem)
	if not gem then return "?" end
	if gem.nameSpec and gem.nameSpec ~= "" then return gem.nameSpec end
	if gem.gemId and gd[gem.gemId] then
		local sk = build.data.skills[gd[gem.gemId].grantedEffectId]
		return (sk and sk.name) or gd[gem.gemId].name
	end
	return "?"
end
-- ★ 可选过滤：arg[5] = "skill:<技能名>" 或 "group:<组号>"
--   消融只需要主输出技能那一组 -> 只算它（2 次 BuildOutput），而不是全部 35 组 x 2
--   注意：变体移除组后 PoB2 的组号会重排 -> 必须按【技能名】过滤，不能按组号
local _flt = (arg and arg[5]) or ""
local _fltKind, _fltVal = _flt:match("^([%w_]+):(.*)$")
local _fltSkill, _fltGroup = nil, nil
if _fltKind == "skill" then _fltSkill = _fltVal
elseif _fltKind == "group" then _fltGroup = tonumber(_fltVal) end
for gi = 1, #(build.skillsTab.socketGroupList or {}) do
	local g = build.skillsTab.socketGroupList[gi]
	local nm = gname(g.gemList and g.gemList[1])
	if _fltSkill and nm ~= _fltSkill then goto continueGroup end
	if _fltGroup and gi ~= _fltGroup then goto continueGroup end
local _wsOnly = tonumber((arg and arg[6]) or "") or nil
-- 只算指定武器组（★ A4：★ 同一进程里先算 ws1 再算 ws2 会残留，★ 所以分进程跑）
local _useSets = {false, true}
if _wsOnly == 1 then _useSets = {false}
elseif _wsOnly == 2 then _useSets = {true} end
	for _, useSet2 in ipairs(_useSets) do
		-- 1.0 起武器组是数值型（activeItemSet.weaponSet = 1/2/3），之前是布尔
		build.itemsTab.activeItemSet.weaponSet = useSet2 and 2 or 1
		build.itemsTab.activeItemSet.useSecondWeaponSet = useSet2
		build.mainSocketGroup = gi
		build.buildFlag = true; runCallback("OnFrame")
		build.calcsTab:BuildOutput()
		local env = build.calcsTab.mainEnv
		local mo = build.calcsTab.mainOutput or env.player.output or {}
		out.rows[#out.rows+1] = { gi = gi, skill = nm, useSet2 = useSet2, ws = env.weaponSet,
			dps = mo.TotalDPS or 0, hit = mo.AverageDamage or 0, spd = mo.Speed or 0, crit = mo.CritChance or 0 }
	end
	::continueGroup::
end
io.stdout:write(json.encode(out), "\n") io.stdout:flush()
