# 市场（交易行）数据源 —— 国服 PoE2

> 全部结论均为**实测**（Node fetch / Python urllib / DNS / 重定向链 / 对照组实验）。
> 文档不引用任何第三方实现；设计只与「GGG 官方 API 规范」对齐，
> 以便 GGG 变更接口时能快速定位差异。

## 国服 search/fetch 的四个真坑（2026-12-05 实测打通）

★ 之前 search 一直 `total=0`，**不是会话问题、也不是限流**（会话有效：query 被接受、返回 200）。
★ 真实原因有四个，全部是**我们自己抄来的错误假设**（抄自 PoB2 的 TradeQueryGenerator，PoB2 内部用没问题，但 GGG 的 HTTP 接口不吃）：

| # | 坑 | 错误做法 | 正确做法 | 症状 |
|---|---|---|---|---|
| 1 | **category 粒度** | 用 PoB2 的细粒度基底类（`Body Armour` / `Ring` / `Flask: Life`） | 用 **GGG 的粗类目**（`armour` / `weapon` / `accessory` / `jewel` / `gem` / `flask` …） | `400 {"error":{"code":2,"message":"Unknown category"}}` |
| 2 | **status 取值** | `"online"` | **`"any"`** | 200 但**静默返回 0 条**（最阴的一个：不报错） |
| 3 | **多一个 `sort` 键** | query 里带 `"sort":{"price":"asc"}` | **不能带** | `400 "Unknown or invalid top-level filter: sort"` |
| 4 | **result 的形态** | 当成 `[{"id":…,"listing":…}]` 对象数组 | **是 id 的字符串列表** `[ "aaa39a49…", … ]` | 取 `x["id"]` 直接 TypeError |

★ 正确形态（实测 `total=10000` / 100 个 id）：

```json
{
  "query": {
    "filters": {
      "type_filters": { "filters": { "category": {"option": "armour"},
                                      "rarity":   {"option": "RARE"} } },
      "misc_filters": { "disabled": false, "filters": { "mirrored": false } }
    },
    "status": { "option": "any" },
    "stats": [ { "type": "weight", "value": {"min": 1}, "filters": [] },
               { "type": "and", "filters": [] },
               { "type": "not", "filters": [] } ]
  }
}
```

★ fetch 形态（物品正文）：

```
GET  https://poe.game.qq.com/api/trade2/fetch/<id1,id2,…>?query=<query_id>
```

★ 返回的 item 结构**与我们的 char_data 同源**（explicitMods / properties / socketedItems / requirements / grantedSkills），
★ 且带 `extended.hashes`（GGG 的 stat id + 层级）→ **国服在售物品可以直接喂进我们的转换层**。
★ 另有 `realm: "poe2"` → 1代/2代隔离的判据照旧可用。

★ 推论：**GGG 的交易搜索只支持「类目 + 词缀」，不支持按基底类搜**（官方交易站也是这样）。
  → 我们要做「按槽位搜在售」时，**用词缀（stat id）过滤**，不是用基底类。

## 零、结论摘要

★ **国服 PoE2 的 GGG 官方交易行 API = `https://poe.game.qq.com/api/trade2/*`（realm=`poe2`）**，
  与国际服**同一套 API 规范**（路径、请求体、鉴权方式一致）。

| 端点 | 实测 | 鉴权 |
|---|---|---|
| `/api/trade2/data/leagues` | 200 / 302B | **匿名** |
| `/api/trade2/data/items` | 200 / 284KB | **匿名** |
| `/api/trade2/data/stats` | 200 / 990KB | **匿名** |
| `/api/trade2/data/static` | 200 / 198KB | **匿名** |
| `/api/trade2/search/poe2/<联赛>` | 401 Unauthorized | **需登录会话** |
| `/api/trade2/fetch/<ids>` | 未测 | **需登录会话** |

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

## 二、★ 鉴权：国服用【QQ 互联 OAuth】签发的 POESESSID

实测链路（跟重定向链得到的）：

```
未登录访问 /trade2/search/poe2/<联赛>
  -> 302 -> /login?redir=<原路径>
  -> set-cookie: POESESSID=<32位十六进制>            （匿名会话也会发，但无效）
  -> /login 页面提供：
     https://graph.qq.com/oauth2.0/authorize?client_id=102433299&redirect_uri=https://poe.game.qq.com/...

鉴权矩阵（实测）：
  无 cookie            -> 401 {"error":{"code":8,"message":"Unauthorized"}}
  匿名 POESESSID       -> 401 code 8 Unauthorized      （匿名会话 cookie 无效）
  假 POESESSID         -> 401 code 8 Unauthorized
  假 Bearer token      -> 401 {"error":"invalid_token", ...}   （有 Authorization 头就走 OAuth 解析）
  真实登录后的 POESESSID -> 200（由用户已登录的页面代跑验证）
```

→ **国服登录 = QQ 互联 OAuth**（`graph.qq.com`，client_id=102433299），
  **不是** GGG 自己的 OAuth（`/oauth/authorize` 在国服返回 `invalid_client`，
  因为 `client_id=pob` 未在国服注册）。

→ **游戏内打开交易行免重登**：客户端自身持有有效会话（游戏本身也是 QQ 登录，同一套 POESESSID）。

## 三、已建成的能力（A：零鉴权部分）

```
poe2-kit/market_cn.py            官方 trade2 数据抓取 + 落盘（data/market_cn/*.json）
                                 leagues/items/stats/static 四端点，匿名可用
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

## 三·补、★ 基底字典的权威来源：**官方 CN items 清单就是答案**

★ **重要结论：基底的中英对照不需要靠市场搜索** —— 国服 GGG 官方
  `/api/trade2/data/items` 给出的**基底清单（PoE2 权威）** 加上我们的英文侧，
  就能把「国服真实存在哪些基底」这件事定死：

```
官方 items（去重后）: 2218 个名字，其中【基底类】1431 个
我们的基底词典        : 1783 条（PoB2 英文 + 本地化中文）
  ├─ 命中官方        : 1410 条  ★ 与国服官方 100% 一致
  ├─ 官方清单外      :  373 条  ★ 疑似 1 代 / 未实装（官方含「深渊」0 条、含「短匕/爪/板甲」0 条）
  └─ 双判污染        :    1 条  ★ 已剔除（官方无 + 引擎无）

[M6] 官方基底类被我们词典覆盖: 1394/1431 = 97.4%
[M7] GGG 有、我们词典没有的官方基底: 37 条（PoB2 引擎未收录 -> 边界，不是我们的缺口）
```

★ **为什么不把那 373 条删掉**：

- 删了，若某国服角色真穿了它 -> **静默丢装备**（最坏：不可发现）
- 保留 -> 若真出现 -> 转换器会**显式报未翻译**（可发现、可修）

★ 所以采用**保留 + 标记**：清单落在 `data/base_not_in_official.json`，
  G9 的 M1 报告它们，M6/M7 给出覆盖率与边界。**显式报错 > 静默错误。**

★ 顺带查清：**PoB2 自己的 `Data/Bases/*.lua` 里也混着 1 代基底**
  （`Abyssal Cuirass` / `Amphora Relic` / `Irradiated Tablet` 等 —— 官方国服 PoE2 清单里都没有）。
  这解释了为什么「PoB2 认识」不能单独当作「国服存在」的证据。

## 三·补·三、★ 国服 search 的实测结论（会话有效，但返回 0）

```
POST /api/trade2/search/poe2/<联赛>
  -> HTTP 200  {"id":"H4sIA...","complexity":60,"result":[],"total":0}
```

★ 已确证的部分：

| 事项 | 结论 |
|---|---|
| 会话 | 有效（无会话是 401 code 8；有会话是 200） |
| 联赛名 | **必须用中文**（`永久` / `周年庆巅峰挑战` / `奥杜尔秘符`）；英文 `Standard` -> 400 `Invalid query` |
| 中文编码 | **必须 `ensure_ascii=False`**（`\u62a4\u7532` 会被拒） |
| `type_filters.filters` | 必须是**对象** `{"category":{...},"rarity":{...}}`，写成数组 -> 400 `Invalid filter group` |
| `status` | 只能用 GGG 认可的值（`online` / `onlineleague`）；`any` -> 400 `Invalid filter group` |
| `misc_filters` | 可接受（加了仍是 200） |
| category 取值 | 未知（PoB2 用的 `Body Armour`/`Ring` 等细粒度值与中文大類 `护甲` 都被拒） |

★ 未解决：**所有组合都 `total=0`**（3 联赛 x {online, onlineleague} x {无筛选, 稀有度筛选}）。
  可能原因：(a) 该账号在交易行没有可查物品；(b) PoE2 的交易搜索实际走另一个 host；
  (c) 需要 POESESSID 之外的额外认证态。

★ **最省事的定位办法**（一次抓包即可）：在用户自己的浏览器里打开交易行页面，
  F12 -> Network -> 点一次搜索 -> 复制那条 search 请求的 **URL + Request Headers + Request Payload**
  （cookie 可以打码）—— 对比我们发的，就能看出差在哪（host / 额外头 / query 结构）。
## 三·补·二、★ 浏览器代跑的两个硬性前提（实测踩出来的）

**(1) Chrome Private Network Access（PNA）**
https 页面 -> `http://127.0.0.1` 会被**预检之前**拦掉（桥一个请求都收不到，
`/next` 0 次、`OPTIONS` 0 次）。桥必须返回：

```
Access-Control-Allow-Private-Network: true
Access-Control-Allow-Origin: *
Access-Control-Allow-Methods: GET, POST, OPTIONS
```

**(2) DevTools 粘贴保护**
Chrome 控制台首次粘贴要**手打「允许粘贴」**（allow pasting）。
不想用它就改用**书签法**：把 `javascript:` 链接**拖到书签栏**（拖动不受粘贴保护）。

**(3) 限流**
GGG 对 search 有严格限流：实测 429 返回 `{"code":3,"message":"Rate limit exceeded; 请等待 42 秒之后再试"}`。
→ 保守策略：**每 15 秒一次**（桥的 `--min-interval` 默认 60 秒做硬闸门，脚本里再隔 15 秒）。
→ **宁可慢，不碰风控。**

**(4) 鉴权**
国服 search/fetch 需要**登录后的 POESESSID**（QQ 互联 OAuth 签发，`graph.qq.com`，client_id=102433299）。
匿名 cookie 无效（401 code 8）；假 Bearer 会返回 `invalid_token`。
→ 凭证只存在于用户浏览器（页面上下文 `credentials:'include'`），**工具零凭证**。
## 四、★ 那 374 条「不在官方」的定性（已排除多种误判）

```
官方 items 里的「土罐遗物 / 挂毯遗物」  -> sanctum 类目 = PoE2 禁域遗物（真实）
官方 items 里的「能量辐照石板」        -> map 类目     = PoE2 地图（真实）
官方 items 里的「猎头者外衣」          -> armour 类目  = PoE2 基底（引擎未收录）
我们词典里的「深渊胸甲 -> Abyssal Cuirass」 -> 官方没有，但 PoB2 认识（339/374 如此）
```

→ **「官方 items 有」不等于「是 1 代」**（GGG 的 PoE2 端点本身含跨类目物品）；
→ **那 374 条更可能是【国服官方中文译名与我们词典的译名不同】**，而不是 1 代污染。

★ 定性方法（已实现）：用市场在售物品搭桥 ->
  1) 市场 fetch 的 item 文本里含**国服中文基底名**
  2) `unique_cn_en.json` 给出【unique 中文名 -> 英文名】
  3) PoB2 的 uniqueDB 给出【unique 英文名 -> 其基底英文名】
  4) 于是【中文基底名 <-> 英文基底名】对齐（与词缀 stat id 对照同一手法）

★ 为什么不能一刀切剔除：剔错了会让真实装备退化成 rare（丢固有词缀），
  那比留着待对照条目更糟 —— 所以 `clean_dict_pollution.py` 只在
  **官方与引擎双判污染**时才剔除（当前仅 1 条），其余全部保留并报告。

## 五、B（真实在售物品）：让【用户已登录的页面】去查（已实现）

### 5.1 设计

```
poe2-kit/trade_bridge.py     本地桥（127.0.0.1）
                             GET  /next         取下一个待查 query（书签脚本轮询）
                             POST /enqueue      工具派活
                             POST /collect      书签脚本回传结果（落盘）
                             GET  /bookmarklet  取书签脚本源码
                             GET  /status       状态
poe2-kit/market_align.py     驱动：--prepare 派活 / --build 解析回传 -> 基底对照表
```

★ **凭证红线**：cookie 只在用户浏览器里，**从不经过本工具**；工具零凭证、零存储。

### 5.2 使用流程

```
1) python poe2-kit/trade_bridge.py            # 起本地桥
2) 浏览器打开 http://127.0.0.1:8731/bookmarklet，复制脚本，存成书签
3) 浏览器打开国服交易行并【QQ 登录】
4) python poe2-kit/market_align.py --prepare  # 工具派 query
5) 在交易行页面点那个书签（一次查一个），结果自动回传落盘
6) python poe2-kit/market_align.py --build     # 生成基底对照表
```

### 5.3 为什么不是「每个用户都要配 cookie」

- **普通用户**：用维护者抓好的**市场快照**即可（市场数据与角色无关）
- **要实时价格/新上架**：才需要自己点一次书签（一次性，零配置，无凭证外流）
- **要接进 PoB2 原生市场功能**（物品规划器 / 买相似物品）：
  引擎的 `TradeQueryRequests.lua` 已指向国服 host，但鉴权头用的是 GGG OAuth 的
  `Authorization: Bearer main.api.authToken`；国服要换成 POESESSID cookie 方式
  （需用户提供一次会话，配到本机环境变量）

## 六、边界（红线）

- 只用**公开的官方接口**，**不绕 Cloudflare 挑战**
- 角色侧**完全免凭证**；交易侧凭证仅存在于用户浏览器，**不落库、不进仓库**
- 市场数据只做**候选来源**与**词典校验**，**不参与任何数值计算**（数值一律由 PoB2 算）
- **1 代与 2 代严格隔离**：只用 `/api/trade2/`（realm=poe2），
  绝不把 `/api/trade/`（1 代）的数据混进 PoE2 流程（M0 闸门负责兜底）
- 网络访问用 Python urllib 或 Node fetch（网关按请求特征分流），不用裸 curl
## 八、市场模块的现状与边界（工程视角）

```
| 能力 | 状态 | 依赖 | 用途 |
|---|---|---|---|
| 官方**数据**端点（items/stats/static/leagues） | ✅ 已进生产 | 匿名 | G9 闸门的判据；词典权威化 |
| 基底污染扫描与标记 | ✅ 已进生产 | 官方 items + PoB2 itemBases | 373 条「官方清单外」标记保留；1 条双判污染已剔 |
| 市场权威边界披露 | ✅ 已进报告 | G9 的 M1/M6/M7 | 玩家能看到「GGG 有、PoB2 没有」 |
| **在售物品**（稀有候选 + 价格） | ⚠️ 阻塞 | 需登录会话 | search 返回 total=0 |
| PoB2 原生市场功能（物品规划器/买相似） | ⚠️ 待 host 适配 | 引擎的 TradeQuery 需国服 client_id | PoB2 自带的市场 UI |
```

★ **在售物品这条线的确切状态**：会话有效（200）、query 结构被接受（联赛必须中文、中文不能转义、
  `type_filters.filters` 必须是对象、`status` 只能用 GGG 认可的值），但**所有组合都返回 total=0**。

★ **解除阻塞的最短路径**：在用户自己的浏览器里打开国服交易行 → F12 → Network → 点一次搜索 →
  复制那条 search 请求的 **URL + Request Headers + Request Payload**（cookie 可打码）。
  与我们发的请求一对比，就能看出差在哪（host？额外头？query 结构？账号权限？）。

★ **即使解除阻塞，市场也只是「候选来源」**：

- 数值仍然一律由 PoB2 算（8.3ms/次的换装测量 + 贪心帕累托）
- 市场不参与任何计算、不改任何结论
- 普通用户用维护者抓好的快照即可（市场数据与角色无关），不需要各自配 cookie
## 五、国服市场的三个硬约束（实测，别再踩）

```
① 国服 API 的 item **没有 text / json 字段**（国际服有）
   -> 我们自己构造 GGG 原版文本（cn_text.affix_to_en + 属性映射 + unique 映射）
② **listing 不返回 id** -> 拼不出直达购买链接
   -> 只给「卖家 + 仓库 + 物品名 + 价格」供定位（国服官网页面格式待抓包确认）
③ **properties 里没有 Quality** -> 「自动补满 +20% 品质」做不了
   -> 如实标注；不假装能做
```

## 六、珠宝：为什么必须走 char_data 路径

```
PoB2 的 unique 库（447 条）**全是装备/武器/首饰，没有一颗珠宝**
  -> 珠宝不能走「文本 -> Item -> 装」（PoB2 认不出 base，IsItemValidForSlot 崩）
  -> 只能走 char_data 导入路径（和角色自己戴的珠宝一样）
```

★ 这带来一个**重要收益**：

```
角色珠宝变体候选池里的词缀是**范围值**（Heart of the Well: (40-60)% increased Armour）
  -> Δ 数值不权威
市场在售物品的词缀是**那个玩家的实际值**（确定值）
  -> 用市场在售的珠宝做换装，Δ 才可信
```

★ 实测（poe2-cn-wegame，2026-12-06）：

```
在售 8 件珠宝 -> 映射不全跳过 0 件 -> 角色有同款插槽 6 件 -> 全部实测完成
PoB2 内部确认换装生效：Jewel 2491 的词缀从基线的 "+3 to Level of all Frost Wall Skills"
  变成市场那颗的 "++1 to Level of all Shockwave Totem Skills"
ΔDPS = 0（真实结论：这两颗的词缀对当前连接的主输出技能都没用）
```

## 七、市场物品 -> GGG 原版文本：三个映射来源（都有依据）

| 要还原的 | 映射来源 | 依据 |
|---|---|---|
| 基底名 | `data/base_cn_en_full.json` | PoB2 按基底名匹配，缺了会被静默丢弃 |
| unique 名 | `data/unique_cn_en.json`（461 条） | PoB2 靠名字识别 unique |
| 属性名 | 转换层的 `PROPERTY_MAP`（复用，不另建表） | PoB2 ImportTab.lua:1435-1447 精确匹配 |
| 属性值（radius） | Small/Variable（只映射实测到的） | PoB2 Data.lua:668-684 的 label 集合 |
| 词缀行 | `explicitMods[].hash` -> stat id -> 英文 | GGG stat id，PoB2 能解析 |

★ 查不到映射 -> **保留中文并标记** -> 调用方跳过该物品（不静默用错值）。
## 八、购买链接：实测结论（做不了，别再试）

```
① 国服 listing **不返回 id** -> GGG 的物品直达链接
   https://poe.game.qq.com/trade/exchange/poe2/<联赛>/<仓库>/<listing_id>
   缺 id -> 拼不出来
② 市场 API **不支持按卖家/仓库过滤**
   试了 query.account / query.stash -> 400
   "Unknown or invalid top-level filter: account"
③ 官网是 SPA（HTML 只有 3.4KB 的壳，bundle 动态加载）
   -> 静态抓取拿不到物品级 URL 模板；要确认得逆向国服前端 bundle（成本高、结果不确定）
```

★ **替代方案（已在用）**：报告给「卖家 + 仓库名 + 物品名 + 价格 + 上架时间」，
  玩家按这些能在官网搜到对应的那件。

## 九、按缺口找装备（上游 README 承诺的那件事）

```
缺口来自 **PoB2 实测**（fact_card.json 的 gaps），不是估计：
  resists.X.gap > 0 -> 该抗性没到上限 -> 搜「+该抗性」
  overCap.X > 0    -> 该抗性超上限（浪费）-> 搜「-该抗性」
★ 流程：缺口 -> 中文词缀名 -> GGG stat id（market_cn/stats.json 反查）
  -> 市场搜索 -> char_data 换装 -> PoB2 重算 -> ΔDPS / ΔEHP + 价格（崇高币）
  -> 按「每崇高币的收益」排序
★ 抗性类缺口的价值在**生存**（ΔEHP）不在 DPS -> 扫描行里加了 ehp/armour/es
```

★ 实测（poe2-cn-wegame，2026-12-06）：

```
缺口计划 4 条：冰霜抗性差 27 / 闪电抗性差 7 / 混沌抗性差 35 / 火焰抗性超 38
单计划端到端 10.4 秒（在售 -> 候选 -> 实测 -> 崇高币折算 -> 卖家）
★ 市场 API 单次搜索 30~62 秒，**且桥有 MIN_INTERVAL=60 的限流保护**（trade_bridge.py:46）
  -> 两个 search 之间强制等 60 秒 => 4 个缺口计划全跑约 **5~8 分钟**（不是卡住，是国服限流）
```
## 十、市场的正确用法：价格是过滤维度，卖家不是

### 深链：形态未验证 -> 报告只给「入口 + 搜索词」

```
★ 国服官网交易入口实测 = https://poe.game.qq.com/trade（官网首页就是这个链接）
★ 深链形态 /trade/search/poe2/<联赛>/<query_id> **实测会落到 1 代页面**（前端 fallback）
  -> 报告里不再给未验证的深链，改给：
     [交易页](https://poe.game.qq.com/trade) + 搜索词
       · 装备类 -> 搜物品名
       · 缺口类 -> 搜**属性名**（如「冰霜抗性」）-> 那一页就是按该词缀筛好的在售列表
★ 配合卖家 + 仓库名 -> 玩家能精确找到那一件
★ 桥已加 /page 端点（带会话取官网页面）-> 下次桥重启后可自探前端路由，确认深链形态
```


### 联赛：必须用角色当前赛季（不是「永久」区）

```
★ 国服市场 API 的 league 用**中文 id**（「周年庆巅峰挑战」/「奥杜尔秘符」/「永久」...）
★ 国服角色 API 的 character.league 是**数字 id**（1152921504606849089）-> 不是市场用的 id
★ 中文联赛名在**装备原始数据**里（GetEquipments.json 每件装备都带 league 字段）
  -> 转换层已把它写进 char_data 的 character.leagueName
★ ★★ 「永久」区是**无赛季区**，玩家当前赛季**买不到**那里的东西
   实测同一件装备：永久区 1 regal vs 当前赛季区 1 exalted（差 20 倍）
   -> 搜错区给出的价格与链接都是错的
```


### 上游怎么做的（读了上游代码，2026-12-06）

```
上游 pob4agents：trade_client/client.py:319 seller_url()
  ★ 形态：<host>/trade/search/<league>/<query_id>
  ★ query_id = **gzip + urlsafe-base64**(query JSON)  ← 本地算，不发请求
  ★ 按卖家收窄：filters.trade_filters.filters.account = {"input": account}
  ★ 上游注释原文：
    One seller rarely has two matching items, so this link lands on the item itself.
  ★ 也就是说：**上游也不是要 listing 直达**，而是「按卖家+词缀收窄的搜索页」
    -> 那一页里就是那件装备。
```

★ 我们照此实现（market_probe.search_url / seller_query / query_id_of）。
★ 每个市场结果给**两个链接**：收窄到该卖家的（主）+ 整个类目的（兜底）。
★ 顺带修正了此前的错误实现（之前用了 `?q=<裸 base64>`，形态与上游不一致）。


```
★ 国服 search **不支持按价格过滤/排序**（实测）：
   sort.price            -> 400 "Unknown or invalid top-level filter: sort"
   filters.price.min     -> 请求挂起（无响应）
  -> 价格筛选只能在**客户端**做：先 fetch 回 listing.price，再本地筛 + 排

★ 由此推出一条工程约束：**fetch 的批次越多，价格筛选的覆盖面越大**
   （GGG 的 fetch 一次上限 10 个 id -> 我们的 fetch_items 已改成分批，
     --limit 20 = 拉 2 批 -> 可按价格筛 20 件而不是 10 件）

★ 卖家/仓库**不是过滤维度**：按卖家过滤既没用（API 也不支持）也没意义
   ——「词条对得上 + 价格合适」才是玩家要的，管他谁卖的。
  报告里保留卖家/仓库**只作展示**（玩家要知道跟谁买），不参与筛选与排序。

★ 排序口径：
   主排序 = ΔDPS / 崇高币（不给 EHP/DPS 的合成加权 —— 那是人为权重，不是事实）
   生存向另给一列 ΔEHP / 崇高币 -> 玩家自己判断

★ 市场是**快照**：物品随时可能被别人买走，价格与库存随时变。
  报告必须带抓取时间戳，并写明「下单前请自己再确认」。
## 十一、这一轮的三次纠错（都是实测暴露的）

```
① 联赛：之前一直搜「永久」区 —— 那是**无赛季区**，玩家当前赛季买不到
   实测同一类装备：永久区 1 regal vs 当前赛季区 1 exalted（差 20 倍）
   -> 市场的 league 用**中文 id**；国服角色 API 的 character.league 是**数字 id**（不是同一个）
   -> 中文联赛名在**装备原始数据**里（GetEquipments.json 每件都带 league）

② 深链形态：/trade/search/poe2/<联赛>/<query_id> 在国服会**落到 1 代页面**（前端 fallback）
   -> 报告不给未验证的深链，改给「[交易页](https://poe.game.qq.com/trade) + 搜索词」
   -> 搜索词用**缺口属性名**（如「冰霜抗性」）-> 那一页就是按该词缀筛好的在售列表

③ 换装不生效 -> dDelta 恒为 0：
   ★ 按**同名**找永远找不到（市场装备是「另一件同类型的」，名字当然不同）
   ★ 角色 char_data 的槽位标识是 **inventoryId**（Gloves/Ring/Helm/BodyArmour/...），
     不是 slot 字段（那是 PoB2 侧的）
   -> 按 **PoB2 基底类型 -> 国服 inventoryId** 映射后按槽位换（实测 5/5 命中）
   -> 基线也必须取**同一组**（基线是全量扫描 40 行，变体只扫主输出组 2 行）
```

★ 这三条都不是「猜错」，是**没先确认接口的真实语义**就动手。
---

### 权威深链与 query 形态（2026-12-07 实测）

```
★ 形态（PoB2 TradeQuery.lua:1398 / CompareBuySimilar.lua）：
  https://poe.game.qq.com/trade2/search/<league>/<B64GzipEncode(query)>
  ★ 不是 /trade/search/poe2/...?q=（★ 之前猜错的地方就在这里）

★ query 结构（PoB2 TradeQueryGenerator.lua:971-996）：
  { filters: { type_filters: {filters:{category,rarity}},
              misc_filters: {disabled:false, filters:{mirrored:false}},
              trade_filters: {filters:{account:{input:<卖家>}}} },   ← 按卖家收窄
    status: {option:"any"},        ← 在 query 层，不在 filters 里
    stats:  [weight, and, not],    ← 也在 query 层
    name:   "<中文物品名>",          ← 字符串！不是 {option,rarity,type} 对象
    type:   "<基底名>" }

★ 国服 body 形态 = {"query": <对象>}（★ 不是国际服的 {"query": "<json 字符串>"}）

★ ★ query_id 编码（★ 字节级可复现）：
  server gzip 头 = 1f8b 08 00 00000000 00 03   ← OS=0x03 (Unix)
  zlib.compressobj(6, DEFLATED, 31) 头 = ... 00 0a   ← OS=0x0a (Windows)
  deflate 流长度相同 → ★ 只差 gzip 头第 10 字节 → 改 OS 即一致
  ★ 实测：本地算的 query_id 与 API 返回的**字节级相同**（True）

★ ★ name 精确过滤在国服可用（★ 用中文名）：
  name="卡兰德之触" → total=0（形态被接受，只是这件当前没在售）
  name="Kalandra's Touch" → 400 "Unknown item name"（★ 国服只认中文名）

★ PoB2 自带「买相似物品」(CompareBuySimilar.lua) + 按卖家收窄的精确深链
  → ★ 市场层不需要自己拼链接，★ 用 PoB2 的形态即可
```
---

### 两个实测结论（2026-12-07）

```
① ★ 暗金珠宝的词缀是【随机的】-> 每颗卖家不同 -> 必须逐颗实测
   实测：泉井之心 在售 20 颗（260~500 exalted / 2~3 chaos / 3~4 annul），
        每颗词缀都不同（伤害吸纳/暴击伤害/流血/曝露…）-> 对本 BD 全部 ΔDPS=0
   ★ 而 unique 池里的那颗（固定词缀）实测 +11,092 -> ★ 差在「固定 vs 随机」
   ★ 推论：★ 「这颗暗金值不值」只能逐颗实测，★ 不能用 unique 库的代表值

② ★ 口径差异是 8 倍（★ 换装建议在 ws1 口径，主输出在 ws2）
   灵魂甲胄：unique 池 ws1 口径 +174,362  vs  市场实测 ws2 口径 +1,370,301
   ★ 所以「换装建议」的绝对值不能直接用；★ 要用市场实测的（ws2 口径）
   ★ 这也解释了「市面上的防具全是负收益」那一批：它们是在 ws1 口径下测的
```
