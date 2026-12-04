# 市场（交易行）数据源 —— 国服 PoE2

> 全部结论均为**实测**（Node fetch / Python urllib / DNS / 前端 bundle 反推 / 对照组实验）。
> 文档不引用任何第三方实现；仅在设计与判据上保持与「GGG 官方 API 规范」一致，
> 以便 GGG 变更接口时能快速定位差异。

## 零、结论摘要

★ **国服 PoE2 的 GGG 官方交易行 API = `https://poe.game.qq.com/api/trade2/*`（realm=`poe2`）**，
  与国际服**同一套 API 规范**（路径、请求体、鉴权方式完全一致）。
  **数据端点匿名可用**；只有 `search` / `fetch` 需要 OAuth Bearer token。

| 端点 | 实测 | 鉴权 |
|---|---|---|
| `/api/trade2/data/leagues` | 200 / 302B | 匿名 |
| `/api/trade2/data/items` | 200 / 284KB | 匿名 |
| `/api/trade2/data/stats` | 200 / 990KB | 匿名 |
| `/api/trade2/data/static` | 200 / 198KB | 匿名 |
| `/api/trade2/search/poe2/<联赛>` | 401 Unauthorized | **OAuth Bearer** |
| `/api/trade2/fetch/<ids>` | 未测 | **OAuth Bearer** |

## 一、★ 1 代 / 2 代隔离（最容易踩的坑）

腾讯把**两代 API 并存在同一域名**下，路径只差一个 `2`：

```
poe.game.qq.com/api/trade/data/*     -> 200  ★★ 【PoE1】数据
poe.game.qq.com/api/trade2/data/*    -> 200  ★★ 【PoE2】数据
```

**判别依据（实测，不靠猜）**：

```
/api/trade/data/items  的类目含：夺宝奇兵 / 先祖密藏 / 禁域 / 灵能护卫 / 异界回忆 /
                        酊剂 / 灵柩 / 魔偶 / 移植物 / 雾隐 / 海图 / 脏器
                        = 全是 1 代物品，且【没有 Charm（护符）类目】

/api/trade2/data/items 的类目：accessory(154) armour(1673) currency(63) flask(48)
                             gem(723) jewel(24) map(45) weapon(488) sanctum(12)
                             wombgift(5) microtransaction(1)
                             = 与国服 PoE2 角色数据的类目一致
```

★ 更硬的判据：**`/api/trade2/data/leagues` 返回 `realm:"poe2"` 且联赛 id 是中文**
  （「周年庆巅峰挑战」「奥杜尔秘符」「永久」……）—— 与国服角色数据的 league 一致。

★ 另一个坑：**不能用「302」当「路由存在」的证据**。腾讯网关对 `poe.game.qq.com/api/*`
  **任何**路径（含明显不存在的）都 302 到 `poe.qq.com/503.shtml` 维护页。

★ 网络客户端：Python urllib 与 Node fetch 直连正常（200）；
  `curl` / PowerShell `Invoke-WebRequest` 会被网关按请求特征分流到 302 维护页。

## 二、鉴权：search/fetch 用 OAuth Bearer，不是 cookie

```
无鉴权            -> 401 {"error":{"code":8,"message":"Unauthorized"}}
假 Bearer token  -> 401 {"error":"invalid_token","error_description":"The access token provided is invalid or has expired"}
假 POESESSID     -> 401 {"error":{"code":8,"message":"Unauthorized"}}   ← cookie 完全不起作用
```

→ **手抄 POESESSID 无效**。GGG 的 OAuth 服务在国服是存在的
  （`/oauth/authorize` 与 `/oauth/token` 返回标准 OAuth 错误 `invalid_client`，不是 404），
  只是 `client_id=pob` 未在国服注册。

## 三、已建成的能力（A：零鉴权部分）

```
poe2-kit/market_cn.py            官方 trade2 数据抓取 + 落盘（data/market_cn/*.json）
                                 leagues/items/stats/static 四个端点，匿名可用
                                 禁止跟随重定向 + 强制校验「能解析成 JSON」
                                 （网关会把部分请求分流到 HTML 维护页，不能当数据存）
poe2-kit/verify_market.py        G9 闸门（见下）
poe2-kit/clean_dict_pollution.py 词典污染扫描（双判据才剔除）
poe2-kit/verify_all.py           加入 G9「市场权威」
```

### G9 检查项

| 标签 | 内容 | 性质 |
|---|---|---|
| **M0** | 官方 leagues 里出现 `realm != poe2` -> 说明抓到 1 代数据，立刻停 | **硬闸门** |
| M1 | 基底中文名 vs 官方 items | 报告型 |
| M2 | 基底英文名 vs PoB2 `itemBases` | 报告型 |
| **M3** | 我们的 stat id 必须 100% 命中官方 stats | **硬闸门** |
| M4 | 官方有而我们没有的 stat id（提示新词缀） | 提示 |
| M5 | 官方联赛列表 | 记录 |
| M6 | 官方基底类被我们词典覆盖的比例（词典新鲜度） | 指标 |

### 实测结果（三角色 × 九道闸门全绿）

```
[M0] 官方联赛 realm: poe2
[M3] 我们的 stat id 命中官方: 7600/7600 = 100.0%
[M4] 官方有而我们没有的 stat id: 42 条（全是 fractured/crafted 的「配置 XXX」类实例）
[M1] 基底中文名在官方 items 里: 1410/1784 = 79.0%（374 条待对照）
[M2] 基底英文名在 PoB2 itemBases 里: 1749/1784 = 98.0%
[M6] 官方基底类被我们词典覆盖: 1394/2449
```

## 四、★ 那 374 条「不在官方」的定性（已排除多种误判）

```
官方 items 里的「土罐遗物 / 挂毯遗物」  -> sanctum 类目 = PoE2 禁域遗物（真实）
官方 items 里的「能量辐照石板」        -> map 类目     = PoE2 地图（真实）
官方 items 里的「猎头者外衣」          -> armour 类目  = PoE2 基底（引擎未收录）
我们词典里的「深渊胸甲 -> Abyssal Cuirass」 -> 官方没有，但 PoB2 认识（339/374 条如此）
```

→ **「官方 items 有」不等于「是 1 代」**（GGG 的 PoE2 端点本身含跨类目物品）；
→ **那 374 条更可能是【国服官方中文译名与我们词典的译名不同】**，而不是 1 代污染。

★ 定性方法（需要 OAuth token）：国服 `trade2/search` + `fetch` 返回的 item 文本里
  **带国服中文基底名**，可与 PoB2 的英文基底名自动配对 -> 得到 EN<->CN 对照表。

★ 为什么不能一刀切剔除：剔错了会让真实装备退化成 rare（丢固有词缀），
  那比留着待对照条目更糟 —— 所以 `clean_dict_pollution.py` 只在
  **官方与引擎双判污染**时才剔除（当前仅 1 条），其余全部保留并报告。

## 五、B（真实在售物品）的鉴权方案

### 5.1 最佳方案：PoB2 自带的 OAuth 登录

PoB2 引擎的交易请求本来就用 OAuth Bearer：

```
Classes/TradeQueryRequests.lua:70-71   header .. "\nAuthorization: Bearer " .. main.api.authToken
Classes/TradeQueryRequests.lua:523      header = "Authorization: Bearer " .. (main.api.authToken or "")
Classes/TradeQueryRequests.lua:23       self.hostName = "https://poe.game.qq.com/"   <- host 已指向国服
```

用户点 PoB2 的「Login」-> 浏览器授权 -> 拿到 token -> 之后交易查询全部免手抄。
**唯一障碍**：国服未注册 `client_id=pob`（OAuth 返回 `invalid_client`）。
需要国服可用的 client_id（GGG 侧注册），或改走下面的方案。

### 5.2 通用方案：让【用户已登录的页面】去查

浏览器里的国服交易行页面自带会话；由页面上下文发请求（同源、cookie 自动带上），
把 JSON 结果回传给工具。优点：

- 工具**完全不接触任何凭证**（cookie/token 不落库、不进仓库）
- 每个用户零配置（用自己的浏览器会话）
- 天然规避了 client_id / OAuth 注册问题

代价：需要一个本地桥（扩展 / userscript / bookmarklet / 本地 HTTP helper），
以及用户在浏览器里保持登录态。

### 5.3 产品设计上的关键简化：市场数据与角色无关

市场快照（基底 / 词缀 / 在售物品 / 价格）**与具体角色无关**，所以：

```
维护者用一次有鉴权的环境跑全量抓取 -> 落盘快照 -> 入库 -> 所有用户离线可用
「实时价格 / 新上架」作为可选增强，需要用户自己提供会话
```

→ **不是每个用户都要配 cookie**：绝大多数用户用维护者抓好的快照即可。

## 六、边界（红线）

- 只用**公开的官方接口**，**不绕 Cloudflare 挑战**
- 角色侧**完全免凭证**；交易侧凭证仅本机使用，**不落库、不进仓库**
- 市场数据只做**候选来源**与**词典校验**，**不参与任何数值计算**（数值一律由 PoB2 算）
- **1 代与 2 代严格隔离**：只用 `/api/trade2/`（realm=poe2），
  绝不把 `/api/trade/`（1 代）的数据混进 PoE2 流程（M0 闸门负责兜底）
- 网络访问用 Python urllib 或 Node fetch（网关按请求特征分流），不用裸 curl