# 适配层补丁状态清单（哪个生效、依据是什么、实验结论）

> 原则（见 `HARD-CONSTRAINTS.md`）：**只提供数据，不做推算**。
> 所以每个补丁都必须归入下面三类之一，并写明依据：
> - **数据**：把原数据里已有的值按 PoB2 期望的形态喂进去（合法）
> - **PoB2 缺陷修复**：PoB2 自己的代码/数据有错（ID 写错、规则缺失），
>   我们按 **GGG 的原始语义**纠正它（合法，但必须逐条给出证据）
> - **机制猜测**：我们自己写规则/公式（**不合法**，默认不启用）

## 当前生效的补丁

| 补丁 | 类别 | 做什么 | 依据 | 验证方式 |
|---|---|---|---|---|
| `patchArmourData` | **数据** | 把国服 `GetEquipments.properties` 里**游戏算好的**护甲/闪避/护盾原值，通过 `ArmourData` LIST mod 覆盖 PoB2 的重算值 | PoB2 的 `Item.lua:BuildModList` 只从基底+词缀重算，拿不到唯一装备的最终值；国服 API 给的就是游戏原值 | 闸门 G4（物品原值）逐件比对 |
| `patchMeleeSkillGemIds` | **PoB2 缺陷修复** | 把 `Data/CharacterMeleeSkills.lua` 里 12 个错误 ID 前缀（`Metadata/Items/Gem/`）改成 `Data/Gems.lua` 实际用的（`Metadata/Items/Gems/`） | PoB2 两个数据文件的 ID 前缀不一致 | 战矛突刺等 melee 技能能被识别（之前显示 ?） |
| `patchEvasionAndES` | **PoB2 缺陷修复** | 把 ModParser 解析出的 `EvasionAndEnergyShield`（单 stat）拆成 `Evasion` + `EnergyShield`（两个） | PoB2 自己的 `ModParser.lua:256` 把 evasion and energy shield 映射成单 stat，而 `CalcDefence.lua:1356-1359` 的 resourceList 只消费 {Evasion, ArmourAndEvasion, Defences} / {EnergyShield, Defences} —— **单 stat 没人消费，这条词缀整条失效**；GGG 原意就是两个属性各加 N% | 面板对照：护盾/闪避与国服一致 |
| `patchLegacies` | **机制猜测（风险）** | 用 modDB 里 `MagesLegacyEffect` 的 inc 值，按 Mageblood 每多一件多叠一层的公式给 legacy 效果加权 | **我们自己写的公式**，游戏规则未核实 | 未用面板逐项验证过 |
| `patchSkillOverrideAttrs` | **数据** | 把国服 `skill_overrides` 里每个升华节点实际选哪个属性写进 PoB2 的 `node.sd` | PoB2 的属性节点要靠 option 下标决定给什么属性（`PassiveSpec.lua:1010`），PoB2 自己挑一个 | 属性天赋 43/43 全对上 |

## 不生效的补丁（保留代码但不调用，附实验结论）

| 补丁 | 类别 | 不启用的理由（实测） |
|---|---|---|
| `patchMoteCountAllGems`（A8） | 机制猜测 | **实测方向相反**：启用后生命 1944 -> **3063**（国服 1726，PoB2 本来就偏高 218）。游戏里只算部分宝石，它把全部都算了。另外它 `require("Modules/CalcBase")`：斜杠键会加载出**另一个模块实例**、patch 不生效，还会打乱导入顺序（实测 `ImportTab:1540` 报 gmatch nil、导入失败） |
| `patchVirtuousMoteCount` | **越界** | 读 `data/virtuous_motes.json`，那里面是**我们自己算的** str/dex/int，属于外部推算数据，违反只提供数据。该文件当前不存在，函数直接返回 false |
| `patchResistancePenalty`（A6） | 越界（猜 PoB2 内部参数） | 实测**无效**：PoB2 导入时重置 configTab，`apply()` 阶段设的值被覆盖（FireResist BASE 仍是默认档）。且逐档扫描证明抗性惩罚档位对火/雷/冷抗**面板值完全无影响**（只改上限） |
| `patchResToEvasion` | 机制猜测 | 注释自述：只在 char1 上偶然吻合（比值 0.992），char2 明显过头（0.765） |
| `patchUniqueDB` | 未接线 | 从未被调用（唯一装备的固有词缀走转换层的 `_unique_enrich`） |
| `patchMissingModRules` | 未接线 | 从未被调用 |

## 怎么加新补丁（必须走完这张表）

1. 先在 **PoB2 源码**里找到缺陷位置（行号），确认是 PoB2 错了而不是我们少喂了数据
2. 用 GGG 自己的数据（`Data/ModCache.lua` / `Data/StatDescriptions/` / `Data/QuestRewards.lua`）确认正确语义
3. 在角色目录里做受控实验（改前/改后各跑一次 build，比对面板）
4. 写进本表：类别 / 依据 / 验证方式
5. **机制猜测类默认不启用**（除非用户明确要求，且需注明这是我们的模型不是游戏规则）

## 已知的改 PoB2 语义风险

`patchEvasionAndES` 与 `patchLegacies` 会改变 PoB2 的行为：
- 如果 PoB2 上游修好了对应缺陷，我们的补丁会与之冲突（重复计算）
- `upgrade_check.py` 应在版本更新时复查这两处
