#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""国服市场探测：在售物品（基底/词缀/价格）—— 市场候选源。

★ 凭证与限流都在【本地桥】里（trade_bridge.py）：
   - 桥持有会话（内存 + %LOCALAPPDATA% 持久化），本工具**从不接触凭证**
   - 桥串行化 + 最小间隔（默认 60 秒）-> 不会触发 GGG 限流

★ PoE2 的 query 结构（来自 PoB2 TradeQueryGenerator.lua:971-996）：
   filters.type_filters.filters.{category,rarity} + filters.misc_filters + status + stats 三组
   ★ status 只能是 GGG 认可的值（any 会 400 "Invalid filter group"）

用法：
    python poe2-kit/market_probe.py --league 周年庆巅峰挑战 --category armour --rarity unique
    python poe2-kit/market_probe.py --matrix          # 扫 3 联赛 x 6 类目
    python poe2-kit/market_probe.py --matrix --fetch    # 并取回物品正文
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
OUT = DATA / "market_cn" / "probe"
BRIDGE = os.environ.get("POE2_TRADE_BRIDGE") or "http://127.0.0.1:8731"

# ★ 国服官网的交易入口（首页就是这个链接；实测可用）
#   ★ 深链（/trade/search/...）的**路径形态未验证**（实测会落到 1 代页面）->
#     报告只给「入口 + 搜索词」，玩家点进去自己搜（市场是快照，价格也自己判断）。
TRADE_HOME = "https://poe.game.qq.com/trade"

# ★ 联赛名会随赛季下线，**不要硬编码**：下面的 available_leagues() 取角色当前赛季 + 永久。
# ★ 兜底列表只在拿不到角色数据时用（可能过期，搜之前先确认）。
FALLBACK_LEAGUES = ["永久"]
PERMANENT_LEAGUE = "永久"
CATEGORIES = [None, "armour", "weapon", "accessory", "flask", "jewel"]


def mk_query(category=None, rarity=None, status="any", stats_and=None, stats_not=None, name=None):
    """PoE2 search query (CN market, GGG official format).

    ★★ Measured facts (2026-12-05, CN + real session):
       - status must be "any" ("online" -> 200 but silently returns 0)
       - **no "sort" key** -> 400 "Unknown or invalid top-level filter: sort"
       - category must be a GGG coarse category (armour / weapon / accessory / jewel / gem)
         (a fine base type -> 400 "Unknown category")
       - type_filters.filters must be an **object** (array -> 400 "Invalid filter group")
       - stats uses the and / not / weight triple, each an array

    ★ name: exact-name filter (GGG trade search supports filters.name).
    """
    tf = {}
    if category:
        tf["category"] = {"option": category}
    if rarity:
        tf["rarity"] = {"option": rarity}
    stats = [{"type": "weight", "value": {"min": 1}, "filters": []},
              {"type": "and", "filters": list(stats_and or [])},
              {"type": "not", "filters": list(stats_not or [])}]
    # ★★ status / stats 在 **query 层**（filters 的兄弟）—— 放进 filters 会 400
    #   "Unknown filter group: status"（实测 2026-12-07）
    q = {"query": {"filters": {
                  "type_filters": {"filters": tf},
                  "misc_filters": {"disabled": False,
                                   "filters": {"mirrored": False}}},
             "status": {"option": status},
             "stats": stats}}
    if name:
        # ★ 名称精确过滤（GGG 交易搜索支持 query.name）
        # ★ name 是**字符串**（PoB2 CompareBuySimilar.lua:76 `queryTable.name = tradeName`）
        #   实测：英文名 -> 400 "Unknown item name"；★ 国服只认中文名
        q["query"]["name"] = str(name)
    return q


def _call(path, params, timeout=400):
    # ★ ensure_ascii=False：GGG 要的是真中文，不是 \uXXXX 转义
    url = BRIDGE + path + "?" + urllib.parse.urlencode(params, encoding="utf-8")
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", "replace")[:200]
        except Exception:
            pass
        return e.code, body
    except Exception as e:
        return 0, str(e)[:160]


def search(league, category=None, rarity=None, status="any", stats_and=None, stats_not=None, name=None):
    """搜国服在售物品。

    ★★ 实测（2026-12-05）：result 是**物品 id 的字符串列表**（不是 [{"id":…,"listing":…}] 对象），
       顶层键 = id / complexity / result / total。
    """
    st, j = _call("/search", {"league": league,
                            "query": json.dumps(mk_query(category, rarity, status, stats_and, stats_not, name),
                                               ensure_ascii=False)})
    if st != 200 or not isinstance(j, dict):
        return {"ok": False, "status": st, "error": j}
    ids = [r for r in (j.get("result") or []) if isinstance(r, str)]
    return {"ok": True, "status": st, "queryId": j.get("id"),
            "total": j.get("total"), "result": [{"id": r} for r in ids]}


def default_league(data_dir=None):
    """★ 默认联赛：角色当前赛季；取不到就用「永久」。

    ★ 为什么不用写死的赛季名：国服每个赛季下线后旧联赛名就搜不到了，
      写死等于过几个赛季就坏。这里从角色数据拿当前赛季（唯一可靠来源）。
    """
    _r = role_league(data_dir)
    return _r or PERMANENT_LEAGUE


def available_leagues(data_dir=None):
    """★ 当前可搜的联赛：角色当前赛季 + 永久（去重、保序）。

    ★ 「永久」不是玩家当前赛季的区，但它是唯一长期存在的分区，
      所以永远带上；搜当前赛季的东西要用当前赛季（价格差很多）。
    """
    out = []
    _r = role_league(data_dir)
    for _lg in (_r, PERMANENT_LEAGUE):
        if _lg and _lg not in out:
            out.append(_lg)
    return out or list(FALLBACK_LEAGUES)


def role_league(data_dir=None):
    """角色当前所在联赛（国服市场 API 用的中文 id）。

    ★ 来源：char_data.json 的 character.leagueName（转换层从国服 API 的装备数据里取的 league 字段）。
    ★ 重要：市场的「永久」区**不是玩家当前赛季的区** -> 搜错区会给出玩家买不到的东西。
    ★ 实测：同一类装备，永久区 1 regal vs 当前赛季区 1 exalted（差 20 倍）。
    ★ 取不到就返回 None（调用方自己决定要不要用默认值）。
    """
    import os
    from pathlib import Path
    _dd = None
    if data_dir:
        _dd = Path(data_dir)
    else:
        # ★ 用 test_paths 的确定性解析（--data-dir / POE2_DATA_DIR / current_role.txt /
        #   唯一有产物的角色目录）。旧的平面路径 kit/data/char_data.json 已经不存在，
        #   硬编码它会让 role_league() 永远返回 None -> 联赛只能写死 -> 赛季一换就过期。
        try:
            import test_paths as _tp
            _dd = _tp.resolve_role_data()
        except Exception:
            _dd = None
    if _dd is None:
        _dd = Path(os.environ.get("POE2_DATA_DIR") or (Path(__file__).resolve().parent / "data"))
    try:
        _cd = json.loads((_dd / "char_data.json").read_text(encoding="utf-8"))
    except Exception:
        return None
    _n = ((_cd.get("character") or {}).get("leagueName") or "").strip()
    return _n or None


def b64gzip_cn(s):
    """★ 国服官网的 query_id 编码（**与官网字节级一致**）。

    ★ 形态（实测 2026-12-07）：
      server gzip 头 = 1f8b 08 00 00000000 00 03   ← OS=0x03 (Unix)
      zlib.compressobj(6, DEFLATED, 31) 头 = ...00 0a   ← OS=0x0a (Windows)
      deflate 流长度相同（173）-> ★ 只差 gzip 头第 10 字节（OS）
      => 把它改成 0x03 即字节级一致
    ★ PoB2 的等价实现：TradeHelpers.B64GzipEncode = Deflate(str, true)（true=gzip 头）+ urlsafe base64
    """
    import base64
    import zlib
    _c = zlib.compressobj(6, zlib.DEFLATED, 31)
    _b = _c.compress(s.encode("utf-8")) + _c.flush()
    _b = _b[:9] + b"\x03" + _b[10:]          # ★ OS 字节 -> Unix
    return base64.urlsafe_b64encode(_b).decode("ascii").rstrip("=")


def query_id_of(query):
    """★ 本地算的 query_id = gzip + urlsafe-base64(query JSON)（不发请求）。

    ★ 字节级口径见 b64gzip_cn()：gzip 头第 10 字节改成 OS=0x03（Unix），
      与国服官网一致。

    ★ 注意：这是**本地算**的，API 自己返回的 queryId 可能与它不同。
      要「一定能打开」的链接，用 search_url_for_query()（用 API 给的那个）。
    """
    return b64gzip_cn(json.dumps(query, separators=(",", ":"), ensure_ascii=False))


def seller_query(query, account):
    """★ 按**卖家**收窄 query（上游 seller_url 的同源实现）。

    ★ PoB2 官方（Classes/TradeQuery.lua:1394）：
      exactQuery.query.filters.trade_filters.filters.account = { input = itemResult.trader }
      -> 卖家通常只有一件匹配该词缀的装备 -> ★ 点开就落在那件上
    """
    import copy
    q = copy.deepcopy(query)
    q.setdefault("filters", {}).setdefault("trade_filters", {}).setdefault("filters", {})["account"] = {"input": account}
    return q


def canonical_url(league, query):
    """★ 官网交易搜索链接（PoB2/国服权威形态）。

    ★ 形态（PoB2 TradeQuery.lua:1398）：
      https://poe.game.qq.com/trade2/search/<league>/<B64GzipEncode(query)>
    ★ query 是 **query 对象本身**（filters/status/stats/name/type），★ 不是 {"query":...} 包裹
    ★ 联赛段用 API 的 league id（国服 = 中文）
    """
    import urllib.parse
    # ★ 形态来自引擎：Classes/TradeQuery.lua:1129 -> TradeQueryRequests.lua:551 buildUrl，
    #   root="<host>trade2/search", realm=pbRealm("poe2"), league, [queryId]。
    #   ★ realm 段**必须**有：少了它会落到 1 代页面。
    return "https://poe.game.qq.com/trade2/search/poe2/%s/%s" % (
        urllib.parse.quote(str(league or "")), query_id_of(query))


def seller_url(league, query, account):
    """★ 按**卖家**收窄的精确链接（上游 seller_url 的同源实现）。

    ★ PoB2 官方（TradeQuery.lua:1394）：
      exactQuery.query.filters.trade_filters.filters.account = { input = itemResult.trader }
      -> 卖家通常只有一件匹配该词缀的装备 -> ★ 点开就落在那件上
    """
    return canonical_url(league, seller_query(query, account))


def search_url_for_query(league, query_id):
    """官网交易搜索链接（**用 API 自己返回的 query_id**）。

    ★ 形态（上游 pob4agents trade_client/client.py:314 一致）：
      <host>/trade2/search/poe2/<league>/<query_id>
      PoE2 的路径里有 **trade2** 和 **poe2** 两段（上游是 PoE1，所以它没有 poe2 段）。
    ★ ★ 为什么必须用 API 给的 query_id：
      官网的 query_id = gzip + urlsafe-base64(query JSON)，**本地重算的与 API 发的不一致**
      （实测：同一个 query，本地算的与 API 返回的 queryId 不同）-> 本地算的可能打不开。
      API 返回的那个是官网自己发的，**一定能打开**。
    """
    import urllib.parse
    if not query_id:
        return None
    return "https://poe.game.qq.com/trade2/search/poe2/%s/%s" % (
        urllib.parse.quote(str(league or "")), str(query_id))


def search_url(league, category=None, rarity=None, stats_and=None, stats_not=None,
               account=None):
    """GGG 官网的**交易搜索链接**（玩家点开就是「按这个条件筛好的在售列表」）。

    ★ 形态（与引擎一致）：<host>/trade2/search/poe2/<league>/<query_id>
      其中 query_id = gzip + urlsafe-base64(query JSON)（本地算，不发请求）
    ★ account 给了就收窄到该卖家（上游 seller_url 的做法：
      卖家通常只有一件匹配该词缀的装备 -> 点开就落在那件上）。
    ★ 注意：国服 search API **不支持按价格排序/过滤**（sort -> 400），
      所以链接里给不了价格条件 -> 玩家点开自己看价格。
    """
    import urllib.parse
    q = mk_query(category, rarity, "any", stats_and, stats_not)
    if account:
        q = seller_query(q, account)
    # ★ PoE2 的交易页路径里有 **poe2** 段（上游是 PoE1，所以它没有这一段）
    return "https://poe.game.qq.com/trade2/search/poe2/%s/%s" % (
        urllib.parse.quote(str(league or "")), query_id_of(q))



def fetch_items(query_id, ids, batch=10):
    """取回物品正文（GGG 原版物品文本）+ listing（价格/卖家/上架时间）。

    ★ 桥（trade_bridge）负责转成 GGG 的形态：GET /api/trade2/fetch/<ids>?query=<qid>
      （ids 在路径里、query 在 query string）—— 我们这里只给桥传参数。
    ★★ 实测（2026-12-05）：fetch 的 result 项 = {id, item, listing}，
      **listing 就是价格**（price{type,amount,currency} / fee / stash / indexed / account）。

    ★ 分批（每批 10 个，GGG 的 fetch 上限）：
      ★ 为什么要分批 -> **国服 search 不支持按价格过滤/排序**（sort -> 400，
        filters.price -> 请求挂起），所以价格筛选只能在客户端做 ->
        **拉回来的批次越多，价格筛选的覆盖面越大**（不然只能筛前 10 件）。
    """
    if not ids:
        return {}
    out = {}
    for _s in range(0, len(ids), max(1, batch)):
        _chunk = list(ids)[_s:_s + max(1, batch)]
        st, j = _call("/fetch", {"ids": ",".join(_chunk), "query": query_id})
        if st != 200 or not isinstance(j, dict):
            continue
        for r in (j.get("result") or []):
            it = r.get("item") or {}
            ls = r.get("listing") or {}
            pr = ls.get("price") or {}
            out[r.get("id")] = {
                "text": it.get("text"), "json": it.get("json"),
                "name": it.get("name"), "typeLine": it.get("typeLine"),
                "baseType": it.get("baseType"), "rarity": it.get("rarity"),
                "ilvl": it.get("ilvl"), "realm": it.get("realm"),
                "explicitMods": it.get("explicitMods") or [],
                "implicitMods": it.get("implicitMods") or [],
                "properties": it.get("properties") or [],
                "price": pr, "fee": ls.get("fee"),
                "stash": ls.get("stash"), "indexed": ls.get("indexed"),
                "method": ls.get("method"),
                # ★ 购买链接（同卖家去重）需要的字段
                "listing_id": ls.get("id"),
                "account": (ls.get("account") or {}).get("name") or ls.get("account"),
                "account_hash": (ls.get("account") or {}).get("hash"),
            }
    return out


# 国服交易货币 -> 崇高币（exalt）的粗略折算（★ 只用于**排序与筛选**，不用于给玩家报价格）
_CUR_ORDER = {"exalted": 1.0, "regal": 0.05, "chaos": 0.0012,
              "alch": 0.0003, "fusing": 0.0001}
# ★ 只列**确知比例**的货币（崇高币 1:1）。chance（机会币）不折算 —— 比例未查证就不猜。


def listing_exalt_value(price):
    """一口价折算成崇高币数（用于排序/筛选，不用于报价）。

    ★ 只认**一口价**（type 带 "~"）：GGG 的 listing.price.type = "~b/o" 表示一口价，
      "b/o" 是议价（价格不确定 -> 不能拿来排序）。
    """
    if not price:
        return None
    t = str(price.get("type") or "")
    if "~" not in t:
        return None
    c = price.get("currency") or ""
    k = _CUR_ORDER.get(c)
    if k is None:
        return None
    try:
        amt = float(price.get("amount") or 0)
    except Exception:
        return None
    return amt * k


def filter_priced(pairs, max_exalt=None, min_exalt=None):
    """只留**一口价**（并按崇高币数过滤）。

    ★ pairs = [(id, item), ...]（保留 id 映射）
    ★ 返回 (kept_pairs, dropped_count, dropped_negotiable)。
    """
    kept = []
    dropped = 0
    negotiable = 0
    for _id, it in (pairs or []):
        v = listing_exalt_value(it.get("price"))
        if v is None:
            if (it.get("price") or {}).get("amount"):
                negotiable += 1
            else:
                dropped += 1
            continue
        if max_exalt is not None and v > max_exalt:
            dropped += 1
            continue
        if min_exalt is not None and v < min_exalt:
            dropped += 1
            continue
        kept.append((v, _id, it))
    kept.sort(key=lambda x: x[0])
    return [(_id, it) for _v, _id, it in kept], dropped, negotiable


def dedupe_sellers(pairs):
    """同卖家去重：同一卖家只留**最便宜**的那件（上游 README 的「同卖家刷屏去重」）。

    ★ pairs = [(id, item), ...]（保留 id 映射）
    ★ 返回 (kept_pairs, removed_count)。
    """
    best = {}
    order = []
    for _id, it in (pairs or []):
        acc = it.get("account")
        if not acc:
            order.append((None, _id, it))
            continue
        if acc not in best:
            best[acc] = (_id, it)
            order.append((acc, _id, it))
        else:
            _v = listing_exalt_value(it.get("price"))
            _bv = listing_exalt_value(best[acc][1].get("price"))
            if _v is not None and (_bv is None or _v < _bv):
                best[acc] = (_id, it)
    kept = []
    removed = 0
    for acc, _id, it in order:
        if acc is None:
            kept.append((_id, it))
        elif best.get(acc) and best[acc][0] == _id:
            kept.append((_id, it))
        else:
            removed += 1
    return kept, removed
    for acc, it in order:
        if acc is None:
            kept.append(it)
        elif best.get(acc) is it:
            kept.append(it)
        else:
            removed += 1
    return kept, removed


def parse_item_text(txt):
    """解析 GGG 物品正文：Rarity / 名字 / 基底名 / 属性 / 词缀。"""
    if not txt:
        return {}
    ls = [l.rstrip() for l in txt.splitlines()]
    out = {"raw": txt}
    i = 0
    if ls and ls[0].lower().startswith("rarity:"):
        out["rarity"] = ls[0].split(":", 1)[1].strip()
        i = 1
    if i < len(ls):
        out["name"] = ls[i].strip()
        i += 1
    if i < len(ls):
        out["base"] = ls[i].strip()
        i += 1
    out["props"] = [l.strip() for l in ls[i:] if l.strip() and not l.startswith("---")]
    return out


def run_matrix(fetch=False, limit=6):
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    fp = OUT / "matrix.json"
    for lg in available_leagues():
        for cat in CATEGORIES:
            r = search(lg, cat)
            rec = {"league": lg, "category": cat, "ok": r.get("ok"),
                   "total": r.get("total"), "n": len(r.get("result") or []),
                   "error": r.get("error")}
            if fetch and r.get("ok") and r.get("result"):
                items = fetch_items(r.get("queryId"), [x["id"] for x in r["result"]][:limit])
                parsed = []
                for k, v in (items or {}).items():
                    if isinstance(v, dict) and v.get("text"):
                        parsed.append(parse_item_text(v["text"]))
                rec["items"] = parsed
            rows.append(rec)
            print("%-16s %-10s -> %s total=%s n=%s" % (lg, cat or "(全部)",
                  "200" if rec["ok"] else rec.get("status"), rec.get("total"), rec.get("n")),
                  flush=True)
            fp.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return rows


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--league", default=None,
                    help="联赛名（默认：角色当前赛季；取不到就用「永久」）")
    ap.add_argument("--category", default=None)
    ap.add_argument("--rarity", default=None)
    ap.add_argument("--status", default="any")
    ap.add_argument("--matrix", action="store_true", help="扫可用联赛 x 6 类目")
    ap.add_argument("--fetch", action="store_true", help="取回物品正文")
    ap.add_argument("--limit", type=int, default=6)
    a = ap.parse_args()
    if not a.league:
        a.league = default_league()
    if a.matrix:
        rows = run_matrix(a.fetch, a.limit)
        print("")
        print("=== 汇总 ===")
        hit = [r for r in rows if (r.get("total") or 0) > 0]
        print("有结果的组合: %d / %d" % (len(hit), len(rows)))
        for r in hit:
            print("  %-16s %-10s total=%s" % (r["league"], r["category"] or "(全部)", r["total"]))
        return 0
    r = search(a.league, a.category, a.rarity, a.status)
    if not r.get("ok"):
        print("查询失败: %s" % r.get("error"))
        return 1
    print("league=%s category=%s rarity=%s -> total=%s, 返回 %d 条"
          % (a.league, a.category or "(全部)", a.rarity or "(全部)", r.get("total"), len(r.get("result") or [])))
    if a.fetch and r.get("result"):
        items = fetch_items(r.get("queryId"), [x["id"] for x in r["result"]][:a.limit])
        for k, v in (items or {}).items():
            if isinstance(v, dict) and v.get("text"):
                p = parse_item_text(v["text"])
                print("- [%s] %s | %s" % (p.get("rarity"), p.get("name"), p.get("base")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
