## 这个角色的 DPS 靠什么（准确解释）

- DPS 最高的技能: Twister（组11 · 武器组2）DPS 1447736.46
- TotalDPS（PoB2 mainOutput 口径）: 10223.3 average damage  →  x 10.87 attack rate  →  = 111158.4
- Speed（PoB2 mainOutput 口径）: 2.62 base  →  x 3.32 increased/reduced  →  x 1.25 more/less  →  = 10.87 ^8casts per second
- CritChance（PoB2 mainOutput 口径）: (5 + 1) base  →  x 2.62 increased/reduced  →  = 15.72% crit chance  →  MainHand.CritChance
- 增伤驱动: SupportManaMultiplier
- 各技能组对主输出的贡献（消融实测，负值=移除后掉多少）:
  - Trinity: ΔDPS -798172.4
  - Elemental Conflux: ΔDPS -317582.45
  - Purity of Fire: ΔDPS -145978.93
  - Charge Regulation: ΔDPS -104286.0
  - Barrage: ΔDPS -28386.99
  - Herald of Thunder: ΔDPS -25780.25
  - Herald of Ice: ΔDPS -5964.26

# BD 报告（按用户目标计算）

## 目标定位

- 用户目标: 提升伤害
- 定位: skill_dps -> 组 11（Twister，绑定 both），confidence=high
- 当前值: 组 11 DPS = 1447736.46（武器组 2）
- 每次命中 377165.6 · 暴击 64.6%
- 口径提示: 双武器组口径：PoB2 不支持武器组切换（issue #510），本表 DPS 是两套武器合并进同一环境后的计算值，绝对值不可直接与游戏内比较；同一口径下的相对排序可用。
- 口径提示: 另有 1 个技能组的机制未被 PoB2 完整计入（跨武器组增益不计入，issue #510），详见「PoB2 边界提示」节。
- 口径提示: 另有 1 个技能组的机制未被识别（Barrage），PoB2 是否把它们计入计算环境未验证（不猜）；这些组上的数字请当作参考。

## 意图确认

- 目标解读: 「提升伤害」-> 按组 11（Twister，绑定 both）的 DPS 计算，当前 1447736.46

## 输出源体检

- 可算的输出源（PoB2 给出了伤害）: 组11 Twister 1447736.46
- 算不了的组:
  - 组1 Spear Stab · role=secondary_damage · 该组 DPS=0，原因未验证（不猜）
  - 组2 Virtuous Barrier · role=utility · 辅助/工具类组，0 属正常（不是输出源）
  - 组3 Spear Throw · role=secondary_damage · 该组 DPS=0，原因未验证（不猜）
  - 组4 Spear Throw · role=secondary_damage · 该组 DPS=0，原因未验证（不猜）
  - 组5 Purity of Fire · role=aura · 辅助/工具类组，0 属正常（不是输出源）
  - 组6 Wind Dancer · role=utility · 辅助/工具类组，0 属正常（不是输出源）
  - 组7 Barrage · role=utility · PoB2 未识别该组机制，该组伤害不可算（不能作为输出源）
      PoB2 建模情况: modeled（GGG 数据与 ModParser 规则都有 -> PoB2 完整建模这条）
        GGG 数据: ModScalability.lua:7366 Barrage and Frenzy have #% increased Critical Hit Chance per Endurance Charge
        GGG 数据: ModScalability.lua:7367 Barrage and Frenzy have #% reduced Critical Hit Chance per Endurance Charge
        解析规则: ModParser.lua:3821 barrage and frenzy have (%d+)%% increased critical hit chance per endurance char
  - 组8 Charge Regulation · role=utility · 辅助/工具类组，0 属正常（不是输出源）
  - 组9 Whirlwind Lance · role=secondary_damage · 该组 DPS=0，原因未验证（不猜）
  - 组10 Cast on Elemental Ailment · role=trigger · 辅助/工具类组，0 属正常（不是输出源）
  - 组12 Herald of Ice · role=herald · 辅助/工具类组，0 属正常（不是输出源）
  - 组13 Lightning Spear · role=secondary_damage · 该组 DPS=0，原因未验证（不猜）
  - 组14 Herald of Thunder · role=herald · 辅助/工具类组，0 属正常（不是输出源）
  - 组15 Elemental Conflux · role=utility · 辅助/工具类组，0 属正常（不是输出源）
  - 组16 Ghost Dance · role=utility · 辅助/工具类组，0 属正常（不是输出源）
  - 组17 Whirling Slash · role=secondary_damage · 该组 DPS=0，原因未验证（不猜）
  - 组18 Trinity · role=utility · 辅助/工具类组，0 属正常（不是输出源）
  - 组19 Spear Stab · role=secondary_damage · 该组 DPS=0，原因未验证（不猜）
- 结论: 有 1 个组的机制未被 PoB2 识别，它们不能作为输出源；换这类组的装备不会体现在任何可算组的 DPS 上。
- 结论: 另有 7 个 0 值组原因未验证（不猜）。

## 输出源贡献度（消融法）

- 基线主输出: 组11 Twister（武器组 2）DPS 1447736.46
- 做法: 逐个移除非主输出组，看主输出组 DPS 掉多少；掉得多 = 该组对输出有贡献，完全不掉 = 该组对 PoB2 的输出没有影响。

- 组1 Spear Stab · role=secondary_damage · 消融后 DPS 1447736.46（Δ 0.0，0.0%）· 无影响（消融后主输出 DPS 不变）
- 组2 Virtuous Barrier · role=utility · 消融后 DPS 1447736.46（Δ 0.0，0.0%）· 无影响（消融后主输出 DPS 不变）
- 组3 Spear Throw · role=secondary_damage · 消融后 DPS 1447736.46（Δ 0.0，0.0%）· 无影响（消融后主输出 DPS 不变）
- 组4 Spear Throw · role=secondary_damage · 消融后 DPS 1447736.46（Δ 0.0，0.0%）· 无影响（消融后主输出 DPS 不变）
- 组5 Purity of Fire · role=aura · 消融后 DPS 1301757.53（Δ -145978.93，-10.08%）· 影响主输出 DPS
- 组6 Wind Dancer · role=utility · 消融后 DPS 1447736.46（Δ 0.0，0.0%）· 无影响（消融后主输出 DPS 不变）
- 组7 Barrage · role=utility · 消融后 DPS 1419349.47（Δ -28386.99，-1.96%）· 影响主输出 DPS
- 组8 Charge Regulation · role=utility · 消融后 DPS 1343450.46（Δ -104286.0，-7.2%）· 影响主输出 DPS
- 组9 Whirlwind Lance · role=secondary_damage · 消融后 DPS 1447736.46（Δ 0.0，0.0%）· 无影响（消融后主输出 DPS 不变）
- 组10 Cast on Elemental Ailment · role=trigger · 未决（该组技能在国服数据里是本地化名（PoB2 未建模/未对齐），无法做消融对比）
- 组12 Herald of Ice · role=herald · 消融后 DPS 1441772.2（Δ -5964.26，-0.41%）· 影响主输出 DPS
- 组13 Lightning Spear · role=secondary_damage · 消融后 DPS 1447736.46（Δ 0.0，0.0%）· 无影响（消融后主输出 DPS 不变）
- 组14 Herald of Thunder · role=herald · 消融后 DPS 1421956.21（Δ -25780.25，-1.78%）· 影响主输出 DPS
- 组15 Elemental Conflux · role=utility · 消融后 DPS 1130154.01（Δ -317582.45，-21.94%）· 影响主输出 DPS
- 组16 Ghost Dance · role=utility · 消融后 DPS 1447736.46（Δ 0.0，0.0%）· 无影响（消融后主输出 DPS 不变）
- 组17 Whirling Slash · role=secondary_damage · 消融后 DPS 1447736.46（Δ 0.0，0.0%）· 无影响（消融后主输出 DPS 不变）
- 组18 Trinity · role=utility · 消融后 DPS 649564.06（Δ -798172.4，-55.13%）· 影响主输出 DPS
- 组19 Spear Stab · role=secondary_damage · 未决（该组技能在国服数据里是本地化名（PoB2 未建模/未对齐），无法做消融对比）

- 结论: 9 个组对 PoB2 的主输出没有影响（消融后 DPS 不变）——改这些组的装备/辅助不会体现在可算的主输出上。

## 技能 / 组 / 武器组 / 可算性（确认表）

- 组 11 Twister · 绑定 both · DPS 1447736.46（武器组 2）· role=主输出 · 可算   <- 当前目标

> 本表每组一行（取该组最高 DPS 行并注明属于哪套武器）；只列组 × 武器组，不含辅助宝石替换维度。role 与可算性来自结构层判定。

## 定向扫描 Top 0 / 共 43 个候选

> 共 43 个候选：0 个对目标组有影响，0 个 Δ=0 无影响（跨武器组 / 无机制影响），33 个变化更小未列出（**最差情况未列出**，换错可能比这里显示的更差）。
> 另有 10 个候选未决（变体产物缺失），未逐条列出。

- 无对目标组有影响的变体（全部候选 Δ=0 或未决）

> 注：dex/life/fireResist 的差值含 PoB2 已知偏差，仅供参考，不代表真实变化。

## PoB2 边界提示

- （本目标的变体记录未附边界注释；本角色的口径提示见「目标定位」节）
## 符文 / 灵魂核心（做装）

- 基线: Twister DPS 1447736.46 ｜ 实测候选 18 个（每个都真跑了一次 PoB2）
- 换上后 DPS 提升的:
  - Gloves 第0格: Kolr's Hunt → Atziri's Soul Core of Alacrity（ΔDPS 9848.55）
  - BodyArmour 第0格: Idol of Eramir → Adept Rune（ΔDPS 4924.27；面板 dex9.0）
  - Gloves 恶行 护手（槽位 gloves，已插 2，空 0，候选 37）: Rune of Accumulation / Atziri's Soul Core of Alacrity / Boar Idol / Cadigan's Epiphany
  - Weapon 心灵 刀锋（槽位 spear，已插 3，空 0，候选 4）: Rune of Accumulation / Ancient Rune of Prowess / Legacy of Tyranny's Grip / Rune of Confrontation
  - Weapon2 劲风 刀锋（槽位 spear，已插 2，空 0，候选 4）: Rune of Accumulation / Ancient Rune of Prowess / Legacy of Tyranny's Grip / Rune of Confrontation
  - BodyArmour Loreweave（槽位 armour，已插 2，空 0，候选 79）: Adept Rune / Astrid's Creativity / Body Rune / Charging Rune
  - Boots 末日 盟誓（槽位 boots，已插 2，空 0，候选 35）: Amanamu's Gaze / Atziri's Soul Core of Inoculation / Carved Cunning / Carved Majesty
  - Helm 恶魔 阳光之冠（槽位 helmet，已插 2，空 0，候选 47）: Amanamu's Gaze / Atziri's Soul Core of Devotion / Bear Idol / Carved Cunning
  - Offhand2 Sacred Flame（槽位 sceptre，已插 1，空 0，候选 36）: Ancient Rune of the Horde / Bear Idol / Boar Idol / Cat Idol

## 面板乘区链（差异出在哪一层）

- 公式: (base + extra) × (1 + inc/100) × more + total   （CalcDefence.lua:96）
- 用法: 与国服面板不一致时，看是哪一层不同（base 基础 / inc 增减 / more 乘区 / total 总和）
- life: base 1555.0 · inc 25.0% · more 1.0 · total 0.0 ⇒ 1944.0（来源: 任务×2, 其它×1, 基础×1, 技能×1, 装备×1）
- mana: base 843.0 · inc 5.0% · more 1.0 · total 0.0 ⇒ 885.0（来源: 任务×1, 其它×1, 基础×1, 装备×1）
- spirit: base 167.0 · inc 0.0% · more 1.0 · total 0.0 ⇒ 167.0（来源: 任务×3, 其它×2, 基础×1, 装备×2）
- evasion: base 2007.0 · inc 317.0% · more 1.0 · total 0.0 ⇒ 8369.0（来源: 任务×1, 其它×2, 基础×3, 天赋×11, 技能×3, 装备×1）
- armour: base 0.0 · inc 179.0% · more 1.0 · total 0.0 ⇒ 1.0（来源: 任务×1, 其它×1, 天赋×1, 技能×2, 装备×1）

## 面板来源构成（PoB2 收到什么、各自来自哪）

- life: 任务×2 + 其它×1 + 基础×1 + 技能×1 + 装备×1
- spirit: 任务×3 + 其它×2 + 基础×1 + 装备×2
- mana: 任务×1 + 其它×1 + 基础×1 + 装备×1
- evasion: 任务×1 + 其它×2 + 基础×3 + 天赋×11 + 技能×3 + 装备×1
- armour: 任务×1 + 其它×1 + 天赋×1 + 技能×2 + 装备×1
- energyShield: 任务×1 + 其它×2 + 天赋×4 + 技能×2 + 装备×2
- dex: 其它×1 + 基础×1 + 天赋×19 + 装备×2
- str: 其它×1 + 基础×1 + 天赋×20 + 装备×1
- int: 其它×1 + 基础×1 + 天赋×18 + 装备×3

## 任务加成（quest）喂准情况

- 已匹配并生效 8 类；PoB2 任务表里没有 7 类（喂了也不生效）；我们少喂 0 类
  - PoB2 任务表无此条（喂了也不生效）: # 个毁面首领
  - PoB2 任务表无此条（喂了也不生效）: #% increased charm effect duration
  - PoB2 任务表无此条（喂了也不生效）: #% increased global armour, evasion and energy shield
  - PoB2 任务表无此条（喂了也不生效）: #% increased life recovery from flasks
  - PoB2 任务表无此条（喂了也不生效）: #% increased stun threshold
  - PoB2 任务表无此条（喂了也不生效）: +# charm slot


## 面板与国服对照（PoB2 算出的面板 vs 国服 API 的原始面板）

- 武器组1: 共 13 个字段，一致 9，不一致 4，PoB2 缺失 0
- 口径说明: 该角色是双武器组，PoB2 面板是「两套武器合并进同一环境」的值（PoB2 issue #510）。但下面多数字段**完全一致**，说明本项对照的口径本身是对齐的，因此差异应按真实差异看待，而不是一句「口径不同」带过。
- 多数字段（9/13）完全一致 → 对照口径对齐，下列差异是真实差异：
  - 敏捷: 国服 181.0 · PoB2 171.0（Δ -10.0）
  - 闪避: 国服 13021.0 · PoB2 10016.0（Δ -3005.0）
  - 火抗: 国服 69.0 · PoB2 80.0（Δ 11.0）
      归因: PoB2 值 80.0 超过该属性上限 75.0 —— 该字段很可能是「上限前最大值」而非国服口径的「实际值」，属口径差异（出处 POE2-RULES.md §1.1）
  - 生命: 国服 1726.0 · PoB2 1944.0（Δ 218.0）
- 任务加成（quest_stats）守恒核对: 已体现 8 条，疑似未计入 0 条，疑似部分生效 1 条，其余 23 条无法从面板判定
  - 疑似部分生效: 30% increased Global Armour, Evasion and Energy Shield（该属性 国服 13021.0 · PoB2 10016.0，差 -3005.0，该加成预期效果 3906.3）
  - 已体现（PoB2 侧另有等值来源，如天赋）: 5% increased Maximum Mana, +30 to Spirit, +30 to Spirit, +40 to Spirit, +10% to Cold Resistance, +5% to Cold Resistance
- 结论: 4 个字段与国服不一致 —— 属于已识别的口径/数据差异，未做修正（按「不追、勿修」原则标注，不掩盖）。

## 附录：结构层自动判定（内部参考，不构成结论）

- main_damage_skill: 组 11（Twister）
- weapon_set_role ws1: secondary_damage（confidence=high）
- weapon_set_role ws2: core_damage（confidence=high）
- archetype: projectile
- 以上为工具自动判定，仅供交叉核对；BD 结构以用户目标为准，工具不猜。