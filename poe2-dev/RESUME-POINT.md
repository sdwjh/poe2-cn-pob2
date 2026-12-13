# RESUME-POINT.md —— 断点续跑入口

> 用途：额度或会话中断后，**换任意模型、任意会话**，读这一个文件就能接上。
> 只写状态与下一步，不写代码。维护这文件的几轮都没碰代码、测试或产物。

## 一、当前状态

| 项 | 值 |
|---|---|
| HEAD | 见 `git log -1`（不硬编码：文件在提交前写，提交后自身 hash 就会变，写死必然过期） |
| branch | `main` |
| ahead of origin/main | 0（工作区干净，已全部推送） |
| run_all_tests.py | 757 pass / 0 fail / 2 skipped（2 条是前提不满足的显式跳过，见第五节；网络用例 T10 仍跳过） |
| 体检判据 | 136 / 159 条判据全过；23 项有红项、共 93 条明细，全部是旧角色产物没更新或 char3 专属（1.0 新角色进来会自然变化） |
| pre-1.0.0 tag | 指向 `b4d0ded`（1.0 更新前最后一个绿状态，回滚锚点） |
| 其他 tag | `pre-2026-12-08` -> `78f4240`；`v0.1.0` -> `1e5feee` |
| 代码规模 | `poe2-kit/` 120 个 py 文件；`poe2-dev/` 27 个 md 文档 |
| 产物 | 在 `poe2-kit/data/roles/<角色>/`，gitignored，不进版本库 |

## 二、已完成（最近 12 个 commit）
| commit | 做了什么 |
|---|---|
| `430e367` | J2-13 护符声明 12 条与 J5-3 记录原因 4 条已处理：`POB2-NOT-MODELED.md` 新增第 7 节与 `flask_charm_effects` 对照表（19 条，其中 9 类未被 PoB2 建模，每条带 PoB2 源码依据，无一条需要标「待查依据」）；J2-13 判定改成逐条声明口径（每条效果必须有条目、not_modeled 必须有依据、标为 modList 的要与 `pob2_output.json` 的 modNames 对账）；扫描层与报告层给 Δ=0 的记录补原因（区分真 0 与没生效）；新增 `test_flask_declarations.py`（12 个断言）；既有两个 J2-13 用例改成逐条声明口径 |
| `ce06c00` | 体检脚本的测试计数解析改成取嵌套 JSON 的 `total` 块（之前误取第一个分组的 28 条） |
| `cc4316c` | 1.0 数据对齐：刷新国服官方快照；新增 `build_stat_templates.py` 重建 stat_templates（7600 到 8134 条，累加策略，1.0 改写的 636 条国服文案与旧文案并存，旧样本仍能翻译）；105 条当前版本已无此 stat 的历史兼容条目打 legacy 标记并排除出版本对齐统计；base 对照补 1 条、剔除 11 条陈旧条目；词典闸门全绿（base 1773/1773、rune 305/305、unique 437/437、gem 561/561、gem_skill 400/400）；旧样本重跑转换器逐字段一致 |
| `0f0c0b5` | 1.0 武器组与树版本对齐（`activeItemSet.weaponSet` 改为数值型）、新增 `health_check.py`、新增 `ALIGN-1.0-DATA.md` 六步 runbook |
| `24a008c` | 1.0 树节点 ID 提取（1.0 只有 tree.lua，5422 个节点；0_1 到 0_5 的 lua 与 tree.json 交叉验证一致）、写 `ENGINE-UPGRADE-1.0.md`、修两处既有 CI 子集红 |
| `1fe4e92` | 引擎补丁脚本改成幂等（连跑三次结果一致） |
| `8065cec` | PoB2 引擎升级到 1.0（dev 分支 2026-12-11，207 个文件按 Git blob sha 校验替换，含 1.0 天赋树）；新增 `engine_data.py`（两代数据格式兼容解析）与 `apply_engine_patches.py`（补丁可重放） |
| `2e77169` | 三处修复：消融失败原因折成一行（报告里不再嵌原始 traceback）、主输出 DPS 为 0 时结构层 confidence 降 low、DPS 行格式容差 |
| `3cc63fa` | 引擎升级清单（PoB2 dev 分支与本地引擎逐文件 Git blob sha 比对，产出三张清单）、J1-10 与 J2-11 与 J4-6 三条判据转绿 |
| `c635515` | 新增 J1-10、J2-11、J4-6、J4-9 四条判据与可执行核验 |
| `88c4538` | 目标模式报告补齐普通模式有、目标模式缺的 12 组小节 |
| `6612c68` | 新增 J4-8（报告里的每个数字都要能追到某个产物字段）与 J5-3（Δ 全为 0 的批次必须写明是真 0 还是没生效） |
## 三、待办

增删待办条目时，同步改对应小节的标题条数。

### 低优先级（现在能做，不依赖外部条件；共 4 条）
1. **「不完整」类悬空注释**。全仓 `不完整` 多为「口径不完整」这类正常表述，真正半成品信号少；建议逐文件扫一遍 `暂未/尚未/先不/暂缓` 与 `#` 注释里的说明性 TODO，确认哪些是真没做完、哪些是设计意图，写清结论。相关线索：`pob2_adapter.lua:517`（机制判断尚不完整，先不启用猜测性注入）、`marginal_scan.py:802`（闪避第 4 条根因待定案）。
2. **except 吞异常的统一约定**（待评估是否需要，非必须）。`poe2-kit/` 下 `except Exception` 共 233 处、覆盖 69 个文件，多数是「只读工具不抛异常」的有意设计，不该一刀切改。复盘已把最值得改的三处修掉（`get_improvement_candidates` / `get_variant_records` / `get_pareto`：产物存在但 JSON 坏时返回 `status=corrupt` 加 reason，不再抛异常）。剩下的是长尾：`_ladder_read_json` / `_measured_variants` 这类静默返回空字典或 None 的读取点，量级大、收益低，逐个决定是留痕还是明确标注为「读不到就当没有」需要先想清楚约定，否则改出来的是噪声。真要做，一次只做一两个读取点并配测试。
3. **异常原文不许进用户可见输出（traceback 那一类）**。原始 traceback 已在 `2e77169` 折成一行，kit 里也没有 `format_exc`，但异常原文（`str(e)`）还散在 25 个文件 59 处直接拼进 `reason` 与 `unresolved_reason`（例如 `agent_api.py:275`）。建议定一条统一约定：用户可见的 reason 只留一行摘要，异常细节留在产物文件里，再逐处核对。
4. **验收日志补多候选澄清场景**（J4-9 判红）。`agent_qa_log.md` 里没有「目标命中多个组 -> 模型只提问不给数」这一段，多候选时的交互没有被验收过。

### 等外部条件（现在做不了；共 10 条）

| 事项 | 卡在哪 |
|---|---|
| 1.0 角色的 share_code | 已拿到一个开荒角色的码并跑过转换器（样本在 `samples/poe2-cn-wegame-1.0`）。runbook 步骤 4 已完成，步骤 5 与步骤 6（重算产物与报告、体检）等下面三条解决后再走 |
| 蒙坦特剑：1.0 新增剑基底的中文名 | 英文名已查到：**Montante**。GGG base id 是 `2HSword13`，poe2db 的 `/us/Two_Hand_Swords` 清单里该 id 的链接指向 `/us/Montante`，`/us/Montante` 与 `/cn/Montante` 双向确认，`/cn/Montante` 的标题就是「蒙坦特剑」。基底属性：物理 67-100、暴击 6.5%、攻速 1.15、隐含 15 到 20% increased Area of Effect for Attacks、需求 56 级 64 力 46 敏（线上装备的 86-129 / 暴击 6.50% / 攻速 1.40 正好是这组基数值加上本地词缀，已逐项核对）。词典已补进 `base_types_cn_en.json`（转换器基底映射 17/17，`lexiconUnresolved` 已空）。**但 PoB2 1.0 的引擎里没有 Montante**（`Data/Bases`、`Data/Uniques`、`Modules`、`Classes` 全库 0 命中），所以基底属性对不上、PoB2 仍认不出这个基底，**等引擎更新**；另外 `build_maps.py --target base` 重建时这条会被冲掉（它按 PoB2 的基底清单爬），要改成稳定来源 |
| Evasion 到混沌那条词缀 | 英文原文已查到：`(40 到 50)% of Evasion Rating also grants Chaos Damage reduction`，GGG stat family 是 `PercentEvasionRatingAppliesToChaosDamage`，出自 1.0 新传奇 **Duskblight**（`/us/Duskblight` 的标题是 Duskblight Bold Sabatons，`/cn/Duskblight` 的标题是「幽暗凋零 光鲜战靴」）。PoB2 的 `Modules/ModParser.lua:2626` 只有护甲那一支（`armour also applies to (%a+) damage`），**缺 Evasion 那一支**（`PercentEvasion` 在全库 0 命中），所以补词典也没用：PoB2 1.0 的 `Data/Uniques` 里也没有 Duskblight 这个传奇，**需要引擎更新才能解析** |
| 1.0 角色少 11 个天赋节点 | PoB2 的 1_0 树（5422 个节点）里没有 14354、17386、22820、34570、46213、49123、49308、52660、55625、61963、64768 这 11 个国服已在用的节点。判定口径已改成多数命中（treeVersion 现在正确返回 1_0），但这 11 个节点仍要等 PoB2 引擎更新 |
| 四条已知偏差要重新定案 | life +218 / fireResist +11 / dex −10 / evasion −3005。1.0 改了机制，可能不再成立或数值变了。按 `VERSION-UPGRADE.md` Step 4.1 的 8 条复查清单逐条查（查根因是否还成立，不是查偏差数值） |
| evasion 根因定案 | 只测到「国服闪避 = PoB2 闪避 × 1.30」在 poe2-cn-wegame 一个角色上成立；按 `HARD-CONSTRAINTS.md` 第 6 节，必须在**目标角色上做受控实验**定位，跨角色比较不能替代 |
| CN 侧改名对齐 | EN 侧 6 条改名已入库，CN 侧新名要等新样本确认；现标注 `cn_pending_new_sample` 与 `cn_unknown` 两态 |
| 精度测试 | 等 1.0 数据层与引擎都到位后，才能测「偏差是否稳定在可接受范围」 |
| support_swap 的 ΔDPS 恒为 0 | 根因是变体构造只写 `{"name": "SupportGem"}` 空标记，缺效果类别、`SupportGemCategory`、`Reservation` 三项，PoB2 施加不了效果。当前用记录与报告的标注挡住误读，但拿不到真实数值。修它要按 GGG 静态数据补这三项，属于数据管线，等 1.0 数据对齐之后再做 |
| char2 的消融数据两层不一致（P4） | 根因已查清：国服样本的 GetSkills.json 只给 18 条技能，而 PoB2 侧有 20 组（Spear Stab 占两组），char_data.skills 少了 2 条 -> 组 19/20 解析不到 char_data 技能下标 -> 慢路径中断 -> 批量阶段的记录追加没执行 -> 记录层没有 abl_ 记录。修它要补转换层的同名技能映射，属于数据管线，等 1.0 数据对齐时一起看 |
### 已知行为（确认过，不是缺陷；共 1 条）

- char3 的「The Stars Answer」占两个组（组 1 与组 9，都标 role=utility），且主输出 DPS 为 0。根因已查清：char3 的 all_skill_dps.json 是旧版裸数组格式且只有 1 行（扫描产物没跑全）。已修两处：主输出 DPS 为 0 时 confidence 降 low 并写明原因（原来标 high 与 unresolved_reason 自相矛盾）；判据脚本读 all_skill_dps 的行时兼容裸数组与 {rows:[...]} 两种格式（原来在旧产物上直接崩）。仍是预期行为：resolve_goal 对它正确返回 needs_clarification（目标技能命中多个组，不自动选），下次接续看到 char3 的报告时，不要把它误判成目标定位失败

## 四、下次从哪接

1. 读这个文件。
2. 跑一次基线确认环境没坏：

   ```bash
   cd poe2-kit && python run_all_tests.py
   # 期望 757 pass / 0 fail / 2 skipped
   ```

   若计数不同，先 `git log --oneline -5` 与 `git status` 确认工作区状态，再判断是环境问题还是基线变了。
3. 1.0 角色的 share_code 已拿到并跑过转换器（样本在 `samples/poe2-cn-wegame-1.0`，产物在 `poe2-kit/data/roles/poe2-cn-wegame-1.0`）。前一轮修了两条：quest 61 的映射表补了一条精确条目（`quest_stats_cn_en.json`），`detect_tree_version` 改成多数命中且领先第二名（1.0 角色 102 个 hash 落位 91 对 67，现在正确返回 1_0）。这一轮又查清了两条外部数据：蒙坦特剑的英文名是 Montante（已补词典，`lexiconUnresolved` 已空，未对齐只剩 Evasion 到混沌那一条词缀），Duskblight 的英文原文是 `of Evasion Rating also grants Chaos Damage reduction`。剩下的卡点只有一个：**PoB2 1.0 的引擎数据比国服 1.0 旧**（缺 Montante 基底、缺 Evasion 到混沌那一支解析规则、缺 Duskblight 这个传奇、1_0 树少 11 个节点），要等引擎更新。步骤 7 仍会崩，所以重算产物与报告、体检这两步先不做。
4. 动手前的硬约束（每轮都适用）：不碰数据管线、不拉网络、不发 release、不跑 run_e2e、不重建产物、不查 evasion ×1.30 来源、不改 DEVIATION_SIGNATURE。产物在 `poe2-kit/data/roles/<角色>/`，是 gitignored 的运行产物。
### 常用入口

| 目的 | 命令 |
|---|---|
| 全量测试 | `python poe2-kit/run_all_tests.py` |
| 跨角色回归（会重建产物，慎跑） | `python poe2-kit/regress.py --sample <角色名>` |
| 单角色产物目录解析 | `python poe2-kit/test_paths.py` 相关函数，或设 `POE2_DATA_DIR` |
| 升级前自检 | `python poe2-kit/upgrade_check.py` |
| 1.0 升级清单 | `poe2-dev/VERSION-UPGRADE.md` |
| 偏差证据链 | `poe2-dev/DEVIATIONS.md` |
| 硬约束 | `poe2-dev/HARD-CONSTRAINTS.md` |
| 判据清单 | `poe2-dev/JUDGE-CRITERIA.md` |

## 五、本轮两项确认（2026-12-11）

只做确认，没改代码、没改测试、没重建产物、没拉网络。下次接手不用重做这两项。

### 5.1 skipped 从 4 降到 2 的原因

`run_all_tests.py` 的计数规则是逐行扫子进程输出，行首空白 strip 后以 `SKIP ` 开头的行每行算 1 个 skipped。全量套件里只有两处 SKIP 输出点：`test_agent_api.py` 的网络用例 T10，和 `test_goal_driven.py` 的 `skip()` 辅助函数（有 4 个调用点）。

| 用例 | 状态 | 原因 |
|---|---|---|
| T10 `--share` 网络 smoke | 仍跳过 | runner 未带 `--include-network` 时给 `test_agent_api.py` 传 `--offline` |
| T7b 组13 delta 降序 | 仍跳过 | 目标扫描记录 `scan/records_goal_skill_dps.jsonl` 里组 13 相关记录为 0 条，需要跑一次针对组 13 的目标扫描 |
| T2b 候选带当前 DPS | 从跳过转为通过 | 前提是扫描产物覆盖候选组 3 与 4 |
| T12c 候选带当前 DPS 供用户选 | 从跳过转为通过 | 同上 |

转成通过的原因是产品前提恢复了，不是跳过判断失效：`agent_api._group_current_dps` 走桥接层读角色目录的 `all_skill_dps.json`，候选组没有 DPS 行就返回 None。编排把角色目录重算成 `mode=full`、覆盖组 1 到 20 之后，前提就满足了。跳过信息里本来就写着恢复方式：「跑全组扫描后恢复」。`test_goal_driven.py` 的跳过判断本身没有改动过。

数字守恒：基线 699 pass + 4 skipped = 703 条断言，现在 702 pass + 2 skipped = 704 条。差额 +1 是 `test_agent_qa.py` 新增的 Q2A1 断言（各武器组 Δ 之和等于 `affectedDeltaDps`），另外 +2 是 T2b 与 T12c 从跳过转为通过。没有任何断言被删。

### 5.2 市场快照文件已提交

`poe2-kit/data/market_cn/` 下的 JSON 是词典与数据源，不是产物，应该提交，不该 gitignore。

- `.gitignore` 从未出现 market 或 snapshot 相关条目，`git check-ignore` 也确认这两个文件未被任何规则覆盖
- 仓库约定是「词典等源文件仍被跟踪，只有运行产物才 ignore」，同一目录下的 `lexicon.json` / `cn_en_map.json` / `stat_i18n.json` / `data/scan/candidates.json` 都是跟踪状态
- `market_candidates.py` 用 `data/market_cn/stats.json` 反查 GGG stat id 的中文名，缺了它市场候选出不来描述
- `verify_market.py` 没有官方快照时直接跳过市场权威校验
- README 的「产物不进仓库」清单里没有 market_cn，README 也没有把它当数据源章节，说明它一直属于仓库的一部分

本次刷新（commit `3c181d2`）的内容：`stats.json` 新增 1 条 crafted 词条「配置 刚毅决心」，另有 8 个组条目集合完全相同、只是上游返回顺序变了。`items.json` 的 `weapon` 组 488 条也是集合相同、顺序不同。条目顺序没有规范化，那要改 `market_cn.py` 的落盘逻辑，属于数据管线范围，留到以后处理。


## 六、复盘结论（2026-12-10）

做了一轮只读复盘（不改代码、不跑管线），查出六项不一致，**已全部修完，无遗留**。
下次接手**不用重做这轮复盘**。

| # | 查出什么 | 修在 |
|---|---|---|
| 1 | `build_structure.py` 的 `ws_usage.known_deviations` 写死三条（life/fireResist/dex），但 `source_tool` 标着 `get_known_deviations()` —— 常量冒充实测来源，实测四条时它就少一条 | `529d6b9` 改成从实测的 `known_deviations` 派生，与顶层同源 |
| 2 | `test_goal_driven.py` 的 T13b 只校验三个字段，与 T13c 的四字段集合不一致，闪避侧的标注格式不会被校验 | `529d6b9` 补上 evasion |
| 3 | `get_improvement_candidates` / `get_variant_records` / `get_pareto` 读产物没有 try，文件存在但 JSON 坏时直接抛异常；catalog 只承诺了「缺产物 -> 标注未扫描」，损坏分支没覆盖 | `78f5b30` 损坏时返回 `status=corrupt` 加 reason，缺产物行为不变 |
| 4 | 本文件自己的 HEAD 写死 hash，但文件在提交前写、提交后自身 hash 就变，写死必然每次都过期 | `529d6b9` 改成「见 `git log -1`」 |
| 5 | `agent_api.py` 与 `build_panel.py` 动态发现角色目录失败时，兜底落到写死的 `poe2-cn-wegame`，那个目录可能根本不存在 | `78f5b30` 去掉兜底，找不到就明确报错 |
| 6 | `_CATALOG` 里 `mark_tool_used` 与 `status_snapshot` 的描述仍按「写死 tool_usage.json」写，与上轮改成运行期解析的实际行为不符 | `529d6b9` 描述同步到「运行期解析的路径」，并补 `data_state.tool_usage_status` 的四值说明 |

另外确认过的（无需再查）：

- 「三条已知偏差」在 `ADAPTER-STATE.md` 与 `test_scan.py` 的两处命中都是对的：前者说的是「上游那三条」、本仓库是四条；后者说的是合成测试样本只放三条。不是残留。
- 四条偏差的口径一致：`DEVIATION_SIGNATURE`、T13c 断言、`build_structure.py` 顶层 known_deviations、`pob2_bridge.py` 的 note、`DEVIATIONS.md` 的数值（+218 / +11 / -10 / -3005）全都对得上。
- 没有真正的半成品注释：`pob2_adapter.lua:517`（A7 机制注入停用的受控实验结论）和 `marginal_scan.py:802`（闪避根因待定案的说明）都是决策记录，不是待实现的坑。

复盘新增的回归保护：test_agent_api.py 的 T11 组（7 条断言），覆盖第 3 项和第 5 项。


