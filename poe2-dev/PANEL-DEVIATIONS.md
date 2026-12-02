# 面板对照与已知偏差（单个角色的准度）

**这份文档是什么**：本项目的数值可信度靠"面板与国服逐项对照"来证明。本文档记录
对照方法、已归因的偏差、以及**刻意不修**的偏差及理由。

**核心前提**：国服面板 = 原版面板（同一套计算逻辑）。所以"国服面板值 - PoB2 面板值"
的差，要么是 **PoB2 没算某个来源**，要么是 **我们少喂了数据**。
**PoB2 侧的数据缺口要如实标注；我们这边的缺口必须补。**

---

## 1. 对照方法

- **国服侧**：样本目录的 `GetPanelAttr.json`（腾讯 API 原始返回，13 个字段）
- **PoB2 侧**：产物 `panels.ws1` / `panels.ws2`（PoB2 自己算出的面板）
- **工具**：`python poe2-kit/panel_crosscheck.py`（或跑报告时自动出这一节）
- **判定**：多数字段完全一致 -> 说明对照口径本身对齐，此时差异按**真实差异**看待

---

## 2. quest 加成（任务/剧情奖励）：PoB2 原生机制，我们**不需要**注入

### 2.1 机制（PoB2 侧）

`Classes/ImportTab.lua:983`：

    self:ImportQuestRewardConfig(charPassiveData.quest_stats)

即 **PoB2 自己会读 `char_data.passives.quest_stats`**，然后（`ImportTab.lua:829-920`）：

1. 把每条 stat 归一化成"数量无关的 key + 数值"（`statKey`，:833），累积成 `statTotals`；
2. 遍历 PoB2 内置的 `Data/QuestRewards.lua`（**逐任务**表）；
3. 某任务的奖励行所需总量都够 -> 标记该任务已完成（`configTab.input`）；
4. 已完成任务的奖励经 `configTab:BuildModList()` 生效。

**所以 quest 加成一直是生效的**（精魂 100 = King In The Mists + Ignagduk + Lythara 三个任务）。

### 2.2 为什么曾经误判

我们一度以为"quest 没喂给 PoB2"，于是额外注入了一份 —— 实测精魂 167 -> 267（**重复计算**），
才意识到 PoB2 原生已经处理了。**该注入已删除**（`pob2_adapter.lua` 里不再有这段代码）。

### 2.3 逐条对照工具（`poe2-kit/quest_alignment.py`）

按 PoB2 的 `statKey` 口径把"我们喂的"与"PoB2 任务表"分开说清：

| 分类 | 含义 | 本例 |
|---|---|---|
| `matched` | 喂了且 PoB2 有对应任务 -> **已生效** | 7 类（精魂/生命/魔力/火冷雷抗） |
| `pob2_missing` | 我们喂了，但 **PoB2 任务表里没有这条** -> 喂了也不生效（PoB2 侧数据缺口） | 7 类（见 §2.4） |
| `we_missing` | **PoB2 有对应任务，但我们没喂** -> 我们少喂了（可补） | 1 类：`+2 Weapon Set Passive Skill Points`（13 个任务） |

### 2.4 PoB2 任务表里没有、我们喂了也白喂的 7 类

- `30% increased Global Armour, Evasion and Energy Shield` <- **闪避差 3005 的根因**
- `+5% to all Elemental Resistances`
- `30% increased Life Recovery from Flasks`
- `25% increased Stun Threshold`
- `+1 Charm Slot`
- `30% increased Charm Effect Duration`
- `58 个毁面首领`（PoB2 有专门的 placeholder 处理，见 ImportTab.lua:842）

**归属**：PoB2 侧 `Data/QuestRewards.lua`（0.5.5）没有这些任务 -> **PoB2 数据缺口**，
不追、勿修。可用 `ground.py "<机制英文名>"` 查该机制在 PoB2 的建模状态。

### 2.5 我们少喂的：`+2 Weapon Set Passive Skill Points`（13 个任务）

PoB2 的任务表里有一整类"武器组天赋点"奖励（每个任务 +2，共 13 个任务），
国服 `quest_stats` 里没有对应条目 -> 我们没喂。
**是否影响数值**：PoB2 的天赋分配由我们给的节点 id 列表驱动（`hashes`），点数缺失
只影响 PoB2 的"可用点数"校验，不改变已分配节点的计算结果 —— 但仍应补上（见下）。

---

## 3. 已归因的偏差（实测角色：旋龙 / Gemling 99）

对照结果：13 个字段中 **9 个完全一致**（护甲、四抗中的 3 个、能量护盾、魔力、精魂、力量、智力），
4 个有差异：

| 字段 | 国服 | PoB2 | 差 | 归因 |
|---|---|---|---|---|
| 火抗 | 69 | 80 | +11 | **口径差异**：PoB2 值 80 **超过抗性上限 75**（POE2-RULES.md §1.1）-> 该字段是"上限前最大值"而非国服口径的"实际值" |
| 闪避 | 13021 | 10016 | -3005 | **PoB2 侧数据缺口**：对应的任务奖励 `30% increased Global Armour, Evasion and Energy Shield` 不在 PoB2 的 `QuestRewards.lua` 里 -> 喂了也不生效（§2.4） |
| 敏捷 | 181 | 171 | -10 | **待查**：属性天赋（`skill_overrides`）已验证 14/14 全部按国服指定应用（诊断确认 PoB2 认了 17 个给 Dex 的节点、合计 95），差值**不来自属性天赋分配** |
| 生命 | 1726 | 1944 | +218 | **待查**：quest 守恒核对显示差值既不等于 `+20 生命上限`（20）也不等于 `5% 生命上限`（86），故不是 quest 造成的；PoB2 多算，来源待查 |

**"待查"的含义**：还没定位到具体来源，**如实标注不掩盖**。定位到就补进本表。

---

## 4. 自动归因（工具已实现）

报告的「面板与国服对照」一节会自动给出：

- 每个差异字段的 国服值 / PoB2 值 / 差值
- **超上限归因**：PoB2 值超过该属性已知上限时，标为"上限前最大值"（口径差异，非算错）
- **quest 守恒核对**：逐条判定 quest 加成在 PoB2 侧是
  `already_counted` / `missing_in_pob2` / `likely_partial` / `not_assessable`

报告的「任务加成（quest）喂准情况」一节给出 §2.3 的三分类。

---

## 5. 复现与复查

```bash
cd poe2-kit
python panel_crosscheck.py            # 面板逐字段对照 + quest 守恒
python quest_alignment.py             # quest 喂准情况（matched / pob2_missing / we_missing）
python run_e2e.py --data-dir data --goal "你的目标"
```

工具只**指出**差异与归因，**不修正任何数值**。
