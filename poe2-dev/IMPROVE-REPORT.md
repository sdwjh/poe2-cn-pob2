# 改进清单：Eviscerate

| 项 | 值 |
|---|---|
| 技能 ID | EvisceratePlayer |
| 标签集 | attack、melee、area、physical、crit |
| 口径来源 | 原生标签 |
| 主输出 DPS | 23315.821310715 |
| PoB2 调用 | 30 次（天花板 30 + add 实测 29） |
| 总耗时 | 1162.55 秒 |
| 验证路径 | full（装备变更走全量：改 char_data -> run_build -> scan_all_dps） |

复现命令：

~~~bash
python poe2-kit/pob2.py improve --skill EvisceratePlayer --add-measure 1 \ 
    --out-json improve.json --out-md improve.md
~~~

## 一、这个技能该吃的词条族

| 口径 | 要求标签 | 前缀族 | 后缀族 |
|---|---|---|---|
| 物理攻击 | attack + physical | phys_added、phys_inc、phys_to_elem | attack_speed、crit_chance、crit_damage |
| 近战攻击 | attack + melee | phys_added、melee_elem、phys_to_elem | attack_speed、area_eff、crit_chance、crit_damage |

## 二、建议清单（按离天花板的 ΔDPS 上界排序）

| 线 | 部位 | 语义 | 该做什么 | 族 | 建议档位 | 预期 ΔDPS | 说明 |
|---|---|---|---|---|---|---|---|
| 输出 | Weapon | 整件换 | 把 Twilight Longsword 换成带 攻击元素增伤、附加物理、物理增伤、攻击速度、暴击率、暴击伤害 的天花板组合 | 整件换上天花板组合 | - | 8529.1 | replace 语义：整件换，整件换会丢掉基底隐含：Bejewelled |
| 输出 | Weapon | 补词条 | 在现有 Twilight Longsword 上补一条 攻击元素增伤 | 攻击元素增伤 | T1 | 2340.7 | add 语义：保留现役词缀价值 |
| 输出 | Amulet | 补词条 | 在现有 Stellar Amulet 上补一条 暴击率 | 暴击率 | T1 | 213.4 | add 语义：保留现役词缀价值 |
| 输出 | Helm | 补词条 | 在现有 Vermeil Circlet 上补一条 暴击率 | 暴击率 | T1 | 213.4 | add 语义：保留现役词缀价值 |
| 输出 | Gloves | 补词条 | 在现有 Vaal Mitts 上补一条 附加物理 | 附加物理 | T1 | 22.4 | add 语义：保留现役词缀价值 |
| 输出 | Ring | 补词条 | 在现有 Unset Ring 上补一条 附加物理 | 附加物理 | T1 | 22.4 | add 语义：保留现役词缀价值 |
| 输出 | Belt | 补词条 | 在现有 Plate Belt 上补一条 范围 | 范围 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=11 | 整件换 | 把 Ruby 换成带 范围、攻击增伤、近战增伤、范围、暴击伤害 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 输出 | Jewel x=11 | 补词条 | 在现有 Ruby 上补一条 范围 | 范围 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=19 | 整件换 | 把 Ruby 换成带 范围、攻击增伤、近战增伤、范围、暴击伤害 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 输出 | Jewel x=19 | 补词条 | 在现有 Ruby 上补一条 范围 | 范围 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=43 | 整件换 | 把 Ruby 换成带 范围、攻击增伤、近战增伤、范围、暴击伤害 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 输出 | Jewel x=43 | 补词条 | 在现有 Ruby 上补一条 范围 | 范围 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=48 | 整件换 | 把 Ruby 换成带 范围、攻击增伤、近战增伤、范围、暴击伤害 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 输出 | Jewel x=48 | 补词条 | 在现有 Ruby 上补一条 范围 | 范围 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 输出 | Offhand2 | 整件换 | 把 Sanctuary Sword 换成带 攻击元素增伤、附加物理、物理增伤、攻击速度、暴击率、暴击伤害 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 输出 | Offhand2 | 补词条 | 在现有 Sanctuary Sword 上补一条 攻击元素增伤 | 攻击元素增伤 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 输出 | Ring2 | 补词条 | 在现有 Unset Ring 上补一条 范围 | 范围 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 输出 | Weapon2 | 整件换 | 把 Sanctuary Sword 换成带 攻击元素增伤、附加物理、物理增伤、攻击速度、暴击率、暴击伤害 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 输出 | Weapon2 | 补词条 | 在现有 Sanctuary Sword 上补一条 攻击元素增伤 | 攻击元素增伤 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Amulet | 补词条 | 在现有 Stellar Amulet 上补一条 生命上限 | 生命上限 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Belt | 补词条 | 在现有 Plate Belt 上补一条 生命上限 | 生命上限 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | BodyArmour | 整件换 | 把 Seastorm Mantle 换成带 生命上限、护甲、火焰抗性、冰霜抗性、闪电抗性 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，整件换会丢掉基底隐含：+14% of Damage taken Recouped as Life |
| 生存 | BodyArmour | 补词条 | 在现有 Seastorm Mantle 上补一条 火焰抗性 | 火焰抗性 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Boots | 整件换 | 把 Runeforged Ornate Greaves 换成带 生命上限、护甲、火焰抗性、冰霜抗性、闪电抗性 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 生存 | Boots | 补词条 | 在现有 Runeforged Ornate Greaves 上补一条 生命上限 | 生命上限 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Gloves | 补词条 | 在现有 Vaal Mitts 上补一条 生命上限 | 生命上限 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Helm | 补词条 | 在现有 Vermeil Circlet 上补一条 生命上限 | 生命上限 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=11 | 整件换 | 把 Ruby 换成带 生命上限、护甲、护甲、生命回复、药剂充能 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 生存 | Jewel x=11 | 补词条 | 在现有 Ruby 上补一条 生命上限 | 生命上限 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=19 | 整件换 | 把 Ruby 换成带 生命上限、护甲、护甲、生命回复、药剂充能 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 生存 | Jewel x=19 | 补词条 | 在现有 Ruby 上补一条 生命上限 | 生命上限 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=43 | 整件换 | 把 Ruby 换成带 生命上限、护甲、护甲、生命回复、药剂充能 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 生存 | Jewel x=43 | 补词条 | 在现有 Ruby 上补一条 生命上限 | 生命上限 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=48 | 整件换 | 把 Ruby 换成带 生命上限、护甲、护甲、生命回复、药剂充能 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 生存 | Jewel x=48 | 补词条 | 在现有 Ruby 上补一条 生命上限 | 生命上限 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Offhand | 整件换 | 把 Blacksteel Tower Shield 换成带 生命上限、护甲、火焰抗性、冰霜抗性、闪电抗性 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 生存 | Offhand | 补词条 | 在现有 Blacksteel Tower Shield 上补一条 生命上限 | 生命上限 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Offhand2 | 整件换 | 把 Sanctuary Sword 换成带 护甲、药剂充能 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 生存 | Offhand2 | 补词条 | 在现有 Sanctuary Sword 上补一条 护甲 | 护甲 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Ring | 补词条 | 在现有 Unset Ring 上补一条 生命上限 | 生命上限 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Ring2 | 补词条 | 在现有 Unset Ring 上补一条 闪避 | 闪避 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Weapon | 补词条 | 在现有 Twilight Longsword 上补一条 护甲 | 护甲 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Weapon2 | 整件换 | 把 Sanctuary Sword 换成带 护甲、药剂充能 的天花板组合 | 整件换上天花板组合 | - | 0.0 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 生存 | Weapon2 | 补词条 | 在现有 Sanctuary Sword 上补一条 护甲 | 护甲 | T1 | 0.0 | add 语义：保留现役词缀价值 |
| 生存 | Belt | 整件换 | 把 Plate Belt 换成带 生命上限、能量护盾、护甲、火焰抗性、冰霜抗性、闪电抗性 的天花板组合 | 整件换上天花板组合 | - | -273.6 | replace 语义：整件换，整件换会丢掉基底隐含：+169 to Armour、has +2 charm slots |
| 输出 | Belt | 整件换 | 把 Plate Belt 换成带 范围 的天花板组合 | 整件换上天花板组合 | - | -443.5 | replace 语义：整件换，整件换会丢掉基底隐含：+169 to Armour、has +2 charm slots |
| 输出 | Ring | 整件换 | 把 Unset Ring 换成带 近战元素附加与转伤、附加物理、范围、暴击率、暴击伤害 的天花板组合 | 整件换上天花板组合 | - | -853.5 | replace 语义：整件换，整件换会丢掉基底隐含：Grants 1 additional Skill Slot |
| 输出 | Ring2 | 整件换 | 把 Unset Ring 换成带 近战元素附加与转伤、附加物理、范围、暴击率、暴击伤害 的天花板组合 | 整件换上天花板组合 | - | -1134.5 | replace 语义：整件换，整件换会丢掉基底隐含：Grants 1 additional Skill Slot |
| 生存 | Ring | 整件换 | 把 Unset Ring 换成带 生命上限、闪避、火焰抗性、冰霜抗性、闪电抗性 的天花板组合 | 整件换上天花板组合 | - | -2822.6 | replace 语义：整件换，整件换会丢掉基底隐含：Grants 1 additional Skill Slot |
| 输出 | Amulet | 整件换 | 把 Stellar Amulet 换成带 暴击率、暴击伤害 的天花板组合 | 整件换上天花板组合 | - | -2927.3 | replace 语义：整件换，整件换会丢掉基底隐含：+7 to all Attributes |
| 输出 | Helm | 整件换 | 把 Vermeil Circlet 换成带 暴击率 的天花板组合 | 整件换上天花板组合 | - | -3078.7 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 生存 | Ring2 | 整件换 | 把 Unset Ring 换成带 生命上限、闪避、火焰抗性、冰霜抗性、闪电抗性 的天花板组合 | 整件换上天花板组合 | - | -3119.0 | replace 语义：整件换，整件换会丢掉基底隐含：Grants 1 additional Skill Slot |
| 生存 | Helm | 整件换 | 把 Vermeil Circlet 换成带 生命上限、能量护盾、火焰抗性、冰霜抗性、闪电抗性 的天花板组合 | 整件换上天花板组合 | - | -3566.1 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 输出 | Gloves | 整件换 | 把 Vaal Mitts 换成带 近战元素附加与转伤、附加物理、攻击速度、暴击率 的天花板组合 | 整件换上天花板组合 | - | -3693.1 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 生存 | Amulet | 整件换 | 把 Stellar Amulet 换成带 生命上限、能量护盾、护甲、火焰抗性、冰霜抗性、闪电抗性 的天花板组合 | 整件换上天花板组合 | - | -3933.4 | replace 语义：整件换，整件换会丢掉基底隐含：+7 to all Attributes |
| 生存 | Gloves | 整件换 | 把 Vaal Mitts 换成带 生命上限、护甲、火焰抗性、冰霜抗性、闪电抗性 的天花板组合 | 整件换上天花板组合 | - | -4402.5 | replace 语义：整件换，会丢掉现役装备的其他词缀 |
| 生存 | Weapon | 整件换 | 把 Twilight Longsword 换成带 护甲、药剂充能 的天花板组合 | 整件换上天花板组合 | - | -16093.9 | replace 语义：整件换，整件换会丢掉基底隐含：Bejewelled |
| 输出 | Amulet | 补词条 | 在现有 Stellar Amulet 上补一条 暴击伤害 | 暴击伤害 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Gloves | 补词条 | 在现有 Vaal Mitts 上补一条 暴击率 | 暴击率 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=11 | 补词条 | 在现有 Ruby 上补一条 攻击增伤 | 攻击增伤 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=11 | 补词条 | 在现有 Ruby 上补一条 近战增伤 | 近战增伤 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=11 | 补词条 | 在现有 Ruby 上补一条 范围 | 范围 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=11 | 补词条 | 在现有 Ruby 上补一条 暴击伤害 | 暴击伤害 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=19 | 补词条 | 在现有 Ruby 上补一条 攻击增伤 | 攻击增伤 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=19 | 补词条 | 在现有 Ruby 上补一条 近战增伤 | 近战增伤 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=19 | 补词条 | 在现有 Ruby 上补一条 范围 | 范围 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=19 | 补词条 | 在现有 Ruby 上补一条 暴击伤害 | 暴击伤害 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=43 | 补词条 | 在现有 Ruby 上补一条 攻击增伤 | 攻击增伤 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=43 | 补词条 | 在现有 Ruby 上补一条 近战增伤 | 近战增伤 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=43 | 补词条 | 在现有 Ruby 上补一条 范围 | 范围 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=43 | 补词条 | 在现有 Ruby 上补一条 暴击伤害 | 暴击伤害 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=48 | 补词条 | 在现有 Ruby 上补一条 攻击增伤 | 攻击增伤 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=48 | 补词条 | 在现有 Ruby 上补一条 近战增伤 | 近战增伤 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=48 | 补词条 | 在现有 Ruby 上补一条 范围 | 范围 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Jewel x=48 | 补词条 | 在现有 Ruby 上补一条 暴击伤害 | 暴击伤害 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Offhand2 | 补词条 | 在现有 Sanctuary Sword 上补一条 物理增伤 | 物理增伤 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Offhand2 | 补词条 | 在现有 Sanctuary Sword 上补一条 暴击率 | 暴击率 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Offhand2 | 补词条 | 在现有 Sanctuary Sword 上补一条 暴击伤害 | 暴击伤害 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Ring | 补词条 | 在现有 Unset Ring 上补一条 范围 | 范围 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Ring | 补词条 | 在现有 Unset Ring 上补一条 暴击率 | 暴击率 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Ring | 补词条 | 在现有 Unset Ring 上补一条 暴击伤害 | 暴击伤害 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Ring2 | 补词条 | 在现有 Unset Ring 上补一条 暴击率 | 暴击率 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Ring2 | 补词条 | 在现有 Unset Ring 上补一条 暴击伤害 | 暴击伤害 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Weapon | 补词条 | 在现有 Twilight Longsword 上补一条 附加物理 | 附加物理 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Weapon | 补词条 | 在现有 Twilight Longsword 上补一条 物理增伤 | 物理增伤 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Weapon | 补词条 | 在现有 Twilight Longsword 上补一条 暴击率 | 暴击率 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Weapon | 补词条 | 在现有 Twilight Longsword 上补一条 暴击伤害 | 暴击伤害 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Weapon2 | 补词条 | 在现有 Sanctuary Sword 上补一条 物理增伤 | 物理增伤 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Weapon2 | 补词条 | 在现有 Sanctuary Sword 上补一条 暴击率 | 暴击率 | T1 | - | add 语义：保留现役词缀价值 |
| 输出 | Weapon2 | 补词条 | 在现有 Sanctuary Sword 上补一条 暴击伤害 | 暴击伤害 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Amulet | 补词条 | 在现有 Stellar Amulet 上补一条 火焰抗性 | 火焰抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Amulet | 补词条 | 在现有 Stellar Amulet 上补一条 冰霜抗性 | 冰霜抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Amulet | 补词条 | 在现有 Stellar Amulet 上补一条 闪电抗性 | 闪电抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Belt | 补词条 | 在现有 Plate Belt 上补一条 能量护盾 | 能量护盾 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Belt | 补词条 | 在现有 Plate Belt 上补一条 冰霜抗性 | 冰霜抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Belt | 补词条 | 在现有 Plate Belt 上补一条 闪电抗性 | 闪电抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | BodyArmour | 补词条 | 在现有 Seastorm Mantle 上补一条 冰霜抗性 | 冰霜抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Boots | 补词条 | 在现有 Runeforged Ornate Greaves 上补一条 火焰抗性 | 火焰抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Gloves | 补词条 | 在现有 Vaal Mitts 上补一条 火焰抗性 | 火焰抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Gloves | 补词条 | 在现有 Vaal Mitts 上补一条 冰霜抗性 | 冰霜抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Gloves | 补词条 | 在现有 Vaal Mitts 上补一条 闪电抗性 | 闪电抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Helm | 补词条 | 在现有 Vermeil Circlet 上补一条 能量护盾 | 能量护盾 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Helm | 补词条 | 在现有 Vermeil Circlet 上补一条 冰霜抗性 | 冰霜抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Helm | 补词条 | 在现有 Vermeil Circlet 上补一条 闪电抗性 | 闪电抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=11 | 补词条 | 在现有 Ruby 上补一条 护甲 | 护甲 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=11 | 补词条 | 在现有 Ruby 上补一条 护甲 | 护甲 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=11 | 补词条 | 在现有 Ruby 上补一条 生命回复 | 生命回复 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=11 | 补词条 | 在现有 Ruby 上补一条 药剂充能 | 药剂充能 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=19 | 补词条 | 在现有 Ruby 上补一条 护甲 | 护甲 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=19 | 补词条 | 在现有 Ruby 上补一条 护甲 | 护甲 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=19 | 补词条 | 在现有 Ruby 上补一条 生命回复 | 生命回复 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=19 | 补词条 | 在现有 Ruby 上补一条 药剂充能 | 药剂充能 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=43 | 补词条 | 在现有 Ruby 上补一条 护甲 | 护甲 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=43 | 补词条 | 在现有 Ruby 上补一条 护甲 | 护甲 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=43 | 补词条 | 在现有 Ruby 上补一条 生命回复 | 生命回复 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=43 | 补词条 | 在现有 Ruby 上补一条 药剂充能 | 药剂充能 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=48 | 补词条 | 在现有 Ruby 上补一条 护甲 | 护甲 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=48 | 补词条 | 在现有 Ruby 上补一条 护甲 | 护甲 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=48 | 补词条 | 在现有 Ruby 上补一条 生命回复 | 生命回复 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Jewel x=48 | 补词条 | 在现有 Ruby 上补一条 药剂充能 | 药剂充能 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Offhand | 补词条 | 在现有 Blacksteel Tower Shield 上补一条 冰霜抗性 | 冰霜抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Offhand | 补词条 | 在现有 Blacksteel Tower Shield 上补一条 闪电抗性 | 闪电抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Offhand2 | 补词条 | 在现有 Sanctuary Sword 上补一条 药剂充能 | 药剂充能 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Ring | 补词条 | 在现有 Unset Ring 上补一条 闪避 | 闪避 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Ring | 补词条 | 在现有 Unset Ring 上补一条 火焰抗性 | 火焰抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Ring | 补词条 | 在现有 Unset Ring 上补一条 闪电抗性 | 闪电抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Ring2 | 补词条 | 在现有 Unset Ring 上补一条 冰霜抗性 | 冰霜抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Ring2 | 补词条 | 在现有 Unset Ring 上补一条 闪电抗性 | 闪电抗性 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Weapon | 补词条 | 在现有 Twilight Longsword 上补一条 药剂充能 | 药剂充能 | T1 | - | add 语义：保留现役词缀价值 |
| 生存 | Weapon2 | 补词条 | 在现有 Sanctuary Sword 上补一条 药剂充能 | 药剂充能 | T1 | - | add 语义：保留现役词缀价值 |

### 两种语义的差别

- 补词条（add）：在现有基底上加一条目标族的词缀，保留现役词缀价值。预期 ΔDPS 由 PoB2 实测给出。
- 整件换（replace）：换成带目标族的天花板组合，预期 ΔDPS 是天花板实测差值。
  但会丢掉现役装备的其它词缀（含基底隐含），所以常常是负的。

add 语义实测 29 条，其中为正 5 条：

| 部位 | 族 | 候选词缀 | ΔDPS |
|---|---|---|---|
| Weapon | 攻击元素增伤 | (34-47)% increased Elemental Damage with | 2340.7 |
| Amulet | 暴击率 | (10-14)% increased Critical Hit Chance | 213.4 |
| Helm | 暴击率 | (10-14)% increased Critical Hit Chance | 213.4 |
| Gloves | 附加物理 | Adds (1-2) to 3 Physical Damage to Attac | 22.4 |
| Ring | 附加物理 | Adds (1-2) to 3 Physical Damage to Attac | 22.4 |

## 三、每个部位的当前 vs 天花板

### 输出线

| 部位 | 基底 | 天花板前缀 | 天花板后缀 | 已覆盖 | 缺核心族 | 档差 | 无关占位 | ΔDPS 上界 | Δ生存上界 |
|---|---|---|---|---|---|---|---|---|---|
| Amulet | Stellar Amulet | - | 暴击率 T1（稀）、暴击伤害 T1（稀） | - | 暴击率(suffix)、暴击伤害(suffix) | - | armour、evasion、es、res_all | -2927.3 | -4303.4 |
| Belt | Plate Belt | - | 范围 T1（稀） | - | 范围(suffix) | - | phys_to_elem、melee_elem、res_fire、armour | -443.5 | -2710.0 |
| Gloves | Vaal Mitts | 近战元素附加与转伤 T1、附加物理 T1 | 攻击速度 T1、暴击率 T1 | 近战元素附加与转伤(T1→T1)、攻击速度(T1→T1) | 附加物理(prefix)、暴击率(suffix) | - | leech、armour、lightning_added、fire_added | -3693.1 | 0.0 |
| Helm | Vermeil Circlet | - | 暴击率 T1 | - | 暴击率(suffix) | - | res_fire | -3078.7 | 990.0 |
| Jewel x=11 | Ruby | 范围 T1（稀）、攻击增伤 T1（稀）、近战增伤 T1（稀） | 范围 T1（稀）、暴击伤害 T1（稀） | - | 范围(prefix)、攻击增伤(prefix)、近战增伤(prefix)、范围(suffix)、暴击伤害(suffix) | - | - | 0.0 | 0.0 |
| Jewel x=19 | Ruby | 范围 T1（稀）、攻击增伤 T1（稀）、近战增伤 T1（稀） | 范围 T1（稀）、暴击伤害 T1（稀） | - | 范围(prefix)、攻击增伤(prefix)、近战增伤(prefix)、范围(suffix)、暴击伤害(suffix) | - | - | 0.0 | 0.0 |
| Jewel x=43 | Ruby | 范围 T1（稀）、攻击增伤 T1（稀）、近战增伤 T1（稀） | 范围 T1（稀）、暴击伤害 T1（稀） | - | 范围(prefix)、攻击增伤(prefix)、近战增伤(prefix)、范围(suffix)、暴击伤害(suffix) | - | - | 0.0 | 0.0 |
| Jewel x=48 | Ruby | 范围 T1（稀）、攻击增伤 T1（稀）、近战增伤 T1（稀） | 范围 T1（稀）、暴击伤害 T1（稀） | - | 范围(prefix)、攻击增伤(prefix)、近战增伤(prefix)、范围(suffix)、暴击伤害(suffix) | - | - | 0.0 | 0.0 |
| Offhand2 | Sanctuary Sword | 攻击元素增伤 T1、附加物理 T1、物理增伤 T1 | 攻击速度 T1、暴击率 T1、暴击伤害 T1 | 附加物理(T1→T1)、攻击速度(T1→T1) | 攻击元素增伤(prefix)、物理增伤(prefix)、暴击率(suffix)、暴击伤害(suffix) | - | - | 0.0 | 0.0 |
| Ring | Unset Ring | 近战元素附加与转伤 T1、附加物理 T1 | 范围 T1（稀）、暴击率 T1（稀）、暴击伤害 T1（稀） | 近战元素附加与转伤(T1→T1) | 附加物理(prefix)、范围(suffix)、暴击率(suffix)、暴击伤害(suffix) | - | cold_added、lightning_added、res_cold、attack_speed | -853.5 | -3800.0 |
| Ring2 | Unset Ring | 近战元素附加与转伤 T1、附加物理 T1 | 范围 T1（稀）、暴击率 T1（稀）、暴击伤害 T1（稀） | 近战元素附加与转伤(T1→T1)、附加物理(T1→T1) | 范围(suffix)、暴击率(suffix)、暴击伤害(suffix) | - | fire_added、life、res_fire、attack_speed | -1134.5 | -4037.0 |
| Weapon | Twilight Longsword | 攻击元素增伤 T1、附加物理 T1、物理增伤 T1 | 攻击速度 T1、暴击率 T1、暴击伤害 T1 | 攻击速度(T1→T1) | 攻击元素增伤(prefix)、附加物理(prefix)、物理增伤(prefix)、暴击率(suffix)、暴击伤害(suffix) | - | fire_added、ignite_full_life、socketed_gem | 8529.1 | 0.0 |
| Weapon2 | Sanctuary Sword | 攻击元素增伤 T1、附加物理 T1、物理增伤 T1 | 攻击速度 T1、暴击率 T1、暴击伤害 T1 | 附加物理(T1→T1)、攻击速度(T1→T1) | 攻击元素增伤(prefix)、物理增伤(prefix)、暴击率(suffix)、暴击伤害(suffix) | - | - | 0.0 | 0.0 |

### 生存线

| 部位 | 基底 | 天花板前缀 | 天花板后缀 | 已覆盖 | 缺核心族 | 档差 | 无关占位 | ΔDPS 上界 | Δ生存上界 |
|---|---|---|---|---|---|---|---|---|---|
| Amulet | Stellar Amulet | 生命上限 T1（稀）、能量护盾 T1（稀）、护甲 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 能量护盾(T1→T1)、护甲(T1→T1) | 生命上限(prefix)、火焰抗性(suffix)、冰霜抗性(suffix)、闪电抗性(suffix) | - | evasion、res_all | -3933.4 | 6841.4 |
| Belt | Plate Belt | 生命上限 T1（稀）、能量护盾 T1（稀）、护甲 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 护甲(T1→T1)、火焰抗性(T1→T1) | 生命上限(prefix)、能量护盾(prefix)、冰霜抗性(suffix)、闪电抗性(suffix) | - | phys_to_elem、melee_elem | -273.6 | 6907.9 |
| BodyArmour | Seastorm Mantle | 生命上限 T1、护甲 T1 | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 生命上限(T1→T1)、护甲(T1→T1)、闪电抗性(T1→T1) | 火焰抗性(suffix)、冰霜抗性(suffix) | - | es、regen、dmg_taken | 0.0 | 9033.0 |
| Boots | Runeforged Ornate Greaves | 生命上限 T1、护甲 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 护甲(T1→T1)、冰霜抗性(T1→T1)、闪电抗性(T1→T1) | 生命上限(prefix)、火焰抗性(suffix) | - | - | 0.0 | 5759.0 |
| Gloves | Vaal Mitts | 生命上限 T1、护甲 T1 | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 护甲(T1→T1) | 生命上限(prefix)、火焰抗性(suffix)、冰霜抗性(suffix)、闪电抗性(suffix) | - | leech、lightning_added、melee_elem、attack_speed、fire_added | -4402.5 | 9159.0 |
| Helm | Vermeil Circlet | 生命上限 T1、能量护盾 T1 | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 火焰抗性(-→T1) | 生命上限(prefix)、能量护盾(prefix)、冰霜抗性(suffix)、闪电抗性(suffix) | 火焰抗性 差 T1 档 | - | -3566.1 | 9169.0 |
| Jewel x=11 | Ruby | 生命上限 T1（稀）、护甲 T1（稀） | 护甲 T1（稀）、生命回复 T1（稀）、药剂充能 T1 | - | 生命上限(prefix)、护甲(prefix)、护甲(suffix)、生命回复(suffix)、药剂充能(suffix) | - | - | 0.0 | 0.0 |
| Jewel x=19 | Ruby | 生命上限 T1（稀）、护甲 T1（稀） | 护甲 T1（稀）、生命回复 T1（稀）、药剂充能 T1 | - | 生命上限(prefix)、护甲(prefix)、护甲(suffix)、生命回复(suffix)、药剂充能(suffix) | - | - | 0.0 | 0.0 |
| Jewel x=43 | Ruby | 生命上限 T1（稀）、护甲 T1（稀） | 护甲 T1（稀）、生命回复 T1（稀）、药剂充能 T1 | - | 生命上限(prefix)、护甲(prefix)、护甲(suffix)、生命回复(suffix)、药剂充能(suffix) | - | - | 0.0 | 0.0 |
| Jewel x=48 | Ruby | 生命上限 T1（稀）、护甲 T1（稀） | 护甲 T1（稀）、生命回复 T1（稀）、药剂充能 T1 | - | 生命上限(prefix)、护甲(prefix)、护甲(suffix)、生命回复(suffix)、药剂充能(suffix) | - | - | 0.0 | 0.0 |
| Offhand | Blacksteel Tower Shield | 生命上限 T1、护甲 T1 | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 护甲(T1→T1)、火焰抗性(T1→T1) | 生命上限(prefix)、冰霜抗性(suffix)、闪电抗性(suffix) | - | res_chaos | 0.0 | 0.0 |
| Offhand2 | Sanctuary Sword | - | 护甲 T1、药剂充能 T1 | - | 护甲(suffix)、药剂充能(suffix) | - | phys_added、attack_speed | 0.0 | 0.0 |
| Ring | Unset Ring | 生命上限 T1（稀）、闪避 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 冰霜抗性(T1→T1) | 生命上限(prefix)、闪避(prefix)、火焰抗性(suffix)、闪电抗性(suffix) | - | cold_added、melee_elem、lightning_added、attack_speed | -2822.6 | 5241.0 |
| Ring2 | Unset Ring | 生命上限 T1（稀）、闪避 T1（稀） | 火焰抗性 T1、冰霜抗性 T1、闪电抗性 T1 | 生命上限(T3→T1)、火焰抗性(T1→T1) | 闪避(prefix)、冰霜抗性(suffix)、闪电抗性(suffix) | 生命上限 差 T1 档 | phys_added、fire_added、melee_elem、attack_speed | -3119.0 | 5504.0 |
| Weapon | Twilight Longsword | - | 护甲 T1、药剂充能 T1 | - | 护甲(suffix)、药剂充能(suffix) | - | fire_added、attack_speed、ignite_full_life、socketed_gem | -16093.9 | 0.0 |
| Weapon2 | Sanctuary Sword | - | 护甲 T1、药剂充能 T1 | - | 护甲(suffix)、药剂充能(suffix) | - | phys_added、attack_speed | 0.0 | 0.0 |

## 四、生存线缺口

| 部位 | 基底 | 缺 | 族 | 该部位的 Δ生存上界 |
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

## 五、市场搜索锚

| 部位 | 词条族 | 建议档位 | 市场 stat 过滤 | 类目 |
|---|---|---|---|---|
| Amulet | 暴击率 | - | 暴击率提高 #% | accessory |
| Amulet | 暴击率 | - | 法术暴击率提高 #% | accessory |
| Amulet | 暴击伤害 | - | 暴击伤害加成提高 #% | accessory |
| Amulet | 暴击伤害 | - | #% 怪物暴击伤害加成 | accessory |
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

## 六、PoB2 未导入的部位

- Offhand（基底 Blacksteel Tower Shield）：char_data 的 name 与基底不一致，PoB2 按 name 匹配基底，所以这个部位导不进去

这些部位的天花板与对照不可用（不是算法缺口，是 PoB2 侧没导进去）

