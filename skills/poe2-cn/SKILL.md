---
name: poe2-cn
description: PoE2 国服（WeGame）角色 → Path of Building 2 精确计算 → 按用户明确说出的目标给出提升方向。触发词：PoE2、流放之路2、流放之路：降临、WeGame 分享链接、提升伤害、面板、抗性、精魂、双武器组、国服角色分析。
---

# PoE2 国服用户目标驱动 PoB2 Skill

## 0. 定位（先看这段）

**一句话**：把国服 WeGame 角色数据按 **PoB2 期望的形态**喂准，再**只按 PoB2 的输出**回答用户明确说出的目标。

**该用它**：国服 PoE2 角色分析、分享码角色、面板/抗性/双武器组/精魂、
「我这个 DPS 是多少」「改哪里最赚」「这件装备换上值多少」「这条机制在 PoB2 里算不算得出来」。

**不该用它**：
- ❌ **角色之间的对比**（不做对比 —— 这是项目定位，见 `poe2-dev/SCOPE` 同源约定）
- ❌ PoB2 未建模的机制（算不了就说算不了，见第 5 节边界）
- ❌ 用户没说目标时的自动诊断（先问）
- ❌ 市场**价格预测/涨跌判断**（我们只报官方 listing 的当前价，不估价）

## 1. Iron Laws（铁律）

0. **同一版本 = 同一份数据**：国服与国际服在**同一游戏版本下数据完全一致**，
   不存在"国服实际的数据"这回事。转换不是翻译成另一种数据，而是把**同一份数据**
   翻译成 **PoB2 需要的接口形态**（字段名/结构/枚举/聚合方式）。
   算不准时唯一正确的动作是**复查接口与原数据**，不允许用"国服/国际服有差异"解释偏差。
1. **只提供数据，不做推算**：我们的职责到"把 PoB2 需要的每个数据按它期望的形态喂给它"为止，
   计算由 PoB2 做。**禁止**在我们的代码里加入推算/估计/补偿/猜测的数值
   （除非该数值原数据里明确存在，只是换形态）。喂准了仍不对 = 某个接口还没对上，
   继续查接口与原数据，**不要加补偿**。详见 `poe2-dev/HARD-CONSTRAINTS.md`。
2. **不猜 BD**：用户是 BD 的权威。角色结构（主输出、武器组角色、辅助服务关系）由 `get_structure_summary()` 返回，**仅供交叉核对，不构成 BD 结论**。用户没说目标时，先问，不要自动诊断。
3. **不猜用户指令**：用户说"提升旋龙"，调 `resolve_goal("提升旋龙伤害")`；定位到唯一组就扫描，多候选/未找到就**把候选列给用户选**，不自动挑。
4. **WeGame 数值不猜**：所有数据必须来自四道闸门全绿 + `--strict` exit=0 的管线产物。闸门红或 strict 失败时，`analyze_character` 返回 `refused:true`，**不得继续产出 BD 结论**。
5. **PoB2 数值不猜**：所有 DPS/面板数值只来自 `pob2_bridge` 的只读工具。PoB2 不建模的机制在 `pob2_not_modeled` 声明清单里，**不在清单里的一律不得声称"已模拟"**。
6. **偏差按当前角色实测、不修**：偏差由 `panel_crosscheck`（PoB2 面板 vs 国服 API 面板逐字段）**实测**得出，
   **不写死任何角色的偏差结论**（写死换个角色即失效）。`explain_deviation` 只返回说明，**不接受任何修正参数**。
   算不准时先复查接口与原数据（见铁律 0/1），**不要加补偿**。

## 2. 五步闭环（按这个顺序走，别跳步）


> **开始前先查状态快照**：调用 `api.status_snapshot()`，★ 一次性确认：
>
> - 当前环境（HEAD、分支、工作区是否干净）
> - 可用工具数、最近用过什么、尚未用过什么
> - 数据边界（同 BD 样本量、通用参考样本量、不可用维度）
> - 建议第一步
>
> `status_snapshot()` 是 `capability_summary()` 的聚合视图，★ 两者都只读不计算。
> 需要某个字段的完整细节时，再调 `capability_summary()`。
>
> ★ **不要假设某个工具可用或某个维度有数据**（★ 例如 Keystone / 任务奖励当前不可用）。

### 2.1 取数（国服角色 -> char_data）

```bash
python poe2-kit/pipeline_formal.py <分享码>
```

- 得到：`char_data.json`（PoB2 接口形态）+ `char_data_alignment.json`（对齐报告）
- ★ 分享码是**只读**的一次性查询参数，**不需要登录、不需要任何凭证**
- ★ 产物落在 `POE2_DATA_DIR` 指向的目录（默认 `poe2-kit/data`）；**换角色要换目录**，否则会污染

### 2.2 计算（PoB2 原生算出全部数值）

```bash
python poe2-kit/run_build.py --char <char_data.json> --out <产物目录> --export-build
```

- 得到：`pob2_output.json`（ws1/ws2 双武器组面板）+ `<角色名>.build`（**PoB2 原生格式，0 中文**）
- ★ 双武器组要分两次进程算（武器组切换会污染数值）—— `run_build.py` 已内部处理

### 2.3 分析（按用户明确说出的目标）

```bash
python poe2-kit/run_e2e.py --data-dir <产物目录> --goal "<用户原话>" --out <报告路径>
```

- 得到：`bd_report.md`（**18 个小节**）+ `fact_card.json` / `advice.json` / `mechanics.json` /
  `swap_advice.json` / `flask_water.json` / `panel.html`
- ★ 目标定位不到或有多候选 -> `resolve_goal` 返回澄清信息，**把候选列给用户选，不要自己挑**
- ★ 目标涉及跨武器组联动 -> 返回 `unsupported_by_pob2`，**明说算不了**

### 2.4 动手改（what-if：改 -> 算 -> 对比，零残留）

```bash
python poe2-kit/edit.py --data-dir <产物目录> \
    --equip "灵魂甲胄:Body Armour" \
    --setmod "Weapon 1:1:+20% increased Elemental Damage with Attacks" \
    --addmod "身体护甲:冰霜抗性:20" \
    --removemod "Weapon 1:2" \
    --anoint "Amulet:生命上限:30" \
    --flask-quality "Flask 1:20"
```

- 得到：基线 + 每一步的 `after` 与面板逐项差（`panelDelta`）
- ★ **零残留**：编辑只发生在 PoB2 进程内存里，**不写回** `char_data.json` / `.build`
- ★ 中文槽位名与中文词缀都行（词典自动转英文）；**查不到就报错并给候选，不要猜**

### 2.5 交回（把结果给玩家）

```bash
# 面板（单文件 HTML，可直接发给队友）
python poe2-kit/build_panel.py --data-dir <产物目录> --out <面板路径>
```

要交给玩家三样东西：

| 交付物 | 位置 | 怎么用 |
|---|---|---|
| **`.build`** | 产物目录下 `<角色名>.build` | 贴进 **Path of Building 2** 就能继续玩（原生格式、0 中文） |
| **报告** | `bd_report.md` | 数字全来自 PoB2 实测；给玩家看结论 |
| **面板** | `panel.html` | 单文件，双击即用，可直接转发 |

★ 交回时**必须说清口径**：双武器组分列、合并口径的绝对值不可与游戏内面板直接比较、
PoB2 未建模的机制不计入。

### 2.6 BD 对照 -> 提问 -> 实测 -> 回读（★ 实测是**显式动作**，★ 不是自动的）

★ BD 对照（`compare_build_to_ladder()`）给出差异项；★ **可实测**的差异项带 `measured_variant`：
- ★ 有实测记录 -> 直接带回数值（★ 如「换掉该辅助 ΔDPS -86 万」）；
- ★ 没有记录 -> `measured_variant: null`，★ note 写「未实测，可手动跑 marginal_scan.py --support-swap ...」。

★ **Agent 不能自己决定换成什么**（★ 铁律：★ 不猜替换目标）：

1. Agent 看到 `measured_variant: null` -> **先问用户**：「要把 Garukhan's Resolve 换成什么辅助来实测？」
2. 用户指定替换目标（★ 如 Elemental Armament III）。
3. Agent **显式**发起一次实测：
   ```python
   api.run_variant_measurement(variant_type="support_swap", group_id=11,
                              remove="Garukhan's Resolve", add="Elemental Armament III")
   # -> {"ok": true, "record": {"delta_dps": -860403.5, "accepted": true}, "duration_seconds": 24.0}
   ```
4. Agent **重新调用** `compare_build_to_ladder()` -> ★ 此时该差异项的 `measured_variant` 非空。

★ 铁律：
- ★ 实测**只由用户显式发起**（★ `compare_build_to_ladder()` 内部**不会**触发实测）；
- ★ 替换目标**必须用户给**（★ 工具不推荐换什么，★ 缺 add 直接拒绝）；
- ★ 实测结果**只写数值**（★ ΔDPS 是多少），★ 不写「应该换」「更好」；
- ★ 实测失败返回 `{ok: false, reason}`，★ **不阻塞**后续流程。


### 2.7 组合变更实测（★ 多项改动同时发生）

★ 单变体实测（★ 换辅助 / 增删天赋节点）只能回答「改这一项会怎样」；★ **组合实测**回答
★ 「这一组改动一起会怎样」（★ Agent 搭 BD 时最需要的那个问题）。

★ **改动由用户显式指定**（★ 工具**不搜索组合空间**、★ 不推荐组合）：

```python
api.run_combined_measurement([
    {"kind": "support_swap", "group_id": 11, "remove": "Garukhan's Resolve", "add": "Elemental Armament III"},
    {"kind": "passive_toggle", "remove_hashes": [14429]},
])
# -> {"ok": true, "record": {"delta_dps": -865373.8, "accepted": true}, "duration_seconds": 26.3}
```

★ 支持的变动类型：★ `support_swap`（辅助组合替换）/ ★ `passive_toggle`（天赋节点增删）/
★ `equip`（装备替换，★ 必须在候选池里）。★ 单次组合**上限 10 项**。

★ 铁律：
- ★ 组合**只由用户显式发起**（★ `compare_build_to_ladder()` 内部**不会**触发）；
- ★ 组合内容**必须用户给**（★ 工具不搜索、不推荐）；
- ★ 任一变动被拒 -> ★ **整个组合拒绝**（★ reason 指出第几项、为什么）；
- ★ 实测结果**只写数值**（★ ΔDPS 是多少），★ 不写「应该换」「更好」；
- ★ 天赋树**连通性不验证**（★ 需要 TreeData，★ 当前没有）-> ★ PoB2 接不接受由 accepted 判定。


## 3. 命令配方（可直接照抄）

★ **统一入口**（推荐，参数位置随意）：`python poe2-kit/pob2.py <子命令> --data-dir <角色产物目录>`
```bash
python poe2-kit/pob2.py load <分享码>            # 取数 + 转换（免登录只读）
python poe2-kit/pob2.py build                   # PoB2 计算 + 导出 .build
python poe2-kit/pob2.py summary                 # 面板摘要（ws1/ws2 分列）
python poe2-kit/pob2.py diagnose "提升伤害"      # 目标定位 + 定向扫描 + 排序
python poe2-kit/pob2.py edit --equip "灵魂甲胄:Body Armour"
python poe2-kit/pob2.py verify                  # 九道闸门
python poe2-kit/pob2.py panel                   # 单文件 HTML 面板
python poe2-kit/pob2.py slots list              # build 槽（状态层）
python poe2-kit/pob2.py market --category armour  # 在售物品 -> 换装实测（带价格）
# ★ 交易体验层：--priced-only（只留一口价） --max-price N（崇高币上限） --dedupe-sellers（同卖家去重）
```

★ 需要更多控制时用底层脚本：


### 分析类
```bash
python poe2-kit/run_e2e.py --share <分享码>                       # 全链：取数 -> 计算 -> 分析 -> 报告
python poe2-kit/run_e2e.py --data-dir <产物目录> --goal "提升伤害"  # 目标驱动
python poe2-kit/build_panel.py --all                             # 给所有角色各出一个面板
```

### 校验类
```bash
python poe2-kit/verify_all.py --data-dir <产物目录>   # 九道闸门 G1~G9
python poe2-kit/check_build_xml.py --data-dir <产物目录>  # .build 完整性
```

### 测量类（都是 PoB2 实测）
```bash
python poe2-kit/measure_swap.py --data-dir <产物目录>   # 换装：候选逐件实测
python poe2-kit/measure_flask_water.py --data-dir <产物目录>  # 药剂去水：逐瓶卸下实测
python poe2-kit/edit.py --data-dir <产物目录> --equip "<物品>:<槽位>"  # 改一下看差多少
```

## 4. 高风险事实（Agent 最容易踩的坑）

| 坑 | 事实 | 依据 |
|---|---|---|
| 别「追 PoB2 的模型差异」 | 偏差只有两种成因：(a) 数据没喂对 = 我们的活；(b) PoB2 的模型/口径与游戏不同 = PoB2 的活，**不追** | `poe2-dev/SCOPE` 同源约定 |
| 不要注入 `skill_overrides` | 适配层 A13 **默认不注入**（三角色 A/B 实测：属性与面板完全相同，上游同样停用） | `poe2-dev/ADAPTER-STATE.md` |
| 机制猜测类补丁默认不启用 | `patchLegacies` 等是**我们自己写的公式**，游戏规则未核实 | `poe2-dev/ADAPTER-STATE.md` |
| PoB2 树数据版本落后 | 官方 1431 个基底我们覆盖 1394（97.4%）；缺的 37 个是 **PoB2 引擎未收录** | G9 报告 |
| 词典多出 373 条官方清单外的条目 | **保留 + 标记**（删掉会静默丢装备） | `data/base_not_in_official.json` |
| 换装自检会有 2 个异常槽位 | `Jewel 32763` / `Ring 2` 换回自己 Δ≠0，已自动排除 | `swap_advice.json.selfCheck` |
| DPS=0 的角色不是 bug | char2/char3 的主输出机制（Barrage / The Stars Answer）**PoB2 未建模** -> 梯度表 Δ 全 0，**提升方向不适用** | `pob2_not_modeled` |
| 回归别并发跑 | 两个回归会互相删对方的角色产物目录；**单跑** | 工具实测 |

## 5. 边界（必须如实告知玩家）

- **PoB2 算不了的**：`pob2_not_modeled` 声明清单里的机制（清单外的一律不得声称「已模拟」）
- **我们不做的**：角色之间的对比；市场在售物品的买卖建议（市场链路未打通）
- **PoB2 侧未建模的药剂效果**：基线里 `CharmEffect`/`FlaskEffect` 为 0 时，卸下该药剂前后无差异属 **PoB2 边界**
- **数值口径**：面板绝对值不可与游戏内直接比较；双武器组要分列；合并口径是工具的汇总

## 6. 工具清单（只列 Agent 会用到的）

| 工具 | 用途 |
|---|---|
| `analyze_character` | 完整链，闸门红即拒绝 |
| `get_structure_summary` | 参考信息（主输出/role/archetype），**不构成 BD 结论** |
| `resolve_goal` | 用户目标 → 扫描目标；多候选/未找到走澄清 |
| `scan_for_goal` | 按目标变化排序的定向扫描 |
| `explain_deviation` | 四条偏差说明；不接受修正参数 |
| `get_pob2_boundaries` | PoB2 计算边界（`true`/`false`/`partial`/`pob2_not_modeled`） |
| `get_skill_dps_rows` | 当前角色各技能组 DPS（组 × 武器组），DPS=0 的组也在列表里 |

详细 I/O 契约见 `poe2-kit/AGENT-API.md`。

## 7. 输出规则

- DPS 必须带四元组（组 / 武器组 / 每次命中 / 暴击）。
- 面板按 ws1/ws2 分列，不得只给一套。
- 跨武器组联动算不了时，**明说"PoB2 算不了这部分，主输出数字里不含它"**，不假装能算。
- 已知偏差字段（life/fireResist/dex）的差值必须标注"含 PoB2 已知偏差"。
