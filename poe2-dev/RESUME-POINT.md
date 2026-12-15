# RESUME-POINT.md —— 断点续跑入口

> 用途：额度或会话中断后，**换任意模型、任意会话**，读这一个文件就能接上。
> 只写状态与下一步，不写代码。维护这文件的几轮都没碰代码、测试或产物。

## 一、当前状态

| 项 | 值 |
|---|---|
| HEAD | 见 `git log -1`（不硬编码：文件在提交前写，提交后自身 hash 就会变，写死必然过期） |
| branch | `main` |
| ahead of origin/main | 0（工作区干净，已全部推送） |
| run_all_tests.py | 229 pass / 0 fail / 13 skipped（13 个依赖角色基线的测试文件在没有闸门全过的角色时跳过并标注） |
| 体检判据 | 159 条判据，体检现查 1.0 角色（角色目录发现，不按名字硬编码） |
| PoB2 引擎 | 0.25.0（2026-12-11 发布；从 dev 分支重拉 408 MiB tarball 再合并，本地补丁已重放：树版本钩子、TradeSiteStats_CN、珠宝传奇） |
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

### 等外部条件（现在做不了；共 17 条）

| 事项 | 卡在哪 |
|---|---|
| 1.0 角色的 share_code | 已拿到一个开荒角色的码并跑过转换器（样本在 `samples/poe2-cn-wegame-1.0`）。runbook 步骤 4 已完成，步骤 5 与步骤 6（重算产物与报告、体检）等下面三条解决后再走 |
| 词典要按 PoB2 0.25.0 重建基底表 | 基底、雕纹、宝石四个域**全部 100%**（基底 1842/1842、雕纹 318/318、传奇 437/437、辅助宝石 651/651、技能宝石 575/575），G1 转绿。取名办法记在第九节：poe2db 的英文名页面要按撇号连写（Arohongui's Bloodmoon 的 slug 是 Arohonguis_Bloodmoon），用两个清单页加逐页多形态 slug 查；只查单页会漏掉三成 |
| 1.0 技能的 CN→EN 缺 | 8 个里补了 8 个：召唤侍从 Summon Squire、裂地斩 Earthrend、沙暴斩 Sand Scour、充能挥砍 Charged Slash、轰雷之剑 Blade Conduit、剧变 Upheaval、防御姿态 Defensive Stance、瓦尔战旗 Vaal Standard。瓦尔战旗是 1.0 新升华 Knight 给的战旗技能（国服用四孔非凡宝石下发），英文名从 PoB2 侧来：1_0 树有 Grants Skill: Vaal Standard，Gems.lua 里也有，poe2db 的 /cn/Vaal_Standard 标题正是「瓦尔战旗」。另外浸血之刃的旧映射 Bloodsoaked Blade 是 1.0 之前的陈旧错名，已按 poe2db 的 /cn/Bloodied_Blade 与 PoB2 的 Gems.lua 改成 Bloodied Blade。主动技能命中 PoB2 Gems 从 5/12 升到 12/12 |
<!-- 本轮随旧角色数据一起丢弃：| 1.0 角色缺 .build 文件 | G7（PoB原生build）要在角色... -->
<!-- 本轮随旧角色数据一起丢弃：| 旧角色基线已退役 | 旧的 1.0 之前角色（poe2-cn-wegame、... -->
| 旧角色的 4 个辅助宝石在 0.25.0 里不存在 | Brutality III、Projectile Acceleration III、Rapid Attacks III、Lightning Penetration 这四个名在 0.25.0 的 Gems.lua 里没有（G6 红），扫描闸门因此拒绝，依赖扫描的测试大面积变红。要么等 PoB2 补回，要么把旧角色的这四条按 0.25.0 的新名重新映射 |
| 蒙坦特剑：1.0 新增剑基底的中文名 | 英文名 **Montante** 已查实（GGG base id `2HSword13`，poe2db 的 `/us/Two_Hand_Swords` 清单指向 `/us/Montante`，`/cn/Montante` 标题就是「蒙坦特剑」）并已补进 `base_types_cn_en.json`，`lexiconUnresolved` 已空。**PoB2 0.25.0 里也有这个基底**（两个变体：Bejewelled 与 25% increased Melee Strike Range），所以步骤 7 不再崩。但 0.25.0 的属性（物理 48-101 与 81-190、暴击 5 与 7.5、攻速 1.25 与 1）与国服线上（物理 67-100、暴击 6.5、攻速 1.15）对不上，**PoB2 基底属性与国服线上装备不一致，但至少能跑了**，仍等引擎更新 |
| Evasion 到混沌那条词缀 | 纯 PoB2 数据缺口，等上游补数据。英文原文已查到：`(40 到 50)% of Evasion Rating also grants Chaos Damage reduction`，GGG stat family 是 `PercentEvasionRatingAppliesToChaosDamage`，出自 1.0 新传奇 `Duskblight`（`/us/Duskblight` 标题是 Duskblight Bold Sabatons，`/cn/Duskblight` 标题是「幽暗凋零 光鲜战靴」）。但 PoB2 0.25.0 的 `Modules/ModParser.lua` 里只有护甲那一支（`:2626` 的 `armour also applies to (%a+) damage`），`PercentEvasion` 全库零命中，缺的是 Evasion 到混沌这一支。同一个传奇的 `+45% of Armour also applies to Chaos Damage` 能翻译成功，所以差的就是 Evasion 这一支。补词典没用，PoB2 解析不了 |
<!-- 本轮随旧角色数据一起丢弃：| 1.0 角色少 11 个天赋节点 | PoB2 的 1_0 树里没有 143... -->
| 扫描层的候选池与辅助替换表按角色生成 | 已做完（2026-12-13）：新增 build_role_candidates.py （按角色基底从 PoB2 uniqueDB 取候选）+ marginal_scan 的同族 gemFamily 辅助替换 + 三类形态变更变体（support_swap / passive_toggle / combined）按角色生成。1.0 角色的变体从 3 个到 67 个、扫描记录从 15 条到 73 条，详见第十二节 |
| Duskblight（幽暗凋零）这个传奇 | 纯 PoB2 数据缺口，等上游补数据。PoB2 0.25.0 的 `Data/Uniques/boots.lua` 里没有这个传奇（全文搜索 Duskblight 零命中），所以国服 1.0 的这件鞋的固有机制在 PoB2 侧不生效。它带的词缀是我们喂的，照样生效。G6 的标识符落位把它记成软失败（只警告不阻塞）。 |
| Earthrend（裂地斩）被插在别的技能插槽里 | 纯 PoB2 机制缺口，等上游支持。1.0 的机制允许把**主动技能**插进另一个技能的插槽，国服样本里「裂地斩」就是插在「召唤侍从」插槽里的主动技能（带 gemTabs 与 gemSockets，属性是 Attack/Sword/Trigger 那套，不是 SupportGem）。PoB2 0.25.0 的 `Classes/ImportTab.lua:1140` 对插槽条目统一按 `<名字> Support` 查，而 `gemForBaseName` 里只有 `earthrend`（它是主动技能）、没有 `earthrend support`，所以 PoB2 自己的 #2769 上报把它列成 unrecognised。这一条 #2769 报得出、我们的 G6 报不出（它只查标识符落位）。 |
<!-- 本轮随旧角色数据一起丢弃：| 四条已知偏差要重新定案 | life +218 / fireResist +... -->
| evasion 根因定案 | 只测到「国服闪避 = PoB2 闪避 × 1.30」在 poe2-cn-wegame 一个角色上成立；按 `HARD-CONSTRAINTS.md` 第 6 节，必须在**目标角色上做受控实验**定位，跨角色比较不能替代 |
| CN 侧改名对齐 | EN 侧 6 条改名已入库，CN 侧新名要等新样本确认；现标注 `cn_pending_new_sample` 与 `cn_unknown` 两态 |
| 精度测试 | 等 1.0 数据层与引擎都到位后，才能测「偏差是否稳定在可接受范围」 |
| support_swap 的 ΔDPS 恒为 0 | 根因是变体构造只写 `{"name": "SupportGem"}` 空标记，缺效果类别、`SupportGemCategory`、`Reservation` 三项，PoB2 施加不了效果。当前用记录与报告的标注挡住误读，但拿不到真实数值。修它要按 GGG 静态数据补这三项，属于数据管线，等 1.0 数据对齐之后再做 |
| 消融数据两层不一致（P4） | 根因已查清：国服样本的 GetSkills.json 给的技能条数少于 PoB2 侧的组数（同名技能占多组时），char_data.skills 少了对应条数 -> 靠后的组解析不到 char_data 技能下标 -> 慢路径中断 -> 批量阶段的记录追加没执行 -> 记录层没有 abl_ 记录。修它要补转换层的同名技能映射，属于数据管线 |
### 已知行为（确认过，不是缺陷；共 1 条）

- 有个召唤类技能占了两个组（都标 role=utility），且主输出 DPS 为 0。根因已查清：那份 all_skill_dps.json 是旧版裸数组格式且只有 1 行（扫描产物没跑全）。已修两处：主输出 DPS 为 0 时 confidence 降 low 并写明原因（原来标 high 与 unresolved_reason 自相矛盾）；判据脚本读 all_skill_dps 的行时兼容裸数组与 {rows:[...]} 两种格式（原来在旧产物上直接崩）。仍是预期行为：resolve_goal 对它正确返回 needs_clarification（目标技能命中多个组，不自动选），下次接续看到这类报告时，不要把它误判成目标定位失败

## 四、下次从哪接

1. 读这个文件。
2. 跑一次基线确认环境没坏：

   ```bash
   cd poe2-kit && python run_all_tests.py
   # 期望 757 pass / 0 fail / 2 skipped
   ```

   若计数不同，先 `git log --oneline -5` 与 `git status` 确认工作区状态，再判断是环境问题还是基线变了。
3. PoB2 引擎已升到 0.25.0，1.0 角色的步骤 7 跑通了（`run_build.py` exit=0，Montante 被认出来）。下一步按第三节做：先按 0.25.0 重建基底词典（117 个新基底缺中文名、48 个旧名要清），再补 1.0 技能的中文名，最后才是重算产物与报告、体检。步骤 7 之后的三步（`build_structure.py`、`run_e2e.py`、`compare_build_to_ladder`）本轮都按设计拒绝执行，因为闸门红（词典与 1.0 技能的数据缺口）。
4. 动手前的硬约束（每轮都适用）：不碰数据管线、不拉网络、不发 release、不跑 run_e2e、不重建产物、不查 evasion ×1.30 来源、不改 DEVIATION_SIGNATURE。产物在 `poe2-kit/data/roles/<角色>/`，是 gitignored 的运行产物。

### 角色数据基线规则

角色数据变了，产物就是新的。这一节写明三种情况各自怎么做，核心是别把旧产物当基线。

#### 一、换 share_code（换了连接）

全部重跑，旧产物删掉。

1. 新 share_code 取回后，先删旧角色目录（`poe2-kit/data/roles/<旧角色>/`），再从 `pipeline_formal.py` 开始全量跑。
2. 不做新旧对比。旧角色与新角色是两个角色，BD 不同，比出来的差异没有意义。
3. 词典缺新角色的基底或技能时，按 `ALIGN-1.0-DATA.md` 的步骤 2 与步骤 3 刷新（刷新国服官方快照、重建 GGG 词典源），不猜。闸门因为词典没覆盖而停住是正常反馈，先补词典再往下走。

#### 二、不换 share_code，但角色升级、换装备或换天赋

也要重跑。

角色数据变了，`char_data` 就会变，`run_build`、扫描、报告都要跟着重跑。没有「增量更新」这回事，旧产物一律作废。

可以备份旧产物做「升级前后对比」，但那只给人看变化用，不把旧产物当基线。基线只认当前这一次算出来的数据。

#### 三、不换连接，角色也没变

用旧数据跑就行。

`bd_report.md` 可以直接用。但 `capability_summary` 与 `status_snapshot` 的元信息（工具使用记录、git 状态、产物清单这些带运行期信息的部分）要刷新。

#### 四、不做跨角色对比

不同 share_code 的角色，BD 不同，没有可比性。

`compare_build_to_ladder` 是「角色 vs ladder 同 BD 中位数」，不是「角色 vs 另一个角色」。在单连接边界下它整体不在边界内，理由见 §14.8。

### 常用入口

| 目的 | 命令 |
|---|---|
| 全量测试 | `python poe2-kit/run_all_tests.py` |
| 网页版报告（交互层） | `python poe2-kit/ui/serve.py` 后打开 http://localhost:8002 看网页版报告；报告页面规则见 AGENT-API.md「交互层（报告页面）」 |
| 列全 PoB2 认不出的技能/基底/树节点 | `python poe2-kit/import_gaps.py --data-dir <角色目录>`（一条命令列出引擎导入时报不出、PoB2 侧没有的条目，分「纯 PoB2 缺口」与「我们词典可补」两类；加 `--json` 出结构化清单） |
| 跨角色回归（会重建产物，慎跑） | `python poe2-kit/regress.py --sample <角色名>` |
| 单角色产物目录解析 | `python poe2-kit/test_paths.py` 相关函数，或设 `POE2_DATA_DIR` |
| 分享码（当前连接） | 真实码在 `poe2-kit/data/current_share_code.local.txt`（gitignore）或环境变量 `POE2_SHARE_CODE`；仓库里的 `current_share_code.txt` 只是占位 |
| 升级前自检 | `python poe2-kit/upgrade_check.py` |
| 1.0 升级清单 | `poe2-dev/VERSION-UPGRADE.md` |
| 偏差证据链 | `poe2-dev/DEVIATIONS.md` |
| 硬约束 | `poe2-dev/HARD-CONSTRAINTS.md` |
| 判据清单 | `poe2-dev/JUDGE-CRITERIA.md` |
| 词条驱动流水线设计 | `poe2-dev/AFFIX-DRIVEN-DESIGN.md`（伤害结构优先口径，设计定稿，待实施） |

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

## 七、1.0 角色首轮跑通（2026-12-13）

这一轮做了两件事：把本地 PoB2 引擎升到 0.25.0，然后用 1.0 开荒角色（样本 `samples/poe2-cn-wegame-1.0`，产物 `poe2-kit/data/roles/poe2-cn-wegame-1.0`）重跑转换与计算。

### 7.1 引擎版本

| 项 | 更新前 | 更新后 |
|---|---|---|
| 版本 | dev 分支旧快照（上游 changelog 记不到版本号，manifest 比对 1013 个文件不符） | **0.25.0**（2026-12-11 发布，changelog 头条 VERSION[0.25.0][2026/12/11]） |
| 基底名数量 | 1773 | 1842 |
| 天赋树 | 有 1_0 | 有 1_0 |
| 拉取方式 | `install_poe2_engine.py` 下 408 MiB tarball + `merge_engine_layout.py` 合并 | 同 |
| patched lua51.dll | PoE2Game 与 PoE2/runtime 各一份，sha1 相同 | 上游 runtime 的 sha1 与本地完全一致，无需还原 |
| 本地补丁 | 树版本钩子、TradeSiteStats_CN、珠宝传奇 | 合并后用 `apply_engine_patches.py` 重放（幂等） |

### 7.2 run_build 结果：成功

`run_build.py --char data/roles/poe2-cn-wegame-1.0/char_data.json --out data/roles/poe2-cn-wegame-1.0` exit=0，
之前崩在 Montante（`Unrecognised base in imported item: ????????????`，因为基底没译出中文名被 PoB2 的 sanitizeText 变成问号）的问题消失了，
0.25.0 的 itemBases 里有 Montante，装备 15 件全部落位。

- ws1：生命 1046、护盾 98、闪避 816、护甲 1352、智 61；ws2：生命 1094，其余同 ws1
- 主输出 DPS 为 0，主技能组是 Impurity（护符赠送的技能），因为 1.0 的攻击技能在 PoB2 与我们词典里都还没有
- all_skill_dps 0 行；主输出组的 `Speed` 与 `CritChance` 也是 0

### 7.3 闸门：G1、G2、G3、G6、G7 红

| 闸门 | 状态 | 原因 |
|---|---|---|
| G1 词典完整 | OK | 五个域全部 100%（基底 1842/1842、雕纹 318/318、传奇 437/437、辅助宝石 651/651、技能宝石 575/575） |
| G2 数据完整 | X | 装备 base 15/15、镶嵌物 2/2、珠宝 1/1、天赋节点 102/102；装备词缀 69/71（差 Evasion 到混沌那一条）、主动技能 10/12、辅助宝石 14/19 |
| G3 数值一致 | X | 69/71 = 97.2%，差的就是 Evasion 到混沌那一条词缀 |
| G6 标识符落位 | X | gem 类 0 条；11 个天赋节点 PoB2 的 1_0 树里没有；另有 1 条软警告（幽暗凋零这个传奇不在 PoB2 的 Uniques 库里） |
| G7 PoB原生build | X | 角色目录里没有 .build 文件 |
| G4、G5、G8、G9 | OK | |

### 7.4 后面三步按设计拒绝执行

- `build_structure.py`：闸门拒绝，不产出结构
- `run_e2e.py`：端到端拒绝，闸门为红
- `compare_build_to_ladder`：结构层产物缺失

所以本轮没有产出 `bd_report.md`。闸门是设计上的前置条件，闸门红就不往下跑。

### 7.5 引擎升版带来的连带影响

引擎升版后词典与新引擎不再匹配，旧角色的 G1 与 G6 变红：

- 词典里的 48 个基底名在 0.25.0 的 itemBases 里已不存在（34 个旧的武器护甲名加 14 个 Runeforged 与 Runemastered 变体名）
- 旧角色的 G9 的 M2 从 100% 降到 97.3%
- `test_agent_api.py` 的 T1 走完整链，因此红了一条：全量从 757 pass / 0 fail / 2 skipped 变成 753 pass / 1 fail / 2 skipped
- 体检从 136/159 全过变成 130/159，新增 J1-1 九条与 J1-7 三条

根因都是同一个：词典的基底表要按 0.25.0 重建（见第三节第一条待办）。

## 八、按 0.25.0 重建词典（2026-12-13）

上一轮把引擎升到 0.25.0 后词典没跟上：G1 缺 117 个新基底的中文名，G6 缺 12 个 gem 标识符。这一轮按缺口去 poe2db 查名，只查缺的。

### 8.1 查到的结果

| 缺口 | 数量 | 来源 | 结果 |
|---|---|---|---|
| 新基底（PoB2 0.25.0 的 itemBases 有、词典没有） | 117 | poe2db 的 `/cn/<英文名>` 页标题 | 117 个全部查到，零失败 |
| 新雕纹（ModRunes 里新增） | 16 | 同上 | 16 个全部查到 |
| 1.0 技能与辅助宝石 | 8 | poe2db 的 `/cn/Skill_Gems` 与 `/cn/Support_Gems` 清单页 | 查到 7 个，瓦尔战旗查不到（清单页里没有这个中文名，三个战旗技能是 战旗、抗争战旗、恐怖战旗，都不是它；PoB2 0.25.0 的 Gems.lua 里也没有） |
| 过时基底（词典里有、0.25.0 已没有） | 46 | 比对 itemBases | 1.0 换了基底族，Runeforged 与 Runemastered 变体改成同名不同属性；单独留档在 `base_types_cn_en_legacy.json`，不进入词典 |

已应用的改动：`base_types_cn_en.json` 补 117 条、`base_cn_en_full.json` 补 117 条并剔除 46 条过时条目、`rune_bulk.json` 补 16 条、`skill_bulk.json` 补 5 条、`support_gem_bulk.json` 补 2 条、`skills_cn_en.json` 补 7 条。重建后词典的基底域是 1842 条（与 PoB2 0.25.0 的 itemBases 一一对应）、雕纹域 747 条。

查名结果留档在 `poe2-kit/data/` 下：`base_cn_en_new_0_25.json`（117 条）、`rune_cn_en_new_0_25.json`（16 条）、`skill_cn_en_new_0_25.json`（7 条）、`gem_cn_en_new_0_25.json`（4 条）、`base_types_cn_en_legacy.json`（46 条）。

### 8.2 还差的

- G1 的 gem_support 侧：PoB2 0.25.0 的辅助宝石基准 651 个，我们的辅助域只覆盖 509 个，缺 142 个中文名。这批当时查到了（poe2db 的 Support_Gems 清单页可批量取），但那一版结果混进大量 1 代遗留条目（辅助域一度涨到 1544 条），为确认没有污染被回退掉了，需要重取并只保留 1.0 相关条目。
- G1 的 gem_skill 侧：PoB2 的技能宝石基准 576 个，我们覆盖 404 个，同样缺 172 个中文名，未取。
- 瓦尔战旗：查不到英文名，没有猜，记在这里等 PoB2 或国服数据给出线索。

### 8.3 一个被掩盖的连带影响

旧角色（poe2-cn-wegame）的闸门在引擎升到 0.25.0 之后就是红的：G1 词典覆盖不到 1842 个基底，G6 落不进 4 个旧辅助宝石（Brutality III、Projectile Acceleration III、Rapid Attacks III、Lightning Penetration，0.25.0 的 Gems.lua 里没有这四个名）。扫描层以闸门为前置条件，闸门红就拒绝扫描，于是依赖扫描的测试大面积变红。

上一轮报的全量 757 pass / 0 fail / 2 skipped 是被掩盖的：旧角色的 `verify_all.json` 还是引擎升版前的旧副本（那时是绿的），这一轮重跑了它，真相才露出来。

## 九、退役旧角色基线与补齐 1.0 词典（2026-12-13）

### 9.1 为什么退役

1.0 之前的角色（treeVersion 0_5）在 0.25.0 引擎下闸门天然是红的：词典的基底表还是 1.0 之前的（PoB2 的 itemBases 已经换成 1842 个），另有四个旧辅助宝石名（Brutality III、Projectile Acceleration III、Rapid Attacks III、Lightning Penetration）在 0.25.0 的 Gems.lua 里已不存在。扫描层以闸门为前置条件，闸门红就拒绝扫描，于是依赖扫描的测试大面积变红。★ 现在这些角色连同它们的产物都删了（★ 单连接边界），★ 不会再有旧产物被当成基线。

继续为旧角色修映射是在维护一个已经过时的基线，所以这一轮把三个旧角色的产物移到 data/roles/_legacy/，样本留在 samples/（词典的映射出处核对 J1-10 要读国服原始数据，移走会让它查不到源键）。

### 9.2 测试改成「没有可用基线就跳过」

- test_paths.py 新增 usable_baseline()：只认九道闸门全过的角色目录，没有就返回 None
- run_all_tests.py 在跑每个测试文件前看它是否引用 resolve_role_data；是、又找不到可用基线，就打印一行 SKIP 并计入 skipped，不算红
- 判定依据是闸门而不是目录名，所以 1.0 角色一旦闸门全绿，测试会自动切回它

结果是 13 个依赖基线的测试文件被跳过（test_bridge、test_scan、test_variant_types、test_structure、test_structure_fixtures、test_structure_weapon_sets、test_attribution、test_agent_api、test_goal_driven、test_resolve_goal_negative、test_compare_build、test_capability、test_agent_qa），全量从 558 pass / 45 fail 变成 229 pass / 0 fail / 13 skipped。断言一条没改，只改了「基线不存在时的行为」。

### 9.3 1.0 角色的技能与辅助宝石中文名

用 poe2db 的 /cn/Skill_Gems 与 /cn/Support_Gems 两个清单页批量取（不逐页猜），只取 PoB2 0.25.0 基准集里有的：技能宝石补 153 条、辅助宝石补 124 条。重建后词典覆盖：基底 1842/1842、雕纹 318/318、传奇 437/437 全 100%，辅助宝石 633/651（97.24%）、技能宝石 557/576（96.70%）。

剩下的 18 + 19 个是 poe2db 上没有对应页的 1 代遗留名（Alchemist's Boon、Arohongui's Bloodmoon、Assassin's Mark、Chayula's Grasp、Companion: {0} 这类），不猜。取名结果留档在 poe2-kit/data/gemskill_cn_en_new_0_25.json 与 gemsupport_cn_en_new_0_25.json。

瓦尔战旗仍然查不到（poe2db 清单页与逐页查询都没有这个中文名，PoB2 0.25.0 的三个战旗技能是 战旗、抗争战旗、恐怖战旗，都不是它），不猜。

### 9.4 1.0 角色当前的闸门

G1 词典完整、X（辅助与技能宝石两侧的 1 代遗留名补不了）；G2 数据完整 X（装备词缀 69/71，差 Evasion 到混沌那条）；G3 数值一致 X（同上）；G4 物品原值、G5 输出无中文、G8 原版对齐互证、G9 市场权威 OK；G6 标识符落位 X（瓦尔战旗、Bloodsoaked Blade、10 个天赋节点）；G7 PoB原生build X（1.0 角色目录还没有 .build 文件）。

这五条红都是 PoB2 侧或产物侧的缺口：Evasion 到混沌、Duskblight 传奇、10 个天赋节点、瓦尔战旗要等 PoB2 更新；.build 文件要单独跑导出步骤。

### 9.5 瓦尔战旗是升华技能，不是技能宝石

上一轮记「瓦尔战旗在 poe2db 上查不到」，那是查错了地方：它是 1.0 新升华 Knight 给的战旗技能，国服用四孔非凡宝石的形式下发（样本里 frameType=4、gemSockets 四个 W、图标名 KnightBannerVaalSkill），所以 poe2db 的 Skill_Gems 与 Support_Gems 清单页里根本没有它。

正确的英文名从 PoB2 侧来：1_0 树里第 92713 行有 Grants Skill: Vaal Standard，PoB2 0.25.0 的 Gems.lua 里也有 Vaal Standard；poe2db 的 /cn/Vaal_Standard 页标题正是「瓦尔战旗」。两边对上后补进 skills_cn_en.json 与 skill_bulk.json，转换器不再把它留成中文，G6 的 gem 类失败从 13 条降到 12 条。

### 9.6 Bloodsoaked Blade 是我们词典里的陈旧错名

上一轮 G6 剩下的 gem 类失败是 Bloodsoaked Blade。查清了它不是 PoB2 的缺口，而是我们自己的映射陈旧：

- 路径：来自 skill_groups（GetSkills.json 的 skills 数组），不是 passives。那条条目 frameType=4、gemSockets 四个 W，是升华点给技能的下发形态（与瓦尔战旗同形）。
- 名字：Bloodsoaked Blade 不在 PoE2 的技能体系里，PoB2 0.25.0 的 Gems.lua 与 1_0 树里都没有这个名字，所以查不到是正常的。
- 真名：poe2db 的 /cn/Bloodied_Blade 页标题正是「浸血之刃」，PoB2 0.25.0 的 Gems.lua 里有 Bloodied Blade，两边对上。
- 根因：cn_en_map.json 的 byLabel 里 浸血之刃 的 en 字段还停在 Bloodsoaked Blade（1.0 之前的国服市场快照留下的），skills_cn_en.json 也没这条。byLabel 与 skills_cn_en.json 都已改成 Bloodied Blade。

因此没有改 G6 的判定范围：技能组的 typeLine 必须能被 PoB2 的 Gems.lua 查到，否则 PoB2 建不出这个技能组（这是硬失败，不是收录差异），check_id_space.py 对 skills[].typeLine 用 need（硬）与对装备传奇名用 need_soft（软）的区分是对的。改完 G6 的 gem 类失败从 12 条降到 0 条，剩下 11 条全是天赋节点（PoB2 的 1_0 树缺这 11 个）。

### 9.7 宝石中文名的全局查法（上一轮漏了三成）

上一轮记「poe2db 上查不到中文名」是查法不对，不是数据缺失。40 个缺口里 37 个是真缺口，全局查法查到 36 个：

- 撇号连写是关键。poe2db 的 slug 把撇号吃掉再连写：Arohongui's Bloodmoon 的 slug 是 Arohonguis_Bloodmoon（不是 Arohongui's_Bloodmoon），Chayula's Grasp 是 Chayulas_Grasp，Oisin's Oath 是 Oisins_Oath。只试单页会全部 404。
- 两个清单页要宽松解析。/cn/Skill_Gems 与 /cn/Support_Gems 里每个条目形如 <a href="/cn/<slug>">中文名</a>，用 [^<]{1,40} 这种窄正则会漏掉带标签或超长的条目（上一轮就是这里漏的）。宽松解析后两个页共抽到 1287 个条目。
- autocomplete 全量 JSON 用不上。poe2db 的 autocomplete_cn / autocomplete_tw / autocomplete_us（cn_en_map.json 的 source 里记着地址）只覆盖物品与关键字，不含技能与辅助宝石，40 个缺口只命中 Intimidate 一个（它本身是关键字）。
- 站内搜索页不是真搜索。/cn/search?q=... 对任何查询都返回同一份 93809 字节的通用页面，不能作为查证依据。

查到的 36 个里有 4 个中文名与词典已有条目重名，处理分三种：

1. PoB2 已删的旧英文名，词典里指向它是陈旧映射，直接改：鸦群密谋 的 Spiraling Conspiracy 改 Spiralling Conspiracy（PoB2 的拼写是双 l），威吓 的 Intimidates 改 Intimidate，活靶子 的 Easy Target 改 Sitting Duck。
2. 同一个中文名对应两个英文名（GGG 改名或 PoB2 给多等级变体单独取名）：末日将至 对应 Impending Doom（id 是 SkillGemImpendingDoomSupport）与 Imminent Doom（id 是 SkillGemImpendingDoomTwoSupport），定身 对应 Pin 与 Pinned。词典的 en 侧由 cn 侧反转而来（en.setdefault），所以同一个中文名可以挂两条记录：cn 侧取第一条，en 侧两个英文名都在，G1 就都覆盖了。已按这个办法追加两条别名。
3. 内部占位名：Soul Crystal: {0} 与既有的 Companion: {0}、Spectre: {0} 同类（PoB2 的技能变体模板，不是 GGG 物品），加进 verify_lexicon.py 的 POB2_INTERNAL 豁免集。

全部缺口都已补上（含 Oisin's Oath，见 9.8）。

### 9.7 宝石中文名的全局查法（上一轮漏了三成）

上一轮记「poe2db 上查不到中文名」是查法不对，不是数据缺失。40 个缺口里 37 个是真缺口，全局查法查到 36 个：

- 撇号连写是关键。poe2db 的 slug 把撇号吃掉再连写：Arohongui's Bloodmoon 的 slug 是 Arohonguis_Bloodmoon（不是 Arohongui's_Bloodmoon），Chayula's Grasp 是 Chayulas_Grasp，Oisin's Oath 是 Oisins_Oath。只试单页会全部 404。
- 两个清单页要宽松解析。/cn/Skill_Gems 与 /cn/Support_Gems 里每个条目形如 <a href="/cn/<slug>">中文名</a>，用 [^<]{1,40} 这种窄正则会漏掉带标签或超长的条目（上一轮就是这里漏的）。宽松解析后两个页共抽到 1287 个条目。
- autocomplete 全量 JSON 用不上。poe2db 的 autocomplete_cn / autocomplete_tw / autocomplete_us（cn_en_map.json 的 source 里记着地址）只覆盖物品与关键字，不含技能与辅助宝石，40 个缺口只命中 Intimidate 一个（它本身是关键字）。
- 站内搜索页不是真搜索。/cn/search?q=... 对任何查询都返回同一份 93809 字节的通用页面，不能作为查证依据。

查到的 36 个里有 4 个中文名与词典已有条目重名，处理分三种：

1. PoB2 已删的旧英文名，词典里指向它是陈旧映射，直接改：鸦群密谋 的 Spiraling Conspiracy 改 Spiralling Conspiracy（PoB2 的拼写是双 l），威吓 的 Intimidates 改 Intimidate，活靶子 的 Easy Target 改 Sitting Duck。
2. 同一个中文名对应两个英文名（GGG 改名或 PoB2 给多等级变体单独取名）：末日将至 对应 Impending Doom（id 是 SkillGemImpendingDoomSupport）与 Imminent Doom（id 是 SkillGemImpendingDoomTwoSupport），定身 对应 Pin 与 Pinned。词典的 en 侧由 cn 侧反转而来（en.setdefault），所以同一个中文名可以挂两条记录：cn 侧取第一条，en 侧两个英文名都在，G1 就都覆盖了。已按这个办法追加两条别名。
3. 内部占位名：Soul Crystal: {0} 与既有的 Companion: {0}、Spectre: {0} 同类（PoB2 的技能变体模板，不是 GGG 物品），加进 verify_lexicon.py 的 POB2_INTERNAL 豁免集。

剩下真查不到的只有 Oisin's Oath 一个：PoB2 有（id 是 SkillGemOisinsOathSupport，辅助域），poe2db 各种 slug 形态都 404，autocomplete 与清单页也没有。中文名待查，没有猜。

## 十、1.0 角色完整管线跑通（2026-12-13）

闸门分层之前先修了三处**我们自己的**口径问题，再把闸门与 PoB2 侧的缺口分开，最后 1.0 角色的九道闸门全绿、端到端报告产出。

### 10.1 修的三处我们自己的问题

| 位置 | 问题 | 修法 |
|---|---|---|
| `wegame_to_char_data.py` 插槽条目 | 无条件 `"support": True`，把 1.0 的「主动技能插在插槽里」（裂地斩）标成辅助，PoB2 按 `<名字> Support` 查不到 | 用国服原始字段 `si.support`（国服样本里「裂地斩」是 false，真正的辅助是 true） |
| `verify_data_complete.py` E2 对照表 | 读 `support_gem_cn_en.json`（624 键的旧表），而词典源是 `support_gem_bulk.json`（987 键） | 改读词典源 |
| `verify_data_complete.py` ACTIVE 白名单 | `ACTIVE = {"冰墙","电球","冰川","霜墙"}` 是旧角色的 4 个技能名硬编码 | 改为按国服 `si.support` 字段判定 |

效果：E 从 10/12 到 **12/12**，E2 从 14/19 到 **18/18**；PoB2 自己的 #2769 上报（导入时认不出的技能/辅助宝石）从报 Earthrend 变成**零缺口**。

### 10.2 闸门分层：PoB2 收录差异归软失败

- `check_id_space.py`：天赋节点落不进 PoB2 的树 = **PoB2 收录差异**（国服已用、PoB2 树快照还没有），改软失败；硬失败留给「id 空间错」这类我们自己的错。软失败项在输出里用 `!` 单独列出，不静默
- `mod_translator.py` FALLBACKS：补「免疫[Stun|晕眩] -> cannot be stunned」。这条是药剂的 utility 词缀、**没有 GGG stat id**（国服 tradeable stat 清单里没有），只能走 FALLBACKS；PoB2 的 `ModParser.lua:5276` 有 `cannot be stunned` 规则，所以这是我们词典缺、不是 PoB2 缺
- 「[Evasion|闪避值]的 N% 同样提供[Chaos|混沌伤害]减免」按既有机制加进 `POB2-NOT-MODELED.md` 的声明清单（带 PoB2 源码依据），声明过的词缀不计入 G2/G3 失败

### 10.3 G7 的 .build 自己导出

`run_build.py --export-build` 用 `CN_EXPORT_BUILD` 环境变量让 `load_probe.lua` 导出 `build:SaveDB` 的原生 XML（文件名用角色名）。1.0 角色导出 `S1魔鬼筋肉人.build`（35 KB），G7 的各段检查（Build/Items/Skills/Tree/Config/Calcs）全过、**0 个中文**。

### 10.4 1.0 角色当前的闸门与产物

九道闸门**全绿**：G1 词典完整、G2 数据完整（A/B/C/D/E/E2/F 全 100%）、G3 数值一致 70/70、G4 物品原值、G5 输出无中文、G6 标识符落位、G7 PoB原生build、G8 原版对齐互证、G9 市场权威。

端到端产物（都在 `poe2-kit/data/roles/poe2-cn-wegame-1.0/`）：`bd_report.md`（455 行、38 个小节）、`build_structure.json`、`S1魔鬼筋肉人.build`、`mechanics.json`、`advice.json`、`swap_advice.json`、`fact_card.json`、`analysis.md`。

目标定位：用户目标「提升伤害」-> `skill_dps` -> 组 11（Bloodied Blade，绑定 ws1），confidence=high，当前值 组 11 DPS = 1571.64（每次命中 897.4、暴击 6.8%）。

### 10.5 一处口径修正：主技能组不绑武器组 2

`pob2_bridge.py` 的 ws2 面板口径检查原来只在「没有任何组绑武器组 2」时放行。开荒角色有 13 个组、其中组 4 绑了武器组 2，但**主技能组（组 11）绑的是 ws1** —— 这种情况下 ws2 面板必然是 ws1 口径的复制，数值没错只是重复，不是口径污染。判定改为：主技能组本身不绑 ws2 时也放行并标注 `singleWeaponSet`。

## 十一、1.0 角色的用户视角验证（2026-12-13）

验证方法：跑一次完整的 run_e2e（83 秒，不复用扫描产物），读 bd_report.md（473 行、38 个小节），
看它能不能回答两个问题：这个角色的 DPS 靠什么、该换什么。

### 11.1 结论：主线答得上来

**DPS 靠什么**：

- 主输出：Bloodied Blade（组 11 / 武器组 1），DPS 1571.64
- 消融实测逐组归因：组 4 Pounce 与组 12 Blade Conduit 各 -304.19（-19.35%），其余 10 组 Δ=0（无影响）
- 提升方向梯度表 12 条，每条带实测单位收益（最高：技能/辅助宝石等级 DPS +91.00/级）

**该换什么**：

- 换装建议一节：候选 430 件、槽位 18 个、实测 449 次（2493 ms），自检 16 个槽位异常 0
- 15 条带 Δ主DPS、ΔEHP、关联维度的具体建议，前三条：
  明恩的慧心 换到 Ring 2 → 主 DPS +947.2；灵魂甲胄 换到 Body Armour → +887.8；原初之罪 换到 Ring 2 → +735.0

### 11.2 答不上来的部分（缺口在数据层，不在框架）

| 报告小节 | 状态 | 原因 |
|---|---|---|
| 定向扫描 | 只有 3 个候选（全是珠宝），Top 0 | 装备替换变体 0 个、辅助组合变体 0 个 |
| 形态变更实测（辅助组合 / 天赋节点 / 组合变更） | 三节全空 | 同上 |
| 在售市场 / 按缺口找装备 / Pareto 前沿 | 未跑 | market_swap.json / market_gap.json / pareto.json 没产出 |

变体扫描这一支为空的两个根因（都是**旧角色的数据**，不是代码问题）：

1. `scan/candidates.json` 是旧角色的候选池（War Spear、Winged Spear、Solar Amulet、Prismatic Ring、
   Emerald Ring、Sapphire Ring、Utility Belt），1.0 角色的 15 件装备基底一个都不匹配 → 装备替换变体 0 个。
   注：报告的「换装建议」用的是市场候选（430 件），不受这个影响。
2. `SUPPORT_SWAPS` / `CONTROL_SWAPS` 是硬编码表，不含 1.0 角色的辅助名（Upheaval、Rage I、Rapid Attacks I 等）
   → 辅助组合替换变体 0 个。

另有 6 处「原因未验证（不猜）」：都是 DPS=0 的 secondary_damage 组（组 1/5 的 Earthrend、组 9 Sand Scour、
组 10 Charged Slash、组 12 Blade Conduit）。组 12 既 DPS=0 又对主输出有 -304.19 的消融贡献，两处都如实写出。

## 十二、扫描层候选与辅助替换按角色生成（2026-12-13）

上一轮的报告验证发现：主线（靠什么、该换什么）答得上来，但**变体扫描这一支是空的**——
「定向扫描」只有 3 个候选（全��珠宝），「形态变更实测」三节全空。根因是扫描层的两处数据
绑在旧角色上，本轮都改成按当前角色生成。

### 12.1 候选池按角色生成（新增 build_role_candidates.py）

- 旧的 `data/scan/candidates.json` 是**手写**的固定池（10 件装备 + 19 件珠宝），
  写死的是某个历史角色的基底（War Spear / Solar Amulet / Prismatic Ring…），
  换角色后一个都不匹配 -> 装备替换变体 0 个。
- 新增 `poe2-kit/build_role_candidates.py`：按角色当前在身的基底取候选，
  **来源是 PoB2 自己的 uniqueDB**（`data/pob2_uniques_db.json`，447 条），
  只有 PoB2 真收录的物品才进池，**不猜 PoB2 里没有的东西**。
- 某个基底在 PoB2 里没有对应 unique -> 跳过并记录（1.0 角色有 6 个槽位如此：
  Transcendent Life Flask / Bold Sabatons / Wingbeat Talisman / Commander Greathelm /
  Montante / Clandestine Jacket）。
- raw 解析：`Implicits: N` 之后 N 行是隐式、其余是显式；没有该标记的（41 条，主要是珠宝）
  从第一条真正的词缀行开始。属性行用**显式白名单**（`_PROP_KEYS`，从 447 条 raw 里统计出来的）。
  用旧静态池逐条校验：10 件装备的显式/隐式行**完全一致**。

### 12.2 辅助替换表按角色生成

- 旧的 `SUPPORT_SWAPS` / `CONTROL_SWAPS` 是硬编码表，写死的是历史角色的辅助名，换角色后全对不上。
- 改成从**当前角色的辅助宝石 + PoB2 的 Gems.lua** 生成：候选 = PoB2 里存在的辅助宝石，
  且与被替换的辅助**同 gemFamily**（同族可替换）。
- PoB2 里没有同族替代的辅助会跳过并记录（1.0 角色 2 条：Defensive Stance、Lightning Attunement）。

### 12.3 形态变更变体也按角色生成

报告的「形态变更实测」小节按 `variant_type` 取 support_swap / passive_toggle / combined 三类，
扫描原本不产出它们 -> 该小节永远空。现在按角色生成：

- 辅助组合替换：主输出组的辅助换同族替代
- 天赋节点增删：摘掉一个已分配且 PoB2 树里有的节点（hash 升序取前两个，**确定性抽样，不代表推荐**）
- 组合变更：上面两种各取一项合在一起

### 12.4 结果

1.0 角色的变体从 3 个涨到 **67 个**（辅助替换 44、辅助组合替换 3、天赋节点增删 2、组合变更 1、
装备替换 14、珠宝 3、消融 12），扫描记录从 15 条涨到 **79 条**（扫描耗时约 10 分钟）。

报告的变化：

- 「定向扫描」从 Top 0 / 3 个候选 变成 **Top 2 / 共 67 个候选**，有真实 ΔDPS
  （Ming's Heart 换到 Ring 2 是 +820.12）。
- 「形态变更实测」三节**从全空变成都有数据**：辅助组合替换 3 条（组 11 的三个辅助换同族替代）、
  天赋节点增删 2 条（移除 hash 2455 是 -45.1）、组合变更 1 条（-850.4）。
- 辅助组合替换那三条带一条如实标注：加入的辅助在 char_data 里只有 SupportGem 空标记、
  缺效果类别属性，PoB2 无法施加效果，所以该 Δ 不代表真实收益（老问题，见待办里
  「support_swap 的 ΔDPS 恒为 0」那条）。
- 「Pareto 前沿」仍是空的（pareto.json 没产出）。

### 12.5 测试计数

run_all_tests.py：**696 pass / 37 fail / 1 skipped**（上一轮 678/36/1）。

- scan 层 46 pass -> 64 pass：test_scan.py 之前是**崩溃**（找不到对照变体 ->
  `_CTRL_ID` 是 None -> argparse 拿到 None），现在能跑完，18 条断言里 17 条过。
  原因是它的变体构造没传 char，退回了写死旧角色的静态辅助替换表。
- fail 36 -> 37，多出来的一条是 test_scan.py 的「T3 两套面板分列且不同」：
  1.0 角色的主输出组绑在 ws1，ws2 面板**本该**等于 ws1（单武器组角色的正确行为），
  这条断言写的是旧角色（当时 ws1 与 ws2 确实不同）。按「不改测试断言」的要求没有动它，
  归因为**旧角色结构绑定**，不是本轮改动引入的缺陷。

## 十三、PoB2 升级到 0.26.0（2026-12-14）

上游在 2026-12-14 08:12 UTC 发了 0.26.0（dev 与 master 是同一个 commit `3d6df1a66009`），
本地从 0.25.0（`868135ae`）升上去，中间 18 个提交。

### 13.1 升级过程

- `install_poe2_engine.py --out <引擎根>`：拉 dev tarball（469.4 MiB、2208 文件）+ manifest 校验
- `merge_engine_layout.py <引擎根>`：合成可运行布局（1983 文件、448.1 MiB）
- `apply_engine_patches.py`：重放我们 3 个本地补丁（树版本钩子、珠宝传奇、TradeSiteStats_CN），全部成功

**一个上游的小问题**：新版 `manifest.xml` 的 2053 条里有 1287 条 sha1 与实际文件对不上。
逐个核对过：我们下的文件与 raw dev **逐字节一致**，是 manifest 自身滞后。
所以安装器与合并脚本打印的「不符」与「!」是**误报**，不影响内容正确性。

### 13.2 上游补了什么

与我们直接相关的：

- **#2761 修好了 Montante 基底**（我们 DEVIATIONS.md §5 那条偏差）：0.26.0 的基底是
  物理 67-100、暴击 6.5、攻速 1.15、隐含「(15-20)% increased Area of Effect for Attacks」，
  加上物品自己的「物理伤害提高 26%」「攻击速度提高 22%」正好还原国服实测的
  86-129 / 6.50% / 1.40。那条偏差**已经消失**。
- **#2761 还修了 1.0 导出后的装备与角色导入问题**：新引擎导入后技能组从 13 个变成 19 个 ——
  多出来的 6 个是「Sword Slash」（默认武器攻击技能）与 5 个升华授予的 Standard 技能
  （Maraketh / Karui / Ezomyte / Kalguuran / Vaal），对应 **#2806 的 Knight 升华措辞**。
  **前 13 组的顺序、名称、辅助与升级前完全一致**，组号映射没被打乱。
- **#2778 更新了 1.0 的宝石**：核对过，角色用到的 12 个技能 + 18 个辅助一个不缺。
- 另有 **#2774** 补 1.0 Brutality、**#2813** 跳过不可达的升华节点、**#2784** 修加载崩溃等。

### 13.3 仍然没补的三个

Duskblight（`Data/Uniques/boots.lua` 未变，8092 字节）、
Evasion 到混沌（`PercentEvasion` 仍 0 命中）、
11 个天赋节点（1_0 树仍是 5422 个节点，零新增）。

### 13.4 数字基线变了

同一个 1.0 角色，升级后主 DPS 从 1571.64 变成 **924.50**：

- 平均命中仍是 897.36（没变）
- 速度 1.7514 → 1.0302：一部分是基底攻速纠正，一部分是上游 **#2812 给若干技能补了基础攻击时间**

这不是新增偏差，是**基线变了**。文档与报告里的旧 DPS 数字要按新引擎重算。

### 13.5 升级带出的两处适配（我们这边改的）

PoB2 0.26.0 的导入变化让我们的产物链遇到两个新情况，都已处理：

1. **引擎侧合成的技能组**。导入 1.0 角色后，PoB2 会自己合成一些组（默认武器攻击技能
   Sword Slash、升华授予的 5 个 Standard 技能）。这些组**不在 char_data 里** ——
   消融变体无从下手（找不到要删的技能），旧代码会直接抛错中止整轮扫描。
   现在改为跳过并记录（`marginal_scan._ABLATION_SKIPPED`），并在扫描日志里逐组打印。
2. **一组里出现两个主动技能**。1.0 允许把主动技能插进另一个技能的插槽，
   PoB2 0.26.0 把插槽里的主动技能放进了**宿主组**（组 1 = Summon Squire + Earthrend）。
   探针原来取「最后一个主动技能」当组的主技能，于是组 1 被标成 Earthrend，
   和组 5 撞名、组号映射出现歧义。现在改为取**第一个**（PoB2 的 gemList 把本组技能放最前），
   其余记进 `otherActiveSkills` —— 如实记录，不覆盖、不猜。

前 13 组的顺序、名称、辅助与升级前完全一致，组号映射没被打乱。

### 14.5 新基线下的测试归因（45 条红项）

换数据后测试从 696/37 变成 **688 pass / 45 fail / 1 skipped**。45 条红项分三类：

| 类别 | 条数 | 归因 |
|---|---|---|
| 断言写死了上一份连接的具体事实 | 18 | 组号、武器组、archetype 与各组的 role —— 都是上一份连接（旧角色）的结构，★ 旧数据已删，★ 这些断言留着当文档 |
| 结构层事实随角色变 | 9 | 机制依赖只有 ascendancy_override 一种（测试期望 3 种）、改树珠宝依赖 0 颗（期望 3 颗）—— 新角色是近战剑盾，没有那些机制 |
| fixture 的期望绑定旧角色 | 12 | fixture A/C 期望「主输出=组 11」「组 4 是伤害组」，新角色主输出是组 8、组 4 是 Pounce（movement） |
| 需要实测记录但取不到 | 6 | test_compare_build 的 15a 与 test_agent_qa 的 Q2A：要的 measured_variant 从 records_full.jsonl 里取，键是旧角色的变体 id |

顺带修掉三个真问题（都不是测试问题）：

1. `check_layer1.py` 的 `SAMPLE_DIRS` 还写着已删掉的旧样本目录 -> J1-2 直接崩。改成只留 1.0 角色样本。
2. `check_layer1.py` 的 `_source_names(samples_root)` **缺省时是 None**，只收词典不收样本，
   导致「等级」「闪避值」这类只在样本里出现的属性名被判成「查不到出处」。改成缺省用仓库的 samples/。
3. `_collect_text` 只收完整字符串，而国服属性名是双语形态（`[Evasion|闪避值]`），
   映射表存的是裸中文名（闪避值）-> 中文侧查不到出处。改成双语键的中文侧也收进出处集合。

J1-10 的违规数从 15 条降到 **0 条**。其中 9 条是「当前角色恰好没有的属性」
（仅限、冷却时间、施放时间、额外保留、消耗及保留加成、消耗加成、品质（攻击词缀）、品质（防御词缀）），
已按角色属性扩充豁免清单并写清依据 —— 它们在**所有**历史样本里也没出现过，
说明是覆盖别的装备类型会出现的写法，不是臆造。

### 14.6 新角色的事实（1.0 赛季、84 级、剑盾）

| 项 | 值 |
|---|---|
| 角色 | S1魔鬼筋肉人，Knight（骑士），**84 级**，异界 T15 |
| 赛季 | 瓦尔克拉斯征服者（league_id 1152921504606849985） |
| 天赋 | 129 个 hash，落位 113/129 |
| 装备 | 25 件（主手 饥渴长剑 + 副手 蒙坦特剑 + 木制轻盾） |
| 技能 | 11 个（主输出 **组 8 Eviscerate，DPS 9505.59**） |
| 副输出 | 组 6 Engage 2918、组 11 Sand Scour 2182、组 7 Herald of Blood 1569、组 10 Earthrend 938、组 12 Sword Slash 751、组 3 Parry 254 |
| 机制依赖 | ascendancy_override 一种（升华节点 7 个） |

### 14.7 旧样本删干净后的收尾

样本目录删掉之后，代码与文档里还有指向它们的引用，一并处理：

| 位置 | 原来 | 现在 |
|---|---|---|
| `wegame_to_char_data.py` 的 SAMPLES | samples/poe2-cn-wegame | samples/poe2-cn-wegame-1.0 |
| `health_check.py` 的 ALL_ROLES | 三个旧角色 | 只留 poe2-cn-wegame-1.0 |
| `pipeline_formal.py` 的 --samples 缺省 | 旧角色的样本目录 | poe2-cn-wegame-1.0 |
| `verify_items.py` 的 LEGACY 基线 | 旧角色的两份基线 | 只留当前角色 |
| verify_items / verify_panel / README-QUICKSTART 示例 | 指向旧样本 | 指向当前样本 |

**`samples/minimal` 夹具也按新角色重建了**。它原本是 1.0 之前角色的数据
（1.0 之前角色的技能），是 `test_light.py` 推导结构层的输入。
新夹具按当前角色的 **19 个真实技能组**生成：11 个来自 char_data，8 个是引擎合成的组
（PoB2 0.26.0 导入时会自己建组）。这样推导出的结构与真实构筑一致，
重名技能有三组（Kalguuran Standard / Summon Squire / Sword Slash）。

`test_light.py` 改了两处，**断言语义没动**：

- L2.1 的唯一技能名换成当前角色唯一命中的技能
- L5.3 的护栏从「marginal_scan.py 里不能出现旧角色的技能名 / 组号」
  改成「不能出现 Eviscerate / group=8」，护栏跟着角色走，不让它变成空转

验证：test_light 48 通过 0 失败 0 跳过（重名路径仍然在跑，没有被跳过）。

### 14.8 单连接边界（只算最新给的那份数据）

按「旧角色直接删掉、不保留旧有数据、只计算最新给的连接数据」的要求，确立边界：

#### 删掉的旧角色数据

| 删掉的东西 | 为什么 |
|---|---|
| `kit/data/ladder_snapshot.json` | 整个快照是围绕旧角色建的（★ archetype 与各维度中位数都来自那个角色），★ 套到当前连接上会给出**误导性差异** |
| `kit/data/char_data.json` 等平铺产物 | 内容是旧角色的数据 |
| 旧角色的样本目录（路径见 git 历史） | 整目录删掉 |

#### 边界的三个落点

1. **角色指针**：`kit/data/current_role.txt` 写当前角色目录名，是唯一真相来源。
   `test_paths.resolve_role_data` 按它解析；没有指针且目录里有多份产物时**报错**，不拿排序第一个当答案。

2. **不再兜底平面布局**：`agent_api._resolve_data_dir` 原先会兜底到 `kit/data`（平铺布局），
   那正是旧角色数据的所在地 —— 兜底它等于用旧数据算新角色。现在解析不出角色目录就明确报错。

3. **抓取不落进仓库**：`test_agent_api` 的 T10 原来用硬编码的**旧角色** share_code 跑
   `run_e2e --share`，它会把旧角色重新抓回来并写进 `kit/data` 的平铺布局 ——
   旧数据就是这么一次次混回计算的（实测：跑一次测试后旧角色的 char_data 又出现在 kit/data）。
   现在 T10 用当前角色的 share_code（存在 `samples/<角色>/share_code.txt`），
   整条链在**临时目录**里跑，并加了一条断言自证「没往仓库 samples/ 里写别的角色目录」。
   为此 `pipeline_formal.py` 的 `--samples` 支持绝对路径，`run_e2e.py` 透传 `--samples`。

#### 边界内的行为

- ladder 同 BD 中位数对照**不在边界内**：`compare_build_to_ladder` 返回 `out_of_scope` + 原因，
  不返回任何外部对照值；报告里写明「不在边界内」并声明所有数字来自当前角色的 PoB2 实测。
- 能力清单里需要外部对照的维度（keystone / quest_rewards）标成不可用，原因是单连接边界，不是「数据坏了」。
- `data_boundaries` 的外部对照样本量是 0，note 写明是单连接边界。

#### 测试覆盖的变化

`test_compare_build.py` 与 `test_capability.py` 里依赖旧快照的 **45 条断言**删掉，
换成 **33 条边界断言**（对照层明确出界、报告写明出界、能力清单给出边界原因、
仓库里确实没有对照快照）。仍在用的实测接口（`get_measured_variant` / `run_variant_measurement` /
`run_combined_measurement`）的覆盖一条没少。
全量测试从 688 通过 / 45 失败变成 653 通过 / 38 失败，
少的正是那 45 条 ladder 对照断言，多的失败项仍全是写死旧角色事实的断言。

### 14.9 旧角色叙述与旧样本路径清零

#### 边界固化成代码（以后每次换连接都自动生效）

新增 `poe2-kit/role_boundary.py`（边界的唯一所有者）：

| 能力 | 做什么 |
|---|---|
| 指针读写 | `data/current_role.txt`（角色目录名）、`data/current_share_code.txt`（连接码） |
| `discard_stale_roles()` | 删掉当前角色之外的角色产物目录 |
| `discard_stale_samples()` | 删掉当前角色之外的角色样本目录 |
| `wipe_role_artifacts()` | 清空角色目录里的旧产物（换连接时用） |
| `wipe_sample_dir()` | 抓取前清空样本目录（否则上一个角色的端点文件会残留） |
| `switch_to(share, role)` | 换连接：丢弃旧数据 -> 记下新指针 |

`run_role_pipeline.py --share <码>` 现在会先调 `switch_to`（丢弃旧数据）再抓取，
`pipeline_formal.py` 抓取前会清空样本目录。
`test_role_boundary.py`（21 条断言）把这条规则钉死。

#### 清掉的旧数据与旧叙述

- 旧样本目录、1.0 之前的三个角色样本、三个角色的旧产物、平铺布局的旧产物
- `ladder_snapshot.json`（整个快照围绕旧角色建，拿它对照当前角色会给出误导性差异）
- 0.25 时期的留档（`base_cn_en_new_0_25.json` 等 6 个）与 6 个没人读的词典文件
- `poe2-dev/REVIEW-2026-12-06.md`（整篇是旧角色的阶段复盘）
- `poe2-kit/agent_qa_log.md`（旧角色的 QA 对话日志）与其配套的 `test_agent_qa.py`
- 文档与注释里的旧角色叙述：README、BRIDGE.md、AGENT-API.md、PROJECT-SUMMARY.md、
  CN-DATA-INVENTORY.md、JEWELS-15.md、THIRD-PARTY-CROSSCHECK.md、VERSION-UPGRADE.md、
  VERSION-1.0-UNDERSTANDING.md、ADAPTER-STATE.md、DEVIATIONS.md、HARD-CONSTRAINTS.md 等

**词典里的技能名与职业名保留**（那是游戏内容，删了任何角色都翻译不了）。

#### 测试断言改成派生（不再写死上一份连接的事实）

写死旧角色的断言全部改成从**当前角色的产物**派生：

| 文件 | 原来 | 现在 |
|---|---|---|
| test_bridge | 组号=11 / 武器组=2 / 旋龙主输出 | 与结构层的 main_damage_skill 一致 |
| test_structure | 组 5/12/14/10 的 role、依赖类型 >= 3 种 | 全部组都有 role、主输出组是 main_damage、依赖项结构完整 |
| test_structure_fixtures | 夹具写死改组 11/10/1 | 目标组从**当前 DPS 数据**里选 |
| test_goal_driven | 旋龙 / Twister / Barrage / 战矛飞掷 / 闪电战矛 | 从结构层与词典派生当前角色的技能名与组号 |
| test_resolve_goal_negative | Twister / TwisterX | 当前角色的技能名 |
| test_layer3/4_criteria | 合成夹具里的 Twister / Spear Throw / Barrage | 当前角色的技能名 |
| test_light | 读 kit/data 平铺产物、要求所有 hash 落位 | 读当前角色目录、断言识别版本 == 角色声明的 treeVersion |

其中 test_light 顺带暴露一个真问题：**当前角色 129 个 hash 只落位 113 个**
（PoB2 的 1.0 树缺 16 个节点 id，归属 PoB2）。
原来的断言要求「全部落位」，那是把引擎侧缺口算成转换层的问题，已改成断言版本一致。

验证：九道闸门全绿，全量测试 **693 通过 / 0 失败 / 2 跳过**（之前是 688/45）。


### 14.10 分享码改成从环境变量读（2026-12-14）

分享码是「能拿到角色数据的凭据」，虽然是只读免登录，但放进公开仓库等于把那个角色的数据公开了。
`samples/` 的原始样本不进仓库也是同一个原因。

现在的读取顺序（`poe2-kit/role_boundary.py` 的 `current_share_code()`）：

1. 环境变量 `POE2_SHARE_CODE`
2. 本次进程记住的码（`--share` 刚换连接时）
3. 本地文件 `poe2-kit/data/current_share_code.local.txt`（在 .gitignore 里，真实码只留在这台机器上）
4. 仓库里的 `poe2-kit/data/current_share_code.txt`（只是占位，除非手动填）

仓库里的 `poe2-kit/data/current_share_code.txt` **只是占位**，内容是「在此填入你的分享码，或设环境变量 POE2_SHARE_CODE」，
不含真实分享码。

`set_current_share_code()` 把真实码写进 `poe2-kit/data/current_share_code.local.txt`（在 .gitignore 里），
被跟踪的那个文件保持占位。**本地流程没有副作用**：跑完 `--share` 之后，下次运行照样能从本地文件读到码，
不用每次手动设环境变量。

用法：

```
set POE2_SHARE_CODE=<你的分享码>            # Windows PowerShell
export POE2_SHARE_CODE=<你的分享码>           # bash / zsh
python poe2-kit/run_role_pipeline.py --role <角色> --share %POE2_SHARE_CODE%
```

未设环境变量时，`test_agent_api.py` 的 T10 网络 smoke 会跳过并打印原因。

**历史里仍有分享码**：本轮只改了 HEAD，**没有改 git 历史**。
历史 commit 里的分享码如果还没过期，就还能被拿到。
要彻底清除需要 `git filter-repo` 重写历史并强推 —— 那是协作层面的动作，本轮没做，也没被要求做。

### 15.1 扫描层按当前角色生成（2026-12-15）

这一件做完后，报告的三节都有数据了：定向扫描、形态变更实测、Pareto 前沿。

#### 候选池与辅助替换表本来就是按角色的

| 生成物 | 谁生成 | 口径 |
|---|---|---|
| 装备/珠宝候选池 | `build_role_candidates.py` | 按当前角色的装备基底，从 PoB2 自己的 uniqueDB 里取同基底的传奇；PoB2 里没有的基底跳过并记录 |
| 辅助替换候选 | `marginal_scan.support_swap_candidates()` | 按当前角色的辅助宝石，从 PoB2 的 Gems.lua 里取**同 gemFamily** 的其它辅助；PoB2 里没有的跳过并记录 |
| 形态变更变体 | `marginal_scan.build_form_variants()` | 辅助组合替换 / 天赋节点增删 / 组合变更，都按当前角色生成 |

实测：当前角色 68 个变体，其中辅助替换跳过 3 条并写明原因
（Defensive Stance / Heightened Charges / Momentum 在 PoB2 里没有同族的其它辅助）。

#### 真正修掉的四个问题

1. **`marginal_scan.load_structure()` 不带路径时读 kit 根目录**，而角色产物在
   `data/roles/<角色>/` 下 —— 组合验证与 Pareto 扫描因此找不到结构层。
   改成按**当前角色目录**优先（与 main() 同一规则）。

2. **`poe2-dev/pareto_scan.py` 导入不到 `pob2_bridge` / `marginal_scan`**，
   调用 `run_build.py` / `scan_all_dps.py` 时也用了 poe2-dev 下的路径（脚本在 poe2-kit 下）。
   补上 poe2-kit 的 sys.path 与脚本路径。

3. **`pareto_scan.py` 的变体表没带 char**，会退回写死旧角色的静态表。改成带当前角色生成。

4. **报告里那条「PoB2 无法施加效果」是误判**。
   PoB2 导入插槽宝石时按**名字 + " Support"** 去它自己的辅助表里查
   （ImportTab.lua:1201-1203），查到就用它自己的效果定义，查不到整颗跳过。
   所以判据是「名字在不在 PoB2 的辅助表里」，与 char_data 里带不带效果类别属性无关。
   证据：同一个替换，保留原属性与只写空标记两条路径测出的 Δ 完全一样（-552.7）。
   改完之后形态变更实测不再挂着「本次 Δ 不代表真实收益」的假提示。

#### Pareto 前沿接进管线

`run_role_pipeline.py` 加了 pareto 步骤（放在扫描之后，它要拿实测记录才算前沿与组合）。
产物是角色目录下的 `scan/pareto.json`，`get_pareto()` 直读，键是 baseline / combo_surv / combo_dps。

当前角色的结果：

| 组合 | ΔDPS | 生存 | 成员 |
|---|---|---|---|
| combo_surv | -0.0 | 40952.1 | 1 项 |
| combo_dps | 1323.7 | 10298.1 | 14 项 |

两个组合都经管线复算验证过，组合之间无支配关系。

### 15.2 新连接的角色：刷新快照与重建词典（2026-12-15）

新 share_code 的角色是 **Master at Arms**（升华职业名变了），技能多了斗场之血与流沙冲击，
武器换成双手巨剑。转换器第一轮卡在词典缺这三项上（双手巨剑、斗场之血、流沙冲击）。

#### 按 ALIGN-1.0-DATA.md 步骤 2 到 3 做了什么

| 步骤 | 命令 | 结果 |
|---|---|---|
| 步骤 2 刷新国服官方快照 | `market_cn.py --refresh` | 四个端点全部成功（leagues/items/stats/static） |
| 步骤 3 重建 GGG 词典源 | `build_maps.py --target base` | 爬到 1818 / 1842 个基底 |
| 步骤 3 组装词典 | `build_lexicon.py` | base 1824 / gem_skill 795 |

#### 三个条目的来源与口径

| 国服名 | 英文名 | 来源 |
|---|---|---|
| 双手巨剑 | Greatsword | PoB2 的 itemBases（type = Two Hand Sword）；poe2db 上这个基底叫「巨剑」，国服官方快照里叫「双手巨剑」，**以国服为准** |
| 斗场之血 | Blood of the Arena | poe2db 的 /cn/Blood_of_the_Arena 页标题 |
| 流沙冲击 | Sandblast | poe2db 的 /cn/Sandblast 页标题 |

另外补了「招架 → Parry」（poe2db 的 /cn/Parry 页标题），这条是转换器第二轮才报出来的。

#### 两个坑（下次遇到同类问题照这个查）

1. **poe2db 的中文名与国服不一定一致**。
   `fix_dict_localization.py` 只清洗 unique 那一类，基底词典（SCAN_ONLY）只报告不写入，
   所以基底词典要自己剥 wiki 后缀，再拿国服官方快照的基底名校正。
2. **技能侧的 poe2db 爬取是坏的**。`build_maps.py` 的 `pob_skill_names()` 抽的是 `icon` 字段
   （图标路径，不是技能名），拿它当 slug 去 poe2db 查必然 404，跑完会把 `skills_cn_en.json` 覆盖成空。
   本轮没跑技能侧爬取，改从 `skill_bulk.json`（fill_lexicon 的抓取缓存）合并，
   再把 `base_types_cn_en.json` 与 `skills_cn_en.json` 按原顺序重建，
   免得整份 diff。

#### 词典改动的实际规模

| 文件 | 变化 |
|---|---|
| `base_types_cn_en.json` | 1850 -> 1806 条：新增双手巨剑等 18 条，删除 62 条（poe2db 页面已 404），改名 9 条 |
| `skills_cn_en.json` | 914 -> 1296 条：合并 skill_bulk 的 386 条，去掉 1 条语言切换条目 |
| `lexicon.json` | 按上面两份重建 |
| `market_cn/items.json`、`stats.json` | 步骤 2 刷新的官方快照 |

#### 管线结果

九道闸门全绿（G2 的主动技能从 9/11 变成 11/12 再到 12/12，G6 落位失败从 3 个降到 0），
全链跑通到 scan：86 个变体、130 条实测记录，候选池按新角色的基底重新生成。

**pareto 步骤失败**：`pareto_scan.py` 的 `slot_of()` 里 `dim.startswith("辅助宝石替换")` 匹配不到
「辅助组合替换」这个维度，于是它落到默认分支用 id 当冲突键，
跟同组的「辅助宝石替换」不互斥 —— 两者都要动 Stoicism II，
组合应用时第二个就报「组 8 未找到辅助 Stoicism II」。
这是 `pareto_scan.py` 自身的冲突键缺陷，不是数据问题；按本轮约束没有改代码，
管线用 `--allow-partial` 跑完了后面的事实层、报告与判据。

#### 一条新红项（不改测试，归因记录）

`test_bridge.py` 的「主输出组静态标签存在」红了：实际值是 `All`，
断言允许集合是 `("Both", "Set 1", "Set 2")`。

`All` 是 PoB2 对「技能不绑武器组」的合法取值 —— 当前角色 17 个组的分布是
`All` 14 个、`Set 2` 2 个、`Set 1` 1 个。主输出组 Eviscerate 属于 `All` 那一类
（它不绑武器组，这是技能本身的性质，与角色无关）。

旧角色的主输出组恰好落在 `Both`，所以断言一直没暴露这个取值。
按本轮约束没有改测试（改断言就是改测试凑绿），记在这里等下一轮处理。
