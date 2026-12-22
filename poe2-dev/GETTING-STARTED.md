# 上手指南（Windows / 国服 PoE2）

这份文档只讲**怎么把它跑起来**。设计与判据在 `poe2-dev/` 的其它文档里。

---

## 0. 三分钟自检

```powershell
cd F:\工作区\pob4agents\poe2-cn-pob2\poe2-kit

# ① 测试套件（应输出 pass=1098 fail=0 skipped=3 exit_code=0）
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
python run_all_tests.py

# ② 当前角色的主输出是哪个技能、哪个组
python -c "import agent_api as api; print(api.get_structure_summary()['main_output'])"
```

> **Windows 必设 `PYTHONUTF8=1`**：默认控制台是 GBK，输出里一个生僻字就会
> `UnicodeEncodeError`。`run_all_tests.py` 内部已经兜住了，但你自己跑别的
> 脚本时也建议带上。

---

## 1. 目录布局（先搞清楚东西在哪）

```
poe2-cn-pob2/
├─ poe2-kit/          ← ★ 主程序（Python）。分析、扫描、市场都在这里
│  ├─ data/           ← 数据（角色产物、词典、映射表）
│  │  └─ roles/<角色>/  ← ★ 每个角色一个目录（当前角色由 data/current_role.txt 指明）
│  ├─ agent_api.py    ← 对外接口（agent 调它）
│  ├─ market_probe.py ← 市场搜索
│  ├─ trade_bridge.py ← 市场代理桥（本地 8731 端口）
│  └─ run_all_tests.py← 跑全部测试
├─ poe2-engine/       ← PoB2 引擎副本（junction 指到官方安装目录）
├─ poe2-dev/          ← 设计文档与判据
├─ samples/           ← 角色样本
└─ skills/            ← 给 agent 用的技能说明
```

**「角色目录」是本项目的核心概念**：每个角色的数据、扫描产物、结果都在
`poe2-kit/data/roles/<角色>/` 下。当前用哪个由
`poe2-kit/data/current_role.txt` 决定。

**换角色 = 换目录**，别把两个角色的产物混在一起。

---

## 2. 跑一次分析（不需要网络）

```powershell
cd F:\工作区\pob4agents\poe2-cn-pob2\poe2-kit

# ★ agent_api.py 是**库**（没有命令行入口），用 python -c 调它。
#   完整契约见 poe2-kit/AGENT-API.md

# 角色结构：主输出、武器组角色、面板可比性
python -c "import agent_api as api; import json; print(json.dumps(api.get_structure_summary(), ensure_ascii=False, indent=1)[:2000])"

# 词缀族缺口表：这个部位还缺哪条词缀（输出是中文，可直接读）
python -c "import agent_api as api; print(api.get_slot_gap()['text'])"

# 部位天花板：这块装备最多能堆到什么程度
python -c "import agent_api as api; import json; print(json.dumps(api.get_slot_ceiling()['ceilings'], ensure_ascii=False, indent=1)[:2000])"
```

细节看 `poe2-kit/AGENT-API.md`。

---

## 3. 用市场搜索（需要网络 + 一次登录）

### 3.1 为什么需要桥

国服 trade2 的接口要**已登录的 POESESSID**，匿名调用返回 401。
所以架构是：

```
你的浏览器（已登录）──书签脚本──> 本地桥 127.0.0.1:8731 ──> poe.game.qq.com
                                    ↑ cookie 只在浏览器里，从不落到工具
```

### 3.2 启动桥

```powershell
cd F:\工作区\pob4agents\poe2-cn-pob2\poe2-kit
python trade_bridge.py
```

另开一个窗口保持它跑着。

### 3.3 把 cookie 喂给桥（★ 只需做一次）

1. 浏览器打开 <http://127.0.0.1:8731/>，页面里有一段**书签脚本**
2. 把它拖到书签栏
3. 浏览器登录国服 PoE2，打开任意交易页
4. **点一下那个书签** —— 脚本在页面上下文里读到 cookie 并回传给本地桥
5. 回来刷新 <http://127.0.0.1:8731/status>，看到 `"hasCookie": true` 就成了

> 桥的会话存在 `%LOCALAPPDATA%\poe2-cn-pob2\bridge_session.json`，
> **不在仓库里**。cookie 过期了（401）就重复第 3.3 步。

### 3.4 搜索

```powershell
# 不带 --league：默认用角色当前赛季
python market_probe.py --category jewel --rarity unique --limit 5

# 扫所有可用联赛 x 所有类目
python market_probe.py --matrix --limit 3

# 指定类目/稀有度
python market_probe.py --category armour --rarity unique
```

**联赛现在是自动的**：从角色数据读当前赛季（现在是「瓦尔克拉斯征服者」），
再加「永久」。以前写死的赛季名早就下线了，搜什么都搜不到。

> ★ 注意市场接口**限流 60 秒一次**，别连着跑。

---

## 4. 角色分享码（拿角色数据用）

分享码 = 能拉到角色装备的凭据，**真实值不进仓库**。

```powershell
# 从游戏里复制角色的分享码后：
$env:POE2_SHARE_CODE = "<你的分享码>"
```

或者写进 `poe2-kit/data/current_share_code.local.txt`（**已在 .gitignore**）。
仓库里那个 `current_share_code.txt` 只是占位符，别往里填真码。

> ★ **分享码一旦贴进聊天记录就等于公开了** —— 别人能用它查你的装备。
> 已经贴过的，去游戏里重新复制一个替换掉。

---

## 5. 跑扫描（慢，最容易出错）

```powershell
# ★ --ids 是必填的：'*' = 全部变体

# 复用已有产物（快）
python marginal_scan.py --ids "*" --reuse

# 全量重跑（很慢，十几分钟到几十分钟）
python marginal_scan.py --ids "*"
```

产物落在 `poe2-kit/data/roles/<角色>/scan/`。

---

## 6. 常见问题

| 症状 | 原因 | 怎么办 |
| --- | --- | --- |
| `UnicodeEncodeError` | 控制台是 GBK | 设 `PYTHONUTF8=1` 和 `PYTHONIOENCODING=utf-8` |
| `FileNotFoundError: char_data.json` | 当前角色目录不对 | 看 `poe2-kit/data/current_role.txt`；或设 `POE2_DATA_DIR` |
| 市场搜索返回 `401 Unauthorized` | 会话过期 | 重做 3.3 |
| 搜不到东西 | 联赛不对 | 不带 `--league`（自动用当前赛季）；或 `--league 永久` |
| 打印的链接落到 1 代页面 | 链接构造错了 | 已修（`trade2/search/poe2/<联赛>/<queryId>`），确认用最新代码 |
| 测试跑一半崩 | 单个测试文件里的编码/空值 | 已修；再崩就把报错贴出来 |

---

## 7. 上游关系（想跟得更紧的话）

这个项目是 [Path-of-Agents/pob4agents](https://github.com/Path-of-Agents/pob4agents)
的**国服增强层**。上游提供 PoE2 引擎与 `pob2` CLI；本项目做国服数据适配、
词缀族映射、市场闭环。

上游 PR（都在 https://github.com/sdwjh/pob4agents）：
`pob2 data cn-coverage`（国服词典覆盖率报告）、
`pob2 data affix-families`（词缀族表）、
国服未建模机制声明（cookbook）。
