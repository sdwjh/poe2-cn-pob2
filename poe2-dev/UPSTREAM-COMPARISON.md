# 能力面对照：上游 pob4agents ↔ 本项目（PoE2 国服）

> ★ 这份文档回答一个问题：**「参照上游，把上游的功能做到国服 PoE2 上」这件事，做到哪了。**
> ★ 上游 = `pob4agents`（PoE1 CLI 主产品 + `poe2/` 工具包）。**我们是上游 `poe2/` 工具包的国服分支**
> （上游 README：「本目录是 pob4agents 的 PoE2 国服分支的独立验证工作区，跑通后再回灌进 pob4agents 的分层架构」）。

## 一、数据 → 计算（核心，已完成并超出）

| 能力 | 上游 | 我们 | 备注 |
|---|---|---|---|
| 角色数据 → 引擎输入 | `pob load`（XML/Base64/poe.ninja/官网角色页） | ✅ **分享码免登录只读**（WeGame 12 个端点） | 凭证红线：会话只放 `%LOCALAPPDATA%` |
| 保真校验 | G1~G4 四道闸门 | ✅ **G1~G9 九道闸门** | G9 用**国服 GGG 官方 trade2 清单**作判据（上游没有这层） |
| 导出原生 build | `pob export-code` / `pob save out.xml` | ✅ `<角色名>.build`（**0 中文**，可直接贴进 PoB2） | |
| 结构层（主输出/角色分布） | `pob summary` | ✅ `build_structure.py` + `get_structure_summary()` | |
| 全组 DPS 扫描 | `pob calc` | ✅ `scan_all_dps.py`（逐组 × 逐武器组） | |

## 二、编辑层（已完成）

| 上游动词 | 我们 | 状态 |
|---|---|---|
| `pob item try`（试装） | `edit.py --equip` | ✅ 在 PoB2 进程内换装 + 重算 + 对比 |
| （改词缀） | `edit.py --setmod/--addmod/--removemod` | ✅ 改 raw 文本行 → `ParseRaw` 重解析 |
| （涂油） | `edit.py --anoint` | ✅ `{enchant}` 行 + `Implicits` 计数 +1 |
| `pob item flask` | `edit.py --flask-quality` | ✅ |
| `pob tree change` | `edit.py` 的 allocate/deallocate | ✅ `PassiveSpec:AllocNode` |
| —— | `--unequip` | ✅ |

★ 语义对齐上游：**what-if 默认零残留**（编辑只活在 PoB2 进程内存里）。

## 三、状态层（已完成）

| 上游 | 我们 |
|---|---|
| `pob load --target <slug>`（多个 build 槽） | ✅ `slots.py`（新建/复制/列出/切换/提交） |
| `BuildTransaction`（默认回滚，`--apply` 才落盘） | ✅ 编辑内核零残留 + `slots.py commit` 才落盘 |
| `SlotHistory`（revision / undo-redo / 来源标签） | ✅ revision + 来源标签（note）；undo/redo 走 PoB2 自带 undo 栈 |

## 四、分析与诊断

| 能力 | 上游 | 我们 | 状态 |
|---|---|---|---|
| 边际收益排序 | `rank-nodes` / `rank-gems` | ✅ **梯度表 49 维**（PoB2 实测，每单位 ΔDPS/ΔEHP） | 完成 |
| 换装实测 | `pob trade` / `item inspect --ablate` | ✅ 430 候选 × 24 槽位 = **582 次实测 / 4.8 秒**（含换回自检） | 完成 |
| 组合收益 | `pob matrix` / `sweep` | ✅ 组合实测（证明收益**不可加总**）+ 贪心帕累托（+179288 → **+661574**） | 完成 |
| 输出源贡献度 | `pob compare` | ✅ 消融贡献度（逐组移除技能组） | 完成 |
| 去水审计（4 维） | `pob audit` | ⚠️ **skills 维度已有**（消融贡献度）；**flasks 维度已补**（逐瓶卸下实测）；**config/customMods 国服不适用** | 部分 |
| 一键诊断 / pitfalls / 阈值探针 | `pob diagnose` / analyzer | ❌ 未做（pitfalls 多为 PoE1 特定规则，PoE2 化要自造规则 → 越界） | 未做 |
| 天赋树剪枝 / ROI | `pob tree prune` / `rank-wheels` | ❌ 未做 | 未做 |

## 五、交互形态

| 上游 | 我们 |
|---|---|
| CLI：`pob <verb>`（46 个命令） | ✅ **统一入口 `pob2.py <verb>`**（load/build/summary/diagnose/edit/verify/panel/slots/report/clean） |
| Agent 契约：SKILL.md（按**使用路径**分） | ✅ 三份 SKILL（interface / convert / 业务）+ **使用路径入口**（五步闭环含交回 + 命令配方 + 高风险事实 + 边界） |
| Agent 接口 | ✅ `agent_api.py` 17 个只读接口 |
| 状态回执 `[Env: ... (rev=N)]` | ✅ revision（在 `slots.json` + `[Env]` 回执里可查） |
| Markdown / `--json` 双形态 | ✅ 报告 md + JSON 产物 + **单文件 HTML 面板** |

## 六、我们比上游多做的（国服特有 / 更严）

1. **国服数据链路**：分享码免登录只读 → 12 个端点 → 8 步转换（上游无国服数据源）
2. **G9 市场权威闸门**：用国服 GGG 官方清单校验词典（揪出 373 条官方清单外的条目）
3. **零中文输出**：PoB2 零中文支持，我们全链路 0 中文（含 .build）
4. **保真更严**：九道闸门 + 双路原版对齐互证（1679 对 100% 一致）
5. **边界如实披露**：PoB2 未建模的机制 / 官方清单外条目 / PoB2 比 GGG 少的基底 —— 都写清楚
6. **单文件 HTML 面板**：可转发给队友（上游只有 Markdown/JSON）
7. **性能**：变体扫描单进程化（一个进程跑完所有变体 + 自检回退）

## 七、还没做的（诚实清单）

| 缺口 | 为什么没做 | 打算 |
|---|---|---|
| 一键诊断 / pitfalls / 阈值探针 | 多为 PoE1 特定规则；PoE2 化需要**自造规则** → 违反「只提供数据，不做推算」 | 除非能拿到 GGG 原版语义依据，否则不做 |
| 天赋树剪枝 / ROI | 工程量大，优先级低于「该改哪里最赚」 | 待排期 |
| 双 build 对比 | **上游 SCOPE 明确「不做对比」**，不是我们的职责 | 不做 |
| 市场在售物品 | ✅ **已打通**（2026-12-05 实测）：国服官方交易站可搜到在售物品（含价格/卖家/上架时间），返回结构与我们的 char_data 同源；**在售物品 -> 换装实测 -> 带价格**已进报告 |
| PoB2 未建模的机制（Barrage / The Stars Answer / 符咒持续效果） | PoB2 引擎侧限制，不是我们的数据问题 | 如实标注；如上游 PoB2 建模后自动生效 |

## 八、这一轮（对齐上游）补上的能力

| 能力 | 对应上游 | 状态 |
|---|---|---|
| **编辑内核**：换装 / 改词缀 / 加删词缀 / 涂油 / 药剂品质 / 天赋节点 | `pob item try` 等 | ✅ 同一进程内改 -> 重算 -> 对比，**零残留**（上游的 what-if 语义） |
| **状态层**：build 槽 / revision / 来源标签 / 提交才落盘 | `BuildTransaction` / `SlotHistory` | ✅ `slots.py` + PoB2 自带 undo 栈 |
| **快照/恢复/undo/redo** | 同上 | ✅ 全部落在 PoB2 的 UndoHandler 上（不自己造语义） |
| **统一命令入口**（11 个子命令） | `pob <verb>`（46 个） | ✅ `pob2.py load/build/summary/diagnose/edit/verify/panel/slots/report/market/clean` |
| **Agent 使用路径 SKILL** | `skills/pob/SKILL.md`（按使用路径分） | ✅ 五步闭环（含**交回 build**）+ 命令配方 + 高风险事实 + 边界 |
| **变体扫描单进程化** | 常驻 daemon + CoW（<0.3s） | ⚠️ 部分：单进程批量 + **自检回退**（数值与旧路径逐个一致），仍是每次全量 |
| **药剂去水**（flasks 维度） | `pob audit` 的 4 维之一 | ✅ 逐瓶卸下实测（国服下 config/customMods 不适用，skills 已有） |
| **市场在售 -> 换装实测** | `pob trade` / `trade_eval` | ✅ **国服官方交易站**直连 + GGG stat id 还原英文 + 带价格的实测 |

### 这一轮定位到的四个真 bug（都是「抄来的错误假设」）

```
① category 用了 PoB2 的细粒度基底类 -> GGG 只认粗类目（400 Unknown category）
② status 用了 "online" -> 必须 "any"（200 但静默返回 0 条）
③ query 里多带 "sort" -> 400 Unknown or invalid top-level filter
④ fetch 的 result 当成对象数组 -> 实际是 id 字符串列表；且 fetch 是 GET、ids 在路径里
```

★ 教训：**PoB2 内部用的形态 ≠ GGG HTTP 接口吃的形态**。抄过来必须实测。
## 九、性能对标（实测，2026-12-06）

| 环节 | 上游 | 我们 | 差距原因 |
|---|---|---|---|
| 变体扫描（43 变体） | <0.3 秒（常驻 daemon + CoW 快照） | **12 秒** | 我们是「单进程 + calcFunc override」，没有常驻进程与 CoW |
| 消融（19 变体） | 同上 | **6 秒** | 同上 |
| 面板类目标变体 | 同上 | 约 10 秒/变体 | **PoB2 的 A4 约束**：同一进程里多次计算会因武器组切换污染数值 -> ws1/ws2 必须两个进程（这是引擎约束，不是我们没优化） |
| 面板读取 | 同上 | 单文件 HTML（43-52KB） | 形态不同（上游无网页） |
| 单次 BuildOutput | — | 772 ms | PoB2 引擎本身 |
| calcFunc override | — | 8.7 ms | PoB2 引擎自带的虚拟换装机制 |

★ 上游的 <0.3 秒靠的是**常驻进程 + 写时复制快照**：换装后只重算受影响的节点。
  我们用 PoB2 自己的 `calcFunc override`（repSlotName + repItem）达到了同样效果
  （虚拟替换 + 只算受影响部分），差的是**常驻进程**与**完整 undo/redo 栈语义**。

## 十、这一轮定位到的四个真坑（PoB2 内部形态 ≠ GGG 接口形态）

```
① category 用了 PoB2 的细粒度基底类 -> GGG 只认粗类目（400 Unknown category）
② status 用了 "online" -> 必须 "any"（200 但静默返回 0 条）
③ query 里多带 "sort" -> 400 Unknown or invalid top-level filter
④ result 是 id 字符串列表；fetch 是 GET、ids 在路径里
```
