# BRIDGE.md —— PoB2 桥接层（Agent 获取 PoB2 结果的唯一入口）

> 只搭桥，不修数据；只读结果，不写输入。
> 本层代码：`poe2/pob2_bridge.py`（模块 + CLI）；测试：`poe2/test_bridge.py`（26 项断言，独立于 PoB2 运行）。

## 0. 为什么需要桥接层

Agent 不能直接调 PoB2、不能读 WeGame 原始数据、更不能"尽力修正"。
桥接层把管线产物（PoB2 算好的结果）包装成 Agent 可消费的工具，并强制：

1. **闸门/strict 不通过 => 一切分析工具拒绝**（`ok:false, refused:true`，CLI exit 2），Agent 不得继续 BD 分析；
2. **DPS 必须带四元组口径**（组 / 武器组 / 每次命中 / 暴击），缺一项即失败，不猜测；
3. **面板按武器组分列**（ws1/ws2 两套数字，不得只给一套）；
4. **只读管线产物**，绝不写任何 PoB2 输入（XML/词缀行/辅助宝石行/珠宝条目）。

## 1. 数据流（桥接层只出现在箭头右侧）

```
WeGame 原始数据 ──(wegame_to_char_data.py --strict)──> char_data.json + char_data_alignment.json
char_data.json ──(run_build.py：两次独立进程 ws1/ws2)──> pob2_output.json（含 panels + 快照）
char_data.json ──(scan_all_dps.py：19 组 × 2 武器组)──> all_skill_dps.json
闸门 G1~G4 ──(verify_all.py)──> verify_all.json
                                                    │
                              pob2_bridge.py 只读这 4 个产物 ──> Agent
```

桥接层可读（全部是管线产物，非 WeGame 原始数据）：

| 文件 | 生产者 | 内容 |
|---|---|---|
| `data/pob2_output.json` | run_build.py（ws1+ws2 双进程） | 面板 panels.ws1/ws2、items/jewels/socketGroupsDetail 快照 |
| `data/all_skill_dps.json` | scan_all_dps.py | 19 组 × 2 武器组 DPS 扫描（含四元组口径） |
| `data/verify_all.json` | verify_all.py | G1~G4 闸门状态 |
| `data/char_data_alignment.json` | 转换器 | 对齐报告（`lexiconUnresolved` = strict 状态） |

## 2. 工具清单

| 工具 | 返回 | 口径说明 |
|---|---|---|
| `check_gates()` | 闸门 + strict 状态 | 任一红 => `refused:true` |
| `get_main_dps()` | 主输出 DPS **四元组** | 组 11 / 武器组 2 / 每次命中 377166 / 暴击 64.6%（旋龙 Twister 1447736，当前管线口径；旧 561746 为旧管线产物，见 HANDOFF §31）；缺项即失败。**数据源**：读 `all_skill_dps.json` 的 DPS 最高行（不读 panels）——fixture 改写 all_skill_dps.json 时四元组校验才会一致；panels 只供 `get_panel_by_weapon_set()` |
| `get_panel_by_weapon_set(ws)` | ws1 或 ws2 面板 | 两套面板实测不同：ws1 Int 196 Ev 10016 Ar 2508 ES 3639 Spirit 167 / ws2 Int 191 Ev 8551 Ar 2283 ES 3416 Spirit 267 |
| `get_skill_groups()` | 19 组 + 辅助宝石连接 | `weaponSetLabel`=静态绑定(Both/Set1/Set2)；`effectiveWeaponSet`=扫描口径（该组技能实际生效的武器组） |
| `get_equipped_items()` | 16 装备（PoB2 英文口径） | unique 名+base 全英文；稀有名被 PoB2 自身破坏（见 §4），附 `cnName` 管线原始名对照 |
| `get_jewels()` | 7 珠宝 + 天赋树影响标注 | `affectsTree` 由 PoB2 解析的 GGG 原版措辞判定：Ritual Jewel(共鸣) / Split Personality(职业起点) / Time-Lost Emerald ×2(天赋数值改写) |
| `get_known_deviations()` | 四条已知偏差 | 生命 +218 / 火抗 +11 / 敏捷 −10 / 闪避 −3005，全部归属 PoB2 侧，**不追、勿修** |
| `get_dps_rows()` | 全部 DPS 扫描行 | 供边际收益扫描提取指定技能行（如 Twister）；不猜测、不排序改写；行按 (socket 组, 武器组) 唯一（生产者 scan_all_dps.py 的去重键，见「结构提取层」章节） |
| `get_build_state()` | 构建状态快照 | `allocatedNodes`（=155 基线）+ 珠宝 `jewelRadiusIndex/jewelRadiusLabel/conquered`；供珠宝替换校验（半径/征服态不得被无意改动） |
| `get_group_facts()` | 每组结构事实 | `boundWeaponSet`(both/ws1/ws2) + 主动技能 `gemType`/`tags`/`skillTypes` + 辅助宝石类型；结构层 role 判定的唯一依据 |
| `get_alloc_mode_facts()` | allocMode 分布 | ws1/ws2/共用 三桶的天赋节点（allocMode=1/2/0），即"哪些节点属于哪个武器组" |
| `get_jewel_facts()` | 珠宝改树证据 | PoB2 解析出的 jewelData 机制 + 实际生效节点计数（leapLikeAffectedNodes / radiusNotableNodes / alternateStartAllocatedNodes） |
| `get_mote_facts()` | Mote 机制 | 技能 statSet 里出现 `*MoteSkillCount` 倍率的组 |
| `get_ascendancy_facts()` | 升华节点 | 已分配升华节点（spec.allocNodes 中 ascendancyName 非空） |

CLI：`python poe2/pob2_bridge.py <check-gates|main-dps|panel --ws N|skill-groups|items|jewels|dps-rows|build-state|group-facts|alloc-modes|jewel-facts|mote-facts|ascendancy-facts|deviations|all> [--data-dir DIR]`
退出码：`0` 成功 / `2` 拒绝或失败（拒绝时 stdout 为 `{"ok":false,"refused":true,"reason":...}`）。

## 3. 拒绝语义（失败即报告，不得继续）

- 闸门任一红（`verify_all.json` 的 `gates[].pass=false`）=> 拒绝；
- 转换器 `--strict` 失败（对齐报告 `lexiconUnresolved` 非空）=> 拒绝；
- 产物缺失/损坏 => 拒绝；
- 口径不完整（如主输出 crit=null）=> 拒绝，**不猜测**。

测试 T3/T4/T5/T6 分别覆盖：闸门红、strict 失败、产物缺失、口径不完整 —— 全部拒绝。

## 4. 实测发现的两个 PoB2 侧事实（桥接层如实暴露，不修）

1. **稀有装备 CN 名变 "?"**：PoB2 的 `sanitiseText`（Common.lua:345）`:gsub("[\128-\255]", "?")`
   把一切非 ASCII 字节换成 "?" —— 这是 PoB2 自己的"unicode 支持"注释行。
   因此稀有装备在 PoB2 侧显示 `?????? ??????, Soaring Spear`；英文口径以 `baseName` 为准，
   桥接层附 `cnName`（管线输入原始名，对照用，非 WeGame 原始数据）。unique 名不受影响。
2. **`GetSocketGroupWeaponSet` 对 "Both" 组返回当前武器组**（SkillsTab.lua:1398-1405），
   快照里的动态 `weaponSet` 不可靠；桥接层改用静态 `weaponSetLabel` + 扫描口径 `effectiveWeaponSet` 双层口径。

## 5. 硬约束对照（任务要求 -> 实现位置）

| 要求 | 实现 |
|---|---|
| 禁止修改任何 PoB2 输入 | 桥接层只读 4 个产物，无任何写路径 |
| 禁止"修正"四条已知偏差 | `get_known_deviations()` 只报告不修改；偏差表标注"不追、勿修" |
| 偏差查询是只读说明 | `get_known_deviations()` 返回的是说明，不是修正入口；**任何试图修正偏差的请求都应被拒绝**（桥接层无修正入口，扫描结果中偏差字段变化标注"已知偏差，不计入替换失败"） |
| DPS 必须带口径 | `get_main_dps()` 四元组缺项即失败（T1/T6） |
| 面板按武器组分列 | `panels.ws1/ws2`（T2 实测差异字段 6 个） |
| 只读 pob2_output.json 和闸门 JSON | `_load()` 白名单 4 文件 |
| 失败即报告，不得继续 | 拒绝 => exit 2（T3/T4/T5） |

## 6. 测试（独立可跑，不依赖 PoB2 进程）

```
python poe2/test_bridge.py     # 26 项断言，全过 exit 0
T1 主输出 DPS 四元组口径（组 11 / 武器组 2 / 每次命中 / 暴击）
T2 ws1/ws2 面板分列且不同（实测差异：mana/spirit/energyShield/evasion/armour/int）
T3 闸门为红 => 拒绝分析        T4 --strict 失败 => 拒绝分析
T5 产物缺失 => 拒绝分析         T6 口径不完整 => 拒绝，不猜测
T7 技能组口径（静态标签 + 扫描有效武器组）+ 稀有装备管线原始名
```

测试用临时 fixture（复制真实产物再篡改关键字段），不改动任何真实产物。
`--data-dir` 覆盖数据目录即为此设计。

## 7. 与管线的关系（本次唯一改动）

- `run_build.py`：改为**两次独立进程**（A4：同进程多次计算被武器组切换污染）——
  run A = ws1（主组 1）、run B = ws2（自动取第一个 ws2 组），合并为 `panels`；
  顶层字段保留 ws1 口径向后兼容。
- `load_probe.lua`：新增快照 `items/jewels/socketGroupsDetail`（全部来自 PoB2 自身解析结果）+ `cnName` 对照。
- `wegame_to_char_data.py`：对齐报告持久化 `lexiconUnresolved`（strict 状态来源）。
- 数据管线本身（词典/翻译/闸门）**未动一行**。

---

## 结构提取层（build_structure.py）

在桥接层之上的**角色无关**结构分析层：让 Agent 先知道「这个 BD 的骨架是什么」，
而不是依赖硬编码的「组 11 是主输出」。

```
python poe2/build_structure.py                       # → poe2/build_structure.json
python poe2/build_structure.py --data-dir DIR --out X # 指定产物目录/输出路径
```

**硬约束**
- 本层只经桥接层读数据（import pob2_bridge.Bridge），**不直接 open() 任何 JSON**。
- 所有分类、判定、枚举值由**代码中的确定性规则表**产出；LLM 不参与 role/archetype/主输出判定，
  只负责读 build_structure.json 后用自然语言解释。
- 判定依据只用 PoB2 自己的原生标签（`gemType` / gem `tags` / `grantedEffect.skillTypes`），
  **绝不用技能名硬编码**。
- 四条已知偏差（生命+218 / 火抗+11 / 敏捷-10 / 闪避-3005）归属 PoB2，输出中只标注「已知偏差」，不据此做任何判定。

### 输出字段与判定规则

| 字段 | 内容 | 判定规则 | confidence |
|---|---|---|---|
| `main_damage_skill` | `{socket_group_id, skill_name, weapon_set, dps_quadruple}` | 遍历所有 (组 × 武器组) 组合取 PoB2 DPS 最高者，**排除** role ∈ {aura, herald, utility, movement} 的组；**trigger 不排除**（DPS 为 0/null 自然不会当选；若它是最高 DPS，它就是主输出）；四元组（组/武器组/每次命中/暴击）与 `get_main_dps()` 逐字段一致，不一致则 confidence=low 并附 unresolved_reason | high（与桥接层一致时） |
| `skill_groups[]` | `{id, label, active_skill, supports, bound_weapon_set, role}` | 两阶段：①按 skillTypes 判角色种类（aura/herald/movement 优先；否则伤害型 → damage_candidate；否则 utility）；②可当选集合 {damage_candidate, trigger} 中 DPS 最高者 = main_damage，其余 damage_candidate = secondary_damage、trigger 未当选 = trigger | high（规则命中）/ low + unresolved_reason（未命中或伤害组缺 DPS 行） |
| `weapon_set_usage` | 每武器组：绑定组 / allocMode 节点 / 面板差异字段 | 绑定组来自 `get_group_facts().boundWeaponSet`；allocMode 节点来自 `get_alloc_mode_facts()`（1=仅武器组1，2=仅武器组2，0=共用）；面板差异字段 = ws1/ws2 面板逐字段比对；主组取 `get_panel_by_weapon_set(ws).mainSocketGroup` | high |
| `build_archetype` | `{primary_tag, secondary_tags}` | 先看主输出技能的 gem `tags`（minion/totem/trigger/dot/melee/projectile/spell），无命中再看 skillTypes；`hybrid` 仅当技能自身 tags 同时含 melee/projectile/spell 中的 ≥2 个向量（辅助宝石 tags 只进 secondary_tags，不升 hybrid——辅助 tags 反映链接元素/触发来源，不代表技能伤害体系）；副标签取辅助标签分布 | high / medium |
| `mechanic_dependencies[]` | `{type, source, description}` | 见下表 | high（有生效证据）/ low（仅声明未生效） |

**role 枚举**：`main_damage` / `secondary_damage` / `aura` / `herald` / `trigger` / `utility` / `movement`
**archetype 枚举**：`melee` / `projectile` / `spell` / `minion` / `totem` / `trigger` / `dot` / `hybrid`

### mechanic_dependencies 类型与证据

| type | 判定依据（PoB2 原生） | 当前角色实测 |
|---|---|---|
| `timeless_jewel_tree_override` | jewelData 的 `fromNothingKeystone`(resonance) / `alternateClassStart` / `timeLostRadiusOverride` / `funcList` + **实际生效节点计数**（`node.intuitiveLeapLikesAffecting` / 半径内 notable / 跨起点 path 链） | 3 颗实际生效：Ritual Jewel(9 节点)、Time-Lost Emerald ×2(4+14 notable 改写)；Split Personality 声明但 0 生效 → confidence=low |
| `weapon_set_swap` | allocMode=1 与 allocMode=2 节点数均 > 0 | ws1 24 / ws2 24 |
| `ascendancy_override` | 已分配升华节点（ascendancyName 非空） | 9 个 |
| `unique_item_mechanic` | 唯一装备的 PoB2 mod 名（`MagebloodEquipped` / `GrantedPassive` / `Keystone` 等） | Mageblood 法术核心、头盔 keystone、护符授予被动 |
| `mote_stack` | 技能 statSet 出现 `*MoteSkillCount` 倍率 | Virtuous Barrier（美德壁垒 Mote） |
| `unknown_mechanic` | 规则表未覆盖的技能标签 / 珠宝机制 | 假角色 fixture 已验证走此分支（不静默丢弃） |

### unknown_mechanic 降级处理

- 规则表未命中的技能组：role 兜底为 `utility`，**confidence=low** + `unresolved_reason`，
  同时在 `mechanic_dependencies` 追加一条 `unknown_mechanic`，`rawSource` 保留原始 PoB2 标签。
- 声明但未生效的珠宝机制：`activeMechanisms` 为空、`declaredOnlyMechanisms` 列出声明项，
  confidence=low + unresolved_reason 说明「当前天赋分配中无该机制实际生效的节点」。
- 顶层 `unresolved` 段汇总所有 low confidence / unknown 项。
- **绝不猜一个枚举值糊弄过去**：拿不准就 low + 说明原因。

### dps_by_group 完整性（DPS 行去重键）

`all_skill_dps.json` 的行**必须按 (socket 组, 武器组) 唯一**，不得按技能名去重。
历史缺陷：`scan_all_dps.py` 旧版按技能名去重（`best[skill]`），同名技能出现在多个组时
（Spear Stab 在组 1 与组 19、Spear Throw 在组 3 与组 4）只保留一行，导致组 1 / 组 3
在 `dps_by_group` 里没有 DPS。已修复为按 `(gi, ws)` 去重（`diag_wsscan.lua` 本就逐组 ×
逐武器组输出，修复后产物 34 行 = 19 组各自绑定武器组的并集）。

结构层配套断言：所有 role ∈ {main_damage, secondary_damage} 的组，`evidence.dps` 不得为
null；为 null 则 confidence=low 并附 unresolved_reason（"扫描产物缺行，伤害量无法确证"），
**不得静默留空**。

### 泛化验证（test_structure_fixtures.py，45 项断言）

在真实产物副本上做受控变换（`--data-dir` 覆盖），3 个结构差异极大的 fixture 全部通过：

| fixture | 结构 | 关键结论 |
|---|---|---|
| A 纯召唤 BD | 组 11 改 minion 标签 + minion 辅助；删全部珠宝；组 5 改 ["Minion"] | archetype=minion、主输出=组 11、无 timeless_jewel_tree_override、组 5 不再是 aura |
| B 纯触发 BD | 组 10（trigger）DPS 设全场最高、组 11 调低 | 主输出=组 10 / 武器组 1（该组实际生效武器组）、role=main_damage、confidence=high、rule 文案不含 trigger。注：本 fixture 验证 trigger 组可当选主输出，不代表真实 COC 结构；真实 COC 的主输出通常是被触发技能（damage_candidate），走普通主输出路径 |
| C 单武器组近战 BD | 删 panels.ws2 与全部 ws2 行；组 1 设最高 DPS | ws2.available=false + unresolved_reason 非空、主输出=组 1 / 武器组 1、archetype=melee、ws1.mainGroup == 面板 mainSocketGroup、缺行伤害组（组 4）low + unresolved_reason |

每个 fixture 另做组号受控变换（主输出组 id → 99）：`main_damage_skill.socket_group_id`
跟着变、武器组 / confidence / archetype 不变 —— 证明判定不依赖组号硬编码。

### 扫描归因（marginal_scan.py / pareto_scan.py）

每条扫描记录带五个归因字段：`affectedRole` / `affectedGroupId` / `affectedWeaponSet` /
`effectKind` / `attributionSource`（外加 `confidence` / `unresolvedReason` / `affectedDeltaDps`）。
一条变体若同时影响多个组，拆成多条记录，每条带各自的归因，不得合并成一个笼统 ΔDPS。

**effectKind 判定规则（写死在代码，无 LLM）**：

| 条件 | effectKind |
|---|---|
| DPS 行按 (组, 武器组) 比对发现变化，按组聚合（同组 ws1/ws2 两行合并为一条记录，`deltaByWeaponSet` 记录每武器组增量），且受影响组 role ∈ {main_damage, secondary_damage, trigger} | `dps_change`（confidence=high） |
| 变体主 ΔDPS 为零但 ws1/ws2 面板有字段变化 | `panel_only`（与组 dps_change 记录并存：组记录描述各组 DPS 变化，panel_only 描述"主输出 DPS 未变、面板变了"这一事实） |
| 两者皆无 | `no_effect` |
| DPS 变化但角色非伤害/触发（如 utility） | `dps_change` + confidence=low + unresolved_reason（归因存疑） |

**tree_effect 降级**：珠宝替换（jewel_remove / jewel_swap）影响天赋树、不直接对应某个
socket group → 单条记录：`affectedRole=tree_effect`、`affectedGroupId=null`、
confidence=low + unresolved_reason（"珠宝改树，不绑定单一技能组"），attributionSource 指向
`build_structure.mechanic_dependencies[timeless_jewel_tree_override]`。

**归因字段来源（不硬编码）**：`affectedRole` / `affectedWeaponSet` 一律从
`build_structure.json` 的 `skill_groups[].role` / `bound_weapon_set` 读取；DPS 变化组经
`get_dps_rows()` 行比对发现；面板变化经 `get_panel_by_weapon_set()` 字段比对发现。
`attributionSource` 记录归因来自结构层哪个字段（如
`build_structure.skill_groups[11].role + bound_weapon_set + get_dps_rows() 行比对`）。

**Pareto 组合归因**：`pareto.json` 每个组合项带 `contributions` 数组，每项含
affectedRole / affectedGroupId / affectedWeaponSet / effectKind / affectedDeltaDps，
让 Agent 能说"组合 2 的 +1,578,752 里主输出贡献 X、副输出贡献 Y、面板变化 Z"。
组合验证按 id 去重后应用变体（一条变体多条归因记录时不重复应用）。

### 与扫描脚本的耦合

`marginal_scan.py` / `pareto_scan.py` 已改为从 `build_structure.json` 读取主输出组与扫描目标，
不再硬编码组号或技能名；每条记录带 `socketGroupId` / `weaponSet` / `scannedGroupId`，
复现命令带 `--ws1-group` / `--ws2-group` 参数。


### schema 1.1 新增：weapon_set_role / skill_group_bindings / support_to_main（2026-11-29）

把"哪套武器组是核心、哪套是辅助、辅助组如何服务主输出"从隐含信号变成显式结构字段。
全部由代码内确定性规则产出（关键词表写入 build_structure.py），不靠 LLM、不硬编码组号。

**weapon_set_role**（`{ws1:{role,confidence,evidence}, ws2:{...}}`，role 枚举
core_damage / secondary_damage / support）：
1. core_damage：主输出组所属武器组（`main_damage_skill.dps_quadruple.weaponSet`）且其绑定组
   含 main_damage → high。注意 main_damage 组 bound_weapon_set 可能为 both，但主输出行按
   dps_quadruple.weaponSet 归属，不因此把两套都判 core。
2. secondary_damage：不含核心，且「该武器组面板主组 DPS ≥ 核心武器组面板主组 DPS 的 10%」
   或「绑定的 secondary_damage 组数 > 0」→ high。面板主组 DPS = 桥接层面板 mainSocketGroup
   对应组在该武器组的 DPS 行（经 get_dps_rows()，桥接层 panel 无 TotalDPS 字段）。
3. support：以上都不满足 → high；面板不可用（单武器组构筑）→ support + low +
   unresolved_reason（不猜）。
4. evidence 含：bound_main_damage_group_ids、panel_main_group_dps、ratio_vs_core、
   secondary_damage_group_ids、alloc_damage_count / alloc_defense_count。

**alloc_mode_tendency 关键词表**（大小写不敏感子串匹配节点名 dn）：
- 伤害向：Damage / Critical / Projectile / Attack Speed / Skill Speed / Spear / Javelin /
  Throatseeker / Instability
- 防御向：Deflection / Evasion / Armour / Blind / Flask / Stimulants / Bond of the Wolf /
  Sand in the Eyes
- 倾向占比 = 伤害向/(伤害向+防御向)（识别单倾向节点为分母）；> 60% 判对应倾向，否则 mixed；
  分母为 0 → mixed。同时含两类关键词或不在关键词表的节点不进分母，但存在时
  confidence=low + unresolved_reason（不静默猜）。
- 实测：当前角色 ws2=damage_oriented(19/19，low：Kite Runner 等 5 节点不在表内)、
  ws1=defense_oriented(11/18，low：Intelligence/Acceleration/Dexterity 不在表内)。

**skill_group_bindings**（19 组）：每组 `{group_id, active_skill, role, bound_weapon_set,
alloc_mode_node_count, alloc_mode_node_names, alloc_mode_tendency(+_confidence,
+_unresolved_reason)}`。allocMode 节点从 `get_alloc_mode_facts()` 读；bound=both 的组按
两套武器组合并节点判倾向（两套倾向相反时合并占比自然落 mixed）。

**support_to_main**：role ∈ {aura, herald, utility, trigger} 的辅助组按绑定关系分三桶：
bound_both（对两套武器组都生效）/ bound_core_ws（只绑核心武器组，对主输出有直接加成）/
bound_support_ws（只绑辅助武器组）。条目 `{group_id, active_skill, role, bound_weapon_set}`。
**不量化辅助组对主输出的 DPS 贡献**——那是边际扫描（marginal_scan/pareto）的事，结构层只
标记"哪些辅助组在服务主输出"。

**降级处理**：面板不可用 → support + low + unresolved_reason；关键词表未覆盖节点 →
tendency 按识别节点判 + confidence=low；schema_version 升 1.1（1.0 产物无这三个字段，
get_structure_summary 的 weapon_set_role 为空 dict，兼容不报错）。

### schema 1.2 新增：enabler / defensive_pivot / dual_core + cross_weapon_set_links + pob2_computation_boundaries（2026-11-29）

**weapon_set_role 枚举扩展**（优先级从高到低，判定顺序写死在 build_weapon_set_role()，rule 字段记录命中规则）：

1. **enabler（联动供能型）**：wsX 专属绑定组（bound_weapon_set == wsX，不含 both——both 组在两套
   计算环境都生效，不算跨组供能源）命中以下任一信号，且另一套武器组含 main_damage 组 → high。
   - 信号①：active_skill_types 含 EmpowersOtherSkill 或 ModifiesNextSkill；
   - 信号②：supports[].tags 含 trigger 且该组 role ∈ {utility, trigger}（触发源）；
   - 信号③：active_skill_types 含 Buff 且无 HasReservation（主动释放的增益，非常驻光环/捷）。
   evidence 记录命中信号、源组 id、目标组 id（另一套的 main_damage 组 id）。
2. **defensive_pivot（防御切换型）**：两套武器组都含 damage_candidate（secondary_damage）组，
   且 wsX 面板 evasion+armour+energyShield 之和 ≥ 另一套的 120%，同时 wsX 面板主组 DPS
   < 主输出面板主组 DPS 的 50% → high。evidence 记录两套防御之和、比值、DPS 比值。
3. **dual_core（双核心型）**：两套面板主组 DPS 比值在 0.5~2.0 之间，且两套 alloc_mode_tendency
   均为 damage_oriented → 两套都标 dual_core（不是一 core 一 secondary）→ high。
   仅当两套都未被 enabler/defensive_pivot 命中时才生效。
4. 其余走现有规则 core_damage / secondary_damage / support。
   当前角色实测：ws2=core_damage、ws1=secondary_damage（不变）——ws1 防御之和 16163 仅为
   ws2 的 113.4%（<120%）、ratio 0.0768（<0.5）、无 ws 专属供能信号 → 三新规则均不命中。

**cross_weapon_set_links**（顶层字段，{links, count, note}）：识别"哪个组的技能指向另一套武器组的
伤害组"。源组必须绑定为 wsX 专属（不含 both）；mechanism 枚举：
- empower：active_skill_types 含 EmpowersOtherSkill/ModifiesNextSkill；
- trigger：active_skill_types 含 Triggers 且 supports[].tags 含 trigger；
- buff_reservation：active_skill_types 含 Buff 且 HasReservation（跨组常驻生效）。
目标组 = 另一套的 main_damage 组（优先）或唯一 secondary_damage 组 → high；
无法确定（另一套无伤害组 / 多个 secondary 组）→ confidence=low + unresolved_reason（不猜）。
**空是合法结果**：当前角色辅助组全绑 both → links=0，note 显式说明"无跨组专属联动"。

**pob2_computation_boundaries**（顶层字段，{entries, counts, note}）：逐条标注每个联动/辅助组
对主输出的效果 PoB2 是否计入主输出数字。computed 枚举 true/false/partial（+ null=无法确定，
confidence=low，不猜）：
- **true**：常驻光环/捷（HasReservation 的 aura/herald）与 both 绑定的常驻 Buff
  （Buff+HasReservation）——PoB2 纳入计算环境。当前角色组 5/12/14/6/8/15/16/18/2 = true。
- **false**：跨武器组增益——PoB2 不纳入主输出。依据：PoB2 issue #510「Damage calculation
  doesn't support effects from a different weapon set」+ 源码 Calcs.lua:314-326
  （crossSetSkill = groupSet ~= initialWeaponSet，跨组技能用 weaponSetEnvs[groupSet] 自身
  环境计算）；SkillsTab.lua:295（includeInFullDPS 为 UI 层状态）。reason 写明 issue #510。
- **partial**：触发型联动——触发伤害计入，触发源增益不计入主输出环境。当前角色组 10 = partial。
- null（unresolved）：utility both 非常驻 Buff（如组 7 EmpowersOtherSkill 主动释放）——
  PoB2 对主动释放 buff 是否纳入未验证，不猜。
**不得为了让报告好看把 false 写成 true**；false/partial 必须有 issue #510 / 源码位置依据。

**includeInFullDPS 桥接层暴露**（附加式，原 26 项断言仍全过）：
- load_probe.lua 补采 socketGroup.includeInFullDPS（PoB2 字段名 includeInFullDPS，
  SkillsTab.lua:295 读 XML 属性；Calcs.lua:314 把 nil 视为不计入）；
- get_group_facts() 每组返回 includeInFullDPS(bool)；
- 新增 get_include_in_full_dps() → {ok, count, includeInFullDps: {group_id: bool}, note}；
- 事实：游戏导出 char_data.json 不含 PoB UI 状态 → 导入后 nil → 19 组全 false，
  产物 FullDPS=0 佐证。重跑 run_build.py 后基线逐字段不变（main_dps/panels/allocatedNodes 比对）。

