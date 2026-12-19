# 缺口表样例（当前角色 S1魔鬼筋肉人）

与 `poe2-kit/data/roles/poe2-cn-wegame-1.0/scan/slot_gap.json` 同一次运行生成。

用 `python poe2-kit/slot_gap.py --char <char_data.json> --skill Eviscerate` 生成。

```
目标技能：Eviscerate（EvisceratePlayer）
标签集：attack、melee、area、physical、crit

=== 输出线 ===
要找的词条族 12 个：范围(core)、攻击元素增伤(core)、攻击增伤(core)、攻击速度(core)、暴击率(core)、暴击伤害(core)、近战元素附加与转伤(core)、近战增伤(core)、附加物理(core)、物理增伤(core)、暴击触发(secondary)、物理转元素(secondary)
  [equip] Ring  Unset Ring
      已有：近战元素附加与转伤
      缺：范围[computable]、暴击率[computable]、暴击伤害[computable]、附加物理[computable]
  [equip] Belt  熔火信条
      缺：范围[computable]
  [equip] Ring2  Unset Ring
      已有：近战元素附加与转伤、附加物理
      缺：范围[computable]、暴击率[computable]、暴击伤害[computable]
  [equip] Amulet  Stellar Amulet
      缺：暴击率[computable]、暴击伤害[computable]
  [equip] Helm  Crown of Eyes
      缺：暴击率[computable]
  [equip] Gloves  Vaal Mitts
      已有：攻击速度、近战元素附加与转伤
      缺：暴击率[computable]、附加物理[computable]
  [equip] Weapon  Oro's Sacrifice
      已有：攻击速度
      缺：攻击元素增伤[computable]、暴击率[computable]、暴击伤害[computable]、附加物理[computable]、物理增伤[computable]
  [flask] Flask  Ultimate Life Flask
      缺：范围[computable]、攻击元素增伤[computable]、攻击增伤[computable]、攻击速度[computable]、暴击率[computable]、暴击伤害[computable]、近战元素附加与转伤[computable]、近战增伤[computable]、附加物理[computable]、物理增伤[computable]、暴击触发[computable]、物理转元素[computable]
  [equip] Weapon2  翠绿獠牙
      已有：攻击速度、附加物理
      缺：攻击元素增伤[computable]、暴击率[computable]、暴击伤害[computable]、物理增伤[computable]
  [charm] Flask  Stone Charm
      缺：范围[computable]、攻击元素增伤[computable]、攻击增伤[computable]、攻击速度[computable]、暴击率[computable]、暴击伤害[computable]、近战元素附加与转伤[computable]、近战增伤[computable]、附加物理[computable]、物理增伤[computable]、暴击触发[computable]、物理转元素[computable]
  [equip] Offhand2  翠绿獠牙
      已有：攻击速度、附加物理
      缺：攻击元素增伤[computable]、暴击率[computable]、暴击伤害[computable]、物理增伤[computable]
  [charm] Flask  Silver Charm
      缺：范围[computable]、攻击元素增伤[computable]、攻击增伤[computable]、攻击速度[computable]、暴击率[computable]、暴击伤害[computable]、近战元素附加与转伤[computable]、近战增伤[computable]、附加物理[computable]、物理增伤[computable]、暴击触发[computable]、物理转元素[computable]
  [charm] Flask  Thawing Charm
      缺：范围[computable]、攻击元素增伤[computable]、攻击增伤[computable]、攻击速度[computable]、暴击率[computable]、暴击伤害[computable]、近战元素附加与转伤[computable]、近战增伤[computable]、附加物理[computable]、物理增伤[computable]、暴击触发[computable]、物理转元素[computable]
  [flask] Flask  Transcendent Mana Flask
      缺：范围[computable]、攻击元素增伤[computable]、攻击增伤[computable]、攻击速度[computable]、暴击率[computable]、暴击伤害[computable]、近战元素附加与转伤[computable]、近战增伤[computable]、附加物理[computable]、物理增伤[computable]、暴击触发[computable]、物理转元素[computable]
  [jewel] Jewel x=11  Ruby
      已有：近战增伤
      缺：范围[computable]、攻击增伤[computable]、暴击伤害[computable]
  [jewel] Jewel x=19  Ruby
      缺：范围[computable]、攻击增伤[computable]、暴击伤害[computable]、近战增伤[computable]
  [jewel] Jewel x=43  Ruby
      已有：暴击伤害
      缺：范围[computable]、攻击增伤[computable]、近战增伤[computable]
  [jewel] Jewel x=48  Ruby
      缺：范围[computable]、攻击增伤[computable]、暴击伤害[computable]、近战增伤[computable]
  [passive] 天赋树  已占 140 个节点
      已有：攻击增伤、暴击伤害
      缺：范围[computable]、攻击元素增伤[computable]、攻击速度[computable]、暴击率[computable]、近战元素附加与转伤[computable]、近战增伤[computable]、附加物理[computable]、物理增伤[computable]、暴击触发[computable]、物理转元素[computable]
      可填（未占用节点）：ailment_immunity×9、area_eff×165、attack_elem×14、attack_speed×122、avoid×2、cast_speed×51、chaos_inc×43、cold_inc×42、cold_pen×18、crit_chance×10、dot_rate×22、flask_recover×1、ignite_duration×11、ignite_magnitude×17、ignite_rate×11、life×70、lightning_added×3、lightning_inc×61、lightning_pen×27、melee_elem×16、melee_inc×37、minion_inc×8、minion_life×30、phys_inc×94、phys_to_elem×13、projectile_inc×43、regen×50、res_chaos×20、res_cold×16、res_lightning×16、skill_duration×59
  [ascendancy] 升华  已占 1 个节点
      缺：范围[computable]、攻击元素增伤[computable]、攻击增伤[computable]、攻击速度[computable]、暴击率[computable]、暴击伤害[computable]、近战元素附加与转伤[computable]、近战增伤[computable]、附加物理[computable]、物理增伤[computable]、暴击触发[computable]、物理转元素[computable]
      可填（未占用节点）：area_eff×15、armour×15、attack_inc×1、attack_speed×4、block×5、cast_speed×3、chaos_inc×3、crit_chance×7、crit_damage×6、crit_trigger×1、dmg_taken×11、dot_rate×1、elem_inc×6、es×8、evasion×5、fire_inc×1、ignite_duration×1、ignite_magnitude×1、life×13、melee_inc×1、minion_life×1、phys_added×2、phys_inc×2、projectile_inc×3、regen×2、res_all×4、res_chaos×1、res_fire×4、spell_inc×4、ward×5

=== 生存线 ===
要找的词条族 17 个：生命上限(core)、能量护盾(core)、护甲(core)、闪避(core)、壁垒(secondary)、火焰抗性(core)、冰霜抗性(core)、闪电抗性(core)、混沌抗性(core)、生命回复(core)、生命偷取(secondary)、药剂回复(core)、药剂充能(core)、受到伤害(core)、闪避几率(secondary)、格挡(secondary)、异常免疫(secondary)
  [equip] Offhand  Chernobog's Pillar
      已有：护甲、火焰抗性、混沌抗性
      缺：生命上限[computable]、能量护盾[computable]、闪避[computable]、壁垒[computable]、冰霜抗性[computable]、闪电抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [equip] Ring  Unset Ring
      已有：冰霜抗性
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [equip] Belt  熔火信条
      已有：护甲、火焰抗性
      缺：生命上限[computable]、能量护盾[computable]、闪避[computable]、壁垒[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [equip] Ring2  Unset Ring
      已有：生命上限、火焰抗性
      缺：能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [equip] Amulet  Stellar Amulet
      已有：能量护盾、护甲、闪避
      缺：生命上限[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [equip] Helm  Crown of Eyes
      已有：火焰抗性
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [equip] Gloves  Vaal Mitts
      已有：护甲、生命偷取
      缺：生命上限[computable]、能量护盾[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [equip] Weapon  Oro's Sacrifice
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [flask] Flask  Ultimate Life Flask
      已有：药剂充能
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [equip] Weapon2  翠绿獠牙
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [charm] Flask  Stone Charm
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [equip] Boots  Runeforged Ornate Greaves
      已有：护甲、冰霜抗性、闪电抗性
      缺：生命上限[computable]、能量护盾[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [equip] Offhand2  翠绿獠牙
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [charm] Flask  Silver Charm
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [charm] Flask  Thawing Charm
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [flask] Flask  Transcendent Mana Flask
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [equip] BodyArmour  Seastorm Mantle
      已有：生命上限、能量护盾、护甲、闪电抗性、生命回复、受到伤害
      缺：闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、混沌抗性[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [jewel] Jewel x=11  Ruby
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [jewel] Jewel x=19  Ruby
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [jewel] Jewel x=43  Ruby
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、格挡[computable]、异常免疫[computable]
  [jewel] Jewel x=48  Ruby
      已有：格挡
      缺：生命上限[computable]、能量护盾[computable]、护甲[computable]、闪避[computable]、壁垒[computable]、火焰抗性[computable]、冰霜抗性[computable]、闪电抗性[computable]、混沌抗性[computable]、生命回复[computable]、生命偷取[computable]、药剂回复[computable]、药剂充能[computable]、受到伤害[computable]、闪避几率[computable]、异常免疫[computable]

=== PoB2 盲区（走上界估算，不当 0 用）===
  满血点燃（ignite_full_life）：POB2-NOT-MODELED.md 第 14 条声明「使用该武器击中时必定点燃满血目标」在 ModCache 里只有显示文本没有 stat（点燃伤害与持续时间算不了）。
  点燃免疫（ignite_immunity）：POB2-NOT-MODELED.md 第 3 条声明「可以免疫点燃」在 tradeable stat 里未定义。
  击杀充能（kill_charge）：GGG 侧是充能获取类词缀；POB2-NOT-MODELED.md 第 15 条声明「击败敌人时有 30% 的几率获得一点充能」在 ModCache 里只有显示文本没有 stat。
  镶嵌宝石（socketed_gem）：GGG 侧就是哑 stat；POB2-NOT-MODELED.md 第 16 条声明「PoB2 无按镶入宝石数叠加」的实现。
```
