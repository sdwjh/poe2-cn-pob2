# 市场（交易行）数据源调研 —— 国服 PoE2

> 调研：2026-12-03/04（实测：Node fetch / DNS / 前端 bundle 反推 / 对照组实验）
> 交叉参考：上游 pob4agents `poe2/MARKET-CN.md`、`repo/docs/architecture.md`、`profile_import/site.py`

## 零、结论摘要

★ **国服 PoE2 的 GGG 官方交易行 API = `https://poe.game.qq.com/api/trade2/*`（realm=`poe2`）**，
  与国际服**同一套 API 规范**（PoB2 引擎的 `TradeQuery` 本来就指向国际服 `/api/trade2/`，换 host 即国服）。
  **数据端点匿名可用**（items / stats / static / leagues）；只有 `search` / `fetch` 需要 `POESESSID`。

| 端点 | 实测 | 鉴权 |
|---|---|---|
| `/api/trade2/data/leagues` | 200 / 302B | 匿名 |
| `/api/trade2/data/items` | 200 / 284KB | 匿名 |
| `/api/trade2/data/stats` | 200 / 990KB | 匿名 |
| `/api/trade2/data/static` | 200 / 198KB | 匿名 |
| `/api/trade2/search/poe2/<联赛>` | **401 Unauthorized** | 需 `POESESSID` |
| `/api/trade2/fetch/<ids>` | 未测 | 需 `POESESSID` |

## 一、★★ 1 代 / 2 代必须隔离（本文档最重要的坑）

腾讯把**两代 API 并存在同一个域名**下，路径只差一个 `2`：

```
poe.game.qq.com/api/trade/data/*     -> 200  ★★ 这是 【PoE1】 数据
poe.game.qq.com/api/trade2/data/*    -> 200  ★★ 这是 【PoE2】 数据
```

判别依据（实测，不要靠猜）：

```
/api/trade/data/items  的类目：accessory armour card currency flask gem jewel map weapon
                        monster heistequipment heistmission logbook sanctum sentinel memoryline
                        tincture corpse idol graft wombgift enshrined chart viscera microtransaction
                        -> 夺宝奇兵 / 先祖密藏 / 禁域 / 灵能护卫 / 酊剂 / 灵柩 / 魔偶 / 移植物 / 雾隐 / 海图 / 脏器
                        = 全是 PoE1 物品，且【没有 Charm（护符）类目】

/api/trade2/data/items 的类目：accessory(154) armour(1673) currency(63) flask(48) gem(723)
                             jewel(24) map(45) weapon(488) sanctum(12) wombgift(5) microtransaction(1)
                             -> 与国服 PoE2 角色数据的类目完全一致
```

★ 另一个更硬的判别：**`/api/trade2/data/leagues` 返回 `realm:"poe2"` 且联赛 id 是中文**
  （「周年庆巅峰挑战」「周年庆巅峰挑战（专家）」「奥杜尔秘符」）——
  **「周年庆巅峰挑战」正是我们国服角色数据里的 league** ✓

★ 反例（本文档上一版踩过）：查 `/api/trade/data/*` 看到「夺宝奇兵」等 PoE1 类目，
  就得出「国服没有 PoE2 市场」的结论 —— **错误结论**，原因是查了 1 代路径。

## 二、匿名数据与我们的词典/角色**完全对齐**（实测）

```
/api/trade2/data/items  2218 个中文基底
  三个角色的基底 15 / 16 / 13 条 -> 【100% 命中】
  （坚固裹手、黄金咒符、真银咒符、融冰咒符、翱翔战矛、万用腰带、华饰环甲…）

/api/trade2/data/stats  7642 条（按 stat id 索引）
  类目：pseudo(36) explicit(3038) implicit(170) fractured(798) crafted(1049)
        enchant(996) rune(583) desecrated(754) sanctum(164) skill(130)
  我们的 stat_templates.json 的 id 命中官方 -> 【7600 / 7600 = 100%】
  中文文本相同 7524 条，不同 76 条（全是「区域/地图」类词缀的措辞漂移）
```

★ **stat id 命名空间跨游戏/跨服共享**（`explicit.stat_XXXX`）→
  **id↔id 是唯一可靠的连接方式**（不是文本匹配）。

## 三、PoB2 引擎自带市场功能，只差 host

`poe2-engine/PoE2Game/Classes/` 里与市场 host 相关的位置（实测）：

```
ImportTab.lua:17        { label = "PoE2", id = "PoE2", realmCode = "poe2",
                          hostName = "https://www.pathofexile.com/", profileURL = ... }
CompareBuySimilar.lua:53  local hostName = "https://www.pathofexile.com/"
```

★ 引擎里**已经有中文版 stat 表**：

```
Data/TradeSiteStats.lua     英文原文（用于本地 mod 文本匹配 —— 必须保留英文）
Data/TradeSiteStats_CN.lua  988KB 中文版（用于显示层）
    样例：["id"] = "explicit.stat_2582079000", ["text"] = "咒符栏 #", ["type"] = "explicit"
```

★ **正确的分工（不可颠倒）**：

```
Data/TradeSiteStats.lua      保留英文  -> 本地 mod 文本匹配（TradeHelpers.findTradeIdOption 按英文文本匹配）
Data/TradeSiteStats_CN.lua   中文版    -> 显示层
查询请求                    走 poe.game.qq.com + GGG stat id  -> 天然跨服
```

★ 上游 pob4agents 已完成同样的 host 切换（`poe2/MARKET-CN.md` 记录改了 5 处：
  `TradeQuery.lua` 的 hostName、`TradeQueryRequests.lua` 的 hostName、
  `TradeQuery.lua` 的 `api/trade2/data/static`、`TradeQueryGenerator.lua` 的 `api/trade2/data/stats`、
  `TradeQuery.lua` 的 `trade2/search`）。
  我们这份引擎的 URL 组织方式与上游略有不同（host 集中在 `ImportTab.lua` 的 realm 配置），落地时需逐处确认。

## 四、PoB2 自己的市场查询用 stat id（天然跨服）

`TradeQueryGenerator.lua:ProcessMod` 的注释：

```
this function generally uses the .tradeHashes field of each exported mod,
... matches each stat / mod line to an entry in
https://poe.game.qq.com/api/trade2/data/stats via the trade hash.
```

★ **发给 GGG 的 query 用的是 stat id**（`explicit.stat_XXXX`），国服与国际服 id 完全相同
  => 物品规划器 / 「买相似的物品」的查询【天然跨服可用】。

## 五、两个方法论教训

### 5.1 不能用「302」当「路由存在」的证据
腾讯网关对 `poe.game.qq.com/api/*` **任何**路径都 302 到 `poe.qq.com/503.shtml`（维护页），包括
`/api/account/view-profile/`、`/api/this/route/does/not/exist`。
→ **302 是网关兜底，不能区分「路由存在但要登录」与「路由不存在」。**
（本文档第二版曾据 302 推断「路由存在、只差鉴权」——该推论**不成立**，已修正。）

### 5.2 裸 curl 不行，Node fetch 才行
同一 URL、同一 UA：

```
Node fetch : GET /api/trade2/data/items -> 200 | 284419b
curl       : GET /api/trade2/data/items -> 302 -> poe.qq.com/503.shtml
```

→ 腾讯网关按 **TLS/HTTP 指纹**分流。**本项目的网络访问必须用 Node fetch。**

## 六、官方词缀数据的形态（影响词典设计）

官方 `stats` 的 `text` 是**词缀模板**（数值用 `#` 占位）：`"+#% 攻击速度"`；
而角色 API 返回的是**填充了数值的实例**：`"攻击速度提高 16%"`。

→ 两者措辞风格不同，**不能文本互替**（三个角色 225 条原文词缀在官方 stats 里只命中 2~4 条）。
→ 我们的转换器继续用现有词典（实例文本 ↔ 英文原文），**不要用官方 stats 直接替换词典的 cn 侧**。
→ 官方 stats 的用途是：**按 id 校验覆盖度**（版本更新时能立刻发现新词缀）与**将来做模板级对照**。

## 七、还缺什么

| 需要 | 为什么 | 说明 |
|---|---|---|
| **国服 POESESSID** | `trade2/search` 与 `trade2/fetch` 需要会话 | 数据端点（items/stats/static/leagues）**不需要**，所以「物品目录 / 词缀表 / 联赛」这条线现在就能用；只有「搜在售物品」要 cookie |
| 国际服代理（`POB_PROXY`）或本机执行 | 本环境出口 IP 被 Cloudflare 403（`/api/trade2/data/*` 全部 403 + 5664 字节挑战页）| 上游已有 `POB_PROXY` 机制 |

## 八、对我们的意义

### 8.1 市场补上「稀有装备候选」这个缺口
我们现在的换装建议只能换 unique（430 个），因为 poe2db 没有稀有词缀目录、poe.ninja PoE2 没有 trade API。
→ **国服 `/api/trade2/data/*` 是现成、匿名、可用的权威来源**（基底 2218 + 词缀 7642 + 静态 198KB）。

### 8.2 落地的两条路径

```
路径 A（先做，零鉴权）：用 /api/trade2/data/items + stats
  -> 「国服在售基底与词缀的权威清单」-> 候选池的**基底/词缀维度**权威化
  -> 我们的 stat id 已经 100% 命中官方 -> 可做**逐 id 的覆盖度闸门**

路径 B（要 cookie）：/api/trade2/search + fetch
  -> 真实在售的稀有装备（含实际词缀组合）-> 稀有候选池
  -> 返回的是 GGG 原版物品文本 -> 直接喂 Item(raw) -> 复用已验证的
     calcFunc({repSlotName, repItem}) 测量（8.3ms/次）
```

### 8.3 PoB2 引擎自带的市场功能（换 host 即可）
`TradeQuery` + `TradeSiteStats_CN.lua` 都在引擎里，host 切换后 PoB2 自己的
「物品规划器 / 买相似物品」就能查国服 —— 这与国际服**同形态**。

## 九、边界（红线）

- 只用**公开的官方接口**，**不绕 Cloudflare 挑战**（上游 R-4 红线：`COMPLIANCE-PoE2CN.md` / `RESEARCH.md:98`）
- 角色侧**完全免凭证**；**只有交易侧需要 cookie** —— cookie 仅用于本机调用，**不落库、不进仓库**
- 市场数据只做**候选来源**，**不参与任何数值计算**（数值一律由 PoB2 算）
- 网络访问用 Node fetch（TLS 指纹），不用裸 curl
- **1 代与 2 代数据严格隔离**：只用 `/api/trade2/`（realm=poe2），
  绝不把 `/api/trade/`（PoE1）的数据混进 PoE2 流程