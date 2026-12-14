# POB2-NOT-MODELED — PoB2 不建模词缀声明清单

> 本清单是闸门 G3（数值一致）与 G2（数据完整 B 项）的**显式豁免依据**：
> 词缀若被判「PoB2 无此规则」，先查本清单；在清单内则不计入失败，
> 改为在 verify_all.json 列 `declared_not_modeled` 清单（供核对，不拦流程）。
> 清单不在 allPass 判定路径上——它只是「不计入失败」的项的核对清单，不是豁免通道。

**防放水规则**：每条必须有可追溯依据（PoB2 源码文件名 + 行号或搜索关键词）。
查不清依据的，不得进清单，留在 G3 红里。清单条目数应远小于总词缀数。

- 声明日期：2026-11-30
- PoB2 版本：target `0_1` / tree `0_5`（依据 `poe2-engine/PoE2Game/GameVersions.lua`：`liveTargetVersion = "0_1"`、`latestTreeVersion = "0_5"`）
- 当前条目数：6（新角色实测；远小于总词缀数 105）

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

---

## 机器可读清单（闸门据此放行）

```json
{
  "declared_at": "2026-11-30",
  "pob2_version": "target 0_1 / tree 0_5 (GameVersions.lua: liveTargetVersion='0_1', latestTreeVersion='0_5')",
  "entries": [
    {
      "cn": "[Attack|攻击]速度降低 5%",
      "cn_template": "[Attack|攻击]速度降低 N%",
      "stat_id": null,
      "attribution": "PoB2 数据边界：tradeable stat 未定义（负数词缀）",
      "evidence": [
        {"file": "Data/TradeSiteStats.lua", "where": "search 'reduced Attack Speed|less Attack Speed' = 0 hits", "note": "对照 :1133 '#% increased Attack Speed'（70 命中全 increased）"},
        {"file": "Modules/ModParser.lua", "where": ":770 ['attack speed'] keyword; :65 ['^(%d+)%% reduced'] = 'RED'", "note": "解析器侧可解析，但 trade stat 通道无此 stat id -> 词典无对"}
      ],
      "declared_at": "2026-11-30"
    },
    {
      "cn": "[Presence|在场]范围降低 31%",
      "cn_template": "[Presence|在场]范围降低 N%",
      "stat_id": null,
      "attribution": "PoB2 数据边界：tradeable stat 未定义（负数词缀，仅 increased 变体存在）",
      "evidence": [
        {"file": "Data/TradeSiteStats.lua", "where": "search 'reduced Presence|less Presence' = 0 hits", "note": "对照 :2408 '#% increased Presence Area of Effect'（10 命中全 increased）"},
        {"file": "Modules/ModParser.lua", "where": ":660-661 presence area of effect/presence radius", "note": "解析器侧有关键词，但 trade stat 通道无 reduced 变体"}
      ],
      "declared_at": "2026-11-30"
    },
    {
      "cn": "可以免疫[Ignite|点燃]",
      "cn_template": "可以免疫[Ignite|点燃]",
      "stat_id": null,
      "attribution": "PoB2 数据边界：tradeable stat 未定义（utility 词缀，trade 侧无 ignite 免疫）",
      "evidence": [
        {"file": "Data/TradeSiteStats.lua", "where": "search 'ignite' (case-insensitive) = 0 hits", "note": "trade 侧完全没有点燃免疫类 stat"},
        {"file": "Modules/ModParser.lua", "where": ":5265 ['cannot be ignited'] = flag('IgniteImmune')", "note": "解析器侧有规则，但 trade stat 通道无此 stat id -> 词典无对"}
      ],
      "declared_at": "2026-11-30"
    },
    {
      "cn": "[ShamanOnlyMods|羁绊]： 每级 +1 生命上限",
      "cn_template": "[ShamanOnlyMods|羁绊]： 每级 +N 生命上限",
      "stat_id": null,
      "attribution": "PoB2 能力边界：效果建模在雕纹 bonded 路径，CN 羁绊行不是装备词缀",
      "evidence": [
        {"file": "Data/ModRunes.lua", "where": ":7784-7794 ['Legacy of Greymake'] -> ['helmet'] -> bonded = { '+1 Maximum Life per Level' }", "note": "效果在雕纹 bonded 表"},
        {"file": "Data/TradeSiteStats.lua", "where": ":34453 'Bonded: # Maximum Life per Level'", "note": "trade 侧以 Bonded: 前缀存在"},
        {"file": "Classes/Item.lua", "where": ":1134-1135 'Bonded is display text, not modifier syntax'; :1554-1555 slotMod.bonded 重建", "note": "PoB2 明确不把 Bonded 行当装备词缀"}
      ],
      "declared_at": "2026-11-30"
    },
    {
      "cn": "[ShamanOnlyMods|羁绊]： [Minion|召唤生物]的[Command|命令]技能的[CooldownRecovery|冷却回复速度]提高 30%",
      "cn_template": "[ShamanOnlyMods|羁绊]： [Minion|召唤生物]的[Command|命令]技能的[CooldownRecovery|冷却回复速度]提高 N%",
      "stat_id": null,
      "attribution": "PoB2 能力边界：效果建模在雕纹 bonded 路径，CN 羁绊行不是装备词缀",
      "evidence": [
        {"file": "Data/ModRunes.lua", "where": ":9467-9492 ['Rabbit Idol'] -> ['sceptre'] -> bonded = { 'Minions have 30% increased Cooldown Recovery Rate for Command Skills' }", "note": "效果在雕纹 bonded 表"},
        {"file": "Classes/Item.lua", "where": ":1134-1135 / :1554-1555", "note": "Bonded 显示文本 + 雕纹重建"}
      ],
      "declared_at": "2026-11-30"
    },
    {
      "cn": "[ShamanOnlyMods|羁绊]： [Storm|风暴]技能的[Limit|上限] +1",
      "cn_template": "[ShamanOnlyMods|羁绊]： [Storm|风暴]技能的[Limit|上限] +N",
      "stat_id": null,
      "attribution": "PoB2 能力边界：效果建模在雕纹 bonded 路径，CN 羁绊行不是装备词缀",
      "evidence": [
        {"file": "Data/ModRunes.lua", "where": ":9094-9105 ['Idol of Maxarius'] -> ['body armour'] -> bonded = { 'Storm Skills have +1 to Limit' }", "note": "效果在雕纹 bonded 表"},
        {"file": "Data/TradeSiteStats.lua", "where": ":35483 'Bonded: Storm Skills have +# to Limit'", "note": "trade 侧以 Bonded: 前缀存在"},
        {"file": "Classes/Item.lua", "where": ":1134-1135 / :1554-1555", "note": "Bonded 显示文本 + 雕纹重建"}
      ],
      "declared_at": "2026-11-30"
    },
    {
     "cn": "[Evasion|闪避值]的 48% 同样提供[Chaos|混沌伤害]减免",
     "cn_template": "[Evasion|闪避值]的 N% 同样提供[Chaos|混沌伤害]减免",
     "stat_id": null,
     "attribution": "PoB2 数据边界：ModParser 只有护甲那一支，缺 Evasion 到混沌这一支",
     "evidence": [
      {"file": "Modules/ModParser.lua",
       "where": ":2626 ['%+?(%d+)%% of armour also applies to (%a+) damage']（只有护甲这一支）",
       "note": "同一条鞋的护甲变体 +45% of Armour also applies to Chaos Damage 能翻译成功，差的就是 Evasion 这一支"},
      {"file": "Modules/ModParser.lua",
       "where": "search 'PercentEvasion' = 0 命中",
       "note": "PoB2 0.25.0 全库没有 Evasion 相关的 applies-to 规则"},
      {"file": "Data/Uniques/boots.lua",
       "where": "search 'Duskblight' = 0 命中",
       "note": "该词缀出自 1.0 新传奇 Duskblight（幽暗凋零），PoB2 未收录该传奇"}
     ],
     "declared_at": "2026-12-13"
    },
    {
     "cn": "[ParriedDebuff|被招架]额外持续 +1 秒",
     "attribution": "PoB2 数据边界：1.0 招架（Parry）机制的词缀行没有解析规则（只有同名 stat）",
     "evidence": [
      {"file": "Data/ModCache.lua",
       "where": "L9251 'Parried Debuff lasts for an additional +1 second'",
       "note": "词条原文在引擎里，但只是缓存条目"},
      {"file": "Modules/ModParser.lua",
       "where": "L519 ['parried debuff duration'] = 'ParryDebuffDuration'",
       "note": "只有 stat 名映射，没有这条词缀行的规则 -> 解析不出来"}
     ],
     "declared_at": "2026-12-14"
    },
    {
     "cn": "被敌人[Hit|击中]时产生 1 点[Glory|荣耀]",
     "attribution": "PoB2 数据边界：1.0 荣耀（Glory）机制没有词缀行解析规则",
     "evidence": [
      {"file": "Data/ModItemExclusive.lua",
       "where": "L142 'Generate 1 Glory when Hit by an Enemy'",
       "note": "英文原文在引擎里"},
      {"file": "Modules/ModParser.lua",
       "where": "search 'Glory' = 0 命中",
       "note": "解析器里没有任何 Glory 规则"}
     ],
     "declared_at": "2026-12-14"
    },
    {
     "cn": "每当你[Consume|消耗]一个[Charges|狂怒球]，获得 1 点[DaressosDance|德瑞索之舞]",
     "attribution": "PoB2 数据边界：1.0 德瑞索之舞（Daressos Dance）机制没有词缀行解析规则",
     "evidence": [
      {"file": "Data/ModItemExclusive.lua",
       "where": "L1900 \"Gain 1 Daresso's Dance whenever you Consume a Frenzy Charge\"",
       "note": "英文原文在引擎里"},
      {"file": "Modules/ModParser.lua",
       "where": "search 'Daresso' = 0 命中",
       "note": "解析器里没有 Daresso 规则"}
     ],
     "declared_at": "2026-12-14"
    },
    {
     "cn": "受到[Hit|击中]的伤害时，失去 1 点[DaressosDance|德瑞索之舞]",
     "attribution": "PoB2 数据边界：1.0 德瑞索之舞（Daressos Dance）机制没有词缀行解析规则",
     "evidence": [
      {"file": "Data/ModItemExclusive.lua",
       "where": "L1901 \"Lose 1 Daresso's Dance when you take damage from a Hit\"",
       "note": "英文原文在引擎里"},
      {"file": "Modules/ModParser.lua",
       "where": "search 'Daresso' = 0 命中",
       "note": "解析器里没有 Daresso 规则"}
     ],
     "declared_at": "2026-12-14"
    },
    {
     "cn": "每有 5% 的几率[Deflect|偏转]该[Hit|击中]，+5% 的[Armour|护甲]同样作用于[ElementalDamage|元素伤害]",
     "attribution": "PoB2 数据边界：护甲作用于元素伤害的基础规则有，但「按偏转几率」这个变体没有",
     "evidence": [
      {"file": "Data/ModCache.lua",
       "where": "L1327 '+5% of Armour also applies to Elemental Damage per 5% Chance to Deflect that Hit'",
       "note": "英文原文在引擎里"},
      {"file": "Modules/ModParser.lua",
       "where": "L359 ['armour also applies to elemental damage']",
       "note": "只有基础规则，没有 per X% Chance to Deflect 的变体"}
     ],
     "declared_at": "2026-12-14"
    },
    {
     "cn": "副手装备时，迅猛突刺[Hit|击中]时会施加[ParriedDebuff|被招架]\n主手装备时，[Hit|击中]时不会移除[ParriedDebuff|被招架][Debuff|减益]\n主手装备时，所有[Hit|击中]均视作[Consume|消耗]了[ParriedDebuff|被招架][Debuff|减益]",
     "attribution": "PoB2 数据边界：这条 1.0 招架机制词缀在引擎里连英文原文都没有",
     "evidence": [
      {"file": "Data/ModCache.lua",
       "where": "search 'Parried Debuff' + 'off hand' = 0 命中",
       "note": "引擎的 ModCache 里没有这条词缀"},
      {"file": "Modules/ModParser.lua",
       "where": "search 'Parried Debuff' = 0 命中（只有 stat 名）",
       "note": "解析器也没有这条词缀行"}
     ],
     "declared_at": "2026-12-14"
    }
  ]
}
```
