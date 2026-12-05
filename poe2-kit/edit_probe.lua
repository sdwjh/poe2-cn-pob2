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
			LightningResist = po.LightningResist, ChaosResist = po.ChaosResist,
			-- ★ 药剂/回复类字段（药剂品质动作要看得见效果）
			FlaskEffect = po.FlaskEffect, CharmEffect = po.CharmEffect,
			LifeFlaskRecovery = po.LifeFlaskRecovery,
			ManaFlaskChargeGen = po.ManaFlaskChargeGen,
			LifeFlaskChargeGen = po.LifeFlaskChargeGen,
			LifeRecovery = po.LifeRecovery, LifeRegen = po.LifeRegen,
			ManaRecovery = po.ManaRecovery, ManaRegen = po.ManaRegen,
			EnergyShieldRecovery = po.EnergyShieldRecovery } }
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

-- ★ ModParser：PoB2 自己的词缀解析器（官方 TradeQueryGenerator L685 与我们转换层 L1541 都用它）
-- ★ modLib 是**全局**（rawget(_G, "modLib")），不是 LoadModule 的返回值
--   （我们适配层里也是这么拿的：pob2_adapter.lua 的 A5/A11）
local modLib = rawget(_G, "modLib")

-- ★ 新加/替换的词缀要带 custom = true（PoB2 官方 TradeQueryGenerator L684 就是这么做的）：
--   Item.lua:1953-1954 —— custom 词缀在 BuildRaw 时会带 {custom} 前缀，
--   ParseRaw 才能把它还原成「额外词缀」而不是普通显式词缀。

-- ★ 取槽位上的 item 对象
local function slotItem(slotName)
	local slot = build.itemsTab.slots[slotName]
	if not slot or not slot.selItemId or slot.selItemId == 0 then return nil end
	return build.itemsTab.items[slot.selItemId]
end

-- ★ 状态层原语（PoB2 自带的 undo 机制：UndoHandler.lua）
--   CreateUndoState / RestoreUndoState / AddUndoState / Undo / Redo
--   ItemsTab、SkillsTab、PassiveSpec 都继承它。
local BASE_STATE = nil

local function makeState()
	return {
		items = build.itemsTab:CreateUndoState(),
		spec = build.spec:CreateUndoState(),
		skills = build.skillsTab:CreateUndoState(),
		mainSocketGroup = build.mainSocketGroup,
	}
end

local function restoreState(st)
	if not st then return false end
	if st.items then build.itemsTab:RestoreUndoState(st.items) end
	if st.spec then build.spec:RestoreUndoState(st.spec) end
	if st.skills then build.skillsTab:RestoreUndoState(st.skills) end
	if st.mainSocketGroup then build.mainSocketGroup = st.mainSocketGroup end
	build.buildFlag = true
	return true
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
		-- ★ 指定槽位时直接塞进该槽位（药剂/符咒的槽位名是 "Charm 1"/"Flask 2" 这种，
		--   EquipItemInSet 按物品自己的 primary slot 放，会放错）
		if op.slot and build.itemsTab.slots[op.slot] then
			build.itemsTab.slots[op.slot]:SetSelItemId(item.id)
			build.itemsTab.itemSets[setId][op.slot].selItemId = item.id
			build.itemsTab:PopulateSlots()
			build.itemsTab:AddUndoState()
		else
			build.itemsTab:EquipItemInSet(item, setId)
		end
		build.buildFlag = true
		return true, "equipped " .. tostring(op.slot or item:GetPrimarySlot())
	end
	if op.op == "unequip" then
		local slotName = op.slot
		local slot = build.itemsTab.slots[slotName]
		if not slot then return false, "没有槽位 " .. tostring(slotName) end
		-- ★ 直接清该槽位在**当前装备组**里的 selItemId（不要走 EquipItemInSet：
		--   它会按物品自己的 primary slot 装备，可能装错槽位）
		local _set = build.itemsTab.itemSets[build.itemsTab.activeItemSet.id]
		local _old = _set and _set[slotName] and _set[slotName].selItemId or 0
		if _set and _set[slotName] then _set[slotName].selItemId = 0 end
		if slot.selItemId and slot.selItemId ~= 0 then slot.selItemId = 0 end
		build.itemsTab:PopulateSlots()
		build.itemsTab:AddUndoState()
		build.buildFlag = true
		if os.getenv("CN_DIAG_MOD") then
			print("[DIAG] UNEQUIP slot=" .. tostring(slotName)
				.. " slot.selItemId=" .. tostring(slot.selItemId)
				.. " set.selItemId=" .. tostring(_set and _set[slotName] and _set[slotName].selItemId)
				.. " activeSetId=" .. tostring(build.itemsTab.activeItemSet.id)
				.. " setKeys=" .. tostring(#build.itemsTab.itemSets))
			for _sn, _s in pairs(build.itemsTab.itemSets or {}) do
				print("[DIAG]   set " .. tostring(_sn) .. " " .. tostring(slotName) .. "=" .. tostring(_s[slotName] and _s[slotName].selItemId))
			end
		end
		return true, ("unequipped " .. tostring(slotName) .. "（原物品 id " .. tostring(_old) .. "）")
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
	if op.op == "setmod" or op.op == "addmod" or op.op == "removemod" then
		local itm = slotItem(op.slot)
		if not itm then return false, "槽位 " .. tostring(op.slot) .. " 上没有装备" end
		-- ★★ 改 **raw 文本行** 再 ParseRaw（PoB2 的 Item:ParseRaw 从 raw 重建 explicitModLines；
		--     直接改 modLines 表会被 BuildRaw 丢掉 —— BuildRaw 不输出 explicitModLines）。
		-- ★ 行定位**用 PoB2 自己的 explicitModLines[i].line**（它知道哪行是显式词缀），
		--     不用自己猜（尾部还有 "Corrupted" 这种标志行，猜错就会丢词缀）。
		local rl = {}
		for _l in string.gmatch(itm.raw or "", "([^\r\n]+)") do table.insert(rl, _l) end
		local eml = itm.explicitModLines or {}
		-- 逐条定位（顺序匹配）
		local pos = {}
		local from = 1
		for _i = 1, #eml do
			local _txt = eml[_i].line
			local _found = nil
			for _k = from, #rl do if rl[_k] == _txt then _found = _k break end end
			if not _found then
				for _k = from, #rl do if rl[_k]:find(_txt, 1, true) then _found = _k break end end
			end
			if _found then pos[_i] = _found from = _found + 1 end
		end
		if op.op == "removemod" then
			local _idx = tonumber(op.index)
			if not _idx or not eml[_idx] or not pos[_idx] then
				return false, ("没有第 %s 条显式词缀（共 %d 条）"):format(tostring(_idx), #eml)
			end
			table.remove(rl, pos[_idx])
		elseif op.op == "addmod" then
			if not op.line then return false, "addmod 需要 line（英文词缀文本）" end
			local _ml = modLib.parseMod(op.line)
			if not _ml or #_ml == 0 then return false, "词缀解析失败: " .. tostring(op.line) end
			local _at = 1
			if #eml > 0 and pos[#eml] then _at = pos[#eml] + 1 end
			table.insert(rl, _at, op.line)
		else
			local _idx = tonumber(op.index)
			if not _idx or not eml[_idx] or not pos[_idx] then
				return false, ("没有第 %s 条显式词缀（共 %d 条）"):format(tostring(_idx), #eml)
			end
			if not op.line then return false, "setmod 需要 line（英文词缀文本）" end
			local _ml = modLib.parseMod(op.line)
			if not _ml or #_ml == 0 then return false, "词缀解析失败: " .. tostring(op.line) end
			rl[pos[_idx]] = op.line
		end
		itm.raw = table.concat(rl, "\n")
		itm:ParseRaw(itm.raw)
		build.buildFlag = true
		return true, (op.op .. " " .. tostring(op.slot) .. "（显式词缀 " .. #eml .. " 条）")
	end
	if op.op == "anoint" then
		local itm = slotItem(op.slot)
		if not itm then return false, "槽位 " .. tostring(op.slot) .. " 上没有装备" end
		if not op.line then return false, "anoint 需要 line（英文油名文本）" end
		local _ml = modLib.parseMod(op.line)
		if not _ml or #_ml == 0 then return false, "油解析失败: " .. tostring(op.line) end
		-- ★ 同 setmod：改 raw 文本行。涂油行在 raw 里带 {enchant} 前缀。
		-- ★★ PoB2 把「Implicits: N 之后的前 N 行」当作隐式区（涂油/符文行也计入这个预算），
		--   所以加涂油时要把 N 加 1，并把涂油行放在隐式区末尾（= 第一条显式词缀之前）。
		local rl = {}
		for _l in string.gmatch(itm.raw or "", "([^\r\n]+)") do table.insert(rl, _l) end
		local _impAt, _impN = nil, nil
		for _k, _t in ipairs(rl) do
			local _n = _t:match("^Implicits:%s*(%d+)")
			if _n then _impAt = _k _impN = tonumber(_n) break end
		end
		if not _impAt then return false, "raw 里找不到 Implicits 行" end
		-- 找到第一条显式词缀的位置（用 PoB2 自己的 explicitModLines）
		local _at = _impAt + 1 + _impN
		local eml = itm.explicitModLines or {}
		local from = 1
		for _i = 1, #eml do
			local _txt = eml[_i].line
			for _k = from, #rl do
				if rl[_k] == _txt or rl[_k]:find(_txt, 1, true) then _at = _k from = _k + 1 break end
			end
		end
		table.insert(rl, _at, "{enchant}" .. op.line)
		rl[_impAt] = "Implicits: " .. tostring(_impN + 1)
		itm.raw = table.concat(rl, "\n")
		itm:ParseRaw(itm.raw)
		build.buildFlag = true
		if os.getenv("CN_DIAG_MOD") then
			print("[DIAG] ANOINT enchantModLines=" .. tostring(itm.enchantModLines and #itm.enchantModLines))
			for _k, _v in ipairs(itm.enchantModLines or {}) do print("[DIAG]   EN " .. tostring(_k) .. ": " .. tostring(_v.line) .. " | modList=" .. tostring(_v.modList and #_v.modList or "nil")) end
			print("[DIAG] ANOINT raw:\n" .. tostring(itm.raw))
		end
		return true, ("anoint " .. tostring(op.slot))
	end
	if op.op == "flaskquality" then
		local itm = slotItem(op.slot)
		if not itm then return false, "槽位 " .. tostring(op.slot) .. " 上没有装备" end
		if not itm.flaskData then return false, "该装备不是药剂" end
		local q = tonumber(op.quality)
		if not q then return false, "flaskquality 需要 quality（0-20）" end
		itm.quality = q
		itm:BuildAndParseRaw()
		build.buildFlag = true
		return true, ("flask quality=" .. tostring(q))
	end
	if op.op == "snapshot" then
		BASE_STATE = makeState()
		return true, "snapshot 已存"
	end
	if op.op == "restore" then
		if not BASE_STATE then return false, "还没有快照（先跑 snapshot）" end
		restoreState(BASE_STATE)
		return true, "已恢复到快照"
	end
	if op.op == "undo" then
		build.itemsTab:Undo()
		build.buildFlag = true
		return true, "undo"
	end
	if op.op == "redo" then
		build.itemsTab:Redo()
		build.buildFlag = true
		return true, "redo"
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
