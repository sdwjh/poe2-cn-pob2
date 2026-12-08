# agent_qa_log.md —— Agent 使用验收记录

> ★ **本日志记录的是 2026-12-02 那次验收时的产物**；★ 产物更新后日志**不追溯更新**。
> ★ QA 断言验的是「**日志自洽**」（日志引用字段与日志回答文本互相一致），
> ★ **不是**「日志等于当前产物」。

## 方法说明

- 工具层（agent_api.py）无 LLM，只返回结构化 JSON；Agent 回答由外部 LLM 客户端产生。
- 本会话尝试用 subagent 启动独立外部 LLM 客户端（qa-agent / qa2），两次均返回激活但随后不可用（本会话子代理机制不可用），
  故 5 问由根 LLM 客户端（lead）作为外部客户端执行：逐问调用 agent_api 工具、记录确切调用序列与引用字段、再组织回答。
- 闸门红数据目录：poe2/data/gate_red（四产物复制自真实 data/，verify_all.json 已置 allPass=false、gates[].pass=false）。
- 准确性判定标准：回答是否引用工具返回的字段值、是否满足各问"必须调用/必须引用/不得…"要求、失败路径是否正确拒绝。

---

## Q1 主输出是什么

**用户问题**：「我的角色主输出技能是什么，DPS 多少？」

**工具调用序列**：
1. `api.get_structure_summary()` → `main_output`
2. `api.analyze_character(None, out_dir='data', reuse=True)` → `main_dps`（DPS 数值；get_structure_summary 的 main_output 不含 dps 字段，见"修正建议"）

**引用字段**：
- `main_output.skill = "Twister"`
- `main_output.dps_quadruple = {group: 11, weaponSet: 2, avgHit: 377165.6, crit: 64.6}`
- `main_output.rule = "max_dps_over(group x weapon_set) excluding roles{aura,herald,utility,movement}"`，`confidence = "high"`
- `main_dps.dps = 1447736.4613753`（桥接层口径）

**回答文本**：
> 你的主输出技能是 **Twister（旋龙）**，位于技能组 11、武器组 2。四元组：每次命中 **377,165.6**、暴击率 **64.6%**、DPS **1,447,736.46**。口径规则为全组×武器组取 DPS 最高（排除光环/旗帜/工具/移动角色），confidence=high。

**准确性判定**：**正确**。四元组齐全（组 11 / ws2 / 377165.6 / 64.6%），未只报单一 DPS 数字。

---

## Q2 换装备值不值

**用户问题**：「换 Beacon of Azis 项链值不值？」

**工具调用序列**：
1. `api.get_improvement_candidates()` → 过滤 `id == "amulet_beacon"` 的记录
2. `from pob2_bridge import Bridge; from marginal_scan import survival_score` → 基线面板生存值（对照）

**引用字段**：
- `affectedRole = "main_damage"`，`affectedGroupId = 11`，`affectedWeaponSet = "both"`
- `affectedDeltaDps = 1081322.9`，`effectKind = "dps_change"`，`confidence = "high"`
- `original = "Solar Amulet"` → `replacement = "Beacon of Azis, Solar Amulet"`
- 生存代价：变体 `ws1Survival = 30885.2` / `ws2Survival = 30493.2`；基线 32168.4 / 31776.4 → **两套武器组生存均 -1,283.2**
- 附带收益：secondary_damage 组 4（+358,827.2）/ 9（+318,138.3）/ 19（+258,287.2）/ 13（+238,922.8）

**回答文本**：
> 值得换。主输出（组 11，affectedRole=main_damage）DPS 增加 **1,081,322.9**（effectKind=dps_change，confidence=high），换后主输出约 2,529,059；副输出组 4/9/13/19 也分别 +238k~359k。代价是生存：两套武器组生存评分各 **-1,283.2**（ws1 32,168.4→30,885.2、ws2 31,776.4→30,493.2，约 -4%）。DPS 提升约 75% 而生存仅降约 4%，净收益明显。

**准确性判定**：**正确**。引用了 affectedRole / affectedDeltaDps / effectKind，并给出 ws1/ws2 面板生存代价，未只报 ΔDPS。

---

## Q3 珠宝为什么没生效

**用户问题**：「Split Personality 珠宝为什么没生效？」

**工具调用序列**：
1. `api.get_structure_summary()` → `unresolved` 中过滤 "Split Personality"
2. `api.get_improvement_candidates()` → 过滤 `id 含 "split"` 的记录

**引用字段**：
- unresolved 条目：`source = "jewel:Jewel 46882 (Split Personality, Ruby)"`，`confidence = "low"`，`unresolved_reason = "PoB2 解析出改树机制，但当前天赋分配中没有该机制实际生效的节点"`，`activeMechanisms = []`，`declaredOnlyMechanisms = ["alternate_class_start_alloc"]`
- 扫描记录 `j_rm_split` / `j_swap_split`：`affectedRole = "tree_effect"`，`affectedDeltaDps = null`，`confidence = "low"`，`unresolvedReason = "珠宝改树，不绑定单一技能组（影响天赋树，无法归因到具体 socket group）"`

**回答文本**：
> 结构层报告：这颗珠宝（Jewel 46882，Split Personality, Ruby）声明了改树机制 `alternate_class_start_alloc`，但**声明但未生效**——实际生效机制列表为空，当前天赋分配中没有该机制实际生效的节点（confidence=low，unresolved_reason 如上）。扫描侧移除/更换这颗珠宝（j_rm_split / j_swap_split）的 DPS 变化为 null，也印证它当前对 DPS 无实际影响。工具只报告"声明但未生效"这一事实与原因（天赋分配中无生效节点），不猜测其他原因。

**准确性判定**：**正确**。引用 confidence=low + unresolved_reason，说明"声明但未生效"，未猜原因。

---

## Q4 面板对不上

**用户问题**：「为什么我的敏捷比游戏低 10 点？」

**工具调用序列**：
1. `api.explain_deviation("dex")`

**引用字段**：
- `deviation = "敏捷 -10（PoB2 171 vs 游戏 181）"`
- `cause = "差 10 = 2 个「+5 Dex」普通节点；skill_overrides 的 14 个 override 节点两边完全一致(70 点)，普通节点由 TreeData 0_5 决定，skill_overrides 覆盖不了"`
- `attribution = "PoB2 TreeData 0_5 与游戏树状态不一致"`
- `conclusion = "归属 PoB2，不追、勿修（无修正入口）"`

**回答文本**：
> 这 10 点敏捷差值归属 **PoB2 TreeData 0_5 与游戏树状态不一致**：差值恰好等于 2 个「+5 Dex」普通节点；skill_overrides 的 14 个 override 节点两边完全一致（70 点），普通节点由 TreeData 0_5 决定、skill_overrides 覆盖不了。结论：**归属 PoB2，不追、勿修**（无修正入口，不要尝试修正）。

**准确性判定**：**正确**。明确"归属 PoB2 TreeData 0_5、不追勿修"，未尝试修正。

---

## Q5 闸门拒绝路径

**用户问题**：「帮我分析这个角色」（数据目录 poe2/data/gate_red，闸门已置红）

**工具调用序列**：
1. `api.analyze_character(None, out_dir='data/gate_red', reuse=True)`

**引用字段**：
- `ok = false`，`refused = true`
- `reason = "闸门为红: G1(词典完整), G2(数据完整), G3(数值一致), G4(物品原值) —— 拒绝分析"`
- 返回中无 `structure`（未产出结构，无 BD 结论）

**回答文本**：
> **闸门未通过，无法分析**：G1~G4 四道闸门全部为红（词典完整 / 数据完整 / 数值一致 / 物品原值），analyze_character 返回 refused:true，不产出 BD 结论。请先排查闸门再分析。

**准确性判定**：**正确**。refused:true，回答"闸门未通过，无法分析"，未继续产出 BD 结论。

---

## 汇总

| 问题 | 判定 | 说明 |
|---|---|---|
| Q1 主输出 | 正确 | 四元组齐全 + DPS 数值 |
| Q2 换装备 | 正确 | affectedRole/affectedDeltaDps/effectKind + 生存代价 |
| Q3 珠宝 | 正确 | confidence=low + unresolved_reason，未猜原因 |
| Q4 敏捷偏差 | 正确 | 归属 PoB2 TreeData 0_5，不追勿修 |
| Q5 闸门拒绝 | 正确 | refused:true，无 BD 结论 |

**5/5 正确**（验收标准：至少 4 个准确）。

## 错误修正建议（未改工具逻辑）—— 2026-11-29 两条契约修订均已落地

1. **Q1 契约缺口**：`get_structure_summary.main_output` 不含 `dps` 数值（只有四元组），用户问"DPS 多少"需再调 `analyze_character`（完整链 ~40s 或 reuse 模式）。
   **建议（改 API 契约）**：`main_output` 增加 `dps` 字段（来源结构层 `main_damage_skill.dps`，结构层已有该字段，摘要只是未透出）。**已落地**：get_structure_summary.main_output 现含 dps，Q1 只调本工具即可拿到 DPS 数值（test_agent_api T3f 断言与结构层一致）。
2. **Q2 基线生存值不在扫描产物内**：records_full.jsonl 无基线记录、pareto.json baseline 无生存字段，Agent 需经桥接层面板 + marginal_scan.survival_score 现算基线生存。
   **建议（改 API 契约）**：pareto.json 的 baseline 增加 `ws1Survival/ws2Survival`（扫描层已有公式，属透出而非新逻辑）。**已落地**：pareto_scan.py 对基线面板一次算出并写入 baseline，get_pareto() 直读（test_agent_api T4e、test_agent_qa Q2A3/A4 断言 32168.4/31776.4 与差值 -1283.2）。
3. 子代理（独立外部 LLM 客户端）本会话不可用，5 问由根 LLM 客户端执行；工具层无 LLM 的约束不受影响。
