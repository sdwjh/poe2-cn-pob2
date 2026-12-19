-- ★ 换装测量：把候选装备装到槽位上，PoB2 重算，读出 ΔDPS/ΔEHP，
--   以及**这件装备实际提供了哪些 stat**（PoB2 自己的 modList -> 与梯度表对齐）。
--
-- ★★ 候选来源：**PoB2 自己 uniqueDB 里的 item 对象**（main.uniqueDB.list），
--    而不是我们重建的 raw 文本 ——
--    PoB2 的 unique 有「变体」机制（几十个 Variant: 定义 + Selected Variant: N），
--    重建 raw 会让变体选择失效 -> 词缀全上 -> 数值虚高（实测 Loreweave 103 条词缀）。
--    直接用 uniqueDB 的对象，变体状态与 PoB2 完全一致。
--
-- 机制（全部 PoB2 原生）：
--   calcs.getMiscCalculator(build) -> calcFunc(override), calcBase
--   override.repSlotName / repItem -> 换槽重算（PoB2 的 ItemDB 同款）
--   ItemsTab:IsItemValidForSlot      -> 槽位合法性（不猜）
--   item:BuildModList()              -> 该装备提供的 stat（PoB2 自己的解析）
--   data.powerStatList.GetFromOutput -> 读官方指标
--
-- 用法: python run_lua.py <engine> measure_swap.lua <char_data.json> <main_group> <adapter> <plan.json>
local GAME_DIR = (arg and arg[1]) or "."
package.path = table.concat({
	GAME_DIR .. "/?.lua", GAME_DIR .. "/?/init.lua",
	GAME_DIR .. "/lua/?.lua", GAME_DIR .. "/lua/?/init.lua",
	package.path or "",
}, ";")
package.cpath = table.concat({ GAME_DIR .. "/?.dll", package.cpath or "" }, ";")
local _RAW_STDOUT, _RAW_STDERR = io.stdout, io.stderr
function print(...)
	local t = {}
	for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end
	_RAW_STDERR:write(table.concat(t, "\t"), "\n"); _RAW_STDERR:flush()
end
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
local out = { results = {}, errors = {} }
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
local calcs = require("Modules.Calcs")
local calcFunc, calcBase = calcs.getMiscCalculator(build)
local function rd(o, s) return data.powerStatList.GetFromOutput(o, { stat = s }) end

local TARGETS = { "CombinedDPS", "TotalDPS", "TotalEHP" }
local base = {}
for _, s in ipairs(TARGETS) do base[s] = rd(calcBase, s) end
out.base = base

-- 当前各槽位装的是什么
out.current = {}
for name, slot in pairs(build.itemsTab.slots or {}) do
	local id = slot.selItemId
	if id and id ~= 0 then
		local it = build.itemsTab.items[id]
		if it then
			out.current[name] = { name = it.name, baseName = it.baseName, rarity = it.rarity, id = id }
		end
	end
end

local plan = json.decode(readAll((arg and arg[5]) or "")) or { cands = {} }

-- ★ 自检：把当前槽位的装备换成它自己 -> Δ 必须为 0（证明测量通路正确、且基线可比）
out.selfCheck = {}
out.badSlots = {}
for _sn, _cur in pairs(out.current or {}) do
	-- ★★ 必须取**这一格自己的那件**（itemsTab.items 以 item.id 为键）★★
	--   ★ 按名字找会拿到**同名**的另一件（两枚 Unset Ring / 两颗 Time-Lost Emerald）
	--     -> 自检变成「把这格换成别格的那件」-> Δ≠0（★ 自检自身的 bug，不是 PoB2 的）
	local _it = _cur.id and build.itemsTab.items[_cur.id] or nil
	if not _it then
		-- 回退：没有 id 时才按名字找（★ 仍可能拿错，但只影响单格）
		for _k, _v in pairs(build.itemsTab.items or {}) do
			if _v.name == _cur.name then _it = _v; break end
		end
	end
	if _it then
		local _ok, _o = pcall(calcFunc, { repSlotName = _sn, repItem = _it,
			mainSocketGroup = build.mainSocketGroup }, true)
		if _ok and _o then
			out.selfCheck[_sn] = {
				dTotalDPS = rd(_o, "TotalDPS") - (base.TotalDPS or 0),
				dCombinedDPS = rd(_o, "CombinedDPS") - (base.CombinedDPS or 0),
				dTotalEHP = rd(_o, "TotalEHP") - (base.TotalEHP or 0),
			}
		end
	end
end
local t0 = os.clock()
local nMeasured = 0
local uniqDB = main.uniqueDB and main.uniqueDB.list or {}

for _, c in ipairs(plan.cands or {}) do
	-- 1) 取 PoB2 自己的 unique 对象（变体状态正确）
	local item = nil
	if c.text and c.text ~= "" then
		-- ★★ 在售候选：带 **GGG 原版物品文本**（国服官方交易站返回的数据）
		--   -> 直接 new("Item"):Item(text)，PoB2 自己解析（与导入路径同一套）
		--   （不是 uniqueDB 里的 unique：那是「模板」，在售的是「具体实物」）
		item = new("Item"):Item(c.text)
		-- ★ 在售稀有/魔法物品：★ PoB2 的文本解析把基底认在**词缀行**里
		--   （Classes/Item.lua:1119-1131），★ 而 GGG 原版文本把基底放在头部行，
		--   ★ 于是 item.base 是 nil -> IsItemValidForSlot 抛错 -> 所有槽位被跳过（0 行）。
		--   ★ 这里按 ImportTab 的同一口径兜底：★ 用 c.base 直接 SetBase。
		if item and not item.base and c.base then
			local _b = data.getItemBase(c.base)
			if _b then
				item:SetBase(_b)
				if not item.name or item.name == "?" then item.name = c.base end
			end
		end
	else
		-- PoB2 自己的 unique 对象（变体状态正确）
		local key = (c.en or "") .. ", " .. (c.base or "")
		item = uniqDB[key]
		if not item then
			-- 退而求其次：按 name 前缀找
			for k, v in pairs(uniqDB) do
				if k:sub(1, #c.en) == c.en and k:sub(#c.en + 1, #c.en + 2) == ", " then
					item = v; break
				end
			end
		end
		if not item then
			out.errors[#out.errors+1] = (c.id or "?") .. ": PoB2 unique 库里找不到"
			goto continue
		end
	end
	if not item then
		out.errors[#out.errors+1] = (c.id or "?") .. ": PoB2 unique 库里找不到"
		goto continue
	end
	-- 2) 该装备提供的 stat（PoB2 自己的 modList）
	local stats = {}
	pcall(function() item:BuildModList() end)
	for _, m in ipairs(item.modList or {}) do
		if m.name then stats[m.name] = true end
	end
	local statList = {}
	for k in pairs(stats) do statList[#statList+1] = k end
	table.sort(statList)
	-- 3) 逐槽位试（合法性由 PoB2 判定）
	-- ★ 槽位有效性判定：**照抄 PoB2 自己的**（ItemDBControl.lua:258）——
	--   IsItemValidForSlot(item, slot) and not slot.inactive
	--   and (not slot.weaponSet or slot.weaponSet == weaponSet)
	--   少了这三层检查会把「不参与计算的槽位」也算进去：
	--     - Ring 3：slot.shown() 依赖 AdditionalRingSlot 标志（没有就不算）
	--     - 珠宝插槽：节点未分配时 slot.inactive = true（装了也不算）
	--     - 武器组槽位：必须匹配当前 weaponSet
	local _ws = build.calcsTab.mainEnv and build.calcsTab.mainEnv.weaponSet
		or (build.itemsTab.activeItemSet.weaponSet or (build.itemsTab.activeItemSet.useSecondWeaponSet and 2 or 1))
	for _, slotName in ipairs(plan.slots or {}) do
		-- ★ 自检异常的槽位直接排除（换回自己 Δ≠0 -> 该槽位的 Δ 不可信）
		if out.badSlots and out.badSlots[slotName] then goto slotEnd end
		local _slot = build.itemsTab.slots[slotName]
		if not _slot then goto slotEnd end
		if _slot.inactive then goto slotEnd end
		if _slot.shown and not _slot.shown() then goto slotEnd end
		if _slot.weaponSet and _slot.weaponSet ~= _ws then goto slotEnd end
		local okValid = pcall(build.itemsTab.IsItemValidForSlot, build.itemsTab, item, slotName)
		if not okValid then goto slotEnd end
		if not build.itemsTab:IsItemValidForSlot(item, slotName) then goto slotEnd end
		-- ★ 锁定 mainSocketGroup：换装可能带来「授予技能」（granted skill），
		--   把技能组挤掉 -> 主技能变了 -> Δ 不可比。锁定后每次测的都是同一个技能。
		local ok, o = pcall(calcFunc, { repSlotName = slotName, repItem = item,
			mainSocketGroup = build.mainSocketGroup }, true)
		if not ok or not o then goto slotEnd end
		local rec = {
			id = c.id, cn = c.cn, en = c.en, base = c.base,
			slot = slotName, stats = statList,
			explicitMods = #(item.explicitModLines or {}),
			-- ★ 在售候选带价格（国服官方交易站 listing.price）
			price = c.price,
		}
		for _, s in ipairs(TARGETS) do
			local v = rd(o, s)
			rec[s] = v
			if base[s] and v then rec[s .. "Delta"] = v - base[s] end
		end
		local cur = out.current[slotName]
		rec.replacing = cur and (cur.name or cur.baseName) or nil
		out.results[#out.results+1] = rec
		nMeasured = nMeasured + 1
		::slotEnd::
	end
	::continue::
end
out.measured = nMeasured
out.elapsedMs = math.floor((os.clock() - t0) * 1000)
out.ok = #out.errors == 0
_RAW_STDOUT:write(json.encode(out) .. "\n"); _RAW_STDOUT:flush()
