# 项目总结（PoE2 CN → PoB2）

> **一句话**：★ PoE2 国服角色数据 → Path of Building 2 精确计算 → **按用户明确说出的目标**给出提升方向。
> ★ 核心原则：**不猜 BD，你说了算**；★ 工具层**没有 LLM**，★ 全部确定性规则。

---

## 一、它解决什么问题

| 痛点 | 本项目的做法 |
|---|---|
| ★ 国服数据要人肉翻译成 PoB2 | ★ 12 个 WeGame 端点 → 逐项对齐 GGG 的 id / base 名 / stat id → `char_data.json` |
| ★ 「我这构筑到底强不强」没人算得清 | ★ headless PoB2 精确计算（两次独立进程分算 ws1/ws2）→ 面板 / DPS / 归因 |
| ★ 通用 build 工具给的是「你的 DPS 靠什么」 | ★ **按你说出的目标**算（例：提升旋龙伤害）→ 只扫这条目标的变体 |
| ★ 模型容易编数字 | ★ 工具层无 LLM；★ 数字只能来自 PoB2 实测；★ 判据层逐条核对「数字有没有来源」 |
| ★ 提升建议缺市场对照 | ★ 逐件装到槽位实测 ΔDPS/ΔEHP → 对国服官方交易站在售快照 → 深链直达 |

---

## 二、五层架构与判据覆盖

★ 每层都有**可定位**的完成判据（★ 期望 / 实际 / 位置 / 建议动作四段），★ 见 [JUDGE-CRITERIA.md](JUDGE-CRITERIA.md)。

| 层 | 职责 | 判据 | 已落地成代码 |
|---|---|---|---|
| ★ 层 1 | 国服连接 → PoB2 数据层 | 12 条 | ★ 闸门 G1~G9（`verify_all.py`）|
| ★ 层 1 | 国服连接 → PoB2 数据层 | 12 条 | ★ `check_layer1.py`（J1-2/J1-11）|
| ★ 层 2 | PoB2 计算层 | 14 条 | ★ `check_layer2.py`（J2-1/J2-2/J2-3）|
| ★ 层 3 | BD 核心玩法 / 伤害结构 / 生存防御 | 11 条 | ★ `check_layer3.py`（J3-6/J3-8/J3-9）|
| ★ 层 4 | 结算结果与玩家交互 | 9 条 | ★ `check_layer4.py`（J4-2/J4-3/J4-4/J4-5）|
| ★ 层 5 | 提升方案 + 市场查找 | 10 条 | ★ `check_market.py`（J5-0~J5-7）|

★ 判据合计 **56 条**；★ 其中 **17 条**已落成可执行判据模块，★ 全部接进 `regress.py` 自动跑。

---

## 三、数据流与关键工具

```
WeGame 分享码（公开只读）
   │
   ├─ pipeline_formal.py  ──→ char_data.json（★ 词典对齐 100%）
   │                          char_data_alignment.json（★ lexiconUnresolved=[]）
   │
   ├─ run_build.py（两次独立进程）──→ pob2_output.json（★ panels 分 ws1/ws2）
   │                          verify_all.json（★ G1~G9 闸门）
   │
   ├─ scan_all_dps.py / measure_variants_batch.py ──→ all_skill_dps.json
   │                          scan/records_*.jsonl（★ 归因记录）
   │
   └─ build_structure.py ──→ build_structure.json（★ 结构层：主输出 / role / 机制依赖 / 触发链）
          │
          ├─ marginal_scan.py ──→ 变体实测 ΔDPS/ΔEHP（★ 边际收益扫描）
          ├─ market_swap / market_gap / market_find ──→ 市场快照（★ 官方深链）
          └─ agent_api.py ──→ 工具层（★ resolve_goal / scan_for_goal / compare_build_to_ladder …）
                 │
                 └─ run_e2e.py ──→ bd_report.md（★ 18+ 小节的玩家可读报告）
```

### 工具层 API（★ 全部确定性，不调 LLM）

| 工具 | 行为 |
|---|---|
| `resolve_goal(goal_text)` | ★ 词典 + 关键词表定位目标；★ 唯一命中 → high；★ 多候选 → 列候选；★ **点名了不存在的名字 → 澄清（★ 绝不默默命中主输出）** |
| `scan_for_goal(goal_text)` | ★ 复用变体构造，★ 按**该目标**的变化排序 |
| ★ `build_support_swap_variant` / `build_passive_toggle_variant` | ★ 形态级变体构造（★ 辅助组合替换 / 天赋节点增删）；★ 词典外名字、★ 重复、★ 超上限、★ 节点名输入一律**拒绝 + 理由**（★ 不猜不映射）|
| `get_improvement_candidates()` | ★ 边际收益归因记录，★ 按 effectKind / affectedRole 分组 |
| `get_pareto()` | ★ Pareto 前沿 + 每项归因 |
| `explain_deviation(key)` | ★ 四条已知偏差说明（★ 归属 PoB2，★ 不追勿修）|
| `compare_build_to_ladder()` | ★ BD 形态对照：★ 五组维度 → **只输出差异最大的前三项** + 置信度 |
| ★ `get_measured_variant(...)` | ★ 从**已有**归因记录里找匹配的变体实测（★ 只读，★ 不触发实测，★ 不猜替换目标）|
| ★ `run_variant_measurement(...)` | ★ **显式**发起一次形态变体实测（★ 辅助组合替换 / 天赋节点增删）；★ 替换目标必须调用方指定（★ 不推荐）；★ 返回实测记录 + 耗时 |
| ★ `run_combined_measurement(...)` | ★ **显式**发起一次**组合**实测（★ 多项改动同时生效）；★ 改动由调用方指定（★ 不搜索组合空间）；★ 单次上限 10 项 |
| ★ `capability_summary()` | ★ **能力清单**：★ 当前能用什么工具、每个工具的边界、哪些维度不可用、数据边界样本量；★ 只读不计算；★ 不可用维度与样本量从**实际产物**读取；★ `recommended_next` 当前会话建议（★ 确定性模板：blocked 取自不可用维度、can_* 取自工具清单、措辞按样本量分支，★ 不调 LLM、★ 不判断 BD 好坏） |
| ★ `status_snapshot()` | ★ **状态快照**：★ 聚合 environment / capabilities / data_state / suggested_first_action；★ 只读 git 状态 + 派生自 `capability_summary()`；★ 不调 mark_tool_used、★ 不写文件 |
| `crosscheck_panel()` | ★ 国服 API 原值 vs PoB2 面板逐字段对照 |

---

## 四、质量保障

| 机制 | 说明 |
|---|---|
| ★ **九道闸门** | G1 词典完整 · G2 数据完整 · G3 数值一致 · G4 物品原值 · G5 输出无中文 · G6 标识符落位 · G7 PoB 原生 build · G8 原版对齐互证 · G9 市场权威 |
| ★ **334 项断言** | `run_all_tests.py`：bridge / scan / structure / attribution / agent_api / agent_qa 六层 |
| ★ **17 条可执行判据** | ★ 每条失败都点名「哪条记录 / 哪个字段 / 期望什么 / 实际什么 / 建议动作」 |
| ★ **反向对照测试** | ★ `test_resolve_goal_negative.py`：★ 输入不存在的名字 → 必须澄清；★ 挡住「兜底抢走语义」 |
| ★ **BD 形态对照** | ★ 只标「主流 vs 非主流」，★ **不判断对错** |
| ★ **每个数字知道自己来自哪** | ★ BD 对照的每个数据域**独立标注 source + sample_size**；★ confidence 按该域自己的样本量算（★ >20 high / ≤20 low）；★ 缺数据的维度显式标 `unavailable + reason`，★ 不填假数据 |
| ★ **medium 是独立语义** | ★ confidence 按「样本量 × 来源类型」两维判：★ 同 BD 样本 -> high/low，★ 通用参考 -> medium/low，★ 来源不明 -> low；★ 差异项 note 自带「非精确同 BD」限定 |
| ★ **差异项带实测** | ★ BD 对照的可测差异项自动带回已有实测结果（★ 如「换掉该辅助 ΔDPS -86 万」）；★ 无记录 -> 标「未实测」；★ 面板类差异 -> 标「不支持单变体实测」 |
| ★ **实测是显式动作** | ★ 对照层**不会**自己跑实测（★ 差异项无记录时只提示「未实测」）；★ Agent 必须**先问用户换什么**，★ 再调 run_variant_measurement |
| ★ **组合也要用户给** | ★ 单变体实测回答「改这一项」；★ 组合实测回答「这一组改动一起」；★ 两者都必须用户显式指定内容 |

---

## 五、已知边界（★ 诚实清单）

1. ★ **四条已知偏差归属 PoB2，不追、不修**：★ 生命 +218 / 火抗 +11 / 敏捷 −10 / **闪避 −3005**（★ 闪避那条**根因待定案**：★ 只测到「国服闪避 = PoB2 闪避 × 1.30」在 poe2-cn-wegame 一个角色上成立（★ 13021/10016）；★ 两个候选机制已被受控实验排除；★ 详见 `poe2-dev/DEVIATIONS.md` §4 与 `ADAPTER-STATE.md` 的 A7 行）
2. ★ **PoB2 未建模的 6 条机制**（★ 见 `POB2-NOT-MODELED.md`）：★ 每条带源码文件 + 行号依据，★ 查不清依据的不许进清单 |
3. ★ **PoB2 算不了跨武器组联动增益**（★ issue #510）→ ★ 明说算不了，★ 不假装能算 |
4. ★ **数据层随游戏版本变**：★ 词典 / stat_templates / 适配层补丁都绑定当前版本，★ **版本更新后必须重跑**（★ 见 `VERSION-UPGRADE.md`）|
5. ★ **市场是快照**：★ 在售列表随时变，★ 报告里每条都带抓取时间与「下单前自己确认」 |
6. ★ **BD 形态对照**：★ 同 BD 样本（★ archetype 占比）已接入，★ 但防御/辅助/Keystone 的具体中位数当前为**通用参考**（★ confidence=medium），★ 非 Twister Gemling 精确同 BD 数据。★ 待 12 号后从 poe2lens/poe.ninja 接入同 BD 统计。
7. ★ **仅 Windows 跑通**：★ PoB2 无头宿主用 ctypes 加载 `lua51.dll` |

---

## 六、12 号版本更新怎么跑

★ 见 [VERSION-UPGRADE.md](VERSION-UPGRADE.md)（★ Step 0→8，★ 每步有命令 / 预期 / 红了怎么办）。

★ **执行顺序严格按 Step 0→8，任一步红则停在该步修复，不跳步。**

★ Step 8 的第 4 条是本轮新加的：★ 跑 `test_resolve_goal_negative.py`，
★ 确认新版词典没有引入新的「兜底抢走语义」路径 —— ★ **红了修 resolve_goal，不是改测试**。

---

## 七、仓库结构

```
poe2-cn-pob2/
├─ README.md                  ★ GitHub 落地页（★ 一句话 + 怎么跑 + 当前状态）
├─ poe2-dev/                  ★ 开发文档（★ 判据清单 / 版本更新 checklist / 偏差 / 词典 / 公式 …）
│   ├─ JUDGE-CRITERIA.md      ★ 56 条判据 + 每条的失败定位格式
│   ├─ VERSION-UPGRADE.md    ★ 12 号之后照着跑的 9 步 checklist
│   ├─ ADAPTER-STATE.md     ★ 适配层补丁状态（★ 生效/停用 + 受控实验结论）
│   └─ POB2-NOT-MODELED.md    ★ 6 条未建模声明（★ 带源码依据）
├─ poe2-kit/                  ★ 工具与测试（★ 199 个跟踪文件）
│   ├─ agent_api.py           ★ 工具层 API（★ 无 LLM）
│   ├─ run_e2e.py             ★ 端到端 → bd_report.md
│   ├─ build_structure.py     ★ 结构层
│   ├─ marginal_scan.py       ★ 边际收益扫描与归因
│   ├─ check_market.py / check_layer1.py / check_layer2.py / check_layer3.py / check_layer4.py
│   │                          ★ 四层可执行判据
│   ├─ test_*.py              ★ 334 项断言 + 反向对照测试
│   └─ data/                  ★ 词典等源文件（★ 产物不进仓库）
└─ samples/                   ★ 国服 API 原始样本
```

★ 产物不进仓库（★ `poe2-kit/data/roles/` 被 .gitignore）；★ 每个角色一份产物目录，
★ 整条链的模块靠 `POE2_DATA_DIR` 认同同一个目录（★ **角色隔离**）。

---

## 八、常用命令

```bash
# 算你的角色（WeGame 分享码，免登录只读）
python poe2-kit/run_e2e.py --share <share_code>

# 按目标算
python poe2-kit/run_e2e.py --data-dir <角色产物目录> --goal "提升旋龙伤害"

# 全部测试（--share 网络用例自动跳过）
python poe2-kit/run_all_tests.py

# 跨角色端到端回归 + 判据层
python poe2-kit/regress.py --sample poe2-cn-wegame


# ★ 形态级变体实测（★ 辅助组合替换 / 天赋节点增删）
python poe2-kit/marginal_scan.py --ids "" --support-swap "11:Garukhan's Resolve=Elemental Armament III" \
    --passive-toggle ",14429" --data-dir poe2-kit/data/roles/<角色> --tag full
#    ★ --ids 留空 = 只跑 CLI 指定的形态变体；★ 规格：GROUP:REMOVE=ADD[:LV[:Q]] / ADD,REMOVE(hash)

# 单跑某层的判据
python poe2-kit/check_layer1.py --data-dir <角色产物目录>
python poe2-kit/check_layer2.py --data-dir <角色产物目录>

# 市场：国服官方在售 → 逐件装上实测
python poe2-kit/market_swap.py --data-dir <角色产物目录> --category armour --rarity UNIQUE --limit 10
```
