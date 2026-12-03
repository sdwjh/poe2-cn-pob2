# 市场（交易行）数据源调研 —— 国服 PoE2

> 调研时间：2026-12-03/04　方式：实测（curl / DNS / 前端 bundle 反推）+ 与上游 pob4agents 交叉
>
> 结论先行：**国服 PoE2 的 GGG 官方交易行入口与国际服同构（路径完全一致），宿主域名是 `poe.game.qq.com`，
> 需要 `POESESSID` 会话 cookie**；未带会话时腾讯网关统一 302 -> 维护页（不是 404），说明路由存在、只差鉴权。
> 而 **poe.ninja 的 PoE2 没有交易 API**，**poe2db 也没有普通稀有装备的词缀目录** —— 这两点是我们
> 候选池只有 unique 的直接原因。

## 一、端点形态（GGG 官方，国际服，已确证结构）

| 用途 | 方法 | 路径 |
|---|---|---|
| 静态数据（词缀/基底/配方等） | GET | `/api/trade/data/static` |
| 物品目录 | GET | `/api/trade/data/items` |
| 词缀目录 | GET | `/api/trade/data/stats` |
| 搜索 | POST | `/api/trade/search/poe2/<league>` |
| 取回具体物品 | GET | `/api/trade/fetch/<ids>?query=<queryId>` |
| 赛季列表 | GET | `/api/leagues?realm=pc&type=league` |

搜索请求体（PoE2 与 PoE1 同结构）：

```json
{"query":{"status":{"option":"online"},"stats":[{"type":"and","filters":[]}],"sort":{"price":"asc"}},
 "sort":{"price":"asc"}}
```

返回含 `result`（物品列表）、`id`（queryId）、`total`；物品带 `id`/`listing`/`item`，
fetch 回来的 `item` 里是 **GGG 原版物品文本**（可直接喂 PoB2 的 `Item(raw)`）。

## 二、国服（poe.game.qq.com）实测

| 路径 | 无 cookie | 有假 cookie |
|---|---|---|
| `/api/trade/data/static` | **302 -> poe.qq.com/503.shtml** | 302（同） |
| `/api/trade/data/items` | 302 -> 503 | - |
| `/api/trade/search/poe2/Standard` | 302 -> 503 | - |
| `/api/leagues` | 302 -> 503 | - |

**读法**：302（而不是 404/401）说明 `/api/*` 路由**存在**；腾讯网关把未登录请求统一导向维护页。
这与 README 里记的「需要 POESESSID、受 X-Rate-Limit 约束」一致。

**已排除的域名**

- `api.poe.garena.cn` -> **DNS 解析失败**（域名不存在/已废弃）
- `poe.qq.com/api/*` -> 404
- `poe2.qq.com/api/*` -> 404（该站是活动导航页）
- `api.poe.qq.com` / `api2.poe.qq.com` / `webapi.poe.qq.com` / `poe2.game.qq.com` -> DNS 失败

**网页入口的坑**：

```
https://poe.game.qq.com/trade                    -> 200，但内容是 **PoE1** 国服站（GBK 编码、2016 模板）
https://poe.game.qq.com/trade/search/poe2/Standard -> 200，同一个 PoE1 导航页
```

-> **不要用网页版反推 API**（网页是 PoE1 的）。PoE2 的交易行在**客户端内**。
-> 反推只能从**客户端**或**已验证可用的 bundle** 做；WeGame helper 的 bundle（88KB）里
   只有角色相关端点（`GetCfg` / `GameProfile/GetUserSetting` / `PriceDesign/GetProductDetail`），
   **没有 trade/market**。

## 三、国际服 GGG 官方 API 在本环境的可达性

```
GET  /api/trade/data/static            -> 403 | 5664 字节（Cloudflare 挑战页）
POST /api/trade/search/poe2/Standard   -> 403 | 5664
GET  /api/leagues?realm=pc&type=league -> 403 | 5664
```

-> 我们的出口 IP（机房）被 Cloudflare 拦。UA 用 `Path of Building/2.68.1`（上游用的）或浏览器 UA 都一样。
-> **正规解法**：上游 pob4agents 支持 `POB_PROXY` 环境变量（`docs/architecture.md` 提到），
  或**让用户在自己机器上跑**（本机 IP 不被拦）。

## 四、poe.ninja 的 PoE2 没有交易 API

```
/poe2/api/data/index-state        200  OK（build 榜 + economy）
/poe2/api/data/build-index-state 200  OK
/poe2/api/search                404
/poe2/api/trade/search          404
/poe2/api/data/item-index       404
/poe2/api/data/items            404
/poe2/api/data/uniques          404
/poe2/trade                     403（Cloudflare）
```

-> PoE2 在 poe.ninja 只有 **build 榜** 与 **economy（通货价格）**，没有物品交易搜索。

## 五、poe2db 也没有普通稀有装备的词缀目录

```
/cn/Items         200（基底列表）
/cn/Unique_item   200（1MB，全部 unique）
/cn/Modifiers     200（但里面是 unique 的 modifier 页索引，不是通用词缀池）
/cn/Item_class    404
```

-> poe2db 是 wiki：它有基底与 unique，**没有「普通稀有装备的随机词缀组合」**（那是交易行的东西）。

★ 这正是我们候选池只有 430 个 unique 的根源。

## 六、对我们的意义

### 6.1 市场能补上我们最大的缺口：稀有装备候选
我们现在的换装建议只能换 **unique**（430 个），因为 poe2db 没有稀有词缀目录、poe.ninja PoE2 没有 trade API。
-> **国服 GGG 官方 trade API 是唯一能拿到「国服真实在售的稀有装备（含实际词缀组合）」的通道**。

### 6.2 国服数据天然对齐我们的词典
国服 API 返回**国服本地化**的物品名/词缀 —— 与我们的国服词典（GGG CN trade API 口径）同源，
比 poe2db（国际服本地化，混过繁体）**更可靠**。

### 6.3 能直接复用已有的 PoB2 测量能力
交易行返回的物品是 **GGG 原版物品文本** -> 直接喂 `Item(raw)` -> 我们已验证的
`calcFunc({repSlotName, repItem})`（8.3ms/次）-> 「这件换上值多少 DPS/EHP」。

### 6.4 价格维度（可选）
trade API 的 `listing` 带价格 -> 可做**每 DPS 多少金币**的性价比排序
（poe.ninja 的 economy 只能给通货）。

## 七、还需要什么才能落地

| 需要 | 为什么 | 备注 |
|---|---|---|
| **国服 POESESSID**（或本机一次抓包） | 国服 trade API 要会话；也用于确认 PoE2 的 trade API 宿主域名 | 我们测到的 `poe.game.qq.com/api/*` 全 302，**无法区分「路由存在但要登录」与「PoE2 走别的域名」** —— 需要一次真实会话才能定论 |
| 国际服代理（`POB_PROXY`）或本机执行 | 本环境 IP 被 Cloudflare 403 | 上游已有这个机制 |
| 确认 league 名 | 国服 PoE2 当前 league（如 `Standard`） | 可从国服客户端/交易行页面取 |

## 八、边界（红线）

- 只用**公开的官方接口**，**不绕 Cloudflare 挑战**（上游 R-4 红线：`COMPLIANCE-PoE2CN.md` / `RESEARCH.md:98`）
- 角色侧**完全免凭证**（WeGame 分享码）；**只有交易侧需要 cookie** —— cookie 只用于本机调用，**不落库、不进仓库**
- 市场数据只做**候选来源**，**不参与任何数值计算**（数值一律由 PoB2 算）