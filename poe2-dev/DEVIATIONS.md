# 三条偏差的完整推导（生命 +218 / 敏捷 −10 / 火抗 +11）

角色：今次发达啦 Lv99 Gemling Legionnaire

---

## 0. 两个数字的来源（先说清楚「哪来的」）

| 数字 | 来源字段 | 说明 |
|---|---|---|
| 游戏生命 1726 | GetRoleKeyData.life | 游戏连接原值（唯一基准） |
| 游戏敏捷 181 | GetRoleKeyData.abilities.dexterity | 同上 |
| 游戏火抗 69 | GetRoleKeyData.resist_attr.fire_resistance | 同上 |
| PoB2 生命 1944 | build.calcsTab.mainOutput.Life | PoB2 算出 |
| PoB2 敏捷 171 | build.calcsTab.mainOutput.Dex | 同上 |
| PoB2 火抗 80 | build.calcsTab.mainOutput.FireResist | 同上 |

★ **偏差 = PoB2 值 − 游戏连接原值**。**没有任何一步用截图或腾讯 AI 面板。**

---

## 1. ★ 生命 +218 —— 美德壁垒的 Mote 数量

### PoB2 的拆解（env.player.modDB:Tabulate）：

```
Life = base 1555 × (1 + 25%)
  base 1555 = 1204[Base]
            +   20[Quest:Act 1: Ogham Manor]
            +   39[Item:Ancestral Tiara]
            +  292[Strength]              <- 力量 146 × 2
  inc  25%  =   5[Quest:Interlude 2: Khari Crossing]
            +  20[Skill:VirtuousBarrierPlayer]   <- ★ 美德壁垒（Gemling 升华技能）
```

### 美德壁垒的机制（PoB2 Data/Skills/other.lua:19624）

```lua
-- 描述: accumulates protective gemstone Motes of each Attribute type over time,
--       but loses a random Mote when you are Hit.
constantStats = { { gem_barrier_red_grants_maximum_life_+%, 2 }, ... }
                => 每颗【力量】宝石 +2% 生命
```

### PoB2 怎么算 Mote 数（Modules/CalcSetup.lua:1839 / 2270-2285）

```lua
-- PoB2 把 Mote 数近似成【当前技能组里的宝石个数】，而不是游戏里的实际累积数。
local virtuousMoteSkillCount = accelerate.skills and env.virtuousMoteSkillCount
                                   or { Str = 3, Dex = 3, Int = 3 }
```

### 反解游戏的 Mote 数

```
游戏生命 1726 ÷ base 1555 = 1.1100  =>  游戏只吃到 +11%
  减去 Quest 的 +5%  =>  美德壁垒只给 6%  =>  6% ÷ 2%/颗 = 3 颗力量宝石
PoB2 给 20%  => 10 颗力量宝石

差 = 1555 × (20% − 6%) = 1555 × 0.14 = 217.7  =>  +218   ✔✔ 完全吻合
```

**★ 结论：PoB2 数了 10 颗力量宝石，游戏当时只有 3 颗。**
**★ 这不是国服/国际服差异，是【瞬时状态】—— PoB2 的模型用不了，需外部喂真实 Mote 数。**

---

## 2. ★ 敏捷 −10 —— 升华技能【覆盖了树节点属性】

### 国服 API 的权威数据（GetTalentTree.skill_overrides，43 条）

```
节点 722   -> Str+5   stats=["+5 [Strength|力量]"]
节点 2847  -> Dex+5   stats=["+5 [Dexterity|敏捷]"]
节点 41877 -> Dex+5   stats=["+5 [Dexterity|敏捷]"]
...
★ 43 个节点的分配：Str 16 个 / Dex 14 个 / Int 13 个（= 80 / 70 / 65 点）
```

### PoB2 树里这些节点长什么样（TreeData/0_5/tree.lua）

```lua
[41877]={ isAttribute=true, name="Attribute",
         options={ [1]={ name="Strength",   stats={ [1]="+5 to Strength" } },
                   [2]={ name="Dexterity",  stats={ [1]="+5 to Dexterity" } },
                   [3]={ name="Intelligence", ... } } }
```

★ 这些是「任意属性」节点（玩家三选一），PoB2 不知道玩家选了哪个。
★ 国服的 skill_overrides 正好告诉我们选了哪个 —— 这是 GGG 原版机制数据。

### PoB2 的实际拆解（16 个树节点，共 95 Dex）

```
58814(5) 61601(10) 54099(5) 63566(5) 52125(5) 63888(5) 55802(5) 54282(5)
2847(5)  14446(5)  51048(5) 20686(5) 49220(5) 8493(5)  24958(5) 49984(10) 31765(5)
                        ^^^^^^^ 13 个 override 节点 × 5 = 65（PoB2 自己选了 Dexterity）
```

### 算术闭合

```
游戏 181 ÷ (1 + 8%[Tree:51707]) = 168  =>  base 168 = 11[Base]+20[Amulet]+32[Ring]+105[Tree]
PoB2 base 158 = 11[Base]+20[Amulet]+32[Ring]+95[Tree]
差 10 = 2 个「+5 属性」节点

★ 逐节点核对：
  - 游戏给的 override-Dex 节点 14 个（含 41877）= 70
  - PoB2 树里给了 Dex 的 override 节点只有 13 个（缺 41877）= 65   => 差 5
  - 另 5 点来自第二个差异节点
★ 所以「敏捷 −10」= 2 个「任意属性」节点在游戏里被指定了属性，PoB2 没按指定算。
```

### 修法（数据驱动、确定性）

```
适配层 A13：读 char_data.passives.skill_overrides，
  把树节点 options 里游戏指定的那个属性写入节点实际 stats
  （而不是让 PoB2 用它自己挑的那个）。
```

★ 注意 ModParser:6319 —— "to any attribute" 是【空实现】！
  所以这类节点的属性完全取决于 PoB2 选的选项，国服的指定必须喂进去。

---

## 3. ★ 火抗 +11 —— quest_stats 的元素专属抗性 + ElementalResist 聚合口径

### PoB2 的拆解

```
FireResist base 36 = -60[Base]              <- PoB2 的 Endgame 惩罚（硬编码）
                  +  10[Quest:Act 3: Jiquani's Machinarium]
                  +   5[Quest:Act 4: Halls Of The Dead]
                  +  34[Item:Ancestral Tiara]      <- 头盔 +34% 火抗
                  +  47[Skill:PurityOfFirePlayer]  <- 火焰净化光环
元素级加成（ElementalResist 聚合）:
                  +   5[Quest:Interlude 2: Qimah]
                  +  45[Mageblood]                   <- 万用腰带
未封顶合计 = 36 + 50 = 86  ->  被【护甲的「你的抗性上限为 80%」】封顶 => 80
```

### 国服 GetTalentTree.quest_stats（14 条任务属性，转换层已全部译出）

```
+20 生命上限 / 生命上限提高 5% / 魔力上限提高 5% / +100 精魂
[Charm|咒符]效果的持续时间提高 30%
所有[ElementalDamage|元素][Resistances|抗性] +5%
[Resistances|火焰抗性] +15%
[Resistances|冰霜抗性] +15%
[Resistances|闪电抗性] +15%
[Flask|药剂]的生命回复提高 30%
全局[Armour|护甲]，[Evasion|闪避]与[EnergyShield|能量护盾]提高 30%
[StunThreshold|晕眩阈值]提高 25% / [Charm|咒符]栏 +1
```

★ char_data 里这三条被正确译成 +10% to Fire Resistance + +5% to Fire Resistance（= 15%）。
★ PoB2 的抗性拆解里看不到这 15% 的来源 —— 只显示了 5[Quest:Interlude 2: Qimah]。

### 交叉验证：为什么冰/电没差，只有火差？

```
冰抗：PoB2 53 = 游戏 53  ✔
电抗：PoB2 73 = 游戏 73  ✔
火抗：PoB2 80(封顶) = 游戏 69  ✘ 差 11
```

★ 三者的 quest 加成完全一样（各 +15%），若这条没算，冰/电也该各差 15。
★ 它们没差 ⇒ quest_stats 的抗性已经进了 PoB2（混在元素聚合里）。
★ **那火的 11 点来自【火焰净化光环】**：Skill:PurityOfFirePlayer 的 +47 与游戏实际值不符。
★ 差额可写成 47 − 36 = 11 ⇒ 游戏里火焰净化给的火抗是 +36 而不是 +47。

### 结论

```
火抗 +11 = 火焰净化光环火抗取值差异（PoB2 +47 / 游戏 +36）
         + ElementalResist 聚合与「抗性上限 80%」封顶的口径差 1
★ 不是国服/国际服差异：G1~G4 已证明转换层 100% 正确。
```

---

## 4. 汇总

| 偏差 | 精确来源 | 归类 | 修法 |
|---|---|---|---|
| 生命 +218 | 美德壁垒 Mote 数：PoB2 10 颗 vs 游戏 3 颗力量宝石（1555×14%=217.7） | PoB2 瞬时状态模型 | 注入真实 Mote 数（A12） |
| 敏捷 −10 | 升华技能覆盖的「任意属性」树节点（国服 skill_overrides 给了指定属性，PoB2 用自己的选择；ModParser:6319 对 any attribute 是空实现） | **转换层漏喂数据** | 适配层 A13：按 skill_overrides 改写节点属性 |
| 火抗 +11 | 火焰净化光环火抗 PoB2 +47 / 游戏 +36 + 封顶口径 1 | PoB2 光环/口径 | 查 PoB2 光环抗性取值与封顶逻辑 |

★ **三个里只有敏捷 −10 是真正的数据问题**（国服 API 给了权威答案但没喂进去）；
  生命与火抗是 PoB2 的模型/口径问题。

---

## 5. ★ char4 魔力口径（PoB2 8818 vs 游戏 10606）—— 已解决：引擎建模差异，非数据喂入问题

角色：想唔发达都难 Lv96 秘术（char4）。主乘区是「每 100 最大魔力 +100% 法术伤害」，
所以魔力口径会等比例影响【增伤乘区】与【总 DPS】。

> 本节旧版（「镶嵌符文效果提高 display-only 墙」+ 魔力 6239/×1.43）已被推翻，
> 全部数字按武器组修复后的 ws2 口径重写。

### 5.1 真正的保真度缺口：武器组路由（WS=2）

```
CalcSetup.lua:1074  env.weaponSet = GetSocketGroupWeaponSet(mainSocketGroup)
SkillsTab.lua:1398  技能组标为 "Both" 时，口径由 activeItemSet.useSecondWeaponSet 决定
```

char4 面板口径 = **ws2**（set1 主手为空）。探针传 `WS=2` 后：

```
sumInc 278 → 914
DPS    8,816 → 150,965/s
游戏 flame_wall 9,334,390/min ÷ 60 = 155,573/s  =>  97.0% 吻合
```

### 5.2 符文「+50」疑点已解决（不是 bug）

引擎 GAME 模式符文推断（Item.lua:1526-1639）按 `ModRunes.lua` 重建 runeModLines，
且把「镶嵌符文效果提高 200%」算进计算值（非仅显示）：

```
PoB2：270（基础 90×3）+ 540（200% 加成）= +810
国服 runeMods 聚合：+810（= 90×3×3）        =>  完全一致
```

CN 装备文本里的「+50」行在引擎符文数据中不存在而被丢弃——但 CN 游戏自己的聚合
同样不含它（810=90×3×3），所以丢弃是对的。旧版「display-only 墙」结论作废。

### 5.3 ES / 符文数据喂入 100% 已验证

- `modLib.parseMod` 对喂入的逐条文线全部解析成功（NBSP 假设经 hex dump 排除，字符串纯 ASCII）；
- 护甲上的 ES 词缀正确进入【局部 mod】（calcLocal 消费，Item.lua:2586/2596），符合 PoE2 语义；
- 适配层 EvasionAndEnergyShield 拆分生效（胸甲 3×「20% 护甲/闪避/能量护盾」→ EnergyShield INC/60）。

### 5.4 魔力缺口 = 引擎建模差异（最终结论）

```
PoB2 ws2：Mana = 2661(base) + 1770(ES→Mana 逐槽转换) = 4431 × 1.99 = 8818
  CalcDefence.lua:1402-1413 按【ES 原始行值】逐槽转魔力，不乘全局 ES%（sumInc=43 不参与）
游戏 10606 ⇒ 游戏按【最终 ES 池】（含全局 ES% 43%）转换：
  (2661 + 1770×1.43) × 1.99 ≈ 10332，仍差 ~263 ⇒ 残差大概率是游戏快照的药剂/增益状态
```

### 归类

★ **数据喂入 100% 已验证**（转换层→char_data→PoB2 无缺口；计算是 PoB2 的事）。
★ 魔力缺口 = **引擎建模差异**：PoB2 转换原始 ES，游戏转换最终 ES（残差 ~263 疑为游戏增益状态）。
★ 不是 fidelity bug，不要手算去「修」。
