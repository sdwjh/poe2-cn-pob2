---
name: poe2-cn
description: PoE2 国服（WeGame）角色 → Path of Building 2 精确计算 → 按用户明确说出的目标给出提升方向。触发词：PoE2、流放之路2、流放之路：降临、WeGame 分享链接、提升伤害、面板、抗性、精魂、双武器组、国服角色分析。
---

# PoE2 国服用户目标驱动 PoB2 Skill

## 1. Iron Laws（铁律）

1. **不猜 BD**：用户是 BD 的权威。角色结构（主输出、武器组角色、辅助服务关系）由 `get_structure_summary()` 返回，**仅供交叉核对，不构成 BD 结论**。用户没说目标时，先问，不要自动诊断。
2. **不猜用户指令**：用户说"提升旋龙"，调 `resolve_goal("提升旋龙伤害")`；定位到唯一组就扫描，多候选/未找到就**把候选列给用户选**，不自动挑。
3. **WeGame 数值不猜**：所有数据必须来自四道闸门全绿 + `--strict` exit=0 的管线产物。闸门红或 strict 失败时，`analyze_character` 返回 `refused:true`，**不得继续产出 BD 结论**。
4. **PoB2 数值不猜**：所有 DPS/面板数值只来自 `pob2_bridge` 的只读工具。PoB2 不建模的机制在 `pob2_not_modeled` 声明清单里，**不在清单里的一律不得声称"已模拟"**。
5. **偏差不修**：三条已知偏差（生命 +218 / 火抗 +11 / 敏捷 −10）归属 PoB2，`explain_deviation` 只返回说明，**不接受任何修正参数**。

## 2. Core Workflow

1. **加载**：`analyze_character(char_data_path)` 或 `run_e2e.py --share <share_code>` → 闸门通过后返回 `structure` + `main_dps` + `panels`。
2. **定位目标**：`resolve_goal(goal_text)` → `skill_dps` / `panel_stat` / `unsupported_by_pob2`。多候选/未找到 → 把 `question` / `candidates` 抛给用户澄清。
3. **定向扫描**：`scan_for_goal(goal_text)` → 按**目标**的 Δ 排序（不以全局主输出排序）。
4. **边界告知**：如果目标涉及跨武器组联动，`resolve_goal` 返回 `unsupported_by_pob2` + issue #510 说明，**明说算不了**。
5. **解释**：读 `bd_report.md` 的"目标定位 → 当前值 → 定向扫描 Top N → 面板副作用 → PoB2 边界提示"各节，用自然语言向用户解释。**不得自行判定 role/archetype/主输出**。

## 3. 工具清单（只列 Agent 会用到的）

| 工具 | 用途 |
|---|---|
| `analyze_character` | 完整链，闸门红即拒绝 |
| `get_structure_summary` | 参考信息（主输出/role/archetype），**不构成 BD 结论** |
| `resolve_goal` | 用户目标 → 扫描目标；多候选/未找到走澄清 |
| `scan_for_goal` | 按目标变化排序的定向扫描 |
| `explain_deviation` | 三条偏差说明；不接受修正参数 |
| `get_pob2_boundaries` | PoB2 计算边界（`true`/`false`/`partial`/`pob2_not_modeled`） |
| `get_skill_dps_rows` | 当前角色各技能组 DPS（组 × 武器组），DPS=0 的组也在列表里 |

详细 I/O 契约见 `poe2-kit/AGENT-API.md`。

## 4. 输出规则

- DPS 必须带四元组（组 / 武器组 / 每次命中 / 暴击）。
- 面板按 ws1/ws2 分列，不得只给一套。
- 跨武器组联动算不了时，**明说"PoB2 算不了这部分，主输出数字里不含它"**，不假装能算。
- 已知偏差字段（life/fireResist/dex）的差值必须标注"含 PoB2 已知偏差"。
