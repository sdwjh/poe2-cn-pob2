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

### 5. 任务加成：**任务驱动**（ImportTab:983 + Data/QuestRewards.lua）
PoB2 按 `QuestRewards.lua` 的**逐任务**表匹配后经 configTab 生效。
=> **任务表里没有的加成，喂多少遍都不生效**（这是 PoB2 侧的数据缺口，不是我们少喂）。
=> quest_stats 的作用是"让 PoB2 知道这个任务已完成"，不是"直接加数值"。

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

## 版本更新怎么做

PoB2 换版本 = `Data/` 变了。新增数据的流程：
1. 重扫字段清单（`check_inputs.py` 会扫引擎源码）
2. 对照新 `Data/` 补词典
3. 跑 `check_iface` + 闸门
4. 更新本 Skill 的"关键接口规则"（行号与规则）
