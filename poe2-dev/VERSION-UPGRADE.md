# VERSION-UPGRADE.md —— 游戏版本更新后重新对齐数据层（最终版）

> **本 checklist 用于游戏版本更新后重新对齐数据层；执行顺序严格按 Step 0→8，任一步红则停在该步修复，不跳步。**
>
> ★ 每步四段式：**做什么 / 命令 / 预期结果 / 红了怎么办**。
> ★ 执行环境：仓库根目录（命令里的 `poe2-kit/` 相对它），PoB2 引擎与原始样本已按 README「前置条件」备齐。
> ★ 这份清单**每次版本更新都要从头走一遍**，不是一次性的。
>
> ★ **12 号版本更新前的现状快照（★ 2026-12-08）**：
> - 四条已知偏差：生命 +218 / 火抗 +11 / 敏捷 −10 / 闪避 −3005（★ 归属 PoB2，不追、勿修；★ ★ **闪避那条根因待定案**：★ 只测到「国服 = PoB2 × 1.30」在 poe2-cn-wegame 一个角色上成立）
> - `POB2-NOT-MODELED.md` 6 条声明（★ 每条带 PoB2 源码文件+行号依据）
> - 判据清单：JUDGE-CRITERIA.md（★ 层 1~5，★ 落地在 check_market.py / check_layer1.py / check_layer2.py / check_layer3.py / check_layer4.py）
> - 本清单写的是「版本变了怎么查」，★ **不预判新版会怎样**（★ 不猜）

---

### Step 0 结论（★ 2026-12-09，★ 游戏 1.0 PN 之前）

| 项 | 状态 |
|---|---|
| 回滚锚点 | ★ `git tag pre-1.0.0` -> b4d0ded（★ 1.0 更新前最后一个绿状态）★ |
| 工作区 | ★ 干净（★ `git status` 无输出）★ |
| `upgrade_check.py` | ★ exit 0，★ 全部通过（★ 引擎文件在位 / 规则文档行号 13 处有效 / 护栏 12 条 / 词典完整 / 未建模清单 6 条）★ |
| PoB2 引擎版本 | ★ **target 0_1 / tree 0_5**（★ `GameVersions.lua`: `liveTargetVersion=0_1`、`latestTreeVersion=0_5`）★ |
| TreeData 目录 | ★ 有 `0_1`~`0_5` + `legion`（★ **无 1.0 版树数据**）★ |
| 代码引用版本 | ★ `POB2-NOT-MODELED.md` 声明 `target 0_1 / tree 0_5`（★ 与引擎一致，★ 无版本漂移）★ |
| 1.0 支持 | ★ **待更新** —— ★ 当前引擎远低于 1.0，★ 走 Step 1 前必须先升级 PoB2（★ 含 TreeData）★ |
| 新版 share_code | ★ **待获取** —— ★ 仓库里只有旧版角色的 share（★ `test_agent_api.py:254`）★ |

**`pipeline_formal.py --help` 已可用来探活**（2026-12-10 修）：该脚本现在有 argparse，`--help` 打印用法并 exit 0，不联网抓取（之前 `--help` 被当成 share_code 直接去抓数据，步骤1 的 12 个端点全失败、脚本 return 1、不写任何文件）。无参数形式仍打印用法、exit 1。

---

## Step 0　准备：备份 + 环境确认

**做什么**：
1. ★ 给当前绿状态打一个 tag / 分支（★ 回滚的锚点，★ **先备份再动手**）；
2. 确认 PoB2 引擎路径可用（★ 无头宿主要 patched 版 `lua51.dll`）；
3. 确认有**新版本**角色的 share_code（★ 公开分享码，★ 任何人复制自己角色即可获得）。

**命令**：

```bash
# 1) 备份当前工作区（★ 版本号用实际版本，★ 如 pre-2026-12-12）
git tag pre-<版本号>            # 或：git branch backup-pre-<版本号>
git status                      # ★ 必须是干净的（★ 不干净就先提交或 stash）

# 2) 确认 PoB2 引擎
python poe2-kit/upgrade_check.py     # ★ 一条命令列"升级后哪些结论需要复查"

# 3) 确认 share_code 可用（★ 拿新版本的）
python poe2-kit/pipeline_formal.py --help    # 打印用法，exit 0，不联网抓取
```

**预期**：`upgrade_check.py` exit 0；★ git 有一个 `pre-<版本号>` 锚点；★ 引擎与样本就绪。

**红了怎么办**：
- ★ `git status` 不干净 → ★ 先处理干净（★ 别在半改状态上做版本对齐）；
- ★ `upgrade_check.py` 红 → ★ **先修它**（★ 它检查的就是引擎路径/规则文档行号/词典/未建模清单版本号），★ 修好再进 Step 1；
- ★ 没有新版本角色的 share_code → ★ 先用**旧版本**角色把 Step 1 之外能做的部分跑完，★ 等拿到新码再回 Step 1（★ 不要用旧码冒充新版数据）。

---

## Step 1　数据层：新 share_code 跑转换器

**做什么**：用**新版本**角色走完整转换器，验证国服数据仍能 100% 翻译进 `char_data.json`。

**命令**：

```bash
python poe2-kit/pipeline_formal.py <新 share_code>     # ★ 加 --strict 看严格模式
# ★ 词典层若要重建（★ 词典**不是手工维护的**，★ 是从 GGG 侧数据重建的）：
python poe2-kit/build_lexicon.py        # 重建 data/lexicon.json（★ 开发脚本，★ 公开仓库不含）
python poe2-kit/fill_lexicon.py         # ★ 补齐（★ 同上）
python poe2-kit/verify_lexicon.py       # ★ 确认回到 100%
```

**预期**：
- `--strict` exit=0；
- `data/char_data_alignment.json` 的 `lexiconUnresolved` 为空；
- 四道闸门全绿（G1 词典完整 / G2 数据完整 / G3 数值一致 / G4 物品原值）；
- `verify_lexicon.py` 报 100%。

**红了怎么办**：
- ★ **G1 红**（词典不完整）→ ★ 新版 GGG 数据新增了技能/装备/词缀 → 用 `build_lexicon.py` + `fill_lexicon.py` **重建**（★ 不要手工补条目），★ 再跑 `verify_lexicon.py` 确认 100%。★ 新条目必须有 GGG 原版来源（★ 文件+行号），★ 词典**宁可缺不可错**；
- ★ **G2/G3/G4 红** → ★ 先查根因再修，★ 不要直接加声明 —— 逐条看红项是「新词缀/新装备类型不在词典」（★ 回 G1 补词典，★ 带来源）还是「转换器漏翻」（★ 查 `wegame_to_char_data.py` 对应解析分支，★ 补规则后重跑）；★ 只有确认是 **PoB2 本体不建模**的机制，★ 才允许进 `POB2-NOT-MODELED.md` 声明（★ 且必须带源码文件+行号依据）。

---

## Step 2　测试层：跑全量，红项按层归类

**做什么**：跑全量断言，★ 把红项**按层归类**，★ 判断是「数据变了」还是「代码坏了」。

**命令**：

```bash
# ★ 前置：★ 全量里「目标驱动多候选」类断言需要**全组扫描产物**
#   （★ 角色目录只有限定组扫描时，★ 组 3/4/13 等候选没有 current_dps -> 必红）
python poe2-kit/scan_all_dps.py poe2-kit/data/roles/<角色>/char_data.json   # ★ 出全组扫描行

python poe2-kit/run_all_tests.py        # ★ 全量（--share 网络用例自动跳过，★ 计入 skipped）
python poe2-kit/regress.py --sample poe2-cn-wegame    # ★ 跨角色端到端回归
regress 跑前会备份角色的 scan/ 产物（records_full.jsonl / pareto.json / 变体目录），跑完还原；
备份失败只打印警告、不阻塞回归（2026-12-10 修：之前隔离会连角色目录一起删掉，扫描产物不保）。
```

**预期**：全量断言全过；★ 判据层全绿：
★ ★ 演练实测（2026-12-08）：★ 修完测试基础设施对齐（★ 角色目录 vs kit/data）后全量全绿；
```
  市场判据（J5-0~J5-7）    8 项全绿
  层2判据（J2-1/J2-2/J2-3） 3 项全绿
  层3判据（J3-6/J3-8/J3-9） 3 项全绿
  层4判据（J4-2~J4-5）      4 项全绿
```

**红了怎么办**（★ **按层归类**，★ 不要在测试层修数据）：
| 层 | 典型红项 | 归属 |
|---|---|---|
| bridge | 面板字段缺失/口径变了；★ **词典命中不到**（★ 技能名改了也会这样） | ★ **先分「数据变了」还是「代码坏了」**（★ 演练实测：★ 技能名改成不存在的，★ 红会落在 bridge + agent_api + goal_driven 三层）|
| scan | 扫描行数/口径变了 | ★ 数据变了（★ 回 Step 1）|
| scan（★ 覆盖不全） | ★ 「多组候选」类断言红（★ 组 3/4/13 没 current_dps） | ★ **扫描产物覆盖不全**（★ 不是代码坏了）→ ★ 先跑全组扫描 |
| structure | 角色判定变了 | ★ 数据变了（★ 回 Step 1；★ 别改判定语义）|
| attribution | 归因记录字段变了 | ★ 代码坏了（★ 查 marginal_scan）|
| agent_api / agent_qa | API 契约/验收断言 | ★ 代码坏了（★ 改实现，★ **不要改断言凑绿**）|
| layer2 / layer3 / layer4 | 判据红 | ★ 先看判据点名的字段（★ 期望/实际/位置/建议动作），★ 判断是产物变了还是判据要更新 |
| light | 离线用例红 | ★ 用例依赖旧数据 → 改成不依赖具体数据的通用断言（★ **不要删用例**）|

★ **区分「数据变了」还是「代码坏了」**：★ 数据变了 → 回 Step 1；★ 代码坏了 → 从断言失败信息定位到实现修，★ **不要为了「让测试绿」而改测试断言**。

---

## Step 3　PoB2 适配层：逐条过补丁与缺陷清单

**做什么**：对照新版 PoB2 源码，★ 逐条过适配层补丁与缺陷清单，★ 判断每条的去留。

**命令**（★ 人工对照源码，★ 无自动脚本）：

```bash
# 补丁清单：poe2-kit/pob2_adapter.lua（A1-A13 编号注释；★ A13 已停用）
# 缺陷清单：开发工作树 HANDOFF.md §13/§33 的 P1-P12
# 新版源码：poe2-engine/Poe2Game/（★ Step 0 前已按 README 更新引擎）
```

**当前状态（★ 2026-12-08 快照）**：A1/A2/A9/A10 生效（apply 调用）；★ A3 生效（探针层调用）；
★ A5/A6 被调用但标注「当前未生效」；★ A7/A11 已停用；★ A8/A12/A13 定义但未被调用。

**每条判断三件事**：
1. ★ **还需要吗**（★ 新版 PoB2 是否已修该缺陷）→ ★ 已修就撤掉对应补丁；
2. ★ **有冲突吗**（★ 补丁锚定的源码位置变了）→ ★ 重新锚定，★ 或该条已失效；
3. ★ **有新缺陷要加吗**（★ 新版引入的新问题）→ ★ 补新条，★ 带源码依据。

**预期**：每条都有明确结论（★ 保留/撤掉/改锚定/新增）；★ 改完后跑 Step 2 的全量确认无回归。

**红了怎么办**：★ 补丁与新版冲突 → ★ 以新版源码为准，★ 重写补丁锚点；★ 若新版已修 → ★ **撤掉**该补丁（★ 别留着打补丁打补丁）。

---

## Step 4　四条已知偏差：是否变化或消失

**做什么**：重跑面板对比，★ 确认四条已知偏差（★ 生命 +218 / 火抗 +11 / 敏捷 −10 / 闪避 −3005）的状态。

**命令**：

```bash
python poe2-kit/verify_panel.py     # ★ 对比腾讯 GetRoleKeyData 面板与 PoB2 面板
```

**预期**：偏差仍为 +218 / +11 / −10 三条。
★ **变化本身不是失败**，★ 是「需要重新定位根因」的信号（★ 如 PoB2 新版修了 Virtuous Barrier 的 Mote 计数 → 生命偏差可能消失；★ TreeData 换版 → 敏捷偏差可能变化）。

**红了怎么办**：
- ★ **偏差消失** → 从 `pob2_bridge.py` 的 `get_known_deviations()` 与 `poe2-dev/DEVIATIONS.md` 移除对应条目，★ 同步 `explain_deviation` 的已知键，★ 跑全量确认基线不变；
- ★ **偏差数值变了** → 重新定位根因（★ 对照新版 TreeData / Virtuous Barrier 实现），★ 更新偏差表与 `explain_deviation` 说明；★ **不要给 `explain_deviation` 加修正参数**（★ 偏差归属 PoB2，★ 无修正入口）。


### 4.1　★ 1.0 后第一批要复查的结论（★ 查「根因是否还成立」，★ 不是「偏差数值」）★

> ★ **为什么第一批查根因**：★ 1.0 改了天赋树（500+ 节点）、★ 暴击体系、★ Gemling Legionnaire 升华。
> ★ 偏差**数值**变了只是表层；★ 真正要确认的是**「当初定位的那个根因在新版还在不在」**：
> ★ 根因被 PoB2 修好 -> ★ 偏差消失 -> ★ 这条就不该再留在偏差表里（★ 留着会永久掩盖新问题）；
> ★ 根因换了 -> ★ 数值变了但归属不变 -> ★ 偏差表要重写。

| # | 结论 | 当前根因 | 1.0 后为什么可能变 |
|---|---|---|---|
| ① | life +218 | ★ Virtuous Barrier 的 Mote 计数近似 | ★ Gemling 升华大砍 -> ★ 贡献 Mote 的宝石集合变了 |
| ② | fireResist +11 | ★ PoB2 侧火焰净化光环取值 | ★ 光环/技能等级体系重做 |
| ③ | dex −10 | ★ TreeData 换版（★ 缺「+5 属性」节点）★ | ★ 树数据升版 -> ★ 缺的节点会变 |
| ④ | evasion −3005 | ★ **未定位**（★ 实测特征：×1.30 乘性因子）★ | ★ quest 奖励 / more 因子被重做 |
| ⑤ | TreeData 版本 | ★ 0_5（★ 引擎/声明/目录三处一致）★ | ★ 1.0 会加版本目录（★ 0_6?）★ |
| ⑥ | ascendancyFacts 节点 | ★ Advanced Thaumaturgy 的节点效果 | ★ Gemling 升华大砍 -> ★ 节点 id/效果都变 |
| ⑦ | ladder archetype 匹配 | ★ `ladder_snapshot.json`（★ 7.87% / 9766）★ | ★ Twister Gemling 可能不再是主流 |
| ⑧ | DEVIATION_SIGNATURE | ★ 四条（★ 与 T13c 断言必须同步）★ | ★ 任一条消失/新增 -> ★ 两处一起改 |

---

#### ① life +218（生命）

- **当前结论**：★ PoB2 把 **Virtuous Barrier** 的 Mote 数近似成「当前技能组宝石个数」——★ PoB2 的 `CalcSetup.lua:2270` 统计时**排除**了 `fromNode`/`fromTree`/`fromItem` 来源的技能宝石（★ 升华天赋技能、装备授予技能），★ 而游戏里这些宝石同样贡献宝石数 -> ★ PoB2 的生命偏高 +218。★ ★ 我们的 `patchMoteCountAllGems`（A8）试过按「全部技能宝石」重算，★ 实测生命 1944 -> **3063**（★ **方向相反**）-> ★ 判为「机制猜测」，★ 停用。
- **1.0 后为什么可能变**：★ Gemling Legionnaire 升华被大砍 -> ★ **贡献 Mote 的宝石集合会变** -> ★ PoB2 的近似与游戏的实际差值跟着变；★ 若 1.0 的技能数据把这类宝石也算进去，★ PoB2 可能直接跟上，★ **偏差消失**。
- **怎么复查**：
  ```bash
  python poe2-kit/verify_panel.py            # ★ ws1 的 life：cn / pob2 / delta
  python poe2-kit/ground.py "VirtuousBarrier"  # ★ 看 PoB2 新版对 Mote 计数的实现行号
  ```
  ★ 预期：★ life 的 cn/pob2 差值仍是 +218，★ 且 `ground.py` 指到的实现行号与旧版一致（★ 或能解释新差值）。
- **复查失败的处置**：★ 偏差**消失** -> ★ 从偏差口径、**`marginal_scan.DEVIATION_SIGNATURE`** 与 T13c 断言里**同时**移除「life」；★ 偏差**变了** -> ★ 重新定位（★ 大概率是 Mote 来源又变了）-> ★ 更新偏差表与 `explain_deviation` 说明。★ ★ **不要给 `explain_deviation` 加修正入口**。

#### ② fireResist +11（火抗）

- **当前结论**：★ PoB2 侧**火焰净化光环**（`Skill:PurityOfFirePlayer`）的抗性取值差异——★ 实测 PoB2 的 mods 里有 `BASE 49` 来源于该光环；★ 受控实验（逐级扫描 L1..L20）得「光环值 = 30 + 有效等级」，★ 而 PoE2 技能表的取值不同 -> ★ PoB2 的光环抗性比国服多 11。
- **1.0 后为什么可能变**：★ 光环与技能等级体系重做 -> ★ 「30 + 有效等级」这个口径可能变；★ 若 1.0 的技能表改了对齐，★ PoB2 可能直接对上，★ **偏差消失**。
- **怎么复查**：
  ```bash
  python poe2-kit/verify_panel.py            # ★ 火抗行
  python poe2-kit/ground.py "PurityOfFire"   # ★ 看 ModParser / 技能表的当前行号与取值
  ```
  ★ 预期：★ 火抗差值仍是 +11，★ 且光环取值的依据行仍能解释它。
- **复查失败的处置**：★ 同 ①（★ 消失则移出签名+断言；★ 变了则重定位）。

#### ③ dex −10（敏捷）

- **当前结论**：★ **TreeData 换版**——★ 国服树里有 42 个「+5 属性」override 节点（★ `GetTalentTree.json` 的 `skill_overrides`），★ PoB2 的树数据版本没有它们 -> ★ 少 2 个 +5 Dex = **−10**。★ ★ 同类证据：★ 重建时 PoB2 打印 `missing node`（★ 本角色 15 个国服节点 PoB2 不认识）。
- **1.0 后为什么可能变**：★ 1.0 天赋树 500+ 节点改动 + **TreeData 升版** -> ★ 缺的节点会更多或变少，★ **dex 偏差可能消失、变大或换成别的属性**。
- **怎么复查**：
  ```bash
  ls poe2-engine/Poe2Game/Data/TreeData/                       # ★ 实际版本目录
  grep -n "liveTargetVersion\|latestTreeVersion\|treeVersionList" poe2-engine/Poe2Game/GameVersions.lua
  python poe2-kit/verify_panel.py                               # ★ 敏捷行
  ```
  ★ 预期：★ 敏捷差值仍是 −10；★ 若 TreeData 升版而偏差没变 -> ★ **重新核这条根因的证据链**（★ 42 个 override 节点与 15 个 missing node 的对应关系尚未逐条核实）。
- **复查失败的处置**：★ 偏差消失 -> ★ 移出签名+断言；★ ★ **不要只改数字**：★ 偏差数值变了但根因没变时，★ 更新的是**依据说明**，★ 不是数字本身。

#### ④ evasion −3005（闪避）★ ★ **风险最高的一条（★ 根因尚未定位）**

- **当前结论**：★ **未定位**。★ 已定量的事实：**国服闪避 = PoB2 闪避 × 1.30**（★ ★ 只测到 poe2-cn-wegame 这一个角色：★ 13021/10016 = 1.29998；★ ★ char2 是**不同 BD**（★ `spell` vs `projectile`）、★ 按 `HARD-CONSTRAINTS.md` §6.1/§6.3 **不可比**，★ 不能拿来做「两个角色都成立」的论据）。★ ★ 已排除两个候选：★ (a)「未上限冷/雷抗 -> 闪避」——★ 适配层 A7 注入后本角色 10016 -> 13043（★ +0.17% 像命中）★ 但 char2 -> 20259（★ **过头 20.3%**）★ 且抗性是角色相关的 -> ★ **机制不成立**；★ (b)「敏捷 -> 闪避」——★ 引擎只解析 `NoDexBonusToEvasion` flag、**没有实现**（★ `ModParser.lua:2380-2381`）★ 实测注入后只 +659 -> ★ **不成立**。★ ★ 完整实验记录见 `ADAPTER-STATE.md` 的 A7 行。
- **1.0 后为什么可能变**：★ 1.0 重做了 **quest 奖励**与「more（总增）」因子——★ 而 ×1.30 这个特征**正好像 quest 汇总拆分或 more 因子少算一份**的形状（★ 30% 这个数字在国服 `quest_stats` 里就出现过：「全局护甲/闪避/护盾提高 30%」）-> ★ **1.0 后这个比值可能变、可能自愈、也可能换形**。★ ★ 且「×1.30」这个特征**只在 poe2-cn-wegame 上测到过一次**，★ 所以它**不能**被当成通用因子、★ 也**不能**被当成某条抗性驱动的。
- **怎么复查**：★ ★ **对两个角色各跑一次面板对比，★ 看 CN/PoB2 比值是否仍是 1.3000**：
  ```bash
  python poe2-kit/panel_crosscheck.py          # ★ 当前角色
  # ★ 换第二个角色再跑一次（★ 至少两个角色，★ 否则分不清是角色特定还是通用因子）
  ```
  ★ 预期：★ **两个角色都还是 1.3000**（★ 结论不变）★ 或 **比值变了/消失了**（★ 根因需重新定位）。
- **复查失败的处置**：★ 比值**仍是 1.3000** -> ★ 结论不变（★ 仍归 PoB2、★ 不追勿修）；★ 比值**变了** -> ★ **重新定位**（★ 优先查 quest 汇总拆分与 more 因子，★ 两条线索见 `ADAPTER-STATE.md`）；★ 比值**消失（两边相等）** -> ★ 从签名+断言移除。★ ★ **不要为了凑 13021 去改适配层**（★ A7 已证会引入 char2 回归）。

#### ⑤ TreeData 版本

- **当前结论**：★ **`0_5`**（★ `GameVersions.lua` 的 `treeVersionList` = 0_1..0_5，★ `latestTreeVersion` 指向最后一个）；★ `Data/TreeData/` 下有 `0_1`~`0_5` + `legion`；★ 代码声明（★ `POB2-NOT-MODELED.md` 的 `pob2_version`）= `target 0_1 / tree 0_5`——★ **三处一致**。
- **1.0 后为什么可能变**：★ 1.0 的树数据会加版本目录（★ `0_6` 或别的名字）-> ★ **代码里的声明与引擎不一致时，★ `upgrade_check.py` 会红**。
- **怎么复查**：
  ```bash
  ls poe2-engine/Poe2Game/Data/TreeData/
  grep -n "liveTargetVersion\|latestTreeVersion\|treeVersionList" poe2-engine/Poe2Game/GameVersions.lua
  grep -n "pob2_version" poe2-kit/POB2-NOT-MODELED.md
  python poe2-kit/upgrade_check.py
  ```
  ★ 预期：★ 三个版本号（★ 引擎 / 声明 / 数据目录）★ **一致**，★ 且 `upgrade_check.py` exit 0。
- **复查失败的处置**：★ 版本变了但声明没改 -> ★ 更新 `POB2-NOT-MODELED.md` 的 `pob2_version` 字段；★ 版本变了**且** `upgrade_check.py` 红 -> ★ 按它的清单逐条修；★ ★ **不要为了让清单变绿去改未建模声明的依据行号**——★ 依据失效就是真失效。

#### ⑥ ascendancyFacts 的节点效果（★ Gemling Advanced Thaumaturgy 被大改）

- **当前结论**：★ `pob2_output.json` 的 `ascendancyFacts.nodes` 里有 Gemling 的节点效果；★ 结构层（`build_structure.py`）从它派生结论；★ 1.0 前我们已把 **Advanced Thaumaturgy** 标成 `ascendancy_override` 类机制依赖（★ `mechanic_dependencies` 里那条）。
- **1.0 后为什么可能变**：★ **Gemling Legionnaire 升华大砍** -> ★ 节点 id / 效果 / 数值都会变 -> ★ 结构层那条 `ascendancy_override` 结论的**依据（★ 节点效果）可能不再成立**。
- **怎么复查**：
  ```bash
  python poe2-kit/run_build.py --char data/roles/<角色>/char_data.json --out data/roles/<角色> --ws1-group <N> --ws2-group <N>
  # ★ 对比 ascendancyFacts.nodes（★ 节点 id / 效果文本）
  python poe2-kit/ground.py "<节点效果英文名>"
  ```
  ★ 预期：★ 节点 id 与效果文本与 1.0 前一致；★ 若变了 -> ★ **重跑结构层**（★ `build_structure.py`）★ 并复查 `mechanic_dependencies` 里那条 `ascendancy_override` 的 evidence。
- **复查失败的处置**：★ 节点消失 -> ★ 结构层的机制依赖与 `unresolved` 结论要重算（★ **不要保留指向已消失节点的 evidence**）；★ 节点效果变了 -> ★ 重新定位该机制的归属。★ ★ **注意**：★ 这属于「机制层」结论，★ **不属于四条偏差**。

#### ⑦ ladder_snapshot.json 的 archetype 匹配

- **当前结论**：★ `ladder_snapshot.json` 的 `archetype` = {skill: Twister, ascendancy: Gemling Legionnaire, ladder_share: "7.87%", sample_size: 9766, source: "poe2lens 2026-12-08", source_type: same_archetype}；★ `defense` 段另有一组 share/sample；★ `compare_build_to_ladder` 直接读它出 `ladder_share` / `sample_size`。
- **1.0 后为什么可能变**：★ 1.0 后 **Twister Gemling 可能不再是主流** -> ★ 匹配到的样本群变了 -> ★ `ladder_share` 7.87% 与 `sample_size` 9766 **都失效**；★ 而 `sample_size` 直接决定**置信度分层**（★ `_ladder_conf`）-> ★ 报告里的结论会跟着变。
- **怎么复查**：
  ```bash
  # ★ 重抄快照后：
  python -c "import json;d=json.load(open('poe2-kit/data/ladder_snapshot.json'));print(d['snapshot_date'],d['archetype'])"
  python poe2-kit/run_all_tests.py     # ★ compare_build_to_ladder 相关用例
  ```
  ★ 预期：★ `snapshot_date` 是新的；★ `archetype.ladder_share` / `sample_size` 有值，★ 且 `sample_size` 不太小（★ 否则置信度会降级）。
- **复查失败的处置**：★ 样本群变了 -> ★ **重抄快照**（★ 只更新数据，★ **不改匹配逻辑与测试断言**）；★ `sample_size` 变小 -> ★ 置信度分层自然降级（★ 那是**如实反映**，★ 不要手工抬）。

#### ⑧ DEVIATION_SIGNATURE 的四条

- **当前结论**：★ `marginal_scan.DEVIATION_SIGNATURE = ("life", "fireResist", "dex", "evasion")`；★ T13c 断言 `set(rec["known_deviation_fields"]) <= {"life","fireResist","dex","evasion"}`——★ ★ **两者必须同步**（★ 这正是上一轮 T13c 变红的来龙去脉）。
- **1.0 后为什么可能变**：★ 任一条偏差在 1.0 后消失或改名 -> ★ 签名与断言都要跟着改；★ 反之，★ 新增偏差也要补进去。★ ★ **连带影响**：★ 偏差集一变，★ 扫描记录的 `dev` 标注与归因分布也会变（★ 已知例子：★ 闪避进了偏差集后，★ 只改闪避的变体从 `panel_only` 变成 `no_effect`）。
- **怎么复查**：
  ```bash
  python poe2-kit/verify_panel.py                       # ★ 当前实测偏差集
  grep -n "DEVIATION_SIGNATURE" poe2-kit/marginal_scan.py
  grep -n "known_deviation_fields" poe2-kit/test_goal_driven.py
  ```
  ★ 预期：★ **签名 == 实测偏差集 == T13c 断言里的集合**（★ 三者一致）。
- **复查失败的处置**：★ 偏差消失 -> ★ **同时**从签名与 T13c 断言移除；★ 偏差新增 -> ★ 同时补进两者；★ ★ **只改一处就会让 T13c 变红或误绿**。

#### 本节的执行顺序（★ 每条独立可验证）

1. ★ **先跑 ⑤（TreeData 版本）** -> ★ 版本号决定后面所有结论的可比性；
2. ★ **再跑 ①②③④（四条偏差）** -> ★ 一次 `panel_crosscheck` / `verify_panel` 就能同时看四条；
3. ★ **再跑 ⑥（升华节点）** -> ★ 只在机制层；
4. ★ **最后跑 ⑦（ladder 快照）与 ⑧（签名同步）** -> ★ ⑧ 是 ②③④ 的收口。

★ ★ 任何一条红了都先**记录**，★ 再决定要不要改代码——★ **改代码不是本步的职责**。
---

## Step 5　pob2_not_modeled 声明：是否仍成立

**做什么**：检查 `poe2-kit/POB2-NOT-MODELED.md` 的 6 条声明在新版 PoB2 是否仍成立。

**命令**（★ 人工对照新版源码）：

```bash
# 声明清单：poe2-kit/POB2-NOT-MODELED.md 的 JSON 块（★ 每条带 evidence 文件+行号）
# 逐条到新版 poe2-engine/Poe2Game/ 对应文件核对行号与 stat id
```

**预期**：6 条全部仍成立，★ 且每条的依据（★ 源码文件+行号）在新版源码里仍指向同一处。

**红了怎么办**：
- ★ **新版补了建模**（★ 如 `TradeSiteStats.lua` 新增了 reduced Attack Speed 的 stat id）→ 把该条移出清单，★ 跑 `run_all_tests.py` 确认 G3 仍绿、★ 基线不变；
- ★ **依据行号漂移但机制未变** → 更新该条 evidence 的文件+行号（★ 仍指向新版源码对应处），★ 重跑闸门确认；
- ★ **没补** → 保留，★ 不动。

---

## Step 6　端到端回归：真实角色各跑一遍

**做什么**：用真实角色产物跑端到端，★ 确认定位→扫描→报告链路在新数据上仍成立。

角色：★ 旧角色（组 11 旋龙直伤）、★ char3（Spirit Walker 召唤单武器组）、★ char4（萨满图腾双武器组）。

**命令**：

```bash
python poe2-kit/run_e2e.py --data-dir <各角色产物目录> --goal "<对应目标>"
# 例：--goal "提升旋龙伤害" / "提升Mace Strike伤害" / "提升Flame Wall伤害"
```

**预期**：★ 闸门全绿；★ `--goal` 能定位并出 `bd_report.md`（★ Top N 按目标变化排序）；
★ 结构层判定与之前一致（★ 或差异有解释 —— ★ **解释写进版本更新说明**，★ 不能默认吞掉）；
★ 判据层（层2/层3/层4）仍全绿。

**红了怎么办**：★ 按 Step 1→3 的流程处理（★ 数据层 → 测试层 → 适配层），★ **不要跳过中间步骤直接改产物**；
★ 单武器组角色出现「面板口径失效」时先查是否新版 PoB2 改了 weaponSet 解析（★ CalcSetup.lua），★ **不要放宽桥接层口径**。

---

## Step 7　CI 检查：离线子集

**做什么**：跑 CI 跑的离线子集，★ 确认它仍全绿（★ CI 绿 ≠ 全量绿，★ 但 CI 红了必须先查清）。

**命令**：

```bash
python poe2-kit/test_light.py       # ★ 本地等价；★ 远端看 GitHub Actions 的 test workflow
```

**预期**：★ 离线断言全过（★ 项数以本仓库 `test_light.py` 当前为准；★ 历史快照是 37~40 项，★ 以脚本实际输出为准）。

**红了怎么办**：★ 先确认用例是**依赖旧数据**还是**代码坏了**：
- ★ 依赖旧数据（★ 如硬编码了条目数）→ 改成不依赖具体数据的通用断言（★ 如「词典六域齐」而非「词典 3474 条」）；
- ★ 代码坏了 → 回 Step 2 按层定位修实现。
★ **不要为了绿而删用例。**

---

## Step 8　新版本特有检查

**做什么**：检查「只有新版本才会出现」的三类问题。

**命令**（★ 人工 + 脚本对照）：

```bash
# 1) 新技能/新装备/新词缀：★ WeGame 数据里有、★ 但词典里没有
python poe2-kit/verify_lexicon.py          # ★ 确认 100%（★ 有缺口就是这一类）
python poe2-kit/pipeline_formal.py <新 share_code>   # ★ 看 lexiconUnresolved

# 2) 天赋树结构是否换版（★ TreeData 0_5 -> 0_6？）
#    ★ 在新版 poe2-engine/Poe2Game/ 的 Data/ 里找 TreeData 的当前版本号
grep -rn "TreeData" poe2-engine/Poe2Game/Data/ | head -20

# 3) PoB2 的 Data/ 目录结构是否变了（★ 文件改名/移动会让读路径的代码失效）
dir poe2-engine/Poe2Game/Data/
```

# 4) ★★ 「输入不存在的名字 -> 必须澄清」对照回归（★ 防兜底抢走语义）
python poe2-kit/test_resolve_goal_negative.py    # ★ 输入不存在的技能/属性名必须澄清，★ 绝不默默命中
#    ★ ★ 红了说明**新版词典新增/改名的技能名触发了兜底** -> ★ 修 resolve_goal 的兜底逻辑，
#      ★ **不是改测试**（★ 测试是「不猜原则」的规格，★ 删用例等于把原则删了）

# 5) ★★ BD 形态对照的参考快照（★ 随版本变，★ 12 号后必须重抄）
#    ★ ladder_snapshot.json 的每个数据域**独立标注来源与样本量**（★ 不共享顶层值）：
#      archetype  : poe2lens 占用比（样本 9766）
#      defense    : 通用参考值（样本 500）
#      supports   : 逐辅助条目自带来源
#      ★ 每个域还要标 **source_type**（★ confidence 按「样本量 × 来源类型」两维判断）：
#        same_archetype    : 同 BD 样本（★ >20 -> high / <=20 -> low）
#        generic_reference : 通用参考（★ >20 -> **medium** / <=20 -> low）
#        unknown           : 来源不明（★ 任意 -> low，★ **不默认 high**）
#    ★ 12 号后 ladder 会变 -> ★ 重新抄录一次，★ 并更新 snapshot_date / source
python poe2-kit/test_compare_build.py    # ★ 确认对照逻辑与 status 标注仍成立
#    ★ 若某维度数据源变了（★ 例如 poe2db 天赋树接入了）-> ★ 把该维度 status 改成 available
#      并补 sample_size；★ 不可用就**显式标 unavailable + reason**，★ 不填假数据
**预期**：
- ★ 词典 100%（★ 无「WeGame 有、词典没有」的条目）；
- ★ TreeData 版本号与代码里引用的（★ 如 0_5）一致，★ 或已同步更新引用处；
- ★ Data/ 目录结构与代码里的读路径一致。

**红了怎么办**：
- ★ **新技能/装备/词缀缺词典** → 回 Step 1 用 `build_lexicon.py` + `fill_lexicon.py` 重建，★ 带 GGG 原版来源；
- ★ **TreeData 换版** → 更新代码里引用它的**版本号与路径**（★ 适配层 / 规则文档 / 偏差归因），★ 并重跑 Step 4 的偏差对比；
- ★ **Data/ 目录结构变了** → 更新所有读路径（★ 桥接层 / 扫描层 / 判据模块），★ 跑 Step 2 全量确认。

---

## 回滚原则

★ **如果某步修完导致全量测试大面积红，先 `git revert` 回 `pre-<版本号>` tag，再逐项排查。**

```bash
git revert <出问题的那次提交>          # 或：git reset --hard pre-<版本号>
git status                            # ★ 回到干净状态
```

★ 回滚后**从失败的那一步重新开始**，★ 并在版本更新说明里记下：★ 失败现象、★ 已排除项、★ 下一步要查什么。
★ **不要在红的状态下继续往下走**（★ 红着往下走会把「数据变了」和「代码坏了」搅在一起，★ 后面更难查）。

---

## 演练记录（2026-12-08，★ 12 号之前用当前数据实跑 Step 0–2）

```
★ Step 0：★ git tag 可用（★ pre-2026-12-08 -> 78f4240）；★ upgrade_check.py **存在且全绿**；
  ★ PoB2 引擎在 poe2-engine/PoE2Game（★ 在仓库里，★ 不是 submodule）；
  ★ ★ **产物不在 git 里**（★ poe2-kit/data/roles/ 被 .gitignore）-> ★ git checkout 还原不了产物，
  ★   ★ 跑会覆写产物的命令前**必须手工备份**或用 POE2_DATA_DIR 指向临时目录。

★ Step 1：★ pipeline_formal.py <share_code> **跑通**（--strict exit=0，★ lexiconUnresolved=[]，
  ★ 对齐率 100%/100%）；★ ★ 演练前**它不透传 --strict**（★ 已加）；
  ★ ★ **它只出转换+扫描产物**（★ 不出 pob2_output.json）-> ★ G7 仍红，★ 必须补跑 run_build + verify_all。
  ★ ★ 三个词典脚本**没有 --help**（★ 没有 argparse）-> ★ 传 --help 会**真的执行重建**并改 git 跟踪的
  ★   ★ lexicon.json（★ 演练时已还原）；★ 演练时只想确认「脚本存在」-> ★ 别跑它们。

★ Step 2：★ run_all_tests.py 演练前是红的（★ 237 pass / 15 fail）-> ★ 根因全是**测试基础设施
  ★ 没跟上「角色目录」布局 + 我第一步的产物格式改动：
  ★   - test_bridge.py：REAL 未定义（NameError）+ Bridge() 没指向角色目录；T6 直接读扫描产物没兼容对象格式
  ★   - test_goal_driven.py / test_attribution.py：读 kit 根目录的旧静态 build_structure.json
  ★   - test_scan.py：deviation_flags 没传 structure（★ 且当前角色实测无偏差 -> count=0）
  ★ 修完 -> 293 pass / 6 fail；★ ★ 剩下 6 项**都是「前提失效」不是代码坏了**：
  ★   - 3 项 resolve_goal 模糊匹配（★ 词典里没有 TwisterX/sparkling/GrenadeX -> 兜底命中相似名）
  ★   - T7b/T13a 需要多组记录或已知偏差字段（★ 当前角色 count=0）
  ★   - bridge includeInFullDps 19/20（★ 全组扫描只覆盖 19 个组）
★ ★ **红项归类演练**：★ 把角色 char_data.json 的技能名改成不存在的（Twister -> TwisterX），
  ★   ★ 红项落在 **bridge + agent_api + goal_driven** 三层（★ 不是「structure 层」）-> ★ 归类表已改：
  ★   ★ 「先分数据变了 vs 代码坏了」要**在每一层里**做，★ 不能在 bridge 层就写死「代码坏了」。
★ 还原：★ char_data.json 已从备份还原（★ git status 干净）。
```

### 尾项收口记录（2026-12-08，★ 12 号之前）

```
★ resolve_goal 的三个「默默命中」（★ 真 bug，已修）：
  现象：★ "提升 TwisterX / sparkling / GrenadeX 伤害" 三者都返回
        target=组11(Twister) confidence=high needs_clarification=False
  根因：★ 不是相似度误判（★ _en_word_hit 的词边界是对的，★ twisterx 不命中 twister）；
        ★ 是**兜底路径**：★ resolve_goal 只判断「文本里有没有点名**词典里有的**技能名」
        （★ _named_skill），★ 于是「点了构筑里没有的名字」与「压根没点名技能」被混为一谈，
        ★ 一起掉进「通用 DPS/伤害目标 -> 主输出技能」兜底（★ 还标 confidence=high）。
  ★ 代码注释（L830-831）写的正是正确语义（★ 该澄清），★ 但**注释对、代码没实现**。
  修法（★ 确定性规则，★ 不调 LLM）：★ 新增「文本里点了像技能名的英文 token，
        ★ 但对不上任何技能组」-> ★ 走澄清（★ 不让通用兜底抢走）；
        ★ token 与技能名的比对用**词边界**（★ 复用 _en_word_hit 的规则）；
        ★ 通用词（dps/damage/dot/…）排除。
  修后：★ 三个输入都 -> ok=False kind=None needs_clarification=True；
        ★ "提升 Twister 伤害" 仍精确命中组 11（★ 没误伤）。

★ 6 项剩余红的逐项判断（★ 不是笼统的「前提失效所以不管」）：
  | 红项 | 前提 | 当前为什么不满足 | 改法 |
  |---|---|---|---|
  | T2b 候选带当前 DPS | ★ 扫描产物覆盖候选组（组3/4） | ★ 角色目录只有组 11 的限定组扫描 | ★ 前提检查 + **显式 SKIP**（★ 打印原因，★ 跑全组扫描后恢复）|
  | T12c 候选带当前 DPS | 同上 | 同上 | ★ 同上 |
  | T7b 组13 delta 降序 | ★ 组 13 的变体扫描记录 | ★ 限定组扫描没有组 13 记录 | ★ 同上 |
  | T13a 有变体命中已知偏差字段 | ★ 当前角色实测有已知偏差（count>0） | ★ count=0（★ panel_crosscheck 实测无偏差） | ★ 同上（★ 12 号后换有偏差的角色会恢复）|
  | bridge includeInFullDps 19 组 | ★ 组数与 pob2_output.groupFacts 一致 | ★ **测试写死了 19**，★ 产物已是 20 | ★ 改成**与产物自洽**（★ 读 groupFacts 的组数再断言，★ 不写死数字）|

### resolve_goal 的兜底分支盘点（★ 2026-12-08，★ 供 12 号后复查）

```
| # | 代码位置 | 触发条件 | 当前返回 | 风险 |
|---|---|---|---|---|
| 0 | L784-788 | 空输入 | ok=False / clar=True | 无 |
| 1 | L790-795 | WS_HINTS **且** CROSS_SET_HINTS 都命中 | unsupported_by_pob2（★ target=None）| ★ 措辞完整时才算；★ 只说 ws1 不触发（★ 已有对照用例）|
| 2 | L797-800 | 结构层产物缺失 | ok=False / clar=False | 无（★ 非 ok）|
| 3 | L819-830 | 技能名命中 | 唯一->high+target；★ 多候选->clar | 无（★ 正确路径）|
| 4 | L862-871 | **通用 DPS/伤害目标 -> 主输出** | ok=True / **high** / target=主输出 | ★★ 已被两次修复堵住：★ 英文名不存在（_token_named）★ + 中文名不存在（_cn_named）★★ |
| 5 | L872-881 | 面板关键词命中 | 唯一->high+panel；★ 多候选->clar | ★ 子串匹配固有（★ 如「护甲以外的」）；★ 对照用例已覆盖「不存在的面板属性」|
| 6 | L882-889 | 全不命中 | ok=False / clar=True（★ 列全部技能组）| 无 |

★ ★ 「兜底抢走语义」的三条路径与现状：
  1) ★ L862 通用伤害兜底：★ 英文技能名不存在 -> **已修**（_token_named，★ 确定性词边界）；
  2) ★ L862 通用伤害兜底：★ 中文技能名不存在 -> **已修**（_cn_named，★ 只在有指称词时判，★ 保守）；
  3) ★ L872 面板关键词：★ 只在关键词**真命中**时触发，★ 不存在属性名 -> 落 L882 澄清。
★ 对照测试：★ poe2-kit/test_resolve_goal_negative.py（★ 25 项断言，★ 覆盖 8 类输入）；
★ ★ 断言两条都要：★ 「必须澄清」**且**「没有默默命中（target 为 None 或 confidence 不为 high）」。

### BD 对照参考系诚实化（2026-12-08，★ 本轮）

★ **问题**：★ 顶层 `sample_size: 9766` 被所有维度共享，★ 但 defense/supports 的真实来源是「通用参考值」
（★ 样本远小于 9766）-> ★ `defense_ehp` 的 confidence 被标成 high，★ 属于**不诚实的置信度**。

★ **改法**：
- ★ 快照改成**每数据域独立** `sample_size` + `source`（★ archetype 9766 / defense 500 / supports 逐条）；
- ★ confidence **按该维度自己的样本量**算（★ >20 -> high；★ <=20 -> low + 「参考样本不足，谨慎对照」）；
- ★ `keystones` / `quest_rewards` **显式标 status**（★ 不可用时 `{status, reason, data:null}`），★ **不进 top_differences**；
- ★ 报告新增「**本轮对照覆盖**」清单（★ 哪些维度真对照过、★ 哪些缺）；
- ★ 任务奖励维度改为**真比对**（★ 取不到你的选择就标 unavailable，★ 不假装 available）。

★ **poe2db 天赋树不可离线获得**（★ PoB2 Data/ 无 TreeData；★ poe2-foundry 抓取脚本不在工作区）
-> ★ 真 Keystone 对照**待 poe2db 数据接入后启用**（★ 本轮标 unavailable + reason）。

### confidence 语义分层（2026-12-08，★ 本轮）

★ **问题**：★ 只按样本量判 confidence -> ★ 「同 BD 的 500 样本」和「通用参考的 500 样本」可信度一样；
★ Agent 看到 high 会以为是 Twister Gemling 的**真实中位数**。

★ **改法**：
- ★ confidence 改成**两维**：★ `source_type`（same_archetype / generic_reference / unknown）× 样本量；
  ★ 同 BD -> high/low，★ 通用参考 -> **medium**/low，★ 来源不明 -> low；
- ★ **medium 是独立语义**（★ 「有数据支撑但非精确同 BD」），★ 报告里必须显式写出来；
- ★ 每个差异项的 note **带来源限定**（★ 「非精确同 BD」「通用参考」），★ 不靠翻末尾；
- ★ `all_dimensions` 把 **Ascendancy** 与 **Keystone** 拆成两个 key（★ 一个是「没写对照逻辑」，★ 一个是「没数据源」）。

★ 样本量阈值（★ >20 / ≤20）**没变**，★ 只是多了一个来源维度；★ 没为凑 high 去动阈值。

### 形态级变体能力（2026-12-08，★ 本轮）

★ 边际收益扫描从「单槽位装备替换」扩到「**辅助组合替换**」与「**天赋节点增删**」：
- ★ `marginal_scan.py --support-swap "GROUP:REMOVE=ADD[:LV[:Q]]"`（★ 辅助组合替换）；
- ★ `marginal_scan.py --passive-toggle "ADD,REMOVE"`（★ hash 集合增删，★ 节点名一律拒绝）；
- ★ `--ids` 留空 = 只跑 CLI 指定的形态变体。

★ **不猜**：★ 辅助名不在词典 -> accepted=false + 「不在词典」；★ 重复 -> 「辅助重复」；
★ 超过 PoB2 上限（5）-> 「上限」；★ 节点名 -> 「当前只支持 hash 输入」；★ 已有节点 -> 「节点已存在」。

★ 天赋树**连通性不验证**（★ 需要 TreeData，★ 当前没有）-> ★ 只做 hash 集合增删，★ PoB2 接不接受由 accepted 判定。

### 差异项 ↔ 变体实测打通（2026-12-08，★ 本轮）

★ BD 对照层与形态变体实测层**接上**：★ 对照层说「某辅助非主流（3%）」，★ 同时能说「实测换掉它 ΔDPS -86 万」。

- ★ `compare_build_to_ladder()` 对**可实测**的差异项（★ 当前只有 support_non_mainstream -> support_swap）
  带 `measured_variant`（★ 从 records_full.jsonl 读）；
- ★ **只读**已有记录：★ 不触发 marginal_scan、★ **不猜替换目标**（★ 替换目标只能来自已有记录）；
- ★ 面板类差异（★ EHP / 四抗）-> measured_variant=null + 「不支持单变体实测（需组合扫描）」；
- ★ 可测维度但没有记录 -> measured_variant=null + 「未实测，可手动跑 marginal_scan.py --support-swap ...」。

### 显式实测入口 + prefer 语义（2026-12-08，★ 本轮）

★ `get_measured_variant()` 的多条命中取舍**语义写清**（★ prefer，★ 默认 best）：
- ★ `best`（默认）: max(delta_dps) —— 换掉后**损失最小 / 收益最大**那条（★ -50 万优于 -86 万）；
- ★ `worst`: min(delta_dps) —— 换掉后**损失最大**那条；
- ★ `magnitude`: max(abs(delta_dps)) —— **影响最大**那条。

★ 新增 `run_variant_measurement()`（★ **显式**发起一次实测）：
- ★ 替换目标必须由调用方指定（★ 缺 add 直接拒绝，★ 工具不推荐换什么）；
- ★ 走 marginal_scan.py（★ PoB2 计算口径不变），★ 记录写回 records_full.jsonl；
- ★ 返回 {ok, record, duration_seconds}（★ 实测约 24 秒）；★ 失败返回 {ok: false, reason}，★ 不阻塞。

★ Agent 流程（★ 见 skills/poe2-cn/SKILL.md 2.6）：★ 对照 -> **问用户换什么** -> 显式实测 -> 回读。

### 组合实测能力（2026-12-08，★ 本轮）

★ 变体构造从「单槽位 / 单辅助 / 单节点」扩到「**多项改动同时生效**」：
- ★ `marginal_scan.py --combined '{"changes":[...]}'`（★ 也支持 @文件路径）；
- ★ `build_combined_variant(char, changes)`：★ 每项复用单变体的拒绝条件；★ 任一被拒 -> 整个组合拒绝（★ reason 指出第几项）；
- ★ 组合上限 10 项变动；★ 记录带 `changes`（★ 改了哪几项）。

★ `run_combined_measurement(changes)`：★ 显式发起一次组合实测（★ 约 26 秒），★ 失败返回 {ok: false, reason}。
★ 对照层的防御类差异项（★ defense_ehp / defense_resist）现在能带回 combined 实测结果；★ 没有记录时
★ 标「需组合扫描，可手动跑 run_combined_measurement()」。

### 能力清单入口（2026-12-08，★ 本轮）

★ 新增 `capability_summary()`：★ Agent **一个入口**看清「能用什么、每个工具的边界、哪些维度不可用」。

- ★ 工具清单的 key 必须是 **agent_api.py 里实际存在的公开函数**（★ 不列不存在的工具）；
- ★ `unavailable_dimensions` 与 `data_boundaries` 从**实际产物**读取（★ ladder_snapshot.json + 工具层常量）；
  ★ **12 号后 Keystone / 任务奖励接上了，★ 清单自动反映**（★ 不用改代码）；
- ★ **只读不计算**：★ 不触发实测、★ 不读 records_full.jsonl、★ 不调 PoB2。
