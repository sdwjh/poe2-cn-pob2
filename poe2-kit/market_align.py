#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""国服基底 EN<->CN 对照：用【市场在售物品】把国服中文名与 PoB2 英文名对上。

★ 为什么需要它：
   G9 的 M1 发现「我们词典里的 374 条中文基底名不在国服官方 items 里」，
   而其中 339 条 PoB2 认识 —— 更可能是【国服官方译名与我们的译名不同】。
   官方 items 端点只给中文名（entry 只有 {type: 中文}），没有英文，无法直接连；
   需要借【市场在售物品】搭桥。

★ 搭桥原理（与词缀 stat id 对照同法）：
   1) 市场 fetch 回来的 item 文本里含【国服中文基底名】
   2) unique_cn_en.json 给出【unique 中文名 -> 英文名】
   3) PoB2 的 uniqueDB 给出【unique 英文名 -> 其基底英文名】
   4) 于是：市场里某个 unique 的中文基底名  <->  该 unique 的英文基底名

★ 凭证：全部经由【用户已登录的浏览器】代跑（trade_bridge.py），工具零凭证。

用法：
    python poe2-kit/market_align.py --prepare    # 生成待查 query 派给桥
    python poe2-kit/market_align.py --build       # 解析回传结果 -> 对照表
"""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
SEARCH = DATA / "market_cn" / "search"
BRIDGE = os.environ.get("POE2_TRADE_BRIDGE") or "http://127.0.0.1:8731"


def _get(path):
    req = urllib.request.Request(BRIDGE + path, headers={"User-Agent": "poe2-cn-pob2"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read().decode("utf-8", "replace")


def _post(path, obj):
    body = json.dumps(obj).encode("utf-8")
    req = urllib.request.Request(BRIDGE + path, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8", "replace") or "{}")


def prepare(league="永久", limit=40):
    """派一批 query：按类目 + 品质，覆盖 unique/rare。"""
    cats = ["armour", "weapon", "accessory", "flask", "jewel"]
    rarities = ["unique", "rare"]
    ids = []
    n = 0
    for c in cats:
        for r in rarities:
            if n >= limit:
                break
            # ★ PoB2 权威 query 结构（见 PoB2 Classes/TradeQueryGenerator.lua:971-996）：
            #   filters.type_filters.filters.category / rarity
            #   + filters.misc_filters（mirrored）
            #   + status（在线状态）
            #   + stats 三组（weight / and / not）
            #   ★ 不是 PoE1 的扁平 stats:[{type:"and",filters:[{id:...}]}] —— 那样会 400
            q = {"query": {"filters": {
                 "type_filters": {"filters": {"category": {"option": c},
                                                "rarity": {"option": r}}},
                 "misc_filters": {"disabled": False, "filters": {"mirrored": False}}},
                 "status": {"option": "online"},
                 "stats": [{"type": "weight", "value": {"min": 1}, "filters": []},
                           {"type": "and", "filters": []},
                           {"type": "not", "filters": []}]},
             "sort": {"price": "asc"}}
            qid = "q_%s_%s_%d" % (c, r, int(time.time() * 1000))
            try:
                _post("/enqueue", {"id": qid, "game": "poe2", "league": league, "query": q})
                ids.append(qid)
                n += 1
            except Exception as e:
                print("  派活失败: %s" % str(e)[:120])
                break
    return ids


def build():
    """解析回传结果 -> base CN<->EN 对照表。"""
    if not SEARCH.is_dir():
        print("还没有回传结果（%s 不存在）" % SEARCH)
        return 1
    uq = {}
    p = DATA / "unique_cn_en.json"
    if p.is_file():
        for m in json.loads(p.read_text(encoding="utf-8")):
            if m.get("cn") and m.get("en"):
                uq[m["cn"]] = m["en"]
    en2base = {}
    p2 = DATA / "pob2_uniques_db.json"
    if p2.is_file():
        for u in (json.loads(p2.read_text(encoding="utf-8")).get("uniques") or []):
            for line in (u.get("raw") or "").splitlines():
                if line.startswith("Type: "):
                    en2base[u.get("name")] = line[6:].strip()
                    break
    cn2en = {}
    got = 0
    for f in sorted(SEARCH.glob("*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        body = j.get("body")
        if isinstance(body, str):
            try:
                body = json.loads(body)
            except Exception:
                continue
        if not isinstance(body, dict):
            continue
        for it in (body.get("result") or []):
            txt = ((it.get("item") or {}).get("text")) or ""
            if not txt:
                continue
            got += 1
            ls = [l.strip() for l in txt.splitlines() if l.strip()]
            if len(ls) < 3:
                continue
            uname = ls[1] if ls[0].startswith("Rarity") else ls[0]
            btype = ls[2] if ls[0].startswith("Rarity") else ls[1]
            en_uname = uq.get(uname)
            if not en_uname:
                continue
            en_base = en2base.get(en_uname)
            if not en_base:
                continue
            cn2en.setdefault(btype, set()).add(en_base)
    print("回传条目 %d 条，解析出基底对照 %d 个" % (got, len(cn2en)))
    out = {}
    for cn, ens in cn2en.items():
        out[cn] = list(ens)[0] if len(ens) == 1 else sorted(ens)
    op = DATA / "market_cn" / "base_align.json"
    op.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("已写 %s" % op)
    for cn in list(out)[:10]:
        print("  %s -> %s" % (cn, out[cn]))
    return 0


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--prepare", action="store_true", help="生成待查 query 并派给桥")
    ap.add_argument("--build", action="store_true", help="解析回传结果 -> 对照表")
    ap.add_argument("--league", default="永久")
    ap.add_argument("--limit", type=int, default=40)
    a = ap.parse_args()
    if a.prepare:
        try:
            print("桥状态: %s" % _get("/status"))
        except Exception as e:
            print("连不上桥：先跑 python poe2-kit/trade_bridge.py（%s）" % str(e)[:80])
            return 2
        ids = prepare(a.league, a.limit)
        print("已派 %d 个 query：%s" % (len(ids), ", ".join(ids[:6])))
        print("现在到浏览器里打开国服交易行并点『PoE2 市场』书签（点一次查一个）")
        return 0
    if a.build:
        return build()
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
