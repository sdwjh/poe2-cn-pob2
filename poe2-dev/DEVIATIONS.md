# DEVIATIONS.md —— 已知面板偏差的根因推导

> ★ 这份文档回答一个问题：**PoB2 算出来的面板值与国服值的差异，根因在哪一层。**
> ★ 偏差**按当前角色实测**得出（★ 换角色即失效）；★ 实测路径统一是
> `panel_crosscheck.run(data_dir=<角色目录>)`（★ PoB2 面板 vs 国服 API 面板逐字段比）。
> ★ 结构层（`build_structure.json` 的 `known_deviations`）、桥接层（`get_known_deviations()`）
> 与工具层（`agent_api.explain_deviation()`）**都从这一条实测路径取数**（★ 单一判定源）。
>
> 我们只提供数据、不做推算（见 `HARD-CONSTRAINTS.md` §2），所以偏差**归属 PoB2**、
> **不追、勿修**；唯一的例外是第 4 条（闪避），它的根因**尚未定位**（见 §4）。
> 另有 §5 记的是**基底属性缺项**（1.0 新剑基底），性质与前四条不同，不进偏差签名；
> 它已被 PoB2 0.26.0 修复（见 §5）。

---

## §1　life +218（生命）

- **现象**：★ 国服 1726 · PoB2 1944 · Δ **+218**
- **归属**：★ **PoB2 侧**，★ 不追、勿修
- **根因**：★ PoB2 把 **Virtuous Barrier** 的 Mote（微粒）计数近似成「当前技能组的宝石个数」，
  而游戏里算的是**实际累积数**。
  ★ 具体位置：`poe2-engine/Poe2Game/Modules/CalcSetup.lua:2270` 附近 —— ★ 统计 Mote 技能数时
  **排除了** `fromNode` / `fromTree` / `fromItem` 来源的技能宝石（★ 升华天赋技能、装备授予技能），
  ★ 而这些宝石在游戏里同样贡献 Mote。
- **为什么没修**（★ 两个方向都试过，★ 记录在 `ADAPTER-STATE.md`）：
  | 补丁 | 结论 |
  |---|---|
  | ★ `patchMoteCountAllGems`（A8） | ★ 启用后生命 1944 -> **3063**（★ 国服 1726）★ **方向相反**（★ 它把全部宝石都算了，★ 而游戏只算部分）★ → 判为「机制猜测」，★ 停用 |
  | ★ `patchVirtuousMoteCount`（A12） | ★ 读 `data/virtuous_motes.json`（★ 那是**我们自己算的** str/dex/int）★ → **越界**（★ 违反「只提供数据」），★ 且该文件不存在 → 停用 |
- **复查方式**：★ `python poe2-kit/verify_panel.py`（★ 看 ws1 的 life 行）

## §2　fireResist +11（火抗）

- **现象**：★ 国服 69 · PoB2 80 · Δ **+11**
- **归属**：★ **PoB2 侧**，★ 不追、勿修
- **根因**：★ PoB2 侧**火焰净化光环**（`Skill:PurityOfFirePlayer`）的抗性取值差异。
  - ★ PoB2 的 mods 里有 **BASE 49** 来源于 `Skill:PurityOfFirePlayer`；
  - ★ 受控实验（★ 逐级扫描 L1..L20）得**光环值 = 30 + 有效等级**；
  - ★ 而 PoB2 技能表 `Data/Skills/act_int.lua` 的 `statSets[1].levels[L] = 22+(L-1)`，
    ★ 即 **PoB2 认定的有效等级比喂进去的高 9**；
  - ★ 交叉验证：★ **冰抗 / 电抗与国服完全一致（53 / 73）** → ★ 说明其余来源都对，
    ★ 差异**只在「只有火才有」的火焰净化光环上**；
  - ★ 排除我们喂错：★ 去掉装备词缀 / 装备基底隐含 / 天赋 / 升华 / 辅助宝石 / 获得技能 /
    珠宝里的**全部技能等级来源**后，★ 光环值**均不变**（★ 仍 49）→ ★ **+9 来自 PoB2 内部**，
    ★ 不在我们的数据里。
- **复查方式**：★ `python poe2-kit/verify_panel.py` + `python poe2-kit/ground.py "PurityOfFire"`

## §3　dex −10（敏捷）

- **现象**：★ 国服 181 · PoB2 171 · Δ **−10**
- **归属**：★ **PoB2 侧**，★ 不追、勿修
- **根因（★ 证据链待逐条核实）**：★ **TreeData 换版** —— ★ 国服树里有 **42 个「+5 属性」
  override 节点**（★ `GetTalentTree.json` 的 `skill_overrides`），★ PoB2 的树数据版本没有它们
  → ★ 少 2 个 +5 Dex = **−10**。
  - ★ 同类证据：★ 重建时 PoB2 打印 `missing node`（★ 本角色 **15 个**国服节点 PoB2 不认识）。
  - ★ ★ **「42 个 override 节点」与「15 个 missing node」的对应关系尚未逐条核实** ——
    ★ 这条根因的**证据链待逐条核实**（★ 复查动作见 `VERSION-UPGRADE.md` Step 4 ③）★
- **复查方式**：★ `ls poe2-engine/Poe2Game/Data/TreeData/` + `verify_panel.py`

## §4　evasion −3005（闪避）★ ★ **待定案**

- **现象**：★ 国服 13021 · PoB2 10016 · Δ **−3005**（★ PoB2 的闪避约为国服的 **77%**）
- **状态**：★ ★ **根因尚未定位（★ 待定案）** ★ ★ 它虽然被记在四条偏差清单里（★ 与
  `DEVIATION_SIGNATURE` 一致），★ ★ 但**归属与处置都还没定案**：★ 若最终定位到「PoB2 少建了一条
  GGG 规则」，★ 那它属于**该修的缺陷**（★ 不是「不追勿修」）；★ 若定位到「PoB2 自身的口径差异」，
  ★ 才是已知偏差。
- **已排除的候选**（★ 受控实验，★ 完整记录在 `ADAPTER-STATE.md` 的 A7 行）：
  | 候选 | 结果 |
  |---|---|
  | ★ (a)「未上限冷/雷抗 -> 闪避」 | ★ poe2-cn-wegame：10016 -> **13043**（★ 国服 13021，★ 误差 **+0.17%**，★ 看着像命中）；★ 但 poe2-cn-wegame-char2 -> **20259**（★ 国服 16835，★ **过头 +20.3%**）。★ 该补丁**无条件**注入 flag，★ 而抗性是**角色相关**的（★ wegame 冷53+雷73=126%，★ char2 冷78+雷69=147%）→ ★ **机制解释不成立** |
  | ★ (b)「敏捷 -> 闪避」 | ★ 引擎**只解析** flag（★ `ModParser.lua:2380-2381` 的 `NoDexBonusToEvasion`）★ **没有实现换算**；★ 按 1 敏捷 = 1 闪避注入后只 +659，★ **离 3005 很远** → 不成立 |
- **已知特征与它的适用范围**：★ ★ 「×1.30」这个比值**目前只有 poe2-cn-wegame 一个角色的实测**
  （★ 13021 / 10016 = 1.29998）。★ ★ **不能把不同 BD 的两个角色放在一起比**（★ char2 的 archetype
  是 `spell`、★ wegame 是 `projectile`，★ 两者**没有共同基准** —— 见 `HARD-CONSTRAINTS.md` §6.1 / §6.3）。
- **下一步（★ 不在本轮范围）**：★ 按 `HARD-CONSTRAINTS.md` §6.2，★ **在 poe2-cn-wegame 上继续做受控实验**
  （★ 改 quest 映射 / 改 more 因子计算），★ 看哪个改动能让闪避落到 13021 且不引入其他偏差。
  ★ ★ **不要为了凑 13021 去改适配层**（★ A7 已证会在别的角色上过头）。

---

## §5　Montante 基底属性（PoB2 0.26.0 已修复）

- **原现象**：PoB2 0.25.0 的 `Data/Bases/sword.lua` 里 Montante 有两个变体，
  属性分别是物理 48-101（暴击 5、攻速 1.25）与 81-190（暴击 7.5、攻速 1），
  与国服线上这把剑对不上。我们当时按「归属 PoB2、不追勿修」记下来。
- **国服实测**（角色样本 `GetEquipments.json` 的 Weapon 槽，Rare、ilvl 56）：
  物理伤害 86-129、暴击率 6.50%、每秒攻击次数 1.40；
  显式词缀含「物理伤害提高 26%」与「攻击速度提高 22%」，
  隐含「攻击技能的效果区域提高 20%」。
- **PoB2 0.26.0 的状态**：Montante 基底改成 物理 67-100、暴击 6.5、攻速 1.15，
  隐含「(15-20)% increased Area of Effect for Attacks」。
  加上物品自己那两条词缀：67 × 1.26 ≈ 85、100 × 1.26 ≈ 126、1.15 × 1.22 ≈ 1.40，
  **与国服实测一致**。
- **结论**：这条基底偏差**由 PoB2 0.26.0 修复**
  （上游 #2761 "Fix equipment and character import issues following the 1.0 data export"）。
  我们没有改过任何引擎数据，也没有伪造属性。
- **遗留的数字变化**：升级后同一角色的主 DPS 从 1571.64 变成 924.50
  （平均命中仍是 897.36，变化全在速度 1.7514 → 1.0302）：
  一部分是基底攻速纠正，一部分是上游 #2812 给若干技能补了基础攻击时间。
  这不是新的偏差，是**基线变了**；文档与报告里的旧 DPS 数字需要按新引擎重算。
## §6　口径与同步

★ 四条偏差的四个落点**必须指向同一个来源**（★ 见 `HARD-CONSTRAINTS.md` §6.4）：

| 落点 | 是什么 |
|---|---|
| ★ 判定源 | ★ `build_structure.py` 的 `known_deviations.items[].key`（★ 实测）★ |
| ★ 公开签名 | ★ `marginal_scan.DEVIATION_SIGNATURE`（★ 与判定源一致）★ |
| ★ 测试断言 | ★ `test_goal_driven.py` 的 T13c（★ 与判定源一致）★ |
| ★ 文档记录 | ★ 本文件 / `README.md` / `poe2-kit/BRIDGE.md` / `poe2-kit/AGENT-API.md` / `poe2-dev/VERSION-UPGRADE.md`（★ 与判定源一致）★ |

★ 任何一处改了，★ 另外三处必须同步。

★ ★ 相关的**适配层补丁与实验记录**见 `ADAPTER-STATE.md`；★ ★ **版本升级时的复查清单**见 `VERSION-UPGRADE.md` Step 4 / 4.1。