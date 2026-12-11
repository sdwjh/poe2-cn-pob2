# 判据清单（五层 × 可定位的完成判据）

> ★ 目的：**让 agent 不必读 stdout 猜**。
> ★ 判据必须**可定位**：失败时能回答「哪一条破了 / 期望 vs 实际 / 在哪个产物的哪个路径 / 建议动作」。
> ★ 本清单**不含实现**，只含判据定义。实现照本清单逐条做，★ 不需要再理解全貌。

---

## 0. 判据书写规范

```
每条判据 = {
  id        : J<层>-<序号>          ★ 稳定 ID（回归报告、git blame 都靠它）
  层        : 1..5
  级别      : HARD | SOFT
            ★ HARD = 不过 → 拒绝出结论（闸门红）
            ★ SOFT = 不过 → 标注出来但不出结论
  检查对象  : 哪个产物 / 哪个路径
  判据      : 可机械判定的表达式（★ 不含「应该」「合理」这类词）
  失败定位  : 报告里必须出现的 4 段：期望 / 实际 / 位置 / 建议动作
  来源      : 上游已有 | 国服特有 | 真缺
}
```

★ **失败定位的固定格式**（★ 这是「不用写一轮算一轮」的技术前提）：

```
[J2-1] null 变体 Δ≠0
  期望: |ΔDPS| < 1e-6 且 |ΔEHP| < 1e-6
  实际: ΔDPS=-253935.7 ΔEHP=-4050.5
  位置: data/roles/<角色>/scan/<batch>/all_skill_dps.json  →  rows[0]
  建议: 该批变体整体作废（基线或替换路径不可信），禁止用其 Δ 做任何结论
```

★ **分级原则**：★ 凡「错了会给出错误结论」的 → HARD；★ 凡「错了只是信息不全」的 → SOFT。

---

## 1. 层 1：国服连接 → PoB2 数据层

| ID | 级 | 检查对象 | 判据 | 来源 |
|---|---|---|---|---|
| J1-1 | HARD | `verify_all.json` | G1~G9 九闸 `allPass == true` | 上游已有（2026-12-10 落地 `check_layer1.py`） |
| J1-2 | HARD | 转换层 | 同输入连续转换两次，输出 `sha256` 相同 | **真缺** |
| J1-3 | HARD | `char_data.json.equipment[]` | 每件 `inventoryId` ∈ PoB2 `slotMap` ∪ {`Chakra`,`PassiveJewels`}，**且与 `baseType` 族一致** | **国服特有**（2026-12-10 落地 `check_layer1.py`） |
| J1-4 | HARD | G2 域 A~F | 装备/词缀/镶嵌物/珠宝/技能/天赋 100% | 上游已有（2026-12-10 落地 `check_layer1.py`；顺带修 `verify_data_complete.py`：天赋域 F 原来印成「国服 N -> char_data N」、`verify_all.parse()` 抓不到、汇总里**看不见**，现改成同款「N/N = Z%」） |
| J1-5 | HARD | G3 | 每条词缀数字序列逐位一致 | 上游已有（2026-12-10 落地 `check_layer1.py`） |
| J1-6 | HARD | G5 | 计算路径无中文（`Data/TradeSiteStats_CN.lua` 除外） | 上游已有（2026-12-10 落地 `check_layer1.py`） |
| J1-7 | HARD | G6 | 装备基底/技能宝石/辅助宝石/天赋节点/插槽物全部落在 PoB2 表里 | 上游已有（2026-12-10 落地 `check_layer1.py`） |
| J1-8 | HARD | G7 | PoB 原生 `.build` 可导出且被接受 | 上游已有（2026-12-10 落地 `check_layer1.py`） |
| J1-9 | HARD | G9 | 市场权威判定通过 + 基底中文名/英文名/词典覆盖三项覆盖率**被记录** + `M3` stat id 100% | 上游已有（2026-12-10 落地 `check_layer1.py`；2026-12-10 按实测修正：原文写「三项均 100%」做不到也不该做 —— G9 真正强制的是 `M0`（1 代隔离）与 `M3`（stat id 100%），`M1`/`M2`/`M6` 是**报告指标**、缺口归 PoB2 引擎未收录或 1 代标记清单） |
| J1-10 | HARD | 转换层源码 | 国服原始字段 → PoB2 字段的映射表 100% 有出处且被测试逐条覆盖 | **真缺**（2026-12-11 落地 `check_layer1.py` 的 `violations_j1_10`：每条映射要有国服原始出处且被测试逐条覆盖；`J1_10_ABSENT_KEYS` 列出槽位名与珠宝半径这类样本天然不含的键） |
| J1-11 | HARD | 代码库 | `PROPERTY_MAP` 只有一份实现（grep 不出第二份） | **真缺** |
| J1-12 | HARD | 目录布局 | 全部产物在 `data/roles/<角色>/`；测试层支持 `--data-dir` | **真缺**（2026-12-10 落地 `check_layer1.py`） |

★ J1-3 的由来（★ 本轮实证）：★ 国服 `inventoryId` 词汇表只有 12 个取值，★ PoB2 的 `slotMap` 有 18 个；★ 差异是 `Ring3` 与 `IncursionArm/Leg` 四肢；★ 国服用 `Flask` + `x` 表达护符（`x>1` → Charm）。

---

## 2. 层 2：PoB2 计算层

| ID | 级 | 检查对象 | 判据 | 来源 |
|---|---|---|---|---|
| J2-1 | HARD | 每批变体产物 | 该批含 1 个 null 变体（换回自己），其 \|ΔDPS\|<1e-6 且 \|ΔEHP\|<1e-6 | **真缺** |
| J2-2 | HARD | 基线行 vs 变体行 | `group` 与 `weaponSet` 相同 | **真缺** |
| J2-3 | HARD | 每个变体 | 产物带 `accepted:bool`；`accepted=false` 时必须有 `reason` | 已落地（2026-12-10 落地 `check_layer2.py`；载体是 `scan/records_full.jsonl` 的每条变体，`marginal_scan.py` 已把变体构造结果写进记录） |
| J2-4 | HARD | `accepted=true` 的变体 | 其 char_data 与基线的差异 ≥1 个字段（排除「什么都没换」） | 已落地（2026-12-10 落地 `check_layer2.py`；载体是记录里的 `charDataDiff`（字段路径 + 计数），`marginal_scan.py` 新增 `char_data_diff()` 计算它） |
| J2-5 | HARD | 结构层 vs 测量层 | 结构层声明的主输出 group/ws == 变体测量所用 group/ws | 已落地（2026-12-10 落地 `check_layer2.py`；「变体测量所用」= 记录的 `socketGroupId`/`weaponSet`/`mainRow`，**不是** `affectedGroupId`——那是「这次改动影响哪个组」，本来就可以不是主输出组） |
| J2-6 | HARD | `pob2_output.panels.{ws1,ws2}` | 各含 `main` 11 字段 + `player` 10 字段（2026-12-10 按实测修正，原文写 13 是旧版） | 上游已有 |
| J2-7 | HARD | 抗性字段（`pob2_output.outputAll`） | 4 抗性 × {current,Total,OverCap,Missing} 齐（2026-12-10 按实测修正：`ResistMax` 是引擎里的**计算中间量**、不落产物，四值齐即达标） | 上游已有 |
| J2-8 | HARD | 异常抗（`pob2_output.outputAll`） | `AilmentThreshold` 与 `EnemyAilmentThreshold` 存在且非 null | 上游已有 |
| J2-9 | HARD | 两套武器组 | ws1 与 ws2 各有一份完整面板（A4 → 必须两进程） | **真缺**（2026-12-10 落地 `check_layer2.py`） |
| J2-10 | HARD | `char_data.jewels[]` | 每颗 `inventoryId == "PassiveJewels"`、`x` 唯一、有 `typeLine`/`explicitMods`（2026-12-10 按实测修正：x 是**独立字段**、不拼在 inventoryId 里） | **真缺**（2026-12-10 落地 `check_layer2.py`） |
| J2-11 | SOFT | 暗金珠宝表 | 每颗在售暗金珠宝有「GGG 原版效果 + 对天赋树影响 + PoB2 支持状态」（★ 上游 `JEWELS-15.md` 已做 15 颗） | 上游已有（2026-12-11 落地 `check_layer2.py` 的 `violations_j2_11`；同时把 `JEWELS-15.md` 的效果与树影响回填进 `jewel_unique_cn_en.json`） |
| J2-12 | SOFT | 走 daemon/reload 的测量 | 产物显式标注可信维度（消融 16~94% 偏差） | 已落地（2026-12-10 落地 `check_layer2.py`；★ 载体是记录里的 `measurementPath`（daemon/batch/single）+ `trustedDimensions`；★ daemon 路径只验证过 DPS 行逐行一致，★ 面板受 A4 约束不可信） |
| J2-13 | SOFT | 护符 | 未建模其效果的护符必须显式标注（★ 例：「头狼之灵」只在 TradeSiteStats_CN） | 已落地（2026-12-10 落地 `check_layer2.py`；★ 判定：PoB2 解析出的 mod 数 < char_data 的 explicitMod 数，★ 差额就是未建模的效果；★ 本角色 5 件护符共 13 条未建模，★ 需在 POB2-NOT-MODELED.md 声明） |
| J2-14 | SOFT | 面板类目标 | 走独立进程（A4 约束），不与批量共用 | 已落地（2026-12-10 落地 `check_layer2.py`；★ 载体是目标扫描记录 `scan/records_goal_panel_stat.jsonl` 的 `targetKind` + `measurementPath`；★ 批量路径产不出 pob2_output.json，★ 面板差值根本拿不到） |

★ J2-1 的由来：★ 本轮 `market_gap` 的 Δ 恒为 0 有 **3 个不同根因**（基线取错组 / 按名字匹配 / 用了不存在的 `slot` 字段）；★ 而我后来加的 null 变体一次就测出 `dDPS = 0.0`（★ 12 秒）。

★ J2-3 的由来：★ 本轮 19 件市场武器因基底类型不匹配被 PoB2 拒绝 → Δ=0 → ★ 我一度误读成「没提升」。

---

## 3. 层 3：角色 BD 核心玩法 / 伤害结构 / 生存防御

| ID | 级 | 检查对象 | 判据 | 来源 |
|---|---|---|---|---|
| J3-1 | HARD | `build_structure.main_damage_skill` | 四元组齐（group/weaponSet/avgHit/crit）+ `confidence != "low"` | 上游已有（2026-12-10 落地 `check_layer3.py`） |
| J3-2 | HARD | 结构层 | 显式声明「本次测量的 group/ws」，且与层 2 一致 | 已落地（2026-12-10 落地 `check_layer3.py`；「显式声明」= `main_damage_skill.dps_quadruple.{group,weaponSet}` + `socket_group_id`/`weapon_set`；「与层 2 一致」= 与 `all_skill_dps.json` 里 DPS 最大的那行一致、且 avgHit/crit 也对得上） |
| J3-3 | HARD | `skill_groups[]` | 每组有 `role` + `confidence` + `evidence` | 上游已有（2026-12-10 落地 `check_layer3.py`） |
| J3-4 | HARD | `pob2_computation_boundaries.entries[]` | 每组 `computed ∈ {true,false,partial,null}`；`null` 必须 `confidence=low` 且有 `reason` | 上游已有（2026-12-10 落地 `check_layer3.py`；`null` 是**真正的 JSON null**、不是字符串 `"null"`） |
| J3-5 | SOFT | `unresolved[]` | 每条有 `unresolved_reason` + **收敛判据**（缺哪个 PoB2 机制 / 能否本地判定） | 已落地（2026-12-10 落地 `check_layer3.py`；收敛判据 = `mechanisms`/`declaredOnlyMechanisms` 说清缺哪个机制 + `evidence` 可核对 + `source_tool` 说清谁判的） |
| J3-6 | HARD | 触发链 | 存在 `trigger_chain` 表达：能列出「组 A 的效果 → 组 B → 主输出」的边 | **真缺**（★ 本层最难） |
| J3-7 | HARD | 光环/祝福/护符/药水 | 每个对主输出有 ΔDPS，或显式 `null + reason` | 已落地（2026-12-10 落地 `check_layer3.py`；判 `role ∈ {aura,herald,utility,trigger}` 的组：要么 `evidence.dps` 有值，要么在 `output_source_audit.zero_output_groups` 里有条目且 `verdict`+`message` 都非空） |
| J3-8 | HARD | 伤害结构 | 存在 `damage_structure`：乘区 × 贡献 × 出处 | **真缺**（上游 `FORMULA.md` 可参考） |
| J3-9 | HARD | 防御画像 | `fact_card.gaps` 含 resists 四项 + survival 四项 + pools；★ 且能指出短板 | 上游已有（缺口计算）+ **真缺**（画像） |
| J3-10 | SOFT | 护符/药水 | 每个能归到主输出技能，或标「无主输出贡献」+ 原因 | **真缺**（2026-12-10 落地 `check_layer3.py`，当前**判红**：`swap_advice.json` 的 42 条护符/药水建议（Charm 1/2/3 + Flask 1/2）ΔDPS/ΔEHP 全为 0、`gradeDims` 全空、也没有「无主输出贡献 + 原因」说明——药剂效果需触发却没写明） |
| J3-11 | HARD | role 判定 | 每个 `role=utility` 的组有独立 reason（不接受「非 aura/…」这种硬排除） | 已落地（2026-12-10 落地 `check_layer3.py`；按**实质**判定：(1) 每组要有**正面命中**的特征（`matchedSkillTypes`/`gemType=Buff`）、不是靠排除；(2) 不许是 `fallback_unclassified` 兜底；(3) 各组依据不能**完全一样**（一样就等于一条通用规则打发所有组）） |

★ J3-2 的由来：★ 本轮换装/梯度实测在 **ws1**（222,890），而主输出在 **ws2**（1,507,355）→ ★ 相对排序可用、绝对值不可用。

★ J3-6 的由来：★ 现在只有**组内** 的 skill + supports；★ 「放完 1 放 2 效果不一样」= 跨组触发链，★ 结构层目前完全没有表达。

---

## 4. 层 4：结算结果数据与玩家交互层

| ID | 级 | 检查对象 | 判据 | 来源 |
|---|---|---|---|---|
| J4-1 | HARD | 报告小节 | 18 小节 + **市场三小节**（在售市场 / 在售珠宝 / 按构筑缺口去市集找装备）齐全 | 已落地（2026-12-10 补 `check_layer4.py` 的 J4-1 独立断言，15 个小节） |
| J4-2 | HARD | 报告每个表 | 行数>0；★ **每行列数一致**；★ **无重复行**；有数据来源与抓取时间 | **真缺** |
| J4-3 | HARD | 报告里每个市场数字 | 带「快照 + 抓取时间 + 下单前自己确认」 | **真缺** |
| J4-4 | HARD | 面板对照小节 | 国服 API 原值 vs PoB2 面板 逐字段有值 | 上游已有 |
| J4-5 | HARD | 强弱项表 | 每个提升方案同时给 DPS 与生存代价（★ 让玩家自己权衡） | **真缺** |
| J4-6 | SOFT | 报告数字 | 每个结论可点回「产物文件 + 字段路径」 | **真缺**（2026-12-11 落地 `check_layer4.py` 的 `violations_j4_6`，并在 `run_e2e.py` 生成「数字溯源」小节：数值 <- 产物文件:字段路径） |
| J4-7 | HARD | `resolve_goal` | 多候选 → `needs_clarification:true` + candidates（不自动挑） | 上游已有（2026-12-10 落地 `check_layer4.py`，另验 target=null / confidence=low / 有 question） |
| J4-8 | HARD | 报告全部数字 | ★ **每个数字都能追到某个产物字段**（★ 模型不产出数字） | **真缺**（2026-12-11 落地 `check_layer4.py` 的 `violations_j4_8`：★ 报告里的每个数字都要能追到某个产物字段（★ 直接命中或由两个产物值导出），★ 失败输出期望/实际/位置/建议动作四段） |
| J4-9 | SOFT | 交互 | `needs_clarification` 时由模型接管提问（★ 只提问，不给数） | **真缺**（2026-12-11 落地 `check_layer4.py` 的 `violations_j4_9`：★ 多候选澄清时模型只提问不给数） |

★ J4-2 的由来：★ 本轮实测到报告里「每行输出了两遍」「价格列错位」「`## 药剂去水` 标题被吃掉」；★ ★ 其中只有最后一个被现有回归抓到（★ 因为那只是「标题在不在」）。

---

## 5. 层 5：按玩家需求找提升方案 + 市场查找

| ID | 级 | 检查对象 | 判据 | 来源 |
|---|---|---|---|---|
| J5-1 | HARD | 每次市场搜索 | `league == char_data.character.leagueName`（★ 禁「永久」区） | **真缺** |
| J5-2 | HARD | 每条市场结果 | 带 `accepted`（承 J2-3）；`accepted=true` 必须有官方深链 | 已落地（2026-12-10 落地 `check_market.py` 的 `violations_j5_2`；市场层的 accepted 与变体层的是两个概念：这里管「换装是否真的生效」，变体层管「变体能不能构造」） |
| J5-3 | HARD | 某批次 Δ 全为 0 | 报告必须给出原因（★ 「真 0」与「没生效」必须分开写） | **真缺**（2026-12-11 扩展 `check_market.py` 的 `violations_j5_3`：★ 市场批次之外还查变体扫描批次与报告的「形态变更实测」小节，★ Δ=0 必须写明是真 0 还是没生效；★ 判据块移到市场闸门之前，没有市场产物也照判） |
| J5-4 | HARD | 币种折算表 | 实测出现的每个币种都在表里；★ 机会币等无确知比例的 **不折算**（不猜） | **真缺** |
| J5-5 | HARD | 每个购买链接 | 形态与官网一致且**实测可打开**（★ 候选：PoB2 自产的 `/trade2/search/<league>/<B64Gzip>`） | **真缺** |
| J5-6 | HARD | 市场产物 | 带抓取时间戳 | **真缺** |
| J5-7 | HARD | 市场数据来源 | 全部来自 GGG 官方 `trade2`（★ 不混用词典/推测值） | 上游已有 |
| J5-8 | HARD | `advice.live[]` | 每条 `reason` 指向实测产物（非推断） | 上游已有（2026-12-10 落地 `check_market.py`，另验每条带 `source`） |
| J5-9 | HARD | 缺口来源 | 来自 `fact_card.gaps`（PoB2 实测）非估计 | 上游已有（2026-12-10 落地 `check_market.py`，另验 `source` 标明「不推算」且缺口有实测值） |
| J5-10 | HARD | 闭环 | 玩家目标 → 建议 → 市场在售 → 逐件实测 Δ → 购买位置，★ 一条链跑完 | **真缺** |

★ J5-1 的由来：★ 之前一直搜「永久」区（无赛季区，玩家当前赛季买不到）；★ 实测同件装备「永久 1 regal vs 当前赛季 1 exalted」→ ★ **价差 20 倍**。

★ J5-5 的由来：★ 本轮深链形态猜了 5 种全错；★ 上游 `MARKET-CN.md` 给了权威形态：★ `https://poe.game.qq.com/trade2/search/<league>/<B64GzipEncode(query)>`（★ PoB2 自己生成）。

---

## 6. 跨层判据

| ID | 级 | 检查对象 | 判据 | 来源 |
|---|---|---|---|---|
| JX-1 | HARD | `regress.py` 的换装自检 | 宽容额度 `len(_bad) <= 4` 必须换成**具名白名单**（现为 `Jewel 32763`/`Ring 2`） | 已落地（2026-12-10 落地 `check_crosslayer.py`；`_KNOWN_SELFCHECK_BAD` 具名白名单、当前为空） |
| JX-2 | HARD | `run_all_tests.py` | 能对 `data/roles/<角色>/` 布局运行（现在硬编码平面布局 → 失联） | 已落地（2026-12-10：runner 加 `--data-dir`、通过 `POE2_DATA_DIR` 透传给子进程；落地 `check_crosslayer.py`） |
| JX-3 | SOFT | 性能 | 单测 < 2 秒；全量回归 < 15 分钟 | 上游已有（2026-12-10 落地 `check_perf.py`，测量型、单独跑） |
| JX-4 | HARD | 判据自身 | 任一判据失败时输出必须含 期望/实际/位置/建议动作 四段（否则 agent 仍需读 stdout） | 已落地（2026-12-10 落地 `check_crosslayer.py`，扫六个判据脚本） |
| JX-5 | HARD | 主流程模块（`agent_api.py` / `run_e2e.py` / `build_structure.py` / `marginal_scan.py`） | 这些模块的 import 语句里不得出现可选外部源（`import knowledge_graph` / `import poe2_mcp` / `from knowledge_graph` / `from poe2_mcp`，含 `import x.y` 形态）；可选外部源只能被显式查询调用，不能被主流程 import | 真缺（2026-12-11 落地 `check_crosslayer.py` 的 `violations_jx_5`，失败时输出期望/实际/位置/建议动作四段；见 `EXTERNAL-QUERY-SOURCES.md`） |

---

## 7. 汇总

```
层1  12 条  | 层2 14 条 | 层3 11 条 | 层4 9 条 | 层5 10 条 | 跨层 5 条 = 61 条

来源分布：
  上游已有   ≈ 21 条  → ★ 直接复用，★ 不写代码
  国服特有   ≈ 4 条   → ★ 只做国服适配
  真缺       ≈ 30 条  → ★ 需要新写（★ 多数是「加断言」而非「写功能」）

级别分布：HARD 50 条 / SOFT 12 条
```

★ **下一步**：★ 按 ID 顺序实现；★ 每条实现完必须能**故意造一次违反**（★ 让它红），★ 证明它真的会定位到条目。
---

## 8. 落地顺序（★ 第一遍 = 零新功能，只接断言）

```
第 0 步（★ 不写任何新功能，只加断言；★ 一次写完不用再改）
  J2-1 null 变体      J2-2 同口径      J2-3 accepted      J2-4 差异非空
  J1-2 转换可重放     J1-3 槽位契约    J1-11 唯一事实源
  J4-1 市场三小节进清单  J4-2 报告内容断言  J4-8 数字可追
  J5-1 联赛=当前赛季  J5-2 accepted   J5-3 真0 vs 没生效  J5-4 币种覆盖
  JX-1 宽容额度换白名单  JX-2 测试层支持多角色布局

  ★ 这 18 条全部是「读产物 + 断言 + 报错」，★ 不碰任何计算/转换逻辑。
  ★ 做完后 agent 的输入就变成结构化失败报告 -> ★ 「不用写一轮算一轮」成立。

第 1 步（★ 复用上游，不写新功能）
  J1-4..J1-9 闸门对齐        J3-1/J3-3/J3-4/J3-9 结构层契约
  J2-6/J2-7/J2-8 面板字段    J4-4 面板对照        J5-7/J5-8/J5-9 已有判据
  ★ 层 5 的正解：★ 改用 PoB2 自己的市场功能（host 已切国服）+ 桥做登录态
    -> 权威深链形态：https://poe.game.qq.com/trade2/search/<league>/<B64Gzip>
    -> 退役/瘦身 market_* 1614 行（★ 待你拍板）

第 2 步（★ 真要新写的，都偏「表达」而不是「计算」）
  J3-6 触发链   J3-7 光环/护符/药水归属   J3-8 伤害结构   J2-11 暗金珠宝表（上游已有 15 颗可扩）

第 3 步（★ 层 5 闭环）
  J5-5 链接可打开  J5-10 目标->建议->市场->实测->购买位置 一条链
```

★ **每条实现完的验收方式**：★ 故意造一次违反（★ 例如把联赛改回「永久」、把一条 Δ 改成 0、删掉一列），★ 确认它**红且能定位到条目**。
---

## 9. 「治」的效果与暴露的真问题（2026-12-07）

```
① 自检的真 bug（★ 不是 PoB2 缺陷）
   症状：regress 显示「2 个槽位换回自己 Δ≠0: Jewel 32763, Ring 2」
   ★ 当时用「len(_bad) <= 4」的宽容额度放过 -> ★ 额度把 bug 藏成盲区
   根因：measure_swap.lua 的 selfCheck **按名字**在 itemsTab.items 里找当前装备，
         ★ itemsTab.items 以 **item.id** 为键（ItemsTab.lua:1280）
         ★ 角色有两枚同名 Unset Ring + 两颗同名 Time-Lost Emerald -> 拿错了那一件
   ★ 修：out.current 带 id，selfCheck 按 id 取；regress 改**零容忍**
   ★ 结果：23 个槽位全 0

② 测试层从「假红」变「真红」（JX-2）
   之前：全部 FileNotFoundError（★ 硬编码 kit/data 平面布局）-> ★ 等于没有守门人
   ★ 修：新增 test_paths.py（--data-dir / POE2_DATA_DIR / 自动选角色目录）
   ★ 结果：暴露 4 个**之前被掩盖**的真问题：
     a) 四元组「每次命中」377165.6 vs 392697.6（★ 读的是另一个角色的产物）
     b) ws2 面板主组 DPS 1447736 vs 1507355（★ 同上）
     c) marginal_scan 没有 deviation_flags（★ API 漂移）
     d) records_full.jsonl 不存在（★ 我们根本没产出它）

★ ★ 下一轮该治的：★ 单测不该依赖真实产物（★ 用 fixture）；
   ★ 依赖真实产物的部分交给 regress（★ 逐角色跑，★ 判据逐条判）
```
---

## 12. 「限定组扫描」的产物语义（★ 2026-12-08 诊断 + 改法，★ 本轮未落地）

```
★ 背景：为性能把扫描从 583s 压到 23s，★ 扫描改成「限定组」，★ 但**产物语义变了没人发现**
  -> 结构层一批证据字段（ws1 主组 DPS / ratio_vs_core）变 null，
     ★ 而下游**分不清**这个 null 是「限定组没扫」还是「真的没有」。

★ 实测到的事实（★ 2026-12-08）：
  - measure_variants_batch.run_batch: L241 基线 groups=None（★ 全组）、L246 变体 groups=[主输出组]
  - 写 all_skill_dps.json 的**全部 5 处**：
      run_build.py:95（变体单行）· scan_all_dps.py:78（全组）
      measure_variants_batch.py:345/376/432（基线/变体/另一基线）
  - 读它的**全部 4 处**：pob2_bridge.py:121/191/247（get_dps_rows 等）+ pipeline_formal.py:170
  - ★ 实测：变体的快路径其实**扫了全部 20 组（40 行）**；★ 旧产物只有 2 行是【残缺】而非【限定】

★ 改法（★ 四处：写端带口径 / 桥接层透出 / 结构层标 reason / fixture 按 mode 补行）：

① 产物格式统一为对象（★ 旧数组要兼容）：
   {"rows": [...], "mode": "limited"|"full", "scannedGroups": [...], "totalGroups": [...]}
   - run_build.py（变体单行）  -> mode=limited, scannedGroups=[mainSocketGroup]
   - scan_all_dps.py（无过滤）-> mode=full；★ 有 --only-group/--only-skill -> mode=limited
   - measure_variants_batch  -> 基线 mode=full / 变体 mode=limited

② 桥接层加一个兼容 helper（★ 旧数组 -> mode=unknown，★ 不瞎标）：
   def _dps_payload(obj):
       if isinstance(obj, list): return obj, {"mode": "unknown", ...}
       if isinstance(obj, dict): return (obj.get("rows") or []), {"mode": obj.get("mode") or "unknown",
                                                "scannedGroups": ..., "totalGroups": ...}
   ★ get_dps_rows() 返回时带上 mode / scannedGroups / totalGroups
   ★ 三处读点改成 rows, _meta = _dps_payload(self._load("all_skill_dps.json"))

③ 结构层（build_structure.py）：★ mode=limited 且该组不在 scannedGroups -> 显式 null + reason
   "panel_main_group_dps": None,
   "panel_main_group_dps_reason": "limited scan: group 1 not in scannedGroups [11] (not scanned, not absent)",
   "ratio_vs_core_reason": <同上>
   ★ mode=full / unknown -> 行为不变（★ unknown 不标 reason，★ 不知道就不说）

④ fixture 的 _ensure_rows 按 mode 决定：
   mode=full -> 不补（★ 全组已有）；mode=limited -> 只补该 fixture 声明的 need_groups

★ 已验证过的效果（★ 改到一半时的实测）：
   ws1: panel_main_group_dps=null
        reason=limited scan: group 1 not in scannedGroups [11] (not scanned, not absent)
   ws2: panel_main_group_dps=1507355.7407086 | ratio=1

★ ★ 注意（本轮踩到的坑，★ 下一轮直接照做）：
  - ★ 产物格式一改，**所有读点都要兼容**（★ 否则回归崩）
  - ★ _ensure_rows 收到的是**对象**时不能直接迭代（★ 迭代出的是键名字符串 -> AttributeError）
  - ★ 改代码时用「整块替换 + 立刻 py_compile + 打印上下文核对」，★ 不要逐行 splice（★ 本轮多次切坏）
  - ★ ★ 补丁脚本写在 JS 里会被引号/转义坑到 -> ★ 直接用「行级 replace」改目标文件最稳
```
---

### 落地记录（2026-12-08，★ 第一步已完成）

```
★ 产物格式统一为 {rows, mode, scannedGroups, totalGroups}：
  写端 5 处：run_build.py（变体单行 mode=limited）/ scan_all_dps.py（full 或 limited）/
            measure_variants_batch.py ×3（基线 full / 变体 limited）
  读端 4 处：pob2_bridge.py ×3（_dps_payload 兼容）/ pipeline_formal.py
  结构层：dps_scan_reason(ws) -> limited 给出「group N not in scannedGroups [...]」；
          unknown 给出「mode unknown, 口径不可判定」；full 不给 reason
  fixture：_ensure_rows / _ensure_groups 按 mode 决定补不补；make_fixture 用方案 A；
          copy_artifacts 删死代码；weapon_sets 三处读写保住 mode/scannedGroups

★ 实测输出（★ limited 扫描）：
  ws1: panel_main_group_dps=null  ratio_vs_core=null
       reason=limited scan: group 1 not in scannedGroups [11] (not scanned, not absent)
  ws2: panel_main_group_dps=1507355.7407086  ratio_vs_core=1   reason=(无)

★ ★ 清单之外补出的两个漏点（★ 本轮踩到）：
  R6  make_fixture 里的两行 write_text（pob2_output / all_skill_dps）
      ★ 换 4.2 方案 A 时被整块替换掉 -> transform 的效果全丢 -> 17 条 FAIL
  R7  agent_api._variant_rows 的**兜底读点**（批量路径没有 verify_all.json -> 闸门不过 -> 走它）
      ★ 它直接 return 整个对象 -> 上层 for x in v_rows 迭代出**键名字符串** -> AttributeError
      ★ ★ 清单只列了 pob2_bridge / pipeline_formal，★ 漏了 agent_api 这个兜底
      ★ 教训：★ 「读产物」的点不止「正式入口」，★ 还有「闸门不过时的兜底路径」★ ★
---

### 层 1 判据落地记录（2026-12-10）

```
新增 poe2-kit/check_layer1.py（层 1 判据，之前层 1 没有独立判据脚本）：
  J1-2  同输入连续转换两次 -> char_data.json 的 sha256 相同
        （用 samples/ 下的原始 JSON 离线跑转换器两次，不联网）
  J1-11 PROPERTY_MAP 只有一份实现（转换层是唯一事实源）

配套 poe2-kit/test_layer1_criteria.py（8 条断言，含故意违规的反向验证）。
两条都验证过「能红」：往转换层注入时间戳 -> J1-2 转红；
造第二份 PROPERTY_MAP -> J1-11 转红。
```

### 第二步落地记录（2026-12-08，写死旧值已清）

```
发现 A（比写死数字更严重）：
  agent_api.py:38  STRUCTURE = HERE / "build_structure.json"   <- kit 根目录
  -> get_structure_summary() 默认读 kit 根目录；光改测试不够
  -> 修法（用户 §一.2）：structure_path 为 None 时优先读 DATA/build_structure.json，
     回退 HERE/build_structure.json（兼容旧调用）；DATA 可由 POE2_DATA_DIR 指向角色目录

发现 B：agent_qa_log.md 里的数字全是 2026-12-02 那次验收的旧值
  -> 按「日志自洽」处理：断言【日志引用字段】==【日志回答文本】，不要求等于当前产物
  -> 日志顶部已加「产物更新后日志不追溯更新」说明

顺手扫出的既有红项（非本次引入，用 HEAD 版实跑证明）：
  - pareto.json 从来不存在（git 历史无它、kit 里无写它的代码）
    -> T4/T4b/T4c/T4d/T4e/T7e 改为「与产物自洽」：有产物才校验归因，无产物断言如实标注「未扫描」
  - 当前角色 known_deviations.count=0（panel_crosscheck 实测无偏差）
    -> T5/Q4 改为「用当前角色实测有的偏差字段」，无偏差则断言如实拒绝
  - T6「无字面」把注释与提示文案也算违规 -> 改为「不直接 open 管线产物」的行为核查
  - T8e「组 5 不再是 aura」原机制是「全分布无 aura」，但真实角色有组 5 与组 19 两个 aura 组
    -> 改为断言【组 5 本身】不是 aura（保住原意图，与产物自洽）
  - T8 的 fixture 目录从 stdout 取路径会被 test_paths 提示行污染 -> 取最后一行
  - T8d 读 structure.json -> 实际文件名是 build_structure.json

验证：test_agent_qa.py PASS 27 / FAIL 0；test_agent_api.py PASS 39 / FAIL 0；
      regress 跨角色全部通过；旧值 grep 只剩注释里一处（非断言）

### R9：★ 行级替换的锚点必须**唯一**（★ 同一行出现在多个函数里 -> ★ 一处改、处处中招）

★ **症状**：给 `get_measured_variant()` 加 `prefer` 参数时，★ 用「`p = Path(scan_dir or SCAN) / "records_full.jsonl"`」
★ 这一行做锚点，★ 但**同样的行在 `get_improvement_candidates()` 与 `get_variant_records()` 里也存在**
★ -> ★ 校验块被插进**三个函数**，★ 报 `NameError: name 'prefer' is not defined`（★ run_e2e 直接崩）。

★ **修法**：★ 先按「所属函数」定位，★ 只在目标函数里改；★ 改完**全文件扫一遍关键字**，
★ 确认它只出现在该出现的地方；★ 编译通过**不等于**运行通过（★ 报错在 import 期才炸）。

★ **教训**：★ 整块 splice 多行会吃掉周边行（R6）；★ 行级替换的锚点必须唯一（★ 本条）；
★ ★ 兜底/异常路径也要扫（R7）。

### 编辑纪律案例（R6）：多行替换吃掉周边行

```
★ 现象（★ 编辑过程中的中间态，★ 不是产品 bug）：
  用 splice(i, 2, ...) 替换「s = api.get_structure_summary()」这两行时，
  ★ 连带吃掉了下一行 q = s["main_output"]["dps_quadruple"]
  -> q 变成循环里残留的**字符串**（循环变量 q 的最后一次取值）
  -> AttributeError: 'str' object has no attribute 'get'

★ 为什么会被吃掉（★ R6）：★ 多行替换的「行数」按**改前**的文件算，
  ★ 一旦前面已有改动，★ 锚点行号就会漂移，★ 替换区间多吞/少吞都是静默的。

★ 纪律（★ 每次多行替换都照这三条做）：
  1. ★ 替换前先打印**被替换块的起止行**（★ 起止各带 2 行上下文）★ 核对，
     ★ 确认区间只含目标行；
  2. ★ 逐行 replace（★ 而不是 splice 一把替换多行）；
  3. ★ 改完立刻 py_compile + 再打印改后上下文（★ 确认周边行没少）。

★ 同源的另一个坑（★ 同轮发现）：
  agent_api 没有 get_main_dps（★ hasattr = False），★ 主输出四元组只能从
  桥接层 Bridge(DATA).get_main_dps() 取；★ 且它与结构层是**不同源**（★ 一个读
  pob2_output.json，★ 一个读 build_structure.json），★ 所以那一断言才是真自洽。

★ 变量名跨类型复用也是隐患（★ 同轮发现）：
  section(q) 返回 **str**，★ 而 get_structure_summary() 返回 **dict**，
  ★ 两者曾共用变量名 s；★ 当前靠「循环在前、赋值在后」侥幸不冲突，
  ★ 已改为 sec（文本段）与 s（dict）分开，★ 免得后人挪动一行就炸。
### 层 2 三条核心判据的完整定义（J2-1 / J2-2 / J2-3，★ 2026-12-08 落地）

```
落地入口：poe2-kit/check_layer1.py（层 1）/ check_layer2.py（层 2）（只读产物 + 断言，不做任何计算/转换）；
   ★ poe2-kit/test_layer2_criteria.py（★ 合成 fixture 的测试用例，★ 不依赖网络）；
   ★ poe2-kit/regress.py 自动跑（★ 无报告/无归因记录 -> 跳过，★ 不判红）。

──────── J2-1　null 变体进批 ────────
  id        : J2-1
  层        : 2
  级别      : HARD
  检查对象  : 报告的「边际收益 Top 10（带归因）」小节（★ 即「提升建议批次」）
  判据      : 批次里每行的 effectKind != "no_effect"
             （★ no_effect = 该变体既无 DPS 变化也无面板变化，★ Δ 为 null）
  来源      : 真缺
  落地      : run_e2e.build_report 组批次时过滤 effectKind=no_effect 的记录
  失败定位  :
    [J2-1] 变体 <id> 是 no_effect 却进了提升建议批次
      期望: 批次里不含 no_effect 变体（★ null 变体不得进提升建议）
      实际: effectKind=no_effect（★ 该变体无任何实测收益，★ Δ 为 null）
      位置: <角色目录>/bd_report.md -> ## 边际收益 Top 10（带归因） 第 N 行
      建议: 在批次组装处过滤 effectKind=no_effect 的记录（★ run_e2e.build_report）

──────── J2-2　同口径 ────────
  id        : J2-2
  层        : 2
  级别      : HARD
  检查对象  : 归因记录（★ <角色目录>/scan/records_full.jsonl）的 dps_change 记录
  判据      : 若记录带 deltaByWeaponSet（★ 已显式分口径）-> 通过；
             否则若该变体在 ws1 / ws2 的实测 Δ 不相等
             （★ 从变体产物 vs 基线产物的扫描行按 (组, 武器组) 比对得出）
             -> 违规（★ 混用了两套武器组的 Δ 且没标口径）
  来源      : 真缺
  落地      : 判据层检查（★ **不改** marginal_scan.panel_delta / 归因语义本身）
  失败定位  :
    [J2-2] 变体 <id> 混用了 ws1 与 ws2 的 Δ 且无口径标注（ws1=<d1>, ws2=<d2>）
      期望: Δ 口径单一（ws1 或 ws2），或显式标注 deltaByWeaponSet
      实际: affectedDeltaDps=<d> affectedWeaponSet=<ws> 无 deltaByWeaponSet，实测 ws1=<d1> ws2=<d2>
      位置: <角色目录>/scan/records_full.jsonl -> 记录 id=<id>
      建议: 在归因记录写回 deltaByWeaponSet（★ 按 组/武器组 分口径），★ 不要改归因语义本身

──────── J2-3　accepted ────────
  id        : J2-3
  层        : 2
  级别      : HARD
  检查对象  : 市场产物行（★ market_swap / market_gap / market_find_*）
  判据      : 每行必须有 accepted 字段，★ 取值 ∈ {true, false, null}；
             accepted=true -> 必须有**官方深链**（★ poe.game.qq.com/trade2/search/...）；
             accepted=null -> 不得出现在报告的「在售市场 / 可购买」小节
  来源      : 真缺
  失败定位  :
    [J2-3] 市场条目 <id> accepted=true 但没有官方深链
      期望: accepted=true 必须带官方深链（poe.game.qq.com/trade2/search/...）
      实际: url=<u>
      位置: <角色目录>/market_<x>.json -> rows[i]
      建议: 用官方交易搜索深链（★ TradeQuery.lua 的 B64GzipEncode 形态）

★ 与表里旧 J2-1/J2-2/J2-3 的关系（★ **扩写，★ 不是重新定义**）：
  旧 J2-1（★ 批内要有 null 变体自检）、旧 J2-2（★ 基线行与变体行 group/weaponSet 相同）、
  旧 J2-3（★ 产物带 accepted，★ accepted=false 要有 reason）→ ★ 保留为 J2-15/J2-16/J2-17，
  ★ 本节这三条是「层 2 能不能出结论」的三道闸（★ null 变体 / 口径混用 / 无深链的 accepted）。
### 层 3 三条判据的完整定义（J3-6 / J3-8 / J3-9，★ 2026-12-08 落地）

```
★ 落地入口：★ poe2-kit/check_layer3.py（★ 只读产物 + 断言）；
   ★ poe2-kit/test_layer3_criteria.py（★ 合成 fixture 测试用例）；
   ★ poe2-kit/regress.py 自动跑；★ 报告侧由 run_e2e.py 的 _render_layer3 产出三节。
★ ★ 判据在**判据层**检查报告表达，★ 不改 marginal_scan / build_structure 的判定语义。

──────── J3-6　触发链表达 ────────
  id        : J3-6
  层        : 3
  级别      : HARD
  检查对象  : 报告的「触发链（谁触发谁 + 机制依据）」小节
  判据      : 每个触发链节点：★ (1) 组号存在于结构层 skill_groups；
             ★ (2) 机制依据非空（★ Triggers 类型 / trigger 标签）
  来源      : 真缺（★ 本层最难）
  失败定位  :
    [J3-6] 触发链节点 <group_id>（<skill>）没有机制依据
      期望: Triggers/trigger 标签（★ skill_types 或 tags 里的触发标记）
      实际: 机制依据=<空>
      位置: 报告 -> ## 触发链
      建议: 用结构层 evidence.matchedSkillTypes / evidence.gemTags 里的触发标记作依据

──────── J3-8　伤害结构 ────────
  id        : J3-8
  层        : 3
  级别      : HARD
  检查对象  : 报告的「伤害结构（主输出 / 次要伤害 / 触发）」小节
  判据      : 结构层 role ∈ {main_damage, secondary_damage, trigger} 的组**全部**列出；
             ★ 每行带 DPS 口径（★ 四元组口径，★ 或显式「未扫描」）
  来源      : 真缺
  失败定位  :
    [J3-8] 伤害组 <group_id>（<skill>, role=<role>）没出现在伤害结构小节
      期望: 每个伤害类组都要列出并带口径
      实际: 伤害结构里缺这一组
      位置: 报告 -> ## 伤害结构（★ 结构层 skill_groups）
      建议: 把该组补进伤害结构小节（★ DPS 未扫描就显式标「未扫描」）

──────── J3-9　防御画像 ────────
  id        : J3-9
  层        : 3
  级别      : HARD
  检查对象  : 报告的「防御画像（ws1 / ws2 分列）」小节
  判据      : ws1 与 ws2 各一份；★ 每份覆盖 life/armour/evasion/energyShield/
             ★ 四抗(Fire/Cold/Lightning/Chaos)/spirit 共 9 个字段；
             ★ 已知偏差字段必须标注「含 PoB2 已知偏差」
  来源      : 上游已有（缺口计算）+ 真缺（画像）
  失败定位  :
    [J3-9] 防御画像缺 <ws> 的 <field>
      期望: life/armour/evasion/ES/四抗/spirit 每套武器组都齐
      实际: <ws> 里没有 <field>
      位置: 报告 -> ## 防御画像 -> <ws>
      建议: 补该字段（★ 面板实测值，★ 没测到就显式标注）
### 层 4 四条判据的完整定义（J4-2 / J4-3 / J4-4 / J4-5，★ 2026-12-08 落地）

```
★ 落地入口：★ poe2-kit/check_layer4.py（★ 只读产物 + 断言）；
   ★ poe2-kit/test_layer4_criteria.py（★ 合成 fixture 测试用例）；
   ★ poe2-kit/regress.py 自动跑。
★ ★ 这四条**不依赖游戏数据**（★ 12 号版本更新前后都成立）。

──────── J4-2　市场三小节进 REQUIRED_SECTIONS ────────
  id        : J4-2
  层        : 4
  级别      : HARD
  检查对象  : 报告的市场三小节（★ 在售市场 / 在售珠宝 / 按构筑缺口去市集找装备）
              + 市场产物的每一行
  判据      : (1) 三小节必须在报告里，★ 且非空；
             ★     （★ 允许「当前无在售…」这类**显式标注**，★ 只有「缺失且未标注」才红）；
             (2) 每条市场记录带 accepted（★ ∈ {true,false,null}）/ url / league
             ★     （★ league 可在行上，★ 也可在产物顶层 —— ★ 产物级 league 等价于该产物所有行）
  来源      : 真缺（★ 原表 J4-1 的「市场三小节」部分）
  落地      : 报告侧 run_e2e 的「在售珠宝」小节改为**没有数据也渲染**（★ 显式「当前无在售珠宝」）
  失败定位  :
    [J4-2] 必需小节「<section>」缺失或为空（★ expected >=1 record with accepted/url/league）
      期望: 报告含该小节，★ 且有记录或显式标注「当前无」
      实际: 报告里没有这一小节
      位置: 报告 -> <section>
      建议: 补该小节（★ 没有数据就写「当前无在售…」，★ 不要静默缺失）

──────── J4-3　模型只提问不给数 ────────
  id        : J4-3
  层        : 4
  级别      : HARD
  检查对象  : agent_qa_log.md 的「回答文本」块（★ 数字）vs「引用字段」块（★ 工具返回值）
  判据      : 回答里的每个数字都要能落到工具返回值上：
             ★ 精确值 / 取整值 / 绝对值 / 千位缩写（★ 「+238k」）；
             ★ 或由**两个同号**工具值相加得到（★ 如「换后主输出 = 基线 + Δ」）。
  ★ ★ 判定方向：★ 先收工具值集合，★ 再看回答里有没有无来源的数 ——
  ★ ★ **不是**「回答里每个数字都必须逐字出现在工具字段里」（★ 那会误伤组号拼串）。
  来源      : 真缺（★ 原表 J4-8 / J4-9 的判据层部分）
  失败定位  :
    [J4-3] agent 输出里的数字 <n> 没有工具来源
      期望: 来自 get_structure_summary/get_improvement_candidates/get_pareto/explain_deviation
      实际: <n>（★ 不在工具返回值集合里，★ 也不是两个工具值的和）
      位置: agent_qa_log.md -> 回答文本
      建议: 删掉这个数或改成引用工具字段（★ 模型不产出数字）

──────── J4-4　报告结构完整性 ────────
  id        : J4-4
  层        : 4
  级别      : HARD
  检查对象  : 报告的 REQUIRED_SECTIONS（★ 15 个小节：闸门状态 / 主输出四元组 / role 分布 /
              archetype / 机制依赖 / unresolved / 边际收益 Top N / Pareto / 四条偏差 /        触发链 / 伤害结构 / 防御画像 / 市场三小节）
  判据      : 每个小节标题必须出现，★ 且正文非空（★ 或显式标注「当前无」）
  来源      : 真缺（★ 原表 J4-1 的「18 小节」部分）
  失败定位  :
    [J4-4] 报告小节「<section>」缺失（★ expected in REQUIRED_SECTIONS）
      期望: 报告含该小节且非空
      实际: 报告里没有这一小节
      位置: 报告 -> <section>
      建议: 补该小节（★ 没有数据就写「当前无…」，★ 不要静默缺失）

──────── J4-5　交叉引用一致性 ────────
  id        : J4-5
  层        : 4
  级别      : HARD
  检查对象  : 报告的「组 N | 技能名 | role=...」行 vs 结构层 build_structure.json 的 skill_groups
  判据      : 报告说组 N 是 <skill>，★ 结构层说组 N 是 <other> -> 违规（★ 组号不在结构层的不判）
  来源      : 真缺
  失败定位  :
    [J4-5] 报告说组 <n> 是 <skill>，★ 但结构层说是 <other_skill>（★ expected consistent）
      期望: 报告里的组号与技能名和结构层一致
      实际: 报告=<skill>，★ 结构层=<other_skill>
      位置: 报告 -> 伤害结构小节（★ 结构层 build_structure.json skill_groups）
      建议: 报告的组名一律取结构层字段（★ 别手写）


### R10：★ 同名代码行在多个函数里 -> ★ 锚点必须**限定所属函数**（★ 本轮连踩三次）

★ **症状**：给 `get_measured_variant()` 加 `require_change_kinds` 时，★ 锚点用了 `if variant_type == "support_swap":`，
★ 但**同一行在 `run_combined_measurement()` 与 `run_variant_measurement()` 里也有** -> ★ 校验块插进别的函数，
★ `run_variant_measurement()` 的三条校验被吃掉两条（★ 报 `NameError: name '_best' is not defined`）。

★ **修法**：★ 锚点**先按所属函数定位**（★ 从 `def xxx(` 到下一个 `def ` 的区间内找），★ 再改；
★ 改完**把关键标识符全文件扫一遍**（★ 如 `require_change_kinds` 只应出现在该出现的地方）；
★ ★ 改完**立刻跑那个函数的调用路径**（★ 光看 py_compile 通过不够 —— ★ 参数校验被吃掉时仍能编译通过）。

★ **同类坑还有**：★ `splice(-1, ...)` 会插到**列表末尾前**（★ 看似成功、实际插错位置）；★ 锚点命中多行同名
★ 文本时，★ `replace` 只换第一处。★ ★ 改完必须**打印改后上下文核对**。
