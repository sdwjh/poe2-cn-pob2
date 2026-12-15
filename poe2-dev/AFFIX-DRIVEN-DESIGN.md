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
