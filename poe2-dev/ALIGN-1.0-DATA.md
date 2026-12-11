# 1.0 数据对齐 runbook（国服 2026-12-12 上线后按这个走）

> 背景：国服《流放之路2：降临》于 2026-12-11 12:00 ~ 12-12 12:00 停服更新上线。
> 本文档写明：**服务器恢复后要重做什么、什么不会作废、顺序与验收**。
> 引擎侧已就绪（见 `ENGINE-UPGRADE-1.0.md`），**不需要再升引擎**。

## 一、先回答：会不会全乱

**不会。** 依据有三条，都是可核对的：

| 事实 | 核验方式 |
|---|---|
| 角色产物目录 `poe2-kit/data/roles/` **整个被 gitignore**，旧数据不会进仓库 | `git ls-files poe2-kit/data/roles/` → 0 个 |
| 本轮的改动**全是代码层**（判据实现、lua 适配、体检工具），词典与快照一个字没改 | `git diff --stat -- poe2-kit/data/` → 空 |
| 引擎已升到 1.0 版且**树版本可钉住**，新旧数据都能算 | `poe2-engine/PoE2Game/TreeData/` 有 `1_0`；`engine_config.json` 控版本 |

**真正会作废的只有一类**：由「国服数据」派生的词典与产物。它们不是被改坏，而是**要按新数据重建**。

## 二、不会作废的（做完就不用再碰）

| 项 | 说明 |
|---|---|
| PoB2 引擎 1.0 版 | 已升，含 1.0 天赋树与 1.0 的 ModParser/ConfigOptions 支持 |
| 树版本机制 | `engine_config.json` + `engine_data.tree_version_for()` + 转换层自动识别；1.0 起默认用最新树（1_0），旧角色要钉 0_5 |
| `engine_data.py` | 两代数据格式的兼容解析（基底键、传奇名、树节点） |
| `apply_engine_patches.py` | 引擎本地补丁可重复执行（升引擎后必须跑一次） |
| 武器组字段适配 | 1.0 起 `activeItemSet.weaponSet` 是数值型（1/2/3），旧的布尔字段已失效 |
| 判据 J1-10 / J3-10 的实现 | 与数据无关 |
| 体检工具 `health_check.py` | 一次跑完 31 个检查入口 × 3 个角色 |

## 三、必须重做的（按顺序）

### 步骤 1：探活（服务器恢复了吗）

```bash
python poe2-kit/market_cn.py --check        # 本地快照自检
python poe2-kit/market_probe.py            # 探线上接口（维护期会 302）
```

判断标准：四个端点（leagues/items/stats/static）都返回 JSON 而不是 302 到 503.shtml。

### 步骤 2：刷新国服官方快照

```bash
python poe2-kit/market_cn.py --refresh     # 写入 kit/data/market_cn/
```

这一步之后**先看 diff**：items 的基底数量、stats 的词缀数量应该有变化（1.0 新增了物品与词缀）。

### 步骤 3：更新 GGG 词典源

```bash
python poe2-kit/build_lexicon.py            # 重建 lexicon.json / mod_*.json / base_*.json
python poe2-kit/build_maps.py               # 重建 pob2_* 顺序表与名称表
```

### 步骤 4：取一个 1.0 角色的样本

需要有人在 1.0 客户端里复制分享码，再由转换器拉样本：

```bash
python poe2-kit/pipeline_formal.py <share_code>
```

转换器会**自动识别树版本**（按天赋 hash 反查，1.0 角色会得到 `treeVersion: "1_0"`）。

### 步骤 5：重算产物与报告

```bash
python poe2-kit/run_e2e.py --data-dir kit/data/roles/<角色> --out kit/data/roles/<角色>/bd_report.md
```

这一步会连带跑：run_build → scan_all_dps → verify_all → mechanics → measure_swap → fact_card → advice → 结构层 → 消融。

### 步骤 6：体检

```bash
python poe2-kit/health_check.py             # 完整体检（含测试套件）
```

报告写在 `poe2-dev/HEALTH-REPORT.md`（本地产物，不进 git）。

## 四、验收口径

| 项 | 期望 |
|---|---|
| 九道闸门 | 三个角色全绿（`verify_all.py --data-dir ...`） |
| 测试套件 | 0 fail |
| 体检 | 判据全过，或剩余项都有明确记录 |
| 树版本 | 1.0 角色的 char_data 里 `treeVersion` 是 `1_0`；旧角色仍是 `0_5` |
| 数值 | 四条已知偏差（生命 +218 / 火抗 +11 / 敏捷 -10 / 闪避 -3005）**要重新定案**：1.0 的机制变了，这四条可能不再成立 |

## 五、已知会「变红」的地方（不是回归）

新数据来了之后，下面几条判据**可能重新变红**，因为它们是按旧数据的分布校准的：

| 判据 | 为什么 |
|---|---|
| J2-13 护符未建模声明 | 护符集合会变（1.0 新增物品），声明清单要跟着补 |
| J5-3 Δ=0 的记录要写原因 | 变体记录集会变，新出现的 Δ=0 记录要补原因 |
| J4-9 多候选澄清场景 | 要用新角色的组分布重新构造场景 |
| J3-10 护符/药水归因 | 修复已在（mainOutputNote），但护符数量会变 |

这些不是「代码坏了」，是「数据变了，要按新数据再核一遍」。

## 六、一条容易踩的坑

**树版本**。PoB2 1.0 起 `latestTreeVersion` 是 `1_0`。如果角色数据是 1.0 之前采集的（树在 0_5 上），
而引擎默认用 1_0 树，天赋节点会静默落空（实测 wegame 155 个 hash 在 1_0 树里只剩 143 个落位）。

所以：旧角色钉 `0_5`，新角色自动识别成 `1_0`，两者互不影响。
`engine_data.detect_tree_version()` 就是干这个的，转换器已经接上了。
