# RESUME-POINT.md —— 断点续跑入口

> 用途：额度或会话中断后，**换任意模型、任意会话**，读这一个文件就能接上。
> 只写状态与下一步，不写代码。写这文件的那一轮没碰任何代码、测试或产物。

## 一、当前状态

| 项 | 值 |
|---|---|
| HEAD | `009c1be` fix: always resolve tool_usage file to kit/data, not role directory |
| branch | `main` |
| ahead of origin/main | 0（工作区干净，已全部推送） |
| run_all_tests.py | 520 pass / 0 fail / 4 skipped（4 条是网络用例，默认跳过） |
| pre-1.0.0 tag | 指向 `b4d0ded`（1.0 更新前最后一个绿状态，回滚锚点） |
| 其他 tag | `pre-2026-12-08` -> `78f4240`；`v0.1.0` -> `1e5feee` |
| 代码规模 | `poe2-kit/` 108 个 py 文件；`poe2-dev/` 21 个 md 文档 |
| 产物 | 在 `poe2-kit/data/roles/<角色>/`，gitignored，不进版本库 |

## 二、已完成（最近 10 个 commit）

| commit | 做了什么 |
|---|---|
| `009c1be` | 工具使用表路径固定落到 `kit/data/tool_usage.json`：去掉「跟随角色目录」那一步。它是会话级元数据，换角色不该丢使用记录；角色目录下的旧文件变成历史文件，不读不写 |
| `c8c81d5` | 补 1.0 的 EN 侧唯一装备改名映射（6 条，新文件 `data/unique_renames_1_0.json`，每条标来源与「EN 侧待 CN 对齐」）；`_TOOL_USAGE_FILE` 改运行期解析并加覆盖接口 |
| `3be0a66` | `marginal_scan` 的 DATA/SCAN 改运行期解析（原来 import 时求值会锁死目录），候选池也改成按当前目录读；`_tool_usage_map` 读失败留痕，给出 ok/missing/corrupt/unreadable 四值 |
| `796de21` | `pipeline_formal.py --help` 不再被当成 share_code 去联网抓数（加 argparse）；`regress.py` 隔离前备份角色 scan 产物、跑完还原，备份失败只警告不阻塞 |
| `17335d8` | 新增 `DEVIATIONS.md`（四条偏差的证据链与口径）；修掉悬空文档引用；补缺失的 docstring |
| `600d083` | 实现 `pob2_bridge.get_known_deviations`（原先调它会 AttributeError）；全仓同步「四条偏差」措辞 |
| `dec5b64` | `test_paths.role_dirs` 改名为 `role_candidates`，消除与 `role_dirs` 模块的同名歧义 |
| `8743e77` | 写死偏差定案方法：单角色受控实验 + 同 BD 边界（跨角色比较不能替代在目标角色上定位） |
| `21907b4` | 新增 `VERSION-1.0-UNDERSTANDING.md`：1.0 的 PN 与 poe2db 抓取结论（含 Unique 改名表来源） |
| `0ee9986` | 软化 `VERSION-UPGRADE.md` Step 4 里 dex −10 的根因措辞（证据链未逐条核实，不能写成已定案） |

## 三、待办

### 低优先级（现在能做，不依赖外部条件）

1. **「不完整」类悬空注释**。全仓 `不完整` 多为「口径不完整」这类正常表述，真正半成品信号少；建议逐文件扫一遍 `暂未/尚未/先不/暂缓` 与 `#` 注释里的说明性 TODO，确认哪些是真没做完、哪些是设计意图，写清结论。相关线索：`pob2_adapter.lua:517`（机制判断尚不完整，先不启用猜测性注入）、`marginal_scan.py:802`（闪避第 4 条根因待定案）。
2. **except 吞异常的统一约定**。`poe2-kit/` 下 `except Exception` 共 233 处、覆盖 69 个文件，多数是「只读工具不抛异常」的有意设计，不该一刀切改。要做的是把「静默失败且无痕迹」的挑出来定约定：比如 P5 已示范的做法（读失败给状态字段 `ok/missing/corrupt/unreadable`），其余静默返回空字典/None 的读取点（`agent_api.py` 里的 `_ladder_read_json`、`_measured_variants` 一类）逐个决定是留痕还是明确标注为「读不到就当没有」。改动面大，建议一次只做一两个读取点并配测试。

### 等外部条件（现在做不了）

| 事项 | 卡在哪 |
|---|---|
| PoB2 1.0 升级 | 引擎还停在 target 0_1 / tree 0_5，1.0 未发布；升级后要按 `VERSION-UPGRADE.md` 的 Step 0 到 Step 8（共 9 步）从头走一遍，任一步红就停在该步修 |
| 新 share_code | 仓库里只有旧版角色的分享码；1.0 数据层对齐需要新码（`VERSION-UPGRADE.md` Step 1） |
| evasion 根因定案 | 只测到「国服闪避 = PoB2 闪避 × 1.30」在 poe2-cn-wegame 一个角色上成立；按 `HARD-CONSTRAINTS.md` 第 6 节，必须在**目标角色上做受控实验**定位，跨角色比较不能替代 |
| CN 侧改名对齐 | EN 侧 6 条改名已入库，CN 侧新名要等新样本确认；现标注 `cn_pending_new_sample` 与 `cn_unknown` 两态 |
| 精度测试 | 等 1.0 数据层与引擎都到位后，才能测「偏差是否稳定在可接受范围」 |

另有一条不在上面两类里的：`_TOOL_USAGE_FILE` 的路径解析已按会话级元数据定死，但 `marginal_scan` 的 DATA/SCAN 仍是按角色目录解析（这是对的，两者语义不同，别合并）。

## 四、下次从哪接

1. 读这个文件。
2. 跑一次基线确认环境没坏：

   ```bash
   cd poe2-kit && python run_all_tests.py
   # 期望 520 pass / 0 fail / 4 skipped
   ```

   若计数不同，先 `git log --oneline -5` 与 `git status` 确认工作区状态，再判断是环境问题还是基线变了。
3. 按第三节的优先级接：默认先做低优先级的两项（都不碰数据管线、不需要网络、不重建产物）；要动外部条件相关的任何一项，先确认条件是否已具备。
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

