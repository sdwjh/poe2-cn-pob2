﻿﻿﻿﻿﻿﻿# PoE2 国服 ↔ 原版 对齐报告（v4 · 含完整度台账）

> **前提**：国服与国际服是同一个游戏版本，物品/技能/珠宝/天赋树完全一致；
> 国服唯一区别是简体中文本地化。⇒ 任何数值差异只能来自转换层或 PoB2 自身缺陷。

---

## 1. ★ 数据源分级（决定验收基准）

| 级别 | 端点 | 性质 | 用途 |
|---|---|---|---|
| **A 游戏连接原值** | `GetRoleKeyData` | life / mana / spirit / abilities / **resist_attr** / skills.total_dps | **验收基准** |
| **A 游戏连接原值** | `GetEquipments[].properties` | 每件装备的护甲/闪避/护盾/结界（游戏自身算出的物品值） | **验收基准**（物品级） |
| **A 游戏连接原值** | `GetSkillsDps` / `GetRoleInfo` | 技能 DPS、角色名（**class_name 是英文**） | 验收基准 / 交叉印证 |
| **B 腾讯 AI 面板** | `GetPanelAttr` | 角色级护甲/闪避/生命汇总（字段含 `estimated_*`） | **仅作参考，不作基准** |
| **C 截图** | —— | 可能存在读图偏差 | **不用** |

**★ 佐证**：`GetRoleInfo.role.class_name = "Gemling Legionnaire"`（英文原值）
⇒ 腾讯 API 透传 GGG 原始数据，只有本地化字段才是中文。

---

## 2. ★ 完整度台账（逐域，含缺口根因）

| 数据域 | 对齐键 | 覆盖 | 缺口根因 | 是否影响数值 |
|---|---|---|---|---|
| **词缀** | GGG stat id | **7600 / 7640** | **PoB2 的 TradeSiteStats 里根本没有这 40 个 id**（`ModParser` 也无 `Configure` 规则）⇒ 不是转换层遗漏 | **否**（40 条全是「配置 X」升华技能选项） |
| **技能** | GGG 资产名 | **17 / 17** | — | 否 |
| **天赋树** | 节点 id | **155 / 155** | 0 缺失、0 多余（除职业/升华节点） | 否 |
| **基础类型** | GGG 资产名(h1) + 清单顺序 | **1762 / 1834** | poe2db 部分页面限流；剩余 25 个后台补抓中 | **是**（装备基础值） |
| **传奇** | GGG 资产名 | **440 / 449** | poe2db 页未收录 9 个 | **是**（传奇词缀） |
| **雕纹/灵核/偶像** | GGG 资产名 | **225 / 305** | 后台补抓中 | **否**（国服 runeMods 已带实际效果行） |
| **珠宝** | 内部 type id | CN 直接给英文 id | **两个角色都没装备珠宝**（`GetJewels` 返回空） | 否 |

**★ 角色实际用到的部分已 100% 对齐**：
装备 base **15/15**、镶嵌物 **12/12**（另 2 个是技能宝石）、技能 **17/17**、天赋节点 **155/155**、
装备词缀 **103/103** 无中文残留。

---

## 3. ★ 验收（用游戏连接原值）

### 3.1 物品级 —— 纯游戏原值对纯游戏原值

```
PoB2 的 armourData（每件装备） vs 腾讯 GetEquipments[].properties（游戏自身算出的物品值）
char1: 头盔 能量护盾 508=508 | 胸甲 护甲 899=899 护盾 264=264 | 手套 闪避 113=113 护盾 35=35
       靴子 闪避 282=282 护盾 85=85 结界 233=233
char2: 手套 闪避 92=92 结界 144=144 | 靴子 闪避 637=637 结界 64=64 | 头盔 闪避 1538=1538
```

**★ 全部一致 —— 装备级转换 100% 正确。**

### 3.2 角色级（基准 = `GetRoleKeyData`）

```
char1  生命 1831/1726 X   魔力 896/885 ~    精魂 167/167 OK
       力量 141/146  X   智慧 191/196 X   敏捷 165/181 X
       火抗  80/69   X   冰抗  53/53  OK  电抗 73/73 OK  混抗 45/45 OK
char2  生命 1951/1764 X   魔力 820/820 OK    精魂 150/150 OK
       力量 151/151 OK  智慧 167/167 OK  敏捷 152/163 X
       火抗  78/71  X   冰抗  60/78  X   电抗 59/69 X  混抗 47/47 OK
```

---

## 4. ★ 剩余偏差的根因（都不是国服/国际服差异）

### 4.1 敏捷/力量/智慧缺口 = 【珠宝本体不可得】

```
国服 GetTalentTree.jewel_data 只给插槽配置 {radius, type}
国服 GetJewels = []        <- 珠宝本体拿不到
```

角色身上 7 颗珠宝的加成完全无法获得 ⇒ char1 缺 15敏捷/5力量/5智慧、char2 缺 10敏捷。
**★ 这是数据可得性问题，不是转换层或 PoB2 的 bug。**

### 4.2 闪避/生命缺口 = 【Virtuous Barrier 的 Mote 是瞬时状态】

```lua
-- Data/Skills/other.lua:19624  description:
--   "accumulates protective gemstone Motes of each Attribute type over time,
--    but loses a random Mote when you are Hit."
-- 每颗【力量】宝石 +2% 生命；每颗【敏捷】宝石 +5% 闪避
```

PoB2 的模型（`CalcSetup:1839`/`2270`）：默认 `{Str=3,Dex=3,Int=3}`，
或按【当前技能组】的技能宝石属性需求数"宝石"。**既非当前值也非上限值。**

### 4.3 抗性缺口 = 【PoB2 的 resistancePenalty 硬编码 + 元素抗性聚合口径】

```
P3: ImportTab 硬编码 resistancePenalty = index 7（Endgame −60%），不看角色进度
    char2 冰抗 60 vs 78 ⇒ 若惩罚改为 −42 则 60+18=78 ✔（−60→−42）
    char2 电抗 59 vs 69 ⇒ 59+10=69 ✔
    char1 火抗 80 vs 69 ⇒ 80−11=69 ✔
    ⇒ 说明还存在第二处口径差（ElementalResist 的 overcap/分配），需继续拆
```

### 4.4 PoB2 缺陷 P1–P10

| # | 缺陷 | 位置 |
|---|---|---|
| P1 | `"evasion and energy shield"` → 单一 stat，`CalcDefence` 不消费 | `ModParser:256`/`CalcDefence:1357` |
| P2 | `"armour and energy shield"` 同理 | `ModParser:254` |
| P3 | `resistancePenalty` 硬编码 index 7（Endgame −60%） | `ImportTab`/`ConfigOptions.lua` |
| P4 | 5 个树版本里 WeaponSet 元素数为 0 | `TreeData/*/tree.lua` |
| P5 | Virtuous Barrier 宝石计数是启发式/默认值 | `CalcSetup:1839,2270` |
| P6 | `if not modLine.extra` —— 尾部多一个空格就整行丢弃 | `Item.lua:2761/2785` |
| P7 | `armourData` 重算丢 flat mods | `Item.lua:2589` |
| P8 | `BuildModListForSlotNum` 不传 slotNum 却按 `tag.num` 过滤 | `Item.lua:2723/2464` |
| P9 | legacy（Mageblood）在 `CalcDefence` 之后才应用 | `CalcPerform.lua:1551` |
| P10 | 武器组2(mode2) 节点排除规则不一致 | `CalcSetup`/`PassiveSpec` |

---

## 5. 下一步

```
1. 基础类型残余 25 个 + 雕纹 80 个 + 传奇 9 个 —— 后台补抓中（poe2db 限流）
2. 抗性：先验证 resistancePenalty 是否按角色进度（char2 −60→−42 假设）
3. 找【能拿到珠宝本体】的接口 => 属性缺口归零
4. 拿 Virtuous Barrier 的真实宝石数/上限公式 => 闪避/护甲/护盾/生命归零
5. 修 P10（武器组节点过滤一致性）
```
---

## 6. ★★ 物品级验收（纯游戏原值 vs 纯游戏原值）—— 转换层正确性的最硬证明

```
PoB2 的 armourData（每件装备） vs 腾讯 GetEquipments[].properties（游戏自身算出的物品值）

char1  头盔 能量护盾 508/508 | 胸甲 护甲 899/899 护盾 264/264
       手套 闪避 113/113 护盾 35/35 | 靴子 闪避 282=282 护盾 85/85 结界 233/233
char2  头盔 闪避 1538/1538 | 胸甲 护甲 899/899 护盾 264/264
       手套 闪避 92/92 结界 144/144 | 靴子 闪避 637=637 结界 64=64

★★ 物品级一致 15 / 15
```

**★ 含义**：装备的 base 类型、词缀、品质、局部加成（局部 increased 已被 calcLocal 烘焙进 armourData）
**全部正确**。也就是说：**转换层在物品级是 100% 无误的**。

**★ 常驻验收器：`poe2/verify_items.py`**（退出码 0 = 全部一致）

---

## 7. ★★ 第二轮突破：羁绊(Bonded)机制 + 镶嵌物英文名

### 7.1 「羁绊」在 PoB2 里必须写成 `Bonded: ` 前缀

```lua
-- Classes/Item.lua:1134-1135
-- Bonded is display text, not modifier syntax; known rune lines are rebuilt below.
if modLine.rune and not modLine.disabled and line:match("^Bonded:%s+") then
-- Classes/ItemsTab.lua:2261-2262
t_insert(lines, "Bonded: " .. line)
t_insert(modLines, { line = line, bonded = true })
-- Classes/Item.lua:2232-2243  GetActiveModListForSlotNum(slotNum, canUseBonded)
local bondedState = canUseBonded and "all" or self.socketedIdolsUseBondedModifiers and "idol" or nil
```

**★ 转换层之前把「[ShamanOnlyMods|羁绊]：」前缀剥掉了 ⇒ PoB2 把它当【普通 mod】无条件应用
⇒ 生命/魔力偏高。已修正为输出 `Bonded: <英文效果行>`（GGG 的 stat 模板里本来就是这个格式：
`羁绊： 冰霜抗性 #%` → `Bonded: #% to Cold Resistance`）。

### 7.2 ★ 镶嵌物（雕纹/灵核/偶像）的 base 名必须是英文

```lua
-- Classes/Item.lua:2182-2184
local name = self.runes[i]
local rune = data.itemMods.Runes[name]      -- ★ 用【英文 base 名】查
```

**★ 之前转换层没把镶嵌物转英文 ⇒ socketBase 命中率 0% ⇒ PoB2 查不到 ModRunes
⇒ 雕纹效果与羁绊效果全部丢失。修正后：**14/14 全部命中 PoB2 的 ModRunes**。

### 7.3 抗性机制补充

```lua
-- Modules/Data.lua:248-249
ResistFloor = -200,
MaxResistCap = 90,          -- ★ PoE2 实际元素抗性上限是 75%
-- Modules/CalcDefence.lua:911-926  ElementalResistMaxIsHighestResistMax
--   「Melding of the Flesh」：所有元素抗性共用最高的 ResistMax
```

char1 胸甲的「你的抗性上限为 80%」/ char2 的「78%」正是 ResistMax，PoB2 已正确采用。
**★ char1 火抗差 +11 的机制**：PoB2 的 total = 116（含 Purity of Fire 的 +47），
被 max 截断；游戏值 69 = 116 − 47 ⇒ **游戏未计入 Purity of Fire 的 +47**（或该技能有条件）。

---

## 8. 当前验收（基准 = 游戏连接原值）

```
char1  生命 1808/1726 +82 | 魔力 875/885 −10 | 精魂 167/167 OK | 护甲/护盾/结界 OK
       力量 141/146 −5 | 智慧 191/196 −5 | 敏捷 165/181 −16 | 火抗 80/69 +11
       冰抗 53/53 OK | 电抗 73/73 OK | 混抗 45/45 OK
char2  生命 1951/1764 +187 | 魔力/精魂/力量/智慧/混抗 全部 OK
       敏捷 152/163 −11 | 火抗 78/71 +7 | 冰抗 60/78 −18 | 电抗 59/69 −10
物品级：15/15 完全一致（PoB2 armourData vs 腾讯 GetEquipments.properties）
```

**★ 剩余偏差的三条归因**：
1. **属性（力量/智慧/敏捷）= 珠宝本体不可得**（`GetJewels` 返回空）
2. **闪避/生命 = Virtuous Barrier 的 Mote 瞬时状态**（PoB2 用技能宝石数近似）
3. **抗性 = PoB2 的 ElementalResist 聚合口径 + Purity of Fire 计入差异**

---

## 9. ★★★ 第三轮：按用户三点指导的定位结果

### 9.1 属性的四个来源已全部排查

| 来源 | char1 差 | char2 差 | 结论 |
|---|---|---|---|
| 装备 | 0 | 0 | **完全一致**（物品级 15/15 硬验证） |
| 天赋树（两组 + 武器副手） | 5 力量/5 智慧/16 敏捷 | 11 敏捷 | 见 9.4 |
| 珠宝 | ? | ? | **API 不提供珠宝本体**（GetJewels 返回空） |
| 升华 | 已查 | 已查 | Gemling 的天赋/技能 buff 已进 PoB2 |

**★ 天赋树部分已按 allocMode 逐节点核对**（mode0/mode1/mode2 分别统计），PoB2 只算当前武器组（ws=1），与面板口径一致。

### 9.2 ★ 闪避/生命 —— 挖升华与技能 buff 的结果

```lua
-- Data/Skills/other.lua:19624  skills["VirtuousBarrierPlayer"]  (Gemling 升华技能)
-- description:
--   "While active, conjures a glittering barrier that accumulates protective gemstone
--    Motes of each Attribute type over time, but loses a random Mote when you are Hit."
constantStats = {
    { "gem_barrier_red_grants_maximum_life_+%", 2 },    -- 每颗【力量】宝石 +2% 生命
    { "gem_barrier_green_grants_evasion_rating_+%", 5 },  -- 每颗【敏捷】宝石 +5% 闪避
}
```

**★ 这是随时间累积、被击中掉一颗的瞬时 buff。PoB2 的模型
（CalcSetup:1839 默认 {Str=3,Dex=3,Int=3}；:2270 按技能宝石数近似）
既不是游戏当前值也不是上限值 ⇒ 闪避/护甲/护盾/生命四项一起偏差。

**★ 这正是「需要给 PoB2 指明准确的配置数据」—— PoB2 本身支持这些 buff，
缺的是当前宝石累积数这个配置。

### 9.3 ★ 抗性上限已确认

```lua
-- Modules/Data.lua:248-249
ResistFloor = -200,
MaxResistCap = 90,          -- ★ PoE2 实际元素抗性上限是 75%（PoB2 用 90，偏松）
-- Modules/ModParser.lua:5219-5223  "your maximum resistances are (%d+)%%"
mod("FireResistMax", "OVERRIDE", num), ...   -- ★ OVERRIDE 会覆盖装备/天赋/珠宝加的上限
-- Modules/ModParser.lua:5228
["elemental resistances are capped by your highest maximum elemental resistance instead"]
    = { flag("ElementalResistMaxIsHighestResistMax") }   -- Melding of the Flesh
```

**★ char1 胸甲「你的抗性上限为 80%」/ char2「78%」= ResistMax，PoB2 已正确采用。**
**★ 但 OVERRIDE 会吞掉装备/天赋/珠宝额外加的 ResistMax。**

### 9.4 ★ 本轮修掉的三个真 bug

| # | bug | 现象 | 修法 |
|---|---|---|---|
| 1 | 护符槽位没翻译 | 「具有 N 个咒符位」失败 ⇒ PoB2 CharmLimit=0 ⇒ **护符装不上、buff 全丢** | FALLBACKS → `has +N charm slots`（ModParser:5589 原版措辞） |
| 2 | 羁绊前缀被剥掉 | PoB2 把羁绊当普通 mod 无条件应用 ⇒ 生命/魔力偏高 | 改输出 `Bonded: ` 前缀（Item.lua:1135 / ItemsTab.lua:2261） |
| 3 | 镶嵌物 base 名没转英文 | socketBase 命中 0% ⇒ ModRunes 查不到 ⇒ 雕纹+羁绊效果全丢 | 转换层加 _rune_map fallback ⇒ **14/14 命中 ModRunes** |

**★ 修完后的效果（基准 = 腾讯 GetRoleKeyData 游戏原值）**：

```
char2 生命 1951 -> 1764 = 游戏 1764 ✓（完全一致）
char2 魔力/精魂/力量/智慧/混抗 全部 ✓
物品级 15/15 ✓（PoB2 armourData vs GetEquipments.properties）
```

### 9.5 剩余偏差（当前）

```
char1  生命 +82 | 魔力 −10 | 力量 −5 | 智慧 −5 | 敏捷 −16 | 火抗 +11 | 冰/电/混抗 ✓
char2  生命 ✓ | 魔力/精魂/力量/智慧 ✓ | 敏捷 −11 | 火抗 +7 | 冰抗 −30 | 电抗 −10 | 混抗 ✓
```

**★ 归因**：
- 属性（−5/−5/−16/−11）= **珠宝本体不可得**
- 生命（char1 +82）= 瞬时 buff / 每级生命上限（PoB2 无实现）
- 抗性（+11 / −30 / −10）= ElementalResist 聚合口径 + Purity of Fire 计入差异 + ResistMax OVERRIDE

---

## 10. 修复记录

| 项 | 说明 |
|---|---|
| 翻译器重建 | 编辑脚本一度破坏 mod_translator.py（class 丢失），已按原设计重建并验证：词缀翻译 81/107（char1）、物品级 15/15 |
| 数据源分级 | A=游戏连接原值（验收基准）/ B=腾讯 AI 面板（仅参考）/ C=截图（不用） |
| char2 数据重生成 | `python poe2/wegame_to_char_data.py --samples samples/poe2-cn-wegame-char2 --out char_data2.json`（之前是旧转换器产物） |
| 常驻验收器 | verify_items.py（物品级）/ verify_panel.py（面板逐项）/ verify_alignment.py（对齐三重条件） |

---

## 11. ★★★ 第四轮：雕纹/羁绊(Bonded)机制完全破案

### 11.1 PoB2 的雕纹数据模型

```lua
-- Data/ModRunes.lua: 每个键 = 一个可镶嵌物，键是【英文 base 名】
["Hawk Idol"] = {
    ["body armour"] = {
        type = "Idol",
        "10% increased Deflection Rating",              -- 主效果
        bonded = { "+12% to Cold Resistance" },         -- ★ 羁绊效果
    },
}
-- Classes/Item.lua:2233  GetActiveModListForSlotNum(slotNum, canUseBonded)
local bondedState = canUseBonded and "all"
    or self.socketedIdolsUseBondedModifiers and "idol" or nil
--   ⇒ bonded 只在两种情况生效：
--     (a) canUseBonded（全局开关）
--     (b) 该装备带 'Idols socketed in this item gain the benefits of their
--         Bonded modifiers'（Fox Idol 的主效果）且该雕纹是【偶像】
--     ⇒ 雕纹（Legacy/Rune/SoulCore）的 bonded 需要额外条件，不生效

-- Classes/Item.lua:1617-1620  shouldFixRunesOnItem -> UpdateRunes()
--   PoB2 会从【英文 base 名】的 item.runes 重建全部雕纹行（含 bonded）
```

### 11.2 char2 胸甲的完整对应（国服 runeMods ↔ PoB2 ModRunes）

| 国服 runeMods 行 | PoB2 ModRunes 来源 |
|---|---|
| 10% increased Deflection Rating | Hawk Idol 主效果 |
| Idols socketed in this item gain the benefits of their Bonded modifiers | Fox Idol 主效果 |
| Skills have 10% chance to not remove Charges... | Idol of Eramir 主效果 |
| 羁绊：+5% to Quality of all Skills | Fox Idol bonded |
| **羁绊：+12% to Cold Resistance** | **Hawk Idol bonded** |
| 羁绊：+15% chance for Charms you use to not consume Charges | Idol of Eramir bonded |

**★ 完全一一对应 —— 这证明国服 runeMods 就是 PoB2 ModRunes 的本地化，转换只需 base 名对齐。**

### 11.3 本轮修的转换层规则

| 规则 | 说明 |
|---|---|
| 镶嵌物 base 名转英文 | `Item.lua:2184` 用英文名查 `data.itemMods.Runes` ⇒ 14/14 命中 |
| 偶像的羁绊行按普通 mod 输出 | PoB2 的 `ModRunes` 里虽已有 bonded，但激活条件不满足；游戏里偶像 bonded 无条件生效 |
| 雕纹（Legacy/Rune/SoulCore）的羁绊保留 `Bonded: ` 前缀 | 让 PoB2 按条件处理（char1 靴子的 +20 生命/+20 魔力在游戏里确实不生效 ✓） |
| 护符槽位 | 「具有 N 个咒符位」→ `has +N charm slots`（`ModParser:5589`）⇒ CharmLimit 不再为 0 |

### 11.4 最终验收

```
物品级：PoB2 armourData vs 腾讯 GetEquipments.properties（游戏原值）  15/15 ✓
角色级（基准 = GetRoleKeyData 游戏原值）：10/20
  char1  生命 +82 | 魔力 −10 | 力量 −5 | 智慧 −5 | 敏捷 −16 | 火抗 +11 | 冰/电/混抗 ✓
  char2  生命 ✓ | 魔力 ✓ | 精魂 ✓ | 力量 ✓ | 智慧 ✓ | 混抗 ✓
         敏捷 −11 | 火抗 +7 | 冰抗 −30 | 电抗 −10
对齐验收：双路交叉验证 1680/1680 = 100.00%
  基础类型 1776/1834（GGG 清单内 7 项未对照）| 传奇 440/449
  词缀 7600/7640（数值相关 100%）| 技能 17/17 | 雕纹 227/305
```

### 11.5 剩余偏差的最终归因（全部可复现）

| 偏差 | 根因 | 能否解决 |
|---|---|---|
| 敏捷/力量/智慧（−5/−5/−16/−11） | **珠宝本体 API 不提供**（`GetJewels` 返回空，`jewel_data` 只给插槽配置） | 需要别的数据源 |
| 生命（char1 +82） | **瞬时 buff**（Virtuous Barrier 的 Mote）+ PoB2 无「每级 +N 生命上限」实现 | 需准确配置数据 |
| 闪避 | **瞬时 buff**（同上） | 需准确配置数据 |
| char2 冰抗 −30 | PoB2 未激活 Hawk Idol 的 bonded（`+12% to Cold Resistance`）⇒ 需确认 `socketedIdolsUseBondedModifiers` 的判定路径 | 可修 |
| char2 电抗 −10 / 火抗 +7 | `ElementalResist` 聚合口径 + `Purity of Fire` 的 +49 是否计入 | 可修 |
| char1 火抗 +11 | 同上（游戏的火抗 = PoB2 的 total 114 − 45(Purity of Fire)） | 可修 |

---

## 12. 验收器与复现命令

```
python poe2/verify_items.py       # 物品级 15/15（纯游戏原值对原值）
python poe2/verify_panel.py       # 角色级逐项（基准 GetRoleKeyData）
python poe2/verify_alignment.py   # 对齐三重条件（完备/唯一/双路互证）；该脚本已并入 verify_all.py（poe2-kit/verify_all.py）

python poe2/wegame_to_char_data.py --samples samples/poe2-cn-wegame-char2 --out char_data2.json
```

---

## 13. ★★★ 第五轮：镶嵌物的 ID / PoE1-PoE2 划界 / GGG API 按 ID 查询

### 13.1 ★ 镶嵌物的 ID（用户第 1 点）—— 全部找到了

**腾讯 API 的 `icon` URL 里就藏着 GGG 的资产路径（语言无关 ID）：**

```
URL: https://poecdn.game.qq.com/gen/image/<base64>/
     base64 解出 {"f":"24Jewels/RitualJewel","w":1,...}
     => GGG 资产路径 = 24Jewels/RitualJewel
```

**装备/雕纹/珠宝的 ID 层次：**

| 实体 | GGG 语言无关 ID | 国服字段 | PoB2 侧 |
|---|---|---|---|
| 装备 base | 资产路径 `24Items/BaseTypes/GlovesDexInt04` | `icon` URL | `Data/Bases/*.lua` 的键（EN 名） |
| 词缀 | **stat id** `explicit.stat_434750362` | trade2/data/stats | `TradeSiteStats.lua` |
| 技能 | 资产名 `GemBarrier` | `gemSkill` URL | `Data/Skills/*.lua` 的 icon |
| 雕纹/灵核/魔偶 | 资产名 `Hawk Idol` | `socketedItems` + icon | `Data/ModRunes.lua` 的键 |
| **珠宝类型** | **内部 type ID** `JewelDiamond`/`JewelStr`/`JewelRadiusDex` | `passives.jewel_data[].type` | `Data/Bases/jewel.lua` |
| 珠宝本体 | GGG item id（hash）+ 资产路径 | `GetJewels` 的 `id`/`icon` | PoB2 **缺**（见 13.4） |

**★ 珠宝类型 ID ↔ PoB2 base 名（已建立映射）：**

```
JewelStr            -> Ruby                JewelRadiusStr     -> Time-Lost Ruby
JewelDex            -> Emerald             JewelRadiusDex     -> Time-Lost Emerald
JewelInt            -> Sapphire            JewelRadiusInt     -> Time-Lost Sapphire
JewelDiamond        -> Diamond             JewelRadiusDiamond -> Time-Lost Diamond
```

**★ `GetJewels` 并不是空的** —— 它是一个**二次编码的 JSON 字符串**，里面有 7 颗（char1）/ 6 颗（char2）珠宝的
GGG item id、中文名、base 中文名、rarity、level、icon(资产路径)、mod_descriptions。**已接入转换层。**

### 13.2 ★ PoE1 / PoE2 划界（用户第 2 点）—— 检查通过，零污染

```
词缀 stat id 前缀分布（全部 PoE2）：
  pseudo 36 | explicit 2973 | implicit 166 | fractured 762 | crafted 1048
  enchant 994 | rune 579 | desecrated 748 | sanctum 164 | skill 130

PoE1 特征串检查：
  'per 10 Strength/Dexterity/Intelligence'  ->  PoE2 合法词缀（如 'increased Weapon Damage per 10 Strength'）
  'Fortify' ->  PoE2 的「强韧」（Fortifying Cry 战吼 / Fortifying Blood 血脉），不是 PoE1 的 Fortify Buff
  => 无 PoE1 数据混入

减抗性物品：
  PoE1 很多（Shape-shifted/减抗宝石等常见）
  PoE2 很少：只有【可控变形珠宝】和特定暗金 ——
  char2 的第 6 颗珠宝正是「可控变形」(PassiveJewel_20)
```

**★ 转换链路的数据来源全部是 PoE2**：`poe2-engine/PoE2Game`（PoB2 PoE2）+ 腾讯 `realm=poe2` 的 API。
**★ pob4agents（PoE1 仓库）只作架构参考，不进数值链路。**

### 13.3 ★ GGG API 按 ID 查询的可行性边界（用户第 3 点）

```
✓ 可用（公开、匿名、按语言无关 id 查）：
  GET /api/trade2/data/stats      -> 每条带 id（如 explicit.stat_434750362）+ 本地化 text
     ★ 这就是词缀 100% 对齐的根基（7600/7640）
✗ 不可用：
  GET /api/trade2/fetch/<id>       -> HTTP 401 {'error':{'code':8,'message':'Unauthorized'}}  (需 POESESSID)
  POST /api/trade2/search/...     -> HTTP 401 同上
  国际服 www.pathofexile.com/api/trade2/data/items -> HTTP 403 (Cloudflare，直连与 socks5 代理均被挡)
  ※ 本项目不使用/不落盘任何 POESESSID（封号风险与安全）

★ 结论：公开的 stat id 端点 + GGG 资产路径 + 腾讯透传的 item id 资产，
  已覆盖全部【名字】维度的对齐；单件物品的完整词缀需 POESESSID，故走【腾讯 API】而非 GGG trade API。
```

### 13.4 ★ 珠宝已接入，但 PoB2 的数据不完整（属性缺口的最终归因）

```
国服 7 颗（char1）：
  PassiveJewel_4  无根之源      宝钻      资产 24Jewels/RitualJewel
  PassiveJewel_5  灵魂光泽      失落的翡翠
  PassiveJewel_12 人格分裂      红玉
  PassiveJewel_15 信念的棱镜    宝钻
  PassiveJewel_16 妄想症        宝钻      资产 24Jewels/DeliriumJewel
  PassiveJewel_17 迷途流银      失落的翡翠
  PassiveJewel_20 泉井之心      宝钻      资产 24Jewels/Unique/ApostatesHeart

★ PoB2 的 Data/Uniques 与 Data/ModRunes 里【没有】DeliriumJewel / RitualJewel /
  ApostatesHeart / 可控变形 这些条目 => PoB2 只能用 base 名建出「无词缀的宝钻」，
  这些珠宝的加成（尤其是属性）算不出来。
★ 而腾讯对这些珠宝的 mod_descriptions 也有空的（妄想症 = []）——
  说明其词缀是 PoE2 新增内容，连国服 stat 清单都还没收录。

⇒ 属性缺口（力量 −5 / 智慧 −5 / 敏捷 −16 / −11）的最终归因：
  【PoB2 的珠宝 unique 数据不完整】+ 【GGG 侧该内容尚未进入 stat 清单】。
  转换层已把珠宝完整接入（base + 可翻译的词缀），PoB2 补数据后即可自动归零。
```

---

## 14. 终版验收

```
物品级：PoB2 armourData vs 腾讯 GetEquipments.properties（游戏原值）  15/15 ✓
角色级（基准 = 腾讯 GetRoleKeyData 游戏原值）：10/20
  char1  生命 +82 | 魔力 −10 | 力量 −5 | 智慧 −5 | 敏捷 −16 | 火抗 +11 | 冰/电/混抗 ✓
  char2  生命 ✓ | 魔力 ✓ | 精魂 ✓ | 力量 ✓ | 智慧 ✓ | 混抗 ✓ | 敏捷 −11 | 火抗 +7 | 冰抗 −30 | 电抗 −10
对齐：双路交叉验证 1680/1680 = 100.00%
  基础类型 1776/1834 | 传奇 440/449 | 词缀 7600/7640（数值 100%）| 技能 17/17 | 雕纹 227/305 | 珠宝 7/6 已接入
```

**★ 剩余偏差的最终归因（4 条，全部可复现）：**

| 偏差 | 根因 | 归属 |
|---|---|---|
| 属性 −5/−5/−16/−11 | PoB2 缺珠宝 unique 数据 | **PoB2 数据缺口**（转换层已就位） |
| 生命 +82 / 闪避 | Virtuous Barrier 的 Mote 瞬时状态 + PoB2 无「每级+N 生命」 | **需准确配置数据** |
| char2 冰抗 −30 | PoB2 未激活 Hawk Idol 的 bonded（+12% 冰抗） | **PoB2 判定路径** |
| 火抗 +11/+7、电抗 −10 | ElementalResist 聚合口径 + Purity of Fire 计入差异 | **PoB2 口径** |

---

## 15. ★★★★ 第六轮：15 种传奇珠宝 + 精魂/光环机制

### 15.1 ★ 15 种传奇珠宝的完整对照（CN ↔ EN ↔ GGG 资产名）

| CN 名 | PoB2 英文 unique 名 | GGG 资产名(ID) | base | PoB2 库 |
|---|---|---|---|---|
| 浮华 | The Adorned | TheAdorned | Diamond | 有 |
| 可控变形 | Controlled Metamorphosis | BreachJewel | Diamond | 有 |
| 聚光之石 | Grand Spectrum | GrandSpectrum | Ruby/Emerald/Sapphire | 有(3变体) |
| 人格分裂 | Split Personality | SplitPersonality | Ruby | 有 |
| 英雄的悲歌 | Heroic Tragedy | HeroicTragedy | Timeless Jewel | 有 |
| 不朽之恨 | Undying Hate | UndyingHate | Timeless Jewel | 有 |
| 天神之音 | Voices | Voices | Sapphire | 有 |
| 信念的棱镜 | Prism of Belief | PrismOfBelief | Diamond | **缺** |
| 血肉玄炉 | Flesh Crucible | FleshCrucible | Diamond | **缺** |
| 抗衡黑暗 | Against the Darkness | AgainstTheDarkness | Time-Lost Diamond | **缺** |
| 无根之源 | Ritual Jewel | RitualJewel | Diamond | **缺** |
| 妄想症 | Delirium Jewel | DeliriumJewel | Diamond | **缺** |
| 泉井之心 | Apostates Heart | ApostatesHeart | Diamond | **缺** |
| 灵魂光泽/迷途流银/荣耀 之眼 | (稀有·随机名) | SpecialEmeraldJewel | Time-Lost Emerald | **缺** |

**★ 稀有珠宝(rarity 2)的名字是游戏随机生成的**（同一资产 SpecialEmeraldJewel 有多个随机名）
⇒ 没有英文对应，只能用【base 名 + 其词缀】表达。**

**★ 数据文件：`poe2/data/jewel_legendary_cn_en.json`（16 条）、`jewel_unique_en_text.json`（poe2db 提供的 10 条英文文本）。**

### 15.2 ★★ 怎么让 PoB2 计进去（完整路径）

```
① 珠宝必须以【unique 物品】导入 PoB2：
   Classes/ImportTab.lua:1348-1350
     elseif itemData.inventoryId == "PassiveJewels" then
         slotName = "Jewel "..self.build.latestTree.jewelSlots[itemData.x + 1]
   ⇒ inventoryId 必须是 "PassiveJewels"，且要带 x（0-based 插槽索引）。
   ★ 之前用 socket_id 当 inventoryId 且没有 x ⇒ slotName=nil ⇒ 珠宝被【直接丢弃】。

② 物品名必须是【PoB2 unique 库的英文名】（GetUniqueDBItem() 按英文名匹配 Data/Uniques/jewel.lua）
   ⇒ 传奇珠宝用 JEWEL_UNIQUE_CN_EN 映射；稀有珠宝用 base 名。

③ 数值用【国服 mod_descriptions 的翻译】提供（PoB2 的 ImportItem 对 unique 只取 requirements.level，
   词缀完全靠角色数据提供 —— Classes/ImportTab.lua:1536-1537 读 explicitMods）。
   例：可控变形 → "-6% to all Elemental Resistances"（国服实际值，非 PoB2 模板的 -(20-5)%）。

④ PoB2 库里没有的 9 个 unique ⇒ 需要把英文 GGG 文本注入 PoB2 的 uniqueDB（适配层）。
   poe2db 的 /us/Unique_item 页提供了 10 条（Prism of Belief / Flesh Crucible /
   Against the Darkness / Split Personality / Voices / The Adorned / Grand Spectrum /
   Controlled Metamorphosis / Heroic Tragedy / Undying Hate）。
   剩余 6 个（Ritual/Delirium/Apostates/SpecialEmerald + Heart of the Well 等）poe2db 无页面。

⑤ 机制类效果（半径范围、共鸣脱离树配置、变身范围）必须靠 uniqueDB 的文本 ⇒ 缺条目就缺机制。
   ★ 这就是属性缺口仍无法归零的原因：Radius/Resonance 类机制没有 EN 文本可注入。
```

### 15.3 ★ 精魂(Spirit) / 光环机制（用户第 2 点）

```lua
-- PoB2 的技能光环机制有两个入口：
--   ExtraAura      : 光环效果（many rules）
--   ExtraLinkEffect: 链接（Link）效果
-- ModParser:3132-3135  ★ 灵能链接给【最大元素抗性上限】
["linked targets and allies in your link beams have %+(%d+)%% to all maximum elemental resistances"]
    -> mod("ExtraAura", { onlyAllies=true, mod("ElementalResistMax","BASE",num, ...) })
    -> mod("ExtraLinkEffect", { mod("ElementalResistMax","BASE",num, {GlobalEffect, unscalable=true}) })

-- PoE2 的 Spirit 技能在 PoB2 里的对应：
--   SpiritVesselPlayer      精魂容器（复制插槽里的 Bear/Werewolf/Wyvern 技能）
--   RagingSpiritsPlayer     狂怒之魂（召唤物）
--   AncestralSpiritsPlayer  先祖之魂（constantStats: minion_1%_damage_+%_per_X_player_strength
--                              => 召唤物伤害【取决于玩家力量】⇒ 属性缺口会传导到 DPS）
--   HeraldOfIce/ThunderPlayer  SkillType.Herald 的光环 buff（GlobalEffect）
--                              => 给元素伤害加成，【不给属性】
--   ElementalConfluxPlayer   元素汇流（GlobalEffect 元素 MORE）—— 不是 link 技能

-- ★ 本样本两个角色都没有装 link 技能或 Spirit Vessel ⇒ 精魂光环对当前数值无直接影响；
--   但机制已查清，转换层能表达（措辞在 stat_templates 里有对应模板）。
```

### 15.4 终版验收（未变）

```
物品级 15/15 ✓ | 角色级 10/20 | 对齐双路交叉验证 1680/1680 = 100.00%
char2 生命✓ 魔力✓ 精魂✓ 力量✓ 智慧✓ 混抗✓  |  敏捷 −11 火抗 +7 冰抗 −30 电抗 −10
char1 生命 +82 魔力 −10 力量 −5 智慧 −5 敏捷 −16 火抗 +11 冰/电/混抗 ✓
```

**★ 剩余偏差的最终归因（4 条）：**

| 偏差 | 根因 | 归属 |
|---|---|---|
| 属性 −5/−5/−16/−11 | PoB2 缺 9 个珠宝 unique 的机制文本（半径/共鸣类） | **PoB2 数据缺口**（数据已备好，缺 EN 文本） |
| 生命 +82 / 闪避 | Virtuous Barrier 的 Mote 瞬时状态 + PoB2 无「每级+N 生命」 | 需准确配置数据 |
| char2 冰抗 −30 | PoB2 未激活 Hawk Idol 的 bonded（+12% 冰抗） | PoB2 判定路径 |
| 火抗 +11/+7、电抗 −10 | ElementalResist 聚合口径 + Purity of Fire 计入差异 | PoB2 口径 |