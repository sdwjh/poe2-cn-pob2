# 部位天花板对照样例：第二技能（冰霜法术投射）

## 一、输入与口径

| 项 | 值 |
|---|---|
| 目标技能 | Eye of Winter（EyeOfWinterPlayer） |
| 标签集 | spell、projectile、cold、totem、trigger |
| 主输出 DPS | 23315.821310715 |
| 生存评分(ws1) | 16014.3 |
| PoB2 调用次数 | 25 |
| 验证耗时 | 474.79 秒 |
| 验证路径 | full（装备变更走全量：改 char_data -> run_build -> scan_all_dps） |

复现命令：

~~~bash
python poe2-kit/slot_ceiling.py --data-dir poe2-kit/data/roles/poe2-cn-wegame-1.0 \
    --skill EyeOfWinterPlayer --verify --out ceiling.json
~~~

## 二、伤害类型口径与词条族分组

| 口径 | 要求标签 | 前缀族 | 后缀族 |
|---|---|---|---|
| (取不到：No module named 'affix_families') | | | |

## 三、部位天花板组合与现有装备对照

### 输出线

| 部位 | 天花板前缀 | 天花板后缀 | 已覆盖 | 缺核心族 | 档差 | 无关占位 | 市场要找 |
|---|---|---|---|---|---|---|---|
| Amulet | 法术增伤 T1（稀） | 施法速度 T1（稀） | - | 法术增伤(prefix)、施法速度(suffix) | - | armour、evasion、es、res_all | 法术增伤 T1 左右（上限 T1）、施法速度 T1 左右（上限 T1） |
| Belt | 法术增伤 T1（稀） | 施法速度 T1（稀） | - | 法术增伤(prefix)、施法速度(suffix) | - | phys_to_elem、melee_elem、res_fire、armour | 法术增伤 T1 左右（上限 T1）、施法速度 T1 左右（上限 T1） |
| Gloves | 附加冰霜 T1 | - | - | 附加冰霜(prefix) | - | leech、armour、lightning_added、melee_elem、attack_speed、fire_added | 附加冰霜 T1 左右（上限 T1） |
| Offhand2 | 附加冰霜 T1 | - | - | 附加冰霜(prefix) | - | phys_added、attack_speed | 附加冰霜 T1 左右（上限 T1） |
| Ring | 附加冰霜 T1、冰霜增伤 T1（稀）、法术增伤 T1（稀） | 施法速度 T1（稀） | 附加冰霜(T1→T1) | 冰霜增伤(prefix)、法术增伤(prefix)、施法速度(suffix) | - | melee_elem、lightning_added、res_cold、attack_speed | 附加冰霜 T1 左右（上限 T1）、冰霜增伤 T1 左右（上限 T1）、法术增伤 T1 左右（上限 T1）、施法速度 T1 左右（上限 T1） |
| Ring2 | 附加冰霜 T1、冰霜增伤 T1（稀）、法术增伤 T1（稀） | 施法速度 T1（稀） | - | 附加冰霜(prefix)、冰霜增伤(prefix)、法术增伤(prefix)、施法速度(suffix) | - | phys_added、fire_added、melee_elem、life、res_fire、attack_speed | 附加冰霜 T1 左右（上限 T1）、冰霜增伤 T1 左右（上限 T1）、法术增伤 T1 左右（上限 T1）、施法速度 T1 左右（上限 T1） |
| Weapon | 附加冰霜 T1 | - | - | 附加冰霜(prefix) | - | fire_added、attack_speed、ignite_full_life、socketed_gem | 附加冰霜 T1 左右（上限 T1） |
| Weapon2 | 附加冰霜 T1 | - | - | 附加冰霜(prefix) | - | phys_added、attack_speed | 附加冰霜 T1 左右（上限 T1） |
### 生存线

| 部位 | 天花板前缀 | 天花板后缀 | 已覆盖 | 缺核心族 | 档差 | 无关占位 | 市场要找 |
|---|---|---|---|---|---|---|---|
| Amulet | 生命上限 T1（稀）、能量护盾 T1（稀）、护甲 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 能量护盾(T1→T1)、护甲(T1→T1) | 生命上限(prefix)、火焰抗性(suffix)、冰霜抗性(suffix)、闪电抗性(suffix) | - | evasion、res_all | 生命上限 T1 左右（上限 T1）、能量护盾 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、火焰抗性 T1 左右（上限 T1）、冰霜抗性 T1 左右（上限 T1）、闪电抗性 T1 左右（上限 T1） |
| Belt | 生命上限 T1（稀）、能量护盾 T1（稀）、护甲 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 护甲(T1→T1)、火焰抗性(T1→T1) | 生命上限(prefix)、能量护盾(prefix)、冰霜抗性(suffix)、闪电抗性(suffix) | - | phys_to_elem、melee_elem | 生命上限 T1 左右（上限 T1）、能量护盾 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、火焰抗性 T1 左右（上限 T1）、冰霜抗性 T1 左右（上限 T1）、闪电抗性 T1 左右（上限 T1） |
| BodyArmour | 生命上限 T1、护甲 T1 | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 生命上限(T1→T1)、护甲(T1→T1)、闪电抗性(T1→T1) | 火焰抗性(suffix)、冰霜抗性(suffix) | - | es、regen、dmg_taken | 生命上限 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、火焰抗性 T1 左右（上限 T1）、冰霜抗性 T1 左右（上限 T1）、闪电抗性 T1 左右（上限 T1） |
| Boots | 生命上限 T1、护甲 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 护甲(T1→T1)、冰霜抗性(T1→T1)、闪电抗性(T1→T1) | 生命上限(prefix)、火焰抗性(suffix) | - | - | 生命上限 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、火焰抗性 T1 左右（上限 T1）、冰霜抗性 T1 左右（上限 T1）、闪电抗性 T1 左右（上限 T1） |
| Gloves | 生命上限 T1、护甲 T1 | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 护甲(T1→T1) | 生命上限(prefix)、火焰抗性(suffix)、冰霜抗性(suffix)、闪电抗性(suffix) | - | leech、lightning_added、melee_elem、attack_speed、fire_added | 生命上限 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、火焰抗性 T1 左右（上限 T1）、冰霜抗性 T1 左右（上限 T1）、闪电抗性 T1 左右（上限 T1） |
| Helm | 生命上限 T1、能量护盾 T1 | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 火焰抗性(-→T1) | 生命上限(prefix)、能量护盾(prefix)、冰霜抗性(suffix)、闪电抗性(suffix) | 火焰抗性 差 T1 档 | - | 生命上限 T1 左右（上限 T1）、能量护盾 T1 左右（上限 T1）、火焰抗性 T1 左右（上限 T1）、冰霜抗性 T1 左右（上限 T1）、闪电抗性 T1 左右（上限 T1） |
| Jewel x=11 | 生命上限 T1（稀）、护甲 T1（稀） | 护甲 T1（稀）、生命回复 T1（稀）、药剂充能 T1 | - | 生命上限(prefix)、护甲(prefix)、护甲(suffix)、生命回复(suffix)、药剂充能(suffix) | - | - | 生命上限 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、生命回复 T1 左右（上限 T1）、药剂充能 T1 左右（上限 T1） |
| Jewel x=19 | 生命上限 T1（稀）、护甲 T1（稀） | 护甲 T1（稀）、生命回复 T1（稀）、药剂充能 T1 | - | 生命上限(prefix)、护甲(prefix)、护甲(suffix)、生命回复(suffix)、药剂充能(suffix) | - | - | 生命上限 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、生命回复 T1 左右（上限 T1）、药剂充能 T1 左右（上限 T1） |
| Jewel x=43 | 生命上限 T1（稀）、护甲 T1（稀） | 护甲 T1（稀）、生命回复 T1（稀）、药剂充能 T1 | - | 生命上限(prefix)、护甲(prefix)、护甲(suffix)、生命回复(suffix)、药剂充能(suffix) | - | - | 生命上限 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、生命回复 T1 左右（上限 T1）、药剂充能 T1 左右（上限 T1） |
| Jewel x=48 | 生命上限 T1（稀）、护甲 T1（稀） | 护甲 T1（稀）、生命回复 T1（稀）、药剂充能 T1 | - | 生命上限(prefix)、护甲(prefix)、护甲(suffix)、生命回复(suffix)、药剂充能(suffix) | - | - | 生命上限 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、生命回复 T1 左右（上限 T1）、药剂充能 T1 左右（上限 T1） |
| Offhand | 生命上限 T1、护甲 T1 | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 护甲(T1→T1)、火焰抗性(T1→T1) | 生命上限(prefix)、冰霜抗性(suffix)、闪电抗性(suffix) | - | res_chaos | 生命上限 T1 左右（上限 T1）、护甲 T1 左右（上限 T1）、火焰抗性 T1 左右（上限 T1）、冰霜抗性 T1 左右（上限 T1）、闪电抗性 T1 左右（上限 T1） |
| Offhand2 | - | 护甲 T1、药剂充能 T1 | - | 护甲(suffix)、药剂充能(suffix) | - | phys_added、attack_speed | 护甲 T1 左右（上限 T1）、药剂充能 T1 左右（上限 T1） |
| Ring | 生命上限 T1（稀）、闪避 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 冰霜抗性(T1→T1) | 生命上限(prefix)、闪避(prefix)、火焰抗性(suffix)、闪电抗性(suffix) | - | cold_added、melee_elem、lightning_added、attack_speed | 生命上限 T1 左右（上限 T1）、闪避 T1 左右（上限 T1）、火焰抗性 T1 左右（上限 T1）、冰霜抗性 T1 左右（上限 T1）、闪电抗性 T1 左右（上限 T1） |
| Ring2 | 生命上限 T1（稀）、闪避 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 生命上限(T3→T1)、火焰抗性(T1→T1) | 闪避(prefix)、冰霜抗性(suffix)、闪电抗性(suffix) | 生命上限 差 T1 档 | phys_added、fire_added、melee_elem、attack_speed | 生命上限 T1 左右（上限 T1）、闪避 T1 左右（上限 T1）、火焰抗性 T1 左右（上限 T1）、冰霜抗性 T1 左右（上限 T1）、闪电抗性 T1 左右（上限 T1） |
| Weapon | - | 护甲 T1、药剂充能 T1 | - | 护甲(suffix)、药剂充能(suffix) | - | fire_added、attack_speed、ignite_full_life、socketed_gem | 护甲 T1 左右（上限 T1）、药剂充能 T1 左右（上限 T1） |
| Weapon2 | - | 护甲 T1、药剂充能 T1 | - | 护甲(suffix)、药剂充能(suffix) | - | phys_added、attack_speed | 护甲 T1 左右（上限 T1）、药剂充能 T1 左右（上限 T1） |

## 四、离天花板多远（PoB2 实测）

每个部位的天花板组合喂一次 PoB2，与当前值比。
负值不是算错：天花板组合只带目标族的 T1 词缀，换上去会丢掉现役装备的其他词缀。

| 部位 | 天花板 DPS | ΔDPS | 天花板生存 | Δ生存 | 前缀数 | 后缀数 |
|---|---|---|---|---|---|---|
| Amulet | 20388.5 | -2927.3 | 11710.9 | -4303.4 | 1 | 1 |
| Belt | 22872.3 | -443.5 | 13304.3 | -2710.0 | 1 | 1 |
| Gloves | 23687.4 | 371.6 | 16014.3 | 0.0 | 1 | 0 |
| Offhand2 | 23315.8 | 0.0 | 16014.3 | 0.0 | 1 | 0 |
| Ring | 23336.3 | 20.4 | 12214.3 | -3800.0 | 3 | 1 |
| Ring2 | 23073.1 | -242.7 | 11977.3 | -4037.0 | 3 | 1 |
| Weapon | 10430.7 | -12885.1 | 16014.3 | 0.0 | 1 | 0 |
| Weapon2 | 23315.8 | 0.0 | 16014.3 | 0.0 | 1 | 0 |
| Amulet | 19382.4 | -3933.4 | 22855.7 | 6841.4 | 3 | 3 |
| Belt | 23042.2 | -273.6 | 22922.2 | 6907.9 | 3 | 3 |
| BodyArmour | 23315.8 | 0.0 | 25047.3 | 9033.0 | 2 | 3 |
| Boots | 23315.8 | 0.0 | 21773.3 | 5759.0 | 2 | 3 |
| Gloves | 18913.3 | -4402.5 | 25173.3 | 9159.0 | 2 | 3 |
| Helm | 19749.7 | -3566.1 | 25183.3 | 9169.0 | 2 | 3 |
| Jewel x=11 | 23315.8 | 0.0 | 16014.3 | 0.0 | 2 | 3 |
| Jewel x=19 | 23315.8 | 0.0 | 16014.3 | 0.0 | 2 | 3 |
| Jewel x=43 | 23315.8 | 0.0 | 16014.3 | 0.0 | 2 | 3 |
| Jewel x=48 | 23315.8 | 0.0 | 16014.3 | 0.0 | 2 | 3 |
| Offhand | 23315.8 | 0.0 | 16014.3 | 0.0 | 2 | 3 |
| Offhand2 | 23315.8 | 0.0 | 16014.3 | 0.0 | 0 | 2 |
| Ring | 20493.2 | -2822.6 | 21255.3 | 5241.0 | 2 | 3 |
| Ring2 | 20196.8 | -3119.0 | 21518.3 | 5504.0 | 2 | 3 |
| Weapon | 7221.9 | -16093.9 | 16014.3 | 0.0 | 0 | 2 |
| Weapon2 | 23315.8 | 0.0 | 16014.3 | 0.0 | 0 | 2 |

## 五、市场搜索锚

市场输入是「天花板对照输出的族清单 + 建议 T 档」，不是逐条词缀试。
共 932 条搜索计划。

| 部位 | 词条族 | 建议档位 | 市场 stat 过滤 | 类目 |
|---|---|---|---|---|
| Amulet | 施法速度 | - | 施法速度提高 #% | accessory |
| Amulet | 施法速度 | - | 在场的友军的施法速度提高 #% | accessory |
| Amulet | 受到伤害 | - | 将所受伤害的#%吸纳为生命 | accessory |
| Amulet | 受到伤害 | - | 将所受伤害的#%吸纳为魔力 | accessory |
| Amulet | 药剂充能 | - | 充能次数提高 #% | accessory |
| Amulet | 药剂充能 | - | 能量球上限提高 #% | accessory |
| Amulet | 药剂回复 | - | 药剂生命回复速度提高 #% | accessory |
| Amulet | 药剂回复 | - | 药剂魔力回复速度提高 #% | accessory |
| Amulet | 生命上限 | - | +# 最大生命值 | accessory |
| Amulet | 生命上限 | - | # 生命上限 | accessory |
| Amulet | 生命回复 | - | 生命每秒再生 # | accessory |
| Amulet | 生命回复 | - | 生命再生率提高 #% | accessory |
| Amulet | 混沌抗性 | - | +#% 总混沌抗性 | accessory |
| Amulet | 混沌抗性 | - | 混沌抗性 #% | accessory |

