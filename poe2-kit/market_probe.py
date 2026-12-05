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

LEAGUES = ["周年庆巅峰挑战", "永久", "奥杜尔秘符"]
CATEGORIES = [None, "armour", "weapon", "accessory", "flask", "jewel"]


def mk_query(category=None, rarity=None, status="any", stats_and=None, stats_not=None):
    """PoE2 search query。
    ★★ 实测（2026-12-05，国服 + 真实会话）：
       - status 必须是 "any"（用 "online" 会 200 但**静默返回 0 条**）
       - **不能带 "sort" 键** -> 400 "Unknown or invalid top-level filter: sort"
       - category 必须是 GGG 粗类目 -> 细粒度基底会 400 "Unknown category"
       - 正确形态：total=10000 / result=100  ★ 市场搜索打通了


    ★ 结构（实测 2026-12-05）：
      - type_filters.filters 必须是**对象**（数组 -> 400 "Invalid filter group"）
      - status 用 GGG 认可的值（"any" -> 400）
      - stats 里 and/not/weight 三组用**数组**

    ★★ category 的取值 = **GGG 的粗类目**（armour / weapon / accessory / jewel / gem …），
       **不是** PoB2 的细粒度基底类。
       实测：category="Body Armour" -> HTTP 400 {"error":{"code":2,"message":"Unknown category"}}；
             category="armour" -> HTTP 200（查询被接受）。
       ★ 原因：GGG 的交易搜索只支持「类目 + 词缀」，**不支持按基底类搜**
         （官方交易站也是这样：类目是 armou/weapon/…，词缀用 stat 过滤）。
       ★ 词缀过滤用 GGG 的官方 stat id（见 data/stat_affix_index.json）。
    """
    tf = {}
    if category:
        tf["category"] = {"option": category}
    if rarity:
        tf["rarity"] = {"option": rarity}
    stats = [{"type": "weight", "value": {"min": 1}, "filters": []},
              {"type": "and", "filters": list(stats_and or [])},
              {"type": "not", "filters": list(stats_not or [])}]
    return {"query": {"filters": {
            "type_filters": {"filters": tf},
            "misc_filters": {"disabled": False, "filters": {"mirrored": False}}},
            "status": {"option": status},
            "stats": stats}}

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


def search(league, category=None, rarity=None, status="any", stats_and=None, stats_not=None):
    """搜国服在售物品。

    ★★ 实测（2026-12-05）：result 是**物品 id 的字符串列表**（不是 [{"id":…,"listing":…}] 对象），
       顶层键 = id / complexity / result / total。
    """
    st, j = _call("/search", {"league": league,
                            "query": json.dumps(mk_query(category, rarity, status, stats_and, stats_not),
                                               ensure_ascii=False)})
    if st != 200 or not isinstance(j, dict):
        return {"ok": False, "status": st, "error": j}
    ids = [r for r in (j.get("result") or []) if isinstance(r, str)]
    return {"ok": True, "status": st, "queryId": j.get("id"),
            "total": j.get("total"), "result": [{"id": r} for r in ids]}


def fetch_items(query_id, ids):
    """取回物品正文（GGG 原版物品文本）+ listing（价格/卖家/上架时间）。

    ★ 桥（trade_bridge）负责转成 GGG 的形态：GET /api/trade2/fetch/<ids>?query=<qid>
      （ids 在路径里、query 在 query string）—— 我们这里只给桥传参数。
    ★★ 实测（2026-12-05）：fetch 的 result 项 = {id, item, listing}，
      **listing 就是价格**（price{type,amount,currency} / fee / stash / indexed / account）。
    """
    if not ids:
        return {}
    st, j = _call("/fetch", {"ids": ",".join(ids[:10]), "query": query_id})
    if st != 200 or not isinstance(j, dict):
        return {"_error": j}
    out = {}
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
        }
    return out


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
    for lg in LEAGUES:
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
    ap.add_argument("--league", default="周年庆巅峰挑战")
    ap.add_argument("--category", default=None)
    ap.add_argument("--rarity", default=None)
    ap.add_argument("--status", default="any")
    ap.add_argument("--matrix", action="store_true", help="扫 3 联赛 x 6 类目")
    ap.add_argument("--fetch", action="store_true", help="取回物品正文")
    ap.add_argument("--limit", type=int, default=6)
    a = ap.parse_args()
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
