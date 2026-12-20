# 改进清单：Eviscerate

| 项 | 值 |
|---|---|
| 技能 ID | EvisceratePlayer |
| 标签集 | attack、melee、area、physical、crit |
| 口径来源 | 原生标签 |
| 主输出 DPS | 23315.821310715 |
| PoB2 调用 | 天花板 30 次 + 单条 add 29 次 + 组合实测 10 次 |
| 总耗时 | 1461.26 秒 |
| 验证路径 | full（装备变更走全量：改 char_data -> run_build -> scan_all_dps） |

复现命令：

~~~bash
python poe2-kit/pob2.py improve --skill EvisceratePlayer --add-measure 1 --combo-measure 1 --combo-slots 5 \
    --out-json improve.json --out-md improve.md
~~~

## 一、这个技能该吃的词条族

| 口径 | 要求标签 | 前缀族 | 后缀族 |
|---|---|---|---|
| 物理攻击 | attack + physical | phys_added、phys_inc、phys_to_elem | attack_speed、crit_chance、crit_damage |
| 近战攻击 | attack + melee | phys_added、melee_elem、phys_to_elem | attack_speed、area_eff、crit_chance、crit_damage |

## 二、部位最优词条组合

每个部位在 3 前缀 + 3 后缀的容量约束下选出一组最优词缀。
理论天花板 = T1 乘核心族；性价比 = 中档 T 且覆盖率较高。

| 部位 | 基底 | 理论天花板组合 | 覆盖率 | 性价比组合 | 覆盖率 | 实测 ΔDPS |
|---|---|---|---|---|---|---|
| Gloves | Vaal Mitts | 附加物理 T1 + 近战元素附加与转伤 T1 + 暴击率 T1 + 攻击速度 T1 | 0.1599 | 附加物理 T1 + 近战元素附加与转伤 T1 + 暴击率 T1 | 0.1744 | 4334.1 |
| Amulet | Stellar Amulet | 暴击率 T2 + 暴击伤害 T1 | 0.1382 | 暴击率 T2 | 0.2633 | 1586.0 |
| Helm | Vermeil Circlet | 暴击率 T1 | 0.2633 | 暴击率 T1 | 0.2633 | 604.6 |
| Belt | Plate Belt | 范围 T1 | 0.0098 | 范围 T1 | 0.0098 | 0.0 |
| Jewel x=11 | Ruby | 范围 T1 + 攻击增伤 T1 + 近战增伤 T1 + 范围 T1 + 暴击伤害 T1 | 0.0022 | 范围 T1 + 攻击增伤 T1 + 范围 T1 + 暴击伤害 T1 | 0.0023 | - |
| Jewel x=19 | Ruby | 范围 T1 + 攻击增伤 T1 + 近战增伤 T1 + 范围 T1 + 暴击伤害 T1 | 0.0022 | 范围 T1 + 攻击增伤 T1 + 范围 T1 + 暴击伤害 T1 | 0.0023 | - |
| Jewel x=43 | Ruby | 范围 T1 + 攻击增伤 T1 + 近战增伤 T1 + 范围 T1 + 暴击伤害 T1 | 0.0022 | 范围 T1 + 攻击增伤 T1 + 范围 T1 + 暴击伤害 T1 | 0.0023 | - |
| Jewel x=48 | Ruby | 范围 T1 + 攻击增伤 T1 + 近战增伤 T1 + 范围 T1 + 暴击伤害 T1 | 0.0022 | 范围 T1 + 攻击增伤 T1 + 范围 T1 + 暴击伤害 T1 | 0.0023 | - |
| Offhand2 | Sanctuary Sword | 物理增伤 T1 + 附加物理 T1 + 攻击元素增伤 T1 + 攻击速度 T1 + 暴击率 T1 + 暴击伤害 T1 | 0.1763 | 物理增伤 T1 + 附加物理 T1 + 攻击速度 T1 + 暴击率 T1 + 暴击伤害 T1 | 0.19 | - |
| Ring | Unset Ring | 附加物理 T1 + 近战元素附加与转伤 T1 + 范围 T1 + 暴击率 T1 + 暴击伤害 T1 | 0.0621 | 附加物理 T1 + 近战元素附加与转伤 T1 + 范围 T1 + 暴击率 T1 | 0.0734 | - |
| Ring2 | Unset Ring | 附加物理 T1 + 近战元素附加与转伤 T1 + 范围 T1 + 暴击率 T1 + 暴击伤害 T1 | 0.0621 | 附加物理 T1 + 近战元素附加与转伤 T1 + 范围 T1 + 暴击率 T1 | 0.0734 | - |
| Weapon | Twilight Longsword | 物理增伤 T1 + 附加物理 T1 + 攻击元素增伤 T1 + 攻击速度 T1 + 暴击率 T1 + 暴击伤害 T1 | 0.1792 | 物理增伤 T1 + 附加物理 T1 + 攻击速度 T1 + 暴击率 T1 + 暴击伤害 T1 | 0.1917 | - |
| Weapon2 | Sanctuary Sword | 物理增伤 T1 + 附加物理 T1 + 攻击元素增伤 T1 + 攻击速度 T1 + 暴击率 T1 + 暴击伤害 T1 | 0.1763 | 物理增伤 T1 + 附加物理 T1 + 攻击速度 T1 + 暴击率 T1 + 暴击伤害 T1 | 0.19 | - |

### 当前装备逐条对照

**Gloves**（Vaal Mitts）

- 该留：Adds 2 to 64 Lightning damage to Attacks、16% increased Attack Speed、Adds 23 to 36 Fire damage to Attacks
- 该换：Leech 8.39% of Physical Attack Damage as Life、99% increased Armour、+43% of Armour also applies to Elemental Damage
- 换成最优组合的实测 ΔDPS：4334.1

**Amulet**（Stellar Amulet）

- 该留：+7 to all Attributes
- 该换：35% increased Armour、26% increased Evasion Rating、+62 to maximum Energy Shield、+2 to Level of all Melee Skills、+22 to all Attributes、+14% to all Elemental Resistances
- 换成最优组合的实测 ΔDPS：1586.0

**Helm**（Vermeil Circlet）

- 该留：无
- 该换：121% increased Energy Shield、+171 to Accuracy Rating、+10 to all Attributes、-10% to Fire Resistance、Increases and Reductions to Spell damage also apply to Attacks
- 换成最优组合的实测 ΔDPS：604.6

**Belt**（Plate Belt）

- 该留：Gain 10% of Physical Damage as Extra Fire Damage、+169 to Armour、has +2 charm slots
- 该换：+10 to Strength、+27% to Fire Resistance、+32% of Armour also applies to Fire Damage、Enemies in your Presence Gain 10% of their Physical Damage as Extra Fire Damage、+10% of Fire Damage prevented Recouped as Life
- 换成最优组合的实测 ΔDPS：0.0

**Offhand2**（Sanctuary Sword）

- 该留：Adds 9 to 20 Physical Damage、13% increased Attack Speed
- 该换：+11 to Dexterity、Engage applies Parried on Hit while in Off-hand  Hits do not remove the Parried Debuff while in your Main Hand  All Hits count as Consuming the Parried Debuff while in your Main Hand

**Ring**（Unset Ring）

- 该留：Adds 18 to 27 Cold damage to Attacks、Adds 3 to 64 Lightning damage to Attacks、8% increased Attack Speed、Grants 1 additional Skill Slot
- 该换：+146 to maximum Mana、+38% to Cold Resistance、54% increased Mana Regeneration Rate

**Ring2**（Unset Ring）

- 该留：Adds 11 to 20 Physical Damage to Attacks、Adds 27 to 44 Fire damage to Attacks、9% increased Attack Speed、Grants 1 additional Skill Slot
- 该换：+137 to maximum Life、+39% to Fire Resistance、Gain 38 Life per enemy killed

**Weapon**（Twilight Longsword）

- 该留：15% increased Attack Speed、Bejewelled
- 该换：Deal no Physical Damage、Adds 259 to 409 Fire Damage、Hits with this Weapon always Ignite targets that are on Full Life、Gain 12% of Damage as Extra Fire Damage per Sacrificial Flame、Gain 1 Frenzy Charge every 1 second while at maximum Sacrificial Flame

**Weapon2**（Sanctuary Sword）

- 该留：Adds 10 to 17 Physical Damage、12% increased Attack Speed
- 该换：+16 to Dexterity、Engage applies Parried on Hit while in Off-hand  Hits do not remove the Parried Debuff while in your Main Hand  All Hits count as Consuming the Parried Debuff while in your Main Hand

## 三、单条补词条建议（add 语义实测）

| 部位 | 族 | 候选词缀 | ΔDPS | Δ生存 |
|---|---|---|---|---|
| Weapon | 攻击元素增伤 | (34-47)% increased Elemental Damage with | 2340.7 | 0.0 |
| Amulet | 暴击率 | (10-14)% increased Critical Hit Chance | 213.4 | 0.0 |
| Helm | 暴击率 | (10-14)% increased Critical Hit Chance | 213.4 | 0.0 |
| Gloves | 附加物理 | Adds (1-2) to 3 Physical Damage to Attac | 22.4 | 0.0 |
| Ring | 附加物理 | Adds (1-2) to 3 Physical Damage to Attac | 22.4 | 0.0 |
| Amulet | 生命上限 | +(10-19) to maximum Life | 0.0 | 15.0 |
| Belt | 范围 | Minions have (5-8)% increased Area of Ef | 0.0 | 0.0 |
| Belt | 生命上限 | +(10-19) to maximum Life | 0.0 | 15.0 |
| BodyArmour | 火焰抗性 | +(6-10)% to Fire Resistance | 0.0 | 800.0 |
| Boots | 生命上限 | +(10-19) to maximum Life | 0.0 | 15.0 |
| Gloves | 生命上限 | +(10-19) to maximum Life | 0.0 | 15.0 |
| Helm | 生命上限 | +(10-19) to maximum Life | 0.0 | 15.0 |
| Jewel x=11 | 范围 | (4-6)% increased Area of Effect | 0.0 | 0.0 |
| Jewel x=11 | 生命上限 | Minions have (8-12)% increased maximum L | 0.0 | 0.0 |
| Jewel x=19 | 范围 | (4-6)% increased Area of Effect | 0.0 | 0.0 |
| Jewel x=19 | 生命上限 | Minions have (8-12)% increased maximum L | 0.0 | 0.0 |
| Jewel x=43 | 范围 | (4-6)% increased Area of Effect | 0.0 | 0.0 |
| Jewel x=43 | 生命上限 | Minions have (8-12)% increased maximum L | 0.0 | 0.0 |
| Jewel x=48 | 范围 | (4-6)% increased Area of Effect | 0.0 | 0.0 |
| Jewel x=48 | 生命上限 | Minions have (8-12)% increased maximum L | 0.0 | 0.0 |
| Offhand | 生命上限 | +(10-19) to maximum Life | 0.0 | 0.0 |
| Offhand2 | 攻击元素增伤 | (19-35)% increased Elemental Damage with | 0.0 | 0.0 |
| Offhand2 | 护甲 | Break (50-75)% increased Armour | 0.0 | 0.0 |
| Ring | 生命上限 | +(10-19) to maximum Life | 0.0 | 15.0 |
| Ring2 | 范围 | Spell Skills have (6-8)% increased Area  | 0.0 | 0.0 |
| Ring2 | 闪避 | +(8-17) to Evasion Rating | 0.0 | 2.3 |
| Weapon | 护甲 | Break (50-75)% increased Armour | 0.0 | 0.0 |
| Weapon2 | 攻击元素增伤 | (19-35)% increased Elemental Damage with | 0.0 | 0.0 |
| Weapon2 | 护甲 | Break (50-75)% increased Armour | 0.0 | 0.0 |

生存向 add 实测为正 8 条。

| 部位 | 族 | 候选词缀 | Δ生存 |
|---|---|---|---|
| Amulet | 生命上限 | +(10-19) to maximum Life | 15.0 |
| Belt | 生命上限 | +(10-19) to maximum Life | 15.0 |
| BodyArmour | 火焰抗性 | +(6-10)% to Fire Resistance | 800.0 |
| Boots | 生命上限 | +(10-19) to maximum Life | 15.0 |
| Gloves | 生命上限 | +(10-19) to maximum Life | 15.0 |
| Helm | 生命上限 | +(10-19) to maximum Life | 15.0 |
| Ring | 生命上限 | +(10-19) to maximum Life | 15.0 |
| Ring2 | 闪避 | +(8-17) to Evasion Rating | 2.3 |

## 四、每个部位的当前 vs 天花板

### 输出线

| 部位 | 基底 | 天花板前缀 | 天花板后缀 | 已覆盖 | 缺核心族 | 档差 | ΔDPS 上界 | Δ生存上界 |
|---|---|---|---|---|---|---|---|---|
| Amulet | Stellar Amulet | - | 暴击率 T1（稀）、暴击伤害 T1（稀） | - | 暴击率(suffix)、暴击伤害(suffix) | - | -2927.3 | -4303.4 |
| Belt | Plate Belt | - | 范围 T1（稀） | - | 范围(suffix) | - | -443.5 | -2710.0 |
| Gloves | Vaal Mitts | 近战元素附加与转伤 T1、附加物理 T1 | 攻击速度 T1、暴击率 T1 | 近战元素附加与转伤(T1→T1)、攻击速度(T1→T1) | 附加物理(prefix)、暴击率(suffix) | - | 371.6 | 0.0 |
| Helm | Vermeil Circlet | - | 暴击率 T1 | - | 暴击率(suffix) | - | -3078.7 | 990.0 |
| Jewel x=11 | Ruby | 范围 T1（稀）、攻击增伤 T1（稀）、近战增伤 T1（稀） | 范围 T1（稀）、暴击伤害 T1（稀） | - | 范围(prefix)、攻击增伤(prefix)、近战增伤(prefix)、范围(suffix)、暴击伤害(suffix) | - | 0.0 | 0.0 |
| Jewel x=19 | Ruby | 范围 T1（稀）、攻击增伤 T1（稀）、近战增伤 T1（稀） | 范围 T1（稀）、暴击伤害 T1（稀） | - | 范围(prefix)、攻击增伤(prefix)、近战增伤(prefix)、范围(suffix)、暴击伤害(suffix) | - | 0.0 | 0.0 |
| Jewel x=43 | Ruby | 范围 T1（稀）、攻击增伤 T1（稀）、近战增伤 T1（稀） | 范围 T1（稀）、暴击伤害 T1（稀） | - | 范围(prefix)、攻击增伤(prefix)、近战增伤(prefix)、范围(suffix)、暴击伤害(suffix) | - | 0.0 | 0.0 |
| Jewel x=48 | Ruby | 范围 T1（稀）、攻击增伤 T1（稀）、近战增伤 T1（稀） | 范围 T1（稀）、暴击伤害 T1（稀） | - | 范围(prefix)、攻击增伤(prefix)、近战增伤(prefix)、范围(suffix)、暴击伤害(suffix) | - | 0.0 | 0.0 |
| Offhand2 | Sanctuary Sword | 攻击元素增伤 T1、附加物理 T1、物理增伤 T1 | 攻击速度 T1、暴击率 T1、暴击伤害 T1 | 附加物理(T1→T1)、攻击速度(T1→T1) | 攻击元素增伤(prefix)、物理增伤(prefix)、暴击率(suffix)、暴击伤害(suffix) | - | 0.0 | 0.0 |
| Ring | Unset Ring | 近战元素附加与转伤 T1、附加物理 T1 | 范围 T1（稀）、暴击率 T1（稀）、暴击伤害 T1（稀） | 近战元素附加与转伤(T1→T1) | 附加物理(prefix)、范围(suffix)、暴击率(suffix)、暴击伤害(suffix) | - | -853.5 | -3800.0 |
| Ring2 | Unset Ring | 近战元素附加与转伤 T1、附加物理 T1 | 范围 T1（稀）、暴击率 T1（稀）、暴击伤害 T1（稀） | 近战元素附加与转伤(T1→T1)、附加物理(T1→T1) | 范围(suffix)、暴击率(suffix)、暴击伤害(suffix) | - | -1134.5 | -4037.0 |
| Weapon | Twilight Longsword | 攻击元素增伤 T1、附加物理 T1、物理增伤 T1 | 攻击速度 T1、暴击率 T1、暴击伤害 T1 | 攻击速度(T1→T1) | 攻击元素增伤(prefix)、附加物理(prefix)、物理增伤(prefix)、暴击率(suffix)、暴击伤害(suffix) | - | 8529.1 | 0.0 |
| Weapon2 | Sanctuary Sword | 攻击元素增伤 T1、附加物理 T1、物理增伤 T1 | 攻击速度 T1、暴击率 T1、暴击伤害 T1 | 附加物理(T1→T1)、攻击速度(T1→T1) | 攻击元素增伤(prefix)、物理增伤(prefix)、暴击率(suffix)、暴击伤害(suffix) | - | 0.0 | 0.0 |

### 生存线

| 部位 | 基底 | 天花板前缀 | 天花板后缀 | 已覆盖 | 缺核心族 | 档差 | ΔDPS 上界 | Δ生存上界 |
|---|---|---|---|---|---|---|---|---|
| Amulet | Stellar Amulet | 生命上限 T1（稀）、能量护盾 T1（稀）、护甲 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 能量护盾(T1→T1)、护甲(T1→T1) | 生命上限(prefix)、火焰抗性(suffix)、冰霜抗性(suffix)、闪电抗性(suffix) | - | -3933.4 | 6841.4 |
| Belt | Plate Belt | 生命上限 T1（稀）、能量护盾 T1（稀）、护甲 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 护甲(T1→T1)、火焰抗性(T1→T1) | 生命上限(prefix)、能量护盾(prefix)、冰霜抗性(suffix)、闪电抗性(suffix) | - | -273.6 | 6907.9 |
| BodyArmour | Seastorm Mantle | 生命上限 T1、护甲 T1 | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 生命上限(T1→T1)、护甲(T1→T1)、闪电抗性(T1→T1) | 火焰抗性(suffix)、冰霜抗性(suffix) | - | 0.0 | 9033.0 |
| Boots | Runeforged Ornate Greaves | 生命上限 T1、护甲 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 护甲(T1→T1)、冰霜抗性(T1→T1)、闪电抗性(T1→T1) | 生命上限(prefix)、火焰抗性(suffix) | - | 0.0 | 5759.0 |
| Gloves | Vaal Mitts | 生命上限 T1、护甲 T1 | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 护甲(T1→T1) | 生命上限(prefix)、火焰抗性(suffix)、冰霜抗性(suffix)、闪电抗性(suffix) | - | -4402.5 | 9159.0 |
| Helm | Vermeil Circlet | 生命上限 T1、能量护盾 T1 | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 火焰抗性(-→T1) | 生命上限(prefix)、能量护盾(prefix)、冰霜抗性(suffix)、闪电抗性(suffix) | 火焰抗性 差 T1 档 | -3566.1 | 9169.0 |
| Jewel x=11 | Ruby | 生命上限 T1（稀）、护甲 T1（稀） | 护甲 T1（稀）、生命回复 T1（稀）、药剂充能 T1 | - | 生命上限(prefix)、护甲(prefix)、护甲(suffix)、生命回复(suffix)、药剂充能(suffix) | - | 0.0 | 0.0 |
| Jewel x=19 | Ruby | 生命上限 T1（稀）、护甲 T1（稀） | 护甲 T1（稀）、生命回复 T1（稀）、药剂充能 T1 | - | 生命上限(prefix)、护甲(prefix)、护甲(suffix)、生命回复(suffix)、药剂充能(suffix) | - | 0.0 | 0.0 |
| Jewel x=43 | Ruby | 生命上限 T1（稀）、护甲 T1（稀） | 护甲 T1（稀）、生命回复 T1（稀）、药剂充能 T1 | - | 生命上限(prefix)、护甲(prefix)、护甲(suffix)、生命回复(suffix)、药剂充能(suffix) | - | 0.0 | 0.0 |
| Jewel x=48 | Ruby | 生命上限 T1（稀）、护甲 T1（稀） | 护甲 T1（稀）、生命回复 T1（稀）、药剂充能 T1 | - | 生命上限(prefix)、护甲(prefix)、护甲(suffix)、生命回复(suffix)、药剂充能(suffix) | - | 0.0 | 0.0 |
| Offhand | Blacksteel Tower Shield | 生命上限 T1、护甲 T1 | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 护甲(T1→T1)、火焰抗性(T1→T1) | 生命上限(prefix)、冰霜抗性(suffix)、闪电抗性(suffix) | - | 0.0 | 0.0 |
| Offhand2 | Sanctuary Sword | - | 护甲 T1、药剂充能 T1 | - | 护甲(suffix)、药剂充能(suffix) | - | 0.0 | 0.0 |
| Ring | Unset Ring | 生命上限 T1（稀）、闪避 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 冰霜抗性(T1→T1) | 生命上限(prefix)、闪避(prefix)、火焰抗性(suffix)、闪电抗性(suffix) | - | -2822.6 | 5241.0 |
| Ring2 | Unset Ring | 生命上限 T1（稀）、闪避 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 生命上限(T3→T1)、火焰抗性(T1→T1) | 闪避(prefix)、冰霜抗性(suffix)、闪电抗性(suffix) | 生命上限 差 T1 档 | -3119.0 | 5504.0 |
| Weapon | Twilight Longsword | - | 护甲 T1、药剂充能 T1 | - | 护甲(suffix)、药剂充能(suffix) | - | -16093.9 | 0.0 |
| Weapon2 | Sanctuary Sword | - | 护甲 T1、药剂充能 T1 | - | 护甲(suffix)、药剂充能(suffix) | - | 0.0 | 0.0 |

## 五、生存线缺口

| 部位 | 基底 | 缺 | 族 | Δ生存上界 |
|---|---|---|---|---|
| Amulet | Stellar Amulet | 生命上限 | life | 6841.4 |
| Amulet | Stellar Amulet | 火焰抗性 | res_fire | 6841.4 |
| Amulet | Stellar Amulet | 冰霜抗性 | res_cold | 6841.4 |
| Amulet | Stellar Amulet | 闪电抗性 | res_lightning | 6841.4 |
| Belt | Plate Belt | 生命上限 | life | 6907.9 |
| Belt | Plate Belt | 能量护盾 | es | 6907.9 |
| Belt | Plate Belt | 冰霜抗性 | res_cold | 6907.9 |
| Belt | Plate Belt | 闪电抗性 | res_lightning | 6907.9 |
| BodyArmour | Seastorm Mantle | 火焰抗性 | res_fire | 9033.0 |
| BodyArmour | Seastorm Mantle | 冰霜抗性 | res_cold | 9033.0 |
| Boots | Runeforged Ornate Greaves | 生命上限 | life | 5759.0 |
| Boots | Runeforged Ornate Greaves | 火焰抗性 | res_fire | 5759.0 |
| Gloves | Vaal Mitts | 生命上限 | life | 9159.0 |
| Gloves | Vaal Mitts | 火焰抗性 | res_fire | 9159.0 |
| Gloves | Vaal Mitts | 冰霜抗性 | res_cold | 9159.0 |
| Gloves | Vaal Mitts | 闪电抗性 | res_lightning | 9159.0 |
| Helm | Vermeil Circlet | 生命上限 | life | 9169.0 |
| Helm | Vermeil Circlet | 能量护盾 | es | 9169.0 |
| Helm | Vermeil Circlet | 冰霜抗性 | res_cold | 9169.0 |
| Helm | Vermeil Circlet | 闪电抗性 | res_lightning | 9169.0 |

## 六、市场搜索锚（组合级）

| 部位 | 词条族 | T 等 | 覆盖率 | 稀有 |
|---|---|---|---|---|
| Amulet | 暴击率 | T2 | 0.263301 | 否 |
| Amulet | 暴击伤害 | T1 | 0.013029 | 是 |
| Gloves | 附加物理 | T1 | 0.133008 | 否 |
| Gloves | 近战元素附加与转伤 | T1 | 0.127036 | 否 |
| Gloves | 暴击率 | T1 | 0.263301 | 否 |
| Gloves | 攻击速度 | T1 | 0.116178 | 否 |
| Helm | 暴击率 | T1 | 0.263301 | 否 |
| Jewel x=11 | 范围 | T1 | 0.002172 | 是 |
| Jewel x=11 | 攻击增伤 | T1 | 0.002172 | 是 |
| Jewel x=11 | 近战增伤 | T1 | 0.001629 | 是 |
| Jewel x=11 | 范围 | T1 | 0.002172 | 是 |
| Jewel x=11 | 暴击伤害 | T1 | 0.002714 | 是 |
| Jewel x=19 | 范围 | T1 | 0.002172 | 是 |
| Jewel x=19 | 攻击增伤 | T1 | 0.002172 | 是 |
| Jewel x=19 | 近战增伤 | T1 | 0.001629 | 是 |
| Jewel x=19 | 范围 | T1 | 0.002172 | 是 |
| Jewel x=19 | 暴击伤害 | T1 | 0.002714 | 是 |
| Jewel x=43 | 范围 | T1 | 0.002172 | 是 |
| Jewel x=43 | 攻击增伤 | T1 | 0.002172 | 是 |
| Jewel x=43 | 近战增伤 | T1 | 0.001629 | 是 |
| Jewel x=43 | 范围 | T1 | 0.002172 | 是 |
| Jewel x=43 | 暴击伤害 | T1 | 0.002714 | 是 |
| Jewel x=48 | 范围 | T1 | 0.002172 | 是 |
| Jewel x=48 | 攻击增伤 | T1 | 0.002172 | 是 |
| Jewel x=48 | 近战增伤 | T1 | 0.001629 | 是 |

市场搜索计划共 12 条（按组合建议的 DPS 上界收窄）。

## 七、PoB2 未导入的部位

- Offhand（基底 Blacksteel Tower Shield）：char_data 的 name 与基底不一致，PoB2 按 name 匹配基底，所以这个部位导不进去

