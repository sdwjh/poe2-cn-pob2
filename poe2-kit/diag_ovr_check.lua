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
local function rd(o, s) return data.powerStatList.GetFromOutput(o, { stat = s }) end
local function scanFull(rows, slotName, repItem)
	-- ★ 真实换装（改 build 状态）+ 完整 BuildOutput（慢路径的正确口径）
	if slotName and repItem then
		build.itemsTab:AddItem(repItem, true)
		build.itemsTab:EquipItemInSet(repItem, build.itemsTab.activeItemSet.id)
	end
	for gi = 1, #(build.skillsTab.socketGroupList or {}) do
		local g = build.skillsTab.socketGroupList[gi]
		local nm = gname(g.gemList and g.gemList[1])
		for _, useSet2 in ipairs({false, true}) do
			-- 1.0 起武器组是数值型（activeItemSet.weaponSet = 1/2/3），之前是布尔
			build.itemsTab.activeItemSet.weaponSet = useSet2 and 2 or 1
			build.itemsTab.activeItemSet.useSecondWeaponSet = useSet2
			build.mainSocketGroup = gi
			build.buildFlag = true; runCallback("OnFrame")
			build.calcsTab:BuildOutput()
			local env = build.calcsTab.mainEnv
			local mo = build.calcsTab.mainOutput or env.player.output or {}
			rows[#rows+1] = { gi = gi, skill = nm, useSet2 = useSet2, ws = env.weaponSet, dps = mo.TotalDPS or 0 }
		end
	end
end
-- ★ 快路径：calcFunc override（不重算整个 build）
local function scanOverride(rows, slotName, repItem)
	for gi = 1, #(build.skillsTab.socketGroupList or {}) do
		local g = build.skillsTab.socketGroupList[gi]
		local nm = gname(g.gemList and g.gemList[1])
		for _, useSet2 in ipairs({false, true}) do
			-- 1.0 起武器组是数值型（activeItemSet.weaponSet = 1/2/3），之前是布尔
			build.itemsTab.activeItemSet.weaponSet = useSet2 and 2 or 1
			build.itemsTab.activeItemSet.useSecondWeaponSet = useSet2
			build.mainSocketGroup = gi
			local ok, o = pcall(calcFunc, { repSlotName = slotName, repItem = repItem, mainSocketGroup = gi }, true)
			if ok and o then
				local dps = rd(o, "TotalDPS") or 0
				rows[#rows+1] = { gi = gi, skill = nm, useSet2 = useSet2, ws = useSet2 and 2 or 1, dps = dps }
			else
				rows[#rows+1] = { gi = gi, skill = nm, useSet2 = useSet2, ws = useSet2 and 2 or 1, dps = -1, err = "override failed" }
			end
		end
	end
end
-- 候选：uniqueDB 里的一个 unique（当替换物）
local uniqDB = main.uniqueDB and main.uniqueDB.list or {}
local item = nil
for k, v in pairs(uniqDB) do if k:find("Loreweave") then item = v break end end
if not item then for k, v in pairs(uniqDB) do item = v break end end
local out = { hasItem = item ~= nil }
local t0 = os.clock()
-- ★ 先 override（无副作用：只在计算时替换）
local ovr = {}
scanOverride(ovr, "Body Armour", item)
out.ovrMs = math.floor((os.clock() - t0) * 1000)
out.ovrRows = ovr
-- ★ 再 full（真实改 build 状态 -> 慢，但这是口径基准）
local t1 = os.clock()
local full = {}
scanFull(full, "Body Armour", item)
out.fullMs = math.floor((os.clock() - t1) * 1000)
out.fullRows = full
-- 对比（按 gi+useSet2 配对）
local byKey = {}
for _, r in ipairs(full) do byKey[tostring(r.gi) .. ":" .. tostring(r.useSet2)] = r.dps end
local diffs = 0; local maxrel = 0
for _, r in ipairs(ovr) do
	local k = tostring(r.gi) .. ":" .. tostring(r.useSet2)
	local f = byKey[k]
	if f and r.dps >= 0 then
		if math.abs(f - r.dps) > math.max(1, math.abs(f) * 0.001) then diffs = diffs + 1 end
		if f ~= 0 then local rel = math.abs(f - r.dps) / math.abs(f); if rel > maxrel then maxrel = rel end end
	end
end
out.diffCount = diffs; out.maxRelDiff = maxrel
io.stdout:write(json.encode(out), "\n") io.stdout:flush()
