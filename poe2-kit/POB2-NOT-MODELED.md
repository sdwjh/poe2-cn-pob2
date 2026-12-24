# POB2-NOT-MODELED — PoB2 不建模词缀声明清单

> 本清单是闸门 G3（数值一致）与 G2（数据完整 B 项）的**显式豁免依据**：
> 词缀若被判「PoB2 无此规则」，先查本清单；在清单内则不计入失败，
> 改为在 verify_all.json 列 `declared_not_modeled` 清单（供核对，不拦流程）。
> 清单不在 allPass 判定路径上——它只是「不计入失败」的项的核对清单，不是豁免通道。

**防放水规则**：每条必须有可追溯依据（PoB2 源码文件名 + 行号或搜索关键词）。
查不清依据的，不得进清单，留在 G3 红里。清单条目数应远小于总词缀数。

- 声明日期：2026-11-30
- PoB2 版本：target `0_1` / tree `0_5`（依据 `poe2-engine/PoE2Game/GameVersions.lua`：`liveTargetVersion = "0_1"`、`latestTreeVersion = "0_5"`）
- 当前条目数：16（1.0 新角色实测；每条含 PoB2 源码追溯依据）

---

## 1. 羁绊：每级 +1 生命上限（Helm/runeMods）

- 词缀原文（CN）：`[ShamanOnlyMods|羁绊]： 每级 +1 生命上限`
- GGG stat id：无（CN 羁绊行是国服客户端显示文本，不在 stat id 配对通道里）
- 归属：**PoB2 能力边界（不是转换错误）**——该效果 PoB2 建模，但建模路径是**雕纹 bonded**，不是装备词缀。
- 可追溯依据：
  - `Data/ModRunes.lua:7784-7794`：`["Legacy of Greymake"]` → `["helmet"]` → `bonded = {` → `"+1 Maximum Life per Level"`（效果在雕纹条目的 bonded 表里）；
  - `Data/TradeSiteStats.lua:34453`：`["text"] = "Bonded: # Maximum Life per Level"`（trade 侧以 `Bonded:` 前缀存在）；
  - `Classes/Item.lua:1134-1135`：`-- Bonded is display text, not modifier syntax; known rune lines are rebuilt below.` + `if modLine.rune and not modLine.disabled and line:match("^Bonded:%s+") then`（PoB2 明确把 Bonded 行当显示文本，词缀由雕纹条目重建）；
  - `Classes/Item.lua:1554-1555`：`if slotMod.bonded then` → `for _, modLine in ipairs(slotMod.bonded)`（重建路径）。
- 转换器侧：`wegame_to_char_data.py` 的 `SKIP_BONDED_LINES = True` 已按设计剔除羁绊行（效果由插槽雕纹经 ModRunes 提供）；`mod_translator.py` 的 `UNSUPPORTED` 已含 `^每级 \+1 生命上限$`。
- 结论：CN 羁绊行不是 PoB2 的装备词缀，G3 按装备词缀口径比对必然找不到它。

## 2. 羁绊：召唤生物命令技能冷却回复（Offhand/runeMods）

- 词缀原文（CN）：`[ShamanOnlyMods|羁绊]： [Minion|召唤生物]的[Command|命令]技能的[CooldownRecovery|冷却回复速度]提高 30%`
- GGG stat id：无（同上，CN 羁绊行是显示文本）
- 归属：**PoB2 能力边界（不是转换错误）**——效果建模在雕纹 bonded 路径，不是装备词缀。
- 可追溯依据：
  - `Data/ModRunes.lua:9467-9492`：`["Rabbit Idol"]` → `["sceptre"]` → `bonded = {` → `"Minions have 30% increased Cooldown Recovery Rate for Command Skills"`；
  - `Classes/Item.lua:1134-1135` / `:1554-1555`（Bonded 显示文本 + 雕纹重建，同上）。
- 转换器侧：`SKIP_BONDED_LINES = True` 已剔除。

## 3. 羁绊：风暴技能上限 +1（BodyArmour/runeMods）

- 词缀原文（CN）：`[ShamanOnlyMods|羁绊]： [Storm|风暴]技能的[Limit|上限] +1`
- GGG stat id：无（同上）
- 归属：**PoB2 能力边界（不是转换错误）**——效果建模在雕纹 bonded 路径，不是装备词缀。
- 可追溯依据：
  - `Data/ModRunes.lua:9094-9105`：`["Idol of Maxarius"]` → `["body armour"]` → `bonded = {` → `"Storm Skills have +1 to Limit"`；
  - `Data/TradeSiteStats.lua:35483`：`["text"] = "Bonded: Storm Skills have +# to Limit"`；
  - `Classes/Item.lua:1134-1135` / `:1554-1555`（同上）。
- 转换器侧：`SKIP_BONDED_LINES = True` 已剔除。

## 4. 攻击速度降低 5%（Gloves/explicitMods，负数词缀）

- 词缀原文（CN）：`[Attack|攻击]速度降低 5%`
- GGG stat id：无（tradeable stat 清单未定义该措辞，无 stat id 可配）
- 归属：**PoB2 能力边界（不是转换错误）**——GGG 的 tradeable stat 清单不含「reduced/less Attack Speed」stat。
- 可追溯依据：
  - `Data/TradeSiteStats.lua`：搜索 `reduced Attack Speed` / `less Attack Speed` / `slower.*attack` = **0 命中**；对照 `:1133` `["text"] = "#% increased Attack Speed"`（`Attack Speed` 共 70 命中，全部是 increased 系列，无 reduced/less 变体）；
  - `Modules/ModParser.lua:770`：`["attack speed"] = { "Speed", flags = ModFlag.Attack }` + `:65`：`["^(%d+)%% reduced"] = "RED"`——解析器侧有通用规则，但 trade stat 通道没有这个 stat id，词典（按 stat id 配对 CN↔EN）必然无对。
- 结论：转换器 `translate=None` 是设计行为（不猜）；根因在 PoB2 的 trade stat 数据未定义，不在转换层。

## 5. 在场范围降低 31%（Weapon2/explicitMods，负数词缀）

- 词缀原文（CN）：`[Presence|在场]范围降低 31%`
- GGG stat id：无（tradeable stat 清单未定义 reduced/less 变体）
- 归属：**PoB2 能力边界（不是转换错误）**——tradeable stat 清单只有 increased 变体。
- 可追溯依据：
  - `Data/TradeSiteStats.lua`：搜索 `reduced Presence` / `less Presence` = **0 命中**；对照 `:2408` `["text"] = "#% increased Presence Area of Effect"`（`Presence Area` 共 10 命中，全部 increased，无 reduced/less 变体）；
  - `Modules/ModParser.lua:660-661`：`["presence area of effect"] = "PresenceArea"`、`["presence radius"] = "PresenceRadius"`——解析器侧有关键词，但 trade stat 通道无 reduced 变体 stat id。

## 6. 可以免疫点燃（Flask/utilityMods，utility 词缀）

- 词缀原文（CN）：`可以免疫[Ignite|点燃]`
- GGG stat id：无（tradeable stat 清单完全没有 ignite 免疫 stat）
- 归属：**PoB2 能力边界（不是转换错误）**——tradeable stat 清单不含 ignite 免疫。
- 可追溯依据：
  - `Data/TradeSiteStats.lua`：搜索 `ignite`（不区分大小写）= **0 命中**（trade 侧完全没有点燃免疫类 stat）；
  - `Modules/ModParser.lua:5265`：`["cannot be ignited"] = { flag("IgniteImmune"), }`——解析器侧有规则，但 trade stat 通道无此 stat id，词典无对；
  - 对照先例：`mod_translator.py` 的 `FALLBACKS` 已有同型处理 `^可以免疫\[Freeze\|冻结\]$` → `immunity to freeze`（依据 `ModParser.lua:5262`）——那是**词典补条**路径，属另一改动，不在本声明范围。

## 7. 使用该武器击中时必定点燃满血目标（Weapon/explicitMods，1.0 新传奇「欧罗的贡品」）

- 词缀原文（CN）：`使用该[MartialWeapon|武器][Hit|击中]时必定[Ignite|点燃]满血目标`
- GGG stat id：`explicit.stat_157422034`（英文原文 `Hits with this Weapon always Ignite targets that are on Full Life`）
- 归属：**PoB2 数据边界（不是转换错误）**——英文原文在引擎里，但 PoB2 的 ModParser 没有这条词缀行的规则，解析结果是「只有显示文本、没有 stat」。
- 可追溯依据：
  - `Data/ModCache.lua:8538`：`c["Hits with this Weapon always Ignite targets that are on Full Life"]={nil,"Hits with this Weapon always Ignite targets that are on Full Life "}`——**无 stat**（对比有效果的条目写法是 `{{...name=...}}`）；
  - `Modules/ModParser.lua`：搜索 `with this weapon always ignite` 只命中 `:3585` `["hits with this weapon always ignite, freeze, and shock"]`（整串三合一那一支），没有「单条 always ignite」的规则；
  - `Data/ModItemExclusive.lua:6317`：`["UniqueLocalIgniteOnFullLife1"] = { affix = "", "Hits with this Weapon always Ignite targets that are on Full Life", ... }`——unique 专属词缀，英文原文在引擎里。
- 结论：**该条对 Infernal Step 的点燃伤害贡献不计入 PoB2 的 DPS 数字**（数值会偏低）。

## 8. 击败敌人时有 30% 的几率获得一点充能（Flask/explicitMods，真银咒符）

- 词缀原文（CN）：`击败敌人时有 30% 的几率获得一点充能`
- GGG stat id：`explicit.stat_828533480`（英文原文 `#% Chance to gain a charge when you kill an enemy`）
- 归属：**PoB2 数据边界（不是转换错误）**——PoB2 的 ModParser 只有一条「chance to gain」的 catch-all FLAG，没有「击杀获得充能」这条规则。
- 可追溯依据：
  - `Data/ModCache.lua`：同族文本 `c["23% Chance to gain a charge when you kill an enemy"]={nil,"a charge  "}`——**无 stat**（只留下 "a charge" 这段显示文本）；
  - `Modules/ModParser.lua:92`：`["^([%+%-]?%d+)%% chance to gain "] = "FLAG"`——catch-all，吃成一个无效果的 FLAG，没有 charge-on-kill 的具体规则；
  - `Data/TradeSiteStats.lua`：`explicit.stat_828533480` 的 CN 文案是「击败敌人时有 #% 的几率获得一个**能量球**」，国服物品文本写的是「获得一点**充能**」——措辞不同，按 stat id 配对查不到。
- 结论：该咒符的充能获取收益不计入 PoB2 计算。

## 9. 镶嵌宝石（Weapon/implicitMods，1.0「镶嵌宝石」基底隐式）

- 词缀原文（CN）：`[Bejewelled|镶嵌宝石]`
- GGG stat id：`implicit.stat_3776010149`（英文原文 `Bejewelled`）
- 归属：**PoB2 数据边界（不是转换错误）**——GGG 侧这条本身就是「哑 stat」（GGG 用它标记「可镶宝石」的基底），PoB2 没有对应的建模路径。
- 可追溯依据：
  - `Data/ModCache.lua:6668`：`c["Bejewelled"]={nil,"Bejewelled "}`——**无 stat**；
  - `Data/ModItemExclusive.lua:213`：`["SwordImplicitBejewelledDummyStat1"] = { affix = "", "Bejewelled", ... }`——GGG 自己的条目名就写着 `DummyStat`；
  - `Classes/` 全目录搜索 `Bejewelled` = **0 命中**——PoB2 没有「按镶入宝石数量给加成」这条机制的建模代码。
- 结论：「每镶 1 颗红玉额外给 X% 物理伤害转火焰」这类按宝石数量叠加的效果**不计入 PoB2 计算**。

---

## 机器可读清单（闸门据此放行）

```json
{
 "declared_at": "2026-11-30",
 "pob2_version": "target 0_1 / tree 0_5 (GameVersions.lua: liveTargetVersion='0_1', latestTreeVersion='0_5')",
 "entries": [
  {
   "cn": "每[Ignite|点燃] 1 个敌人，则受到 120 [Fire|火焰]伤害",
   "cn_template": "每[Ignite|点燃] N 个敌人，则受到 N [Fire|火焰]伤害",
   "stat_id": null,
   "attribution": "PoB2 边界：EyeOfInnocenceSelfDamage 只有 baseDamage，没有「按点燃敌人数叠乘」的计数",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":3663 [take (%d+) (.+) damage when you ignite an enemy]",
     "note": "解析得到 EyeOfInnocenceSelfDamage {baseDamage, damageType}，只有伤害值，没有按敌人数计数的字段"
    },
    {
     "file": "Data/ModCache.lua",
     "where": ":10130 c[Take 100 Fire Damage when you Ignite an Enemy]",
     "note": "GGG 原版措辞里没有「每 N 个敌人」的计数；国服 1.0 改成了按敌人数叠乘且数值不同（120）"
    }
   ],
   "declared_at": "2026-12-24"
  },
  {
   "cn": "[Attack|攻击]速度降低 5%",
   "cn_template": "[Attack|攻击]速度降低 N%",
   "stat_id": null,
   "attribution": "PoB2 数据边界：tradeable stat 未定义（负数词缀）",
   "evidence": [
    {
     "file": "Data/TradeSiteStats.lua",
     "where": "search 'reduced Attack Speed|less Attack Speed' = 0 hits",
     "note": "对照 :1133 '#% increased Attack Speed'（70 命中全 increased）"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": ":770 ['attack speed'] keyword; :65 ['^(%d+)%% reduced'] = 'RED'",
     "note": "解析器侧可解析，但 trade stat 通道无此 stat id -> 词典无对"
    }
   ],
   "declared_at": "2026-11-30"
  },
  {
   "cn": "[Presence|在场]范围降低 31%",
   "cn_template": "[Presence|在场]范围降低 N%",
   "stat_id": null,
   "attribution": "PoB2 数据边界：tradeable stat 未定义（负数词缀，仅 increased 变体存在）",
   "evidence": [
    {
     "file": "Data/TradeSiteStats.lua",
     "where": "search 'reduced Presence|less Presence' = 0 hits",
     "note": "对照 :2408 '#% increased Presence Area of Effect'（10 命中全 increased）"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": ":660-661 presence area of effect/presence radius",
     "note": "解析器侧有关键词，但 trade stat 通道无 reduced 变体"
    }
   ],
   "declared_at": "2026-11-30"
  },
  {
   "cn": "可以免疫[Ignite|点燃]",
   "cn_template": "可以免疫[Ignite|点燃]",
   "stat_id": null,
   "attribution": "PoB2 数据边界：tradeable stat 未定义（utility 词缀，trade 侧无 ignite 免疫）",
   "evidence": [
    {
     "file": "Data/TradeSiteStats.lua",
     "where": "search 'ignite' (case-insensitive) = 0 hits",
     "note": "trade 侧完全没有点燃免疫类 stat"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": ":5265 ['cannot be ignited'] = flag('IgniteImmune')",
     "note": "解析器侧有规则，但 trade stat 通道无此 stat id -> 词典无对"
    }
   ],
   "declared_at": "2026-11-30"
  },
  {
   "cn": "[ShamanOnlyMods|羁绊]： 每级 +1 生命上限",
   "cn_template": "[ShamanOnlyMods|羁绊]： 每级 +N 生命上限",
   "stat_id": null,
   "attribution": "PoB2 能力边界：效果建模在雕纹 bonded 路径，CN 羁绊行不是装备词缀",
   "evidence": [
    {
     "file": "Data/ModRunes.lua",
     "where": ":7784-7794 ['Legacy of Greymake'] -> ['helmet'] -> bonded = { '+1 Maximum Life per Level' }",
     "note": "效果在雕纹 bonded 表"
    },
    {
     "file": "Data/TradeSiteStats.lua",
     "where": ":34453 'Bonded: # Maximum Life per Level'",
     "note": "trade 侧以 Bonded: 前缀存在"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":1134-1135 'Bonded is display text, not modifier syntax'; :1554-1555 slotMod.bonded 重建",
     "note": "PoB2 明确不把 Bonded 行当装备词缀"
    }
   ],
   "declared_at": "2026-11-30"
  },
  {
   "cn": "[ShamanOnlyMods|羁绊]： [Minion|召唤生物]的[Command|命令]技能的[CooldownRecovery|冷却回复速度]提高 30%",
   "cn_template": "[ShamanOnlyMods|羁绊]： [Minion|召唤生物]的[Command|命令]技能的[CooldownRecovery|冷却回复速度]提高 N%",
   "stat_id": null,
   "attribution": "PoB2 能力边界：效果建模在雕纹 bonded 路径，CN 羁绊行不是装备词缀",
   "evidence": [
    {
     "file": "Data/ModRunes.lua",
     "where": ":9467-9492 ['Rabbit Idol'] -> ['sceptre'] -> bonded = { 'Minions have 30% increased Cooldown Recovery Rate for Command Skills' }",
     "note": "效果在雕纹 bonded 表"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":1134-1135 / :1554-1555",
     "note": "Bonded 显示文本 + 雕纹重建"
    }
   ],
   "declared_at": "2026-11-30"
  },
  {
   "cn": "[ShamanOnlyMods|羁绊]： [Storm|风暴]技能的[Limit|上限] +1",
   "cn_template": "[ShamanOnlyMods|羁绊]： [Storm|风暴]技能的[Limit|上限] +N",
   "stat_id": null,
   "attribution": "PoB2 能力边界：效果建模在雕纹 bonded 路径，CN 羁绊行不是装备词缀",
   "evidence": [
    {
     "file": "Data/ModRunes.lua",
     "where": ":9094-9105 ['Idol of Maxarius'] -> ['body armour'] -> bonded = { 'Storm Skills have +1 to Limit' }",
     "note": "效果在雕纹 bonded 表"
    },
    {
     "file": "Data/TradeSiteStats.lua",
     "where": ":35483 'Bonded: Storm Skills have +# to Limit'",
     "note": "trade 侧以 Bonded: 前缀存在"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":1134-1135 / :1554-1555",
     "note": "Bonded 显示文本 + 雕纹重建"
    }
   ],
   "declared_at": "2026-11-30"
  },
  {
   "cn": "[Evasion|闪避值]的 48% 同样提供[Chaos|混沌伤害]减免",
   "cn_template": "[Evasion|闪避值]的 N% 同样提供[Chaos|混沌伤害]减免",
   "stat_id": null,
   "attribution": "PoB2 数据边界：ModParser 只有护甲那一支，缺 Evasion 到混沌这一支",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":2626 ['%+?(%d+)%% of armour also applies to (%a+) damage']（只有护甲这一支）",
     "note": "同一条鞋的护甲变体 +45% of Armour also applies to Chaos Damage 能翻译成功，差的就是 Evasion 这一支"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": "search 'PercentEvasion' = 0 命中",
     "note": "PoB2 0.25.0 全库没有 Evasion 相关的 applies-to 规则"
    },
    {
     "file": "Data/Uniques/boots.lua",
     "where": "search 'Duskblight' = 0 命中",
     "note": "该词缀出自 1.0 新传奇 Duskblight（幽暗凋零），PoB2 未收录该传奇"
    }
   ],
   "declared_at": "2026-12-13"
  },
  {
   "cn": "[ParriedDebuff|被招架]额外持续 +1 秒",
   "attribution": "PoB2 数据边界：1.0 招架（Parry）机制的词缀行没有解析规则（只有同名 stat）",
   "evidence": [
    {
     "file": "Data/ModCache.lua",
     "where": "L9251 'Parried Debuff lasts for an additional +1 second'",
     "note": "词条原文在引擎里，但只是缓存条目"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": "L519 ['parried debuff duration'] = 'ParryDebuffDuration'",
     "note": "只有 stat 名映射，没有这条词缀行的规则 -> 解析不出来"
    }
   ],
   "declared_at": "2026-12-14"
  },
  {
   "cn": "被敌人[Hit|击中]时产生 1 点[Glory|荣耀]",
   "attribution": "PoB2 数据边界：1.0 荣耀（Glory）机制没有词缀行解析规则",
   "evidence": [
    {
     "file": "Data/ModItemExclusive.lua",
     "where": "L142 'Generate 1 Glory when Hit by an Enemy'",
     "note": "英文原文在引擎里"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": "search 'Glory' = 0 命中",
     "note": "解析器里没有任何 Glory 规则"
    }
   ],
   "declared_at": "2026-12-14"
  },
  {
   "cn": "每当你[Consume|消耗]一个[Charges|狂怒球]，获得 1 点[DaressosDance|德瑞索之舞]",
   "attribution": "PoB2 数据边界：1.0 德瑞索之舞（Daressos Dance）机制没有词缀行解析规则",
   "evidence": [
    {
     "file": "Data/ModItemExclusive.lua",
     "where": "L1900 \"Gain 1 Daresso's Dance whenever you Consume a Frenzy Charge\"",
     "note": "英文原文在引擎里"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": "search 'Daresso' = 0 命中",
     "note": "解析器里没有 Daresso 规则"
    }
   ],
   "declared_at": "2026-12-14"
  },
  {
   "cn": "受到[Hit|击中]的伤害时，失去 1 点[DaressosDance|德瑞索之舞]",
   "attribution": "PoB2 数据边界：1.0 德瑞索之舞（Daressos Dance）机制没有词缀行解析规则",
   "evidence": [
    {
     "file": "Data/ModItemExclusive.lua",
     "where": "L1901 \"Lose 1 Daresso's Dance when you take damage from a Hit\"",
     "note": "英文原文在引擎里"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": "search 'Daresso' = 0 命中",
     "note": "解析器里没有 Daresso 规则"
    }
   ],
   "declared_at": "2026-12-14"
  },
  {
   "cn": "每有 5% 的几率[Deflect|偏转]该[Hit|击中]，+5% 的[Armour|护甲]同样作用于[ElementalDamage|元素伤害]",
   "attribution": "PoB2 数据边界：护甲作用于元素伤害的基础规则有，但「按偏转几率」这个变体没有",
   "evidence": [
    {
     "file": "Data/ModCache.lua",
     "where": "L1327 '+5% of Armour also applies to Elemental Damage per 5% Chance to Deflect that Hit'",
     "note": "英文原文在引擎里"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": "L359 ['armour also applies to elemental damage']",
     "note": "只有基础规则，没有 per X% Chance to Deflect 的变体"
    }
   ],
   "declared_at": "2026-12-14"
  },
  {
   "cn": "副手装备时，迅猛突刺[Hit|击中]时会施加[ParriedDebuff|被招架]\n主手装备时，[Hit|击中]时不会移除[ParriedDebuff|被招架][Debuff|减益]\n主手装备时，所有[Hit|击中]均视作[Consume|消耗]了[ParriedDebuff|被招架][Debuff|减益]",
   "attribution": "PoB2 数据边界：这条 1.0 招架机制词缀在引擎里连英文原文都没有",
   "evidence": [
    {
     "file": "Data/ModCache.lua",
     "where": "search 'Parried Debuff' + 'off hand' = 0 命中",
     "note": "引擎的 ModCache 里没有这条词缀"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": "search 'Parried Debuff' = 0 命中（只有 stat 名）",
     "note": "解析器也没有这条词缀行"
    }
   ],
   "declared_at": "2026-12-14"
  },
  {
   "cn": "使用该[MartialWeapon|武器][Hit|击中]时必定[Ignite|点燃]满血目标",
   "cn_template": "使用该[MartialWeapon|武器][Hit|击中]时必定[Ignite|点燃]满血目标",
   "stat_id": "explicit.stat_157422034",
   "attribution": "PoB2 数据边界：ModCache 里这条只有显示文本、没有 stat（点燃伤害不计入 DPS）",
   "evidence": [
    {
     "file": "Data/ModCache.lua",
     "where": ":8538 c[\"Hits with this Weapon always Ignite targets that are on Full Life\"]={nil,...}",
     "note": "无 stat —— 对比有效果的条目写法是 {{...name=...}}"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": "search 'with this weapon always ignite' 只命中 :3585 ['hits with this weapon always ignite, freeze, and shock']",
     "note": "没有单条 always ignite 的规则"
    },
    {
     "file": "Data/ModItemExclusive.lua",
     "where": ":6317 ['UniqueLocalIgniteOnFullLife1']",
     "note": "unique 专属词缀，英文原文在引擎里"
    }
   ],
   "declared_at": "2026-12-19"
  },
  {
   "cn": "击败敌人时有 30% 的几率获得一点充能",
   "cn_template": "击败敌人时有 N% 的几率获得一点充能",
   "stat_id": "explicit.stat_828533480",
   "attribution": "PoB2 数据边界：ModCache 同族文本只有显示文本、没有 stat（充能获取不计入）",
   "evidence": [
    {
     "file": "Data/ModCache.lua",
     "where": "c[\"23% Chance to gain a charge when you kill an enemy\"]={nil,\"a charge  \"}",
     "note": "无 stat"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": ":92 ['^([%+%-]?%d+)%% chance to gain '] = 'FLAG'",
     "note": "catch-all FLAG，没有 charge-on-kill 的具体规则"
    }
   ],
   "declared_at": "2026-12-19"
  },
  {
   "cn": "[Bejewelled|镶嵌宝石]",
   "cn_template": "[Bejewelled|镶嵌宝石]",
   "stat_id": "implicit.stat_3776010149",
   "attribution": "PoB2 数据边界：GGG 侧就是哑 stat，PoB2 无「按镶入宝石数叠加」的建模路径",
   "evidence": [
    {
     "file": "Data/ModCache.lua",
     "where": ":6668 c[\"Bejewelled\"]={nil,\"Bejewelled \"}",
     "note": "无 stat"
    },
    {
     "file": "Data/ModItemExclusive.lua",
     "where": ":213 ['SwordImplicitBejewelledDummyStat1']",
     "note": "GGG 条目名自带 DummyStat"
    },
    {
     "file": "Classes/",
     "where": "search 'Bejewelled' = 0 命中",
     "note": "PoB2 没有这个机制的建模代码"
    }
   ],
   "declared_at": "2026-12-19"
  }
 ],
 "flask_charm_effects": [
  {
   "id": "fce-01",
   "en_template": "Possessed by Spirit Of The * for # seconds on use",
   "pob2_status": "not_modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "attribution": "PoB2 能力边界：护符的化身类效果没有对应词缀组与解析规则",
   "evidence": [
    {
     "file": "Data/ModCharm.lua",
     "where": "搜索 \"Possessed by Spirit\" = 0 命中",
     "note": "PoB2 护符词缀组共 51 条，无此措辞"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": "搜索 \"possessed by\" 与 \"spirit of the\" = 0 命中",
     "note": "解析器无此措辞规则"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":1392 解析不出的整行记为 extra；:2924 extra 非空的行不进 baseList",
     "note": "整条效果被丢弃，不进入任何计算"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-02",
   "en_template": "#% increased Rarity of Items found",
   "pob2_status": "modeled",
   "pob2_mod_names": [
    "LootRarity"
   ],
   "pob2_container": "buffModList",
   "attribution": "PoB2 已建模：进 buffModList，按增益生效",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":880 [\"rarity of items found\"] = \"LootRarity\"",
     "note": "解析规则存在"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":2899-2906 增益类词缀进 buffModList",
     "note": "不进 modList 快照"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-03",
   "en_template": "Grants Onslaught during effect",
   "pob2_status": "not_modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "attribution": "PoB2 能力边界：护符没有授予狂暴的效果规则",
   "evidence": [
    {
     "file": "Data/ModCharm.lua",
     "where": "搜索 \"Onslaught\" = 0 命中",
     "note": "护符词缀组无此措辞"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": ":681 :682 :959 :1846 的 onslaught 规则都是条件或效果描述，没有授予语义",
     "note": "措辞不匹配"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":1392 解析不出的整行记为 extra；:2924 extra 非空的行不进 baseList",
     "note": "整条效果被丢弃，不进入任何计算"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-04",
   "en_template": "Your speed is unaffected by Slows",
   "pob2_status": "modeled",
   "pob2_mod_names": [
    "UnaffectedBySlows"
   ],
   "pob2_container": "buffModList",
   "attribution": "PoB2 已建模：进 buffModList，按增益生效",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":3300 [\"your speed is unaffected by slows\"] = { flag(\"UnaffectedBySlows\") }",
     "note": "解析规则存在"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":2899-2906 增益类词缀进 buffModList",
     "note": "不进 modList 快照"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-05",
   "en_template": "#% Chance to gain a Charge when you kill an enemy",
   "pob2_status": "not_modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "attribution": "PoB2 能力边界：药剂有该词缀组但解析器吃不掉整行",
   "evidence": [
    {
     "file": "Data/ModFlask.lua",
     "where": ":23-25 有 \"Chance to gain a Charge when you kill an enemy\" 的词缀组",
     "note": "词缀组存在，但没有对应的效果规则"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": ":92 [\"^([%+%-]?%d+)%% chance to gain \"] = \"FLAG\"",
     "note": "只匹配前缀，产出无值的 FLAG，行内剩余的 a Charge 无法消化"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":1392 解析不出的整行记为 extra；:2924 extra 非空的行不进 baseList",
     "note": "整条效果被丢弃，不进入任何计算"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-06",
   "en_template": "Energy Shield Recharge starts on use",
   "pob2_status": "not_modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "attribution": "PoB2 能力边界：护符没有使用即开始能量护盾回复的规则",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": "搜索 \"energy shield recharge starts\" = 0 命中",
     "note": ":240 :241 :913 只有回复速率与回复延迟，没有使用即开始"
    },
    {
     "file": "Data/ModCharm.lua",
     "where": "搜索 \"Energy Shield Recharge\" = 0 命中",
     "note": "护符词缀组无此措辞"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":1392 解析不出的整行记为 extra；:2924 extra 非空的行不进 baseList",
     "note": "整条效果被丢弃，不进入任何计算"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-07",
   "en_template": "immunity to freeze",
   "pob2_status": "modeled",
   "pob2_mod_names": [
    "FreezeImmune"
   ],
   "pob2_container": "modList",
   "attribution": "PoB2 已建模：进 modList",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":5267 [\"immun[ei]t?y? to freeze\"] = { flag(\"FreezeImmune\"), }",
     "note": "解析规则存在"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-08",
   "en_template": "This Flask cannot be Used but applies its Effect constantly",
   "pob2_status": "not_modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "attribution": "PoB2 能力边界：药剂没有常驻生效的规则",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": "搜索 \"cannot be used but applies its effect constantly\" = 0 命中",
     "note": ":6886 的 used manually 是别的效果"
    },
    {
     "file": "Data/ModFlask.lua",
     "where": "搜索 \"cannot be Used\" = 0 命中",
     "note": "药剂词缀组无此措辞"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":1392 解析不出的整行记为 extra；:2924 extra 非空的行不进 baseList",
     "note": "整条效果被丢弃，不进入任何计算"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-09",
   "en_template": "#% reduced Amount Recovered",
   "pob2_status": "modeled",
   "pob2_mod_names": [
    "FlaskRecovery"
   ],
   "pob2_container": "calcLocal",
   "attribution": "PoB2 已建模：药剂专属效果，由 calcLocal 读取后进 flaskData",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":920 [\"amount recovered\"] = \"FlaskRecovery\"",
     "note": "解析规则存在"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":2753 calcLocal(modList, \"FlaskRecovery\", \"INC\", 0) 进 flaskData.lifeBase",
     "note": "不进 modList 快照"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-10",
   "en_template": "#% increased Amount Recovered",
   "pob2_status": "modeled",
   "pob2_mod_names": [
    "FlaskRecovery"
   ],
   "pob2_container": "calcLocal",
   "attribution": "PoB2 已建模：药剂专属效果，由 calcLocal 读取后进 flaskData",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":920 [\"amount recovered\"] = \"FlaskRecovery\"",
     "note": "解析规则存在"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":2753 calcLocal(modList, \"FlaskRecovery\", \"INC\", 0) 进 flaskData.lifeBase",
     "note": "不进 modList 快照"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-11",
   "en_template": "#% increased Recovery rate",
   "pob2_status": "modeled",
   "pob2_mod_names": [
    "FlaskRecoveryRate"
   ],
   "pob2_container": "calcLocal",
   "attribution": "PoB2 已建模：药剂专属效果，由 calcLocal 读取后进 flaskData",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":932 [\"recovery rate\"] = \"FlaskRecoveryRate\"",
     "note": "解析规则存在"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":2754 calcLocal(modList, \"FlaskRecoveryRate\", \"INC\", 0) 进 flaskData.duration",
     "note": "不进 modList 快照"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-12",
   "en_template": "#% reduced Life Recovery Rate",
   "pob2_status": "modeled",
   "pob2_mod_names": [
    "LifeRecoveryRate"
   ],
   "pob2_container": "modList",
   "attribution": "PoB2 已建模：通用词缀，进 modList",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":434 [\"life recovery rate\"] = \"LifeRecoveryRate\"",
     "note": "解析规则存在"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-13",
   "en_template": "#% increased Charges gained",
   "pob2_status": "modeled",
   "pob2_mod_names": [
    "FlaskChargesGained"
   ],
   "pob2_container": "calcLocal",
   "attribution": "PoB2 已建模：药剂专属效果，由 calcLocal 读取后进 flaskData",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":940 [\"charges gained\"] = \"FlaskChargesGained\"",
     "note": "解析规则存在"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":2775 calcLocal(modList, \"FlaskChargesGained\", \"INC\", 0) 进 flaskData.gainInc",
     "note": "不进 modList 快照"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-14",
   "en_template": "#% reduced Flask Charges used",
   "pob2_status": "modeled",
   "pob2_mod_names": [
    "FlaskChargesUsed"
   ],
   "pob2_container": "calcLocal",
   "attribution": "PoB2 已建模：药剂专属效果，由 calcLocal 读取后进 flaskData",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":942 [\"charges used\"] = \"FlaskChargesUsed\"",
     "note": "解析规则存在"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":2773 calcLocal(modList, \"FlaskChargesUsed\", \"INC\", 0) 进 flaskData.chargesUsed",
     "note": "不进 modList 快照"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-15",
   "en_template": "Effect is not removed when Unreserved Life is Filled",
   "pob2_status": "not_modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "attribution": "PoB2 能力边界：药剂效果不解除的措辞与解析规则不一致",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":5582 [\"life flask effects are not removed when unreserved life is filled\"]",
     "note": "规则要求 life flask 前缀，本条没有，规则不匹配"
    },
    {
     "file": "Data/ModFlask.lua",
     "where": "搜索 \"Unreserved Life\" = 0 命中",
     "note": "药剂词缀组无此措辞"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":1392 解析不出的整行记为 extra；:2924 extra 非空的行不进 baseList",
     "note": "整条效果被丢弃，不进入任何计算"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-16",
   "en_template": "#% of Damage taken during effect Recouped as Life",
   "pob2_status": "not_modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "attribution": "PoB2 能力边界：词序与修饰语不同，解析规则不匹配",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":442 [\"damage taken recouped as life\"] = \"LifeRecoup\"",
     "note": "规则是 damage taken recouped as life，本条是 of Damage taken during effect Recouped as Life"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":1392 解析不出的整行记为 extra；:2924 extra 非空的行不进 baseList",
     "note": "整条效果被丢弃，不进入任何计算"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-17",
   "en_template": "Gain # Rage when Hit by an Enemy during effect",
   "pob2_status": "not_modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "attribution": "PoB2 能力边界：末尾多 during effect，解析规则吃不掉整行",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":2876 [\"gain %d+ rage when hit by an enemy\"]",
     "note": "规则没有 during effect 后缀，实测剩余部分留在 extra"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":1392 解析不出的整行记为 extra；:2924 extra 非空的行不进 baseList",
     "note": "整条效果被丢弃，不进入任何计算"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-18",
   "en_template": "No Inherent loss of Rage during effect",
   "pob2_status": "modeled",
   "pob2_mod_names": [
    "InherentRageLossIsPrevented"
   ],
   "pob2_container": "modList",
   "attribution": "PoB2 已建模：通用词缀，进 modList",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":5946 [\"no inherent loss of rage\"] = { flag(\"InherentRageLossIsPrevented\") }",
     "note": "解析规则存在"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "id": "fce-19",
   "en_template": "#% increased Duration (Flask)",
   "pob2_status": "not_modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "attribution": "PoB2 能力边界：药剂侧没有时长词缀组",
   "evidence": [
    {
     "file": "Data/ModFlask.lua",
     "where": "搜索 \"increased Duration\" = 0 命中",
     "note": "护符侧有同名词缀组，药剂侧没有"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": "搜索 \"increased duration\" 无药剂时长规则（:3835 是暴击眩晕时长）",
     "note": "无对应规则"
    },
    {
     "file": "Classes/Item.lua",
     "where": ":1392 解析不出的整行记为 extra；:2924 extra 非空的行不进 baseList",
     "note": "整条效果被丢弃，不进入任何计算"
    }
   ],
   "declared_at": "2026-12-12"
  },
  {
   "en_template": "+#% more Recovery if used while on Low Life",
   "pob2_status": "modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":1799 ['if used while y?o?u?%s?a?r?e?%s?on low life'] = { tag = { type = 'Condition', var = 'LowLife' } } + :925 ['amount recovered'] = 'FlaskRecovery'",
     "note": "有条件加成规则；FlaskRecovery 是全局统计，不出现在物品 modNames 里"
    }
   ]
  },
  {
   "en_template": "#% increased maximum Charges",
   "pob2_status": "modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":944 ['maximum charges'] = 'FlaskCharges'",
     "note": "FlaskCharges 是全局统计，不出现在物品 modNames 里"
    }
   ]
  },
  {
   "en_template": "Gains #.* Charges per Second",
   "pob2_status": "modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "evidence": [
    {
     "file": "Data/ModCache.lua",
     "where": "c[\"Gains 0.15 Charges per Second\"] -> name='FlaskChargesGenerated'",
     "note": "引擎解析成 FlaskChargesGenerated（全局统计）"
    }
   ]
  },
  {
   "en_template": "cannot be stunned",
   "pob2_status": "modeled",
   "pob2_mod_names": [
    "StunImmune"
   ],
   "pob2_container": "modList",
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": ":5276 ['cannot be stunned'] = { flag('StunImmune'), }",
     "note": "物品 modNames 里能看到 StunImmune"
    }
   ]
  },
  {
   "en_template": "Also grants # Guard",
   "pob2_status": "modeled",
   "pob2_mod_names": [
    "GuardAbsorbLimit",
    "GuardAbsorbRate"
   ],
   "pob2_container": "modList",
   "evidence": [
    {
     "file": "Data/ModCache.lua",
     "where": "c[\"Also grants 169 Guard\"] -> GuardAbsorbLimit / GuardAbsorbRate",
     "note": "1.0 新机制「防卫 Guard」在物品 modNames 里可见"
    }
   ]
  },
  {
   "en_template": "#% chance to gain a charge when you kill an enemy",
   "pob2_status": "not_modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "evidence": [
    {
     "file": "Data/ModCache.lua",
     "where": "c[\"23% Chance to gain a charge when you kill an enemy\"]={nil,\"a charge  \"}",
     "note": "只有显示文本、没有 stat"
    },
    {
     "file": "Modules/ModParser.lua",
     "where": ":92 ['^([%+%-]?%d+)%% chance to gain '] = 'FLAG'",
     "note": "catch-all FLAG，没有 charge-on-kill 的具体规则"
    }
   ]
  },
  {
   "en_template": "+#% more Recovery if used while on Low Mana",
   "pob2_status": "modeled",
   "pob2_mod_names": [],
   "pob2_container": null,
   "evidence": [
    {
     "file": "Modules/ModParser.lua",
     "where": "search 'if used while' = low life / low mana 两个变体（:1799 起）",
     "note": "与 LowLife 同族的条件加成规则；FlaskRecovery 是全局统计"
    }
   ]
  }
 ]
}
```
