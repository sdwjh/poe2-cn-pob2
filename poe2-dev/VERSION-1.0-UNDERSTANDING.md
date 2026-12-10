# VERSION-1.0-UNDERSTANDING.md —— 1.0 版本理解（★ PoB2 升级前的前置理解）

> **这份文档干什么**：★ 在 PoB2 升级到 1.0 **之前**，★ 先把「1.0 改了什么」形成一份结构化理解；★ 等 PoB2 升到 1.0 后，★ 按这份理解去**复查**（★ 复查的具体动作与判定阈值在 `VERSION-UPGRADE.md` Step 4.1）。
>
> **这份文档不干什么**：
> - ★ **不写「该怎么改」** —— ★ 那是 `VERSION-UPGRADE.md` 的职责；
> - ★ **不预判「这会让我变强/变弱」** —— ★ 那是 Agent 在**解释时**该判断的，★ 不是文档该预设的结论；
> - ★ **不把「未获取」的内容写成已知** —— ★ 拿不到的就标「不可获取 / 待获取」。

---

## §0　数据可获取性总览（★ 先说清证据边界）

| 源 | 可获取性 | 本轮实际拿到什么 |
|---|---|---|
| ★ 1.0 PN 正文（★ poe2db 版本页 `us/Version_1.0.0`）★ | ★ **部分可获取** ★ | ★ 抓到**前约 47 KB** 正文：★ 战役/联赛/新平台/新职业/新技能/新 Unique/Unique 重做与改名；★ **树 / 暴击 / 升华 / 词缀细节段落在 100 KB 抓取上限之后，★ 未获取** ★ |
| ★ 官方 patch notes（★ `pathofexile.com` 论坛线程、`pathofexile2.com/fullrelease`）★ | ★ **不可获取** ★ | ★ Cloudflare **403** ★ |
| ★ poe2db 逐条数据页（★ `Skill_Gems` / `Passive_Skill_Tree` / uniques / 词缀…）★ | ★ **站点可达**（★ 200）★ | ★ 本轮**未逐条抓取**（★ 页面体积大、★ 每页抓取上限 100 KB）；★ `Passive_Skill_Tree` 页可完整取到（★ 26 KB）★ |
| ★ vaal.tools（★ PoE2 库）★ | ★ **站点可达**（★ 200，★ title：PoE2 Database for Items, Skills, Uniques & Mods）★ | ★ 本轮**未抓取内容**（★ 截断在 100 KB）★ |
| ★ poe2db 国服版（★ `cn/`、`tw/`）★ | ★ 可达但**更短**（★ 文本 25 KB / 20 KB）★ | ★ 英文版信息量最大，★ 本文档以英文版为准 ★ |

★ ★ **结论**：★ 本文档的 §1.1–§1.3（★ 天赋树 / 暴击 / 升华）★ **只有摘要级信息**；★ §1.4（★ 其他）是**本轮从 PN 正文实测抓到的**部分 ★ ★ 两者可信度不同，★ 已逐条标注。

---

## §1　版本变化摘要（★ 只写「改了什么」）

### 1.1　天赋树

- ★ **500+ 新节点**（★ **来源：已知摘要**；★ PN 的天赋树段落**未获取** → ★ 「★ 完整 PN 待获取」）★

### 1.2　暴击体系

- ★ **暴击体系重做**（★ **来源：已知摘要**；★ PN 的暴击段落**未获取** → ★ 「★ 完整 PN 待获取」）★

### 1.3　升华

- ★ **Gemling Legionnaire 升华大砍**（★ **来源：已知摘要**；★ PN 的升华段落**未获取** → ★ 「★ 完整 PN 待获取」）★

### 1.4　其他（★ ★ 本节来自 PN 正文实测抓取，★ 可信度高于摘要）★

**完整六幕战役**

- ★ 新增 **Act 5 & 6**（★ 剧情最终章）；★ 两幕合计 **24 个新区域**
- ★ **18 个新 Unique Boss** + **20+ 个新 Champion Rare**
- ★ **120+ 新基础物品类型**（★ 配 Act 5/6 风格新美术）
- ★ **Interludes 被移除**，★ 其内容迁到游戏其他位置

**新联赛：Conquerors of Wraeclast**

- ★ 三个阵营，★ 争夺城堡（★ 每阵营 100+ 座可攻陷）
- ★ **指挥官 + Waystones 委派**的实时终局系统（★ 队长带兵清图、★ 拿奖励）
- ★ **护城战**玩法；★ 新锻造材料（★ 可把普通词缀 reforge 成 **fractured** 词缀并锁定）
- ★ 挑战联赛 → **Lordsworn Armour Set** + Totem 装饰（★ 展示挑战完成数）
- ★ Standard / Hardcore / Solo Self-Found 变体（★ Hardcore 死亡后进 Standard）

**平台与语言**

- ★ 支持 **macOS**（★ 独立客户端与 Steam 客户端）★
- ★ 新增 **土耳其语**

**角色与赛季**

- ★ Early Access 联赛**角色创建关闭**；★ 已有角色与物品仍可访问；★ 官方引导转向新联赛/标准联赛

**新职业：Duelist（剑士）**（★ 全新职业，★ 一整批新技能）★

- ★ 技能清单（★ PN 原文列出）：★ `Master at Arms`、`Arcane Parry`、`Blade Conduit`、`Blade Plunge`、`Bloodied Blade`、`Charged Slash`、`Cyclone`、`Earthrend`、`Echoing Strikes`、`Haemorrhage`、`Intimidate`、`Perforate`、`Rain of Steel`、`Rending Dash`、`Sand Scour`、`Sandblast`、`Seething Metal`、`Slicing Winds`、`Worldcutter`

**其他新技能**

- ★ `Molten Forge`、`Blood Rage`、`Soul Extraction`

**新 Unique 物品（★ 数十件；★ PN 里是完整清单，★ 本文档只摘可确认的部分）★

- ★ `Abyssus`、`Ashcaller`、`Benevolence`、`Elysium`、`Gatecrasher`、`Hand of Weeping Black`、`Hiltless`、`Kaom's Roots`、`Nighthowl`、`Oro's Sacrifice`、`Penance`、`Redbeak`、`Requiem`、`Riptide`、`Siegebreaker`、`The Leviathan`、`The Wanderer`、`The Watcher in the Dark`、`Windripper`、`Winter's Bite` …

**Unique 重做 / 改名 / 机制改动**

| Unique | 1.0 的改动 |
|---|---|
| ★ `Radiant Grief` | ★ 改名 **Runemastered Lace Hood**（★ 原 Runeforged Lace Hood）★ |
| ★ `Aerisvane's Wings` | ★ 改名 **Pledge of Absolution** ★ |
| ★ `Keeper's Oblation` | ★ 改名 **Benevolence** ★ |
| ★ `Dead Ringer` | ★ 改名 **Graveturn Bell** ★ |
| ★ `Rod of Enervation` | ★ 改名 **Sable Edge** ★ |
| ★ `Feast of Entropy` | ★ 改名 **Vile Communion** ★ |
| ★ `Splinter of Lorrata` | ★ 施加的毒改为**坏死**，★ 不再允许毒无限叠层 ★ |
| ★ `Strugglescream` | ★ 有概率被**腐化成稀有** ★ |

★ ★ PN 末尾还有「★ Added missing "Reworke…」★ → ★ **该段被 100 KB 抓取上限截断**，★ 完整改动清单待获取 ★

---

### 1.4.1　改名映射落地（EN 侧）

上表的六个改名已落成词典 `poe2-kit/data/unique_renames_1_0.json`（EN 旧名 -> EN 新名）。
每条标了来源（本节表格，源头是 poe2db 版本页 us/Version_1.0.0 的 PN 正文 Unique Items 段尾）
与 `en_side: en_pending_cn_align`（EN 侧待 CN 对齐）。

| EN 旧名 | EN 新名 | CN 侧 | CN 侧状态 |
|---|---|---|---|
| `Radiant Grief` | `Runemastered Lace Hood` | 辉煌遗恨 | cn_pending_new_sample |
| `Aerisvane's Wings` | `Pledge of Absolution` | 艾瑞斯维恩之翼 | cn_pending_new_sample |
| `Keeper's Oblation` | `Benevolence` | （现有词典查不到） | cn_unknown |
| `Dead Ringer` | `Graveturn Bell` | （现有词典查不到） | cn_unknown |
| `Rod of Enervation` | `Sable Edge` | （现有词典查不到） | cn_unknown |
| `Feast of Entropy` | `Vile Communion` | （现有词典查不到） | cn_unknown |

只补 EN 侧，不动 CN 侧词典：现有 `unique_cn_en.json` 仍按旧 EN 名对应（CN 侧新名要等新样本确认）。
标 `en_pending_cn_align` 是为了防止「EN 有新名、CN 还是旧名」的半边映射被直接当权威用。

## §2　对当前项目的影响（★ 只写「哪个模块会受影响」）★

| 1.0 的变化 | ★ 受影响的模块 | ★ 影响的形态（★ 不写「该怎么改」）★ |
|---|---|---|
| ★ 天赋树 500+ 新节点 | ★ **TreeData 版本** | ★ 树数据目录版本号（★ 现 `0_5` -> ? ）★ |
| ★ | ★ **known_deviations（dex −10）** | ★ 该偏差的根因链（★ 树节点缺失）★ 是否还成立 |
| ★ | ★ **DEVIATION_SIGNATURE** | ★ 四条里「dex」那条可能增/减 |
| ★ 暴击体系重做 | ★ **PoB2 计算层**（★ 暴击相关 stat 与公式）★ | ★ 暴击类 stat 的解析与计算 |
| ★ | ★ **known_deviations / DEVIATION_SIGNATURE** | ★ 若出现暴击类偏差，★ 签名要跟着动 |
| ★ Gemling 升华大砍 | ★ **ascendancyFacts**（★ `pob2_output.ascendancyFacts.nodes`）★ | ★ 节点 id 与效果文本 |
| ★ | ★ **结构层机制依赖**（★ `mechanic_dependencies` 里的 `ascendancy_override`）★ | ★ 它引用的节点效果依据可能不再成立 |
| ★ | ★ **known_deviations（life +218）** | ★ Virtuous Barrier 的 Mote 计数根因（★ 贡献宝石的集合）★ 会变 |
| ★ | ★ **ladder_snapshot.json** | ★ archetype 匹配（★ Twister / Gemling）★ 的样本群与 `sample_size` |
| ★ 新 Unique（数十件）| ★ **unique 词条库**（★ `pob2_uniques*.json` / `unique_bulk.json`）★ | ★ 新增条目 |
| ★ | ★ **市场层**（★ J5 判据的物品池）★ | ★ 可出现的物品集合 |
| ★ Unique 改名 | ★ **unique 词条库的键名** ★ | ★ 改名 = 旧键失效，★ 词缀链会对不上 |
| ★ 新技能（★ Duelist 18 个 + 3 个）★ | ★ **技能 / 辅助宝石词典**（★ `gem_support` / `skill_bulk`）★ | ★ 新技能的词条与等级 |
| ★ | ★ **结构层技能分组**（★ `build_structure.py` 的技能分组）★ | ★ 新技能进不了分组 = 分组结论缺项 |
| ★ 120+ 新基础物品类型 | ★ **基础类型词典**（★ `base_types_cn_en.json`）★ | ★ 基础类型的中英对照 |
| ★ | ★ **国服对应数据**（★ 需抓国服）★ | ★ 国服同一批基础类型的命名与属性 |
| ★ 新联赛机制（★ 指挥官 / 城堡 / 护城战）★ | ★ **市场层**（★ 物品池与价格来源）★ | ★ PoB2 计算层不涉及，★ 但市场数据源会变 |
| ★ Act 5-6 / 新怪 / 新 Unique Boss | ★ **市场层**（★ 物品池）★ | ★ 同上 |

★ ★ **注意**：★ 上表只标「哪个模块会受影响」，★ **处置动作在 `VERSION-UPGRADE.md` Step 4.1**（★ 那里有每条对应的复查命令与判定阈值）★ ★

---

## §3　数据来源（★ 每条标可获取 / 不可获取）★

| 变化 | 来源 | 可获取性 |
|---|---|---|
| ★ 天赋树 500+ 新节点 | ★ **已知摘要**（★ 非 PN 原文）★ | ★ **不可获取**（★ PN 对应段落未取到）★ |
| ★ 暴击体系重做 | ★ **已知摘要**（★ 非 PN 原文）★ | ★ **不可获取** ★ |
| ★ Gemling 升华大砍 | ★ **已知摘要**（★ 非 PN 原文）★ | ★ **不可获取** ★ |
| ★ 完整六幕战役 | ★ PN 正文「The Complete Six-Act Campaign」段 | ★ **可获取** ★ |
| ★ 新联赛 Conquerors of Wraeclast | ★ PN 正文「Conquerors of Wraeclast League」段 | ★ **可获取** ★ |
| ★ 平台与语言 | ★ PN 正文「New Platforms and Languages」段 | ★ **可获取** ★ |
| ★ 角色创建关闭 | ★ PN 正文「With the launch of Full Release…」段 | ★ **可获取** ★ |
| ★ 新职业 Duelist + 技能清单 | ★ PN 正文「New Class: The Duelist」段 | ★ **可获取** ★ |
| ★ 其他新技能（3 个）★ | ★ PN 正文「Other New Skills」段 | ★ **可获取** ★ |
| ★ 新 Unique 清单 | ★ PN 正文「Unique Items」段 | ★ **可获取**（★ 完整清单在本轮抓到的正文里，★ 本文档只摘了一部分）★ |
| ★ Unique 改名 / 机制改动 | ★ PN 正文「Unique Items」段尾的改名与改动清单 | ★ **可获取**（★ 末尾「Added missing "Reworke…」之后被截断）★ |
| ★ 官方 patch notes 原文 | ★ `pathofexile.com` 论坛 / `pathofexile2.com/fullrelease` | ★ **不可获取**（★ Cloudflare 403）★ |
| ★ poe2db 逐条 1.0 数据（★ 新技能 / 新词缀 / 新天赋节点的具体条目）★ | ★ poe2db 各数据页 | ★ **站点可达、★ 本轮未逐条抓取** ★ |
| ★ vaal.tools 的 1.0 数据 | ★ vaal.tools | ★ **站点可达、★ 本轮未抓取内容** ★ |

---

## §4　待确认项（★ 不可获取的部分，★ 数据到手后补）★

| # | 待确认 | ★ 怎么拿到 | ★ 补到哪 |
|---|---|---|---|
| 1 | ★ **天赋树改动的完整清单**（★ 500+ 新节点的具体节点与效果）★ | ★ PN 天赋树段落（★ 待突破 100 KB 抓取上限）★ 或 poe2db `Passive_Skill_Tree` 数据页 | ★ §1.1 + §3 |
| 2 | ★ **暴击体系重做的具体规则** | ★ PN 暴击段落 / poe2db | ★ §1.2 + §3 |
| 3 | ★ **Gemling Legionnaire 升华的具体改动**（★ 节点 id / 效果 / 砍掉了什么）★ | ★ PN 升华段落 / poe2db `Ascendancy Classes` | ★ §1.3 + §3 |
| 4 | ★ **Unique 的完整重做清单**（★ 抓取截断处之后的部分）★ | ★ PN 版本页剩余部分 | ★ §1.4 表格 |
| 5 | ★ **新词缀 / 新基础类型的国服对应** | ★ 国服数据（★ 需 share_code 走 `pipeline_formal.py`）★ | ★ §2 + §3 |
| 6 | ★ **Duelist 职业在国服侧的存在形态**（★ 国服是否同步、有哪些技能）★ | ★ 国服数据 | ★ §1.4 + §2 |

★ ★ 本文档**只做理解记录**，★ 不产生任何代码改动；★ ★ 数据到手后按 `VERSION-UPGRADE.md` Step 4.1 的清单去**复查**，★ 而不是照着本文档去改代码 ★ ★