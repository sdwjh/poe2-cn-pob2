# 辅助石枚举样例

辅助石选择不走机制推导，只走两条路：按技能标签筛兼容池，然后逐槽喂 PoB2 实测 ΔDPS 排序。

复现命令：

```bash
python poe2-kit/support_enum.py --data-dir poe2-kit/data/roles/poe2-cn-wegame-1.0 \
    --skill Eviscerate --limit-per-slot 6 --out sup_enum.json
```

## 一、兼容池

目标技能：Eviscerate

| 项 | 值 |
|---|---|
| 技能标签 | Attack、Hit、Melee、Area、Physical、Strike、ConsumesCharges、KillingBlowsSliceEnemies、RequiresCharges、HasUsageCondition、SkillConsumesFrenzyChargesOnUse、area、attack、conditional、dexterity、grants_active_skill、melee、physical、strength、strike、sword |
| 兼容辅助石池 | 114 颗 |

兼容判据来自 Data/Skills/sup_*.lua 的 requireSkillTypes 与 excludeSkillTypes：
前者至少命中一个，后者一个都不能命中。

## 二、逐槽枚举

每个技能组一个有辅助的槽。候选按类别（力量 / 敏捷 / 智力）分组，
同类别只留实测最好的那颗。

对比基准是该辅助所在技能组的 DPS，不是主输出的 —— 
辅助石影响的是它自己那一组，用主输出作基准会让除主输出组外的槽位一律 ΔDPS = 0。

| 组 | 技能 | 现有辅助 | 实测候选 | 推荐 | ΔDPS | 类型 | 备选 |
|---|---|---|---|---|---|---|---|
| 1 | Summon Squire | Rage I、Upheaval | 8 颗 | Minion Pact II | 无基准 | 条件型 | Execute III(None) |
| 2 | Infernal Step | Rakiata's Flow、Elemental Armament II、Momentum、Medved's Felling、Close Combat II | 8 颗 | Impact Shockwave | 无基准 | 条件型 | - |
| 4 | Echoing Strikes | Lifetap、Uhtred's Constellation、Heightened Charges、Perpetual Charge | 8 颗 | Ice Bite II | 无基准 | 条件型 | - |
| 5 | Shield Charge | Steadfast II、Rapid Attacks II、Rage III | 8 颗 | Impact Shockwave | 无基准 | 条件型 | - |
| 7 | Engage | Rapid Attacks II、Rage III | 8 颗 | Heavy Swing | -1492.5 | 无条件 | - |
| 8 | Eviscerate | Close Combat II、Heightened Charges、Momentum、Stoicism II、Rapid Attacks II | 8 颗 | Rage III | -2337.3 | 无条件 | - |
| 10 | Time of Need | Cooldown Recovery II | 8 颗 | Ice Bite II | 无基准 | 条件型 | Execute III(None) |
| 11 | Mana Remnants | Abundant Remnants II、Harmonic Remnants II、Remnant Potency | 8 颗 | Ice Bite II | 无基准 | 条件型 | Execute III(None) |
| 12 | Sandblast | Prolonged Duration II、Close Combat II、Sandstorm、Blade Eruption | 8 颗 | Electromagnetism | 0.0 | 条件型 | Heavy Swing(-503.2) |
| 13 | Herald of Ash | Magnified Area II、Pin | 8 颗 | Volcanic Eruption | 无基准 | 条件型 | Blazing Critical(None) |

## 三、逐颗实测明细

### 组 1 Summon Squire

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Minion Pact II | 智力 | MinionPact | - | 0 | 无基准 |
| Minion Pact I | 智力 | MinionPact | - | 0 | 无基准 |
| Execute III | 力量 | Execute | - | 0 | 无基准 |
| Avowed Inexorable Critical | 智力 | InexorableCritical | - | 0 | 无基准 |
| Execrate | 智力 | GrantsCooldown | - | 0 | 无基准 |
| Pinpoint Critical | 智力 | PinpointCritical | - | 0 | 无基准 |
| Relentless Stun | 力量 | Stun | - | 0 | 无基准 |
| Ambrosia II | 智力 | Ambrosia | - | 0 | 无基准 |
### 组 2 Infernal Step

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Impact Shockwave | 力量 | ImpactShockwave | - | 0 | 无基准 |
| Volcanic Eruption | 力量 | VolcanicEruption | - | 0 | 无基准 |
| Clash | 力量 | Clash | - | 0 | 无基准 |
| Heavy Swing | 力量 | HeavySwing | - | 0 | 无基准 |
| Rage III | 力量 | Rage | - | 0 | 无基准 |
| Bloodlust | 力量 | Bloodlust | - | 0 | 无基准 |
| Brink II | 力量 | Brink | - | 0 | 无基准 |
| Rage II | 力量 | Rage | - | 0 | 无基准 |
### 组 4 Echoing Strikes

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Ice Bite II | 智力 | IceBite | - | 0 | 无基准 |
| Controlled Destruction | 智力 | ControlledDestruction | - | 0 | 无基准 |
| Derange | 智力 | Derange | - | 0 | 无基准 |
| Ice Bite I | 智力 | IceBite | - | 0 | 无基准 |
| Practical Magic II | 智力 | PracticalMagic | - | 0 | 无基准 |
| Zenith II | 智力 | Zenith | - | 0 | 无基准 |
| Arbiter's Ignition | 智力 | ArbiterLineage | - | 0 | 无基准 |
| Coursing Current | 智力 | DeadlyCurrent | - | 0 | 无基准 |
### 组 5 Shield Charge

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Impact Shockwave | 力量 | ImpactShockwave | - | 0 | 无基准 |
| Volcanic Eruption | 力量 | VolcanicEruption | - | 0 | 无基准 |
| Clash | 力量 | Clash | - | 0 | 无基准 |
| Heavy Swing | 力量 | HeavySwing | - | 0 | 无基准 |
| Bloodlust | 力量 | Bloodlust | - | 0 | 无基准 |
| Brink II | 力量 | Brink | - | 0 | 无基准 |
| Rage II | 力量 | Rage | - | 0 | 无基准 |
| Retaliate II | 力量 | Retaliate | - | 0 | 无基准 |
### 组 7 Engage

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Heavy Swing | 力量 | HeavySwing | - | 5842.2414545732 | -1492.5 |
| Impact Shockwave | 力量 | ImpactShockwave | - | 6481.9029277016 | -852.9 |
| Volcanic Eruption | 力量 | VolcanicEruption | - | 6481.9029277016 | -852.9 |
| Clash | 力量 | Clash | - | 6481.9029277016 | -852.9 |
| Bloodlust | 力量 | Bloodlust | - | 6481.9029277016 | -852.9 |
| Brink II | 力量 | Brink | - | 6481.9029277016 | -852.9 |
| Rage II | 力量 | Rage | - | 6481.9029277016 | -852.9 |
| Retaliate II | 力量 | Retaliate | - | 6481.9029277016 | -852.9 |
### 组 8 Eviscerate

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Rage III | 力量 | Rage | - | 20978.484030454 | -2337.3 |
| Heavy Swing | 力量 | HeavySwing | - | 17807.317839804 | -5508.5 |
| Impact Shockwave | 力量 | ImpactShockwave | - | 19758.804726358 | -3557.0 |
| Volcanic Eruption | 力量 | VolcanicEruption | - | 19758.804726358 | -3557.0 |
| Bloodlust | 力量 | Bloodlust | - | 19758.804726358 | -3557.0 |
| Clash | 力量 | Clash | - | 19758.804726358 | -3557.0 |
| Incision | 力量 | Incision | - | 19758.804726358 | -3557.0 |
| Life Leech III | 力量 | LifeLeech | - | 19758.804726358 | -3557.0 |
### 组 10 Time of Need

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Ice Bite II | 智力 | IceBite | - | 0 | 无基准 |
| Ice Bite I | 智力 | IceBite | - | 0 | 无基准 |
| Execute III | 力量 | Execute | - | 0 | 无基准 |
| Avowed Inexorable Critical | 智力 | InexorableCritical | - | 0 | 无基准 |
| Execrate | 智力 | GrantsCooldown | - | 0 | 无基准 |
| Pinpoint Critical | 智力 | PinpointCritical | - | 0 | 无基准 |
| Relentless Stun | 力量 | Stun | - | 0 | 无基准 |
| Ambrosia II | 智力 | Ambrosia | - | 0 | 无基准 |
### 组 11 Mana Remnants

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Ice Bite II | 智力 | IceBite | - | 0 | 无基准 |
| Ice Bite I | 智力 | IceBite | - | 0 | 无基准 |
| Execute III | 力量 | Execute | - | 0 | 无基准 |
| Avowed Inexorable Critical | 智力 | InexorableCritical | - | 0 | 无基准 |
| Execrate | 智力 | GrantsCooldown | - | 0 | 无基准 |
| Pinpoint Critical | 智力 | PinpointCritical | - | 0 | 无基准 |
| Relentless Stun | 力量 | Stun | - | 0 | 无基准 |
| Ambrosia II | 智力 | Ambrosia | - | 0 | 无基准 |
### 组 12 Sandblast

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Heavy Swing | 力量 | HeavySwing | - | 4601.0017788199 | -503.2 |
| Deep Cuts I | 力量 | DeepCuts | - | 3849.5076909613 | -1254.7 |
| Deep Cuts II | 力量 | DeepCuts | - | 3590.2061687439 | -1514.0 |
| Electromagnetism | 智力 | ShockingRift | - | 5104.2363483783 | 0.0 |
| Fiery Death | 智力 | FieryDeath | - | 5104.2363483783 | 0.0 |
| Static Shocks | 智力 | GroundingShocks | - | 5104.2363483783 | 0.0 |
| Concentrated Area | 智力 | ConcentratedEffect | - | 5104.2363483783 | 0.0 |
| Bleed IV | 力量 | Bleed | - | 5104.2363483783 | 0.0 |
### 组 13 Herald of Ash

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Volcanic Eruption | 力量 | VolcanicEruption | - | 0 | 无基准 |
| Blazing Critical | 智力 | BlazingCritical | - | 0 | 无基准 |
| Electromagnetism | 智力 | ShockingRift | - | 0 | 无基准 |
| Fiery Death | 智力 | FieryDeath | - | 0 | 无基准 |
| Impact Shockwave | 力量 | ImpactShockwave | - | 0 | 无基准 |
| Static Shocks | 智力 | GroundingShocks | - | 0 | 无基准 |
| Wildfire | 智力 | Wildfire | - | 0 | 无基准 |
| Searing Flame II | 力量 | SearingFlame | - | 0 | 无基准 |

## 四、读法与边界

- 没有 DPS 基准的组（召唤 / 光环 / 辅助类技能）标「无基准」。
  PoB2 不算这些技能的 DPS，所以换辅助石测不出 ΔDPS，只能靠生存分与机制判断。
- 负的 ΔDPS 说明现有的辅助石比候选强。
  组 8 的现有辅助是 Close Combat II / Momentum / Stoicism II / Rapid Attacks II / Heightened Charges，
  候选里没有能超过它们的。
- 穷举范围：兼容池 114 颗，每槽实测 6 颗（本轮 10 槽），全池未穷举。
  `--limit-per-slot` 可调，`0` 表示全测（很慢）。
- 类别不是互斥：引擎里颜色是乘区计数
  （Modules/CalcSetup.lua:2723-2725 的 RedSupportGems / GreenSupportGems / BlueSupportGems），
  多插同类别会叠乘区。本模块按「同类别只保留一颗候选」去重，
  这是枚举侧的收敛口径，不是引擎的限制。
- 条件型辅助石：statMap 里带 var 的（移动后伤害、消耗怒火等）
  需要先补开 PoB2 的对应配置项，否则会低估。
  CONDITION_CONFIGS 表列了 20 个条件到配置项的映射，
  输出里的「需补开的配置项」列就是需要补开的。

