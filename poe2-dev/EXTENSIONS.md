# EXTENSIONS.md —— 扩展点清单（继续做时从哪里接）

原则：新增功能优先走已有入口与规则表，**不得靠 LLM 判定**；改动后跑 `python poe2-kit/run_all_tests.py` 回归。

## 1. 新增扫描维度（如天赋节点单点替换）

- **入口文件**：`poe2-kit/marginal_scan.py`
- **需要改的函数**：`build_variants()` 加变体类型（如天赋节点单点替换：生成"移除/替换某节点"的 char_data 变体）；归因走 `attribute_records()` 已有的 `dps_change / panel_only / no_effect` 分支，不需要改桥接层或结构层。
- **已有测试保障**：`test_scan.py`（扫描产物口径）、`test_attribution.py`（归因字段与规则）。
- **验收标准**：新维度变体在 `records_full.jsonl` 中每条记录带五个归因字段（affectedRole / affectedGroupId / affectedWeaponSet / effectKind / attributionSource）；证据不足时 confidence=low + unresolvedReason，不得静默猜；`pareto_scan.py` 的 contributions 自动纳入新维度。

## 2. 国服市场对接（当前暂停）

- **入口文件**：方案见 `MARKET-CN.md`（本目录）
- **需要改的函数**：接 `pareto.json` 的 `contributions` 作为搜索条件（每项的 original/replacement 即搜索目标）；GGG stat id 通用，只需把英文 base 名换成国服 CN base 名（`poe2-kit/data/cn_items.json` 已有 GGG 分类与 base 对齐）。
- **已有测试保障**：`test_bridge.py`（数据口径）、`test_scan.py`（变体记录字段）。
- **验收标准**：对 contributions 中每件候选装备能返回国服价格/词缀候选；转换失败项标注 unresolved，不混入已对齐项。

## 3. 新增角色 / 新 BD 类型（图腾 / 陷阱 / 羁绊等）

- **入口文件**：`poe2-kit/build_structure.py`
- **需要改的函数**：`ROLE_BY_SKILL_TYPE` / `DAMAGE_SKILL_TYPES` 规则表加枚举（判定顺序敏感：先排除功能性，再看伤害，最后落工具类）；archetype 判定只由技能自身 tags 决定（own_vectors ≥2 才升 hybrid）。
- **已有测试保障**：`test_structure_fixtures.py`（Fixture A 召唤 / B 触发 / C 单武器组近战已验证泛化；`--fixture-dir` 钩子可构建临时数据目录）。
- **联动型 / 防御切换型 / 双核心型接入方式**（schema 1.2）：三种新 BD 的 fixture 在
  `test_structure_weapon_sets.py` 内构造（复制 data/ 四产物到临时目录后改字段，不新增数据文件）：
  - 联动型（enabler）：给 wsX 专属绑定组的 `groupFacts[].activeSkill.skillTypes` 加
    `EmpowersOtherSkill`（或 supports tags 加 trigger 且 role 为 utility/trigger，或 Buff 且无
    HasReservation）→ 断言 wsX=enabler、cross_weapon_set_links 出 empower/trigger 链路、
    pob2_computation_boundaries 对源组标 false/partial（依据 issue #510）。
  - 防御切换型（defensive_pivot）：两套都保留 secondary_damage 组，把 wsX 面板
    `panels.wsX.main.Evasion/Armour/EnergyShield` 之和抬高到另一套的 ≥120%，且 wsX 面板主组
    DPS < 主输出 50% → 断言 wsX=defensive_pivot（evidence 含两套防御之和/比值/DPS 比值）。
  - 双核心型（dual_core）：改 `all_skill_dps.json` 使两套面板主组 DPS 比值落在 0.5~2.0，
    并把 ws1 的 `allocModeFacts.ws1[].dn` 换成伤害关键词（如 "Damage Node"）→ 断言两套都 dual_core。
  - 组号受控变换（主输出组 11→99）仍须通过：weapon_set_role 与 cross_weapon_set_links 的目标组
    跟着变，不依赖硬编码组号。
- **验收标准**：新类型 fixture 的主输出 / role / archetype 与预期一致、confidence=high；缺证据的组必须 low + unresolved_reason；**不得靠 LLM 判定**。

## 4. PoB2 侧缺陷修复（P1–P12）

- **入口文件**：`poe2-kit/pob2_adapter.lua`（适配层补丁）或转换层；清单见 `HANDOFF.md` §13/§33。
- **需要改的函数**：只改 pob2_adapter.lua 或转换层，**不改数据管线**；修复后重跑 `verify_all.py` + `run_build.py` 刷新产物。
- **已有测试保障**：`test_bridge.py`（四元组/面板口径）、`test_structure_fixtures.py`（结构泛化）、`test_agent_qa.py`（偏差说明）。
- **验收标准**：修复项在闸门与桥接层断言下前后一致；**四条已知偏差（生命 1944 / 火抗 80 / 敏捷 171 / 闪避 13043）归属 PoB2，明确列为不修项**，`explain_deviation` 仍不接受修正参数。

## 5. 数据层扩展（新赛季新增装备类型等新域）

- **入口文件**：`poe2-kit/data/lexicon.json` + `poe2-kit/verify_lexicon.py`
- **需要改的函数**：lexicon.json 加域（新装备类型的 GGG 对齐词条）；verify_lexicon.py 加对应闸门检查；**不得在转换层写特例**。
- **已有测试保障**：`test_bridge.py`（strict 词典解析）、`run_all_tests.py` 的 bridge 层。
- **验收标准**：新域进闸门后 G1~G4 全绿、`--strict` 词典未解析为空；新装备可被 `marginal_scan.py` 作为变体替换目标。
