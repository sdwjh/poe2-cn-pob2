# 改进清单：Eye of Winter

| 项 | 值 |
|---|---|
| 技能 ID | EyeOfWinterPlayer |
| 标签集 | spell、projectile、cold、totem、trigger |
| 口径来源 | 原生标签 |
| 主输出 DPS | 23315.821310715 |
| PoB2 调用 | 天花板 25 次 + 单条 add 24 次 + 组合实测 13 次 |
| 总耗时 | 1340.17 秒 |
| 验证路径 | full（装备变更走全量：改 char_data -> run_build -> scan_all_dps） |

复现命令：

~~~bash
python poe2-kit/pob2.py improve --skill EyeOfWinterPlayer --add-measure 1 --combo-measure 1 --combo-slots 5 \
    --out-json improve.json --out-md improve.md
~~~

## 一、这个技能该吃的词条族

| 口径 | 要求标签 | 前缀族 | 后缀族 |
|---|---|---|---|
| 冰霜法术 | cold + spell | cold_added、cold_inc | cast_speed、crit_chance、crit_damage、cold_pen |
| 远程法术 | projectile + spell | projectile_inc、spell_inc | cast_speed、crit_chance、crit_damage |

## 二、部位最优词条组合

每个部位在 3 前缀 + 3 后缀的容量约束下选出一组最优词缀。
理论天花板 = T1 乘核心族；性价比 = 中档 T 且覆盖率较高。

| 部位 | 基底 | 理论天花板组合 | 覆盖率 | 性价比组合 | 覆盖率 | 实测 ΔDPS |
|---|---|---|---|---|---|---|
| Ring | Unset Ring | 附加冰霜 T1 + 冰霜增伤 T1 + 法术增伤 T1 + 施法速度 T1 | 0.0476 | 附加冰霜 T1 + 冰霜增伤 T1 + 施法速度 T1 | 0.0579 | 3224.7 |
| Amulet | Stellar Amulet | 法术增伤 T1 + 施法速度 T1 | 0.013 | 法术增伤 T1 + 施法速度 T1 | 0.013 | 2859.9 |
| Gloves | Vaal Mitts | 附加冰霜 T1 | 0.127 | 附加冰霜 T1 | 0.127 | 785.6 |
| Belt | Plate Belt | 法术增伤 T1 + 施法速度 T1 | 0.0098 | 法术增伤 T1 + 施法速度 T1 | 0.0098 | 0.0 |
| Offhand2 | Sanctuary Sword | 附加冰霜 T1 | 0.1075 | 附加冰霜 T1 | 0.1075 | 0.0 |
| Ring2 | Unset Ring | 附加冰霜 T1 + 冰霜增伤 T1 + 法术增伤 T1 + 施法速度 T1 | 0.0476 | 附加冰霜 T1 + 冰霜增伤 T1 + 施法速度 T1 | 0.0579 | - |
| Weapon | Twilight Longsword | 附加冰霜 T1 | 0.1162 | 附加冰霜 T1 | 0.1162 | - |
| Weapon2 | Sanctuary Sword | 附加冰霜 T1 | 0.1075 | 附加冰霜 T1 | 0.1075 | - |

### 当前装备逐条对照

**Ring**（Unset Ring）

- 该留：Adds 18 to 27 Cold damage to Attacks、Grants 1 additional Skill Slot
- 该换：Adds 3 to 64 Lightning damage to Attacks、+146 to maximum Mana、+38% to Cold Resistance、54% increased Mana Regeneration Rate、8% increased Attack Speed
- 换成最优组合的实测 ΔDPS：3224.7

**Amulet**（Stellar Amulet）

- 该留：+7 to all Attributes
- 该换：35% increased Armour、26% increased Evasion Rating、+62 to maximum Energy Shield、+2 to Level of all Melee Skills、+22 to all Attributes、+14% to all Elemental Resistances
- 换成最优组合的实测 ΔDPS：2859.9

**Gloves**（Vaal Mitts）

- 该留：无
- 该换：Leech 8.39% of Physical Attack Damage as Life、99% increased Armour、Adds 2 to 64 Lightning damage to Attacks、16% increased Attack Speed、+43% of Armour also applies to Elemental Damage、Adds 23 to 36 Fire damage to Attacks
- 换成最优组合的实测 ΔDPS：785.6

**Belt**（Plate Belt）

- 该留：+169 to Armour、has +2 charm slots
- 该换：Gain 10% of Physical Damage as Extra Fire Damage、+10 to Strength、+27% to Fire Resistance、+32% of Armour also applies to Fire Damage、Enemies in your Presence Gain 10% of their Physical Damage as Extra Fire Damage、+10% of Fire Damage prevented Recouped as Life
- 换成最优组合的实测 ΔDPS：0.0

**Offhand2**（Sanctuary Sword）

- 该留：无
- 该换：Adds 9 to 20 Physical Damage、13% increased Attack Speed、+11 to Dexterity、Engage applies Parried on Hit while in Off-hand  Hits do not remove the Parried Debuff while in your Main Hand  All Hits count as Consuming the Parried Debuff while in your Main Hand
- 换成最优组合的实测 ΔDPS：0.0

**Ring2**（Unset Ring）

- 该留：Grants 1 additional Skill Slot
- 该换：Adds 11 to 20 Physical Damage to Attacks、Adds 27 to 44 Fire damage to Attacks、+137 to maximum Life、+39% to Fire Resistance、Gain 38 Life per enemy killed、9% increased Attack Speed

**Weapon**（Twilight Longsword）

- 该留：Bejewelled
- 该换：Deal no Physical Damage、Adds 259 to 409 Fire Damage、15% increased Attack Speed、Hits with this Weapon always Ignite targets that are on Full Life、Gain 12% of Damage as Extra Fire Damage per Sacrificial Flame、Gain 1 Frenzy Charge every 1 second while at maximum Sacrificial Flame

**Weapon2**（Sanctuary Sword）

- 该留：无
- 该换：Adds 10 to 17 Physical Damage、12% increased Attack Speed、+16 to Dexterity、Engage applies Parried on Hit while in Off-hand  Hits do not remove the Parried Debuff while in your Main Hand  All Hits count as Consuming the Parried Debuff while in your Main Hand

## 三、单条补词条建议（add 语义实测）

| 部位 | 族 | 候选词缀 | ΔDPS | Δ生存 |
|---|---|---|---|---|
| Amulet | 法术增伤 | (9-14)% increased Spell Damage | 684.7 | 0.0 |
| Weapon | 附加冰霜 | Adds (2-3) to (4-6) Cold Damage | 103.5 | 0.0 |
| Gloves | 附加冰霜 | Adds 1 to (2-3) Cold damage to Attacks | 51.4 | 0.0 |
| Ring2 | 附加冰霜 | Adds 1 to (2-3) Cold damage to Attacks | 51.4 | 0.0 |
| Ring | 冰霜增伤 | (8-12)% increased Cold Damage | 13.6 | 0.0 |
| Amulet | 生命上限 | +(10-19) to maximum Life | 0.0 | 15.0 |
| Belt | 法术增伤 | (20-25)% increased Spell Damage during a | 0.0 | 0.0 |
| Belt | 生命上限 | +(10-19) to maximum Life | 0.0 | 15.0 |
| BodyArmour | 火焰抗性 | +(6-10)% to Fire Resistance | 0.0 | 800.0 |
| Boots | 生命上限 | +(10-19) to maximum Life | 0.0 | 15.0 |
| Gloves | 生命上限 | +(10-19) to maximum Life | 0.0 | 15.0 |
| Helm | 生命上限 | +(10-19) to maximum Life | 0.0 | 15.0 |
| Jewel x=11 | 生命上限 | Minions have (8-12)% increased maximum L | 0.0 | 0.0 |
| Jewel x=19 | 生命上限 | Minions have (8-12)% increased maximum L | 0.0 | 0.0 |
| Jewel x=43 | 生命上限 | Minions have (8-12)% increased maximum L | 0.0 | 0.0 |
| Jewel x=48 | 生命上限 | Minions have (8-12)% increased maximum L | 0.0 | 0.0 |
| Offhand | 生命上限 | +(10-19) to maximum Life | 0.0 | 0.0 |
| Offhand2 | 附加冰霜 | Adds (1-2) to (3-4) Cold Damage | 0.0 | 0.0 |
| Offhand2 | 护甲 | Break (50-75)% increased Armour | 0.0 | 0.0 |
| Ring | 生命上限 | +(10-19) to maximum Life | 0.0 | 15.0 |
| Ring2 | 闪避 | +(8-17) to Evasion Rating | 0.0 | 2.3 |
| Weapon | 护甲 | Break (50-75)% increased Armour | 0.0 | 0.0 |
| Weapon2 | 附加冰霜 | Adds (1-2) to (3-4) Cold Damage | 0.0 | 0.0 |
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
| Amulet | Stellar Amulet | 法术增伤 T1（稀） | 施法速度 T1（稀） | - | 法术增伤(prefix)、施法速度(suffix) | - | -2927.3 | -4303.4 |
| Belt | Plate Belt | 法术增伤 T1（稀） | 施法速度 T1（稀） | - | 法术增伤(prefix)、施法速度(suffix) | - | -443.5 | -2710.0 |
| Gloves | Vaal Mitts | 附加冰霜 T1 | - | - | 附加冰霜(prefix) | - | 371.6 | 0.0 |
| Offhand2 | Sanctuary Sword | 附加冰霜 T1 | - | - | 附加冰霜(prefix) | - | 0.0 | 0.0 |
| Ring | Unset Ring | 附加冰霜 T1、冰霜增伤 T1（稀）、法术增伤 T1（稀） | 施法速度 T1（稀） | 附加冰霜(T1→T1) | 冰霜增伤(prefix)、法术增伤(prefix)、施法速度(suffix) | - | 20.4 | -3800.0 |
| Ring2 | Unset Ring | 附加冰霜 T1、冰霜增伤 T1（稀）、法术增伤 T1（稀） | 施法速度 T1（稀） | - | 附加冰霜(prefix)、冰霜增伤(prefix)、法术增伤(prefix)、施法速度(suffix) | - | -242.7 | -4037.0 |
| Weapon | Twilight Longsword | 附加冰霜 T1 | - | - | 附加冰霜(prefix) | - | -12885.1 | 0.0 |
| Weapon2 | Sanctuary Sword | 附加冰霜 T1 | - | - | 附加冰霜(prefix) | - | 0.0 | 0.0 |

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
| Amulet | 法术增伤 | T1 | 0.013029 | 是 |
| Amulet | 施法速度 | T1 | 0.013029 | 是 |
| Belt | 施法速度 | T1 | 0.009772 | 是 |
| Gloves | 附加冰霜 | T1 | 0.127036 | 否 |
| Ring | 附加冰霜 | T1 | 0.127036 | 否 |
| Ring | 冰霜增伤 | T1 | 0.01683 | 是 |
| Ring | 法术增伤 | T1 | 0.01683 | 是 |
| Ring | 施法速度 | T1 | 0.029859 | 是 |
| Ring2 | 附加冰霜 | T1 | 0.127036 | 否 |
| Ring2 | 冰霜增伤 | T1 | 0.01683 | 是 |
| Ring2 | 法术增伤 | T1 | 0.01683 | 是 |
| Ring2 | 施法速度 | T1 | 0.029859 | 是 |
| Weapon | 附加冰霜 | T1 | 0.116178 | 否 |
| Weapon2 | 附加冰霜 | T1 | 0.107492 | 否 |

市场搜索计划共 10 条（按组合建议的 DPS 上界收窄）。

## 七、PoB2 未导入的部位

- Offhand（基底 Blacksteel Tower Shield）：char_data 的 name 与基底不一致，PoB2 按 name 匹配基底，所以这个部位导不进去

