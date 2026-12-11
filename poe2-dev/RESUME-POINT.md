# RESUME-POINT.md —— 断点续跑入口

> 用途：额度或会话中断后，**换任意模型、任意会话**，读这一个文件就能接上。
> 只写状态与下一步，不写代码。维护这文件的几轮都没碰代码、测试或产物。

## 一、当前状态

| 项 | 值 |
|---|---|
| HEAD | 见 `git log -1`（不硬编码：文件在提交前写，提交后自身 hash 就会变，写死必然过期） |
| branch | `main` |
| ahead of origin/main | 0（工作区干净，已全部推送） |
| run_all_tests.py | 710 pass / 0 fail / 2 skipped（2 条是前提不满足的显式跳过，见第五节；网络用例 T10 仍跳过） |
| pre-1.0.0 tag | 指向 `b4d0ded`（1.0 更新前最后一个绿状态，回滚锚点） |
| 其他 tag | `pre-2026-12-08` -> `78f4240`；`v0.1.0` -> `9bcfe7f` |
| 代码规模 | `poe2-kit/` 115 个 py 文件；`poe2-dev/` 22 个 md 文档 |
| 产物 | 在 `poe2-kit/data/roles/<角色>/`，gitignored，不进版本库 |

## 二、已完成（最近 10 个 commit）

| commit | 做了什么 |
|---|---|
| `c635515` | 新增四条判据与可执行核验：`J1-10` 转换层映射表要有出处且被测试逐条覆盖、`J2-11` 暗金珠宝表要有原版效果与天赋树影响、`J4-6` 报告结论要能点回产物文件与字段路径、`J4-9` 多候选澄清时模型只提问不给数；四条现状都判红，缺口已记进低优先级待办 |
| `88c4538` | 目标模式报告补齐普通模式有、目标模式缺的 12 组小节（BD 形态对照 / 闸门状态 / 触发链 / 伤害结构 / 防御画像 / 边际收益 / 形态变更实测 / Pareto / 参考信息 / 机制依赖 / unresolved / 四条已知偏差）；附录里重复的 weapon_set_role 与 archetype 移到参考信息；目标模式报告从 36 个标题变 54 个，J4-1 由 3/15 变 15/15 |
| `6612c68` | 新增两条判据： J4-8 报告里的每个数字都要能追到某个产物字段（直接命中或由两个产物值导出）；J5-3 Δ 全为 0 的批次必须写明是真 0 还是没生效（市场批次之外还查变体扫描批次与报告的形态变更实测小节） |
| `8784629` | `agent_api.STRUCTURE` 改运行期解析到角色目录（原来硬编码读 kit 级旧产物，组号来自别的角色、数值来自当前角色）；`run_variant_measurement` 的 support_swap 暴露等级与品质，记录与报告标注「未指定等级」与「新增辅助缺效果类别属性」 |
| `9b3634d` | RESUME-POINT 收口：写入 skipped 从 4 降到 2 的原因（T2b/T12c 从跳过转为通过、T10 与 T7b 仍跳过）与市场快照归属结论 |
| `3c181d2` | 刷新国服官方交易行快照 `data/market_cn/items.json` 与 `stats.json`：`stats.json` 新增 1 条 crafted 词条「配置 刚毅决心」，另有 8 个组条目集合相同但上游返回顺序变了。不规范化顺序（改 `market_cn.py` 落盘逻辑属于数据管线，留到以后） |
| `37e8945` | 编排脚本把扫描拆成 `scan_batch`（快路径，复用已有产物）与 `scan_slow`（缺产物的变体按 `--ids` 分片，每片有界）。同时修 `test_agent_qa.py` 的 Q2A 断言（改为比对主武器组的记录 Δ，并新增「各口径之和 == affectedDeltaDps」一条）与 `test_attribution.py` 的珠宝筛选（按维度筛，不再按 id 前缀） |
| `6ac8b6b` | 新增 `poe2-kit/run_role_pipeline.py` 编排脚本：把转换、构建、DPS 扫描、结构层、变体扫描、闸门、事实层、建议层、报告、判据串成一条链，产物落角色目录，每步失败即停并打印原因 |
| `35ef6dc` | 扫描记录新增 `measurementPath`（daemon / batch / single）、`trustedDimensions` 与判据 J2-12 / J2-13 / J2-14；补齐护符未建模效应的声明入口 |
| `f760957` | 扫描记录新增 `accepted`、`reason` 与 `charDataDiff`；判据 J2-3 / J2-4 改成扫描层语义，J5-2 独立出来 |

## 三、待办

增删待办条目时，同步改对应小节的标题条数。

### 低优先级（现在能做，不依赖外部条件；共 7 条）

1. **「不完整」类悬空注释**。全仓 `不完整` 多为「口径不完整」这类正常表述，真正半成品信号少；建议逐文件扫一遍 `暂未/尚未/先不/暂缓` 与 `#` 注释里的说明性 TODO，确认哪些是真没做完、哪些是设计意图，写清结论。相关线索：`pob2_adapter.lua:517`（机制判断尚不完整，先不启用猜测性注入）、`marginal_scan.py:802`（闪避第 4 条根因待定案）。
2. **except 吞异常的统一约定**（待评估是否需要，非必须）。`poe2-kit/` 下 `except Exception` 共 233 处、覆盖 69 个文件，多数是「只读工具不抛异常」的有意设计，不该一刀切改。复盘已把最值得改的三处修掉（`get_improvement_candidates` / `get_variant_records` / `get_pareto`：产物存在但 JSON 坏时返回 `status=corrupt` 加 reason，不再抛异常）。剩下的是长尾：`_ladder_read_json` / `_measured_variants` 这类静默返回空字典或 None 的读取点，量级大、收益低，逐个决定是留痕还是明确标注为「读不到就当没有」需要先想清楚约定，否则改出来的是噪声。真要做，一次只做一两个读取点并配测试。
3. **报告里的消融失败标注嵌了原始 traceback**。char2 的报告在「输出源贡献度（消融法）」小节里，把 3 行原始 Python traceback（`scan_all_dps.py` 第 76 行 print 语句的片段）直接嵌进了「未决」标注。属于报告表达层，不影响计算与判断；也不依赖外部条件，随时可做，所以列在低优先级。
4. **转换层映射表补出处与逐条测试覆盖**（J1-10 判红）。转换器 `PROPERTY_MAP` 与 `PROPERTY_ALIAS` 共 55 条映射：16 条的源键在现有国服样本与词典里查不到出处（样本只有几个角色，词缀类型覆盖不全），42 条没有被任何测试逐条断言过。补法是往测试里逐条写清映射键，以及把查不到出处的那些在词典或样本里补齐。
5. **暗金珠宝表补 effect 与 treeImpact**（J2-11 判红）。`data/jewel_unique_cn_en.json` 的 16 颗暗金只有 cn/en/asset/pob2 四个字段，缺 GGG 原版效果与对天赋树影响。上游 `JEWELS-15.md` 已做 15 颗的说明，可从那里回填数据。
6. **报告补「数字溯源」小节**（J4-6 判红）。J4-8 已能验「每个数字都能追到某个产物字段」，但报告里没写出来源文件与字段路径，读者无法点回。需要一个「数字溯源」小节，每条写成「数值 <- 产物文件:字段路径」。
7. **验收日志补多候选澄清场景**（J4-9 判红）。`agent_qa_log.md` 里没有「目标命中多个组 -> 模型只提问不给数」这一段，多候选时的交互没有被验收过。

### 等外部条件（现在做不了；共 7 条）

| 事项 | 卡在哪 |
|---|---|
| PoB2 1.0 升级 | 引擎还停在 target 0_1 / tree 0_5，1.0 未发布；升级后要按 `VERSION-UPGRADE.md` 的 Step 0 到 Step 8（共 9 步）从头走一遍，任一步红就停在该步修 |
| 新 share_code | 仓库里只有旧版角色的分享码；1.0 数据层对齐需要新码（`VERSION-UPGRADE.md` Step 1） |
| evasion 根因定案 | 只测到「国服闪避 = PoB2 闪避 × 1.30」在 poe2-cn-wegame 一个角色上成立；按 `HARD-CONSTRAINTS.md` 第 6 节，必须在**目标角色上做受控实验**定位，跨角色比较不能替代 |
| CN 侧改名对齐 | EN 侧 6 条改名已入库，CN 侧新名要等新样本确认；现标注 `cn_pending_new_sample` 与 `cn_unknown` 两态 |
| 精度测试 | 等 1.0 数据层与引擎都到位后，才能测「偏差是否稳定在可接受范围」 |
| support_swap 的 ΔDPS 恒为 0 | 根因是变体构造只写 `{"name": "SupportGem"}` 空标记，缺效果类别、`SupportGemCategory`、`Reservation` 三项，PoB2 施加不了效果。当前用记录与报告的标注挡住误读，但拿不到真实数值。修它要按 GGG 静态数据补这三项，属于数据管线，等 1.0 数据对齐之后再做 |
| char2 的消融数据两层不一致（P4） | `scan/` 下有 18 个 abl_ 变体目录带 `all_skill_dps.json`，但 `records_full.jsonl` 里 abl_ 记录 0 条；报告从产物取数，记录层是空的。等 1.0 数据对齐时一起看 |

另有一条不在上面两类里的：`_TOOL_USAGE_FILE` 的路径解析已按会话级元数据定死，但 `marginal_scan` 的 DATA/SCAN 仍是按角色目录解析（这是对的，两者语义不同，别合并）。

### 已知行为（确认过，不是缺陷；共 1 条）

- char3 的「The Stars Answer」占两个组（组 1 与组 9，都标 role=utility），且主输出 DPS 为 0；`main_damage_skill` 标着 confidence=high 但带 unresolved_reason。`resolve_goal` 对它正确返回 needs_clarification（目标技能命中多个技能组，不自动选），这是预期行为。下次接续看到 char3 的报告时，不要把它误判成目标定位失败。

## 四、下次从哪接

1. 读这个文件。
2. 跑一次基线确认环境没坏：

   ```bash
   cd poe2-kit && python run_all_tests.py
   # 期望 702 pass / 0 fail / 2 skipped
   ```

   若计数不同，先 `git log --oneline -5` 与 `git status` 确认工作区状态，再判断是环境问题还是基线变了。
3. 按第三节的优先级接：默认先做低优先级的两项（都不碰数据管线、不需要网络、不重建产物）；要动外部条件相关的任何一项，先确认条件是否已具备。第五节记录了本轮已确认的两项，不必重查。
4. 动手前的硬约束（每轮都适用）：不碰数据管线、不拉网络、不发 release、不跑 run_e2e、不重建产物、不查 evasion ×1.30 来源、不改 DEVIATION_SIGNATURE。产物在 `poe2-kit/data/roles/<角色>/`，重建要几十分钟且不可逆。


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


