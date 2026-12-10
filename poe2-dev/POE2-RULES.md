# POE2-RULES.md —— PoE2 计算边界（自证版）

**这份文档是什么**：本项目在"国服数据 → PoB2 → 结论"这条链上真正依赖的 PoE2 规则清单。
每条都给出 **引擎出处（文件:行号）** 与 **复查命令**，所以规则不是抄来的清单，而是随时可自证的。

**为什么要自己取证**：PoE2 的机制边界会随版本变（本项目当前引擎对应 PoE2 0.5.x；1.0 预计 2026-12-11）。
抄来的清单会过期；带行号的清单**只需在升级后重查行号**。

**怎么用**：
- 转换层/适配层：改某个词缀的处理前，先看这里的规则与出处；
- 报告层：口径提示若涉及这些规则，引用本文而不是凭印象；
- 版本升级后：按本文末尾的"升级复查清单"逐条重查行号，改动只更新行号。

**出处记号**：
- `常量` = `Data/Misc.lua` 等数据表里的数值（规则的上限/系数）
- `实现` = `Modules/Calc*.lua` 里的计算代码（规则怎么生效）
- 两者都有就都写；只找到常量的，标注"仅常量可查，实现未定位"——**不作结论**。

---

## 1. 防御：护甲 / 抗性 / 格挡

### 1.1 全抗上限 75%
- **常量**：`Data/Misc.lua:149` `base_maximum_all_resistances_% = 75`（另有 `:252` 同值副本）
- **复查**：`grep -n "base_maximum_all_resistances" poe2-engine/PoE2Game/Data/Misc.lua`
- **对我们**：任何"补抗性"的建议都要留 overcap 余量（PoE2 抗性上限 75%，超 75% 无效）。
  报告里的抗性变化是**原始值**，不代表有效抗性。

### 1.2 元素抗性之间可转换
- **实现**：`Modules/CalcDefence.lua:871-878`（`ResistMax` 转换，`modDB:NewMod(resTo.."ResistMax", ...)`）
- **复查**：`grep -n "ResistMax" poe2-engine/PoE2Game/Modules/CalcDefence.lua`
- **对我们**：抗性转换类词缀会改变**有效抗性的分配方式**，面板原始值与有效值可能不同
  （本项目已知偏差里"火抗 +11"就属此类，见 `poe2-dev/DEVIATIONS.md`）。

### 1.3 格挡上限 50%
- **常量**：`Data/Misc.lua:151` `object_inherent_base_maximum_block_%_from_ot = 50`
- **实现**：`Modules/CalcDefence.lua:1006`（`output.BlockChanceMax = ... BaseBlockChanceMax`）
- **复查**：`grep -n "BlockChanceMax" poe2-engine/PoE2Game/Modules/CalcDefence.lua`
- **对我们**：面板"格挡率"要按 50% 上限解读。

### 1.4 护甲破坏（对普通怪 / 魔法怪）
- **常量**：`Data/Misc.lua:225-226`（普通怪 200% / 魔法怪 100%）
- **实现**：**未定位到**（CalcSetup/CalcDefence 未直接命中该常量名）
- **复查**：`grep -rn "armour_break_amount" poe2-engine/PoE2Game/`
- **对我们**：暂作参考；实现未定位前，不据此下"护甲已被破"的结论。

### 1.5 混沌伤害对能量护盾的倍率
- **实现**：`Modules/CalcDefence.lua:3208-3213`（`chaosESMultiplier` 参与 ES 池计算）
- **复查**：`grep -n "chaosESMultiplier" poe2-engine/PoE2Game/Modules/CalcDefence.lua`
- **对我们**：护盾流角色的"有效生命"不能用简单相加估算。

---

## 2. 资源：魔力 / 灵力(Spirit)

### 2.1 基础最大魔力 200
- **常量**：`Data/Misc.lua:250` `base_maximum_mana = 200`
- **复查**：`grep -n "base_maximum_mana" poe2-engine/PoE2Game/Data/Misc.lua`
- **对我们**：魔力基数小 → **魔力的边际价值高**（per-100-mana 类增伤词缀在 PoE2 收益显著）。
  这正是本项目实测到的现象：换"放大戒指加成"的腰带 → 魔力 +1025 → 电球 DPS +10583。

### 2.2 每级魔力 +4、生命 +12
- **常量**：`Data/Misc.lua:157`（`mana_per_level = 4`）、`:156`（`life_per_level = 12`）
- **复查**：`grep -n "mana_per_level\|life_per_level" poe2-engine/PoE2Game/Data/Misc.lua`
- **对我们**：等级带来的魔力/生命是线性的小项，不构成优化方向。

### 2.3 预留（Reservation）：生命 / 魔力 / 灵力
- **实现**：`Modules/CalcDefence.lua:177`（`calcs.doActorLifeManaSpiritReservation`）、
  `:190-191`（`ExtraManaReserved` / `ExtraSpiritReserved`）、
  `:217-224`（`pool.Mana.baseFlat = manaReservationFlat`；`ManaCostGainAsReservation` 时
  **技能的魔力消耗计入灵力预留**：`pool.Spirit.baseFlat += ManaCostBase + cost.Mana`）
- **复查**：`grep -n "doActorLifeManaSpiritReservation\|ManaCostGainAsReservation" poe2-engine/PoE2Game/Modules/CalcDefence.lua`
- **对我们**：**PoE2 的预留优先占灵力（Spirit），不是魔力**。所以"预留型"辅助宝石会挤占 Spirit，
  影响的是"精魂"类属性，而不是直接减少魔力池 —— 这与 PoE1 完全不同，**不可套用 PoE1 经验**。

### 2.4 灵力池 = Spirit − SpiritUnreserved
- **实现**：`Modules/CalcDefence.lua:195`（`breakdown.SpiritReserved = { reservations = { } }`），
  资源池统一处理见 `:87`（`for _, res in ipairs({ "Life", "Mana", "Spirit" })`）
- **复查**：`grep -n "SpiritReserved\|SpiritUnreserved" poe2-engine/PoE2Game/Modules/CalcDefence.lua`
- **对我们**：面板"精魂"是总量，实际可用 = 总量 − 预留；换装备时看**可用**部分，不是总量。

---

## 3. 技能组与武器组

### 3.1 跨武器组增益不计入主输出（issue #510）
- **实现**：`Modules/Calcs.lua:317`（`local crossSetSkill = groupSet ~= initialWeaponSet`）、
  `:326`（`canCacheSkill = not crossSetSkill and ...`）
- **复查**：`grep -n "crossSetSkill" poe2-engine/PoE2Game/Modules/Calcs.lua`
- **对我们**：**双武器组角色的 DPS 是"两套武器合并进同一环境"的值**，与游戏内"临时切武器"的口径不同 →
  绝对值不可直接与游戏内比较（同一口径下的相对排序可用）。
  本项目已在报告里对此出口径提示（`panel_comparability.not_directly_comparable`）。

### 3.2 双武器组：天赋按 allocMode 分组
- **实现**：`Modules/CalcSetup.lua:348-360`（`node.allocMode ~= 0` → `Condition var = "WeaponSet"..allocMode`）
- **复查**：`grep -n "allocMode" poe2-engine/PoE2Game/Modules/CalcSetup.lua`
- **对我们**：换天赋/珠宝时，若节点属 allocMode=1/2，只在一套武器组生效 → **换装前要确认节点归属**。

### 3.3 资源转换（护甲/抗性/能量护盾 ⇄ 魔力等）按槽位逐件进行
- **实现**：`Modules/CalcDefence.lua:1400-1421`（`breakdown.slot(slot, "<来源> to <目标> conversion", ...)`）
- **复查**：`grep -n "to .* conversion" poe2-engine/PoE2Game/Modules/CalcDefence.lua`
- **对我们**：转换只覆盖**当前计算环境在身的装备槽**；另一武器组的装备不参与（与 3.1 同源）。

---

## 4. 本项目已知的 PoB2 未建模/未对齐项

> 面板层面的已知偏差与归因见 `poe2-dev/DEVIATIONS.md`（四条偏差的根因推导）；★ 适配层补丁与实验记录见 `poe2-dev/ADAPTER-STATE.md`（含 quest 加成的处置结论）。

这些不是规则，而是**PoB2 侧的实际缺口**，每条都可用 `poe2-kit/ground.py` 查证：

| 项 | 状态 | 查证方式 |
|---|---|---|
| 图腾类技能（Spell Totem）不建为技能组 | PoB2 不把 companion/图腾建成 socket group → 伤害算不出 | `python poe2-kit/ground.py "Spell Totem"` |
| 召唤物（companion）伤害不进 build 主输出 | 同上 | `python poe2-kit/ground.py "The Stars Answer"` |
| 特定词缀文本对齐但数值不生效 | GGG 数据有、ModParser 无规则 → `data_only` | `python poe2-kit/ground.py "<英文措辞>"` |

> 本表与 `poe2-dev/POB2-NOT-MODELED.md` 互补：那份是"声明清单"，这份是"怎么自己查"。

---

## 5. 升级复查清单（PoE2 1.0 前后各做一次）

1. 逐条重跑本文各条的**复查命令**，行号变了就更新行号；**规则本身变了**（数值/条件不同）才改规则陈述。
2. `python poe2-kit/guardrails.py` —— 检查手写映射的英文目标在 GGG 数据里仍存在、且无 PoE1 术语混入。
3. `python poe2-kit/ground.py "<某机制>"` —— 对关键机制复核 PoB2 建模状态。
4. `python poe2-kit/verify_all.py --json` —— 四道闸门仍全绿（词典/数据/数值/物品原值）。
5. 若 PoB2 新增/删除了 GGG 词缀：用**开发工作树**里的 `build_lexicon.py` + `fill_lexicon.py` 重建词典
   （这两个脚本不在公开仓库，需在开发工作树 `poe2/` 下执行），再跑
   `python poe2-kit/verify_lexicon.py` 确认回到 100%（步骤细节见 `poe2-dev/VERSION-UPGRADE.md`）。

**本文只写"本项目算得准"所依赖的规则**，不是 PoE2 全部规则；未定位到实现的条目已标注，不作结论。
