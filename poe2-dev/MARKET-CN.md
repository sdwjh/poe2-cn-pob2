# 国服版 PoB2 市场查询 —— 转换方案

## 结论：PoB2 的市场功能【天然可用】，只需换 host

### 1. PoB2 原本指向哪里

```lua
-- Classes/TradeQuery.lua:70 / Classes/TradeQueryRequests.lua:23
self.hostName = "https://www.pathofexile.com/"
-- Classes/TradeQuery.lua:136
launch:DownloadPage("https://www.pathofexile.com/api/trade2/data/static", ...)
-- Classes/TradeQuery.lua:1398
s_format("https://www.pathofexile.com/trade2/search/%s/%s", self.pbLeague, tradeHelpers.B64GzipEncode(queryStr))
-- Classes/TradeQueryGenerator.lua:387
easy:setopt_url("https://www.pathofexile.com/api/trade2/data/stats")
```

### 2. 国服对应端点（已实测 200 匿名可用）

```
https://poe.game.qq.com/api/trade2/data/items     200  284 KB
https://poe.game.qq.com/api/trade2/data/stats     200  990 KB
https://poe.game.qq.com/api/trade2/data/static    200  198 KB
https://poe.game.qq.com/api/trade2/data/leagues   200  0.5 KB   （联赛 id 是中文，realm=poe2）
```

### 3. 已完成的切换（5 处）

```
[host] OK TradeQuery.lua          hostName
[host] OK TradeQueryRequests.lua  hostName
[host] OK TradeQuery.lua          api/trade2/data/static
[host] OK TradeQueryGenerator.lua api/trade2/data/stats
[host] OK TradeQuery.lua          trade2/search
```

★ 联赛列表是运行时从 `api/leagues` 拉的（TradeQueryRequests.lua:525）
  ⇒ 换 host 后国服联赛自动生效，无需另配。

### 4. ★ 匹配用 id / 文本 —— 关键设计

```lua
-- TradeQueryGenerator.lua:ProcessMod 的注释：
--   "this function generally uses the .tradeHashes field of each exported mod,
--    ... matches each stat / mod line to an entry in
--    https://poe.game.qq.com/api/trade2/data/stats via the trade hash."
```

★ **发给 GGG 的 query 用的是 stat id（`explicit.stat_XXXX`），国服与国际服 id 完全相同**
  ⇒ 物品规划器 / 「买相似的物品」的查询【天然跨服可用】。

★ **但 `TradeHelpers.lua:171 findTradeIdOption(modLine, modType)` 是按【英文文本】匹配的**
  （`optionTradeStatMap` 用 `entry.text` 建 pattern），而 PoB2 解析出的 mod 行是英文。
  ⇒ **主文件 `Data/TradeSiteStats.lua` 必须保留英文文本**，否则匹配全断。

```
★ 因此的正确分工：
  Data/TradeSiteStats.lua      保留英文  -> 用于本地 mod 文本匹配
  Data/TradeSiteStats_CN.lua   中文版    -> 已生成（7676 条文本替换），用于【显示层】
  查询请求                     走 poe.game.qq.com + GGG stat id  -> 天然跨服
```

### 5. 已生成国服 stat 文本表

```
国服 cn_stats.json：7640 条（GGG stat id -> 中文文本）
CN 版 TradeSiteStats_CN.lua：7676 条文本替换完成
★ 与 stat_templates.json 是同一套 id => 词缀的中英对照可复用
```

### 6. ★ 剩下的唯一障碍：登录态（POESESSID）

```
国服 trade2/search 与 trade2/fetch 需要 POESESSID（未登录实测 401）。
★ 绝不代用户登录、绝不存储/打印 POESESSID（PoB2 的国际服 OAuth 也是玩家自己登录）。
★ 数据端点（items/stats/static/leagues）匿名可用 => 物品规划器与离线权重计算不受影响。
```

---

## 一句话总结

```
Agent 的活 = WeGame 数据 -> GGG 官方对应（ID/名称/数值）-> 喂 PoB2
PoB2 的活  = 计算 DPS/防御/提升方案/市场查询（国服只需换 host，id 天然通用）
```
