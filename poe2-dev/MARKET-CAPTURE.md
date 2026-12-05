# 抓包步骤（照着做，5 分钟）

## 我们要的是什么（先说清楚，省得你抓错）

★ **我们要学的不是 cookie，是「GGG 前端发的 query JSON 长什么样」。**

现状（实测）：我们的 league 用的就是中文 id、路径也对
（`/api/trade2/search/poe2/永久`），但**我们拼的 query 结构 GGG 不认** ——
查询被接受、却返回 `total=0`。所以要对着官方前端的真实请求改 query 形态。

★ cookie 只是副产品（可选，见「方案 B」）。

## 方案 A（推荐）：抓一次官方搜索请求

### 第 1 步：打开交易页

```
https://poe.game.qq.com/trade/search/poe2/永久
```

- ★ 联赛名是**中文**（"永久"）；打不开就先在 `https://poe.game.qq.com/` 登录 QQ。
- ★ 必须用**浏览器**（我们要它的会话与前端行为），不是我们的工具。

### 第 2 步：打开开发者工具

```
F12  ->  切到「网络 / Network」标签  ->  勾上「保留日志 / Preserve log」
```

★ 一定要勾 **Preserve log**（不然跳转/刷新后请求会消失）。

### 第 3 步：在页面上搜一次

在交易页左上角的搜索框输入任意词（例如 `生命`），按回车。

### 第 4 步：找到那条请求

在 Network 的过滤框里输入 `trade2`，找 **URL 里有 `/api/trade2/search/`** 的那条：

```
https://poe.game.qq.com/api/trade2/search/poe2/永久?query=...
```

- ★ 认准 **`/api/trade2/search/`**；同列表里的 `/api/trade2/fetch/...`（取物品详情）**不用**。
- ★ 点它之后，右侧面板切到 **「负载 / Payload」**（= 请求体 JSON）。

### 第 5 步：自检（抓对没）

```
□ URL 里含 /api/trade2/search/poe2/
□ Payload 里能看到 "filters" / "type_filters" / "stats" 这几个键
□ 点「响应 / Response」能看到 "result":[...] 且不是空的（total > 0）
```

★ 三条都满足 = 抓对了。★ 第 3 条尤其重要：**如果官方自己也 total=0**，
说明是筛选条件的问题（比如联赛名/服务器），那我还需要你换一个搜索条件再抓一次。

### 第 6 步：给我（三样）

**最省事**：右键那条请求 -> 复制 -> **复制为 cURL (bash)** -> 直接粘给我
（我自己从 cURL 里拆出 URL / Headers / Payload）。

**或者**分三样贴给我：

| 要给的东西 | 在哪 |
|---|---|
| **URL** | 网络面板顶部的「请求 URL」框（带 ?query=...） |
| **Request Headers** | 「标头 / Headers」标签 -> 请求标头区域 |
| **Request Payload** | 「负载 / Payload」标签 |

### 打码要求（重要）

```
把  POESESSID=一长串值   里的「一长串值」换成  POESESSID=***
```

★ **只打码这一个值**。其余**原样保留**，尤其是：

- Payload 的 JSON（这就是我们要学的）
- `User-Agent` / `Content-Type` / `Origin` / `Referer`
- URL 里的 `query=` 整段

★ 打码后我就学不到会话了 —— 所以**方案 A 走书签小工具**（见下），cookie 不出你的浏览器。

## 方案 B（更快，但要给我 cookie）

如果你不想抓包，可以直接给我会话：

```
F12 -> 「应用 / Application」-> 「存储 / Storage」-> 「Cookie」-> https://poe.game.qq.com
-> 找 POESESSID -> 复制它的值
```

★ 我拿到后会：

- 只存在**本机** `%LOCALAPPDATA%\poe2-cn-pob2\bridge_session.json`（**不进仓库、不进日志、不发给任何人**）
- 用来直连国服 search/fetch，把在售物品接进换装建议
- 你随时可以说「把会话删了」→ 我删文件

★ 但**方案 B 只能验证「能不能搜到」**，学不到 query 形态 ——
所以**更推荐方案 A**（或者 A+B 都给）。

## 抓到之后我会做什么

1. 把 `market_probe.py` 的 query 形态改成官方前端那一版（保留 PoB2 的字段语义）
2. 用国服真实在售物品跑**换装实测**（谁值得买、买哪个）
3. 把在售物品接进 G9 闸门与换装建议
4. 书签小工具路线保留：**你的 cookie 不出浏览器**，搜索在你的会话里跑
