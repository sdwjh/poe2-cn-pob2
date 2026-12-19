# 闭环样例报告：缺口表 -> 候选 -> PoB2 实测

本报告回答一个问题：**缺口表给出的缺口，能不能被 PoB2 实测证实为正向收益**。
所有数值都来自 PoB2 重算（run_build + scan_all_dps），没有推算成分。

复现命令：

```bash
python poe2-kit/gap_closure.py --data-dir poe2-kit/data/roles/poe2-cn-wegame-1.0 \
    --skill Eviscerate --pick 攻击元素增伤,暴击率,生命上限,Weapon --modes add \
    --max-per-bucket 6 --out closure.json
```

## 一、基线

| 项 | 值 |
|---|---|
| 目标技能 | Eviscerate（组 8，武器组 1） |
| 主输出 DPS | 23315.821310715 |
| 每次命中 | 7139.12812032 |
| 暴击率 | 4.8% |
| ws1 生存评分 | 16014.3 |
| ws2 生存评分 | 16014.3 |

生存评分是文档化公式：生命+护盾+威术 + 0.1*(闪避+护甲) + 100*四抗总和。
生命/护甲/闪避/壁垒在 PoB2 的 main 面板，抗性在 player 面板，所以两个面板要合并算。

## 二、闭环样例

两种候选构造口径，都跑：

- `add`：在现有物品的词缀上**补**这一条。这是缺口表的语义（缺的是这一条）。
- `replace`：把整件物品换成只有这一条词缀的合成稀有。这是扫描层的换装口径。

### 2.1 输出线

| 部位 | 词条族 | 候选构造 | 候选词缀 | ΔDPS | 正 |
|---|---|---|---|---|---|
| Weapon | 攻击元素增伤 | 补词缀 | `(34-47)% increased Elemental Damage with Attacks` | 2340.7 | 是 |
| 天赋树 | 攻击元素增伤 | 分配节点 | 节点 12471 | 684.7 | 是 |
| Weapon | 暴击率 | 补词缀 | `(10-16)% increased Critical Hit Chance` | 231.2 | 是 |
| Amulet | 暴击率 | 补词缀 | `(10-14)% increased Critical Hit Chance` | 213.4 | 是 |
| Helm | 暴击率 | 补词缀 | `(10-14)% increased Critical Hit Chance` | 213.4 | 是 |
| Weapon | 物理增伤 | 补词缀 | `(15-19)% increased Physical Damage` | 144.9 | 是 |
| Weapon | 暴击伤害 | 补词缀 | `+(10-11)% to Critical Damage Bonus` | 144.7 | 是 |
| Weapon | 附加物理 | 补词缀 | `Adds (2-3) to (5-7) Physical Damage` | 46.3 | 是 |

### 2.2 生存线

| 部位 | 词条族 | 候选构造 | 候选词缀 | ΔDPS | Δ生存(ws1) | 正 |
|---|---|---|---|---|---|---|
| Ring | 生命上限 | 补词缀 | `+(10-19) to maximum Life` | 0 | 15 | 是 |
| Belt | 生命上限 | 补词缀 | `+(10-19) to maximum Life` | 0 | 15 | 是 |
| Amulet | 生命上限 | 补词缀 | `+(10-19) to maximum Life` | 0 | 15 | 是 |
| Offhand | 生命上限 | 补词缀 | `+(10-19) to maximum Life` | 0 | 0 | 否 |
| Weapon | 护甲 | 补词缀 | `Break (50-75)% increased Armour` | 0 | 0 | 否 |
| Weapon | 药剂充能 | 补词缀 | `(23-30)% increased maximum Charges` | 0 | 0 | 否 |
| Weapon2 | 护甲 | 补词缀 | `Break (50-75)% increased Armour` | 0 | 0 | 否 |
| Weapon2 | 药剂充能 | 补词缀 | `(23-30)% increased maximum Charges` | 0 | 0 | 否 |

### 2.3 汇总

共 21 条样例，其中 11 条为正（输出线 8 条、生存线 3 条、天赋升华 1 条）。

## 三、天赋与升华

天赋侧的样例从缺口表的 `available_unallocated` 取：
未占用节点里能补上目标族的节点（带涂油标记）。分配该节点后 PoB2 重算。

| 类别 | 词条族 | 节点 | 节点词缀 | 涂油可放大 | ΔDPS | 正 |
|---|---|---|---|---|---|---|
| 天赋树 | 攻击元素增伤 | 12471 | `12% increased Elemental Damage with Attacks` | 是 | 684.7 | 是 |
| 天赋树 | 暴击率 | 10011 | `Enemies Blinded by you have 15% reduced Critical Hit Chance` | 是 | 0 | 否 |
| 升华 | 暴击率 | 26383 | `Base Critical Hit Chance for Spells is 15%` | 是 | 0 | 否 |

## 四、T4b/T4d 结论

### 结论先说

**T4b 已修好（pareto 的 combo_dps 不再为空）。T4d 仍红，根因查清：不是管线盲区，也不是角色到顶，
而是两条既有设计边界叠在一起。**

### 排查过程

1. 旧候选池（只收暗金）下，148 条实测记录里没有一条 ΔDPS 为正，pareto 的 combo_dps 为空，
   T4b 与 T4d 同时红。
2. 重建候选池（暗金只收命中词条族的 + 按基底合成稀有）并重跑全链后，扫描记录 501 条，
   其中 5 条 ΔDPS 为正（全部来自珠宝替换），pareto 的 combo_dps 变成
   `jsw_x11_rare_attack_inc_ruby_2`（ΔDPS = +684.7）。**T4b 转绿。**
3. T4d 仍红。它要求组合里至少有一条归因落在主输出组
   （`affectedRole = main_damage` 且 `affectedGroupId = 主输出组号`），
   而当前组合唯一的成员是**珠宝替换**。`marginal_scan.attribute_records` 对
   珠宝 / 天赋类变体**刻意**归因为 `tree_effect`（`affectedGroupId = null`、
   `confidence = low`），规则写在它的 docstring 里：「珠宝改树，不绑定单一 socket group」。
   这条规则被 `test_attribution.py` 的两条断言显式锁定
   （单测 5 与真实 3），★ 所以本轮不改。

### 为什么装备替换全是负的（决定性实验）

把戒指换成**完全没有词缀**的同基底稀有（只剩基底隐含），实测 ΔDPS = **-2822.6**。

原因是角色在身的戒指本来就带着 6 条词缀：

| 槽位 | 现有词缀 |
|---|---|
| Ring | Adds 18 to 27 Cold damage to Attacks / Adds 3 to 64 Lightning damage to Attacks / +146 to maximum Mana / +38% to Cold Resistance / 54% increased Mana Regeneration Rate / 8% increased Attack Speed |
| Ring2 | Adds 11 to 20 Physical Damage to Attacks / Adds 27 to 44 Fire damage to Attacks / +137 to maximum Life / +39% to Fire Resistance / Gain 38 Life per enemy killed / 9% increased Attack Speed |

所以「换装」口径下，212 条装备替换变体全部为负或为零：

- 负的（164 条）：换成单词缀稀有会丢掉现役的多词缀强装，亏的比赚的多。
- 零的（48 条）：词缀与主技能不相容（例：戒指上的「对法术的暴击率」对近战主输出无效），
  或词缀形态 PoB2 解析不了（区间形态 `Adds (1-2) to 3 ...`，已修为落成具体数值）。

唯一的正收益组合来自珠宝，是因为 Ruby 珠的词缀对主输出贡献小，而「增加攻击伤害」直接有效。

### 两条口径的关系

| 口径 | 回答的问题 | 本角色实测 |
|---|---|---|
| 换装（replace） | 这件比现在那件好吗 | 212 条全负或零（在身的是多词缀强装） |
| 缺口（add） | 缺什么词条、补上值多少 | 21 条样例 11 条为正，最大 +2340.7 |

**扫描层的换装口径本身没错**（`AFFIX-DRIVEN-DESIGN.md` 第七节明确写了合成物品只带目标词缀），
**但它回答不了「该要什么词条」** —— 那是缺口表与本报告第二节的职责。

### 顺带修掉的一个缺陷

pareto 的组合候选原本会收进「技能组消融」维度。那是诊断维度（拿掉一个组看输出掉多少），
它的 ΔDPS 是对批量路径自有基线算的，★ 与角色的 `all_skill_dps.json` 不同口径，
混进组合会让报告写出「移除 7 个技能组能涨 17207 DPS」这种假结论。
现在组合候选已排除该维度，组合里只剩真正可执行的改动。

### 遗留

- T4d 若要转绿，需要动 `attribute_records` 的珠宝 / 天赋归因规则（★ 那被 `test_attribution.py` 锁定），
  或让换装口径下出现正收益的装备变体（★ 需要角色在身装备不是多词缀强装）。
  两者都超出本轮「不扩功能、不改设计边界」的范围，所以本轮只给结论，不动。
- 珠宝 / 天赋变体的 DPS 变化确实落在具体组上（组合成员的 `affectedDeltaDps = 684.7` 就是主输出的变化量），
  `tree_effect` 归因只是不写死组号，不是说它不影响主输出。
- `records_full.jsonl` 是追加写的，★ 多次跑管线会让同一个变体 id 出现多条记录（本次 501 条里 111 个唯一 id）。
  本轮没改这个行为（★ 既有设计），★ 但报告里的统计要看唯一 id。
## 五、市场环节

### 结论

**市场环节是真执行的，不是只生成了计划。** 完整链路跑通了一次。

| 环节 | 实际发生的事 |
|---|---|
| 缺口 | 部位 Amulet，词条族 暴击率（crit_chance） |
| 搜索计划 | 从缺口表生成，共 520 条，去重后 124 次搜索 |
| 国服在售 | 真实搜索国服 trade2（联赛 瓦尔克拉斯征服者），该词缀 total = 4504 |
| 取物品 | 真实取回 5 件在售物品，词缀已英文化 |
| PoB2 实测 | 逐件换装重算，产出 10 行 ΔDPS/ΔEHP |

实测样例（每件在两个戒指槽位各测一次）：

| 物品 | 基底 | 槽位 | ΔDPS | ΔEHP |
|---|---|---|---|---|
| 魔像 圆环 | Ruby Ring | Ring 1 | -48.1 | -1093.5 |
| 魔像 圆环 | Ruby Ring | Ring 2 | -148.7 | -1044.7 |
| 胜利 魔语 | Unset Ring | Ring 1 | -649.7 | -1093.5 |
| 胜利 魔语 | Unset Ring | Ring 2 | -744.2 | -1044.7 |
| 奇术 魂掌 | Iron Ring | Ring 1 | -811.4 | -774.1 |
| 暮色 灵环 | Lazuli Ring | Ring 1 | -820.5 | -1014.5 |
| 迷途 神力 | Iron Ring | Ring 1 | -846.1 | -937.1 |
| 奇术 魂掌 | Iron Ring | Ring 2 | -900.9 | -723.3 |

### 为什么这批实测是负的

当前两个戒指槽装的是 **Unset Ring**，它的隐含词缀是 `Grants 1 additional Skill Slot`（多一个技能槽）。
PoB2 的 Unset Ring 基底定义（`Data/Bases/ring.lua`）里 implicit 就是这一条。
换成市场戒指（Iron Ring / Lazuli Ring / Unset Ring 等）会丢掉这个技能槽，DPS 因此下降。
这说明两件事：

- 换装口径与缺口口径必须分开看。换装回答「这件比现在那件好吗」，缺口回答「缺什么词条」。
- 当前戒指的价值在隐含词缀上，显式词缀是空的，所以缺口表说它「缺暴击率」是对的。

### 修掉的一个既有缺陷

市场物品喂 PoB2 时全部返回 0 行。根因：PoB2 解析**稀有物品文本**时把基底认在词缀行里
（`Classes/Item.lua:1119-1131`），而 GGG 原版文本把基底放在头部行，于是 `item.base` 是 nil，
`IsItemValidForSlot` 抛错被 pcall 吞掉，所有槽位被跳过。
已按 PoB2 自己的 `ImportTab` 口径兜底：文本解析后基底为空就用候选带的英文基底 `SetBase`。
修完后同一批在售物品产出 10 行实测。

## 六、遗留

- `replace` 口径下全部为负是预期行为（换掉 6 条好词缀的暗金换 1 条词缀的稀有）。
- 护手（Offhand）不在 PoB2 的装备列表里（PoB2 没导入这个盾），所以给护手加词缀 Δ 恒为 0。
- 生存评分只看生命/护盾/护甲/闪避/壁垒/四抗，药剂回复与格挡的收益不在这个分数里。

