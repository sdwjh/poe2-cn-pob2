# Contributing

感谢参与。这个项目有三条**硬性规则**，违反会让 PR 被直接关闭 —— 它们不是风格偏好，是这个工具能
被信任的原因。

---

## 硬性规则

### 1. 跑测试是硬性要求

**PR 必须让 `python poe2-kit/run_all_tests.py` 全过**（`--share` 网络用例除外，默认自动跳过）。

```bash
cd poe2-kit
python run_all_tests.py
```

当前基线：**302 项断言全过**（bridge 28 / scan 14 / structure 137 / attribution 18 / agent_api 77 / agent_qa 28）。

> **CI 只跑离线子集**（`poe2-kit/test_light.py`，40 项断言），不依赖 PoB2 引擎与管线产物，
> CI 会自动跑它，红了就是红。**CI 绿 ≠ 全量绿**：全量 302 项断言需本地备齐 PoB2 与产物后跑
> `run_all_tests.py`，PR 描述里请附你本地的全量测试输出。
> CI 只能跑离线子集的原因：全量要先算出产物，而产物需要 **PoB2 引擎（Windows 专用）**、
> **当前角色的产物**与**原始样本**，这三样 CI 环境都没有。

如果你改了任何一层，下游层的断言数会变 —— 这是正常的，但要在 PR 描述里说明新基线是多少。

**面板数值与游戏不一致时**：先跑 `python poe2-kit/verify_panel.py`，看结构层 `panel_comparability.not_directly_comparable`；
该字段为 true 时，数值不可与游戏内直接比较（PoB2 口径限制），同一口径下的相对排序可用；
角色特有偏差（换角色即消失的差异）属角色数据问题，不纳入通用修复，也不得在通用规则里写死角色特征。

### 2. 四条已知偏差不修

生命 **+218** / 火抗 **+11** / 敏捷 **−10** 归属 **PoB2**，本项目**不追、不修**。

- 这四条��完整推导见 [poe2-dev/DEVIATIONS.md](poe2-dev/DEVIATIONS.md)
- 背景与决策记录见交接文档 HANDOFF §37（开发文档，见 poe2-dev/）
- 根因在 PoB2 本体（把美德壁垒的 Mote 数近似成“当前技能组宝石个数”），**本项目没有修正入口**

**任何试图修正这四条偏差的 PR，直接关闭。** 工具层的输出里必须把它们标注为
“含 PoB2 已知偏差（不追、勿修）”，不能悄悄当成真实变化报给用户。

### 3. 不猜原则

**PR 引入 LLM 去做 role / archetype / 主输出 / 目标定位的判定，直接关闭。**

工具层无 LLM 是硬约束。理由很实在：同一个问题，LLM 两次给的答案可能不同，而玩家会拿它做购买决策。
本项目所有判定都是**确定性规则**（词典 + 关键词表 + 结构层推导），同样的输入永远得到同样的输出。

- 目标定位见 `resolve_goal`：词典 + 关键词表，未命中就**澄清**，不猜
- 结构层自动判定只作**参考信息**，不构成用户的 BD 结论 —— 用户的 BD 只有用户自己说了算

---

## 改动词典 / 对照表 / 闸门时

改了 `poe2-kit/data/` 下的词典（`lexicon.json`、`*_cn_en.json`、`stat_templates.json`）
或任一 `verify_*.py`，**PR 里必须附上闸门通过的输出**：

```bash
cd poe2-kit
python verify_all.py --json
```

预期四道闸门全绿：

```text
G1  词典完整       exit=0  OK
G2  数据完整       exit=0  OK
G3  数值一致       exit=0  OK
G4  物品原值       exit=0  OK
```

闸门红 = 带病进入计算，**不允许**。要改闸门本身，必须同时给出“为什么旧闸门是错的”的证据。

**新增词典条目必须有 GGG 原版来源**：

- 技能 / 宝石 / 珠宝 / 基础类型：写清 **GGG 原版英文名**（`Data/Skills` / `Data/Gems.lua` / `Data/Uniques/*.lua` / `Data/Bases/*.lua`）
  与**中文显示名**的对应关系，PR 里附上来源文件与行号；
- 词缀：写清 **GGG stat id**（锚定 `stat_templates.json`），不要凭中文名猜；
- 拿不准的**不要加** —— 词典宁可缺，不可错。缺了会走“未定位 -> 澄清”，错了会算错装备。

---

## 改 skills/poe2-cn/SKILL.md 时

修改 `skills/poe2-cn/SKILL.md` 时，**Iron Laws 必须与 `agent_api.py` / `build_structure.py` /
`pob2_bridge.py` 的实际硬约束保持一致，不得写入代码里不存在的规则**
（如闸门拒绝、`resolve_goal` 澄清、`pob2_not_modeled` 声明、`explain_deviation` 拒绝修正参数）。
SKILL.md 是给 Agent 的「何时用、怎么用」说明书；详细 I/O 契约以 `poe2-kit/AGENT-API.md` 为准。

---

## PR 流程

1. **fork** 本仓库
2. 从 `main` 切 **feature branch**（`git checkout -b feature/xxx`）
3. **跑测试**：
   - `cd poe2-kit && python test_light.py`（离线子集，CI 同款，秒级）
   - `cd poe2-kit && python regress.py`（**跨角色端到端回归**：对 samples/ 下每个角色跑
     转换 → 四道闸门 → build → 结构层 → 报告，逐项校验；需要 PoB2 引擎与本地样本）
   - `cd poe2-kit && python run_all_tests.py`（全量，需先备齐 PoB2 与产物）
   两项都确认全过
4. **提交 PR**，描述里写清楚三件事：
   - **解决了什么**（一句话说清问题与解法）
   - **怎么测的**（跑了什么命令、预期输出是什么；改了词典要贴闸门输出）
   - **影响哪些层**（bridge / scan / structure / attribution / agent_api / agent_qa / light，以及新基线断言数）
5. 等 CI 跑完

### 提交信息

用祈使句、不用句号，首行 50 字以内：

```text
fix: 面板差值标注已知偏差字段
feat: resolve_goal 支持英文名词边界匹配
docs: 补充 PoB2 源码准备步骤
```

---

## 代码约定

- **中文注释优先**：这个项目的读者是中文玩家，注释解释“为什么”而不是“做了什么”
- **Python 3.11 兼容**：不要用 3.12 专属语法
- **不引入新依赖**：`poe2-kit/` 只用标准库 + `requests`（抓取阶段）
- **产物不进仓库**：`data/scan/`、`pob2_output.json`、`all_skill_dps.json`、
  `build_structure.json` 等都在 `.gitignore` 里，不要 `git add -f`
- **不提交密钥**：任何 token / `.env` / cookie 都不许进仓库

---

## 提问

- 讨论与想法 → GitHub Issues
- 报告 bug → Issues 里附上：你的 share_code（或脱敏后的 char_data.json）、运行的命令、完整报错
- PoB2 引擎相关的问题 → 先看 poe2-dev/BRIDGE.md 与 poe2-dev/FORMULA.md

改不动 PoB2 本体的问题（引擎崩溃、计算错误）请去
[PathOfBuildingCommunity/PathOfBuilding-PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) 提 issue。
