# PoE2 国服工具 · 技术实现说明

> 目标：让 PoB2（Path of Building 2）无头引擎直接吃 **《流放之路：降临》国服**（腾讯）角色的真实数据。
> 本目录是 pob4agents 的 PoE2 国服分支的**独立验证工作区**，跑通后再回灌进 pob4agents 的分层架构。

---

## 一、三条数据线

```
[WeGame 官方助手 API]   ← 免登录、只读、腾讯官方（角色数据）
   GetRoleInfo / GetEquipments / GetTalentTree / GetJewels / GetSkills / GetSkillsDps / GetPanelAttr
            │
            ▼
   中->英转换（本目录 build_*.py 生成的映射表）
            │
            ▼
[PoB2 无头引擎]  ← ctypes + runtime/lua51.dll（PoB 定制 LuaJIT）
            │
            ▼
   面板数值 JSON（生命/护盾/魔力/抗性/DPS…）

[poe.game.qq.com trade2]  ← 需要 POESESSID、受 X-Rate-Limit 约束（找装备）
```

**角色侧完全免凭证；只有交易侧需要 cookie。**

---

## 二、关键机制（实测）

### 2.1 WeGame 分享码 = 免登录角色数据入口

helper 页 `https://www.wegame.com.cn/helper/poe2/` 的前端 bundle 反推：

```js
// share-page-DnoKRb3u.js
const e = decodeURIComponent(n.params.hash);   // #/share/<hash>
await h(e);                                    // -> initCustomRole(hash)

// player-BeV9l5LZ.js
async function initCustomRole(hash) {
  const c = await GetRoleInfo({ area, share_code: hash });   // ← hash 就是 share_code
}
```

端点形态：`POST /api/v1/wegame.pallas.poe2.Profile/<Method>`，
body `{openid, role_id, share_code, area, from_src:"poe2_helper"}`，host `https://www.wegame.com.cn`。

### 2.2 PoB2 引擎无头启动（已验证）

PoB2 上游自带 `src/HeadlessWrapper.lua`（原生无头封装），但本项目**自写 runner**，原因：

| 事项 | 结论 |
|---|---|
| `manifest.xml` 格式 | 与 PoB1 **逐字段同构**（`<PoBVersion>`/`<Version number>`/`<Source part=default\|runtime\|program\|tree>`/`<File name part sha1>`）→ `updater/manifest.py` 可直接复用 |
| 目录布局 | PoB2 原生是 `src/` + `runtime/` **两层**，pob4agents 需要 DLL 与 PoB 模块**同目录** → 本目录 `merge_engine_layout.py` 合并为 `PoE2Game/` |
| 无头宿主 | `runtime/lua51.dll` 是 **PoB 定制的 LuaJIT**（PoB2 源码同样用 `+=` 语法，如 `src/Classes/ItemsTab.lua:477`，标准 Lua 5.1 解析不了）→ 复用 pob4agents 的 `updater/win_lua_host.py`（纯标准库 ctypes 宿主） |
| `runCallback` | 定义在 `HeadlessWrapper.lua` 而非 SimpleGraphic 桩 → runner 需自行补 |
| `LoadModule` | 宿主实现会自动补 `.lua` → 用标准库 `loadfile` 需自己补后缀 |
| stdout | PoB 的 `print` 会污染 stdout → 必须重定向到 stderr（NDJSON 通道才干净） |

### 2.3 PoB2 的 charData 契约（从 `Classes/ImportTab.lua` 实读）

```json
{
  "character": {...}, "class": "<基础职业名>", "level": 99,
  "equipment": [itemData],        // ★ 不是 items
  "jewels":   [itemData],
  "passives": {
    "hashes": [...],              // 天赋节点 id（国际服/国服同一套 tree）
    "alternate_ascendancy": 0, "mastery_effects": {}, "skill_overrides": {},
    "jewel_data": [...]
  },
  "skills": [ { "typeLine": "<英文宝石/主动技能名>", "support": false,
                 "properties": [{"name":"Level","values":[["20",0]]}],
                 "socketedItems": [ {同结构, support:true} ] } ]
}
```

`itemData` 要点：

| 字段 | 说明 |
|---|---|
| `typeLine` | **必须是英文基础类型名，且精确命中 PoB2 的 `itemBases` 键** —— 否则整件装备被静默丢弃（`ConPrintf("Unrecognised base in imported item")`） |
| `name` | 物品名（unique 用英文名） |
| `frameType` | 稀有度：0 普通 / 1 魔法 / 2 稀有 / 3 传奇 / 4 宝石 / 5 货币 |
| `inventoryId` | 槽位（`Gloves`/`Ring`/`Flask`/`Weapon`/`Belt`/`BodyArmour`/`Boots`/`Amulet`/`Helm`/`Offhand2`…） |
| `properties[].name` | **必须是英文**（`Quality`/`Evasion Rating`/`Energy Shield`/`Level`/`Str`/`Dex`/`Int`） |
| `explicitMods[].description` | **必须是英文词缀行** |
| `x` | Flask/Charm/Jewel 的第几个槽位 |

### 2.4 三条中->英映射链

| 数据 | 映射来源 | 方法 |
|---|---|---|
| **词缀文本** | 国服 `trade2/data/stats`（CN 文本）<-> PoB2 `Data/TradeSiteStats.lua`（EN 文本） | **按 GGG stat id join** → 7,676/7,716 命中（99.5%）。物品上的具体行再按「中文关键词 + 中文短语骨架」匹配模板 |
| **基础类型名** | poe2db 基础物品页 `/cn/<EN_Base_Name>` 的 `<title>` | slug = 英文名（空格→下划线），标题即中文名。PoB2 有 1,834 个基础类型 |
| **实体/技能名** | poe2db autocomplete 索引（`autocomplete_cn.<hash>.json`） | `value` 是跨语言通用的英文 slug → 按 value join 出英文名；另有 `/cn/<EN_Skill_Name>` 技能页兜底主动技能 |
| **属性名** | 手写小表 `PROPERTY_MAP` | 只有十几个纯中文属性名（等级/品质/闪避值/能量护盾/力量…），双语格式直接取 `\|` 左侧 |

---

## 三、目录内容

| 文件 | 作用 |
|---|---|
| `install_poe2_engine.py` | 从 codeload 拉 PoB2 tarball + manifest SHA1 校验 |
| `merge_engine_layout.py` | `src/` + `runtime/` → `PoE2Game/` game_dir 布局 |
| `build_cn_en_map.py` | poe2db autocomplete → `cn_en_map.json`（实体/技能/宝石） |
| `build_base_map_poe2db.py` | poe2db 基础物品页 → `base_types_cn_en.json` |
| `build_skill_map.py` | poe2db 技能页 → `skills_cn_en.json`（主动技能兜底） |
| `mod_translator.py` | 中文词缀行 → 英文（模板匹配 + 数字回填） |
| `wegame_to_char_data.py` | WeGame 样本 → `char_data.json`（PoB2 契约） |
| `boot_probe.lua` / `load_probe.lua` | PoB2 无头启动自检 / 构筑加载探针 |
| `run_lua.py` | 用 win_lua_host 的 ctypes 宿主跑 Lua 脚本 |
| `run_pipeline.py` | 端到端：抓取/转换 → PoB2 计算 → 面板数值 |

---

## 四、已知限制

1. **PoB2 `dev` 分支的 `manifest.xml` SHA1 滞后于源码**（实测 1,026/1,645 不符）。tarball 与 raw.githubusercontent **字节一致**，故以 GitHub blob 为准，SHA1 仅作参考。
2. **PoB2 树 0_5 报告 `missing node ...`** —— 国服 hashes 107/107 全部命中 tree 0_5，但部分节点在树里是占位。
3. **PoE2 国服赛季与树版本的对应关系**需持续核对（国服上线节奏与国际服不同步）。
4. `wombgift`（孕育之礼）在 PoE1/PoE2 国服 trade 数据里**同名同机制**，不能当作 PoE2 专属拦截。
5. **交易侧仍需 `POESESSID`**，且必须遵守实测限流（账户 3 次/5 秒；IP 8/10s、15/60s、60/5min、**600/3h**），超限返回 429 中文提示。

---

## 六、运行结果（已跑通）

```
主技能: Spear Throw | 装备 16 | 技能组 19 | 天赋节点 109/107
护甲 2239  护盾 2423  闪避 7862  生命 1543  魔力 510  精魂 100
TotalDPS = 29,832.09   CombinedDPS = 30,642.16   侧栏统计 119 条
```

运行：
```powershell
$env:CI='1'
python poe2\run_lua.py poe2-engine\PoE2Game poe2\load_probe.lua poe2\data\char_data.json
```

### 两个必须记住的坑

1. **主技能组不能只按宝石数选** —— §GuessMainSocketGroup()§ 会选到宝石最多的组，而那可能是纯 Buff 组（DPS=0）。正确做法：遍历各组设为主技能重算，取 **DPS 最高**且**不在 Swap 槽**的那组。
2. **天赋要强制分配** —— PoB 的 §BuildAllDependsAndPaths()§ 会丢掉 97/107 个国服节点（各树版本实测都是 10，与版本无关）。在 PoB 过滤之后对 hashes 逐个 §node.alloc=true; allocNodes[id]=node§。

3. **§build.displayStats§ 是侧栏行定义，不是数值** —— 数值在 §build.calcsTab.mainOutput§，按定义里的 §stat§ 键取。

---

## 七、PoE2 无头化的上游坑（记录）

| # | 坑 | 现象 | 解法 |
|---|---|---|---|
| 1 | 目录布局 | PoB2 是 `src/`+`runtime/` 两层，pob4agents 需要 DLL 与 PoB 模块同目录 | `merge_engine_layout.py` → `PoE2Game/` |
| 2 | 必须用 patched LuaJIT | PoB2 源码同样用 `+=`（`ItemsTab.lua:477`） | 用 `runtime/lua51.dll` |
| 3 | `LoadModule` 是空桩 | `_SimpleGraphic.def.lua` 里函数体为空 → `__mainObject__.main` 为 nil | 自建引导（`dofile("HeadlessWrapper.lua")` 也不行，它不覆盖这个桩） |
| 4 | `runCallback`/`GetVirtualScreenSize` 缺失 | 定义在 HeadlessWrapper | 自行补齐 |
| 5 | `print` 污染 stdout | 毁掉 NDJSON 通道 | 重定向 stderr |
| 6 | 需要 `CI` 环境变量 | 否则错误弹窗阻塞无头进程 | 设 `CI=1` |
| 7 | `HeadlessWrapper` 故意不加载 `ModCache` | `parseModCache` 为空 → 词缀解析不出 stat | 自己加载 `Data/ModCache`（10,023 条） |
| 8 | `ModStore:List` 是坏方法 | 它调 `self:ListInternalMulti`，但那是 **ModList 的方法** | 读 ModList 直接当数组读 |
| 9 | `ImportItem` 写 `mods`，`Item.lua` 读 `modList` | 字段名不一致 | 桥接时复制 `mods`→`modList` |
| 10 | `BuildModList` 重算 armourData | 覆盖 `ImportItem` 写入的腾讯属性值 | 注入 `ArmourData` LIST mod 覆盖 |

---

## 八、BD 分析 Agent（agent_api / run_e2e，用户目标驱动）

**用户是 BD 的权威，工具是 PoB2 的计算——不替用户判断 BD 结构。**
闭环四件事：定位、扫描、澄清、边界告知。用户说什么就精确算什么，未命中就澄清，三处"不猜"：
WeGame 数值不猜（闸门）、用户指令不猜（澄清）、PoB2 数值只来自 PoB2。

```
用户："提升旋龙伤害"
  → resolve_goal（词典+关键词表，不调 LLM）→ skill_dps 组 11（high）
  → scan_for_goal：复用 marginal_scan 变体构造，按组 11 的 ΔDPS 排序 Top N（不以全局主输出组排序）
  → 报告：目标定位 → 当前值 → 定向扫描 → 面板副作用 → PoB2 边界提示
```

| 工具 | 定位失败/多候选行为 |
|---|---|
| `resolve_goal(goal_text)` | 多候选（战矛飞掷=组3/4）→ candidates 带当前 DPS，用户选，不自动挑；未命中（电球）→ ok:false+澄清；跨组联动 → unsupported_by_pob2（issue #510，"算不了，不假装能算"） |
| `scan_for_goal(goal_text)` | 透传澄清；组号不硬编码（结构组号变换目标跟着变；产物行缺失 → delta:null+low 不猜） |

`run_e2e.py --goal "…"` 出目标驱动报告（结构层自动判定降为附录"内部参考，不构成结论"）；
无 `--goal` 的全量报告里 main_damage_skill/weapon_set_role/archetype 归入"参考信息"节，
标注"用户未指定目标，以下为工具自动判定，仅供交叉核对，不构成 BD 结论"。
契约与关键词表见 `AGENT-API.md` §6-7；测试 `test_goal_driven.py`（41 项）。

两处边界（目标模式输出层，不改归因层语义）：
- **已知偏差标注**：面板副作用里的 life/fireResist/dex 差值含 PoB2 已知偏差，输出时标为
  `{value, known_deviation:true, note}`，报告另有说明行「仅供参考，不代表真实变化」。
- **英文名词边界**：英文技能名按词边界匹配，「TwisterX」不命中 Twister、「sparkling」不命中 Spark。

---

## 九、工作区四类分包（poe2/dist/）

工作区文件多且性质混杂，按用途分四类打包（**只复制，不删改原工作区**）。
打包脚本 `poe2/make_bundle.py`，重跑即刷新；清单见 `poe2/dist/MANIFEST.md`。

| 包 | 定位 | 体积 |
|---|---|---|
| `poe2-kit/` | 运行必需（最小集）：拿到就能跑 `pipeline_formal.py` -> `run_e2e.py` | 8.2 MB |
| `poe2-dev/` | 开发/回归工具：依赖 kit 的代码与 artifacts 的产物 | 976 KB |
| `poe2-artifacts/` | 可重建产物：随时可删可重建，不进版本库（重建命令见 `REBUILD.md`） | 10.0 MB |
| `poe2-docs/` | 文档包（可选单独分发） | 156 KB |

`data/scan/`（62 个变体目录 / 9.7 MB）归**产物**：进 artifacts 包，不进运行包——
它可由 `marginal_scan.py` / `scan_for_goal` 重建。PoB2 源码（约 417 MB）与完整
samples 集（5 角色 / 1.14 MB）**不进任何包**：前者用户自备，后者只取闸门/转换器
实际需要的 3 个角色（826 KB）进 dev 包。

`poe2-kit` 的运行时依赖：`diag_wsscan.lua`（scan_all_dps）、`diag_item.lua`（verify_items）、
`marginal_scan.py` 与 `data/scan/candidates.json`（目标模式 `--goal`）、引擎目录
`<kit同级>/poe2-engine/PoE2Game`。缺任何一个，`--goal` 或闸门就跑不起来。
