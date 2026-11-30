# 国服角色 -> PoB2 精准喂数：公式化规范（终版）

目标：**任意角色**，只需给出 share_code，就能 100% 无偏差地转成 PoB2 可导入的 charData。
做法：**纯查表 + 确定性解析 + 4 道验收闸门**；转换层无任何角色特例。

---

## 0. 数据源分级（唯一基准）

| 级 | 来源 | 用途 |
|---|---|---|
| **A** | `GetRoleKeyData` / `GetEquipments[].properties` | **唯一验收基准**（游戏连接原值） |
| B | `GetPanelAttr`（腾讯 AI 面板） | 仅参考（`estimated_*` 是算出来的） |
| C | 截图 | 不用 |

★ 国服与国际服是同一游戏版本，差异只在简体中文本地化，**无数值偏移**。
任何偏差必须归因于：转换层 / PoB2 自身缺陷 / API 未暴露的数据。

---

## 1. 四道验收闸门（任一不过 = 禁止进入计算）

| 闸门 | 脚本 | 判据 | 当前 |
|---|---|---|---|
| **G1 词典完整** | `verify_lexicon.py` | 每个域对 **GGG 原版全集** 100% | **3474/3474 = 100%** |
| **G2 数据完整** | `verify_data_complete.py` | 装备/词缀/镶嵌物/珠宝/技能/天赋 A~F 全 100% | **A~F 全 100%** |
| **G3 数值一致** | `verify_mod_values.py` | 每条词缀的**数字序列**逐位一致 | **117/117 = 100%** |
| **G4 物品原值** | `verify_items.py` | PoB2 armourData vs `GetEquipments.properties` | **15/15** |

★ 转换器本身也有闸门：`--strict` 下任何 CN 名查不到 => **退出码 1**，
  并写入 `char_data_alignment.json` 的 `lexiconUnresolved`。

---

## 2. 转换公式（逐域，全部确定性）

### 2.1 名称解析 —— 查 `lexicon.json`

```
CN 名 --(lexicon.doms[domain].cn)--> PoB2 精确英文名
```

域判定（公式，不看具体角色）：

```
装备本体              -> domain = base
插槽里的雕纹/灵核/魔偶 -> domain = rune
插槽里的主动技能宝石  -> domain = gem_skill
插槽里的辅助宝石      -> domain = gem_support
```

**★ 回落顺序（固定）**：
```
lexicon[domain] -> 回落表 -> 归一化匹配(去空格，唯一命中才接受) -> 资产名桥 -> 记入 UNRESOLVED
```

**★ 词典必须存【PoB2 精确名】**，不是 GGG 原版名 —— 两者可能差：

| CN | GGG 原版名 | PoB2 存储名 |
|---|---|---|
| 沉默之雷之遗产 | Legacy of Mjölner | **Legacy of Mjolner**（ASCII 化） |
| 心脏之指引之掌 | Guiding Palm of the Heart | **Guiding Palm**（简写） |
| 莫丽根的洞察 | Mórrigan's Insight | **Morrigan's Insight**（重音） |

否则 `data.itemMods.Runes[...]` 查不到 => 雕纹效果整条失效。

### 2.2 词缀 —— GGG stat id 锚定

```
国服 CN 词缀文本 --(stat_templates: CN 文本 -> GGG stat id)--> stat id
                --(GGG stat id -> EN 文本)--> PoB2 原版词缀行
```

★ `stat_templates.json` 有 7600 条，三条来源互相印证：
- GGG 国服 trade API `data/stats`（CN 文本 + stat id）
- PoB2 `Data/TradeSiteStats.lua`（stat id + EN 文本）
- PoB2 `Data/ModCache.lua`（stat id -> 解析后的 mod）

★ **硬规则：mod 行以数字开头必须带 `+`**（唯一例外：GGG 原版的 `N% increased/reduced`）。
否则 PoB2 `parseMod` 返回 `extra`，`Item.lua:2761` 会**丢弃整行**（实测冰抗 53->5）。

### 2.3 涂油（anoint）

```
国服 enchantMods = 配置 [DeliriumAnoint_X|中文名]
  -> 归一为 配置 中文名 -> stat_templates 命中 -> Allocates <GGG 原版名>
  -> PoB2 ModParser:5965 -> GrantedPassive -> 天赋节点
```

★ `stat_templates` 收录全部 **876** 种涂油的 GGG 原版措辞 => 涂油是通用解。

### 2.4 传奇珠宝 / 天赋树 / 武器组

```
传奇珠宝：CN 显示名 --(lexicon.jewel_unique)--> PoB2 unique 名（按英文名匹配 Data/Uniques/jewel.lua）
天赋树  ：国服 hashes + specialisations --原样--> PoB2 passives（节点 id 是 GGG 原版 id，无需翻译）
武器组  ：PoB2 按 socket group 逐组算；同一技能在两套武器下可差 26 倍
```

---

## 3. 词典的构建公式（可重跑、可扩展）

```
EN 侧：poe2-engine/PoE2Game/Data/{Bases,ModRunes,Gems,Uniques}/*.lua  （GGG 原版数据）
CN 侧：GGG 国服 trade API data/items  +  poe2db /cn/ 页面

★ poe2db 的关键性质：
  1) item 链接的【href 的 slug 就是英文名】（可带撇号/重音，%27 / %C3%B3 编码）
  2) 同一个 <a> 里的链接文本就是本地化名
  3) <img alt="..."> 是 GGG 资产名（语言无关，可交叉校验）
  4) CN 页与 US 页用【相同 slug】=> 单页即可推出 EN 名

★ 归一化规则：去撇号/重音/下划线后小写（"Mórrigans_Insight" == "Morrigan's Insight"）
★ 提取脚本：poe2/fill_lexicon.py（按 slug 请求 CN 页取 <meta og:title>）
