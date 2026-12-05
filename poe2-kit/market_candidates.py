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


def _base_en():
    """中文基底 -> 英文基底（1766 条，data/base_cn_en_full.json）。"""
    try:
        b = _load(DATA / "base_cn_en_full.json", []) or []
    except Exception:
        b = []
    out = {}
    for x in b:
        if isinstance(x, dict) and x.get("cn") and x.get("en"):
            out[str(x["cn"]).strip()] = str(x["en"]).strip()
    return out


def ggg_item_text(it):
    """把国服 GGG 返回的 item JSON -> **GGG 原版物品文本**（PoB2 的 ParseRaw 直接吃）。

    ★ 格式（GGG 原版）：
      Rarity / 名字 / 基底 / Item Level / -------- / 属性行 / -------- / 词缀行
    ★ 基底与 stat 名**本来就是英文**（GGG 官方返回），所以属性行不用翻译。
    ★ **词缀行是中文** -> 用 explicitMods[].hash（GGG 的 stat id）走 cn_text.affix_to_en：
      1) stat id -> 我们的词典（GGG 原版措辞）
      2) 词典没有 -> PoB2 自己的英文措辞（PoB2 能解析）
      3) 都不行 -> **保留中文并标记**（不静默丢词缀）
    """
    import cn_text
    ls = []
    ls.append("Rarity: %s" % (it.get("rarity") or "NORMAL"))
    nm = (it.get("name") or "").strip()
    bl = (it.get("baseType") or it.get("typeLine") or "").strip()
    # ★ 基底名也要英文（PoB2 按基底名匹配）；国服返回的是中文
    bl = _base_en().get(bl, bl)
    if nm:
        ls.append(nm)
    if bl:
        ls.append(bl)
    if it.get("ilvl"):
        ls.append("Item Level: %s" % it["ilvl"])
    props = it.get("properties") or []
    if props:
        ls.append("--------")
        for pr in props:
            pn = (pr.get("name") or "").strip()
            vals = pr.get("values") or []
            vs = []
            for v in vals:
                if isinstance(v, list) and v:
                    vs.append(str(v[0]))
                elif v is not None:
                    vs.append(str(v))
            if pn and vs:
                # ★ 属性行也要英文（GGG 本地化把 stat 名写成 [Stat|中文]）
                _pe, _perr = cn_text.prop_to_en("%s: %s" % (pn, ", ".join(vs)))
                ls.append(_pe if _pe else ("%s: %s" % (pn, ", ".join(vs))))
    ex = it.get("explicitMods") or []
    im = it.get("implicitMods") or []
    conv = []
    for m in list(im) + list(ex):
        d = (m or {}).get("description")
        if not d:
            continue
        en, note = cn_text.affix_to_en(d, stat_hash=(m or {}).get("hash"))
        conv.append(en if en else d)
    if conv:
        ls.append("--------")
        ls.extend(conv)
    return "\n".join(ls)


def stat_ids_for(cn_text):
    """中文词缀 -> GGG 官方 stat id 列表（**按贴合度排序**）。

    ★ 从国服 GGG 官方 stats 清单反查（data/market_cn/stats.json）：
      官方清单 = {"result":[{"id":"pseudo","entries":[{"id":…,"text":中文}]}]}
    ★ 排序：**完全相等优先** -> 类型优先级（explicit > crafted > …）-> 文本短优先。
      （否则「生命上限」会匹配到 103 个变体，不知道该用哪个）
    """
    stats = _load(DATA / "market_cn" / "stats.json", {}) or {}
    key = str(cn_text or "").strip()
    if not key:
        return []
    hits = []
    for grp in (stats.get("result") or []):
        for e in (grp.get("entries") or []):
            txt = str(e.get("text") or "").strip()
            sid = e.get("id")
            if not txt or not sid:
                continue
            if txt == key:
                hits.append((0, len(txt), sid))
            elif key in txt or txt in key:
                hits.append((1, len(txt), sid))
    def _rank(h):
        exact, ln, sid = h
        t = sid.split(".")[0]
        tr = _TYPE_RANK.index(t) if t in _TYPE_RANK else 99
        return (exact, tr, ln, sid)
    return [h[2] for h in sorted(hits, key=_rank)]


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
            "text": ggg_item_text(it),
            "json": it.get("json"),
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
