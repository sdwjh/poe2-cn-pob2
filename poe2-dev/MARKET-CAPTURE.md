# 市场在售物品：抓包指引（唯一需要人工的一步）

## 现状（实测）

| 能力 | 状态 | 说明 |
|---|---|---|
| 国服 GGG 官方**数据**端点 | ✅ 已用 | `https://poe.game.qq.com/api/trade2/data/{leagues,items,stats,static}` 匿名可用；已作为 **G9 市场权威闸门**的判据 |
| 国服 GGG 官方**搜索**端点 | ⚠️ 阻塞 | `/api/trade2/search` + `/fetch` 需登录会话。我们用真实会话发过 query，**GGG 接受了查询但返回 total=0** -> 说明 query 的**形态**与官方不一致（不是会话失效） |

## 需要你做的（10 分钟）

在浏览器里抓一次**官方搜索**的真实请求，把三样东西给我：

1. **URL**（`/api/trade2/search?...` 的完整 query string）
2. **Request Headers**（★ **cookie 打码**：把 `POESESSID=...` 换成 `POESESSID=***`，其余原样）
3. **Request Payload**（JSON body，原样）

★ 打码要求：**只打码 cookie 里的会话值**，其他字段（尤其是 query 里的 stat/filter 写法）必须原样 —— 那些正是我们要学的。

## 怎么抓（Chrome/Edge）

1. 打开 **国服官方交易页**（`poe.game.qq.com/trade` 或游戏内商城网页版）
2. F12 -> **Network** -> 勾上 **Preserve log**
3. 在页面上做一次搜索（例如搜索某个基底 + 一个词缀）
4. 在请求列表里找 `search`（`/api/trade2/search`）-> 右键 **Copy** -> **Copy as cURL**
5. 把 cURL 里的 **URL**、**Headers**、**data payload** 三部分给我

## 我们拿到后会做什么

1. 对齐 query 形态（GGG 的 filter/stat 写法与我们拼的不一样）
2. 把 `market_probe.py` 接上（它已经能搜，只是 query 不对）
3. 在国服真实在售物品上跑**换装实测**（谁值得买、买哪个）
4. 把结果接进 G9 / 换装建议

## 红线（不变）

- **凭证不进仓库、不进命令行参数、不进日志**（会话只放 `%LOCALAPPDATA%`）
- **拿不到就说拿不到**，不拿模拟数据糊弄
- 抓包内容只用于**理解接口形态**，不改我们"只提供数据"的边界
