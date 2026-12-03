# 国服（WeGame）角色数据清单 —— 我们实际拿到了什么

> 全部来自真实样本 `samples/poe2-cn-wegame/`（今次发达啦 / Gemling Legionnaire / lvl 99）的原始响应，
> 不含推测。**PoB2 的接口需求见 `skills/poe2-cn-interface/SKILL.md`。**

## 1. 端点总览

| 文件 | 大小 | 内容 |
|---|---|---|
| `GetRoleInfo.json` | 1KB | 角色身份：name / level / class_name / class_id / league_id / account_name |
| `GetRoleKeyData.json` | 1KB | 面板原值 = **A 级验收基准** |
| `GetPanelAttr.json` | 1KB | 腾讯 AI 面板（部分 estimated_* 是算出来的，仅参考） |
| `GetEquipments.json` | 78KB | 装备 + 插槽物 + 词缀 + 属性 |
| `GetSkills.json` | 216KB | 技能 + 辅助宝石 + 技能属性 |
| `GetJewels.json` | 5KB | 珠宝（7 颗） |
| `GetTalentTree.json` | 12KB | 天赋（见 §3） |

## 2. 珠宝 —— **有词条和数值**

每条 `jewel_data`：

| 字段 | 有无 | 说明 |
|---|---|---|
| `socket_id` / `socket_name` | 有 | 插槽位置（`PassiveJewel_4`，数字即 GGG 的 x 索引，0-based） |
| `jewel.id` / `display_name` / `name` | 有 | id / 显示名 / 基底名 |
| `jewel.rarity` / `level` / `icon` | 有 | 稀有度 / 等级 / 图标 |
| `jewel.mod_descriptions` | **有，含数值** | 形如 `values:["...[CriticalDamageBonus|暴击伤害加成] 12%"]` —— 数值都在 |
| **Radius** | **无** | 要从词条「将范围升级为极大型」推出（GGG: `Upgrades Radius to Very Large`） |

★ 已修：Radius 不再写死 `Small`。
  PoB2 的 `Classes/Item.lua:830-841` 按 Radius 属性定 `jewelRadiusIndex`
  （Small=1/Medium=2/Large=3/Very Large=4，见 `Modules/Data.lua:668-684`），
  写死 Small 会让 Time-Lost Emerald（极大型）只覆盖 1 环而不是 4 环
  -> 「范围内的核心天赋」少算。
  现在：词条里有「升级为 X」就喂 `Variable`（PoB2 会 defer，从 mod 的
  `timeLostJewelRadiusOverride` 读出 2/3/4，见 `Item.lua:1823-1825`），否则喂 GGG 默认的 `Small`。
  实测：本角色 `jewelRadiusIndex` 由 1 变 **4**；数值无变化（这两个插槽周围没有核心天赋），
  但对有核心天赋的角色影响很大。

## 3. 天赋树

| 字段 | 有无 | 说明 |
|---|---|---|
| `hashes` | 有（107） | **已分配的节点 ID —— 直接就是 GGG 原版节点 ID**（已验证 155 个 ID 全部存在于 PoB2 的 `TreeData/0_5/tree.json`，0 缺失） |
| `skill_overrides` | 有（43） | 升华技能覆盖的「任意属性」节点选了哪个属性（力量 16 / 智慧 13 / 敏捷 14） |
| `specialisations` | 有（set1 / set2，各 24） | **升华的两套专精**；PoB2 的 `ImportTab:948-952` 把 `setN` 解释成**武器组 N** |
| `quest_stats` | 有（14） | 任务加成（中文原文，需翻译成 GGG 措辞） |
| `jewel_data` | 有（7 个插槽） | 珠宝插槽 |
| `hashes_ex` | **无**（空） | PoB2 也不用 |
| `mastery_effects` | **无** | ★ **精通（Mastery）效果** —— PoB2 的 `PassiveSpec:420` 规定 Mastery 节点必须选了效果才分配 |
| `alternate_ascendancy` | **无** | 第二升华（PoB2 传 0） |

★ 精通缺口的影响：本角色 PoB2 分配的节点类型为
  `Normal 108 / Notable 39 / Socket 7 / Keystone 1 / ClassStart 1 / AscendClassStart 1`，**Mastery 0**
  -> 本角色无影响；**其他角色若分配了精通节点，PoB2 会不分配它（少算精通效果）**。
  这是**接口未暴露**（不是国服数据缺），如实标注，不补偿。

## 4. 「1、2 套天赋」的准确答案

- **普通天赋树只有一套**（`hashes` 107 个）。PoE2 没有 PoE1 那种双天赋树。
- **两套的是升华专精**：`specialisations.set1` / `set2`，各 24 个节点。
  PoB2 把 `setN` 当成**武器组 N**（`ImportTab:948-952`），
  所以双武器组共用一套普通天赋，但**升华专精分武器组**。
- 双武器组的 DPS/面板差异来自**武器与技能组**，不是两套天赋树。

## 5. 装备

字段：inventoryId / id / baseType / typeLine / name / frameType / ilvl / x / y /
properties / requirements / implicitMods / explicitMods / enchantMods / runeMods /
socketedItems / sockets / corrupted / desecrated / fractured / **sanctified** / rarity / realm / league /
utilityMods / grantedSkills / identified / verified / flavourText / icon / descrText

★ 无：`doubleCorrupted` / `duplicated` / `mirrored` / `mutated`（PoB2 要，但国服不返回；
  这四个是「复制/镜像/变异」标记，对数值无影响）。
★ **灌注（sanctified）国服给了**（护符 = true）—— 之前我们没传，已修。
★ **enchantMods（谵妄涂油）国服给了** —— 之前并进了 explicitMods，已改为独立字段。
★ **grantedSkills（获得技能）国服给了** —— 之前没喂，已按 PoB2 形态补上。
