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

local INPUT = (arg and arg[2]) or "char_data.json"
local MAIN_GROUP = tonumber((arg and arg[3]) or "")
local json = require("dkjson")
local function readAll(path)
	local f = io.open(path, "rb")
	if not f then return nil end
	local t = f:read("*a"); f:close(); return t
end

local raw = readAll(INPUT)
if not raw then error("cannot open " .. tostring(INPUT)) end
local data = json.decode(raw)
if not data then error("cannot decode input json") end

local adapterPath = (arg and arg[4]) or "pob2_adapter.lua"
adapterPath = adapterPath:gsub("\\", "/")
local adapter = dofile(adapterPath)
adapter.apply(build, data)

build.importTab:ImportItemsAndSkills(data)
build.importTab:ImportPassiveTreeAndJewels(data)
for _s, slot in pairs(build.itemsTab.slots or {}) do
	if slot.selItemId and slot.selItemId ~= 0 then
		local itm = build.itemsTab.items[slot.selItemId]
		if itm and itm.armourData then itm:BuildModList() end
	end
end

if MAIN_GROUP then build.mainSocketGroup = MAIN_GROUP end
local nAlloc = adapter.allocTree(build, data)

-- ★ 读数：面板 + 主组 DPS（一次 BuildOutput）
local function snapshot()
	local env = build.calcsTab.mainEnv
	if not env then return { ok = false } end
	local po = env.player and env.player.output or {}
	local out = { ok = true, weaponSet = env.weaponSet, mainSocketGroup = build.mainSocketGroup,
		panel = { TotalDPS = po.TotalDPS, Life = po.Life, Mana = po.Mana,
			EnergyShield = po.EnergyShield, Evasion = po.Evasion, Armour = po.Armour,
			Ward = po.Ward, Str = po.Str, Dex = po.Dex, Int = po.Int,
			FireResist = po.FireResist, ColdResist = po.ColdResist,
			LightningResist = po.LightningResist, ChaosResist = po.ChaosResist } }
	local mo = build.calcsTab.mainOutput or {}
	out.mainDps = mo.TotalDPS
	out.avgHit = mo.AverageDamage
	out.speed = mo.Speed
	out.crit = mo.CritChance
	-- 承伤池（关键生存数字，直接从 breakdown 取，不自己加总）
	local bd = build.calcsTab.mainEnv.breakdown or {}
	out.pool = bd.PhysicalTotalPool
	return out
end

local function compute()
	build.buildFlag = true
	runCallback("OnFrame")
	build.calcsTab:BuildOutput()
	return snapshot()
end

-- ★ 应用一个编辑操作（PoB2 自己的 API，不自己造语义）
local function applyOp(op)
	if not op then return false, "no op" end
	if op.op == "equip" then
		local item = nil
		if op.unique and op.unique ~= "" then
			-- ★ 用 PoB2 自己的 uniqueDB 对象（变体状态与 PoB2 完全一致；
			--   用 raw 重建会丢 Selected Variant -> 数值会错）
			local uniqDB = main.uniqueDB and main.uniqueDB.list or {}
			item = uniqDB[op.unique]
			if not item then
				for k, v in pairs(uniqDB) do
					if k == op.unique or k:sub(1, #op.unique) == op.unique then item = v break end
				end
			end
			if not item then return false, "uniqueDB 里没有 " .. tostring(op.unique) end
		elseif op.raw and op.raw ~= "" then
			item = new("Item"):Item(op.raw)
		else
			return false, "equip 需要 unique（EN 名）或 raw"
		end
		build.itemsTab:AddItem(item, true)
		local setId = build.itemsTab.activeItemSet.id
		build.itemsTab:EquipItemInSet(item, setId)
		return true, "equipped " .. tostring(op.slot or item:GetPrimarySlot())
	end
	if op.op == "unequip" then
		local slotName = op.slot
		local slot = build.itemsTab.slots[slotName]
		if not slot then return false, "没有槽位 " .. tostring(slotName) end
		local item = slot.selItemId ~= 0 and build.itemsTab.items[slot.selItemId] or nil
		if item then
			build.itemsTab:EquipItemInSet(item, build.itemsTab.activeItemSet.id)
		end
		-- 卸下：把该槽位在当前装备组里的 selItemId 清零
		build.itemsTab.itemSets[build.itemsTab.activeItemSet.id][slotName].selItemId = 0
		build.itemsTab:PopulateSlots()
		build.itemsTab:AddUndoState()
		return true, "unequipped " .. tostring(slotName)
	end
	if op.op == "allocate" then
		local node = build.spec.nodes[tonumber(op.node)]
		if not node then return false, "没有节点 " .. tostring(op.node) end
		build.spec:AllocNode(node)
		build.buildFlag = true
		return true, "allocated node " .. tostring(op.node)
	end
	if op.op == "deallocate" then
		local node = build.spec.nodes[tonumber(op.node)]
		if not node then return false, "没有节点 " .. tostring(op.node) end
		build.spec:DeallocNode(node)
		build.buildFlag = true
		return true, "deallocated node " .. tostring(op.node)
	end
	return false, "未知操作 " .. tostring(op.op)
end

-- 主组（无则取第一个）
if not MAIN_GROUP then MAIN_GROUP = 1 end
build.mainSocketGroup = MAIN_GROUP

local base = compute()

local opsFile = (arg and arg[5]) or ""
local ops = {}
if opsFile ~= "" then
	local oraw = readAll(opsFile)
	if oraw then
		local oj = json.decode(oraw)
		ops = (oj and oj.ops) or {}
	end
end

local steps = {}
for i, op in ipairs(ops) do
	local ok, msg = applyOp(op)
	local after = compute()
	steps[#steps+1] = { op = op, ok = ok, message = msg, after = after }
end

local result = { ok = true, allocatedNodes = nAlloc, base = base, steps = steps,
	weaponSet = build.calcsTab.mainEnv and build.calcsTab.mainEnv.weaponSet }
io.stdout:write(json.encode(result), "\n") io.stdout:flush()
