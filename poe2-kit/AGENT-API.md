# AGENT-API.md —— Agent 工具入口（agent_api.py）I/O 契约

> Agent 使用入口的快速说明见仓库根目录 `skills/poe2-cn/SKILL.md`，详细 I/O 契约见本文。

单一入口 `poe2/agent_api.py`，五个工具全部**只读**、**无 LLM**、**不新增数据读取路径**：
管线产物（pob2_output.json / all_skill_dps.json）只经 `pob2_bridge.Bridge` 读取；
结构层/扫描层产物（build_structure.json / records_full.jsonl / pareto.json）按现有约定读取。
静态核查（test_agent_api T6）：agent_api.py 源码不含上述两个管线产物文件名字面。

role / archetype / 主输出口径**全部来自结构层**（build_structure.py），工具层不参与判定。

---

## 1. analyze_character(char_data_path, out_dir=None, reuse=False)

完整链：`run_build.py`（转换，两次独立进程）→ `scan_all_dps.py`（全组 DPS 行）→
`verify_all.py`（G1~G4 闸门，产出 data/verify_all.json 后复制到 out_dir）→
`Bridge(out_dir).check_gates()`（闸门/strict 红即拒绝）→ `build_structure.py --data-dir out_dir`。

| 输入 | 说明 |
|---|---|
| char_data_path | char_data.json 路径（reuse=True 时可为 None） |
| out_dir | 产物目录；省略则临时目录 |
| reuse | True=目录已有四产物时跳过管线（闸门红测试 / 复用 data/） |

| 成功返回 | 说明 |
|---|---|
| `{ok:true, structure, gates, main_dps, panels:{ws1,ws2}, deviations, data_dir}` | structure=结构层完整 JSON |

| 拒绝返回 | 说明 |
|---|---|
| `{ok:false, refused:true, reason}` | 闸门红 / strict 失败 / 管线步骤失败；**不产出结构、不继续** |

## 2. get_structure_summary(structure_path=None)

读 build_structure.json（默认 poe2/build_structure.json），返回人可读摘要：
`{ok, main_output:{group,weapon_set,skill,dps_quadruple,dps,rule,confidence}, role_distribution,
group_count, archetype, archetype_rule, mechanic_dependencies, unresolved}`。
`main_output.dps` 透出结构层 `main_damage_skill.dps`（契约修订 2026-11-29：Q1 只调本工具即可拿到 DPS 数值，
不必再跑 analyze_character）。不重新判定任何 role/archetype。缺产物 → `{ok:false, reason}`。

schema 1.1 摘要新增（契约修订 2026-11-29）：
- `weapon_set_role`：每套武器组 `{role, confidence, evidence_summary(判定依据一句话)}`。
  role 枚举 core_damage / secondary_damage / support（规则见 BRIDGE.md 结构提取层章节）。
- `support_to_main_counts`：辅助组服务主输出的三桶计数 `{bound_both, bound_core_ws, bound_support_ws}`。
- 完整 `skill_group_bindings`（19 组 × 绑定武器组/allocMode 节点/倾向）不放进摘要（太长），
  保留在 build_structure.json 里供 Agent 按需读取。

schema 1.2 摘要新增（契约修订 2026-11-29）：
- `cross_weapon_set_links`：`{count, mechanisms[], note}`——跨武器组专属联动条数与每条 mechanism
  （empower/trigger/buff_reservation）；空时 note 显式说明"无跨组专属联动"。
- `pob2_boundaries_counts`：PoB2 计算边界分类计数 `{true, false, partial, unresolved}`。
- 完整边界列表用新工具 `get_pob2_boundaries()` 读取（见下）。

## 2b. get_pob2_boundaries(structure_path=None)

返回 `{ok, entries[], counts, note}`：PoB2 对每个联动/辅助组效果的计算边界。
- `entries[]` 每条 `{group_id, active_skill, role, mechanism, computed, confidence, reason}`；
- `computed` 枚举 true / false / partial（+ null=无法确定，confidence=low，不猜）：
  - true：常驻光环/捷/both 常驻 Buff——PoB2 纳入主输出计算环境；
  - false：跨武器组增益——PoB2 不计入（PoB2 issue #510 + Calcs.lua:314-326，见 BRIDGE.md）；
  - partial：触发型——触发伤害计入、触发源增益不计入主输出环境。
- 这是给 Agent 的关键信号：告诉用户"PoB2 算出的主输出数字里缺了哪部分"。
- 旧 schema（<1.2）产物 → `{ok:false, reason}`，不猜。

## 3. get_improvement_candidates(scan_dir=None)

读 `<scan_dir>/records_full.jsonl`（默认 poe2/data/scan），按
`effectKind -> affectedRole -> [记录]` 三层分组。每条记录带归因字段
（affectedRole/affectedGroupId/affectedWeaponSet/effectKind/attributionSource/confidence）。

| 情况 | 返回 |
|---|---|
| 有记录 | `{ok:true, scanned:true, count, groups}` |
| 缺产物 | `{ok:true, scanned:false, note:"未扫描（records_full.jsonl 缺失）", groups:{}}` —— 降级，不视为失败 |

## 4. get_pareto(scan_dir=None)

读 `<scan_dir>/pareto.json`，返回 `{ok, scanned, combos:{baseline,combo_surv,combo_dps}}`；
`baseline` 含 `ws1Survival/ws2Survival`（契约修订 2026-11-29：扫描层 survival_score 对基线面板一次算出透出，
Q2 生存基线直读，不必现算）；
每个组合的 `contributions[]` 带归因（id/original/replacement/affectedRole/affectedGroupId/
affectedWeaponSet/effectKind/affectedDeltaDps/attributionSource/confidence）。缺产物 → scanned:false + "未扫描"。

## 4b. get_skill_dps_rows(structure_path=None)

**当前角色各技能组的 DPS 行**（组 × 武器组），供报告展示“这个角色现在各组多少 DPS”，
也用于把“DPS=0 的组”（PoB2 未给出该组伤害，如机制未识别的技能组）显式说明。

返回 `{ok, rows:[{group, skill, weapon_set, dps, avg_hit, crit}], count, note}`，按该组最高 DPS 行排序。

- 数据源：桥接层 `get_dps_rows()`（读 `all_skill_dps.json`），**不新增读取路径**。
- 闸门/strict 不通过 → `{ok:false, reason}`（与其它工具一致）。
- 注意：`all_skill_dps.json` 由 `scan_all_dps.py` 写全组行；只跑 `run_build.py` 时它是**单行**
  （变体口径），此时 rows 很少 —— 报告里会据此提示“先跑 scan_all_dps.py”。

## 4c. get_output_source_contributions(structure_path=None, reuse=False)

**输出源贡献度（技能组消融法）**：逐个移除非主输出组，比较**主输出技能**的 DPS 变化 ——
掉得多说明该组对输出有贡献（哪怕它自己 DPS=0），完全不掉说明它对 PoB2 的输出没有影响。

返回 `{ok, main_output:{group,skill,weapon_set,dps}, items:[…], counts}`。

- 对比按**技能名**而不是组号：消融后 PoB2 的组号会重排（移除一组 → 后面各组号前移）。
- 每个变体都要跑 PoB2（run_build + scan_all_dps），比普通扫描慢。
- 变体产物归属校验：复用旧产物前核对角色身份（变体目录名不含角色标识，换角色后旧产物仍在）。

## 4d. solve_attribute(target_field, scan_dir=None, data_dir=None)

**属性收益求解**：在候选变体里找"最能提高某属性"的单件与两件组合，并列出代价。

返回 `{ok, target:{field,label}, single_best:[…], combos:[…], assumptions, note}`；`target_field` ∈
spirit / mana / life / energyShield / evasion / armour。

- 复用扫描层已算好的变体产物（不重跑 PoB2、不依赖目标词）。
- 组合**只列候选、不估收益** —— 两个变体同时改 DPS 不可简单相加，估算就是编造。
- 这是**属性收益**求解，不是「预算分配」求解（后者需要升华/精魂槽规则）。
- 属性上限见 `poe2-dev/POE2-RULES.md`（本项目不写死上限常量，故不做超限判定）。

## 4e. verify_combination(variant_ids, scan_dir=None, data_dir=None)

**精确验证一个组合**（真正跑 PoB2）：单件效果不可简单相加（两件都改 DPS 时尤其如此），
所以组合必须实跑。返回 `{ok, combination_id, items, exact_dps_delta, base_dps, after_dps, panel_delta}`。

- 每个组合要跑一次 PoB2（run_build + scan_all_dps），所以**配合剪枝只验前几个**。
- 同槽位变体（同部位两件装备 / 同一颗珠宝）会被拒绝 —— 同时应用没有意义（后者覆盖前者）。
- 组合候选的生成已排除同槽位冲突，并按单件收益剪枝（只取前 pool_size 个进组合池）。

## 5. explain_deviation(key, **kwargs)

四条已知偏差（life / fire_resist / dex / evasion）：返回
`{ok:true, key, deviation, cause, attribution, conclusion:"归属 PoB2，不追、勿修（无修正入口）"}`。

- **不接受任何修正参数**：传 kwargs → `ValueError("explain_deviation 不接受修正参数…")`。
- 非已知键 → `{ok:false, reason:"非已知偏差…"（附已知键）}`。
- 数据源：`Bridge(data).get_known_deviations()`（桥接层，不新增读取路径）。

## 6. resolve_goal(goal_text, structure_path=None)

**用户目标定位（词典+关键词表映射，不调 LLM）**。用户是 BD 的权威，工具只负责把用户
明确说出的目标精确对应到 PoB2 可计算的对象；未命中就澄清，**不猜**。

- 输入：自由中文目标句（如"提升<技能名>伤害"、"让角色更硬"、"降低魔力消耗"）。
- 词典来源：`poe2/data/lexicon.json` 的 `gem_skill` 域（CN↔EN 技能名双向匹配），
  对照 `build_structure.json` 的 19 个 `skill_groups[].active_skill` 与 `supports[]`。
- **英文名按词边界匹配**（首尾字母前后不能是字母）："<技能名>X" 不命中 <技能名>、"<另一个名字>" 不命中
  Spark；正常写法（含空格的多词名）照常命中。中文按词典 CN 全名匹配。
- 输出：`{ok, kind, target, candidates, confidence, needs_clarification, question, unresolved_reason}`。
- `kind` 枚举：
  - `skill_dps` → target = `{socket_group_id, active_skill, bound_weapon_set}`（唯一命中，high）；
  - `panel_stat` → target = `{stat_key, panel_field}`（唯一命中，high，附 ws1/ws2 当前值）；
  - `unsupported_by_pob2` → 跨武器组联动增益（"ws1 供能/加强 ws2"类措辞命中），
    附 issue #510 边界说明："算不了，不假装能算"。
- 多命中（如"战矛飞掷"= 组 3/组 4）→ `ok:true, confidence:"low", needs_clarification:true`
  + candidates（带当前 DPS），**由用户选，工具不自动挑**。
- 未命中 → `ok:false` + 澄清 question（列出当前 19 组技能名供用户指认）。

### 面板关键词表（PANEL_KEYWORDS，与代码一致）

| 关键词 | 映射 panel_field |
|---|---|
| 更硬/硬/生存/肉/抗打/站得住/存活 | life, armour, evasion, energyShield, fireResist, coldResist, lightningResist, chaosResist（多候选→澄清） |
| 抗性/抗 | fireResist, coldResist, lightningResist, chaosResist（多候选） |
| 魔力/蓝量/法力 | mana |
| 精魂/精神 | spirit |
| 生命/血量/血条 | life |
| 护甲/甲值 | armour |
| 闪避 | evasion |
| 护盾/盾值/能量护盾 | energyShield |

## 7. scan_for_goal(goal_text, scan_dims=None, top_n=10, reuse=False, structure_path=None)

**定向扫描：按用户目标的变化排序，不以全局主输出组排序**。

- 先 `resolve_goal`；未定位/多候选 → 直接透传澄清结果（不扫描、不猜）。
- 复用 marginal_scan 的变体构造（辅助宝石替换/装备单件替换/珠宝单颗替换等，
  `scan_dims` 可选维度过滤）；扫描目标 = 用户目标组/目标面板字段，**组号不硬编码**
  （结构组号变换后目标跟着变，产物行缺失 → target_delta:null + low，不猜）。
- 每条记录：`{variant_id, original, replacement, target, target_delta, panel_side_effects,
  known_deviation_fields, confidence, pob2_boundary_note}`；按 target_delta 降序取 Top N。
- **已知偏差字段标注（只在本目标模式输出时加，不改 marginal_scan.panel_delta 语义）**：
  `panel_side_effects` 里 life / fireResist / dex 的条目从纯数值改为
  `{value: <差值>, known_deviation: true, note: "含 PoB2 已知偏差（不追、勿修）"}`，
  并在记录顶层给出 `known_deviation_fields: ["dex", ...]`；报告里另起一行
  "注：dex/life/fireResist 的差值含 PoB2 已知偏差，仅供参考，不代表真实变化"。
  这三个字段的差值含 PoB2 已知偏差，归属 PoB2、不追、勿修。
- `reuse:true` 直接读 `data/scan/` 已有产物；否则走完整变体管线（PoB2 数值只来自 PoB2）。
- 目标组绑定单一武器组时附 PoB2 边界注记（Calcs.lua crossSetSkill / issue #510）。

## 4f. 市场数据（market_cn.py / market_probe.py / trade_bridge.py）

```
python poe2-kit/market_cn.py --refresh                    # 官方 trade2 数据（匿名）-> data/market_cn/*.json
python poe2-kit/verify_market.py                         # G9 闸门（词典权威性 + 边界）
python poe2-kit/clean_dict_pollution.py [--apply]        # 词典污染扫描（双判才剔）
python poe2-kit/trade_bridge.py --port 8731              # 本地桥（持会话 + 60s 限流闸门）
python poe2-kit/market_probe.py --matrix --fetch         # 搜在售物品（经桥，工具零凭证）
```

★ 边界：

- 官方**数据**端点（items / stats / static / leagues）**匿名可用** -> 已进生产（G9 闸门用它做词典权威校验）
- 官方 **search / fetch** 需要登录会话：会话由**本地桥**持有（内存 + %LOCALAPPDATA% 持久化，**不进仓库**）；
  工具只经桥发请求，**从不接触凭证**；桥串行化 + 最小间隔（默认 60 秒）-> 不触发 GGG 限流
- search 目前**所有组合都返回 total=0**（会话有效、query 被接受，但无在售数据）-> 已记录为边界；
  定位需要一次浏览器抓包对比（见 poe2-dev/MARKET-CN.md）
- 市场数据只做**候选来源**与**词典校验**，**不参与任何数值计算**（数值一律由 PoB2 算）
- **1 代 / 2 代严格隔离**：只用 `/api/trade2/`（realm=poe2）；G9 的 M0 闸门负责兜底


## 9. 工具使用记录（mark_tool_used / capability_summary）

工具使用时间表记录「哪个工具最近用过」，供 Agent 判断该先调哪个工具。

| 工具 | 说明 |
|---|---|
| `mark_tool_used(tool_name)` | 标记刚用过某个工具（只认 capability_summary 清单里的工具）；落盘到工具使用表 |
| `capability_summary()` | 能力清单；每个工具条目带 `last_used`（未用过为 null） |
| `status_snapshot()` | 环境快照；`data_state.tool_usage_status` 透出使用表的读取状态 |
| `set_tool_usage_file_override(path)` | 显式指定使用表路径（多角色场景把落盘目标指到别处）；传 null 取消 |
| `clear_tool_usage_file_override()` | 取消路径覆盖，回到运行期解析 |

使用表路径**运行期解析**（不再 import 时锁死）：

1. 显式覆盖（`set_tool_usage_file_override`）
2. 环境变量 `POE2_TOOL_USAGE_FILE`
3. 当前角色产物目录下的 `tool_usage.json`
4. `kit/data/tool_usage.json` 兜底

读失败时 `last_used` 仍是 null（不抛异常），但 `capability_summary().data_boundaries.tool_usage_status`
会给出读取状态，四值：`ok`（读到）/ `missing`（文件不存在）/ `corrupt`（JSON 解析失败或不是对象）/
`unreadable`（权限等读不了）。这样 Agent 能区分「工具都没用过」和「使用记录读不出来」。

## Agent 工作流（硬性规则）

1. **收到用户请求先调 `resolve_goal`**，按 kind 分流：high → `scan_for_goal`；
   needs_clarification → 把 candidates（带当前值）抛回用户选；未命中 → 按 question 澄清。
2. **不得把 `main_damage_skill` 当作"用户想要提升的技能"**——结构层自动判定只是参考，
   不是用户目标来源；用户没说话就不知道目标，就澄清。
3. 三处"不猜"：WeGame 数值不猜（闸门）、用户指令不猜（澄清）、PoB2 数值只来自 PoB2。
4. **拿到角色数据连接后先清旧数据**：先把项目内该角色跑过的数据清理掉，一律重新获取角色数据，
   确保数据是该角色的最新状态，然后把角色数据直接投放到交互 UI（`poe2-kit/ui/index.html`），
   让用家一眼确认数据有没有获取正确，为跑 PoB2 做好准备。
5. **数据就绪即进入预备状态**：先问用家想为哪个装备部位跑 PoB2 或有什么想法；
   除非用家明确要求全面跑测试，否则不得直接全局跑测试。

## 交互层（报告页面）

`poe2-kit/ui/index.html` 正式并入交互层，后续维护与升级按本节口径：

- 页面加载即把角色数据投放到 UI（装备栏与属性栏），用家一眼确认数据获取是否正确。
- 装备格悬停显示装备详情浮层；浮层位置限制在装备框内，鼠标离开装备格即收起。
- 点击装备格，装备框下方的报告栏显示该部位的 PoB2 换装简洁报告（基准数与实测候选的增减值）；
  未跑测试的部位显示「该部位未跑 PoB2 测试」。
- 报告数据来自 `swap_advice.json`：`base` 是基准数，`results` 按 `slot` 分组取该部位候选，
  按 `TotalDPSDelta` 排序，只列前三。
- 页面默认停在预备状态：提示用家选部位跑 PoB2，不自动展示全局测试结果。

---

# run_e2e.py —— 端到端入口

```
python run_e2e.py --char <char_data.json>          # 跑完整链
python run_e2e.py --data-dir <已有产物目录> [--scan-dir <扫描目录>]   # 复用产物
python run_e2e.py --data-dir <目录> --goal "提升<技能名>伤害" [--scan-reuse]   # 用户目标驱动报告
python run_e2e.py --share <share_code>             # WeGame 标识走 pipeline_formal 转换器
> `--share` 状态：**已 smoke 测试**（test_agent_api T10，真实 share_code j60oEd09…，网络可达时完整链产出报告；
> 依赖 WeGame 网络，离线时转换器失败优雅退出 exit 2；pipeline_formal 覆写 data/ 转换产物，测试备份还原）。
```

- 输出 `bd_report.md`（默认 poe2/bd_report.md）：闸门状态、主输出四元组（结构层+桥接层双口径）、
  19 组 role 分布、archetype、机制依赖、unresolved、边际收益 Top 10（带归因）、
  Pareto 前沿（带归因）、四条偏差说明。
- **闸门红或 strict 失败 → 打印原因、退出码 2、不产出报告**。
- 扫描目录解析：显式 `--scan-dir` 优先；否则 `<data_dir>/scan` 存在才用；
  都没有 → 报告标注"未扫描"（降级，不视为失败，不回落到当前角色记录）。
- 报告内容全部来自桥接层/结构层/扫描层产物，无 LLM。

# 验收结论（test_agent_api.py，34/34 PASS）

- T1 完整链正常路径：主输出与桥接层一致、返回五字段齐全、闸门全绿。
- T2 闸门拒绝：refused:true、不产出结构。
- T3 summary 与 build_structure.json 逐项一致（role 分布/主输出/archetype/机制依赖/unresolved）。
- T4 Pareto contributions 带归因、主输出贡献可拆解（main_damage group=11）。
- T5 explain_deviation 传修正参数抛 ValueError；非已知键拒绝。
- T6 静态核查：agent_api.py 无 pob2_output.json / all_skill_dps.json 字面（不新增读取路径）。
- T7 当前测试角色：四元组 组11/ws2/377165.6/64.6%/1447736.46 与 get_main_dps 一致、
  role 分布与 build_structure.json 一致、Pareto 归因与 pareto.json 一致。
- T8 Fixture A（纯召唤）端到端：退出码 0、archetype=minion、主输出=组 11、组 5 不再是 aura、
  缺扫描产物降级"未扫描"。Fixture B（纯触发）实测：主输出=组 10/武器组 1、confidence=high、
  archetype=trigger、同样降级标注。
- T9 闸门红：run_e2e 退出码 2、打印拒绝原因、不产出报告。

---

## 8. 编辑内核（edit.py / edit_probe.lua）—— 改什么，值多少

★ 语义 = 上游 `item try` 的 what-if：**在 PoB2 进程内改 build -> 重算 -> 对比**，
  默认**零残留**（只活在进程内存里，不写回 char_data / .build）。

```
python poe2-kit/edit.py --data-dir <角色产物目录> \
    --equip "灵魂甲胄:Body Armour" \
    --setmod "Weapon 1:1:+20% increased Elemental Damage with Attacks" \
    --addmod "身体护甲:冰霜抗性:20" \
    --removemod "Weapon 1:2" \
    --anoint "Amulet:生命上限:30" \
    --flask-quality "Flask 1:20"
```

| 动作 | 含义 | 实现（PoB2 原生） |
|---|---|---|
| `--equip <物品>:<槽位>` | 换装（物品名可中文，词典转英文） | `ItemsTab:EquipItemInSet` |
| `--unequip <槽位>` | 卸下 | 清 `itemSet[slot].selItemId` + `PopulateSlots` |
| `--setmod <槽位>:<序号>:<词缀>[:<数值>]` | 替换第 N 条显式词缀 | 改 `item.raw` 文本行 -> `ParseRaw` |
| `--addmod <槽位>:<词缀>[:<数值>]` | 追加一条显式词缀 | 同上 |
| `--removemod <槽位>:<序号>` | 删掉第 N 条显式词缀 | 同上 |
| `--anoint <槽位>:<油名>[:<数值>]` | 涂油（写 `{enchant}` 行 + Implicits +1） | 同上 |
| `--flask-quality <槽位>:<品质>` | 药剂品质 | `item.quality` -> `BuildAndParseRaw` |

★ **词缀文本**：PoB2 的 ModParser 只吃英文。中文走词典转换：
  `data/mod_templates_cn_en.json`（模板，数值用 `#` 占位）-> `data/stat_affix_index.json`（cn->affix）。
  数值单独给（`冰霜抗性:20` -> `+20% to Cold Resistance`）；模板无 `#` 时直接用。
  **查不到就报错并给候选**（不猜、不静默跳过）。
★ **槽位名**：接受 PoB2 槽位名（`Body Armour` / `Weapon 1` / `Flask 1`…）与国服 inventoryId / 中文别名
  （映射依据 PoB2 `ImportTab.lua:1334` 的权威表）。
★ 输出：`base`（改前）+ 每步的 `after` 与 `panelDelta`（面板逐项差）。
## 分包与交付（poe2/dist/）

本工作区按用途分四类打包，**只复制，不删改原工作区**：

| 包 | 定位 |
|---|---|
| `poe2-kit/` | 运行必需（最小集）：拿到就能跑 `pipeline_formal.py` -> `run_e2e.py` |
| `poe2-dev/` | 开发/回归工具：依赖 kit 的代码与 artifacts 的产物 |
| `poe2-artifacts/` | 可重建产物：随时可删可重建，不进版本库 |
| `poe2-docs/` | 文档包（可选单独分发） |

打包脚本 `poe2/make_bundle.py`（BUNDLE_MANIFEST 字典 = 路径 -> 分类；不在字典里的默认不进包），
清单见 `poe2/dist/MANIFEST.md`，产物重建方式见 `poe2/dist/poe2-artifacts/REBUILD.md`。

**Agent 侧注意**：目标驱动模式（`resolve_goal` / `scan_for_goal`）需要 `marginal_scan.py`
与 `data/scan/candidates.json`，二者都随 `poe2-kit/` 分发（前者是 `scan_for_goal` 的运行依赖，
后者是 `marginal_scan` 模块级加载的输入池）——不要因为它们"看着像开发/产物文件"就移出 kit。
