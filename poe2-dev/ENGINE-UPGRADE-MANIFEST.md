# 引擎升级清单（PoB2 1.0 前）

> 2026-12-11 实测得出（只读比对 GitHub dev 分支与本地引擎目录，仓库未改动）。
> 用途：把"升 PoB2 引擎"这件事的范围先算清楚，避免边做边猜。
> 配套：`poe2-dev/VERSION-UPGRADE.md` 的 Step 0~8（执行顺序不变）。

## 一、比对方法

- 远端：`PathOfBuildingCommunity/PathOfBuilding-PoE2` 的 dev 分支（GitHub API 匿名可读，2035 个 blob）
- 本地：`poe2-engine/PoE2Game/`（1603 个文件）
- 判据：Git blob sha1（`blob <len>\0<content>`），逐文件比对内容而非只看文件名

结果：一致 1465 个，更新 103 个，新增 467 个（dev 有本地无），本地独有 35 个。

## 二、三张清单

### 2.1 必须新增（467 个）

| 路径 | 数量 | 说明 |
|---|---|---|
| `src/TreeData/1_0/` | 106 | 1.0 天赋树（本地 TreeData 只有 0_1~0_5 + legion） |
| `src/Assets/` | 98 | 1.0 新增的界面资源 |
| `runtime/` | 160 | 运行时资源 |
| `spec/`、`docs/`、`.github/` 等 | 98 | 开发与文档文件，**引擎运行不需要** |

引擎运行真正必需的只有 `src/TreeData/1_0/` 与新增的 `src/Assets/`。

### 2.2 必须更新（103 个）

| 路径 | 数量 | 为什么要紧 |
|---|---|---|
| `src/Data/Bases/*.lua` | 28 | 1.0 的基底是**改**已有文件，不是新增 |
| `src/Data/Skills/` | 6 | 技能数据 |
| `src/Data/Uniques/`、`Gems.lua`、`Global.lua`、`InventorySlots.lua`、`Minions.lua`、`Misc.lua`、`ModCache.lua`、`SkillStatMap.lua` | 8 | 各 1 个 |
| `src/TreeData/` | 4 | 0_1~0_5 的树数据也改了 |
| `src/Modules/` | 20 | 见 2.4，含 ModParser 与 ConfigOptions |
| `src/Classes/`、`src/Export/` | 36 | 运行时类与导出脚本 |

### 2.3 必须保留（35 个，dev 里没有）

| 文件 | 为什么 |
|---|---|
| `src/Data/TradeSiteStats_CN.lua` | 国服专用计算路径数据。G5 闸门"计算路径无中文"就是给它开豁免的；dev 是国际服口径，整目录覆盖会冲掉它 |
| `src/Modules/CalcMirages.lua` | dev 里已无对应文件（1.0 改用 Data/StatDescriptions 下的 mirage 描述）。升级后要确认它是否还需要 |
| `src/lua/*.lua`（12 个） | base64、dkjson、sha1、socket、xml 等运行期依赖 |
| `*.dll`（30 个） | `lua51.dll`、`libcurl.dll`、`SimpleGraphic.dll` 等本地编译产物，dev 里没有 |

**结论：升引擎不能用整目录覆盖，要按清单逐项替换。**

## 三、1.0 相关的新增与改动

PoB2 dev 分支 2026-12-11 一天的提交里，与 1.0 直接相关：

- `Add 1.0 passive tree (#2699)` —— 对应 `src/TreeData/1_0/`
- `Add ModParser and ConfigOptions support for 1.0 combat-state` —— 对应 `src/Modules/ModParser.lua` 与 `ConfigOptions.lua`
- `Support 1.0 Energy Shield to Stun/Ailment/Freeze Threshold`
- `Support 1.0 charge-consumed, flask-used, and martial weapon`
- `Support martial weapons with new Keystone "Trarthan Ingenuity"`
- `Fix 1.0 tree empty stats default, sinister sockets, and jewe...`
- `Fix Inevitable Crits for 1.0 (#2692)`
- `Add Traveler's Wisdom Support (#1665)`、`Add Empowered Sparks II (#2690)`
- `Updated to support Selfless Remnants (#2613)`

版本标记：`liveTargetVersion` 仍是 `0_1`，但 `treeVersionList` 已加 `1_0`（本地只有 0_1~0_5）。

**含义**：1.0 不只是加了内容，还改了 ModParser 与 ConfigOptions 的数据形态。1.0 的数据必须由支持 1.0 的引擎读，否则会解析失败或静默算错。

## 四、我们代码对引擎的硬引用（升级后要逐条复查）

我们引用引擎文件的方式有两种：**按文件**（读数据）与**按行号**（引公式）。

### 4.1 按文件引用（26 个文件）

`Data/Gems.lua`(8)、`Data/ModRunes.lua`(18)、`Data/ModCache.lua`(5)、`Data/QuestRewards.lua`(8)、`Data/TradeSiteStats.lua`(15)、`Data/TradeSiteStats_CN.lua`(2)、`Data/Uniques/jewel.lua`(4)、`Data/Bases/jewel.lua`(1)、`Data/StatDescriptions/stat_descriptions.lua`(2)、`Data/Skills/act_int.lua`(1)、`Data/ModScalability.lua`(1)、`Data/Global.lua`(2)、`Data/Misc.lua`(1)、`Data/CharacterMeleeSkills.lua`(2)、`Modules/ModParser.lua`(7)、`Modules/CalcSetup.lua`(5)、`Modules/CalcOffence.lua`(4)、`Modules/Data.lua`(4)、`Modules/CalcPerform.lua`(3)、`Modules/Calcs.lua`(3)、`Modules/CalcBreakdown.lua`(2)、`Modules/Build.lua`(2)、`Modules/CalcDefence.lua`(2)、`Modules/CalcActiveSkill.lua`(1)、`Modules/ModTools.lua`(1)

### 4.2 按行号引用（升级后最可能坏的地方）

| 引用 | 位置 | 风险 |
|---|---|---|
| `CalcDefence.lua:96` | `pob2_bridge.py:402/416/424`、`panel_crosscheck.py:73`、`run_e2e.py:1039/1465`、`agent_api.py:597` | 乘区链公式；1.0 改了 CalcDefence，行号会移 |
| `CalcDefence.lua:1400-1421` | `pob2_bridge.py:450` | 防御转换 |
| `CalcDefence.lua:3208-3213`、`:1356-1363`、`:871-878`、`:177`、`:195`、`:1006` | `poe2-dev/POE2-RULES.md` | 规则文档的实现依据 |
| `CalcOffence.lua:210` | `pob2_facts.py:8/73` | 伤害类型结构化乘区表 |
| `CalcOffence.lua:2523`、`:4140` | `poe2-kit/load_probe.lua:226/227` | breakdown 结构 |
| `ModParser.lua:770`、`:660-661`、`:5265`、`:2380-2381` | `POB2-NOT-MODELED.md`（两份）、`DEVIATIONS.md` | 未建模声明的依据行号 |

**这一组是升级后必须逐条重查的**。`poe2-dev/POE2-RULES.md` 与两份 `POB2-NOT-MODELED.md` 都把引擎行号写成了依据，升完引擎这些行号可能全部失效——但**结论不一定变**，所以要重查后重新写，而不是机械改号。

`upgrade_check.py` 里已有"规则文档行号 13 处引用全部有效"这一项，升级后它会直接报出来。

## 五、升级前必须先做的两件事

1. **打回滚锚点**。`git tag pre-1.0-engine`（仓库侧）。1.0 改了 ModParser 与 ConfigOptions，升级后用旧角色算出来的数**可能变**，四条已知偏差（生命 +218 / 火抗 +11 / 敏捷 -10 / 闪避 -3005）要重新定案。仓库已有 `pre-1.0.0` 指向 `b4d0ded`。
2. **备份本地引擎目录**。`poe2-engine/` 不在 git 里（是本地 junction），升坏了没法回滚。

## 六、仍然卡着的外部条件

| 事项 | 卡在哪 |
|---|---|
| 国服新数据 | `poe.game.qq.com` 的 4 个 trade2 端点 12 次实测全部 302 到维护页，官网页脚写"维护中" |
| 1.0 角色 share_code | 需要有人在 1.0 客户端里复制；旧码不能冒充 |
| 词典重建 | 要国服新快照（见上一条） |

引擎升级本身**不依赖**上面任何一条，可以先做。
