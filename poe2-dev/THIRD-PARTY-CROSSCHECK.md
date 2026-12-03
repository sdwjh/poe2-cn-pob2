# 第三方交叉验证 —— poe2db.tw 的 WeGame -> .build 通道

> 对象：`https://poe2db.tw/cn/account`（把 WeGame 一键分享网址转成 `.build`）
> 目的：搞清它的原理，并用**同一角色**的第三方转换结果交叉验证我们的转换。
> 调研时间：2026-12-03；样本角色：今次发达啦 / Gemling Legionnaire / lvl 99（与 `samples/poe2-cn-wegame/` 同一个）

## 1. 它的完整链路（已逐步验证）

```
① 用户粘贴【WeGame 一键分享网址】
   前端校验：必须含 https://www.wegame.com.cn/helper/poe2/#/share/ 且 share_code 长度 = 64
② GET /api/requestShareCode?share_code=<64位>
   -> {"code":200,"location":"qq_build?name=<角色名>"}
③ 跳到 /cn/qq_build?name=<角色名>  <- 服务端渲染的**角色展示页**（中文装备/词缀/技能）
④ 页面里 <button id="build-btn" data-planname="<名>" data-plan="{...}">
   前端把 data-plan（JSON）JSON.stringify 后塞进 data: URI -> 下载 "<角色名>.build"
```

★ **输入的 share_code 就是我们用的同一个 64 位码** -> 输入侧完全一致。

## 2. 那个 .build 的实际内容（10KB 的 **JSON**，不是 XML）

```json
{
  "name": "今次发达啦 Lv.99 ",
  "author": "poe2db.tw",
  "ascendancy": "Mercenary3",
  "passives": [ {"id":"dexterity46"}, ... 155 ],
  "items":    [ {"inventory_id":"Gloves1","additional_text":"Array\nArray\n..."}, ... 11 ],
  "skills":   [ {"id":"Metadata/Items/Gem/SkillGem...","support_skills":[...]}, ... 20 ]
}
```

## 3. 与我们**同一角色**逐项对比

| 维度 | poe2db 的 .build | 我们 | 判定 |
|---|---|---|---|
| **天赋节点** | 155 个（**stringId**）| 155 个（数字 ID）| **完全一致**：把 stringId 映射回数字后**交集 155、零差异** |
| 装备件数 | 11 | 16 | 我们多 5 件（**药剂/咒符**）|
| **装备词缀** | **全坏**：`additional_text` = `"Array\nArray\n..."`（JS 数组被 toString）| 完整 | **poe2db 的 bug** |
| 技能 | 20，只有 `id` + `support_skills`（**无等级/品质**）| 20，+ `properties`（Level/Quality/Reservation）| 我们更全 |
| 技能等级/品质 | 无 | 有（如 Wind Dancer Quality +23%）| 我们更全 |
| gem id | 11 个用 **GGG 的 gameId**（单数 `Metadata/Items/Gem/`）| PoB2 的表键（复数 `Gems/`）| **poe2db 踩了 PoB2 数据坑**（见 §5）|
| 药剂/咒符 | **无** | 有 | 我们更全 |
| **格式** | JSON | char_data JSON（GGG 官方 API 形态）| **PoB2 只吃 XML**（`PassiveSpec:214-245` 全是 `xml.attrib`）|

## 4. 词缀原文的交叉验证（同一份国服数据，两个独立实现）

从 poe2db 页面解出 **425 条**中文词缀，与我们的 `GetEquipments.json` + `GetSkills.json` 对比：

- **339 条只有 poe2db 有** -> 全是**辅助宝石的 `gemTabs[].pages[].stats`**
  （例：`22% 的几率额外产生一个旋龙`、`你每有 10 点敏捷，该技能的召唤生物攻击速度提高 1%`）。
  **我们不需要喂它们**：PoB2 的辅助宝石效果来自**它自己的 `Data/Gems.lua`**
  （按 gem 名 + 品质查 statMap），我们只要给对**名字与品质**即可。
- **辅助宝石品质我们喂对了**：主技能 Quality（如 Wind Dancer +23%）✓；
  辅助宝石 66 颗里只有 2 颗带 Quality —— **国服数据本身就没有**别的品质。
- **`SupportGemCategory` 的中文无��**：PoB2 全文不读它
  （唯一命中是无关的 `Export/spec.lua` 的 `microtransactiongemcategory`）；
  PoB2 判同类别辅助宝石冲突用的是 `gemFamily`（按 gem 名），不是 category。
- poe2db 页面里**也原样显示** `58 个[BrokenFace|毁面首领]` -> 第三方同样没翻这条，
  印证我们补 `58 Broken Boss Faces` 是**比它多做的一步**。

## 5. 它踩的坑（=> 我们新增 G6 闸门的理由）

**同一实体、两个 ID 空间**：

```lua
-- PoB2 Data/Gems.lua:11591
["Metadata/Items/Gems/SkillGemChargeRegulation"] = {
    name = "Charge Regulation",
    gameId = "Metadata/Items/Gem/SkillGemChargeInfusion",  -- ★ GGG 官方叫 Charge Infusion
```

| ID 空间 | 形态 | 谁在用 |
|---|---|---|
| GGG 官方 (gameId) | `Metadata/Items/Gem/...`（**单数**）| GGG API、poe2db |
| PoB2 的表键 | `Metadata/Items/Gems/...`（**复数**）| `Data/Gems.lua`、`Data/ModRunes.lua` |

PoB2 自己的 `Data/CharacterMeleeSkills.lua` 用单数、`Data/Gems.lua` 用复数 —— **PoB2 自己不一致**。
喂错空间 = PoB2 查不到 = **静默失效**（战矛突刺之类显示为 `?`）。
poe2db 的 11 个 melee skill id 全用了 GGG 的 gameId -> 正是这个坑。
我们靠适配层 A9（`patchMeleeSkillGemIds`）修同类问题。

=> 新增 **G6 标识符落位闸门**（`poe2-kit/check_id_space.py`）：
每个标识符必须能在 PoB2 **对应的那张表**里找到：

| 标识符 | PoB2 的表 |
|---|---|
| 装备基底 | `Data/Bases/*.lua` 的 itemBases |
| 传奇装备名 | `Data/Uniques/*.lua` |
| 传奇珠宝名 | `Data/Uniques/jewel.lua` |
| 插槽雕纹/灵魂核心 | `Data/ModRunes.lua` |
| 技能宝石/辅助宝石 | `Data/Gems.lua` 的 baseTypeName |
| 天赋节点 ID | `TreeData/<ver>/tree.json` |
| 获得技能名 | `Data/Gems.lua`（PoB2 按名字查 gem）|

分级：
- **阻塞**：基底/技能宝石/辅助宝石/天赋节点/插槽物落位失败 -> 算错了，必须修
- **仅警告**：unique 名落位失败 -> **PoB2 收录差异**（GGG 有、PoB2 的库还没有）,
  该 unique 的固有机制在 PoB2 侧不生效，但它的词缀是我们喂的（照样生效）。
  实测：我们的词典 453 条里有 **63 条**不在 PoB2 的 395 条 unique 库里。

## 6. 结论

- **不能替代我们的路径**：装备词缀全坏、缺药剂、格式是 JSON 而 PoB2 只吃 XML。
- **但是极好的交叉验证基准**：
  1. **天赋 155/155 与第三方完全一致** -> 我们的天赋转换可以放心；
  2. 它踩的"ID 空间"坑印证了我们适配层该修什么 -> 催生了 G6 闸门；
  3. 它在"提取装备词缀"这一步直接崩了 -> **这一步是真难点**，我们做对了。
- 另一个可复用来源：poe2db 角色页里每个中文关键词都带 `data-hover="?s=<base64>"`,
  那是 **poe2db 自己的关键词 ID**（不可逆、不含 GGG stat id），
  但**页面渲染的国服中文原文**本身可用来核对我们的原始数据。
