# PoE2 CN → PoB2：按你的目标算，不猜你的 BD

> **不猜 BD，你说了算。**
> PoE2 国服角色数据 → Path of Building 2 精确计算 → **按你明确说出的目标**给出提升方向。

English: A user-goal-driven Path of Building 2 calculator for Path of Exile 2 China (Tencent/WeGame) — we compute exactly what you ask for, and we never guess your build.

```bash
# 1. 一句话算你的角色（WeGame 分享码，免登录只读）
python poe2-kit/run_e2e.py --share <share_code>

# 2. 按目标算：你说提升哪个技能，就只算哪个技能
python poe2-kit/run_e2e.py --data-dir <目录> --goal "提升<技能名>伤害"

# 3. 跑测试（自动跳过 --share 网络用例）
python poe2-kit/run_all_tests.py
```

---

## 这和 poe2brain 有什么区别

**poe2brain** 走国际服 poe.ninja 数据和 MCP 工具链；**本项目**解决的是两件不同的事：

1. **国服 WeGame 数据源 → PoB2 的 100% 保真转换**，四道闸门全绿才算通过；
2. **用户目标驱动的定向计算** —— 你说"提升哪个技能"，就只算那个技能，不猜你的主输出是什么。

| | poe2brain | 本项目 |
|---|---|---|
| 数据源 | 国际服 poe.ninja / trade | **国服 WeGame 助手 API**（免登录、只读） |
| 工具形态 | MCP 工具链（45 个 CLI+MCP 工具） | **确定性 Python 工具层，无 LLM 参与判定** |
| 计算目标 | 构筑级综合分析 | **用户指定目标**（技能 / 面板字段），目标未说就澄清 |
| 保真校验 | — | **四道闸门**（词典完整 / 数据完整 / 数值一致 / 物品原值） |
| 授权 | GPL-3.0 | MIT（本项目代码） |

---

## 这和 pob4agents（PoE1/PoE2 双轨）有什么区别

**pob4agents**（GPL-3.0）是对话式 Agent 工具链（PoE1/PoE2 双轨）：Agent 自主诊断、给建议、执行 solvers。
其 pob2 轨道已覆盖 WeGame 导入、涂油（涂灌）/符文/精魂、双武器组、抗性补满、做装概率等；
本项目的差异不在功能覆盖面，而在**分工方式**：数值判定由确定性工具层完成，Agent 只负责解释。

| | pob4agents（pob2 轨道） | 本项目（poe2-cn） |
|---|---|---|
| 核心定位 | 对话式 Agent 工具链：Agent 自主诊断、给建议、执行 solvers | **确定性工具层 + 用户目标驱动**：用户明确说目标，工具只算不猜，Agent 只负责解释 |
| WeGame 导入 | 支持；社区反馈其导入可能存在需要手动修正的情况 | **四道闸门 G1~G4 前置校验**（词典完整 / 数据完整 / 数值逐位一致 / 物品原值），转换器 `--strict` 词典零未解析才放行 —— 把保真度变成**可验证的** |
| PoB2 不建模的机制 | SKILL.md 要求把未模拟机制 tag 为 `[PoB2未模拟]` | `pob2_not_modeled` 结构化声明清单：每条带 **PoB2 源码文件+行号依据**，闸门据声明放行；无依据不得进清单（防放水） |
| 跨武器组联动 | 支持双武器组（allocMode 0/1/2） | 显式边界告知：`pob2_computation_boundaries` 标注 true/false/partial；跨组增益 PoB2 算不了时明说（issue #510），不假装能算 |
| 目标来源 | Agent 自主诊断，可能"猜你想提升什么" | `resolve_goal` 确定性定位：用户说"提升哪个技能"就只算那个技能，多候选/未找到走**澄清**，不猜 |
| 授权 | GPL-3.0 | MIT（本项目代码） |

差异一句话：**前置校验 vs 后置诊断** —— pob4agents 由 Agent 在计算后诊断并标注边界；
本项目在数据进 PoB2 之前用闸门把保真度校验完，计算层再按用户明确的目标只算不猜。
它已覆盖的能力（涂油、精魂、做装概率等）本项目未全部覆盖，具体实现细节请参阅其仓库。

> 另：poe2brain（GPL-3.0）的 README 明确致敬 pob4agents；本项目与两者均无代码关联。

---

## 当前状态

- **334 项断言全过**（bridge / scan / structure / attribution / agent_api / agent_qa 六层；★ `run_all_tests.py`）
- **17 条可执行判据全绿**（★ 市场 J5-0~J5-7 · 层2 J2-1~J2-3 · 层3 J3-6/J3-8/J3-9 · 层4 J4-2~J4-5；★ 判据清单共 56 条）
- **九道闸门全绿**：G1 词典完整 · G2 数据完整 · G3 数值一致 · G4 物品原值 · G5 输出无中文 · G6 标识符落位 · G7 PoB 原生 build · G8 原版对齐互证 · G9 市场权威
- **四条已知偏差归属 PoB2，不追、不修**：生命 +218 / 火抗 +11 / 敏捷 −10 / 闪避 −3005
- **上半部闭环已完成**：定位 → 扫描 → 澄清 → 边界告知，四件事闭环；用户说什么就精确算什么
- ★ **不猜 BD**：★ 输入了构筑里没有的名字 → **澄清**，★ 绝不默默命中主输出（★ `test_resolve_goal_negative.py` 盯着）
- **CI 绿（离线子集）+ 本地全量 334 项全过**

> ★ 完整项目总结见 **[poe2-dev/PROJECT-SUMMARY.md](poe2-dev/PROJECT-SUMMARY.md)**；
> ★ 游戏版本更新后怎么跑见 **[poe2-dev/VERSION-UPGRADE.md](poe2-dev/VERSION-UPGRADE.md)**（★ Step 0→8）。
### 上半部做了什么


| 环节 | 工具 | 行为 |
|---|---|---|
| 定位 | `resolve_goal(goal_text)` | 词典 + 关键词表确定性映射，**不调 LLM**。唯一命中 → high；多候选 → 列候选让你选；未命中 → 澄清 |
| 扫描 | `scan_for_goal(goal_text)` | 复用边际扫描的变体构造，**按目标的变化排序**（不以全局主输出排序） |
| 澄清 | 内建于两者 | 技能命中多组 / 词典未收录 / 面板关键词命中多字段 → **问你，不猜** |
| 边界告知 | 内建于两者 | 跨武器组增益 PoB2 算不了（issue #510）→ **明说算不了，不假装能算** |

工具层**没有 LLM**：role / archetype / 主输出 / 目标定位全部是确定性规则。
结构层自动判定只作**参考信息**，不构成你的 BD 结论 —— 你的目标只有你说出来才算数。

---

## 在售物品（国服官方交易站）

```bash
python poe2-kit/market_swap.py --data-dir <角色产物目录> --category armour --rarity UNIQUE --limit 10
```

- 直接搜**国服官方交易站**的当前在售装备（分享码 + 会话，见 `poe2-dev/MARKET-CAPTURE.md`）
- 物品数据与价格**全部来自 GGG 官方**；我们只把中文本地化还原成 GGG 原版措辞（按 GGG 的 stat id，8213 条对照）
- 然后逐件装到当前角色的槽位上**实测**（PoB2 重算）-> 给出「值多少 DPS + 卖多少钱」
- ★ 词缀没还原成英文的会**显式标注**（不静默丢词缀 -> 数值会偏低）
## 统一命令入口

```bash
python poe2-kit/pob2.py load <分享码>        # 取数 + 转换（国服只读分享码，免登录）
python poe2-kit/pob2.py build               # PoB2 计算 + 导出原生 .build
python poe2-kit/pob2.py summary             # 面板摘要（ws1/ws2 分列）
python poe2-kit/pob2.py diagnose "提升伤害"  # 目标定位 + 定向扫描 + 按目标排序
python poe2-kit/pob2.py edit --equip "灵魂甲胄:Body Armour"   # 改一下看差多少（零残留）
python poe2-kit/pob2.py verify              # 九道闸门
python poe2-kit/pob2.py panel               # 单文件 HTML 面板（可转发）
python poe2-kit/pob2.py slots list          # build 槽（状态层：新建/切换/提交/版本号）
python poe2-kit/pob2.py clean               # 清理残留的扫描进程
```

★ `--data-dir <角色产物目录>` 位置随意（放在子命令前后都行）。
## 快速开始

三条命令，**在仓库根目录执行**（脚本内部所有路径都相对脚本自身定位，所以在哪执行都能找到词典与产物；
也可以 `cd poe2-kit` 后用不带目录前缀的写法）。

### 1. 一句话算你的角色

```bash
# 需要你本地已有 PoB2 源码（见「前置条件」）与 WeGame 网络
python poe2-kit/run_e2e.py --share <share_code>
```

预期输出（节选）：

```text
[1/8] 取全量数据 ... ok
[8/8] 提升方向 ... ok
bd_report.md 已写出: .../poe2-kit/bd_report.md
主输出口径: 组 11 / 武器组 2 / 每次命中 377165.6 / 暴击 64.6% / DPS 1447736.4613753
```

### 2. 按目标算：你说提升哪个技能，就只算哪个技能

```bash
python poe2-kit/run_e2e.py --data-dir <目录> --goal "提升<技能名>伤害"
```

预期输出（节选）：

```text
bd_report.md（按用户目标计算）已写出: .../poe2-kit/bd_report.md
目标定位: 提升<技能名>伤害 -> skill_dps | 扫描 10 条按目标排序
```

报告结构：**目标定位 → 当前值 → 定向扫描 Top N（按你的目标变化排序）→ 面板副作用 → PoB2 边界提示**；
结构层的自动判定降为附录，标注「内部参考，不构成结论」。

> 目标没定位到是**合法结果**，不是报错：工具会列出当前 19 个技能组问你指认，退出码仍是 0。

### 3. 跑测试

```bash
python poe2-kit/run_all_tests.py   # 全量；自动跳过 --share 网络用例（需先备齐 PoB2 与产物）
```

> 全量 302 项断言需本地备齐 PoB2 与产物后跑；CI 跑的离线子集与全量的关系见「CI 跑什么」一节。

预期输出（节选）：

```json
{
  "layers": { "bridge": {"pass": 28, "fail": 0, ...}, ... },
  "total": { "pass": 302, "fail": 0, "skipped": 1 },
  "exit_code": 0
}
```

---

## 前置条件

| 项 | 要求 |
|---|---|
| **操作系统** | **Windows**（PoB2 无头宿主用 ctypes 加载 PoB2 自带的 `runtime/lua51.dll`，当前只在 Windows 跑通） |
| **Python** | 3.11+（开发环境 3.11.9；代码未使用 3.12 专属语法） |
| **PoB2 源码** | **需要你自行准备**，本仓库不含（见下） |
| **网络** | 仅 `--share` 模式需要访问 WeGame；PoB2 计算本身离线可跑 |
| **环境变量** | 无头运行需设 `CI=1`（避免 PoB2 弹窗阻塞进程） |

### 准备 PoB2 源码（脚本辅助下载合并 + 手动确认 lua51.dll 是 patched 版本）

本仓库**不含** PoB2 源码（约 417 MB，第三方项目，遵循其 MIT 协议）。
你需要一份合并后的 `PoE2Game/` 目录（`src/` 与 `runtime/` 两层合并）：

```text
<工作区>/
├── poe2-engine/
│   └── PoE2Game/          <- PoB2 源码（你自备）
│       ├── lua51.dll       <- 必须是 patched LuaJIT
│       ├── Classes/ Data/ Modules/ TreeData/ lua/ ...
├── samples/               <- 离线样本（可选）
└── poe2-kit/              <- 本仓库
```

获取方式（脚本已随包，在 `poe2-kit/` 下执行）：

```bash
python install_poe2_engine.py     # 下载 PoB2 tarball + manifest SHA1 校验
python merge_engine_layout.py     # 把 src/ + runtime/ 合并成 PoE2Game/
python poe2-kit/apply_engine_patches.py   # 重新应用本项目对引擎的本地补丁（★ 升级引擎后必跑）
```

脚本自动下载合并，但 **lua51.dll 需要你确认是 patched LuaJIT 版本（非原版）**；
如果脚本下载的版本不匹配，用 PoB2 社区发布包里的 `runtime/lua51.dll` 替换。

**路径怎么配（不用改代码）**：引擎路径按 `<kit同级>/poe2-engine/PoE2Game` 解析。
所以把引擎放在 `poe2-kit/` 的**同级目录**、名为 `poe2-engine` 即可；
`run_lua.py` 也接受把 game_dir 作为第一个位置参数直接传绝对路径。

### 在哪个目录下运行

**所有命令都在 `poe2-kit/` 目录下执行。** 脚本内部用 `HERE / "data"` 定位词典与产物，
把 `poe2-kit/` 整个目录移走或改名会导致找不到数据（这是有意为之：路径固定 = 行为可预测）。

```bash
cd poe2-kit
python run_e2e.py --share <share_code>
```

---

## Skills（Agent 用）

| Skill | 干什么 | 什么时候用 |
|---|---|---|
| [`skills/poe2-cn`](skills/poe2-cn/SKILL.md) | 主流程：国服角色 → PoB2 计算 → 按用户目标给提升方向 | 用户问"我的角色怎么变强" |
| [`skills/poe2-cn-convert`](skills/poe2-cn-convert/SKILL.md) | **原数据转换**：国服原始 JSON → GGG ID / PoB2 期望形态 | 加词典条目、补字段映射、排查"没翻译" |
| [`skills/poe2-cn-interface`](skills/poe2-cn-interface/SKILL.md) | **PoB2 接口**：PoB2 要什么字段、期望什么形态、怎么匹配 | 查 PoB2 读取规则、排查"PoB2 读不到" |

**两条铁律**（详见 `poe2-dev/HARD-CONSTRAINTS.md`）：
1. 同一版本 = 同一份数据（不存在"国服实际有什么数据"）
2. 只提供数据，不做推算（算不准就复查接口与原数据，不加补偿）

## 目录结构

```text
poe2-kit/          运行必需的最小集：数据管线 / 闸门 / 桥接层 / 结构层 / Agent 入口 / 词典
poe2-dev/          开发与回归工具：扫描工具 / 10 个 test_*.py / 调试探针 / 开发文档
samples/minimal/   最小样本（1 个 char_data.json），供测试引用
skills/poe2-cn/    Agent Skill 文件（挂载到 Claude Code / DSH 等客户端的技能目录）
```

`poe2-dev/` 依赖 `poe2-kit/` 的代码与扫描产物，**单独跑不起来**（正常现象）。

### 仓库里有什么、没有什么

**有**：代码（`poe2-kit/` / `poe2-dev/`）、词典与对照表（`poe2-kit/data/`）、
独立查询工具（`ground.py` 机制建模状态 / `guardrails.py` 术语与措辞护栏 /
`check_rules_refs.py` 规则文档行号校验 / `solver.py` 属性收益求解 / `asset_bridge.py` 资产名兜底 /
`upgrade_check.py` 版本升级复查清单 / `regress.py` 跨角色端到端回归）、
`samples/minimal/char_data.json`（1 个最小样本）—— **样本已脱敏，不含 openid / role_id / share_code / 账号标识；字段结构保留供测试引用**。
  脱敏的是身份字段（`character.name` -> `Sample Character`，`character.accountName` -> `sample-account`）；
  游戏数据本身（技能组、装备、珠宝、天赋）保持原样 —— 那是工具的测试输入。
> 历史 commit 中可能含已脱敏前的样本，请勿从历史版本提取账号信息。

**没有**（都是可重建产物或体积/隐私敏感的东西，已被 `.gitignore` 排除）：

- `data/scan/` 下的变体产物（数量随角色的候选装备/珠宝数而变）——可由 marginal_scan.py / scan_for_goal 重建
- `pob2_output.json` / `all_skill_dps.json` / `build_structure.json` / `records_full.jsonl` / `pareto.json`
- **原始 WeGame 端点样本**（含账号 openid / QQ 号 / 分享码）——含个人标识，不进公开仓库；
  闸门 G2/G3/G4 需要它，请用**你自己的** share_code 现场生成（见下）
- PoB2 源码（约 417 MB，第三方）

> 所以：克隆本仓库后，**离线跑不了完整测试套件** —— 它还需要 PoB2 引擎、当前角色的产物，
> 以及原始样本（闸门要用）。这三样都是本地准备项，见下面的「前置条件」。

用你自己的 share_code 生成样本与产物：

```bash
cd poe2-kit
python pipeline_formal.py <share_code>     # 抓取 -> data/char_data.json + 对齐报告
python run_build.py                        # -> data/pob2_output.json
python scan_all_dps.py                     # -> data/all_skill_dps.json
python verify_all.py --json                # 四道闸门
python build_structure.py --data-dir data
python run_all_tests.py                    # 全部断言
```

### CI 跑什么

**CI 只跑离线子集**（`poe2-kit/test_light.py`，40 项断言），**不依赖 PoB2 引擎，也不依赖管线产物**。

离线子集覆盖：词典完整性（纯词典部分）、`resolve_goal` 定位逻辑（词典 + 关键词表）、
归因规则合成数据单测、`explain_deviation` 四条偏差说明、静态核查（含**护栏自证、PoE1 术语隔离、规则文档行号校验**）、闸门拒绝路径。

**全量 302 项断言需本地准备 PoB2 与产物后跑**：

```bash
cd poe2-kit && python run_all_tests.py
```

> **CI 绿 ≠ 全量绿，全量以本地为准。**
> 全量套件要先算出产物，而产物需要 PoB2 引擎（Windows 专用）、当前角色的产物与原始样本 —— 
> 这三样 CI 环境都没有，所以 CI 只能跑离线子集。PR 描述里请附**本地**的全量测试输出。

需要 PoB2 引擎或产物的用例**没有被删掉**，它们原封不动留在 `run_all_tests.py` 的全量里。

### 产物不进仓库

> 注意结构层产物有**两份**：`data/build_structure.json`（端到端与 `run_e2e.py` 读）
> 与根目录 `build_structure.json`（扫描与多数单测读）。上面两条命令各产一份。

`pob2_output.json` / `all_skill_dps.json` / `build_structure.json` /
`records_full.jsonl` / `pareto.json` / `data/scan/` 全部是**可重建产物**，
已被 `.gitignore` 排除。重建方式：

```bash
cd poe2-kit
python wegame_to_char_data.py --samples ../samples/minimal --out char_data.json
python run_build.py            # -> data/pob2_output.json
python scan_all_dps.py         # -> data/all_skill_dps.json
python verify_all.py --json    # -> data/verify_all.json
python run_e2e.py --data-dir data       # -> data/build_structure.json + bd_report.md
python build_structure.py --data-dir data       # -> build_structure.json（根目录那份）
python marginal_scan.py --ids 11 --tag full     # -> data/scan/ + records_full.jsonl（约 20-40 分钟）
python pareto_scan.py --data-dir data           # -> data/scan/pareto.json
```

---

## 已知限制

1. **四条已知偏差**（生命 +218 / 火抗 +11 / 敏捷 −10 / 闪避 −3005）**归属 PoB2，不追、不修**。
   详见 [DEVIATIONS.md](poe2-dev/DEVIATIONS.md)：PoB2 把美德壁垒的 Mote 数近似成"当前技能组宝石个数"，
   而不是游戏里的实际累积数；无修正入口，改它需要改 PoB2 本体。
2. **`--share` 依赖 WeGame 网络**。官方助手 API 不可达时转换器优雅退出（exit 2），
   可改用本地 `char_data.json`。
3. **词条驱动的全游戏枚举已接入并经实测验证**：技能标签 -> 词条族 -> 全游戏词缀 / 天赋 / 升华 / 珠宝 / 护符枚举。
   逐部位缺口表（`get_slot_gap`）给出「该找什么词条族 / 当前有没有 / 缺口 / PoB2 可算性」，
   输出线与生存线并列；升华节点、珠宝插槽、护符同批接入。
   关闭依据是实测而不是索引存在：缺口表给出的缺口经 PoB2 重算为正的样例见
   [CLOSURE-SAMPLES.md](poe2-dev/CLOSURE-SAMPLES.md)（输出线 5 条、生存线 3 条、天赋 1 条，共 21 条样例 11 条为正；
   复现命令 `python poe2-kit/gap_closure.py --data-dir <角色目录> --skill Eviscerate --modes add`）。
   仍然归属 PoB2 的盲区（点燃满血、点燃免疫、击杀充能、镶宝石）单列在 `blind_spots` 里，
   走上界估算，不当 0 混进优化器噪声。
3b. **部位天花板词条组合已接入**：缺口表从「逐族列缺口」升级到「按部位算上限」。
   入口只有技能 ID / 名称（中文名与技能 ID 都可解析），不认具体技能。
   管线：标签集 -> 伤害类型口径 -> 词条族 -> 部位候选池 -> T 等排序 -> 互斥检查 -> 核心族 x T1 组合 -> PoB2 验证。
   每个部位输出：天花板组合（核心族 x T1，含互斥说明）、当前装备逐族对照（命中哪几族 / 档差几档 /
   缺哪几条核心族 / 无关词缀占位）、离天花板的理论 DPS 上界、以及市场搜索锚（族清单 + 建议 T 档）。
   枚举阶段不逐条喂 PoB2：组合按族权重拼，PoB2 只验证天花板与当前值。
   通用性验证：grep 代码文件确认没有技能名硬编码；
   两个不同伤害类型的技能跑同一条管线，输出结构一致（回归测试 K21 / K22）。
   样例见 [SLOT-CEILING.md](poe2-dev/SLOT-CEILING.md)。
3c. **辅助石枚举已接入**：判据链是「标签筛池 -> 加权排序 -> 条件打开 -> 少量实测确认」。
   候选池四层筛选（requireSkillTypes 门槛、属性需求、标签相关、影响输出），
   全池 657 颗筛到 107 颗。
   排序按当前技能组的伤害构成加权（statMap 的乘区归类 x 元素权重 x ModFlag 适用性），
   分数阈值把候选压到 10-15 颗。
   实测走 PoB2 的增量路径（setsupport 快路径 + 只扫该组），单颗 0.032 秒，
   比全量 runFullDPS 快 538 倍，两边数值一致。
   条件型辅助石（statMap 挂在条件上的）先按映射表打开对应的 PoB2 配置项再算，
   状态类条件标「无法打开」并说明原因。
   同族最高等级预筛默认开（--gem-family-max），可关。
   样例见 [SUPPORT-ENUM.md](poe2-dev/SUPPORT-ENUM.md)。

3d. **端到端命令已接入**：一条命令从「我想提升 X 技能」直接输出结论清单。

   ~~~bash
   python poe2-kit/pob2.py improve --skill "<技能名或技能 ID>" \\
       --out-json improve.json --out-md improve.md
   ~~~

   输出包含：

   - 该技能按标签该吃的词条族（伤害口径 -> 前缀族 / 后缀族分组）
   - 每个部位的当前状态 vs 天花板（命中哪几族、T 等档差、缺哪几条核心族、无关词缀占位）
   - 按「离天花板 ΔDPS 上界」排序的建议清单，每条标明是**整件换**还是**在现有基底上补**
   - 生存线并列（抗性 / 生命 / 回复缺口 + 建议）
   - 市场搜索锚（族清单 + 建议 T 档）
   - PoB2 调用次数与总耗时（用户能预期要等多久）

   目标未定位走澄清（退出码 0，不猜 BD）；任意技能 ID / 名称都可解析。
   同目录还有 `gap` / `ceiling` / `market` / `supports` 四个子命令。

   样例见 [IMPROVE-REPORT.md](poe2-dev/IMPROVE-REPORT.md) 与
   [IMPROVE-REPORT-SKILL2.md](poe2-dev/IMPROVE-REPORT-SKILL2.md)。

3e. **市场闭环已跑通一次**：天花板锚 -> 国服 trade2 搜索 -> 取回在售物品 -> 逐件喂 PoB2，
   有一条实测为正（Ring 1 暴击率，ΔDPS +46.9）。样例见
   [MARKET-CLOSED-LOOP.md](poe2-dev/MARKET-CLOSED-LOOP.md)。
   换装语义与补词条语义在输出里分开标注（整件换会丢掉基底隐含，Unset Ring 的技能槽就是典型）。

3f. **部位最优词条组合已接入**：improve 的建议从「补哪条族」升级为「这个部位该配哪组词缀」。

   ~~~bash
   python poe2-kit/pob2.py improve --skill "<技能名或技能 ID>" \
       --add-measure 1 --combo-measure 1 --combo-slots 5 \
       --out-json improve.json --out-md improve.md
   ~~~

   - 组合枚举：候选池（该部位可出 + 命中目标技能词条族）-> 前后缀分开预筛（每池 8-10 条）
     -> 枚举（前缀 <= 3 + 后缀 <= 3，同互斥组不同时取）-> 组合评分
     （族权重 × 元素权重 × T 等系数 × 覆盖率系数）
   - 两档输出：理论天花板组合（T1 × 核心族）+ 性价比组合（中档 T、覆盖率较高）
   - 当前装备逐条对照：每条词缀标「该留 / 可换 / 废词缀 / 基底隐含」，
     隐含词缀单列（整件换会丢）
   - 市场锚升级为组合级：按天花板 DPS 上界取前 1/3 的部位与核心族，
     搜索计划从 1656 条收窄到 14 条
   - 组合枚举阶段不喂 PoB2（纯计算，13 个部位 8 秒）；
     PoB2 只喂 top 组合（每部位 3 个）

   样例见 [IMPROVE-REPORT.md](poe2-dev/IMPROVE-REPORT.md) 与
   [IMPROVE-REPORT-SKILL2.md](poe2-dev/IMPROVE-REPORT-SKILL2.md)。

4. **市场对接暂停**。交易侧另需 `POESESSID` 与 cookie，受限流约束（600 次 / 3 小时），暂不推进。
5. **仅 Windows 跑通**。PoB2 无头宿主用 ctypes 加载 `lua51.dll`；macOS / Linux 需另做移植。
6. **PoB2 不建模词缀声明清单**（`poe2-kit/POB2-NOT-MODELED.md`）。6 条国服词缀在 PoB2 侧无法作为装备词缀表达：
   3 条羁绊效果建模在雕纹 bonded 路径（`ModRunes.lua` bonded 表 + `Classes/Item.lua:1134-1135` 明确
   "Bonded is display text, not modifier syntax"），CN 羁绊行不是装备词缀；
   2 条负数词缀 + 1 条点燃免疫 utility 的英文措辞不在 GGG tradeable stat 清单
   （`Data/TradeSiteStats.lua` 搜索 0 命中）→ stat id 配对词典必然无对，转换器按设计不猜。
   闸门 G3/G2-B 据声明放行并列入 `verify_all.json` 的 `declared_not_modeled`（供核对，不在 allPass 判定路径）。
   防放水：每条声明必须带 PoB2 源码文件 + 行号依据，查不清依据的不得进清单、留在 G3 红里。
   详见 [POB2-NOT-MODELED.md](poe2-kit/POB2-NOT-MODELED.md)。
7. **T10 网络 smoke 用的是一个公开的 WeGame 分享码**（`poe2-kit/test_agent_api.py` 里的 `SHARE`），
   不是登录凭据；如需测试自己的角色，替换该 `SHARE` 值即可。

---

## License 与免责声明

- **本项目代码以 MIT 协议授权**（见 [LICENSE](LICENSE)）。
- `pob2_adapter.lua` 等对 PoB2 的修改 / 嵌入部分遵循 **PoB2 的 MIT 协议**；
  PoB2 来源：[PathOfBuildingCommunity/PathOfBuilding-PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2)。
- **免责声明**：本项目为 fan-made，与 Grinding Gear Games 无任何隶属或背书关系。
  Path of Exile 与 Path of Building 的商标归其各自所有者所有。
  游戏数据版权归腾讯游戏所有；本项目仅做**只读**访问与本地计算。
  数值以你本地 PoB2 实算为准，使用本工具的风险自负。


7. **生存向实测**：对每个装备部位补一条生存词缀，测生存评分增量。

   ~~~bash
   python poe2-kit/measure_survival.py --data-dir poe2-kit/data/roles/poe2-cn-wegame-1.0
   ~~~

   生存增益的量级比 DPS 小两个数量级（生命 +15、抗性 +500~800，
   而 DPS 词缀是几百到几千），所以生存线的优先级不能只看增量绝对值。

