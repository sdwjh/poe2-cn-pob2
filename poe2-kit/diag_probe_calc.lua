-- ★ PoB2 原语可行性探针（不修改正式流程，只验证能力）
--   目标：证明 headless PoB2 能做到
--     1) 同进程内【换装备】重算：calcFunc({ repSlotName=..., repItem=... })
--     2) 同进程内【增删天赋节点】重算：calcFunc({ addNodes=... } / { removeNodes=... })
--     3) 用 PoB2 官方指标表 data.powerStatList 读出任意指标
--   这三件事是「数据 -> 答案」第二层（边际收益/梯度表）的地基。
--   用法: python run_lua.py <engine> diag_probe_calc.lua <char_data.json> <main_group> <adapter>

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
function GetVirtualScreenSize() return 1920, 1080 end
local orig_require = require
function require(name)
	if name == "lcurl.safe" or name == "lcurl" then return nil end
	return orig_require(name)
end

local function readAll(path)
	local f = io.open(path, "rb")
	if not f then return nil end
	local t = f:read("*a"); f:close(); return t
end

__callbackTable__ = __callbackTable__ or {}
function runCallback(name, ...)
	if __callbackTable__[name] then return __callbackTable__[name](...) end
	if __mainObject__ and __mainObject__[name] then return __mainObject__[name](__mainObject__, ...) end
end

dofile("Launch.lua")
__mainObject__.continuousIntegrationMode = os.getenv("CI")
runCallback("OnInit")
runCallback("OnFrame")
build = __mainObject__.main.modes["BUILD"]

local json = require("dkjson")
local out = { ok = false, steps = {}, errors = {} }

local function step(name, fn)
	local t0 = os.clock()
	local ok, res = pcall(fn)
	local dt = (os.clock() - t0) * 1000
	out.steps[#out.steps+1] = { name = name, ok = ok, ms = math.floor(dt),
		result = (not ok) and tostring(res) or nil }
	if not ok then out.errors[#out.errors+1] = name .. ": " .. tostring(res) end
	return ok, res
end

local chardata = json.decode(readAll((arg and arg[2]) or ""))
if not chardata then _RAW_STDOUT:write(json.encode(out), "\n") return end
local adapter = dofile((arg and arg[4]) or "pob2_adapter.lua")
adapter.apply(build, chardata)
build.importTab:ImportItemsAndSkills(chardata)
build.importTab:ImportPassiveTreeAndJewels(chardata)
for _s, slot in pairs(build.itemsTab.slots or {}) do
	if slot.selItemId and slot.selItemId ~= 0 then
		local itm = build.itemsTab.items[slot.selItemId]
		if itm and itm.armourData then itm:BuildModList() end
	end
end
local MAIN_GROUP = tonumber((arg and arg[3]) or "") or 1
build.mainSocketGroup = MAIN_GROUP
local nAlloc = adapter.allocTree(build, chardata)
adapter.patchSkillOverrideAttrs(build, chardata)
build.buildFlag = true
runCallback("OnFrame")
build.calcsTab:BuildOutput()

-- ---------- 0) 基线 ----------
local psl = data.powerStatList
out.powerStatCount = #psl
out.statNames = {}
for i = 1, #psl do out.statNames[i] = psl[i].label end
local calcFunc, calcBase = nil, nil
step("getMiscCalculator", function()
	local calcs = require("Modules.Calcs")
	calcFunc, calcBase = calcs.getMiscCalculator(build)
	if not calcFunc then error("no calcFunc") end
	return true
end)
if not calcFunc then _RAW_STDOUT:write(json.encode(out), "\n") return end

local function readStat(o, stat)
	return data.powerStatList.GetFromOutput(o, { stat = stat })
end

out.base = {}
for _, s in ipairs({ "TotalDPS", "CombinedDPS", "FullDPS", "AverageDamage", "Speed",
	"CritChance", "CritMultiplier", "Life", "EnergyShield", "Evasion", "Armour", "TotalEHP" }) do
	local ok, v = pcall(readStat, calcBase, s)
	out.base[s] = ok and v or nil
end
out.baseTotalDPS = out.base.TotalDPS

-- ---------- 1) 换装备重算（repSlotName/repItem）----------
--   目标：同一进程内把某个槽位换成候选装备，立刻测出强度差。
--   这就是 PoB2 的 ItemDB 用的机制（ItemDBControl.lua:259）。
out.slotProbe = {}
do
	local _slotName = "Gloves"
	local _cur = build.itemsTab.slots[_slotName] and build.itemsTab.slots[_slotName].selItemId
	if _cur and _cur ~= 0 then
		local _item = build.itemsTab.items[_cur]
		-- 用同一件装备替换自己：DPS 应完全不变（证明 override 通路是通的）
		step("replaceSameItem", function()
			local o = calcFunc({ repSlotName = _slotName, repItem = _item }, true)
			out.slotProbe.replacedDPS = readStat(o, "TotalDPS")
			out.slotProbe.sameAsBase = math.abs((out.slotProbe.replacedDPS or 0) - (out.base.TotalDPS or 0)) < 0.01
			return true
		end)
		-- 移除该槽位装备：数值应下降
		step("removeItem", function()
			local o = calcFunc({ repSlotName = _slotName, repItem = nil }, true)
			out.slotProbe.removedDPS = readStat(o, "TotalDPS")
			return true
		end)
	end
end

-- ---------- 2) 增删天赋节点（addNodes/removeNodes）----------
out.nodeProbe = {}
do
	local _nodes = build.spec.nodes
	-- 找一个已分配、未精通的普通节点做移除实验
	local _rm = nil
	for _id, _n in pairs(build.spec.allocNodes or {}) do
		if _n.type ~= "Mastery" and (_n.stats and #_n.stats > 0) then _rm = _n; break end
	end
	if _rm then
		out.nodeProbe.removedId = _rm.id
		out.nodeProbe.removedDn = _rm.dn
		step("removeNode", function()
			local o = calcFunc({ removeNodes = { [_rm] = true } }, true)
			out.nodeProbe.removedDPS = readStat(o, "TotalDPS")
			return true
		end)
		step("readdNode", function()
			local o = calcFunc({ addNodes = { [_rm] = true } }, true)
			out.nodeProbe.readdedDPS = readStat(o, "TotalDPS")
			return true
		end)
	end
end

out.ok = #out.errors == 0
_RAW_STDOUT:write(json.encode(out), "\n")
_RAW_STDOUT:flush()