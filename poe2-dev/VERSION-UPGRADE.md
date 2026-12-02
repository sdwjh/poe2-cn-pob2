# VERSION-UPGRADE.md —— 新版本数据对齐 checklist

**这份 checklist 的用途**：PoE2 新版本上线后按顺序执行，红哪修哪；
不是一次性的，每次版本更新都从 Step 1 开始。每步四段式：做什么 / 命令 / 预期 / 红了怎么办。
执行环境：仓库根目录（命令里的 `poe2-kit/` 相对它），PoB2 引擎与原始样本已按 README「前置条件」备齐。

---

## Step 1 数据层：新 share_code 跑管线

**做什么**：用新版本角色（新 share_code）走完整转换器，验证国服数据仍能 100% 翻译进 char_data.json。

**命令**：

```bash
python poe2-kit/pipeline_formal.py <新 share_code>
```

**预期**：转换器 `--strict` exit=0；`data/char_data_alignment.json` 的 `lexiconUnresolved` 为空；
四道闸门（G1 词典完整 / G2 数据完整 / G3 数值一致 / G4 物品原值）全绿。

**红了怎么办**：
- **G1 红**（词典不完整）：新版 GGG 数据新增了技能/装备/词缀 → 用 `build_lexicon.py` + `fill_lexicon.py`
  从新版 GGG 数据重建词典（这两个是开发脚本，在开发工作树 `poe2/` 下，公开仓库不含），
  再跑 `python poe2-kit/verify_lexicon.py` 确认回到 100%。新条目必须有 GGG 原版来源（文件+行号），词典宁可缺不可错。
- **G2/G3/G4 红**：先查根因再修，不要直接加声明 ——
  逐条看红项是「新词缀/新装备类型不在词典」（回 G1 补词典，带来源）还是「转换器漏翻」
  （查 `wegame_to_char_data.py` 对应解析分支，补规则后重跑）；
  只有确认是 PoB2 本体不建模的机制，才允许进 POB2-NOT-MODELED.md 声明（且必须带源码文件+行号依据）。

---

## Step 1.5 词典层：重建（可重跑，不手工维护）

```bash
python poe2-kit/build_lexicon.py        # 重建 data/lexicon.json
```

★ 词典**不是手工维护的**，是**从 GGG 侧数据重建**的：
  - 源文件：`data/{base_cn_en_full,unique_cn_en,unique_bulk,rune_cn_en,rune_bulk,
    support_gem_bulk,skill_bulk,jewel_legendary_cn_en}.json`（+ `stat_templates.json`）
  - 每个英文名必须在 **PoB2 原版库**（`Data/{Bases,ModRunes,Gems,Uniques}`）里存在才进词典
    —— 这是「不能猜」的可执行形式
  - 词缀走 **GGG stat id 锚定**（`stat_templates.json`，7600 条），不做文本翻译

★ 版本更新后**先重建词典**，再跑转换 —— 新增的装备/技能/词缀会自动进来，
  不用逐条手工补。重建后对比条目数应与上一版一致（不一致说明源文件变了，要看 diff）。

---

## Step 2 测试层：跑全量，红项按层归类

**做什么**：跑全量断言，把红项按层归类，判断是「数据变了」还是「代码坏了」。

**命令**：

```bash
python poe2-kit/run_all_tests.py
```

**预期**：302 项断言全过（bridge 28 / scan 14 / structure 137 / attribution 18 / agent_api 77 / agent_qa 28），
`--share` 网络用例自动跳过计入 skipped。

**红了怎么办**：按层归类红项（bridge / scan / structure / attribution / agent_api / agent_qa / light）：
- **数据变了**（如词典缺条目、物品原值变了）→ 回到 Step 1 修数据层，不要在测试层修。
- **代码坏了**（如腾讯 API 返回结构变了、PoB2 输出字段变了）→ 查对应层的测试断言和实现，
  从断言失败信息定位到实现代码修复；**不要为了「让测试绿」而改测试断言**。

---

## Step 3 PoB2 适配层：逐条过补丁和 P1–P12

**做什么**：对照新版 PoB2 源码，逐条过适配层补丁，判断每条的去留。

**命令**（人工对照，无自动脚本）：

```bash
# 补丁清单：poe2-kit/pob2_adapter.lua（A1-A13 编号注释）
# 缺陷清单：开发工作树 HANDOFF.md §13/§33 的 P1-P12
# 新版源码：poe2-engine/Poe2Game/（Step 1 前已按 README 更新引擎）
```

逐条过 `pob2_adapter.lua` 的补丁函数 A1–A13（A4 是时序缺陷描述，非补丁函数）。
当前状态：A1/A2/A9/A10 生效（apply 调用）；A3 生效（探针层 load_probe.lua 调用）；
A5/A6 被调用但标注「当前未生效」；A7/A11 已停用（apply 中注释）；A8/A12/A13 定义但未被调用。
每条判断三件事：**还需要吗**（新版 PoB2 是否已修该缺陷）/ **有冲突吗**（补丁锚定的源码位置变了）/
**有新缺陷要加吗**（新版 PoB2 暴露的新问题）。

**预期**：全部补丁在新版源码上仍成立（或按新版调整锚点后成立）；P1–P12 逐条有结论。

**红了怎么办**：
- 新版 PoB2 已修某缺陷 → 移除对应补丁，跑 `python poe2-kit/run_all_tests.py` 确认基线不变（302 全过）。
- 补丁锚点位置变了 → 按新版源码调整补丁锚点（只动适配层，不动转换层），跑全量确认。
- 新版有新缺陷 → 按「先查根因（源码文件+行号）、再写补丁、再跑全量」流程处理，补丁注释里写清缺陷编号。

---

## Step 4 三条已知偏差：重跑对比

**做什么**：重跑面板对比，确认三条已知偏差（生命 +218 / 火抗 +11 / 敏捷 −10）的状态。

**命令**：

```bash
python poe2-kit/verify_panel.py    # 对比腾讯 GetRoleKeyData 面板与 PoB2 面板
```

**预期**：偏差仍为 +218 / +11 / −10 三条（PoB2 新版若修了 Virtuous Barrier 的 Mote 计数，生命偏差可能消失；
TreeData 换版则敏捷偏差可能变化 —— 变化本身不是失败，是「需要重新定位根因」的信号）。

**红了怎么办**：
- **偏差消失** → 从 `pob2_bridge.py` 的 `get_known_deviations()` 与 `poe2-dev/DEVIATIONS.md` 移除对应条目，
  同步 `explain_deviation` 的已知键，跑全量确认基线不变。
- **偏差数值变了** → 重新定位根因（对照新版 TreeData / Virtuous Barrier 实现），更新偏差表与
  `explain_deviation` 说明；**不要给 explain_deviation 加修正参数**（偏差归属 PoB2，无修正入口）。

---

## Step 5 pob2_not_modeled 声明：检查是否仍成立

**做什么**：检查 `poe2-kit/POB2-NOT-MODELED.md` 的 6 条声明在新版 PoB2 是否仍成立。

**命令**（人工对照新版源码）：

```bash
# 声明清单：poe2-kit/POB2-NOT-MODELED.md 的 JSON 块（每条带 evidence 文件+行号）
# 逐条到新版 poe2-engine/Poe2Game/ 对应文件核对行号与 stat id
```

**预期**：6 条全部仍成立（新版 PoB2 未补其中任何一条的建模），且每条的依据（源码文件+行号）
在新版源码里仍指向同一处。

**红了怎么办**：
- **新版补了建模**（如 TradeSiteStats.lua 新增了 reduced Attack Speed 的 stat id）→ 把该条从清单移出，
  跑 `python poe2-kit/run_all_tests.py` 确认 G3 仍绿、基线不变。
- **依据行号漂移但机制未变** → 更新该条 evidence 的文件+行号（仍指向新版源码对应处），重跑闸门确认。
- **没补** → 保留，不动。

---

## Step 6 端到端回归：四个真实角色各跑一遍

**做什么**：用四个真实角色产物跑端到端，确认定位→扫描→报告链路在新数据上仍成立。

角色：旧角色（组 11 旋龙直伤）、char3（Spirit Walker 召唤单武器组）、char4（萨满图腾双武器组）、
如有新样本再补一个。

**命令**：

```bash
python poe2-kit/run_e2e.py --data-dir <各角色产物目录> --goal "<对应目标>"
# 例：--goal "提升旋龙伤害" / "提升Mace Strike伤害" / "提升Flame Wall伤害"
```

**预期**：闸门全绿、`--goal` 能定位并出 bd_report.md（Top N 按目标变化排序）、
结构层判定与之前一致（或差异有解释 —— 解释写进版本更新说明，不能默认吞掉）。

**红了怎么办**：按 Step 1–3 的流程处理（数据层 → 测试层 → 适配层），不要跳过中间步骤直接改产物；
单武器组角色出现「面板口径失效」时先查是否新版 PoB2 改了 weaponSet 解析（CalcSetup.lua），
不要放宽桥接层口径。

---

## Step 7 CI 检查

**做什么**：跑 `python poe2-kit/upgrade_check.py` —— 一条命令列出"升级后哪些结论需要复查"，
并逐项检查当前状态（引擎文件位置 / 规则文档行号 / 护栏 / 词典完整性 / 未建模清单声明的版本号）。
全过 exit 0，有项失败 exit 1（CI 可用）。

**做什么**：确认 GitHub Actions 的 test workflow 仍绿（跑 test_light.py 40 项离线断言）。

**命令**：

```bash
# 本地等价：python poe2-kit/test_light.py
# 远端：GitHub Actions -> Actions 页签看 test workflow
```

**预期**：40 项全过。数据层变化可能影响 L1 词典完整性（新版 GGG 数据新增技能/装备时）
和 L2 定位逻辑（词典结构变了时）。

**红了怎么办**：先确认 test_light.py 的用例是依赖旧数据还是真的代码坏了：
- 依赖旧数据（如硬编码了条目数）→ 改成不依赖具体数据的通用断言（如「词典六域齐」而非「词典 3474 条」）。
- 代码坏了 → 回 Step 2 按层定位修实现。
**不要为了绿而删用例。**

---

## 回滚原则

如果某步修完导致全量测试大面积红：先 `git revert` 回上一个绿 commit，再逐项排查，
**不要在红的状态下继续往下走**。回滚后从失败的那一步重新开始，并在 HANDOFF 记下失败现象与已排除项。
