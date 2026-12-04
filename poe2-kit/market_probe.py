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


def mk_query(category=None, rarity=None, status="online"):
    """PoE2 query（结构来自 PoB2 TradeQueryGenerator.lua:971-996）。

    ★ 关键：type_filters.filters 必须是**对象**（{"category":{...},"rarity":{...}}），
      写成数组会被 GGG 拒（400 "Invalid filter group"）。
      而 stats 里的 and/not/weight 组用**数组**。
    ★ category 的取值是 PoE2 的细粒度基底类（Body Armour / Ring / One Hand Mace /
      Flask: Life / Charm …），不是 armour/weapon 这种大类。
    """
    tf = {}
    if category:
        tf["category"] = {"option": category}
    if rarity:
        tf["rarity"] = {"option": rarity}
    return {"query": {"filters": {
            "type_filters": {"filters": tf},
            "misc_filters": {"disabled": False, "filters": {"mirrored": False}}},
            "status": {"option": status},
            "stats": [{"type": "weight", "value": {"min": 1}, "filters": []},
                      {"type": "and", "filters": []},
                      {"type": "not", "filters": []}]},
            "sort": {"price": "asc"}}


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


def search(league, category=None, rarity=None, status="online"):
    st, j = _call("/search", {"league": league,
                            "query": json.dumps(mk_query(category, rarity, status), ensure_ascii=False)})
    if st != 200 or not isinstance(j, dict):
        return {"ok": False, "status": st, "error": j}
    return {"ok": True, "status": st, "queryId": j.get("id"),
            "total": j.get("total"),
            "result": [{"id": r.get("id"), "listing": r.get("listing")} for r in (j.get("result") or [])]}


def fetch_items(query_id, ids):
    """取回物品正文（GGG 原版物品文本）。"""
    if not ids:
        return {}
    st, j = _call("/fetch", {"ids": ",".join(ids[:10]), "query": query_id})
    if st != 200 or not isinstance(j, dict):
        return {"_error": j}
    out = {}
    for r in (j.get("result") or []):
        it = r.get("item") or {}
        out[r.get("id")] = {"text": it.get("text"), "json": it.get("json")}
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
    ap.add_argument("--status", default="online")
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
