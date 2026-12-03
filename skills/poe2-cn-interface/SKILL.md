---
name: poe2-cn-interface
description: PoB2 侧"要什么数据、期望什么形态"的接口清单与对齐方法。当需要查 PoB2 读取了哪些字段、按什么规则匹配、按什么顺序读、或排查"某个数据 PoB2 读不到"时使用。触发词：PoB2 接口、PoB2 读取字段、ImportTab、ModParser、charData、itemData、skillData、charPassiveData、接口没对上、PoB2 读不到。
---

# Skill：PoB2 接口（PoB2 要什么、期望什么形态）

## 铁律

1. **接口的权威是 PoB2 源码**，不是我们的记忆、不是文档、不是"上次是这样"。
   每次都重新扫源码确认（行号会变）。
2. **读不到 ≠ 数值错**。PoB2 读不到我们的数据（正则没命中 / 字段名不对 / 下标不对），
   症状是"数据凭空消失"，不是"数值偏了"。先查接口，再谈数值。
3. **一个都不能猜**。接口形态必须从 PoB2 代码里读出来，
   **不允许**"大概是这个格式吧"。

## PoB2 的数据入口（全部）

| 入口 | 位置 | 读什么 |
|---|---|---|
| `ImportItemsAndSkills(charData)` | `Classes/ImportTab.lua:1097` | `charData.equipment` / `charData.skills` |
| `ImportItem(itemData, slotName)` | `Classes/ImportTab.lua:1336` | 24 个 `itemData` 字段 |
| `ImportPassiveTreeAndJewels(charData)` | `Classes/ImportTab.lua:927` | `charPassiveData` 7 个字段 |
| `ImportQuestRewardConfig(questStats)` | `Classes/ImportTab.lua:829` | `quest_stats`（**任务驱动**：见下） |

## 字段清单（扫源码得出，别手抄）

```
charData(9)      : char class equipment jewels league level name passives skills
charPassiveData(7): alternate_ascendancy hashes jewel_data mastery_effects
                    quest_stats skill_overrides specialisations
itemData(24)     : baseType corrupted desecrated doubleCorrupted duplicated
                    enchantMods explicitMods flavourText fractured frameType
                    grantedSkills id ilvl implicitMods inventoryId mirrored
                    mutated name properties requirements runeMods sanctified
                    socketedItems sockets typeLine x
skillData(6)     : corrupted properties socketedItems support typeLine
                    weaponRequirements
```

扫法（全引擎）：
```powershell
# 字段级扫描
python poe2-kit/check_inputs.py
```

## 关键接口规则（已核对，行号以源码为准）

### 1. 技能等级：**按下标 + 正则**（ImportTab:1224-1239）
```lua
for _, property in pairs(skillData.properties) do
  if property.name == "Level" then
    if skillData.properties[_ + 1].values[1][1]:match("(%d+) Level[s]? from Gem") then
      gemInstance.level = tonumber(...)
    else
      gemInstance.level = tonumber(property.values[1][1]:match("%d+"))
    end
    if skillData.properties[_ + 2].values[1][1]:match("(-?%d+) Level[s]? from Corruption") then
      gemInstance.corruptLevel = tonumber(...)
    else
      gemInstance.corruptLevel = 0
    end
  elseif escapeGGGString(property.name) == "Quality" then
    gemInstance.quality = tonumber(property.values[1][1]:match("%d+"))
  end
end
```
要点：
- `_` 是**属性数组的下标** -> "Gem" 那条必须在 Level 的**紧接着下一位**，
  "Corruption" 在下下位。中间夹别的条目就**读不到**。
- "Quality" 的 name 要 escapeGGGString 后**精确等于** `Quality`。

### 2. 获得技能：拼串 + 规则（ImportTab:1552-1562 + ModParser:3599-3600）
```lua
-- ImportTab
local grantedSkills = string.format("%s: %s", grantedSkillInfo.name, grantedSkillInfo.values[1][1])
local modList = modLib.parseMod(grantedSkills)
-- ModParser
["grants skill: %D+"]             = function(_, skill) return grantedExtraSkill(skill, 1) end
["grants skill: level (%d+) (.+)"] = function(num, _, skill) return grantedExtraSkill(skill, num) end
```
=> 最终文本必须是 `"grants skill: level 25 Spear Throw"` 这种形状。
注意：`grants skill: spear throw` 在 ModParser 里是 **display-only**（注释：
granted by CharacterMeleeSkills）-> 喂了不会改变数值，这是**正常**的。

### 3. 附魔/涂油：独立字段（ImportTab:1511-1518）
```
item.enchantModLines <- itemData.enchantMods
item.runeModLines   <- itemData.runeMods
```
不要把附魔并进 `explicitMods` —— 会丢掉 `enchant=true` 的那条路径。

### 4. 圣化：布尔透传（ImportTab:1465 -> Item.lua:683）
```
item.sanctified = itemData.sanctified
```

### 5. 任务加成：**任务驱动 + 消耗式匹配**（ImportTab:829-917 + Data/QuestRewards.lua）
完整机制（实测源码）：
1. 每条 quest stat 先过 statKey（ImportTab:833）：
   escapeGGGString -> lower() -> 数字换成 #
   **escapeGGGString 对 [Key|中文] 保留中文部分**（Common.lua:1082），
   所以国服那条 58 个[BrokenFace|毁面首领] 的键是 # 个毁面首领，
   而 PoB2 要的是 # broken boss faces（ImportTab:842 的特判）-> 匹配不上。
   => **quest_stats 必须是纯英文、且用 GGG 的 stat 名**（58 Broken Boss Faces）。
2. 相同键的条目**累加**成总数（statTotals）。
3. 遍历 Data/QuestRewards.lua（215 条）：对每个任务，检查它的 stat 行是否被
   totals 覆盖；匹配上就**消耗**掉额度（matchQuest 里做减法，ImportTab:888-889）。
   => **同一 stat 有多个任务时，先遍历到的先拿额度**，后面的可能因额度不够而匹配不上。
4. 匹配上的任务写进 configTab.input[quest..Description..Area..Info]，再 BuildModList。
=> quest_stats 的作用是让 PoB2 知道这个角色完成了哪些任务，不是直接加数值。
=> **任务表里有这条 ≠ 我们的 quest_stats 能匹配上**（措辞/额度/顺序都可能对不上）。
### 6. 抗性惩罚：只改**上限**（CalcSetup:972-974）
```lua
modDB:NewMod("FireResist", "BASE", env.configInput.resistancePenalty or -60, "Base")
```
=> 逐档实测（7 档）面板火抗**恒为 80**（被 cap 封顶），
   惩罚档位对火/雷/冷抗**面板值无影响**。别拿它解释面板差值。

### 7. 咒符槽位（Item.lua:2499）
```
item.charmLimit = self.base.charmLimit + calcLocal(modList, "CharmLimit", "BASE", 0)
```
=> "+1 Charm Slot" 就是 stat `CharmLimit`。
=> **药剂不占符位**（红/蓝药不算符）——PoB2 算出的符位数是对的，别误判。

## 计算实际读取的 config（PoB2 计算代码里真正读的 22 个）
```
ailmentMode cooldownMode physMode repeatMode ruthlessSupportMode TotemsSummoned
multiplierManaBurnStacks resistancePenalty armourCalculationMode ignoreJewelLimits
ignoreItemDisablers EHPUnluckyWorstOf DisableEHPGainOnBlock enemyDamageType
ChanceToIgnoreEnemyPhysicalDamageReductionMode EEIgnoreHitDamage
enemyLevel enemyIsBoss enemyDistance enemySpeed PvpScaling
enemyMultiplierPvpDamage multiplierPvpTvalueOverride
```
（还有 2 个 placeholder：enemyDistance / enemySpeed）
**这些是 PoB2 的内部口径参数，不是"国服数据"** ->
去调它们属于"猜 PoB2 内部参数"，违反"只提供数据、不做推算"的边界。
除非国服原数据里有对应的信息（那就该从原数据出，不该反推参数）。

## 怎么查一个"PoB2 读不到"的问题

1. `python poe2-kit/check_iface.py` —— 用 PoB2 的规则跑我们的数据
2. 在 PoB2 源码里找它读这个字段的那一行（`grep` 字段名）
3. 看它要的是**字段名**、**values 里的文本**、还是**下标位置**
4. 回原数据确认：那个信息**在原数据里有没有**？
   - 有 -> 我们没映射/形态不对 -> 改转换层
   - 没有 -> 端点形态局限（国际服同端点同样没有）-> 如实标注，不补
5. 再跑 `verify_data_complete` + `panel_crosscheck` 验证


## 偏差定位方法（可复用，来自上游 pob4agents 的推导结构）

偏差**不能停在现象**，要拆到 mod 级。方法四步：

**1. 拆到 mod 级**（不是看面板总数）：
   PoB2 的 `env.player.modDB:Tabulate("BASE", nil, "<资源名>")` 能给出每个来源的贡献。
   例：生命 = base 1555 x (1 + 25%)，base 1555 = 1204[Base] + 20[Quest] + 39[Item] + 292[Strength]。

**2. 算术闭合**（差值必须能被算出来，不能「大概是这个」）：
   例：1555 x (20% - 6%) = 217.7 ≈ +218 -> 完全吻合 -> 根因确定。

**3. 交叉验证**（用同类项反证）：
   例：火抗差 11，而冰抗/电抗（quest 加成完全一样）都不差 => 不是 quest 加成的问题，
   而是**只有火**才有的来源（火焰净化光环）。
   **没有这一步，很容易把「共同的缺口」误判成「某一条的缺口」。**

**4. 归类到三类之一**（见 `poe2-dev/ADAPTER-STATE.md`）：
   - 转换层漏喂数据 -> 修转换层（例：升华技能覆盖的属性节点）
   - PoB2 模型/口径问题 -> 如实标注，**不补偿**（例：瞬时状态的 Mote 计数、封顶口径）
   - API 未暴露 -> 如实标注（不是「国服缺数据」）

★ 反解出来的数字要标明**它依赖什么**：
  例：生命偏差若用「面板反推 Mote 数」来修，那个数是**当时**的战斗瞬时状态 ——
  换个时间/换场战斗就变了，属于**推算**，按边界只能标注不能注入。


### 光环类偏差的定位路径（实测用过，可复用）

光环给的抗性/伤害是**独立来源**（source 形如 `Skill:<技能id>`），
所以偏差定位可以只盯这一个来源，不必逐项拆全表：

1. **看 mods 里的 source**：PoB2 产物里 `resourceMods` 带 `source` 字段，
   `Skill:PurityOfFirePlayer` 就是「火焰净化光环」给的。
2. **受控实验：逐级扫描**（改喂进去的技能等级，看该来源的值怎么变）
   —— 实测得到线性关系 `光环值 = 30 + 有效等级`，
   与 PoB2 技能表 `Data/Skills/<file>.lua` 的 `statSets[1].levels[L] = 22+(L-1)` 不一致，
   差值固定 => PoB2 认定的**有效等级**比我们喂的高（等级加成来源在 PoB2 内部算）。
3. **穷举排除我们喂错**（每一项都做一次「去掉后重算」）：
   装备词缀 / 装备基底隐含（`Data/Bases/*.lua` 的 implicit）/ 天赋节点 / 升华节点 /
   辅助宝石 / 获得技能（grantedSkills）/ 珠宝 —— 全去掉后该来源的值不变
   => 加成**不来自我们喂的数据** => 归类为 PoB2 侧问题（只标注，不补偿）。
4. **交叉验证同类项**：冰抗/电抗与国服完全一致，而三者的任务加成完全一样
   => 差异只在「只有火才有」的来源上。

★ 诊断脚本：`poe2-kit/diag_aura.lua`（逐组计算 + 读 modDB 的光环 mod + 扫技能等级类 mod），
  用法：`python poe2-kit/run_lua.py <engine> poe2-kit/diag_aura.lua <char_data.json> 1 <pob2_adapter.lua>`


## 第三方交叉验证（拿另一个实现当基准）

**原理**：同一个角色，让**另一个独立实现**读同一份国服数据，逐项对比 ——
它有的我们没有 / 我们有的它没有，就暴露了转换的缺口。

可用的第三方：`poe2db.tw/cn/account`（WeGame 一键分享网址 -> `.build`）。
链路与逐项对比见 `poe2-dev/THIRD-PARTY-CROSSCHECK.md`。

★ 本轮验证到的三件事（可复用的方法）：
1. **天赋**：它的 155 个节点（PoB 的 stringId）与我们的 155 个（GGG 数字 ID）
   经映射后**完全一致** -> 天赋转换可信。
2. **词缀原文**：解它的页面得到 425 条国服中文词缀，与我们的原始数据对比。
   差异全是**辅助宝石的 gemTabs stats** —— 那些**不需要我们喂**
   （PoB2 从自己的 `Data/Gems.lua` 按 gem 名+品质算）；
   我们要保证的是**名字与品质**正确（主技能 Quality 实测已对）。
3. **ID 空间**：它用 GGG 的 gameId（单数 `Metadata/Items/Gem/`），
   PoB2 的表键是复数 `Gems/` -> 它踩了 PoB2 自己数据不一致的坑。
   这催生了 **G6 标识符落位闸门**。

## 版本更新怎么做

PoB2 换版本 = `Data/` 变了。新增数据的流程：
1. 重扫字段清单（`check_inputs.py` 会扫引擎源码）
2. 对照新 `Data/` 补词典
3. 跑 `check_iface` + 闸门
4. 更新本 Skill 的"关键接口规则"（行号与规则）
