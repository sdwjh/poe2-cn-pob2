# 词条驱动主技能提升分析设计

状态：按伤害结构优先口径改定，设计定稿。步骤1 伤害结构探针已完成，步骤2 至 5 待实施。

## 一、背景与动机

旧做法：从暗金候选池出发，逐部位把池内暗金换装实测，按 ΔDPS 排序给建议。
问题：视角是哪件暗金好，不是这个角色缺什么词条。暗金只是词条载体，
稀有装备、珠宝、药剂同样能承载增益词条，旧做法看不到它们。

新口径：分析单位是词条，不是装备。先理解角色的伤害结构，由结构推导对主输出
技能有增益的词条，再对比现有装备找缺口，最后反查带这些词条的物品并实测提升。
点伤与乘区只是伤害结构的一部分，一切以本角色的实际结构为准。

旧数据不废弃：swap_advice.json 的暗金实测结果继续保留，作为对照参考。

## 二、总体流水线

```
角色连接数据
   |
   v
步骤1  伤害结构提取          -> damage_structure.json
   |
   v
步骤2  结构推导词条清单      -> affix_value.json
       梯度表量化收益
   |
   v
步骤3  部位缺口分析          -> slot_gap.json
       依托词条文本映射层
   |
   v
步骤4  词条反查物品与提升实测 -> affix_advice.json
       物品是词条的载体证据
   |
   v
交互层报告页面呈现
```

每一步都产出独立 JSON，中间结果可单独核对，防止口径跑偏。

## 三、步骤1 伤害结构提取

输入：char_data.json、build_structure.json 的 main_damage_skill.socket_group_id。

机制已查实，不是设想：measure_gradient.lua 本来就调用
build.calcsTab:BuildOutput()，CalcsTab.lua 第 509 行把 MAIN 模式环境存进
calcsTab.mainEnv，CalcSetup.lua 第 872 行在 MAIN 模式开启 buildBreakdown，
CalcPerform.lua 第 1666 行据此构建 breakdown 表。也就是说，现有脚本跑完
BuildOutput 后，伤害结构已经在内存里，取数是现成的。

取数口径（已实测核对，2026-12-15）：mainEnv.modDB 是玩家级 modDB，结构化查询
只返回玩家层词条，按 BASE、INC、MORE 三类分开，例如 Damage INC 近战 99、攻击
95、火焰伤害 INC 32、元素伤害 INC 8。技能级点伤、武器伤害、攻速、暴击率在这张
表里全部为 0，不能当技能级数值用。技能级最终数字取 mainEnv.player.output 标量
表：CombinedDPS、各元素 StoredCombinedAvg、CritChance、CritMultiplier、Speed、
HitChance、武器基础伤害 *OnWeapon 1 等键。CalcBreakdown.lua 生成的 breakdown
推导链是带颜色码的显示字符串，脚本从中解析每元素的武器基础、附加点伤、基础伤害
倍率、有效倍率，作人类可读对照。注意边界：梯度注入用的 calcFunc 是 CALCULATOR
模式，Calcs.lua 第 483 行明确关闭 breakdown，分解要从 mainEnv 取，不是从
calcFunc 取。

输出 damage_structure.json，主技能每种伤害类型一条记录：

| 字段 | 含义 |
| --- | --- |
| base | 基础伤害，技能基础与武器基础 |
| flat | 附加点伤，按伤害类型分列 |
| inc | increased 总乘数 |
| more | more 独立乘区列表 |
| effMult | 有效乘数 |
| crit / speed | 暴击率、暴击伤害、攻击或施法速度 |
| dps | 该口径最终 DPS |

另记武器主副手变体与 CombinedDPS 总口径。

## 四、步骤2 结构推导词条清单

输入：damage_structure.json、梯度表机器。

原则：伤害结构决定什么词条有关连。结构显示主技能走哪些伤害类型、吃哪些乘区、
点伤占多大比重、暴击与速度如何参与，从这些推导出真正进入本角色主技能计算的
词条族。有关连词条清单由本角色的结构生成，每个角色一份，不是拿固定全局表
去套。

梯度表在本流水线里只当量化器：注入单条 mod 由 PoB2 重算主技能，实测每条词条
族的边际收益，不是理论估算。结构定哪些有关，梯度定有多少收益。

补点伤维度：现有梯度维度没有附加点伤，新增物理、火焰、冰霜、闪电、混沌各一条
点伤维度，注入方式与现有维度一致，实测每 100 点点伤的边际收益。

输出 affix_value.json：本角色有关连词条清单按实测收益排序，每条带单位 ΔDPS、
所属乘区、判定有收益或无收益。

## 五、词条文本映射层

比对的对象是装备上真实存在的词条文本，不是抽象维度。本层为步骤3与步骤4共用。

装备侧：当前装备词条解析走 PoB2 BuildModList，与 measure_swap.lua 同一口径，
词条文本与 stat 映射权威一致。

候选侧：暗金候选取 uniqueDB rawLines 完整物品文本，合成候选取生成的物品文本，
两者都由 PoB2 解析出词条文本与 stat。

mod 文本到 stat 的对应是 PoB2 自带的表，不另建映射。

## 六、步骤3 部位缺口分析

输入：char_data.json 的 equipment 与珠宝与药剂与护符、affix_value.json。

机制：当前装备逐部位取词条文本，与本角色有关连词条清单比对，看每个部位
已带哪些、缺哪些。珠宝、药剂、护符、光环词缀与装备部位同权处理。

输出 slot_gap.json，每部位一条：已覆盖的增益词条、缺失的增益词条、
缺失词条的单位收益。

## 七、步骤4 词条反查物品与提升实测

定位：物品是承载这些词条的证据，不是分析主体。报告主输出是词条到部位的缺口，
候选物品用来证明缺口可以填、能填多少。

输入：slot_gap.json、data/pob2_uniques_db.json、合成物品文本。

词条反查暗金：dump_unique_db.lua 已导出每件暗金的完整物品文本 rawLines，
离线扫描即可知道哪件暗金带哪条词条，不依赖网络。

合成假想装备：对缺失词条生成物品文本，基底取当前部位基底或该部位常见基底，
词条取目标词条的合理数值区间。measure_swap.lua 已证实 PoB2 直接解析物品文本，
new("Item"):Item(text) 与导入路径同机器。

提升实测：合成物品与反查到的暗金，走 measure_swap.lua 的 repSlotName 与
repItem 换装重算，逐部位实测 ΔDPS 与 ΔEHP。槽位合法性沿用 IsItemValidForSlot
门控，珠宝需已分配节点、戒指三需 AdditionalRingSlot 等规则不变。

输出 affix_advice.json，每部位一条：缺失词条、带该词条的暗金候选、
合成上限物品的实测 ΔDPS、提升方法结论。

## 八、交互层呈现

报告页面点击装备格，呈现该部位的词条驱动报告：该部位缺失的增益词条、
每条词条的单位收益、带这些词条的候选与实测提升。旧的暗金换装报告保留，
两者并列可切换，作为对照。

## 九、复用清单

| 机器 | 用途 | 状态 |
| --- | --- | --- |
| measure_gradient.lua 启动与注入模式 | 同进程跑计算 | 复用 |
| calcsTab.mainEnv 与 modDB 结构化查询 | 伤害结构提取 | 路径已查实 |
| gradient_dims.py 维度定义 | 词条收益量化器 | 降为量化器并补点伤维 |
| measure_swap.lua 换装重算与门控 | 提升实测 | 复用 |
| new("Item"):Item(text) | 解析合成物品文本 | 已证实可用 |
| dump_unique_db.lua rawLines | 暗金词条反查 | 复用 |
| build_structure.json 主技能组 | 定位主输出技能 | 复用 |
| swap_advice.json | 旧暗金实测对照 | 保留 |

## 十、开放问题

1. 光环口径：只算装备带的光环词缀，还是连角色自身光环技能一起分析。
2. 在售实物：是否叠加国服交易站在售数据给真实价格，匿名搜索实测受限。
3. 点伤维度数值区间：合成物品点伤词条取什么数值范围合理。

## 十一、实施顺序

1. 伤害结构探针：已完成。probe_structure.lua 导出 mainEnv.player.breakdown、
   mainEnv.player.output 标量表与玩家级 modDB 的 BASE、INC、MORE 结构化查询；
   make_damage_structure.py 蒸馏出 damage_structure.json 样例，口径已实测核对。
2. 结构推导本角色有关连词条清单，梯度表补点伤维度并重跑量化收益。
3. 词条文本映射层与部位缺口分析。
4. 词条反查与提升实测。
5. 报告页面接入新报告，旧报告保留对照。


## 十二、词条族驱动的枚举层（已实现）

目标形态：读技能标签 -> 映射词条族 -> 扫全游戏词缀 / 天赋 / 升华 / 珠宝 / 护符 ->
对比当前配置输出缺口表 -> PoB2 与市场作为验证环节。输出与生存两条线并列。

### 12.1 新增文件

| 文件 | 职责 |
|---|---|
| `poe2-kit/data/affix_families.json` | 词条族映射表（单一真源）：族定义、标签别名、标签到族的映射与权重、生存线清单、派生规则 |
| `poe2-kit/affix_families.py` | 映射层逻辑：技能标签读取、标签到族的映射、族到全游戏 stat 的匹配 |
| `poe2-kit/affix_index.py` | 全游戏来源索引：族的 stat 清单、国服存在性、槽位可行性、词缀文本归类、盲区族 |
| `poe2-kit/slot_gap.py` | 逐部位缺口表（输出线 + 生存线）与可读渲染 |
| `poe2-kit/gap_market.py` | 缺口表驱动的市场验证环节：搜索计划 -> 在售物品 -> 逐件换装实测 |
| `poe2-kit/build_affix_sources.py` | 重建版本绑定的数据源（技能标签 / 天赋节点 / 基底 / 词缀 weightKey） |
| `poe2-kit/dump_affix_sources.lua` | 引擎侧导出（宝石、辅助宝石、天赋节点、涂油可缩放性） |
| `poe2-kit/test_affix_families.py` | 映射层测试（70 项） |
| `poe2-kit/test_slot_gap.py` | 缺口表与候选筛选测试（49 项） |

### 12.2 修改文件

| 文件 | 改动 |
|---|---|
| `poe2-kit/build_role_candidates.py` | 候选池按词条族筛：暗金只在自带命中词条族时进候选；新增合成稀有候选（稀有底材与暗金平权） |
| `poe2-kit/marginal_scan.py` | `build_item_variants()` 增加 `families` 参数，作为进 PoB2 实测前的兜底筛选 |
| `poe2-kit/agent_api.py` | 新增 `get_slot_gap()` 工具并注册到 `capability_summary` 清单 |
| `poe2-kit/run_all_tests.py` | 新增 `affix` 测试层 |
| `README.md` | 已知限制第 3 条（天赋节点扫描未做）关闭 |

### 12.3 映射表放哪、怎么扩

映射表在 `poe2-kit/data/affix_families.json`，三段结构：

- `families`：每个词条族一条。`name_cn` 中文名、`line`（output / survival）、
  `match`（按英文原文匹配的正则列表）、`pob2`（computable / declared_not_modeled / unresolved）、
  可选 `note`（盲区族的依据说明）。
- `tags`：规范标签与它的 PoB2 别名（宝石 tags 的小写形态 + skillTypes 的大写形态）。
- `tag_map`：标签到词条族的映射，每条带权重（core / secondary / irrelevant）。

扩一个族、扩一条标签映射、给某个族加权重，都只改这个 json，不改代码。

### 12.4 标签从哪来

PoB2 自己的数据：

- 宝石标签与 gemType：`Data/Gems.lua`（引擎侧导出到 `data/skill_index.json`）。
- 技能类型（Attack / Melee / Physical / Area / DurationOverTime / CausesBurning 等）：
  `Data/Skills/*.lua` 的 `skillTypes`，按行解析（结构规整，恒在单行）。
- 派生标签（如暴击只从攻击派生）：`derive` 段，附 PoB2 源码依据。

### 12.5 槽位可行性怎么定

按 PoB2 自己的规则（`Classes/Item.lua:1991-2008` 的 `GetModSpawnWeight`）：
词缀的 `weightKey` 按顺序找，第一个命中基底 `tags` 的键说了算，权重大于 0 才算这个基底能出这条词缀。
数据来自 `Data/ModItem.lua` / `Data/ModJewel.lua` / `Data/ModCharm.lua`。

因此「近战增伤」在 1.0 是珠宝专属词缀，戒指出不了；缺口表按这个口径分部位列族。

### 12.6 天赋 / 升华 / 珠宝 / 护符怎么接入

全部来自 PoB2 的天赋树快照（`TreeData/<ver>/tree.lua`）：

- 天赋节点 5422 个（节点词缀是英文原文文本）。
- 升华节点 506 个（带 `ascendancyName` 的节点）。
- 珠宝插槽节点 66 个（`isJewelSocket`）。
- 护符词缀 51 条（`Data/ModCharm.lua`），珠宝词缀 398 条（`Data/ModJewel.lua`）。
- 涂油可缩放性 11620 条（`Data/ModScalability.lua` 的 `isScalable`）。

缺口表的天赋行额外给 `available_unallocated`：哪些未占用节点能补上当前缺的族（这是「缺口能填」的证据）。

### 12.7 缺口表输出格式

机读（`scan/slot_gap.json`）：

```
{
  "schema_version": "1.0",
  "ok": true,
  "target": {"skill": "...", "name": "...", "tags": [...], "raw_tags": [...]},
  "lines": {
    "output":   {"families": [...], "slots": [...]},
    "survival": {"families": [...], "slots": [...]}
  },
  "blind_spots": [...],
  "marketQueries": [...]
}
```

每个部位行：`kind`（equip / jewel / charm / flask / passive / ascendancy）、`slot`、`item`、`base`、
`covered`（当前已有的族）、`missing`（缺口，每条带 `pob2` 可算性与 `cn_available` 国服存在性）、
`available_unallocated`（天赋与升华行专有：未占用节点里的可填词缀）。

可读（`poe2-dev/SAMPLE-SLOT-GAP.md` 是当前角色的样例）：`slot_gap.render_text()` 渲染。

### 12.8 盲区怎么接

枚举遇到命中 `POB2-NOT-MODELED.md` 声明清单的词缀族时，进 `blind_spots` 单列，
走上界估算，不当 0 混进优化器噪声。
每条声明仍必须带 PoB2 源码文件 + 行号依据（防放水规则不变）。
当前单列的四个族：满血点燃、点燃免疫、击杀充能、镶嵌宝石。

### 12.9 市场降级为验证环节

市场不再是候选的主要来源。流程变成：

```
缺口表 -> 搜索计划（类目 + 中文词缀过滤）-> 在售物品 -> 逐件喂 PoB2 算 ΔDPS / ΔEHP
```

计划由 `gap_market.queries()` 从缺口表生成（当前角色 520 条，去重后 124 次实际搜索），
执行由 `gap_market.verify()` 走 `market_probe` / `market_candidates` / `measure_swap` 三个底层模块，
与 `market_swap.py` 的 CLI 同一条测量路径。


## 十三、部位天花板词条组合与辅助石枚举（已实现）

缺口表回答「这个部位缺哪条族」，但没回答「这个部位在词缀层面能堆到的上限长什么样」。
这一节把缺口表升级成天花板对照，并把辅助石选择改成「标签筛池 -> 枚举 -> PoB2 实测」。

### 13.1 伤害类型 -> 词条口径

映射表仍只有一个真源（`poe2-kit/data/affix_families.json`），扩族、扩标签映射、加权重都只改这个 json。

用技能标签确定伤害类型（物理/火焰/冰霜/闪电/混沌、攻击/法术、近战/投射、直接/持续），
每类伤害对应一组词缀口径：

| 伤害类型 | 词缀口径 |
|---|---|
| 物理攻击 | 武器点伤（物理）、%物理增伤、附加物理、物理转元素、攻速、暴击 |
| 火焰法术 | 法术点伤/法术等级、%火焰增伤、附加火焰、火焰穿透、施法速度、点燃 |
| 近战攻击 | 武器点伤、%物理/元素增伤、近战元素、攻速、范围 |
| 持续伤害 | 持续增伤/加速/持续时间/对应类型持续词条 |

族表里新增了 `line` 字段区分输出线与生存线，天花板组合按线分别计算。

### 13.2 部位天花板组合（poe2-kit/slot_ceiling.py）

算法（确定性规则，不调 LLM、不做数值推算）：

1. 从全游戏词缀索引（`data/passive_nodes.json` 的 `item_mods`）里筛出「该部位能出」
   且「命中目标技能词条族」的词缀。
   部位可行性用 PoB2 自己的规则（`Classes/Item.lua:1994-1999` 的 `GetModSpawnWeight`）：
   词缀的 `weightKey` 按顺序找，第一个命中基底 `tags` 的键说了算，权重大于 0 才算出。
2. 前缀池与后缀池分开；每族按 `level` 排档，T1 = 该族在该部位的数值上限档。
3. 互斥检查：同 `group` 的词缀不能同时取。
4. 组合：前缀取 <= 3 条核心族各自 T1，后缀取 <= 3 条核心族各自 T1；次要族作为备选档。
5. 天花板组合与当前装备**各喂一次 PoB2**，两者之差 = 离天花板多远。
   枚举阶段不逐条喂 PoB2：组合按族权重拼，PoB2 只验证天花板与当前值。

每个部位的输出（`slot_gap` 的 `ceilings` 段）：

- `ceiling`：天花板组合（核心族 x T1，含互斥说明）。
- `current`：当前装备逐族对照（`covered` 命中哪几族 / `tierGap` 档差几档 /
  `missing` 缺哪几条核心族 / `unrelated` 有没有无关词缀占位）。
- `marketAnchors`：该去市场找什么 —— 核心族清单 + 建议 T 档（中档优先，不是逐条词缀试）。

### 13.3 辅助石枚举（poe2-kit/support_enum.py）

不走机制推导：只按「标签筛池」+「PoB2 实测 ΔDPS」两条路。

1. 读技能标签（PoB2 的 `skillTypes`）-> 每个辅助石用 `requireSkillTypes` /
   `excludeSkillTypes` 判兼容（判据来自 `Data/Skills/sup_*.lua`）。
2. 按类别去重：PoB2 的辅助石类别是 `color`（1 力量 / 2 敏捷 / 3 智力），
   同类别不能同时插进一个技能组，所以每类别只留实测最好的那颗。
3. 逐槽枚举：每个候选做一次 `support_swap` 变体（替换该槽现有辅助），
   喂 PoB2 重算，读 ΔDPS。
4. 条件型辅助石（`statMap` 里带 `var = "..."` 的）：条件由 PoB2 的配置项注入
   （默认关），所以按 `CONDITION_CONFIGS` 表补配置再算，避免低估。

输出：每个槽位推荐 ΔDPS 最高的那颗 + 备选排序。
辅助石乘区先于装备天花板固定，避免装备天花板建在未优化的辅助组合上。

### 13.4 市场定位调整

市场的输入从「缺口」换成「天花板对照输出的族清单 + 建议 T 档」。
真执行链路保留（trade2 搜索、取物、逐件喂 PoB2、ΔDPS/ΔEHP），只是搜索依据变了：

- 旧：缺口表逐族缺口 -> 搜货
- 新：天花板对照（该部位该有哪些族、现在缺哪几条、建议几档）-> 搜性价比货 -> PoB2 确认单件值不值这个价

### 13.5 数据源扩展

`build_affix_sources.py` 的 `parse_item_mods` 现在多解析三个字段：

| 字段 | 含义 | 用途 |
|---|---|---|
| `type` | Prefix / Suffix | 前缀池与后缀池分开 |
| `level` | 数值档位 | T 等排序，T1 = 该族在该部位的数值上限 |
| `group` | 互斥组 | 同组不能同时取 |

另新增 `parse_support_gems`：解析 `Data/Skills/sup_*.lua` 的辅助石详情
（`color` 类别、`requireSkillTypes` / `excludeSkillTypes` 兼容判据、`isLineage`、
`statMap` 里引用的条件名）。

注意：PoB2 的 `Data/Balance/UncutGems.dat` 不在本 checkout 里，所以「Uncut tiers」
拿不到；辅助石的档位用 Gems.lua 的 `Tier` 字段（0-5）与名字的 I/II/III 后缀表达。

### 13.6 辅助石枚举的三个实测坑

这三条都是踩出来并修掉的，记录在此避免后来者重踩：

1. **属性需求不满足的辅助石会被 PoB2 整颗跳过。**
   表现是「换上去没反应」：换掉 Close Combat II 后 DPS 掉到 19758.8，
   而换成任何一颗属性不够的辅助石，DPS 还是 19758.8（与「只删」完全相同）。
   所以候选池必须先按 `reqStr` / `reqDex` / `reqInt` 过滤。
   当前角色力量 170 / 敏捷 75 / 智力 136，组 8 的候选从 299 颗降到 199 颗
   （Rapid Attacks I 需要 100 敏捷，装不了）。
2. **对比基准必须是该辅助所在技能组的 DPS，不是主输出的。**
   辅助石影响的是它自己那一组；用主输出作基准，除主输出组外的槽位一律 ΔDPS = 0。
3. **类别（color）在引擎里是乘区，不是互斥。**
   `Modules/CalcSetup.lua:2723-2725` 的 `RedSupportGems` / `GreenSupportGems` / `BlueSupportGems`
   是**计数乘区**，同类别多插会叠乘区。
   本模块的「同类别只保留一颗候选」是**枚举侧的收敛口径**，不是引擎的限制。

另有一条边界：**没有 DPS 基准的组**（召唤 / 光环 / 辅助类技能）不参与 ΔDPS 排序，
因为 PoB2 不算这些技能的 DPS。

### 13.7 Uncut 辅助石

PoB2 的 `Data/Balance/UncutGems.dat` 与 `UncutGemTiers.dat` 不在本 checkout 里，
所以「Uncut tiers 1-5」拿不到数据。
辅助石的档位改用 `Data/Gems.lua` 的 `Tier` 字段（0-5）
与名字的 I / II / III 后缀表达；Lineage 用 `tags.lineage` 与 `isLineage` 标记。

### 13.8 辅助石候选池：四层筛选（靠标签定候选，不靠逐颗实测）

候选池是筛出来的，不是搜出来的。四层筛选，每层都来自 PoB2 自己的数据：

| 层 | 判据 | 数据来源 | 效果 |
|---|---|---|---|
| 1 | `requireSkillTypes` 至少命中一个，`excludeSkillTypes` 一个都不命中 | `Data/Skills/sup_*.lua` | PoB2 插辅助石的硬门槛 |
| 2 | 属性需求满足（`reqStr` / `reqDex` / `reqInt`） | `Data/Gems.lua` | 不足则 PoB2 整颗跳过 |
| 3 | 标签相关：辅助石的 `tags` 与该组技能的 `types` 有交集 | 两边同一套命名（Attack / Melee / Physical / Strike / Fire） | 只留对这技能有意义的 |
| 4 | 影响输出：statMap 里有输出类 mod，或 constantStats 的 stat 名含输出关键词 | `Data/Skills/sup_*.lua` 的 statMap / constantStats | 只留改伤害的 |

第 3 层的关键：辅助石是加给**该组自己的技能**的，所以每个槽位要用自己那组的标签，
不是主输出技能的标签。例：组 12 Sandblast 的标签是 {Area, AttackInPlace, Hit, Physical, Spell}，
没有 Melee，所以 Behead I（attack + melee + strike）被正确排除。

第 3 层还有个例外：辅助石没有细粒度 tags 时（只有 support / lineage），它是通用型，保留。
例：Ambrosia I 的 tags 是空的（它只改魔力与回蓝），但它在组 12 上实测 ΔDPS +461.7。

四层筛完：全池 657 颗 -> 114 颗，组 8（Eviscerate）298 -> 77 颗。

### 13.9 排序也由标签决定

实测是**验证**环节，不是搜索环节（与天花板的处理一致）。排序键：

1. 标签匹配度降序（辅助石的 tags 与技能标签交集越大越贴合）
2. 输出类 mod 个数降序
3. 同族等级降序（名字的 I / II / III / IV / V）
4. 名称（保证顺序稳定）

实测只跑这个排序的前 N 颗（`--limit-per-slot`，默认 8），用来确认排序对不对。
`--limit-per-slot 0` 表示全测（组 8 的 77 颗约 32 分钟，全部槽位约 5 小时）。
# -*- coding: utf-8 -*-

### 13.10 加权排序：按当前技能组的伤害构成

上一版的排序是静态启发式（标签匹配度 -> 输出 mod 数 -> 等级 -> 名称），
与当前角色的乘区无关。现在排序按当前技能组的伤害构成加权。

排序分 = Σ(乘区基础权重 × 元素权重 × ModFlag 适用性)

三个数据来源（全部是 PoB2 / 国服原始数据）：

| 数据 | 来源 | 怎么取 |
|---|---|---|
| 乘区归类 | statMap 的 mod 声明 | mod 类型（Damage / PhysicalDamage / Speed / CritChance / AilmentMagnitude ...）+ 乘区种类（MORE / INC / ADD）+ ModFlag（第 4 参数） |
| 元素权重 | 该组 activeSkill.skillTypes + 当前装备的转伤词缀 | skillTypes 里的元素标签；转伤比例从词缀原文读（例 "Gain 10% of Physical Damage as Extra Fire Damage" -> 物理 0.9 / 火焰 0.1） |
| ModFlag 适用性 | mod 的第 4 参数 | Melee / Attack / Hit / Spell 是否在该组 skillTypes 里，命中 1.0 不命中 0.1 |

乘区基础权重：more 伤害 1.0、added 点伤 0.85、暴击 0.8、转换 0.7、攻速 0.6、
范围 0.5、异常 0.45、增伤 INC 0.6、其余 0.15。

压缩效果：组 8 的 72 颗候选 -> 加权排序后取分数 >= 最高分 × 0.5 -> 10 颗。

### 13.11 增量计算：只重算受影响的那一组

实测不再走「改 char_data -> run_build -> scan_all_dps」，改走
pob2_server.lua 的 setsupport 快路径（源码注释写明「比 BuildOutput 快 89 倍」）
加只扫指定组的 scanGroups。

单颗成本从「全量 DPS」降到「一个乘数」：

| 路径 | 单颗耗时 | 组 8 全测 77 颗 |
|---|---|---|
| 增量 | 0.032 秒 | 2.4 秒 |
| 全量 | 17.1 秒 | 21.9 分钟 |

538 倍，两边数值完全一致（同一颗辅助石的 DPS 相同）。

pob2_server.lua 新增了 setconfig 命令（条件型辅助石要用），
pob2_daemon.py 新增了 set_config 方法。

### 13.12 条件型辅助石：打开配置再算

条件型不是降权，而是打开对应的 PoB2 配置项再算。

条件名到配置项的映射从 Modules/ConfigOptions.lua 解析出来（123 条），
不用手工维护：配置项的形态是 { var = "momentumDamage", type = "check", ... }，
它的 apply 里注入 modList:NewMod("Condition:Moved2m", ...)，
所以「条件名 -> 配置项」可以解析。

已知三类条件：

| 条件 | 配置项 | 效果 |
|---|---|---|
| Condition:Moved2m（Momentum 移动后增伤） | momentumDamage | 可开 |
| Condition:EnemyHigherLifePercent（Clash 对高血量目标） | clashCondition | 可开 |
| Condition:LowLife（Execute 低血量） | conditionLowLife | 可开 |
| ActorCondition:Bleeding（Bloodlust 对流血敌人） | 无 | 状态类条件，需特定战斗场景 |
| Multiplier:SecondsSinceInevitableCrit | 无 | 状态类条件 |

状态类条件在静态计算里无法成立，输出标「无法打开」并说明原因，
而不是算成 0 再降权。

一个坑：PoB2 的配置是全局的，所以每颗测量前要先关掉上一颗开过的，
否则条件会污染测量。

### 13.13 同族最高等级预筛（可选，默认开）

按 gemFamily 只留最高等级（等级取名字末尾的罗马数字 I / II / III / IV / V）。
开关 --gem-family-max（默认开）/ --no-gem-family-max（关闭，保留同族横向对比）。

顺序：先同族预筛，再分数阈值，这样阈值落在 10-15 颗。

### 13.14 组号映射的一处修正

PoB2 的组号与 char_data 的 skills 下标不同：PoB2 导入时会跳过它不认识的技能
（本角色 skills[3] Raise Shield 被跳过），所以 skills[1] Summon Squire 是 PoB2 组 2。

上一版用 skills 下标当组号，导致六个组错位（它们的「无 DPS 基准」其实是查错了组）。
现在按「主技能名 + 辅助序列」的签名在 pob2_output.json 的 socketGroupsDetail 里匹配。

### 13.15 部位天花板词条组合：通用框架

这套东西是**通用框架**：入口只有技能 ID / 名称（中文名与技能 ID 都可解析），
映射表、词缀索引、天花板算法、输出结构里**不允许出现技能名硬编码**。

管线（任何技能都走同一条）：

标签集 -> 伤害类型口径 -> 词条族 -> 部位候选池 -> T 等排序 -> 互斥检查 -> 核心族 x T1 组合 -> PoB2 验证

#### 伤害类型口径

`affix_families.json` 的 `damage_profiles` 段（16 个口径）：

| 口径 | 要求标签 | 前缀族 | 后缀族 |
|---|---|---|---|
| 物理攻击 | physical + attack | 附加物理、物理增伤、物理转元素 | 攻击速度、暴击率、暴击伤害 |
| 火焰法术 | fire + spell | 附加火焰、火焰增伤 | 施法速度、暴击率、暴击伤害、火焰穿透、点燃强度 |
| 冰霜法术 | cold + spell | 附加冰霜、冰霜增伤 | 施法速度、暴击率、暴击伤害、冰霜穿透 |
| 近战攻击 | melee + attack | 附加物理、近战元素、物理转元素 | 攻速、范围、暴击率、暴击伤害 |
| 持续伤害 | dot + duration + sustained | 持续伤害增伤 | 持续伤害速度、技能持续时间 |

口径的标签是**全部命中**（不是任一命中）：一个「火焰法术」必须同时是 fire 与 spell。
族按前缀/后缀分组的依据在 `affix_kind` 段（扩族 / 扩标签映射 / 加权重只改 json）。

#### 部位候选池与 T 等

对每个部位，从全游戏词缀索引里筛出「该部位能出 + 命中目标技能词条族」的词缀：

- 部位可行性用 PoB2 自己的 `GetModSpawnWeight` 规则（weightKey 首个命中键说了算、权重大于 0 才算出）
- 每条带：前缀/后缀、T 等、权重、覆盖率（可出基底比例，代理稀有度）、互斥组、PoB2 可算性
- 前缀池与后缀池分开；每族按 level 降序，T1 = 该族在该部位的数值上限
- 覆盖率低于 5% 的 T1 标为稀有权重（理论天花板但市场上极稀有，对应低一档性价比）
- 互斥检查：同 group 的词缀不能同时取

#### 对照输出

每个部位输出：

- 天花板组合：前缀 <= 3 条核心族各自 T1 + 后缀 <= 3 条核心族各自 T1
- 当前装备逐族对照：命中哪几族（当前 T 编号 -> 天花板 T 编号）、缺哪几条核心族、
  有没有无关词缀占位、档差几档
- 离天花板的理论 DPS 上界（天花板组合喂一次 PoB2，当前值喂一次，差值即上界）
- 市场锚：核心族清单 + 建议 T 档（取中档，不是逐条词缀试）

枚举阶段不逐条喂 PoB2：组合按族权重拼，PoB2 只验证天花板与当前值。

#### 通用性验证

- 回归测试 `test_slot_ceiling.py` 的 K21 / K22：
  grep 代码文件确认没有技能名硬编码
  两个不同伤害类型的技能（物理近战 与 冰霜法术投射）跑同一条管线，输出结构一致
- 输出一份对照样例（当前角色）与一份第二技能样例。

### 13.16 端到端命令：一句话出结论清单

`poe2-kit/pob2.py improve --skill "<技能名或技能 ID>"` 一条命令输出结论清单：

- 该技能按标签该吃的词条族（伤害口径 -> 前缀族 / 后缀族分组）
- 每个部位的当前状态 vs 天花板（命中哪几族、T 等档差、缺哪几条核心族、无关词缀占位）
- 按「离天花板 ΔDPS 上界」排序的建议清单
- 生存线并列（抗性 / 生命 / 回复缺口 + 建议）
- 市场搜索锚（族清单 + 建议 T 档）
- PoB2 调用次数与总耗时

输出两套：机读 json（`--out-json`）与可读 md（`--out-md`）。

目标未定位走澄清（退出码 0，不猜 BD）；显式给了但定位不到**不回退**到
结构层主输出（只有**没给**技能时才用主输出，那不是猜意图）。

#### 换装语义 vs 补词条语义

建议清单里每条标明两种语义之一：

| 语义 | 做什么 | 预期 ΔDPS | 隐性损失 |
|---|---|---|---|
| add | 在现有基底上补一条目标族的词缀 | 实测 | 无（保留现役词缀） |
| replace | 整件换成带目标族的天花板组合 | 天花板实测差值 | 会丢掉现役装备的其它词缀，包括基底隐含 |

隐性损失会显式提示，例：Unset Ring 的隐含是「多一个技能槽」，
整件换掉等于把这个槽也换没了。

### 13.17 市场闭环：跑通一次「锚 -> 搜 -> 买到 -> 实测为正」

天花板锚 -> 国服 trade2 搜索 -> 取回在售物品 -> 逐件喂 PoB2，有一条实测为正：
Ring 1 的暴击率，在售物品「恶魔 灵指」，ΔDPS **+46.9**。

为负的那些不是链路问题，是**换装语义**的必然结果：天花板说「缺这条族」，
市场搜回的是**整件装备**，整件换上去现役词缀（含隐含）就全没了。
同一条族整件换是负的，而**在现有基底上补这一条**是正的。

市场搜索计划有上千条（天花板口径每部位每族都有），每条是一次网络往返，
所以加了 `--max-queries`（默认 0 = 全搜）。

### 13.18 元素法术口径

PoB2 的元素法术（火球术这类）**确实带** fire / cold / lightning 标签
（实测 FireballPlayer 的 skillTypes 含 Fire），所以元素口径基本走原生标签。

兜底规则仍然加了：当技能没有原生元素标签时，从技能名推断（Fire / Flame / Ember / ...），
推断出来的口径标 `tagSource = inferred`（非 PoB2 原生标签），输出里可见。

### 13.19 PoB2 未导入的部位

逐部位查了 PoB2 实际导入了哪些槽（拿 PoB2 的物品 title 里的基底名比对 char_data 的 baseType）。

当前角色只有 **Offhand** 没导进去：char_data 的 name 是 "Chernobog's Pillar"，
与基底 Blacksteel Tower Shield 完全无关，而 PoB2 按 name 匹配基底，所以这个部位进不去。

这是**国服数据的 name 字段与 baseType 不一致**导致的，不是 PoB2 的数据缺口
（Blacksteel Tower Shield 在 PoB2 的基底表里是有的，type=Shield）。
输出里对这类部位显式标注「PoB2 未导入，天花板与对照不可用」。

### 13.20 成本记录

| 操作 | PoB2 调用 | 耗时 | 路径 |
|---|---|---|---|
| 部位天花板验证（29 个部位） | 30 次 | 571 秒 | 全量（改 char_data -> run_build -> scan_all_dps） |
| add 语义实测（每部位 1 条） | 29 次 | 约 580 秒 | 全量 |
| 辅助石替换 | 每颗 1 次 | 0.03 秒 | 增量（daemon setsupport + 只扫该组） |

增量路径目前只覆盖**辅助石替换**。装备与天赋变更要重导天赋与珠宝，
PoB2 没有对应的虚拟替换路径（pob2_server.lua 只实现了 setsupport），
所以装备天花板与 add 实测仍走全量。

### 13.21 部位最优词条组合

上一轮的建议是「补哪条族」，但词缀位有限（3 前缀 + 3 后缀），补一条就挤掉一条。
真实换装是「用 A+B+C 换 D+E+F」，所以要按组合比。

新增模块 poe2-kit/slot_combo.py：

| 步骤 | 做法 |
|---|---|
| 候选池 | 该部位可出 + 命中目标技能词条族的全部词缀（复用 slot_ceiling.slot_pool） |
| 前后缀分开预筛 | 每池压到 8-10 条，同族只留评分最高的一条 |
| 组合枚举 | 前缀 <= 3 + 后缀 <= 3，同互斥组不同时取，0 条也是合法组合 |
| 组合评分 | 族权重 × 元素权重 × T 等系数 × 覆盖率系数 |
| 两档输出 | 理论天花板（T1 × 核心族）+ 性价比（中档 T、覆盖率较高） |

单条词缀评分：族权重 × 元素权重 × T 等系数 × 覆盖率系数。

- 族权重：core 1.0，secondary 0.5
- 元素权重：按当前技能的伤害构成（物理 0.9 / 火焰 0.1 这类比例来自 support_weight.damage_profile）
- T 等系数：T1 1.0、T2 0.82、T3 0.68、更低衰减
- 覆盖率系数：覆盖率低于 5% 的 T1 打三折（理论天花板但市场上极稀有）

族到元素的映射放在 data/affix_families.json 的 family_element 段（56 族全覆盖），不用硬编码。

组合枚举不逐组合喂 PoB2：前缀组合与后缀组合分别打分排序，再交叉取候选
（这就是「前缀组合分 + 后缀组合分分别缓存」的增量思路，组合数不会爆炸：
前缀池 10 条 -> 176 个组合）。

### 13.22 当前装备逐条对照

slot_combo.split_current 把当前装备的词缀逐条分类：

| 分类 | 判据 |
|---|---|
| 该留 | 命中目标技能词条族 |
| 可换 | 命中了某个族，但不在最优组合里 |
| 废词缀 | 完全不命中目标族（占着词缀位） |
| 基底隐含 | implicitMods（整件换会丢） |

实际效果：当前角色的 Amulet 6 条词缀里 5 条是废词缀（护甲 / 闪避 / 能量护盾 /
等级 / 属性 / 元素增伤），只有「+7 to all Attributes」该留；Belt 上「Gain 10% of
Physical Damage as Extra Fire Damage」（该技能的转伤）被正确判为该留。

隐性损失提示沿用上一轮的机制（Unset Ring 的技能槽、Plate Belt 的护甲与 2 个 charm 槽）。

### 13.23 市场锚升级为组合级，计划收窄

市场搜索锚从「单族」升级为「组合的核心族清单」：每个部位给最优组合里每条词缀的
族、T 等、覆盖率、稀有度。

计划收窄：按天花板 DPS 上界取前 1/3 的部位，只保留这些部位的核心族。

| | 计划条数 |
|---|---|
| 上一轮（单族、limit_per_family=2） | 1656 |
| 组合级收窄后 | 14 |

### 13.24 组合级成本记录

| 操作 | PoB2 调用 | 耗时 | 路径 |
|---|---|---|---|
| 组合枚举（全部部位，纯静态） | 0 | 8 秒 | 不喂 PoB2 |
| 组合实测（5 个部位 × 3 个组合） | 15 次 | 约 290 秒 | 全量 |
| 天花板验证（29 个部位） | 30 次 | 571 秒 | 全量 |
| 单条 add 实测（29 条） | 29 次 | 约 580 秒 | 全量 |

组合枚举本身是纯计算（8 秒覆盖 13 个部位），PoB2 只喂 top 组合。
相对上一轮单条 add 实测，组合级多出的成本是「top 组合的实测次数 × 单次全量耗时」。

support_weight.damage_profile 加了 skill_ref 参数：组合评分要用目标技能的
伤害构成（词条族就是按它算的），不是部位对应的技能组。

### 13.25 生存向实测模块

生存侧缺口表只能挑出「缺某族」的部位，所以能测的部位很少（上一次只有 4 个部位）。

新增模块 poe2-kit/measure_survival.py：反过来做，对每个装备部位补一条生存词缀
（生命 / 三抗），直接测生存评分的增量。增量由 PoB2 实测给出，不做推算。

这个模块证明了一件事：生存增益的量级比 DPS 小两个数量级（生命 +15、抗性 +500~800，
而 DPS 词缀是几百到几千），所以生存线的优先级判断不能只看增量绝对值。

