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
	if not f then
		error("LoadModule() error loading '" .. tostring(nm) .. "': " .. tostring(e))
	end
	-- 树版本：角色数据来自哪个树版本就用哪个。
	-- PoB2 默认用最新树（1.0 起是 1_0），但 1.0 之前采集的角色数据落在旧树上，
	-- 不钉住版本的话天赋节点会全部落空（表现为 155 个 hash 落位失败）。
	if nm == "GameVersions" then
		local _res = { f(...) }
		local _tv = os.getenv("POB2_TREE_VERSION")
		if _tv and _tv ~= "" and treeVersionList then
			for _i = 1, #treeVersionList do
				if treeVersionList[_i] == _tv then
					latestTreeVersion = _tv
					break
				end
			end
		end
		return unpack(_res)
	end
	return f(...)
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

-- PoB2 国服构筑加载探针（v3：使用适配层 + 输出完整分析数据）
-- 用法: python run_lua.py <game_dir> load_probe.lua <char_data.json> [mainSocketGroup] [adapter] [weaponSet]
--   adapter 缺省 = pob2_adapter.lua；weaponSet=2 → 第二武器组（char4 面板口径 = ws2）
local INPUT = (arg and arg[2]) or "char_data.json"
local MAIN_GROUP = tonumber((arg and arg[3]) or "")
local WS = tonumber((arg and arg[5]) or "")  -- 武器组：2 = 第二武器组（伤害组）；缺省 = 第一武器组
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

-- 载入 PoB2 适配层（处理 PoB2 自身缺陷，见 pob2_adapter.lua 头部说明）
local adapterPath = (arg and arg[4]) or "pob2_adapter.lua"
adapterPath = adapterPath:gsub("\\", "/")
local adapter = dofile(adapterPath)
adapter.apply(build, data)

-- 1) 装备 + 技能 / 天赋树 + 珠宝
build.importTab:ImportItemsAndSkills(data)
build.importTab:ImportPassiveTreeAndJewels(data)
for _s, slot in pairs(build.itemsTab.slots or {}) do
	if slot.selItemId and slot.selItemId ~= 0 then
		local itm = build.itemsTab.items[slot.selItemId]
		if itm and itm.armourData then itm:BuildModList() end
	end
end

-- ws2 自动选组：WS=2 且未显式给组号时，取第一个武器组 2 的技能组（桥接层面板口径）
if WS == 2 and not MAIN_GROUP then
	for gi, sg in ipairs(build.skillsTab.socketGroupList or {}) do
		if build.skillsTab:GetSocketGroupWeaponSet(sg) == 2 then MAIN_GROUP = gi break end
	end
end

-- 2) 主技能组（必须在天赋分配前设定；武器组口径由 arg[5] 指定，char4 面板口径 = ws2）
if MAIN_GROUP then build.mainSocketGroup = MAIN_GROUP end

-- 3) 天赋强制分配（适配层 A3）
local nAlloc = adapter.allocTree(build, data)
--  A8（Mote 计数）**不启用**：实测它会让生命从 1944 变 3063（国服 1726），
--   即方向相反（游戏里只算部分宝石，它把全部都算了），且它自身是“猜机制”。
--   详见 poe2-dev/ADAPTER-STATE.md。
if os.getenv("CN_VERBOSE") then print("[MOTE] A8 应用=" .. tostring(nMote)) end
--   在 adapter.apply() 里设的值会被覆盖（实测 resistancePenalty 仍是默认 -60）。
--  必须在 allocTree 之后：属性天赋（skill_overrides）要改 node.sd 并重建 modList，
--   而 modList 是节点分配后才由 ProcessStats 建的。
--   A/B 实测：对本角色数值无影响（PoB2 自己挑的属性恰好与国服一致），但对其他角色是必要保障。
local nAttr = adapter.patchSkillOverrideAttrs(build, data)
if os.getenv("CN_VERBOSE") then print("[ATTR] skill_overrides 属性分配应用数=" .. tostring(nAttr)) end

-- 4) 唯一一次计算（A4：多次计算会因武器组切换污染数值）
if WS == 2 then
	--  1.0 起武器组是数值型（activeItemSet.weaponSet = 1/2/3）， 之前是布尔 useSecondWeaponSet
	build.itemsTab.activeItemSet.weaponSet = WS
	build.itemsTab.activeItemSet.useSecondWeaponSet = true
end
build.buildFlag = true
runCallback("OnFrame")
build.calcsTab:BuildOutput()
-- 武器组口径自检：报告里的 weaponSet 必须等于请求的 WS，否则 stderr 警告（分析层据此判定口径失效）
if WS and build.calcsTab.mainEnv and build.calcsTab.mainEnv.weaponSet ~= WS then
	print("[WARN] weaponSet mismatch: expected " .. tostring(WS) .. " got " .. tostring(build.calcsTab.mainEnv and build.calcsTab.mainEnv.weaponSet))
end

-- 5) 输出：面板 + 玩家 + 完整分析数据
local env = build.calcsTab.mainEnv
local po = env.player.output
local mo = build.calcsTab.mainOutput or {}
local report = { ok = true, allocatedNodes = nAlloc,
	mainSocketGroup = build.mainSocketGroup, weaponSet = env.weaponSet }
local sg = build.skillsTab.socketGroupList[build.mainSocketGroup]
if sg then
	local nm = "?"
	for _, g in ipairs(sg.gemList or {}) do if nm == "?" then nm = g.nameSpec or "?" end end
	report.groupName = nm
	report.gems = {}
	for _, g in ipairs(sg.gemList or {}) do
		report.gems[#report.gems+1] = { name = g.nameSpec or g.name, level = g.level or 0 }
	end
end
report.main = { TotalDPS = mo.TotalDPS, Life = mo.Life, EnergyShield = mo.EnergyShield,
	Mana = mo.Mana, Spirit = mo.Spirit, Armour = mo.Armour, Evasion = mo.Evasion, Ward = mo.Ward,
	AverageDamage = mo.AverageDamage, Speed = mo.Speed, CritChance = mo.CritChance }
report.player = { Str = po.Str, Dex = po.Dex, Int = po.Int,
	FireResist = po.FireResist, ColdResist = po.ColdResist,
	LightningResist = po.LightningResist, ChaosResist = po.ChaosResist,
	Deflection = po.DeflectionRating or po.Deflection,
	EvadeChance = po.EvadeChance, TotalAttr = po.TotalAttr }
-- 构筑分析所需的输出（伤害构成 / 暴击 / 攻速 / 异常状态）
local ana = {}
for _, k in ipairs({ "TotalDPS","TotalDot","WithDotDPS","AverageDamage","AverageHit","CritChance",
	"PreEffectiveCritChance","CritMultiplier","Speed","HitSpeed","HitChance",
	"Accuracy","AccuracyHitChanceUncapped","TotalDot","WithDotDPS",
	"IgniteDPS","WithIgniteDPS","BleedDPS","WithBleedDPS","PoisonDPS",
	"PhysicalDamage","FireDamage","ColdDamage","LightningDamage","ChaosDamage",
	"TotalDamage","EffectiveCritChance","ArmourDefense","EvadeChance" }) do
	if po[k] ~= nil then ana[k] = po[k] end
	if mo[k] ~= nil then ana[k] = mo[k] end
end
-- 输出全部数值型 output 键（供 Python 侧挑取构筑分析所需指标）
--  诊断：PoB2 收到的资源类 mod 及其来源（source）—— 直接看 PoB2 吃了什么、来源是谁
--  诊断（CN_VERBOSE=1 时输出）：PoB2 收到的资源类 mod 及其来源 —— 直接看 PoB2 吃了什么、来源是谁
--  诊断（CN_VERBOSE=1 时输出）：PoB2 收到的资源类 mod 及其来源 —— 直接看 PoB2 吃了什么、来源是谁
--  诊断（CN_VERBOSE=1 时输出）：PoB2 收到的资源类 mod 及其来源 —— 直接看 PoB2 吃了什么、来源是谁
--  面板字段的**来源构成**：PoB2 收到了哪些 mod、各自来自哪（装备/天赋/任务/技能）。
--   用途：面板与国服对不上时，能直接看出「少喂了什么」或「PoB2 多算了什么」。
report.resourceMods = {}
do
    local _db = env.modDB
    if _db and _db.mods then
        local _want = {Spirit=true, Life=true, Mana=true, Evasion=true, Armour=true,
                       EnergyShield=true, Dex=true, Str=true, Int=true,
                       FireResist=true, ColdResist=true, LightningResist=true, ChaosResist=true}
        for _nm, _ml in pairs(_db.mods) do
            if _want[_nm] and type(_ml) == "table" then
                for _i = 1, #_ml do
                    local _m = _ml[_i]
                    if _m and _m.type ~= "LIST" then
                        report.resourceMods[#report.resourceMods+1] = {
                            name = _nm, type = _m.type, value = _m.value, source = _m.source }
                    end
                end
            end
        end
    end
end
--  资源乘区链：**不再自算**。
--   PoB2 自己在算（CalcDefence.lua:99-110 写进 actor.breakdown[res]，
--   形态是字符串链 base / x N (increased) / x N (more) / = 结果）。
--   自算一份只会污染 PoB2 的权威口径 —— 转换层必须 100%，
--   面板口径以 PoB2 原生 breakdown 为唯一依据。
--  资源 mod 的完整明细（type / tag / source）：这是 modDB 的**真实** mod 列表
--   （不是推算），用于定位「我们少喂了什么 / PoB2 多算了什么」。
report.resourceIncDetail = {}
do
    local _db = env.modDB
    if _db and _db.mods then
        for _, _nm in ipairs({"Life", "Mana", "Spirit", "Evasion", "Armour", "EnergyShield"}) do
            local _lst = _db.mods[_nm] or {}
            local _out = {}
            for _i = 1, #_lst do
                local _m = _lst[_i]
                if _m and _m.type ~= "LIST" then
                    _out[#_out+1] = {
                        type = _m.type, value = _m.value, source = _m.source,
                        tagType = (_m.tag and _m.tag.type) or "",
                        tagStat = (_m.tag and _m.tag.stat) or "",
                        tagVar = (_m.tag and _m.tag.var) or "",
                    }
                end
            end
            report.resourceIncDetail[_nm] = _out
        end
    end
end
report.outputAll = {}
for k, v in pairs(po) do
	if type(v) == "number" then report.outputAll[k] = v end
end
report.analysis = ana
--  PoB2 原生 breakdown —— **全量导出，不自算、不兜底**。
--   权威来源：Modules/CalcPerform.lua:1463-1471（env.buildBreakdown 时创建 actor.breakdown）
--             Modules/CalcBreakdown.lua:20  multiChain（字符串链：base / x N / = 结果）
--             Modules/CalcOffence.lua:2523    breakdown.MainHand = <新的 breakdown 模块>
--             Modules/CalcOffence.lua:4140    breakdown[damageType] = { damageTypes = {} }
--    伤害类型的乘区链在 **bd["MainHand"][元素]**（数组形态），
--     不是 bd[元素].damageTypes —— 之前读错了路径，所以一直是空的。
--   段含义（实测 162 段）：
--     乘区链 : TotalDPS / AverageHit / CritChance / Speed / Duration / GemLevel /
--             Life / EnergyShield / Evasion / Armour / Mana / Spirit / Ward
--     伤害   : MainHand.Physical|Fire|Cold|Lightning|Chaos（base/inc/more/total）
--             MainHand.*EffMult（抗性/穿透后的有效伤害乘区）
--             MainHand.Ignite*|Chill*|Shock*（异常）
--     缺口   : *MaximumHitTaken / *TakenHit / *TakenHitMult / *TotalPool /
--             *Resist（Min: -200% 即已超上限）/ TotalEHP / EHPSurvivalTime /
--             TotalNumberOfHits / preventedLifeLossTotal
--     其它   : DeflectChance / EvadeChance / BlockChance / ManaCost / AreaOfEffect ...
local function _bdExport(v, depth)
	if type(v) ~= "table" or depth > 4 then return nil end
	local out = {}
	local n = 0
	for k, x in pairs(v) do
		if k == "Object" then
			-- 跳过（Lua 侧的内部引用）
		elseif k == "item" and type(x) == "table" then
			--  物品对象只留关键字段（完整 Item 含 armourData/baseModList 等，
			--   会把产物撑爆且没有分析价值）
			out[k] = { baseName = x.baseName, name = x.name, rarity = x.rarity }
		elseif type(x) ~= "function" then
			if type(x) == "table" then
				local sub = _bdExport(x, depth + 1)
				if sub ~= nil then
					if type(k) == "number" then n = n + 1 end
					out[k] = sub
				end
			else
				if type(k) == "number" then n = n + 1 end
				out[k] = x
			end
		end
	end
	if n > 0 then
		-- 纯数组 -> 用数组形态（保顺序）
		local arr = {}
		for i = 1, #v do arr[i] = _bdExport(v[i], depth + 1) or v[i] end
		return arr
	end
	if next(out) == nil then return nil end
	return out
end
report.breakdown = {}
local bd = env.player.breakdown
if bd then
	for k, v in pairs(bd) do
		if type(v) ~= "function" then
			local e = _bdExport(v, 0)
			if e ~= nil then report.breakdown[k] = e end
		end
	end
end
-- 属性驱动增伤：已应用 mod 里以属性为系数的 keystone（如 "per 100 maximum Mana"），
-- 用来告诉分析层 increased 乘区是靠哪个属性堆起来的。
report.scalingMods = {}
local function scanML(ml, depth)
	if not ml or depth > 6 then return end
	for _, mod in ipairs(ml) do
		if type(mod) == "table" and mod.name then
			local n = tostring(mod.name):lower()
			if n:find("maximum") or n:find("mana") or n:find("per %d") or n:find("for each") then
				report.scalingMods[#report.scalingMods+1] = tostring(mod.name)
			end
		end
	end
	scanML(ml.parent, depth + 1)
end
scanML(env.player.mainSkill and env.player.mainSkill.skillModList, 0)
report.itemsEquipped = 0
for _n, slot in pairs(build.itemsTab.slots or {}) do
	if slot.selItemId and slot.selItemId ~= 0 then report.itemsEquipped = report.itemsEquipped + 1 end
end
report.socketGroups = #(build.skillsTab.socketGroupList or {})
-- 6) 桥接层快照（pob2_bridge.py 读取；全部来自 PoB2 自身解析结果 = 英文口径）
-- PoB2 sanitiseText(Common.lua:345) 把非 ASCII 字节换为 "?"，稀有 CN 名在 PoB2 侧必然 "?"；
-- cnName 为管线输入（char_data.equipment）原始名，供桥接层对照（非 WeGame 原始数据）。
local cnName = {}
local slotMap = { ["Weapon"] = "Weapon 1", ["Offhand"] = "Weapon 2", ["Weapon2"] = "Weapon 1 Swap", ["Offhand2"] = "Weapon 2 Swap", ["Helm"] = "Helmet", ["BodyArmour"] = "Body Armour", ["Gloves"] = "Gloves", ["Boots"] = "Boots", ["Amulet"] = "Amulet", ["Ring"] = "Ring 1", ["Ring2"] = "Ring 2", ["Ring3"] = "Ring 3", ["Belt"] = "Belt", ["IncursionArmLeft"] = "Arm 2", ["IncursionArmRight"] = "Arm 1", ["IncursionLegLeft"] = "Leg 2", ["IncursionLegRight"] = "Leg 1" }
for _, eq in ipairs(data.equipment or {}) do
	local sn
	if eq.inventoryId == "PassiveJewels" then
		local js = build.latestTree.jewelSlots and build.latestTree.jewelSlots[eq.x + 1]
		if js then sn = "Jewel " .. js end
	elseif eq.inventoryId == "Flask" then
		sn = (eq.x > 1) and ("Charm " .. (eq.x - 1)) or ("Flask " .. (eq.x + 1))
	else
		sn = slotMap[eq.inventoryId]
	end
	if sn and eq.name and eq.name ~= "" then cnName[sn] = eq.name end
end
report.items = {}
for slotName, slot in pairs(build.itemsTab.slots or {}) do
	if slot.selItemId and slot.selItemId ~= 0 and not slotName:find("^Jewel") then
		local itm = build.itemsTab.items[slot.selItemId]
		if itm then
			local modNames = {}
			if type(itm.modList) == "table" then
				for _, m in ipairs(itm.modList) do
					if type(m) == "table" and m.name then modNames[#modNames+1] = m.name end
				end
			end
			table.sort(modNames)
			report.items[#report.items+1] = {
				slot = slotName,
				name = itm.name or "?",
				baseName = itm.baseName or "",
				title = itm.title or "",
				corrupted = itm.corrupted and true or false,
				cnName = cnName[slotName] or "",
				modNames = modNames,
			}
		end
	end
end
report.jewels = {}
for slotName, slot in pairs(build.itemsTab.slots or {}) do
	if slot.selItemId and slot.selItemId ~= 0 and slotName:find("^Jewel") then
		local itm = build.itemsTab.items[slot.selItemId]
		if itm then
			local lines = {}
			for _, ml in ipairs(itm.explicitModLines or {}) do lines[#lines+1] = tostring(ml.line) end
			report.jewels[#report.jewels+1] = {
				slot = slotName,
				name = itm.name or "?",
				baseName = itm.baseName or "",
				jewelRadiusIndex = itm.jewelRadiusIndex or 0,
				jewelRadiusLabel = itm.jewelRadiusLabel or "",
				conquered = (function()
					local s = table.concat(lines, " ")
					if s:find("Remembrancing") then return "Remembrancing" end
					if s:find("Glorifying") then return "Glorifying" end
					return ""
				end)(),
				modLines = lines,
				cnName = cnName[slotName] or "",
			}
		end
	end
end
report.socketGroupsDetail = {}
for gi, sg in ipairs(build.skillsTab.socketGroupList or {}) do
	local gems = {}
	for _, g in ipairs(sg.gemList or {}) do
		gems[#gems+1] = { name = g.nameSpec or g.name or "?", level = g.level or 0,
			support = g.support and true or false }
	end
	report.socketGroupsDetail[#report.socketGroupsDetail+1] = {
		group = gi,
		weaponSet = build.skillsTab:GetSocketGroupWeaponSet(sg),
		weaponSetLabel = build.skillsTab:GetSocketGroupWeaponSetLabel(sg),
		label = sg.label or "",
		gems = gems,
	}
end

-- ===== 结构层事实快照（build_structure.py 只经桥接层消费本段） =====
-- 1) 每组：绑定武器组（set1/set2 静态绑定）+ 主动技能标签 + 辅助宝石类型
local ST = rawget(_G, "SkillTypeName") or {}
local function skillTypeNames(st)
	local out = {}
	if type(st) == "table" then
		for k, v in pairs(st) do
			if v then out[#out+1] = (ST[k] or ("Type" .. tostring(k))) end
		end
	end
	table.sort(out)
	return out
end
local function gemTagList(tg)
	local out = {}
	if type(tg) == "table" then
		for k, v in pairs(tg) do if v then out[#out+1] = k end end
	end
	table.sort(out)
	return out
end
report.groupFacts = {}
for gi, sg in ipairs(build.skillsTab.socketGroupList or {}) do
	local gf = {
		group = gi, label = sg.label or "",
		boundWeaponSet = (sg.set1 ~= false and sg.set2 ~= false) and "both" or (sg.set2 and "ws2" or "ws1"),
		includeInFullDPS = sg.includeInFullDPS == true,
		activeSkill = nil, otherActiveSkills = {}, supports = {},
	}
	for _, gem in ipairs(sg.gemList or {}) do
		local gd = gem.gemData
		local ge = gem.grantedEffect or (gd and gd.grantedEffect)
		local entry = {
			name = gem.nameSpec or gem.name or "?",
			gemType = gd and gd.gemType or "?",
			gemFamily = gd and gd.gemFamily or "",
			tags = gd and gemTagList(gd.tags) or {},
			skillTypes = ge and skillTypeNames(ge.skillTypes) or {},
		}
		if gem.support then
			gf.supports[#gf.supports+1] = entry
		else
			-- 一组里可能有多个主动技能（1.0 允许把主动技能插进另一个技能的插槽）。
			-- 组的**主技能**取第一个（PoB2 的 gemList 把本组技能放最前），
			-- 其余记进 otherActiveSkills —— 如实记录，不覆盖、不猜。
			if gf.activeSkill then
				gf.otherActiveSkills[#gf.otherActiveSkills+1] = entry
			else
				gf.activeSkill = entry
			end
		end
	end
	report.groupFacts[#report.groupFacts+1] = gf
end

-- 2) allocMode 分布（0=两武器组共用 / 1=仅武器组1 / 2=仅武器组2）
report.allocModeFacts = { shared = {}, ws1 = {}, ws2 = {} }
for id, node in pairs(build.spec.allocNodes or {}) do
	local bucket = (node.allocMode == 1) and "ws1" or (node.allocMode == 2) and "ws2" or "shared"
	table.insert(report.allocModeFacts[bucket], { id = id, name = node.name or "?", dn = node.dn or "" })
end

-- 3) 珠宝改树证据（GGG 原版措辞 + PoB2 解析出的实际生效范围）
report.jewelFacts = {}
for slotName, slot in pairs(build.itemsTab.slots or {}) do
	if slot.selItemId and slot.selItemId ~= 0 and slotName:find("^Jewel") then
		local itm = build.itemsTab.items[slot.selItemId]
		local nodeId = tonumber(slotName:match("^Jewel (%d+)"))
		local jd = itm.jewelData or {}
		local rad = itm.jewelRadiusIndex
		local node = nodeId and build.spec.nodes[nodeId]
		local radiusAlloc, radiusNotable = 0, 0
		if node and node.nodesInRadius and rad and node.nodesInRadius[rad] then
			for nid in pairs(node.nodesInRadius[rad]) do
				local n = build.spec.nodes[nid]
				if n and n.alloc then
					radiusAlloc = radiusAlloc + 1
					if n.type == "Notable" then radiusNotable = radiusNotable + 1 end
				end
			end
		end
		-- resonance（keystone 半径）内已分配但未连接起点的节点数
		local ksAlloc, ksDisconnected = 0, 0
		if jd.fromNothingKeystone and build.spec.tree and build.spec.tree.keystoneMap then
			local ks = build.spec.tree.keystoneMap[jd.fromNothingKeystone]
			if ks and ks.nodesInRadius and rad and ks.nodesInRadius[rad] then
				for nid in pairs(ks.nodesInRadius[rad]) do
					local n = build.spec.nodes[nid]
					if n and n.alloc then
						ksAlloc = ksAlloc + 1
						if n.connectedToStart == false then ksDisconnected = ksDisconnected + 1 end
					end
				end
			end
		end
		-- 跨职业起点分配的节点数（Split Personality）：
		-- PoB2 的 AlternateClassStart 会把该职业起点当作 path 根，
		-- 故"该起点的 path 链上存在已分配节点"即代表该机制真实参与了分配。
		local altAlloc = 0
		if jd.alternateClassStart and build.spec.tree and build.spec.tree.classStartNodeNameMap then
			local sid = build.spec.tree.classStartNodeNameMap[jd.alternateClassStart]
			if sid then
				for _, n in pairs(build.spec.allocNodes or {}) do
					if n.path then
						for _, pid in ipairs(n.path) do
							if pid == sid then altAlloc = altAlloc + 1 break end
						end
					end
				end
			end
		end
		-- PoB2 原生标记：node.intuitiveLeapLikesAffecting —— 该节点的分配依赖
		-- "可脱离连接分配"类珠宝（PoB2 在 radius 内珠宝生效时填充此字段）
		local leapLike = {}
		for _, n in pairs(build.spec.allocNodes or {}) do
			if n.intuitiveLeapLikesAffecting then
				for _, an in ipairs(n.intuitiveLeapLikesAffecting) do
					local itemId = build.spec.jewels and build.spec.jewels[an.id]
					local item = itemId and build.itemsTab.items[itemId]
					if item and item.name == itm.name then
						leapLike[#leapLike+1] = { id = n.id, dn = n.dn or "", type = n.type }
					end
				end
			end
		end
		report.jewelFacts[#report.jewelFacts+1] = {
			slot = slotName, name = itm.name, baseName = itm.baseName,
			jewelRadiusIndex = rad, jewelRadiusLabel = itm.jewelRadiusLabel,
			fromNothingKeystone = jd.fromNothingKeystone or "",
			alternateClassStart = jd.alternateClassStart or "",
			timeLostRadiusOverride = jd.timeLostJewelRadiusOverride or 0,
			hasFuncList = jd.funcList ~= nil,
			radiusAllocatedNodes = radiusAlloc, radiusNotableNodes = radiusNotable,
			keystoneAllocatedNodes = ksAlloc, keystoneDisconnectedNodes = ksDisconnected,
			alternateStartAllocatedNodes = altAlloc,
			leapLikeAffectedNodes = leapLike,
		}
	end
end

-- 4) Mote 机制（美德壁垒 Mote）：技能 statSet 里出现 *MoteSkillCount 倍率
report.moteFacts = {}
for gi, sg in ipairs(build.skillsTab.socketGroupList or {}) do
	for _, gem in ipairs(sg.gemList or {}) do
		if not gem.support then
			local ge = gem.grantedEffect or (gem.gemData and gem.gemData.grantedEffect)
			local vars = {}
			if ge and ge.statSets then
				for _, ss in ipairs(ge.statSets) do
					for _, ml in pairs(ss.statMap or {}) do
						if type(ml) == "table" then
							for _, m in ipairs(ml) do
								if type(m) == "table" then
									for _, arg in ipairs(m) do
										if type(arg) == "table" and type(arg.var) == "string" and arg.var:find("Mote") then
											vars[#vars+1] = arg.var
										end
									end
								end
							end
						end
					end
				end
			end
			if #vars > 0 then
				table.sort(vars)
				report.moteFacts[#report.moteFacts+1] = { group = gi, skill = gem.nameSpec or "?", vars = vars }
			end
		end
	end
end

-- 5) 升华节点（ascendancy_override 判定依据）
report.ascendancyFacts = { nodes = {}, secondaryMapPresent = false }
for id, node in pairs(build.spec.allocNodes or {}) do
	if node.ascendancyName then
		table.insert(report.ascendancyFacts.nodes, { id = id, ascendancyName = node.ascendancyName, dn = node.dn or "", type = node.type })
	end
end
if build.spec.tree and build.spec.tree.secondaryAscendNameMap then report.ascendancyFacts.secondaryMapPresent = true end

--  导出 **PoB 原生 build XML**（PathOfBuilding2 形态）：
--   Modules/Build.lua:2746 buildMode:SaveDB -> {elem="PathOfBuilding2"} + Build 段 + 各 Tab 段
--   （Tree / Items / Skills / Config / Calcs / Import）-> common.xml.ComposeXML -> xmlText
--   这就是国际服角色在 poe.ninja 上那种 .build 文件（PoB/PoB2 一等公民格式）。
--  导出 PoB 原生 build：CN_EXPORT_XML = 完整文件路径；CN_EXPORT_BUILD = 输出目录（文件名用角色名）
local _xmlOut = os.getenv("CN_EXPORT_XML")
if (not _xmlOut) and os.getenv("CN_EXPORT_BUILD") then
    local _dir = os.getenv("CN_EXPORT_BUILD")
    -- 文件名用【角色名】（char_data.character.name），与 PoB 的命名习惯一致；
    -- 退化时用职业名。角色名可能是中文 -> 保留（PoB 支持 UTF-8 文件名）。
    local _nm = nil
    if data and data.character and data.character.name then _nm = tostring(data.character.name) end
    if (not _nm) or _nm == "" then _nm = (build and build.spec and build.spec.curClassName) or "build" end
    _xmlOut = _dir .. "/" .. _nm .. ".build"
end
if _xmlOut and build and build.SaveDB then
    local _ok, _txt = pcall(function() return build:SaveDB(_xmlOut) end)
    if _ok and _txt then
        local _f = io.open(_xmlOut, "wb")
        if _f then _f:write(_txt); _f:close() end
    else
        print("[XML] 导出失败: " .. tostring(_txt))
    end
end
--  闭环验证：把导出的 PoB 原生 XML **重新导入** PoB2，对比数值。
--   证明「国服角色 -> PoB 原生 build」这条链是通的（与国际服同一种文件）。
local _xmlIn = os.getenv("CN_IMPORT_XML")
if _xmlIn and build and build.LoadDB then
    local _f = io.open(_xmlIn, "rb")
    if _f then
        local _txt = _f:read("*a"); _f:close()
        local _ok = pcall(function() build:LoadDB(_txt, _xmlIn) end)
        if _ok then
            build.buildFlag = true
            runCallback("OnFrame")
            build.calcsTab:BuildOutput()
            local _e = build.calcsTab.mainEnv
            local _o = _e and _e.player and _e.player.output or {}
            local _mo = build.calcsTab.mainOutput or {}
            report.importedXml = {
                ok = true,
                life = _mo.Life, energyShield = _mo.EnergyShield, evasion = _mo.Evasion,
                armour = _mo.Armour, mana = _mo.Mana, spirit = _mo.Spirit,
                str = _o.Str, dex = _o.Dex, int = _o.Int,
                fireResist = _o.FireResist, coldResist = _o.ColdResist,
                lightningResist = _o.LightningResist, chaosResist = _o.ChaosResist,
                totalDPS = _mo.TotalDPS }
        else
            report.importedXml = { ok = false, error = "LoadDB 抛异常" }
        end
    end
end
_RAW_STDOUT:write(json.encode(report), "\n")
_RAW_STDOUT:flush()
