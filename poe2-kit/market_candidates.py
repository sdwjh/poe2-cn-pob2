#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""国服在售物品 -> 候选池（把市场接进换装建议）。

★ 做什么：
   1. 用**国服官方交易站**搜当前在售物品（类目 + 词缀过滤）
   2. fetch 物品正文与 **listing（价格/卖家/上架时间）**
   3. 输出成与 `data/scan/candidates.json` **同构**的候选条目（多一个 price 字段）
      -> 可以直接喂给 measure_swap.py 做「换上值多少」实测

★ 口径：
   - 物品字段全部来自 GGG 官方返回（explicitMods/implicitMods/properties…），**我们不翻译、不推算**
   - 价格原样保留 GGG 的 {type, amount, currency}（如 {"~b/o", 1, "regal"} = 1 个崇高币）
   - 词缀过滤用 **GGG 官方 stat id**（data/stat_affix_index.json 里有中文名 -> stat id）

★ 用法：
    python poe2-kit/market_candidates.py --category armour --rarity UNIQUE --limit 20 \
        --out data/market_cn/listing_candidates.json
    python poe2-kit/market_candidates.py --stat "最大生命值" --min 100 --limit 10
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def stat_ids_for(cn_text):
    """中文词缀 -> GGG 官方 stat id 列表（取自 stat_affix_index.json）。"""
    idx = _load(DATA / "stat_affix_index.json", {}) or {}
    key = str(cn_text or "").strip()
    if not key:
        return []
    out = []
    for _g, entries in idx.items():
        for e in (entries or []):
            cn = (e or {}).get("cn") or ""
            if cn and (key in cn or cn in key):
                sid = (e or {}).get("hash") or ""
                if sid:
                    out.append(sid)
    # stat_affix_index 里存的是 hash（如 stat.explicit.stat_124859000）
    return sorted(set(out))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--category", default="armour", help="GGG 粗类目（armour/weapon/accessory/jewel/gem/flask…）")
    ap.add_argument("--rarity", default=None, help="RARE / UNIQUE / NORMAL…（GGG 的写法）")
    ap.add_argument("--stat", default=None, help="中文词缀名 -> GGG stat id 过滤")
    ap.add_argument("--min", type=float, default=None, help="词缀数值下限")
    ap.add_argument("--league", default="永久", help="国服联赛 id（中文）")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    import market_probe as mp
    stats_and = None
    if a.stat:
        sids = stat_ids_for(a.stat)
        if not sids:
            print("词典里没有这个中文词缀：%s" % a.stat)
            return 1
        stats_and = [{"id": s, "value": {"min": a.min}} for s in sids[:1]]
        print("用 stat id 过滤: %s" % sids[:1])
    r = mp.search(a.league, a.category, a.rarity, "any", stats_and)
    if not r.get("ok"):
        print("搜索失败: %s" % r.get("error"))
        return 1
    print("搜索到 total=%s，取前 %d 条" % (r.get("total"), min(a.limit, 10)))
    ids = [x["id"] for x in (r.get("result") or [])][:min(a.limit, 10)]
    items = mp.fetch_items(r.get("queryId"), ids)
    out = []
    for _id, it in items.items():
        if it.get("_error"):
            continue
        out.append({
            "id": _id,
            "name": it.get("name"), "baseName": it.get("typeLine"),
            "rarity": it.get("rarity"), "ilvl": it.get("ilvl"),
            "explicitLines": [m.get("description") for m in (it.get("explicitMods") or []) if m.get("description")],
            "implicitLines": [m.get("description") for m in (it.get("implicitMods") or []) if m.get("description")],
            "price": it.get("price"), "fee": it.get("fee"),
            "stash": it.get("stash"), "indexed": it.get("indexed"),
            "source": "国服官方交易站",
        })
    print("取到 %d 件在售物品" % len(out))
    for x in out[:8]:
        pr = x.get("price") or {}
        print("  %-34s %-8s %s%s" % (str(x.get("name"))[:34], str(x.get("rarity")),
                                      pr.get("amount"), pr.get("currency")))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps({"league": a.league, "category": a.category,
                                          "items": out}, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
        print("已写 %s" % a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
