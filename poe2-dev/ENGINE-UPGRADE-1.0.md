# PoB2 引擎升级到 1.0 版（2026-12-11 实做记录）

> 这是 " + chr(96) + "ENGINE-UPGRADE-MANIFEST.md" + chr(96) + " 的执行结果与操作手册。
> 清单说" + chr(96) + "换哪些" + chr(96) + "；本文说" + chr(96) + "换完之后还要改我们哪些代码" + chr(96) + "。

## 一、结论先说

- 引擎已升到 PoB2 dev 分支（2026-12-11），含 1.0 天赋树（" + chr(96) + "src/TreeData/1_0/" + chr(96) + "）。
- **数值中性**：用同一份 char_data 重算，ws1 与 ws2 的每个面板字段与升级前逐位一致
  （DPS 111158.43203207 / 1507355.7407086，速度 10.873 / 3.7632，暴击 15.72 / 64.633191）。
- 九道闸门在三个角色上全绿（verify_all exit=0）。
- 测试：744 pass / 0 fail / 2 skipped（与升级前持平）。

## 二、PoB2 1.0 带来的四处数据格式变化（ 都会让旧代码静默失效）

| 变化 | 旧形态 | 1.0 形态 | 受影响的地方 |
|---|---|---|---|
| **基底键** | itemBases 键 = 显示名 | itemBases 键 = GGG 元数据路径，显示名挪进 name 字段 | 9 个解析 Bases 的脚本（现走 " + chr(96) + "engine_data.pob2_base_names()" + chr(96) + "） |
| **树版本** | latestTreeVersion = 0_5 | latestTreeVersion = 1_0（treeVersionList 加了 1_0） | 取" + chr(96) + "最新树" + chr(96) + " 的检查器（ 155 个天赋 hash 落位失败） |
| **武器组** | activeItemSet.useSecondWeaponSet（布尔） | activeItemSet.weaponSet（数值 1/2/3） | " + chr(96) + "load_probe.lua" + chr(96) + " 的武器组切换（ ws2 算成了 ws1 的数） |
| **树的 JSON 导出** | 每个树版本有 tree.json | 1.0 的树只有 tree.lua | 读 tree.json 的检查器（ 只能查 0_1~0_5） |

另外：**" + chr(96) + "Data/Uniques/Special/Generated.lua" + chr(96) + " 里是程序化生成的传奇**（Prism of Belief 等），
只看字面 " + chr(96) + "[[...]]" + chr(96) + " 块的提取器会漏掉它们。

## 三、我们改了什么（13 个文件）

### 3.1 新增：共用解析器 " + chr(96) + "poe2-kit/engine_data.py" + chr(96) + "

- " + chr(96) + "pob2_base_names()" + chr(96) + " —— 两代格式都认（优先取 name 字段）
- " + chr(96) + "pob2_base_types()" + chr(96) + " —— 基底 -> 槽位大类
- " + chr(96) + "pob2_unique_names()" + chr(96) + " —— 含程序化生成的传奇
- " + chr(96) + "tree_version_for()" / " + chr(96) + "tree_versions()" / " + chr(96) + "tree_nodes()" + chr(96) + " —— 树版本相关

### 3.2 新增：引擎补丁脚本 " + chr(96) + "poe2-kit/apply_engine_patches.py" + chr(96) + "

引擎目录不在 git 里，升级时会被整目录覆盖，**本项目的本地补丁就会丢**。这个脚本把补丁做成可重复执行的：

1. " + chr(96) + "Data/Uniques/jewel.lua" + chr(96) + " —— 补 PoB2 原库没有的 4 条传奇珠宝
   （Ritual Jewel / Delirium Jewel / Apostates Heart / Special Emerald Jewel）。
    PoB2 原库只收录 9 条， 国服角色的珠宝要用到这 4 条， 缺了引擎就认不出（实测 G2 的 D 从 3/7 回到 7/7）。
    内容来源：data/pob2_uniques_db.json（用 dump_unique_db.lua 从引擎转储）。
2. " + chr(96) + "Data/TradeSiteStats_CN.lua" + chr(96) + " —— 国服交易站展示数据（引擎原库没有）。
    内容来源：data/cn_stats.json（GGG 官方 CN trade2 stats 快照）。

**升级 PoB2 后必须跑一次**：

" + chr(96) + " + chr(96) + " + chr(96) + "bash" + chr(96) + "
python poe2-kit/apply_engine_patches.py
" + chr(96) + " + chr(96) + " + chr(96) + "

### 3.3 新增：树版本配置 " + chr(96) + "poe2-kit/data/engine_config.json" + chr(96) + "

" + chr(96) + " + chr(96) + " + chr(96) + "json" + chr(96) + "
{
    " + chr(96) + "treeVersion" + chr(96) + ": " + chr(96) + "0_5" + chr(96) + "
}
" + chr(96) + " + chr(96) + " + chr(96) + "

**树版本是产品级概念，不是" + chr(96) + "最新" + chr(96) + "**。PoB2 默认用最新树（1.0 起是 1_0），
但 1.0 之前采集的角色数据落在旧树上；不钉住版本，所有天赋节点都会落空。

取值优先级：环境变量 " + chr(96) + "POB2_TREE_VERSION" + chr(96) + " > char_data 里的 " + chr(96) + "treeVersion" + chr(96) + " > 上面这个配置。

### 3.4 改：run_lua.py（引擎启动的唯一入口）

解析树版本并设进环境变量 " + chr(96) + "POB2_TREE_VERSION" + chr(96) + "。所有启动路径都经过它
（run_build / scan_all_dps / measure_* / daemon / batch），所以一处设置全链路生效。

### 3.5 改：load_probe.lua 与 pob2_server.lua

- " + chr(96) + "LoadModule" + chr(96) + " 里挂钩：加载 GameVersions 之后覆盖 " + chr(96) + "latestTreeVersion" + chr(96) + "。
   **注意**：这个挂钩必须保持 " + chr(96) + "return f(...)" + chr(96) + " 的多返回值语义 ——
  " + chr(96) + "Modules/ModParser" + chr(96) + " 返回两个值（parseMod 与 parseModCache），
   写成 " + chr(96) + "local r = f(...)" + chr(96) + " 会把第二个吞掉， 表现为 ModParser 相关报错。
- 武器组切换同时设新字段与旧字段：activeItemSet.weaponSet 与 useSecondWeaponSet。

### 3.6 改：pob2_adapter.lua

" + chr(96) + "common.classes["Item"]" + chr(96) + " 在类未加载时是 nil（类是懒加载的）。
新增 " + chr(96) + "adapter.getClass(name)" + chr(96) + "：先查表，没有就用 LoadModule 触发加载。

### 3.7 改：9 个解析 Bases 的脚本

asset_bridge / build_candidates / build_lexicon / build_maps / check_id_space /
verify_alignment / verify_data_complete / verify_lexicon / verify_market —— 改走共用解析器。

### 3.8 改：check_id_space.py 的树版本

" + chr(96) + "_tree_dir(game, version)" + chr(96) + " 不再取" + chr(96) + "最新" + chr(96) + "，改成取角色数据所属的版本。

## 四、引擎目录的构成

" + chr(96) + " + chr(96) + " + chr(96) + "text" + chr(96) + "
poe2-engine/
  PoE2/
    src/        <- PoB2 仓库的 src（1772 个文件，含 TreeData/1_0）
    runtime/    <- 编译产物与 lua 库（160 个文件）
  PoE2Game/    <- 上面两层合并后的实际引擎目录（运行时用这个）
" + chr(96) + " + chr(96) + " + chr(96) + "

合并规则：" + chr(96) + "PoE2Game = src/* + runtime/*" + chr(96) + "（ runtime 优先， 实际无同名冲突），
外加保留 " + chr(96) + "Data/TradeSiteStats_CN.lua" + chr(96) + "（ src 与 runtime 里都没有， 由补丁脚本生成）。

## 五、还差什么（ 外部条件）

| 事项 | 卡在哪 |
|---|---|
| 1.0 角色数据 | 需要有人在 1.0 客户端里复制 share_code； 旧码不能冒充 |
| 国服 1.0 数据 | 国服 trade2 接口 12 次实测全部 302 到维护页； 官网页脚写"维护中" |
| 词典重建 | 要国服新快照； 本地 11-27 的词典缺 1.0 的新词缀 |
| 1.0 树的 ID 核对 | 1.0 的树只有 tree.lua 没有 tree.json； 拿到 1.0 数据后要补这个提取 |

## 六、给下一个人的三条提醒

1. **升引擎前先打 tag**（这次打了 " + chr(96) + "pre-1.0-engine" + chr(96) + "）， 并备份 " + chr(96) + "poe2-engine/PoE2/src" + chr(96) + "。
2. **升完引擎第一件事跑 " + chr(96) + "apply_engine_patches.py" + chr(96) + "**， 否则本地补丁全丢。
3. **别取" + chr(96) + "最新树" + chr(96) + "**。 1.0 起最新树是 1_0， 而现有角色数据在 0_5 上，
    取最新会让 155 个天赋节点全部落空（ 数值会静默变错， 不报错）。

## 七、1.0 树的节点 ID 提取（2026-12-12 补完）

PoB2 1.0 的树只有 tree.lua 没有 tree.json，所以只能从 lua 里解析节点 id。

**做法**：找缩进最小的 "nodes={"，收集它下一层的 "[<id>]={" 键。

**交叉验证**：0_1~0_5 五个版本都有 tree.json 与 tree.lua 两个文件，两个来源解析出的节点集
**完全一致**：

| 版本 | 节点数 | lua 与 json 是否一致 |
|---|---|---|
| 0_1 | 3149 | 一致 |
| 0_2 | 3404 | 一致 |
| 0_3 | 4118 | 一致 |
| 0_4 | 4701 | 一致 |
| 0_5 | 4914 | 一致 |
| 1_0 | **5422** | 只有 lua（1.0 无 tree.json） |

**1.0 相对 0_5 的变化**：新增 636 个节点、移除 128 个节点。这与国服 S31 版本前瞻里
「异界天赋树调整」一致。

**实测影响**：现有三个角色的天赋 hash 在 0_5 里 100% 落位，在 1_0 里只有 143/155（wegame）、
144/153（char2）、147/151（char3）。所以树版本钉住是必需的，否则 4~12 个天赋会静默消失。

**新增能力**：
- " + chr(96) + "engine_data.tree_nodes(engine, version)" + chr(96) + " —— 两种来源都认
- `engine_data.detect_tree_version(hashes)` —— 按 hash 反查角色数据属于哪个树版本
  （角色数据来自哪个版本，那个版本的树就装得下它）
- " + chr(96) + "wegame_to_char_data.py" + chr(96) + " 现在会**自动识别并写入** char_data 的 treeVersion 字段

