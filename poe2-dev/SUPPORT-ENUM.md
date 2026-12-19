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
| 兼容辅助石池 | 303 颗 |

兼容判据来自 Data/Skills/sup_*.lua 的 requireSkillTypes 与 excludeSkillTypes：
前者至少命中一个，后者一个都不能命中。

## 二、逐槽枚举

每个技能组一个有辅助的槽。候选按类别（力量 / 敏捷 / 智力）分组，
同类别只留实测最好的那颗。

对比基准是该辅助所在技能组的 DPS，不是主输出的 —— 
辅助石影响的是它自己那一组，用主输出作基准会让除主输出组外的槽位一律 ΔDPS = 0。

| 组 | 技能 | 现有辅助 | 实测候选 | 推荐 | ΔDPS | 备选 |
|---|---|---|---|---|---|---|
| 1 | Summon Squire | Rage I、Upheaval | 6 颗 | Zenith I | 无基准 | Amanamu's Tithe(None) |
| 2 | Infernal Step | Rakiata's Flow、Elemental Armament II、Momentum、Medved's Felling、Close Combat II | 6 颗 | Close Combat I | 无基准 | Amanamu's Tithe(None) |
| 4 | Echoing Strikes | Lifetap、Uhtred's Constellation、Heightened Charges、Perpetual Charge | 6 颗 | Amanamu's Tithe | 无基准 | - |
| 5 | Shield Charge | Steadfast II、Rapid Attacks II、Rage III | 6 颗 | Bloodthirst | 无基准 | - |
| 7 | Engage | Rapid Attacks II、Rage III | 6 颗 | Bloodthirst | -852.9 | - |
| 8 | Eviscerate | Close Combat II、Heightened Charges、Momentum、Stoicism II、Rapid Attacks II | 6 颗 | Frantic Rapid Attacks | -3557.0 | Amanamu's Tithe(-3557.0) |
| 10 | Time of Need | Cooldown Recovery II | 6 颗 | Amanamu's Tithe | 无基准 | - |
| 11 | Mana Remnants | Abundant Remnants II、Harmonic Remnants II、Remnant Potency | 6 颗 | Amanamu's Tithe | 无基准 | - |
| 12 | Sandblast | Prolonged Duration II、Close Combat II、Sandstorm、Blade Eruption | 6 颗 | Amanamu's Tithe | 0.0 | - |
| 13 | Herald of Ash | Magnified Area II、Pin | 6 颗 | Pin II | 无基准 | Amanamu's Tithe(None) |

## 三、逐颗实测明细

### 组 1 Summon Squire

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Zenith I | 智力 | Zenith | - | 0 | 无基准 |
| Zenith II | 智力 | Zenith | - | 0 | 无基准 |
| Amanamu's Tithe | 力量 | AmanamusTithe | - | 0 | 无基准 |
| Ancestral Inferno | 力量 | FistOfWar | - | 0 | 无基准 |
| Armour Break | 力量 | BreakEndurance | - | 0 | 无基准 |
| Armour Break II | 力量 | BreakEndurance | - | 0 | 无基准 |
### 组 2 Infernal Step

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Close Combat I | 敏捷 | CloseCombat | - | 0 | 无基准 |
| Amanamu's Tithe | 力量 | AmanamusTithe | - | 0 | 无基准 |
| Ancestral Inferno | 力量 | FistOfWar | - | 0 | 无基准 |
| Armour Break | 力量 | BreakEndurance | - | 0 | 无基准 |
| Armour Break II | 力量 | BreakEndurance | - | 0 | 无基准 |
| Armour Break III | 力量 | BreakEndurance | - | 0 | 无基准 |
### 组 4 Echoing Strikes

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Amanamu's Tithe | 力量 | AmanamusTithe | - | 0 | 无基准 |
| Ancestral Inferno | 力量 | FistOfWar | - | 0 | 无基准 |
| Armour Break | 力量 | BreakEndurance | - | 0 | 无基准 |
| Armour Break II | 力量 | BreakEndurance | - | 0 | 无基准 |
| Armour Break III | 力量 | BreakEndurance | - | 0 | 无基准 |
| Armour Demolisher I | 力量 | ArmourDemolisher | - | 0 | 无基准 |
### 组 5 Shield Charge

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Bloodthirst | 力量 | Rage | - | 0 | 无基准 |
| Rage I | 力量 | Rage | - | 0 | 无基准 |
| Rage II | 力量 | Rage | - | 0 | 无基准 |
| Amanamu's Tithe | 力量 | AmanamusTithe | - | 0 | 无基准 |
| Ancestral Inferno | 力量 | FistOfWar | - | 0 | 无基准 |
| Armour Break | 力量 | BreakEndurance | - | 0 | 无基准 |
### 组 7 Engage

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Bloodthirst | 力量 | Rage | - | 6481.9029277016 | -852.9 |
| Rage I | 力量 | Rage | - | 6481.9029277016 | -852.9 |
| Rage II | 力量 | Rage | - | 6481.9029277016 | -852.9 |
| Amanamu's Tithe | 力量 | AmanamusTithe | - | 6481.9029277016 | -852.9 |
| Ancestral Inferno | 力量 | FistOfWar | - | 6481.9029277016 | -852.9 |
| Armour Break | 力量 | BreakEndurance | - | 6481.9029277016 | -852.9 |
### 组 8 Eviscerate

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Frantic Rapid Attacks | 敏捷 | RapidAttacks | - | 19758.804726358 | -3557.0 |
| Rapid Attacks I | 敏捷 | RapidAttacks | - | 19758.804726358 | -3557.0 |
| Rigwald's Ferocity | 敏捷 | RapidAttacks | - | 19758.804726358 | -3557.0 |
| Amanamu's Tithe | 力量 | AmanamusTithe | - | 19758.804726358 | -3557.0 |
| Ancestral Inferno | 力量 | FistOfWar | - | 19758.804726358 | -3557.0 |
| Armour Break | 力量 | BreakEndurance | - | 19758.804726358 | -3557.0 |
### 组 10 Time of Need

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Amanamu's Tithe | 力量 | AmanamusTithe | - | 0 | 无基准 |
| Ancestral Inferno | 力量 | FistOfWar | - | 0 | 无基准 |
| Armour Break | 力量 | BreakEndurance | - | 0 | 无基准 |
| Armour Break II | 力量 | BreakEndurance | - | 0 | 无基准 |
| Armour Break III | 力量 | BreakEndurance | - | 0 | 无基准 |
| Armour Demolisher I | 力量 | ArmourDemolisher | - | 0 | 无基准 |
### 组 11 Mana Remnants

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Amanamu's Tithe | 力量 | AmanamusTithe | - | 0 | 无基准 |
| Ancestral Inferno | 力量 | FistOfWar | - | 0 | 无基准 |
| Armour Break | 力量 | BreakEndurance | - | 0 | 无基准 |
| Armour Break II | 力量 | BreakEndurance | - | 0 | 无基准 |
| Armour Break III | 力量 | BreakEndurance | - | 0 | 无基准 |
| Armour Demolisher I | 力量 | ArmourDemolisher | - | 0 | 无基准 |
### 组 12 Sandblast

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Amanamu's Tithe | 力量 | AmanamusTithe | - | 5104.2363483783 | 0.0 |
| Ancestral Inferno | 力量 | FistOfWar | - | 5104.2363483783 | 0.0 |
| Armour Break | 力量 | BreakEndurance | - | 5104.2363483783 | 0.0 |
| Armour Break II | 力量 | BreakEndurance | - | 5104.2363483783 | 0.0 |
| Armour Break III | 力量 | BreakEndurance | - | 5104.2363483783 | 0.0 |
| Armour Demolisher I | 力量 | ArmourDemolisher | - | 5104.2363483783 | 0.0 |
### 组 13 Herald of Ash

| 候选 | 类别 | 族 | 需补开的配置项 | 重算后 DPS | ΔDPS |
|---|---|---|---|---|---|
| Pin II | 敏捷 | Pin | - | 0 | 无基准 |
| Pin III | 敏捷 | Pin | - | 0 | 无基准 |
| Amanamu's Tithe | 力量 | AmanamusTithe | - | 0 | 无基准 |
| Ancestral Inferno | 力量 | FistOfWar | - | 0 | 无基准 |
| Armour Break | 力量 | BreakEndurance | - | 0 | 无基准 |
| Armour Break II | 力量 | BreakEndurance | - | 0 | 无基准 |

## 四、读法与边界

- 没有 DPS 基准的组（召唤 / 光环 / 辅助类技能）标「无基准」。
  PoB2 不算这些技能的 DPS，所以换辅助石测不出 ΔDPS，只能靠生存分与机制判断。
- 负的 ΔDPS 说明现有的辅助石比候选强。
  组 8 的现有辅助是 Close Combat II / Momentum / Stoicism II / Rapid Attacks II / Heightened Charges，
  候选里没有能超过它们的。
- 穷举范围：兼容池 303 颗，每槽实测 6 颗（本轮 10 槽），全池未穷举。
  `--limit-per-slot` 可调，`0` 表示全测（很慢）。
- 类别不是互斥：引擎里颜色是乘区计数
  （Modules/CalcSetup.lua:2723-2725 的 RedSupportGems / GreenSupportGems / BlueSupportGems），
  多插同类别会叠乘区。本模块按「同类别只保留一颗候选」去重，
  这是枚举侧的收敛口径，不是引擎的限制。
- 条件型辅助石：statMap 里带 var 的（移动后伤害、消耗怒火等）
  需要先补开 PoB2 的对应配置项，否则会低估。
  CONDITION_CONFIGS 表列了 20 个条件到配置项的映射，
  输出里的「需补开的配置项」列就是需要补开的。

