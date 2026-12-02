---
name: poe2-cn-convert
description: PoE2 国服（WeGame）原始数据 → GGG 原版 ID / 英文形态的转换层。当需要"把国服数据转成 PoB2 能用的形态"时使用：新增词典条目、新增接口字段映射、排查"某个数据没翻译/没映射"、版本更新后补充新数据。触发词：国服转换、CN→EN 映射、GGG ID、词典、翻译、mod 翻译、baseType 映射、equipments/skills/jewels 转换。
---

# Skill：国服原始数据 → GGG 原版形态（转换层）

## 铁律（不可协商）

1. **同一版本 = 同一份数据**。国服与国际服在同一游戏版本下数据完全一致。
   转换不是"把国服翻译成另一种数据"，而是把**同一份数据**翻译成 **PoB2 期望的形态**
   （字段名 / 结构 / 枚举 / 聚合方式 / 排列顺序）。
   算不准时唯一正确的动作是**复查接口与原数据**；**不允许**用"国服/国际服有差异"解释偏差。

2. **数据一个都不能猜**。转换层的每个输出值都必须能在原数据里找到出处
   （原样透传，或按 PoB2 期望的形态换形态）。
   **禁止**：推算、估计、补偿、反推参数、默认值填充、"差不多"的映射。

3. **对照 GGG ID，不对照中文**。国服的中文名只是**同一个 ID 的另一种语言**。
   映射的权威是 **GGG 的 ID / 英文名**（PoB2 的 `Data/` 里有权威集合）。
   中文 -> 英文的对照表是**映射证据**，不是数据本身。

4. **转换层不参与计算**。转换层只负责"把数据送到 PoB2 期望的位置"，
   算出来的数值一律由 PoB2 负责。

## 转换层职责边界

| 层 | 做什么 | 不做什么 |
|---|---|---|
| 转换层 | 读国服原始 JSON -> 按 PoB2 期望的**字段名/结构/形态/顺序**产出 char_data | 不算 DPS、不算面板、不做取舍判断 |
| PoB2 | 接收 char_data -> 计算 | 不猜我们没给的数据 |

## 转换点清单（改代码前先对这张表）

原始数据文件（国服 WeGame 端点，位于 `samples/<角色>/`）：

| 文件 | 内容 | 转换到 char_data 的什么 |
|---|---|---|
| `GetRoleInfo.json` | 角色身份（name/level/class/league） | `character` |
| `GetEquipments.json` | 装备 + 插槽物 + 词缀 + 属性 | `equipment[]`（24 个 PoB2 字段） |
| `GetSkills.json` | 技能 + 辅助宝石 + 属性 | `skills[]` |
| `GetJewels.json` | 珠宝 | `passives.jewel_data` |
| `GetTree*.json` / `GetRoleKeyData.json` | 天赋 | `passives.hashes` 等 |

PoB2 侧期望的字段清单（**权威来源 = PoB2 源码**，见 Skill `poe2-cn-interface`）：

- `charData`: char / class / equipment / jewels / league / level / name / passives / skills
- `charPassiveData`: hashes / specialisations / alternate_ascendancy / mastery_effects /
  skill_overrides / jewel_data / quest_stats
- `itemData`（24）: inventoryId / id / baseType / typeLine / name / frameType / ilvl / x /
  properties / requirements / implicitMods / explicitMods / enchantMods / runeMods /
  socketedItems / sockets / corrupted / desecrated / fractured / sanctified /
  grantedSkills / flavourText / mutated / mirrored / duplicated / doubleCorrupted
- `skillData`: typeLine / support / properties / socketedItems / weaponRequirements / corrupted

## 转换点的标准做法（形态映射，不是翻译）

**A. 文本形态**（PoB2 按正则匹配 values 里的文本）
例：PoB2 `ImportTab.lua:1224-1239` 读技能等级：
```
properties[i]   name == "Level"              -> 技能等级
properties[i+1] "N Level from Gem"          -> 宝石提供的等级
properties[i+2] "N Level from Corruption"   -> 腐化提供的等级
```
国服：`等级=19` / `技能石等级 19` / `由腐化 +1 等级`
=> 输出：`{"name":"Level","values":[["19",0]]}` +
         `{"name":"","values":[["19 Level from Gem",0]]}` +
         `{"name":"","values":[["1 Level from Corruption",1]]}`

**B. 布尔/标记字段**：国服给了就直接透传（如 `sanctified`）。

**C. 排列顺序**：PoB2 有些地方**按下标**读（如上例的 `_ + 1`/`_ + 2`），
   顺序不对就读不到 -> 需要按 PoB2 的读法重排（同一份数据，只换排列）。

**D. 保序对应**：转换层保持原数组顺序，闸门/检查器才能"按位置"比对
   （原数组第 i 项 <-> char_data 第 i 项）。

## 词典（映射证据）

- `data/lexicon.json`：分域（base / gem_skill / gem_support / rune / jewel ...）的中英对照
- `data/mod_exact_cn_en.json` / `mod_templates_cn_en.json` / `mod_text_cn_en.json`：词缀
- `data/base_cn_en_full.json` / `base_types_cn_en.json`：基底
- `data/rune_cn_en.json`：符文/灵魂核心/神像
- `data/unique_cn_en.json` / `poe2db_unique_en.json`：传奇装备

**词典只放"ID 对照"**，不放计算结论。翻译不出来的条目必须**显式报告**（未翻译计数），
不能悄悄跳过。

## 怎么验证"这次转换是对的"

1. `python poe2-kit/check_inputs.py` —— PoB2 要的字段，我们喂了没有（字段级缺口）
2. `python poe2-kit/check_iface.py` —— 按 PoB2 的匹配规则跑我们的数据，
   判定"PoB2 读得到 / 读不到"（**读不到 = 形态没对上**，不是数值错）
3. `python poe2-kit/verify_data_complete.py --data-dir <产物目录>` —— G2 数据完整闸门
   （A 装备 base / B 词缀 / C 镶嵌物 / D 珠宝 / E 技能 / F 天赋，逐项 100%）
4. 面板对照 `python poe2-kit/panel_crosscheck.py` —— PoB2 面板 vs 国服 API 面板逐字段

**判定标准**：闸门全绿 + 面板逐字段对照。**任何一项不对，回到接口与原数据复查**，
不加补偿、不改数值。

## 版本更新怎么做

新增数据 = 三步，**不重写**：
1. 把 GGG 新增/变更的 ID 集合拉出来（PoB2 的 `Data/` 是权威）
2. 把国服侧对应的新中文条目加进词典（保持"ID 对照"形式）
3. 跑 `check_inputs` / `check_iface` / `verify_data_complete` —— 有缺口就补

不要为了"通过检查"而改判定标准。
