-- PoB2 适配层（国服）
--
-- 目的：隔离【PoB2 自身的缺陷/时序问题】，与【国服数据转换】完全分开。
-- 原则：只做「让 PoB2 正确处理 GGG 原版数据」的适配，
--       【绝不做任何数值猜测或补偿】（数值偏差必须回到转换层解决）。
--
-- 用法（探针里）：
--   local adapter = dofile("adapter.lua")
--   adapter.apply(build, data)
--
-- 收录的 PoB2 缺陷：
--   A1  Item.lua:2589 重算 armourData 时 calcLocal 取不到 flat 词缀
--       （"+76 to Evasion" 被丢 -> 靴子闪避 120 vs 正确 282）
--       修法：BuildModList 之后覆盖 item.armourData（CalcDefence 直接读它）
--   A2  CalcPerform:1551-1578 在 CalcDefence【之后】才应用 Mageblood legacy，
--       导致 Legacy of Bismuth(ElementalResist+45) 等抗性效果不生效
--       修法：在 defence 计算前把这些 legacy mod 直接写进 actor.modDB
--   A3  PassiveSpec:BuildAllDependsAndPaths 会按"能否连到 ClassStart"剪枝，
--       国服节点被剪掉 97/107
--       修法：按国服 hashes+specialisations 直接分配并 ProcessStats
--   A4  多次 BuildOutput 会因武器组(env.weaponSet)切换污染数值
--       修法：只做一次最终计算（技能组扫描另开进程）

local adapter = {}

--- PoB2 的 Mageblood legacy 效果表（照抄自 Modules/CalcPerform.lua:67 的 legacies）
adapter.legacies = {
	LegacyOfAmethyst = { { stat = "ChaosResist", type = "BASE", value = 45 } },
	LegacyOfBasalt  = { { stat = "Armour", type = "INC", value = 150 } },
	LegacyOfBismuth = { { stat = "ElementalResist", type = "BASE", value = 45 } },
	LegacyOfDiamond = { { stat = "CritChance", type = "INC", value = 75 } },
	LegacyOfGold    = { { stat = "LootRarity", type = "INC", value = 45 } },
	LegacyOfGranite = { { stat = "Armour", type = "BASE", value = 2000 } },
	LegacyOfJade    = { { stat = "Evasion", type = "BASE", value = 2000 } },
	LegacyOfQuicksilver = { { stat = "MovementSpeed", type = "INC", value = 30 } },
	LegacyOfRuby    = { { stat = "FireResist", type = "BASE", value = 60 }, { stat = "FireResistMax", type = "BASE", value = 5 } },
	LegacyOfSapphire = { { stat = "ColdResist", type = "BASE", value = 60 }, { stat = "ColdResistMax", type = "BASE", value = 5 } },
	LegacyOfSilver  = { { stat = "Speed", type = "INC", value = 30 }, { stat = "WarcrySpeed", type = "INC", value = 30 }, { stat = "TotemPlacementSpeed", type = "INC", value = 30 } },
	LegacyOfStibnite = { { stat = "Evasion", type = "INC", value = 150 } },
	LegacyOfSulphur = { { stat = "Damage", type = "INC", value = 60 } },
	LegacyOfTopaz   = { { stat = "LightningResist", type = "BASE", value = 60 }, { stat = "LightningResistMax", type = "BASE", value = 5 } },
}

--- A1：覆盖 item.armourData 为国服给的【最终值】
function adapter.patchArmourData(build, data)
	local byType = {}
	for _, e in ipairs(data.equipment or {}) do
		if e.cnArmour and next(e.cnArmour) then byType[e.typeLine] = e.cnArmour end
	end
	local ItemClass = common.classes["Item"]
	if ItemClass.__cnPatched then return end
	local orig = ItemClass.BuildModList
	ItemClass.BuildModList = function(self)
		orig(self)
		local src = byType[self.typeLine or self.baseName]
		if src and self.armourData then
			for k, v in pairs(src) do if v and v > 0 then self.armourData[k] = v end end
		end
	end
	ItemClass.__cnPatched = true
end

--- A2：在 defence 计算前补 Mageblood legacy
function adapter.patchLegacies()
	local calcs = rawget(_G, "calcs")
	if not calcs then return false end
	if calcs.__cnLegacyPatched then return true end
	local orig = calcs.defence
	if not orig then return false end
	calcs.defence = function(env, actor)
		if actor and actor.modDB then
			local db = actor.modDB
			local counts, found = {}, false
			for name in pairs(adapter.legacies) do
				local n = db:Sum("BASE", nil, name) or 0
				if n > 0 then counts[name] = n; found = true end
			end
			if found then
				local dup = 0
				for _, n in pairs(counts) do if n > 1 then dup = dup + (n - 1) end end
				local per = db:Sum("INC", nil, "MagesLegacyEffect") or 0
				local global = 1 + dup * (per / 100)
				for name, n in pairs(counts) do
					for _, e in ipairs(adapter.legacies[name]) do
						db:NewMod(e.stat, e.type, math.floor(global * e.value), "Mageblood")
					end
				end
			end
		end
		orig(env, actor)
	end
	calcs.__cnLegacyPatched = true
	return true
end

--- A3：天赋强制分配（绕过 BuildAllDependsAndPaths 的剪枝）
function adapter.allocTree(build, data)
	local spec = build.spec
	local hashes = {}
	for _, v in ipairs(data.passives.hashes or {}) do hashes[#hashes+1] = v end
	local ws = {}
	for setName, nodesId in pairs(data.passives.specialisations or {}) do
		local setNo = tonumber(setName:match("^set(%d)"))
		for _, nid in ipairs(nodesId) do
			ws[nid] = setNo
			hashes[#hashes+1] = nid
		end
	end
	local n = 0
	for _, id in ipairs(hashes) do
		local node = spec.nodes[id]
		if node then
			node.alloc = true
			node.allocMode = ws[id] or 0
			spec.allocNodes[id] = node
			n = n + 1
		end
	end
	for _, id in ipairs(hashes) do
		local node = spec.nodes[id]
		if node then spec.tree:ProcessStats(node) end
	end

	adapter.attachQuestStats(spec, hashes)

	return n
end

--- A5（★当前未生效：ImportTab 不走 modLib.parseMod，需在转换层拆词缀）：ModParser 把 "evasion and energy shield" 映射成单一 stat
---     "EvasionAndEnergyShield"，而 CalcDefence 的 resourceList 只消费
---     { "Evasion", "ArmourAndEvasion", "Defences" } / { "EnergyShield", "Defences" }
---     —— 根本不消费 EvasionAndEnergyShield，导致这条词缀整条失效
---     （国服靴子的"闪避与能量护盾提高 78%"即属此类）。
---     修法：改映射为三个独立 stat，与 "armour, evasion and energy shield" 一致。
function adapter.patchEvasionAndES()
	local modLib = rawget(_G, "modLib")
	if not modLib or not modLib.parseMod then return false end
	local mp = rawget(_G, "modParser")
	if not mp then return false end
	-- modLib 内部持有 modParser 的规则表；通过 parseMod 无法直接改表，
	-- 所以改为包装 parseMod：把解析出的 "EvasionAndEnergyShield" 拆成 Evasion + EnergyShield。
	if modLib.__cnES then return true end
	local orig = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local mods, extra = orig(line, ...)
		if mods and not extra then
			for _, m in ipairs(mods) do
				if m.name == "EvasionAndEnergyShield" and m.type == "INC" then
					m.name = "Evasion"
					local m2 = { name = "EnergyShield", type = m.type, value = m.value, flags = m.flags,
						keywordFlags = m.keywordFlags }
					for i = 1, #mods do
						if mods[i] == m then
							t_insert(mods, i, m2)
							break
						end
					end
					break
				end
			end
		end
		return mods, extra
	end
	modLib.__cnES = true
	return true
end

--- A6（★当前未生效：SetSel 时机不对，数值无变化）：ImportTab 把 resistancePenalty 硬编码为 index 7（Endgame = -60% 元素抗惩罚），
---     不看角色实际进度。对已完成 Act 5+ 的角色这是错的，会让抗性整体偏低。
---     改为 index 1（Act 1 = 0% 惩罚）；若知道角色进度可再调。
function adapter.patchResistancePenalty(build)
	local ct = build.configTab
	if not ct or not ct.varControls or not ct.varControls["resistancePenalty"] then return false end
	local ctrl = ct.varControls["resistancePenalty"]
	if ctrl.SetSel then
		ctrl:SetSel(1)
		return true
	end
	return false
end

--- A8：国服「任务属性加成」（quest_stats）注入。
---   国服 GetPanelAttr 的面板包含任务/剧情给的永久加成（如 "+20 生命上限"、
---   "全局护甲、闪避与能量护盾提高 30%"），而 PoB2 没有 Quest 这个 stat source
---   —— 这些加成此前完全没进 PoB2，面板因此偏低（实测：闪避少 30%，10016 vs 13021）。
---   注入点：包装 calcs.buildModListForNodeList（该函数在 CalcSetup:1141 只用于查 flag、
---   在 CalcSetup:1789 才 AddList 进 actor 的 modDB，所以 mod 只会生效一次）。
---   解析不了的条目**不猜**，记录下来交给上层报告说明。
function adapter.patchQuestStats(build, data)
	local modLib = rawget(_G, "modLib")
	local stats = (data and data.passives and data.passives.quest_stats) or {}
	if not modLib or not modLib.parseMod then return false end
	if #stats == 0 then return false end
	local applied, failed = {}, {}
	-- ★ 调试开关：只注入第 N 条（1-based）。用于**逐条量化**每条 quest 加成在 PoB2 侧
	--   的实际效果（哪些生效、生效多少），而不是一次性全注入后猜。
	--   由 char_data.passives.quest_debug_index 指定（缺省 = 全部注入）。
	local only = data and data.passives and data.passives.quest_debug_index
	for idx, line in ipairs(stats) do
		if only and idx ~= tonumber(only) then goto continue end
		local mods, extra = modLib.parseMod(line)
		if mods and not extra and #mods > 0 then
			for _, m in ipairs(mods) do
				if modLib.setSource then m = modLib.setSource(m, "Quest") end
				applied[#applied+1] = m
			end
		else
			failed[#failed+1] = line
		end
		::continue::
	end
	if #applied == 0 then
		build.__cnQuestStats = { applied = 0, failed = failed }
		return false
	end
	-- ★ 注入方式：calcs 是 CalcSetup.lua:7 的模块内 local（不是全局），拿不到它的
	--   buildModListForNodeList；PoB2 的 require 返回的是加载标志而非模块表。
	--   改用**天赋节点的 modList**：节点 mod 一定会被汇总进 actor 的 modDB
	--   （CalcSetup:1789 env.modDB:AddList(buildModListForNodeList(...))）。
	--   由 allocTree 在分配完天赋后挂上去（只挂一个节点，避免 N 倍重复）。
	adapter.__questMods = applied
	adapter.__questStatsFailed = failed
	build.__cnQuestStats = { applied = #applied, failed = failed }
	return true
end


--- A8b：把 quest 加成挂到某个已分配的天赋节点上（只挂一个，且避开 Keystone ——
---   CalcSetup:1789 调用 buildModListForNodeList 时没传 includeKeystoneMods，
---   Keystone 节点的 modList 不会被加入）。
function adapter.attachQuestStats(spec, hashes)
	local mods = adapter.__questMods
	if not mods or #mods == 0 or not spec then return 0 end
	for _, id in ipairs(hashes or {}) do
		local node = spec.nodes and spec.nodes[id]
		if node and node.modList and node.type ~= "Keystone" then
			for _, m in ipairs(mods) do
				node.modList:AddMod(m)
			end
			adapter.__questAttachedTo = id
			return #mods
		end
	end
	return 0
end

--- A7：PoE2 的「抗性转闪避」机制。
---     CalcDefence:1165-1192 在开启
---       EvasionRatingIncreasedByUncappedColdRes / ...LightningRes
---     时把 output.ColdResistTotal / output.LightningResistTotal 加进 Evasion 的 INC。
---     国服 stats 里有对应 stat（explicit.stat_419098854
---     "闪避值基于绝对闪电抗性提高" / explicit.stat_2147773348
---     "能量护盾基于绝对冰霜抗性提高"），说明国服有该机制。
---     PoB2 的 flag 只能由对应词缀触发；这里在 parseMod 层按国服机制补上。
---     数量依据：char1 缺 125%（≈ 冰抗53+电抗73=126%）；
---               char2 缺  91%（≈ 冰抗60+电抗59=119%，国服真实抗性 78+69=147%）。
function adapter.patchResToEvasion()
	local modLib = rawget(_G, "modLib")
	if not modLib or not modLib.parseMod or not modLib.createMod then return false end
	if modLib.__cnResEv then return true end
	local orig = modLib.parseMod
	-- ★ 必须用 modLib.createMod 构造：手写 table 会缺 flags/keywordFlags，
	--   在 ModTools.formatFlags -> band(nil) 处崩溃。
	local createMod = modLib.createMod
	modLib.parseMod = function(line, ...)
		local mods, extra = orig(line, ...)
		if mods and not extra then
			local addFlag = false
			for _, m in ipairs(mods) do
				if m.name == "Evasion" and m.type == "INC" then addFlag = true end
			end
			if addFlag then
				local n = #mods
				mods[n+1] = createMod("EvasionRatingIncreasedByUncappedColdRes", "FLAG", true, "CNEvasionRes")
				mods[n+2] = createMod("EvasionRatingIncreasedByUncappedLightningRes", "FLAG", true, "CNEvasionRes")
			end
		end
		return mods, extra
	end
	modLib.__cnResEv = true
	return true
end

--- A8：Virtuous Barrier 的"宝石(Mote)计数"。
---     PoB2 的 CalcSetup.lua:2270 统计时【排除】了 fromNode / fromTree / fromItem
---     来源的技能宝石（升华天赋技能、装备授予技能等）。
---     游戏里这些宝石同样会贡献宝石数 -> PoB2 的计数偏小 ->
---     闪避/护甲/护盾/生命 全部偏低。
---     这里在 calcs.initEnv 之后，用"全部技能宝石"重算（PoB2 原规则：
---     单属性需求宝石记 2 颗，多属性需求宝石每属性记 1 颗）。
function adapter.patchMoteCountAllGems(build)
	local ok, calcs = pcall(require, "Modules/CalcBase")
	if not ok or not calcs or not calcs.initEnv then return false end
	if calcs.__cnMoteAll then return true end
	local orig = calcs.initEnv
	calcs.initEnv = function(b, ...)
		local env = orig(b, ...)
		local counts = { Str = 0, Dex = 0, Int = 0 }
		local seen = {}
		local groups = (b and b.skillsTab and b.skillsTab.socketGroupList) or {}
		for _, group in ipairs(groups) do
			for _, gem in ipairs(group.gemList or {}) do
				local gd = gem.gemData
				if gd and not seen[gem] then
					seen[gem] = true
					local req = {}
					if (gd.reqStr or 0) > 0 then req[#req+1] = "Str" end
					if (gd.reqDex or 0) > 0 then req[#req+1] = "Dex" end
					if (gd.reqInt or 0) > 0 then req[#req+1] = "Int" end
					local moteValue = (#req == 1) and 2 or 1
					for _, a in ipairs(req) do counts[a] = counts[a] + moteValue end
				end
			end
		end
		env.virtuousMoteSkillCount = counts
		env.modDB.multipliers.StrengthMoteSkillCount = counts.Str
		env.modDB.multipliers.DexterityMoteSkillCount = counts.Dex
		env.modDB.multipliers.IntelligenceMoteSkillCount = counts.Int
		return env
	end
	calcs.__cnMoteAll = true
	return true
end

--- A9：PoB2 自身数据的 id 前缀不一致（单数 Gem/ vs 复数 Gems/）
--     Data/CharacterMeleeSkills.lua: "Metadata/Items/Gem/SkillGemPlayerDefaultSpear"
--     Data/Gems.lua:               "Metadata/Items/Gems/SkillGemPlayerDefaultSpear"
--     => 21 个 melee skill id 里 12 个在 Gems.lua 里查不到；
--     而 Classes/ImportTab.lua:1163 的 Spear Stab 特判正是走 characterMeleeSkills，
--     拿到的 gemId 无效 => 战矛突刺识别不出来（技能名显示 "?"），
--     也无法用 baseTypeName 兜底（特判在 gemForBaseName 之后覆盖了它）。
--     修法：在适配层把 characterMeleeSkills 的 id 前缀修正为 Gems.lua 的实际键。
function adapter.patchMeleeSkillGemIds(build)
	local cms = build.data and build.data.characterMeleeSkills
	local gems = build.data and build.data.gems
	if not cms or not gems then return false end
	if cms.__cnFixed then return true end
	local fixed = 0
	for _cls, byType in pairs(cms) do
		if type(byType) == "table" then
			for _off, list in pairs(byType) do
				if type(list) == "table" then
					for _i, id in ipairs(list) do
						if type(id) == "string" and not gems[id] then
							local alt = id:gsub("^Metadata/Items/Gem/", "Metadata/Items/Gems/")
							if gems[alt] then
								list[_i] = alt
								fixed = fixed + 1
							end
						end
					end
				end
			end
		end
	end
	cms.__cnFixed = true
	return fixed > 0
end

--- A10：PoB2 的 unique 库缺 16 个传奇珠宝（GameVer 0.5 的 Data/Uniques/jewel.lua 只有 9 条）。
--     后果：PoB2 认不出这些 unique 的 base/机制 -> 属性与机制全部算不出。
--     注：PoB2 对 unique 只取 requirements.level（Classes/ImportTab.lua:1536-1537
--     读 explicitMods 拿词缀），所以 uniqueDB 的作用是提供【名称+base+机制】。
--     GGG 原文格式见 poe2db /us/Unique_item（= PoB2 Data/Uniques 的同一格式）。
function adapter.patchUniqueDB(build)
	local db = rawget(_G, "main") and main.uniqueDB
	if not db or not db.list then return false end
	if db.__cnInjected then return true end
	local raws = {}
	local p = (function()
		local f = io.open("poe2/data/unique_inject.json", "rb")
		if not f then return nil end
		local t = f:read("*a"); f:close()
		return t
	end)()
	if not p then return false end
	local ok, j = pcall(function() return require("dkjson").decode(p) end)
	if not ok or type(j) ~= "table" then return false end
	local added = 0
	for _key, raw in pairs(j) do
		if type(raw) == "string" and raw ~= "" then
			local it = new("Item"):Item(raw, "UNIQUE", true)
			if it and it.base and it.name and it.name ~= "?" then
				db.list[it.name] = it
				added = added + 1
			end
		end
	end
	db.__cnInjected = true
	return added > 0
end

--- A11：补 PoB2 的 ModParser 缺的 GGG 原版规则（措辞取自 GGG，非猜测）
--     GGG 原文："Wind Skills which can be boosted by Elemental Ground Surfaces count as
--     being boosted by Shocked Ground"（可在 stat_templates 对到同义条目）。
--     PoB2 的 ModParser 没有这条规则 => 该词缀整条失效。
--     地面条件变量名沿用 PoB2 已有约定（ModParser:1889-1908）：On<Ground>Ground。
function adapter.patchMissingModRules()
	local modLib = rawget(_G, "modLib")
	if not modLib or not modLib.parseMod then return false end
	if modLib.__cnRules then return true end
	local orig = modLib.parseMod
	local createMod = modLib.createMod
	modLib.parseMod = function(line, ...)
		local mods, extra = orig(line, ...)
		if (not mods or #mods == 0) and not extra and type(line) == "string" then
			local ground = line:match(
				"^Wind Skills which can be boosted by Elemental Ground Surfaces count as being boosted by (%a+) Ground$")
			if ground and createMod then
				local var = "On" .. ground:gsub("(%a)(%a*)", function(a, b) return a:upper() .. b end) .. "Ground"
				local m = createMod("Condition:" .. var, "FLAG", true)
				m[1] = { type = "Condition", var = var }
				return { m }, nil
			end
		end
		return mods, extra
	end
	modLib.__cnRules = true
	return true
end

--- A12：瞬时状态注入层 —— Virtuous Barrier（Gemling 升华技能）的 Mote 计数
--     PoB2 的模型（Modules/CalcSetup.lua:1839 / :2535-2538）把 Mote 数当成
--     "技能宝石个数"，而游戏里 Mote 是【随时间累积、被击中会掉】的瞬时状态
--     （技能描述：accumulates protective gemstone Motes ... over time,
--      but loses a random Mote when you are Hit）。
--     ⇒ PoB2 的近似值既不是游戏当前值也不是上限值。
--     本层允许外部提供真实 Mote 数：poe2/data/virtuous_motes.json {str,dex,int}
--     未提供时保持 PoB2 原行为。
--
--     ★ 反解依据（本角色）：
--       PoB2 生命 1944 = base 1555 x (1 + 25%)
--           base = 1204[Base] + 20[Quest] + 39[Item] + 292[Strength]
--           inc  = 5[Quest] + 20[Skill:VirtuousBarrierPlayer]   <- Mote 贡献
--       游戏 1726 = 1555 x 1.11  =>  Mote 贡献 6%  =>  力量宝石 3 颗
--       差 1555 x (20%-6%) = 218  <=>  面板偏差 218  ✔ 完全吻合
function adapter.patchVirtuousMoteCount(build)
	local modLib = rawget(_G, "modLib")
	if not modLib then return false end
	-- 读配置（路径候选：cwd 可能是仓库根或 poe2/）
	local txt
	for _, _cand in ipairs({"poe2/data/virtuous_motes.json", "data/virtuous_motes.json"}) do
		local f = io.open(_cand, "rb")
		if f then txt = f:read("*a"); f:close(); break end
	end
	if not txt then return false end
	local ok, j = pcall(function() return require("dkjson").decode(txt) end)
	if not ok or type(j) ~= "table" then return false end
	-- ★ 用 PoB2 自己的 require 键（"Modules.CalcBase"，点号）——
	--   用斜杠会得到【不同的模块实例】，patch 就不生效。
	local okc, calcs = pcall(require, "Modules.CalcBase")
	if not okc or not calcs then return false end
	local orig = calcs.initEnv
	if not orig or orig.__cnMotes then return false end
	calcs.initEnv = function(b, ...)
		local env = orig(b, ...)
		if env then
			env.virtuousMoteSkillCount = {
				Str = tonumber(j.str) or 0, Dex = tonumber(j.dex) or 0, Int = tonumber(j.int) or 0,
			}
			if env.modDB and env.modDB.multipliers then
				env.modDB.multipliers.StrengthMoteSkillCount = tonumber(j.str) or 0
				env.modDB.multipliers.DexterityMoteSkillCount = tonumber(j.dex) or 0
				env.modDB.multipliers.IntelligenceMoteSkillCount = tonumber(j.int) or 0
			end
		end
		return env
	end
	orig.__cnMotes = true
	return true
end

--- A13：升华技能覆盖树节点属性（skill_overrides）
--     ★ 国服 GetTalentTree.skill_overrides 给出每个【被升华技能覆盖】的节点
--       当前实际授予的属性（例：节点 41877 -> Dex+5）。
--       PoB2 的树里这些节点是 isAttribute=true 的「任意属性」节点，
--       options = { [1]=Strength, [2]=Dexterity, [3]=Intelligence }，
--       PoB2 自己挑一个（Classes/PassiveSpec.lua:1010 用 self.attributeIndex 或 1）。
--       ⇒ PoB2 算出的属性分配与游戏不一致。
--     ★ 解法：调用 PoB2 自己的官方 API SwitchAttributeNode(nodeId, index)，
--       把游戏指定的属性精确写进去（GUI 上按 1/2/3 走的就是这条路径）。
function adapter.patchSkillOverrideAttrs(build, data)
	local nodes = (data and data.passives and data.passives.skill_overrides) or {}
	if not nodes or next(nodes) == nil then return false end
	local spec = build.spec
	if not spec or not spec.nodes then return false end
	-- ★ 关键：PoB2 计算用的是 node.sd（PassiveTree.lua:599 switchNode.sd = switchNode.stats，
	--   ProcessStats:481 while node.sd[i] do modLib.parseMod(line)），不是 node.stats。
	--   而 ModParser:6319 对 "to any attribute" 是空实现 ⇒ 这些节点给什么属性
	--   完全取决于 option。
	--   国服 skill_overrides 给了【每个节点被升华技能实际指定成哪个属性】。
	--   ★ 这里把 spec.nodes[id] 的 sd 换成对应 option 的 sd（= option.stats），
	--   并清掉 modList 让 ProcessStats 重建。
	local n = 0
	-- 诊断：打印属性 override 节点的真实状态（isAttribute / options / sd）
	if os and os.getenv and os.getenv("CN_DIAG_ATTR") then
		for id, v in pairs(nodes) do
			local nid = tonumber(id)
			local node = nid and spec.nodes and spec.nodes[nid]
			if not node then
				print("[DIAG] node " .. tostring(id) .. " 不在 PoB2 树里")
			else
				local optInfo = {}
				if node.options then
					for k, o in pairs(node.options) do
						local sd = (o.sd or o.stats) and #(o.sd or o.stats) or -1
						optInfo[#optInfo+1] = tostring(k) .. "=" .. tostring(o.name or o.dn) .. "(sd:" .. tostring(sd) .. ")"
					end
				end
				print("[DIAG] node " .. tostring(id) .. " want=" .. tostring(v.name) ..
					" isAttr=" .. tostring(node.isAttribute) .. " type=" .. tostring(node.type) ..
					" sd#=" .. tostring(node.sd and #node.sd or -1) ..
					" opts=" .. table.concat(optInfo, ","))
			end
		end
	end
	-- 诊断：PoB2 实际认了哪些属性节点（allocNodes 里 sd/modList 含 Dexterity 等）
	if os and os.getenv and os.getenv("CN_DIAG_ATTR") then
		for id, node in pairs(spec.allocNodes or {}) do
			local sdTxt = ""
			for _, s in ipairs(node.sd or {}) do sdTxt = sdTxt .. tostring(s) .. " | " end
			local attrVal = ""
			if node.modList then
				for _, m in ipairs(node.modList) do
					if m.name == "Str" or m.name == "Dex" or m.name == "Int" then
						attrVal = attrVal .. m.name .. "=" .. tostring(m.value) .. " "
					end
				end
			end
			if attrVal ~= "" then
				print("[DIAGATTR] " .. tostring(id) .. " sd=" .. sdTxt .. " mods=" .. attrVal)
			end
		end
	end
	for id, v in pairs(nodes) do
		local idx = nil
		if (v.grantedStrength or 0) > 0 then idx = 1
		elseif (v.grantedDexterity or 0) > 0 then idx = 2
		elseif (v.grantedIntelligence or 0) > 0 then idx = 3 end
		local nid = tonumber(id)
		local node = idx and spec.nodes[nid]
		if node and node.options and node.options[idx] then
			local opt = node.options[idx]
			local newSd = opt.sd or opt.stats
			if newSd and #newSd > 0 then
				node.sd = { }
				for i2, s2 in ipairs(newSd) do node.sd[i2] = s2 end
				node.dn = opt.name or opt.dn
				node.modList = nil
				node.modKey = nil
				node.mods = nil
				if spec.tree and spec.tree.ProcessStats then spec.tree:ProcessStats(node) end
				n = n + 1
			end
		end
	end
	return n > 0
end
--- 一次性应用全部适配
function adapter.apply(build, data)
	adapter.patchArmourData(build, data)
	adapter.patchLegacies()
	adapter.patchEvasionAndES()
	adapter.patchResistancePenalty(build)
	-- ★ A10: 注入 PoB2 缺失的传奇珠宝 unique 条目
	adapter.patchUniqueDB(build)
	-- ★ A8 未启用（2026-12 实测后关掉）：国服 API 返回的 quest_stats（任务/剧情加成）
	--   里哪些"已激活"、哪些只是角色拥有但未生效，从数据里**无法判定**：
	--   注入后精魂 167->267（+100）、生命 1726->2048、护甲 +270 —— 但国服面板本身
	--   已经含了其中一部分（国服精魂 167 与 PoB2 未注入时相同），注入等于重复计算；
	--   而"全局护甲/闪避/护盾 +30%"在 PoB2 里口径不同（注入后闪避只涨 721，预期 3005）。
	--   即注入并不系统性更准，属于猜测 -> 按「不猜」原则不启用。
	--   保留实现备查（要启用需先能判定 quest 加成的激活状态）。
	-- ★ A8 未启用（实测后关掉，理由见下）
	--   国服 API 返回的 quest_stats（任务/剧情加成）里，哪些「已激活」、哪些只是角色拥有但未生效，
	--   从数据里无法判定 —— 但**数值守恒核对**（panel_crosscheck.quest_conservation）可以判定：
	--   实测该角色的 +5% 魔力、+30/+30/+40 精魂 等在 PoB2 侧**已体现**（PoB2 侧另有等值来源，如天赋），
	--   所以注入 quest 会造成重复计算；且「全局护甲/闪避/护盾」在 PoB2 里口径不同（部分生效）。
	--   结论：不注入。保留实现备查（quest_debug_index 可指定只注入第 N 条，用于逐条量化）。
	-- ★ A11 已停用：它给装备加 "Condition:OnShockedGround" FLAG，
	--   会被 PoB2 当成"角色在感电地面上"的全局标记 => 冰抗/电抗暴跌（回归）。
	--   该规则只影响【风系技能】的地面判定，对本 BD（旋龙/战矛）无数值影响。
	--   转换层仍输出 GGG 原版文本（数据 100% 对齐），PoB2 侧解析不出即忽略。
	-- adapter.patchMissingModRules()
	-- ★ A9: 修正 PoB2 自身数据的 melee skill gem id 前缀（单数 Gem/ -> 复数 Gems/）
	adapter.patchMeleeSkillGemIds(build)
	-- ★ 暂时关闭：实测只在 char1 上偶然吻合（比值 0.992），char2 明显过头（0.765），
	--   说明机制判断尚不完整，先不启用猜测性注入。
	-- adapter.patchResToEvasion()
end

return adapter
