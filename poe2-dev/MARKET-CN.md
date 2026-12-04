# 市场（交易行）数据源调研 —— 国服 PoE2

> 调研：2026-12-03/04（实测：Node fetch / curl / DNS / 前端 bundle 反推 / 对照组实验）
> 与上游 pob4agents 交叉：`repo/docs/architecture.md`、`profile_import/site.py`

## 零、结论摘要

| 通道 | 实测结果 | 能否用于 PoE2 市场 |
|---|---|---|
| 国服 GGG 官方 `poe.game.qq.com/api/trade/*` | **200 免鉴权**，但内容是 **PoE1**（类目含夺宝奇兵/禁域/灵能护卫/酊剂/魔偶/移植物/雾隐/海图/脏器…，**无护符类目**）；国服角色在用的「黄金咒符 / 坚固裹手 / 翱翔战矛 / 终极生命药剂」**全不在其中** | **否**（不是 PoE2 数据） |
| 国际服 GGG 官方 `www.pathofexile.com/api/trade/*` | **403 + 5664 字节 Cloudflare 挑战页**（本环境出口 IP 是机房 IP） | 需代理或本机执行 |
| `poe.ninja/poe2/api/*` | 无 trade API（只有 build 榜 + economy 通货） | **否** |
| `poe2db.tw/cn/*` | 无普通稀有装备的随机词缀组合 | **否**（只能给基底与 unique） |
| WeGame `wegame.pallas.poe2.*` | 只有角色方法（`Profile/GetRoleInfo` 等）；`Trade`/`Market`/`Consign`/`Auction`/`Shop`/`ItemTrade`/`TradeSearch` **全部返回 0 字节 = 方法不存在** | **否** |

★ **所以「国服和国际服走同一个 API」这个说法要分两层看**：

1. **API 规范同构** —— 路径形态完全一致（GGG 同一套 trade API）：
   `/api/trade/data/static` · `/api/trade/data/items` · `/api/trade/data/stats` ·
   `/api/trade/search/<game>/<league>` · `/api/trade/fetch/<ids>?query=<id>` · `/api/leagues`
2. **但国服这个宿主目前提供的是 PoE1 的数据**，PoE2 的国服交易行**尚未经由这套公开 API 提供**。

## 一、端点形态（GGG 官方）

| 用途 | 方法 | 路径 | 国服实测 | 国际服实测 |
|---|---|---|---|---|
| 静态数据 | GET | `/api/trade/data/static` | 200 / 186KB（**PoE1**） | 403 |
| 物品目录 | GET | `/api/trade/data/items` | 200 / 508KB（**PoE1**） | 403 |
| 词缀目录 | GET | `/api/trade/data/stats` | 200 / 2.84MB（**PoE1**） | 403 |
| 赛季列表 | GET | `/api/leagues?realm=pc&type=league` | **401**（需会话） | 403 |
| 搜索 | POST | `/api/trade/search/poe2/<league>` | **401**（需会话） | 403 |
| 取回物品 | GET | `/api/trade/fetch/<ids>?query=<id>` | 未测（同样需会话） | 403 |

搜索请求体（PoE1/PoE2 同结构）：

```json
{"query":{"status":{"option":"online"},"stats":[{"type":"and","filters":[]}],"sort":{"price":"asc"}},
 "sort":{"price":"asc"}}
```

## 二、两个必须记录的「方法论教训」

### 2.1 不能用「302」当作「路由存在」的证据

腾讯网关对 `poe.game.qq.com/api/*` **任何**路径都 302 到 `poe.qq.com/503.shtml`（维护页），包括：

```
/api/trade/data/static          -> 302
/api/account/view-profile/      -> 302   ← 已知不存在的路径
/api/this/route/does/not/exist -> 302
```

→ **302 是网关兜底，不能区分「路由存在但要登录」与「路由不存在」。**
（本文档上一版曾据 302 推断「路由存在、只差鉴权」——该推论**不成立**，已修正。）

### 2.2 但 Node fetch 能打通，curl/Invoke-WebRequest 不行

同一 URL、同一 UA，**curl 与 PowerShell 拿到 302，Node fetch 拿到 200**：

```
Node fetch : GET /api/trade/data/items  -> 200 | 508029b
curl       : GET /api/trade/data/items  -> 302 -> poe.qq.com/503.shtml
```

→ 腾讯网关按 **TLS/HTTP 指纹**分流。**本项目的网络访问必须用 Node fetch（或等价的指纹），不能用裸 curl。**

## 三、国服 `poe.game.qq.com/api/trade/*` 返回的是 PoE1 数据（决定性证据）

`/api/trade/data/items` 的 24 个类目：

```
accessory 配饰 425   armour 护甲 1034   card 卡片 451        currency 通货 793
flask 药剂 89        gem 技能宝石 876    jewel 珠宝 208        map 地图 707
weapon 武器 716      monster 整理的怪物 531                            heistequipment 夺宝奇兵装备 56
heistmission 夺宝奇兵任务 28   logbook 先祖密藏日志 1   sanctum 禁域 21   sentinel 灵能护卫 43
memoryline 异界回忆 4   tincture 酊剂 15   corpse 灵柩物品 100   idol 魔偶 45
graft 移植物 17     wombgift 孕育之礼 5   enshrined 雾隐物品 6     chart 海图 19
viscera 脏器 164     microtransaction 交易品 1
```

★ 「夺宝奇兵 / 先祖密藏 / 禁域 / 灵能护卫 / 异界回忆 / 酊剂 / 灵柩 / 魔偶 / 移植物 / 雾隐 / 海图 / 脏器」**全部是 PoE1 物品类目**；
且**没有 Charm（护符）类目**，而国服 PoE2 角色装备里全是护符。

逐条反查国服角色实际基底：

```
黄金咒符 / 真银咒符 / 融冰咒符 / 坚固裹手 / 翱翔战矛 / 万用腰带 / 圣地权杖 / 终极生命药剂
  -> 官方 items 里【全部没有】
```

→ **国服这套公开 trade API 目前只服务 PoE1，不能用于 PoE2 市场。**

## 四、词缀数据形态不同（重要，影响词典设计）

官方 `stats` 的 `text` 是**词缀模板**（数值用 `#` 占位）：

```
"+#% 攻击速度"      "+#% 全局暴击率"      "增加 # 至 # 物理伤害"
```

而**角色 API 返回的是填充了数值的实例**：

```
"攻击速度提高 16%"   "攻击附加 17 - 30 物理伤害"   "所有投射物技能等级 +2"
```

→ **两者措辞风格不同，不能文本互替。** 三个角色共 225 条原文词缀在官方 stats 里**只命中 2~4 条**。

★ 但 **stat id 命名空间是跨游戏共享的**（我们的 `explicit.stat_2301718443` 能在官方 stats 里找到），
  且 PoB2 的 `Data/TradeSiteStats.lua` 存的是 **id + 英文原文**，官方 stats 存 **id + 中文模板**
  → **id↔id 是唯一可靠的连接方式**（不是文本匹配）。

## 五、WeGame pallas 没有贸易方法（对照组实验）

`wegame.pallas.poe2.*` 的路由能可靠区分「方法不存在」（**返回 0 字节**）：

```
wegame.pallas.poe2.Profile/GetRoleInfo     -> 200 | 107b   ← 有效
wegame.pallas.poe.Profile/GetRoleInfo      -> 200 |  53b   ← 有效（PoE1）
wegame.pallas.poe2.NonexistentMethodXyz123 -> 200 |   0b   ← 方法不存在
wegame.pallas.poe2.Trade / Market / Consign / Auction / Shop / ItemTrade / TradeSearch
                                          -> 200 |   0b   ← 全不存在
```

→ WeGame 的 pallas 只有**角色**方法，没有市场方法。（角色侧完全免凭证，这与 README 记录一致。）

## 六、poe.ninja 的 PoE2 没有交易 API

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

## 七、poe2db 没有普通稀有装备的词缀目录

```
/cn/Items         200（基底列表）
/cn/Unique_item   200（1MB，全部 unique）
/cn/Modifiers     200（但里面是 unique 的 modifier 页索引，不是通用词缀池）
/cn/Item_class    404
```

★ 这正是我们候选池只有 430 个 unique 的根源 —— **「普通稀有装备的随机词缀组合」只存在于交易行**。

## 八、这对我们的意义

### 8.1 市场补的仍是「稀有装备候选」这个缺口
我们现在的换装建议只能换 unique（430 个），原因见第七节。稀有候选的唯一现成来源是**交易行**。

### 8.2 国服 PoE2 的交易行需要另找入口
可能性（均待验证，需要真实会话/客户端）：
1. 国服 PoE2 交易行走**另一套 API 宿主**（不是 `poe.game.qq.com`）；
2. 走**客户端内**实现（WeGame 客户端），需要抓包；
3. 腾讯已上线但**尚未对本工具的请求特征开放**（例如要求特定 Referer/Origin/TLS 指纹）。

### 8.3 一旦国际服 API 可用，可立刻做「id↔id」的官方词缀对照
PoB2 `Data/TradeSiteStats.lua`（id + 英文原文，8213 条）
× 国际服 `/api/trade/data/stats`（id + 英文模板，17952 条）
× 国服 `/api/trade/data/stats`（id + 中文模板）
→ **同一 id 三方对齐**，得到官方词缀的 CN↔EN 模板对照，**零爬取、零推测**。
当前已用 PoE1 官方 stats 验证过该 id 体系可用（交集 948 条，中文一致 371 / 措辞漂移 577）。

### 8.4 数据形态差异要求「匹配靠 id，不靠文本」
官方是模板（`+#% 攻击速度`），角色 API 是实例（`攻击速度提高 16%`）
→ 我们的转换器继续用现有词典（实例文本 ↔ 英文原文），**不要试图用官方 stats 直接替换词典的 cn 侧**。

## 九、边界（红线）

- 只用**公开的官方接口**，**不绕 Cloudflare 挑战**（上游 R-4 红线：`COMPLIANCE-PoE2CN.md` / `RESEARCH.md:98`）
- 角色侧**完全免凭证**；**只有交易侧需要 cookie** —— cookie 仅用于本机调用，**不落库、不进仓库**
- 市场数据只做**候选来源**，**不参与任何数值计算**（数值一律由 PoB2 算）
- 网络访问用 Node fetch（TLS 指纹），不用裸 curl