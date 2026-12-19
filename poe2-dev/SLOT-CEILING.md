# 部位天花板对照样例

缺口表说「这个部位缺哪条族」，这里说「这个部位在 3 前缀 + 3 后缀的容量约束下，
能堆到的上限长什么样，离现在差多远」。

全部数值来自 PoB2 重算：天花板组合与当前装备各喂一次，两者之差 = 离天花板多远。

复现命令：

```bash
python poe2-kit/slot_ceiling.py --data-dir poe2-kit/data/roles/poe2-cn-wegame-1.0 \
    --skill Eviscerate --out ceiling.json
```

## 一、基线

| 项 | 值 |
|---|---|
| 目标技能 | Eviscerate |
| 标签集 | attack、melee、area、physical、crit |
| 主输出 DPS | 23315.821310715 |
| 生存评分(ws1) | 16014.3 |

## 二、伤害类型口径

### 物理攻击（要求标签：attack、melee、physical）

| 前缀族 | 后缀族 |
|---|---|
| phys_added、phys_inc、phys_to_elem、attack_elem | crit_chance、crit_damage、attack_speed |
### 近战攻击（要求标签：attack、melee）

| 前缀族 | 后缀族 |
|---|---|
| phys_added、melee_elem | melee_inc、attack_speed、area_eff、crit_chance |

## 三、部位天花板组合与现有装备对照

每个部位的天花板组合（核心族 x T1），以及与当前装备的逐族对照。
「档差」是当前档位到 T1 的差；「无关占位」是当前装备上命中了但不在天花板核心族里的词缀。

### 输出线

| 部位 | 天花板前缀 | 天花板后缀 | 已覆盖 | 缺核心族 | 档差 | 无关占位 | 市场要找 |
|---|---|---|---|---|---|---|---|
| Amulet | - | 暴击率 T1((35-40)% increased Critical Hit Chance)、暴击伤害 T1((35-39)% increased Critical Damage Bonus) | - | 暴击率(suffix)、暴击伤害(suffix) | - | armour、evasion、es、res_all | 暴击率 T43 左右（T1 上限 72）、暴击伤害 T44 左右（T1 上限 74） |
| Belt | - | 范围 T1(Minions have (21-24)% increased Area of Effect) | - | 范围(suffix) | - | phys_to_elem、melee_elem、res_fire、armour | 范围 T44 左右（T1 上限 73） |
| BodyArmour | - | - | - | - | - | armour、es、life、regen、res_lightning、dmg_taken | - |
| Boots | - | - | - | - | - | armour、res_lightning、res_cold | - |
| Gloves | 近战元素附加与转伤 T1(Adds (25-29) to (37-45) Fire damage to Attacks)、附加物理 T1(Adds (12-19) to (22-32) Physical Damage to Attacks) | 攻击速度 T1((14-16)% increased Attack Speed)、暴击率 T1((30-34)% increased Critical Hit Chance) | 近战元素附加与转伤(0→75)、攻击速度(0→60) | 附加物理(prefix)、暴击率(suffix) | 近战元素附加与转伤 差 75、攻击速度 差 60 | leech、armour、lightning_added、fire_added | 近战元素附加与转伤 T45 左右（T1 上限 75）、附加物理 T45 左右（T1 上限 75）、攻击速度 T36 左右（T1 上限 60）、暴击率 T35 左右（T1 上限 58） |
| Helm | - | 暴击率 T1((30-34)% increased Critical Hit Chance) | - | 暴击率(suffix) | - | res_fire | 暴击率 T35 左右（T1 上限 58） |
| Jewel x=11 | 范围 T1((4-6)% increased Area of Effect)、攻击增伤 T1((8-12)% increased Attack Damage)、近战增伤 T1((8-12)% increased Melee Damage) | 范围 T1(Sand Disks have (4-6)% increased Area of Effect)、暴击伤害 T1((12-18)% increased Critical Damage Bonus) | - | 范围(prefix)、攻击增伤(prefix)、近战增伤(prefix)、范围(suffix)、暴击伤害(suffix) | - | - | 范围 T1 左右（T1 上限 1）、攻击增伤 T1 左右（T1 上限 1）、近战增伤 T1 左右（T1 上限 1）、范围 T1 左右（T1 上限 1）、暴击伤害 T1 左右（T1 上限 1） |
| Jewel x=19 | 范围 T1((4-6)% increased Area of Effect)、攻击增伤 T1((8-12)% increased Attack Damage)、近战增伤 T1((8-12)% increased Melee Damage) | 范围 T1(Sand Disks have (4-6)% increased Area of Effect)、暴击伤害 T1((12-18)% increased Critical Damage Bonus) | - | 范围(prefix)、攻击增伤(prefix)、近战增伤(prefix)、范围(suffix)、暴击伤害(suffix) | - | - | 范围 T1 左右（T1 上限 1）、攻击增伤 T1 左右（T1 上限 1）、近战增伤 T1 左右（T1 上限 1）、范围 T1 左右（T1 上限 1）、暴击伤害 T1 左右（T1 上限 1） |
| Jewel x=43 | 范围 T1((4-6)% increased Area of Effect)、攻击增伤 T1((8-12)% increased Attack Damage)、近战增伤 T1((8-12)% increased Melee Damage) | 范围 T1(Sand Disks have (4-6)% increased Area of Effect)、暴击伤害 T1((12-18)% increased Critical Damage Bonus) | - | 范围(prefix)、攻击增伤(prefix)、近战增伤(prefix)、范围(suffix)、暴击伤害(suffix) | - | - | 范围 T1 左右（T1 上限 1）、攻击增伤 T1 左右（T1 上限 1）、近战增伤 T1 左右（T1 上限 1）、范围 T1 左右（T1 上限 1）、暴击伤害 T1 左右（T1 上限 1） |
| Jewel x=48 | 范围 T1((4-6)% increased Area of Effect)、攻击增伤 T1((8-12)% increased Attack Damage)、近战增伤 T1((8-12)% increased Melee Damage) | 范围 T1(Sand Disks have (4-6)% increased Area of Effect)、暴击伤害 T1((12-18)% increased Critical Damage Bonus) | - | 范围(prefix)、攻击增伤(prefix)、近战增伤(prefix)、范围(suffix)、暴击伤害(suffix) | - | - | 范围 T1 左右（T1 上限 1）、攻击增伤 T1 左右（T1 上限 1）、近战增伤 T1 左右（T1 上限 1）、范围 T1 左右（T1 上限 1）、暴击伤害 T1 左右（T1 上限 1） |
| Offhand | - | - | - | - | - | armour、res_fire、res_chaos | - |
| Offhand2 | 攻击元素增伤 T1((87-100)% increased Elemental Damage with Attacks)、附加物理 T1(Adds (26-39) to (44-66) Physical Damage)、物理增伤 T1((170-179)% increased Physical Damage) | 攻击速度 T1((26-28)% increased Attack Speed)、暴击率 T1((57-66)% increased Critical Hit Chance)、暴击伤害 T1(+(23-25)% to Critical Damage Bonus) | 附加物理(0→75)、攻击速度(0→77) | 攻击元素增伤(prefix)、物理增伤(prefix)、暴击率(suffix)、暴击伤害(suffix) | 附加物理 差 75、攻击速度 差 77 | - | 攻击元素增伤 T49 左右（T1 上限 81）、附加物理 T45 左右（T1 上限 75）、物理增伤 T49 左右（T1 上限 82）、攻击速度 T46 左右（T1 上限 77）、暴击率 T44 左右（T1 上限 73）、暴击伤害 T44 左右（T1 上限 73） |
| Ring | 近战元素附加与转伤 T1(Adds (25-29) to (37-45) Fire damage to Attacks)、附加物理 T1(Adds (12-19) to (22-32) Physical Damage to Attacks) | 范围 T1(Spell Skills have (12-14)% increased Area of Effect)、暴击率 T1(Minions have (45-52)% increased Critical Hit Chance)、暴击伤害 T1(Minions have (31-35)% increased Critical Damage Bonus) | 近战元素附加与转伤(0→75) | 附加物理(prefix)、范围(suffix)、暴击率(suffix)、暴击伤害(suffix) | 近战元素附加与转伤 差 75 | cold_added、lightning_added、res_cold、attack_speed | 近战元素附加与转伤 T45 左右（T1 上限 75）、附加物理 T45 左右（T1 上限 75）、范围 T41 左右（T1 上限 69）、暴击率 T49 左右（T1 上限 81）、暴击伤害 T48 左右（T1 上限 80） |
| Ring2 | 近战元素附加与转伤 T1(Adds (25-29) to (37-45) Fire damage to Attacks)、附加物理 T1(Adds (12-19) to (22-32) Physical Damage to Attacks) | 范围 T1(Spell Skills have (12-14)% increased Area of Effect)、暴击率 T1(Minions have (45-52)% increased Critical Hit Chance)、暴击伤害 T1(Minions have (31-35)% increased Critical Damage Bonus) | 近战元素附加与转伤(0→75)、附加物理(0→75) | 范围(suffix)、暴击率(suffix)、暴击伤害(suffix) | 近战元素附加与转伤 差 75、附加物理 差 75 | fire_added、life、res_fire、attack_speed | 近战元素附加与转伤 T45 左右（T1 上限 75）、附加物理 T45 左右（T1 上限 75）、范围 T41 左右（T1 上限 69）、暴击率 T49 左右（T1 上限 81）、暴击伤害 T48 左右（T1 上限 80） |
| Weapon | 攻击元素增伤 T1((120-139)% increased Elemental Damage with Attacks)、附加物理 T1(Adds (34-51) to (58-86) Physical Damage)、物理增伤 T1((170-179)% increased Physical Damage) | 攻击速度 T1((26-28)% increased Attack Speed)、暴击率 T1((57-66)% increased Critical Hit Chance)、暴击伤害 T1(+(23-25)% to Critical Damage Bonus) | 攻击速度(0→77) | 攻击元素增伤(prefix)、附加物理(prefix)、物理增伤(prefix)、暴击率(suffix)、暴击伤害(suffix) | 攻击速度 差 77 | fire_added、ignite_full_life、socketed_gem | 攻击元素增伤 T49 左右（T1 上限 81）、附加物理 T45 左右（T1 上限 75）、物理增伤 T49 左右（T1 上限 82）、攻击速度 T46 左右（T1 上限 77）、暴击率 T44 左右（T1 上限 73）、暴击伤害 T44 左右（T1 上限 73） |
| Weapon2 | 攻击元素增伤 T1((87-100)% increased Elemental Damage with Attacks)、附加物理 T1(Adds (26-39) to (44-66) Physical Damage)、物理增伤 T1((170-179)% increased Physical Damage) | 攻击速度 T1((26-28)% increased Attack Speed)、暴击率 T1((57-66)% increased Critical Hit Chance)、暴击伤害 T1(+(23-25)% to Critical Damage Bonus) | 附加物理(0→75)、攻击速度(0→77) | 攻击元素增伤(prefix)、物理增伤(prefix)、暴击率(suffix)、暴击伤害(suffix) | 附加物理 差 75、攻击速度 差 77 | - | 攻击元素增伤 T49 左右（T1 上限 81）、附加物理 T45 左右（T1 上限 75）、物理增伤 T49 左右（T1 上限 82）、攻击速度 T46 左右（T1 上限 77）、暴击率 T44 左右（T1 上限 73）、暴击伤害 T44 左右（T1 上限 73） |

## 四、离天花板多远（PoB2 实测）

每个部位的天花板组合喂一次 PoB2，与当前值比。
负值不是算错：天花板组合只带目标族的 T1 词缀，换上去会丢掉现役装备的其他词缀，
所以护甲类部位会掉生存。这正是「该部位的最优解不是纯堆输出」的证据。

| 部位 | 天花板 DPS | ΔDPS | 天花板生存 | Δ生存 | 前缀数 | 后缀数 |
|---|---|---|---|---|---|---|
| Amulet | 20388.5 | -2927.3 | 11710.9 | -4303.4 | 0 | 2 |
| Belt | 22872.3 | -443.5 | 13304.3 | -2710.0 | 0 | 1 |
| BodyArmour | 23315.8 | 0.0 | 12497.3 | -3517.0 | 0 | 0 |
| Boots | 23315.8 | 0.0 | 8614.3 | -7400.0 | 0 | 0 |
| Gloves | 23687.4 | 371.6 | 16014.3 | 0.0 | 2 | 2 |
| Helm | 20237.1 | -3078.7 | 17004.3 | 990.0 | 0 | 1 |
| Jewel x=11 | 23315.8 | 0.0 | 16014.3 | 0.0 | 3 | 2 |
| Jewel x=19 | 23315.8 | 0.0 | 16014.3 | 0.0 | 3 | 2 |
| Jewel x=43 | 23315.8 | 0.0 | 16014.3 | 0.0 | 3 | 2 |
| Jewel x=48 | 23315.8 | 0.0 | 16014.3 | 0.0 | 3 | 2 |
| Offhand | 23315.8 | 0.0 | 16014.3 | 0.0 | 0 | 0 |
| Offhand2 | 23315.8 | 0.0 | 16014.3 | 0.0 | 3 | 3 |
| Ring | 22462.3 | -853.5 | 12214.3 | -3800.0 | 2 | 3 |
| Ring2 | 22181.3 | -1134.5 | 11977.3 | -4037.0 | 2 | 3 |
| Weapon | 31844.9 | 8529.1 | 16014.3 | 0.0 | 3 | 3 |
| Weapon2 | 23315.8 | 0.0 | 16014.3 | 0.0 | 3 | 3 |

### 读法

- 正的大头：武器 ΔDPS +8529.1。天花板给了 3 前缀（攻击元素增伤 / 附加物理 / 物理增伤）
  + 3 后缀（攻击速度 / 暴击率 / 暴击伤害）全是 T1，而现在武器上只有 1 条暴击率。
- 手套 ΔDPS +371.6：缺附加物理与暴击率两条核心族。
- 负的：护符 / 头盔 / 戒指 / 腰带换上天花板组合后 DPS 或生存下降，
  因为它们现在穿的是多词缀强装，天花板组合只保留了目标族。
  这说明这些部位的「离天花板多远」不能只看 DPS，要同时看 Δ生存。
- Δ 为 0 的部位（护甲 / 靴子 / 副手 / 珠宝）：该部位在目标技能下没有可出的目标族词缀，
  或者词缀对主输出无影响。

## 五、市场搜索锚

市场的输入从「缺口」换成了「天花板对照输出的族清单 + 建议 T 档」。
共生成 112 条搜索计划（112 条来自天花板口径）。

| 部位 | 词条族 | 建议档位 | 市场 stat 过滤 | 类目 |
|---|---|---|---|---|
| Amulet | 暴击率 | T43 左右（T1 上限 72） | 暴击率提高 #% | accessory |
| Amulet | 暴击率 | T43 左右（T1 上限 72） | 法术暴击率提高 #% | accessory |
| Amulet | 暴击伤害 | T44 左右（T1 上限 74） | 暴击伤害加成提高 #% | accessory |
| Amulet | 暴击伤害 | T44 左右（T1 上限 74） | #% 怪物暴击伤害加成 | accessory |
| Belt | 范围 | T44 左右（T1 上限 73） | 在场范围提高 #% | armour |
| Belt | 范围 | T44 左右（T1 上限 73） | 诅咒的效果范围提高 #% | armour |
| Gloves | 攻击速度 | T36 左右（T1 上限 60） | 攻击速度提高 #% | armour |
| Gloves | 攻击速度 | T36 左右（T1 上限 60） | 攻击速度提高 #% (区域) | armour |
| Gloves | 暴击率 | T35 左右（T1 上限 58） | 暴击率提高 #% | armour |
| Gloves | 暴击率 | T35 左右（T1 上限 58） | 法术暴击率提高 #% | armour |
| Gloves | 近战元素附加与转伤 | T45 左右（T1 上限 75） | 攻击附加 # - # 基础闪电伤害 | armour |
| Gloves | 近战元素附加与转伤 | T45 左右（T1 上限 75） | 攻击附加 # - # 基础火焰伤害 | armour |
| Gloves | 附加物理 | T45 左右（T1 上限 75） | 攻击附加 # - # 物理伤害 | armour |
| Gloves | 附加物理 | T45 左右（T1 上限 75） | 附加 # - # 物理伤害 | armour |
| Helm | 暴击率 | T35 左右（T1 上限 58） | 暴击率提高 #% | armour |
| Helm | 暴击率 | T35 左右（T1 上限 58） | 法术暴击率提高 #% | armour |
| Jewel x=11 | 范围 | T1 左右（T1 上限 1） | 在场范围提高 #% | jewel |
| Jewel x=11 | 范围 | T1 左右（T1 上限 1） | 诅咒的效果范围提高 #% | jewel |
| Jewel x=11 | 范围 | T1 左右（T1 上限 1） | 在场范围提高 #% | jewel |
| Jewel x=11 | 范围 | T1 左右（T1 上限 1） | 诅咒的效果范围提高 #% | jewel |

