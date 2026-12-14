# PoE2 15 种传奇珠宝 完整对照与 PoB2 支持状态

当前连接：见 `kit/data/current_role.txt` 与 `kit/data/current_share_code.txt`（★ 只看当前连接的数据）

| # | CN 名 | PoB2 unique 名 | base | GGG 原版效果 | 对天赋树的影响 | PoB2 支持 | 当前连接 |
|---|---|---|---|---|---|---|---|
| 1 | **抗衡黑暗** | Against the Darkness | Time-Lost Diamond | 2 个随机珠宝词缀（Random Jewel Modifiers ×2） | 视随机词缀 | ModParser 无数值规则 | — |
| 2 | **可控变形** | Controlled Metamorphosis | Diamond | 半径可变(8档)；**范围内天赋点可脱离树连接分配**；-(20-5)% 元素抗性 | ★★★ 直接改变天赋点分配 | ModParser:5604-5616 radiusIndex + :5599 AllocateFromNodeRadius | ★有 PassiveJewel_20 |
| 3 | **聚光之石** | Grand Spectrum | Ruby | 每颗：+2% 最大生命 | 间接(受其它 Spectrum 数量影响) | ModParser 'per socketed Grand Spectrum' | — |
| 4 | **聚光之石** | Grand Spectrum | Emerald | 每颗：+2% 精魂 | 间接 | 同上 | — |
| 5 | **聚光之石** | Grand Spectrum | Sapphire | 每颗：+4~6% 全元素抗性 | 间接 | 同上 | — |
| 6 | **血肉玄炉** | Flesh Crucible | Diamond | 随机 1 个 keystone 被动 + 1 条随机词缀 | ★★★ keystone 直接改树 | — (需完整 GGG 原文) | — |
| 7 | **无根之源** | Ritual Jewel | Diamond | **共鸣(Resonance)范围内的天赋点可脱离树连接分配** | ★★★ 直接改变天赋点分配 | ModParser:5603 JewelData intuitiveLeapLike（措辞已验证可解析） | ★有 PassiveJewel_4 |
| 8 | **泉井之心** | Apostates Heart | Diamond | +14% 火 / +16% 雷 额外伤害；击杀回蓝2%；额外异常阈值=10% 护盾上限 | 无 | 已注入 ✓ | ★有 PassiveJewel_20(char1) |
| 9 | **英雄的悲歌** | Heroic Tragedy | Timeless Jewel | Remembrancing (100-8000) songworthy deeds by the line of Vorana/Medved/Olroth；**范围内天赋点被 Kalguur 征服(改写数值)** | ★★★★★ 把范围内天赋点的数值改写成 Kalguur 对应值(最高8000) | ModParser:6294 → JewelData.conqueredBy + conquerorList | — |
| 10 | **妄想症** | Delirium Jewel | Diamond | Delirium 系（随机词缀） | 视词缀 | — (需完整 GGG 原文) | ★有 PassiveJewel_16 |
| 11 | **信念的棱镜** | Prism of Belief | Diamond | +1~3 所有技能等级 | 无 | 已注入 ✓ | ★有 PassiveJewel_15 |
| 12 | **人格分裂** | Split Personality | Ruby | **可从其它职业(Mercenary/Ranger/Shadow/Sorceress/Templar/Warrior)的起点分配天赋点** | ★★★ 改天赋点来源 | AllocateFromNodeRadius + JewelData | ★有 PassiveJewel_12 |
| 13 | **浮华** | The Adorned | Diamond | (0-150)% 增强插槽内雕纹/宝石效果 | 间接(放大其它宝石) | ModParser 'increased Effect of Jewel Socket Passive Skills' | — |
| 14 | **不朽之恨** | Undying Hate | Timeless Jewel | Glorifying the defilement of (100-8000) souls in tribute to Amanamu/Kulemak/Kurgal/Tecrod/Ulaman；**范围内天赋点被 Abyssals 征服(改写数值)** | ★★★★★ 同英雄的悲歌，Abyssals 版 | ModParser:6297 → JewelData.conqueredBy | — |
| 15 | **天神之音** | Voices | Sapphire | **分配 2/3/4 个 Sinister(漆黑)宝石插槽** | ★★★ 改宝石槽位数 | ModParser:5964 GrantedPassive SinisterJewelSockets | — |

---

## ★ 对天赋树有直接、巨大影响的 4 个（BD 核心）

```
① 可控变形 Controlled Metamorphosis
   "Passives in Radius can be Allocated without being connected to your tree"
   + 半径 8 档（Very Small ~ Massive）+ -(20-5)% 元素抗性
   => 你可以【把树外的天赋点接进来】。Build 越界，BD 越强。

② 无根之源 Ritual Jewel
   "Passives in Radius of Resonance can be Allocated without being connected to your tree"
   => 同上，机制是【共鸣】范围。

③ 英雄的悲歌 Heroic Tragedy / ④ 不朽之恨 Undying Hate
   "Remembrancing (100-8000) songworthy deeds by the line of Vorana/Medved/Olroth"
   "Glorifying the defilement of (100-8000) souls in tribute to Amanamu/..."
   "Passives in radius are Conquered by the Kalguur/Abyssals"
   => ★★★ 范围内的天赋点【被征服】：节点的数值被改写成 Kalguur/Abyssals 的对应值（最高 8000）
      —— 这是把【普通天赋点升级成传奇级数值】的机制，对 BD 提升幅度最大。
   PoB2 实现：ModParser:6294/6297 -> JewelData.conqueredBy{ id, conqueror=conquerorList[...] }
             conquerorList = {vorana/medved/olroth -> kalguur 1/2/3,
                           amanamu/kulemak/kurgal/tecrod/ulaman -> abyss 1..5}
   数据支撑：Data/TimelessJewelData/LegionPassives.lua (247KB) + NodeIndexMapping.lua (96KB)

⑤ 人格分裂 Split Personality —— 可从【其它职业起点】分配天赋点（改变天赋点来源）
⑥ 天神之音 Voices —— 分配 2/3/4 个 Sinister 宝石插槽（改变可用宝石位）
⑦ 血肉玄炉 Flesh Crucible —— 随机 1 个 keystone（直接改树）
```

---

## ★ 已做的准备

```
· PoB2 Data/Uniques/jewel.lua：9 条 -> 16 条（补齐 Ritual/Delirium/Apostates Heart/
  Prism of Belief/Special Emerald/Against the Darkness/Flesh Crucible）
  ★ Heroic Tragedy(15 行) 与 Undying Hate(19 行) 是 PoB2 原库那份【含完整机制文本】的，未被覆盖
· 涂油(anoint)：国服 enchantMods 的 "配置 [DeliriumAnoint_X|Y]" -> "Allocates Y"
  （stat_templates 收录了全部 876 种涂油的 GGG 原版措辞）
  ★ 验证：PoB2 的 GrantedPassive 里出现 paragon + thaumaturgic generator，
  ResolveGrantedPassiveNodes 解出节点 56666 "Thaumaturgic Generator" ✓ 已加进天赋树
· 传奇珠宝的 GGG 机制行已在 stat_templates 收录（Remembrancing/Glorifying 等）
```

---

## ★ 尚未解决（下一步）

| # | 项 | 状态 |
|---|---|---|
| 1 | **把 15 种珠宝的 GGG 原版【完整文本】（含 Source/Variant/Radius/机制行）补齐** | 7 条只有简化文本；GGG 原版需从 poe2db 详情页取 |
| 2 | **英雄的悲歌/不朽之恨的 conqueredBy 实际生效验证** | 机制已实现，但本角色未装备，需构造测试 |
| 3 | **血肉玄炉/抗衡黑暗/妄想症的随机词缀** | 国服 mod_descriptions 为空（随机），需从 GGG 词缀池反推 |
| 4 | 生命 +218 / 敏捷 −10 / 火抗 +11 | 见主报告 `4 |
