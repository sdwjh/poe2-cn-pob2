# 面板对照与已知偏差（单个角色的准度）

**这份文档是什么**：本项目的数值可信度靠"面板与国服逐项对照"来证明。本文档记录
对照方法、已归因的偏差、以及**刻意不修**的偏差及理由。

**核心前提**：国服面板 = 原版面板（同一套计算逻辑）。所以"国服面板值 - PoB2 面板值"
的差，要么是 PoB2 没算某个来源，要么是 PoB2 多算了 —— **两种都是真实偏差**，
不能用"口径不同"一句话带过。

---

## 1. 对照方法

- **国服侧**：样本目录的 `GetPanelAttr.json`（腾讯 API 原始返回，13 个字段）
- **PoB2 侧**：产物 `panels.ws1` / `panels.ws2`（PoB2 自己算出的面板）
- **工具**：`python poe2-kit/panel_crosscheck.py`（或跑报告时自动出这一节）
- **判定**：多数字段完全一致 -> 说明对照口径本身对齐，此时差异按**真实差异**看待

---

## 2. quest_stats（国服任务/剧情加成）：为什么**不注入** PoB2

国服 API 会返回一组任务/剧情加成（`GetTalentTree.talent_tree.quest_stats`），例如
`+100 精魂`、`全局护甲、闪避与能量护盾提高 30%`。PoB2 **没有 Quest 这个 stat source**
（`CalcSetup.lua:7` 的 `local calcs = require("Modules.CalcBase")` 是模块内 local，
全引擎没有产生 "Quest" 来源的规则），所以这些加成此前完全没进 PoB2。

### 2.1 实测（旋龙角色）

逐条注入后测每条在 PoB2 侧的实际效果（用 `quest_debug_index` 开关逐条量化）：

| quest 加成 | PoB2 侧实际效果 |
|---|---|
| `+30 / +30 / +40 to Spirit` | spirit +30 / +30 / +40（完全生效） |
| `+10% to Cold Resistance` | cold +10（完全生效） |
| `+5% increased Maximum Mana` | mana +42（生效） |
| `+10% to Fire Resistance` | **无变化**（PoB2 侧该抗性已饱和） |
| `30% increased Global Armour, Evasion and Energy Shield` | ES +268、**evasion +721**、armour +270（**远不足 30%**） |

### 2.2 结论：**两侧总额相同、构成不同** —— 注入会造成重复计算

拆开算就很清楚：

- 国服精魂 167 = 装备 `遗忘宝符` 的 +50 +17 = **67** + quest 的 **+100**
- PoB2 精魂 167 = 装备 **67** + **天赋**给的 100（PoB2 侧另有等值来源）

两边**总额都是 167**，但 100 的来源不同（国服来自 quest，PoB2 来自天赋）。
把 quest 注入 PoB2 -> 精魂变成 267（重复计算）。

这不是"国服没算 quest"，而是 **PoB2 已经通过别的来源拿到了等值**。
同理：`+5% 魔力`、`+10/+5% 冷抗` 在 PoB2 侧也已体现。

**所以：不注入 quest_stats。** 这不是"注入不准"，而是"注入会重复"。

### 2.3 "Global" 类加成的口径差异（PoB2 侧）

- GGG 数据里有 `30% increased Global Armour, Evasion and Energy Shield`（ModCache:4398/2901）
- PoB2 的 ModParser 有 `["global"] = { tag = { type = "Global" } }`（:1188）与
  `["armour, evasion and energy shield"] = { "Armour", "Evasion", "EnergyShield" }`（:257），
  但 **CalcDefence 的 `modsTotal = { "ArmourTotal" }`（:1357）没有任何规则产生 "ArmourTotal"**
  -> PoB2 **没有实现 "Global" 的独立语义**，把它当普通 Armour/Evasion 处理。
- 实测：带 "Global" 措辞的效果是去掉 Global 的 **2 倍**（evasion +1441 vs +720），
  说明 PoB2 对 Global 有特殊处理，但仍只生效一部分。

**归属**：PoB2 侧的机制缺口，**不追、勿修**（我们不臆造 PoB2 的 Global 语义）。
用 `ground.py "<机制英文名>"` 可查该机制在 PoB2 的建模状态。

---

## 3. 已归因的偏差（实测角色：旋龙 / Gemling 99）

对照结果：13 个字段中 **9 个完全一致**（护甲、四抗中的 3 个、能量护盾、魔力、精魂、力量、智力），
4 个有差异：

| 字段 | 国服 | PoB2 | 差 | 归因 |
|---|---|---|---|---|
| 火抗 | 69 | 80 | +11 | **口径差异**：PoB2 值 80 **超过抗性上限 75**（POE2-RULES.md §1.1），说明该字段是"上限前最大值"而非国服口径的"实际值" |
| 闪避 | 13021 | 10016 | -3005 | **PoB2 侧 Global 类加成只部分生效**（见 §2.3）；quest 守恒核对指向这条（预期效果 3906，实际缺 3005） |
| 敏捷 | 181 | 171 | -10 | 来源待查：属性天赋（`skill_overrides`）已验证 **14/14 全部按国服指定应用**（诊断确认 PoB2 认了 17 个给 Dex 的节点、合计 95），所以差值**不来自属性天赋分配** |
| 生命 | 1726 | 1944 | +218 | **PoB2 多算**：quest 守恒核对显示差值既不等于 `+20 生命上限`（20）也不等于 `5% 生命上限`（86），故不是 quest 造成的，来源待查 |

**"待查"的含义**：还没定位到具体来源，**如实标注不掩盖**。定位到就补进本表。

---

## 4. 自动归因（工具已实现）

报告的「面板与国服对照」一节会自动给出：

- 每个差异字段的 国服值 / PoB2 值 / 差值
- **超上限归因**：PoB2 值超过该属性已知上限时，标为"上限前最大值"（口径差异，非算错）
- **quest 守恒核对**：逐条判定 quest 加成在 PoB2 侧是
  - `already_counted`（已体现，PoB2 侧另有等值来源）
  - `missing_in_pob2`（确实缺这一条）
  - `likely_partial`（只生效一部分，如 Global 类）
  - `not_assessable`（该条的效果无法从面板字段判断）

---

## 5. 复现与复查

```bash
cd poe2-kit
python panel_crosscheck.py            # 或直接跑 run_e2e.py，报告里就有这一节
python run_e2e.py --data-dir data --goal "你的目标"
```

工具本身只**指出**差异与归因，**不修正任何数值** —— 与"归属 PoB2，不追、勿修"一致。
