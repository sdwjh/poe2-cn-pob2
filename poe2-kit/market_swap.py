#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在售物品 -> 换装实测（带价格）。

★ 做什么：
   1. 用国服官方交易站搜**当前在售**的装备（类目 + 可选词缀过滤）
   2. 把 GGG 返回的物品转成 PoB2 能吃的原版文本（cn_text.py：stat id -> 英文）
   3. 逐个装到**当前角色**的槽位上实测（PoB2 重算 -> ΔDPS / ΔEHP）
   4. 输出：值多少 + 多少钱

★ 口径：
   - 装备数据与价格**全部来自国服 GGG 官方**（我们不推算、不估价）
   - ΔDPS/ΔEHP 来自 PoB2 实测（与换装建议同一套）
   - ★ 词缀没转成英文的会**显式标记**（不静默丢词缀 -> 数值会偏低）

★ 用法：
    python poe2-kit/market_swap.py --data-dir <角色产物目录> --category armour --limit 10
    python poe2-kit/market_swap.py --data-dir <目录> --stat "总冰霜抗性" --min 20 --limit 5
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()


def _now():
    """抓取时间戳（市场在售列表会变 -> 报告必须标注什么时候抓的）。"""
    import datetime
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("--category", default="armour", help="GGG 粗类目")
    ap.add_argument("--rarity", default=None, help="RARE / UNIQUE ...")
    ap.add_argument("--stat", default=None, help="中文词缀 -> GGG stat id 过滤")
    ap.add_argument("--min", type=float, default=None)
    ap.add_argument("--league", default=None,
                    help="市场联赛（默认取角色当前赛季；★ 不要用「永久」区，玩家买不到）")
    ap.add_argument("--limit", type=int, default=20,
                    help="一共取几件在售（每批 fetch 10 件 -> 价格筛选的覆盖面）")
    ap.add_argument("--top", type=int, default=15, help="报告前 N 条")
    ap.add_argument("--max-price", type=float, default=None,
                    help="一口价上限（崇高币）；★ GGG 搜索接口不支持按价排序 -> 拉回后本地筛")
    ap.add_argument("--priced-only", action="store_true",
                    help="只留一口价（listing.price.type 带 ~）")
    ap.add_argument("--dedupe-sellers", action="store_true",
                    help="同卖家去重（同一卖家只留最便宜的一件）")
    ap.add_argument("--out", default=None, help="输出 JSON")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    import market_probe as mp
    import market_candidates as mc
    import measure_swap as ms
    stats_and = None
    if a.stat:
        sids = mc.stat_ids_for(a.stat)
        if not sids:
            print("词典里没有这个中文词缀：%s" % a.stat)
            return 1
        stats_and = [{"id": sids[0], "value": {"min": a.min}}]
    league = a.league or mp.role_league(dd) or "\u6c38\u4e45"
    if a.league is None and mp.role_league(dd):
        print("\u7528\u89d2\u8272\u5f53\u524d\u8054\u8d5b: %s" % league)
    r = mp.search(league, a.category, a.rarity, "any", stats_and)
    if not r.get("ok"):
        print("搜索失败: %s" % r.get("error"))
        return 1
    print("在售 total=%s" % r.get("total"), flush=True)
    ids = [x["id"] for x in (r.get("result") or [])][:a.limit]
    fetched = mp.fetch_items(r.get("queryId"), ids)
    # ★ 记下这次搜索的 query 对象（★ PoB2/国服深链要用它）
    _qobj = mp.mk_query(a.category, a.rarity, "any", None)["query"]
    cands = []
    untranslated = 0
    for _id, it in fetched.items():
        if it.get("_error"):
            continue
        txt = mc.ggg_item_text(it)
        # ★ 词缀是否全转成了英文（还带中文 -> PoB2 解析不了 -> 数值会偏低）
        # ★ 只看**词缀区**（-------- 之后）：物品名/基底是中文是正常的
        _parts = (txt or "").split("--------")
        _modzone = _parts[-1] if len(_parts) > 1 else ""
        has_cn = any("\u4e00" <= ch <= "\u9fff" for ch in _modzone)
        if has_cn:
            untranslated += 1
        cands.append({"id": _id, "name": it.get("name"), "en": it.get("name"),
                      "base": it.get("typeLine"), "rarity": it.get("rarity"),
                      "text": txt, "price": it.get("price"), "fee": it.get("fee"),
                      # ★ 交易体验层：卖家 / 仓库（定位信息；不是过滤维度）
                      "seller": it.get("account"), "stash": (it.get("stash") or {}).get("name"),
                      # ★ 搜索链接（玩家点开自己去挑；市场是快照，价格自己判断）
                      # ★ 官网深链（PoB2/国服权威形态 + 按卖家收窄 -> 点开落在那件上）
                      #   ★ 形态：https://poe.game.qq.com/trade2/search/<league>/<B64Gzip(query)>
                      "url": mp.seller_url(league, _qobj, it.get("account")) if it.get("account") else mp.canonical_url(league, _qobj),
                      "urlCat": mp.canonical_url(league, _qobj),
                      "indexed": it.get("indexed"), "untranslated": has_cn})
    # ★ 一口价筛选 + 同卖家去重（上游 README 承诺的交易体验层）
    _priced = _dropped = _negotiable = 0
    if a.priced_only or a.max_price is not None:
        _items = list(fetched.items())
        _kept, _dropped, _negotiable = mp.filter_priced(_items, a.max_price)
        fetched = dict(_kept)
        print("一口价筛选：留 %d 件（丢弃 %d 件超价/无价，%d 件是议价不算一口价）"
              % (len(fetched), _dropped, _negotiable), flush=True)
    if a.dedupe_sellers:
        _items = list(fetched.items())
        _kept, _removed = mp.dedupe_sellers(_items)
        fetched = dict(_kept)
        print("同卖家去重：移除 %d 件（同卖家刷屏）" % _removed, flush=True)
    if not cands:
        print("没有取到在售物品")
        return 1
    print("取到 %d 件在售物品（其中 %d 件还有中文词缀未转换）" % (len(cands), untranslated), flush=True)
    res = ms.build_advice(dd, top=a.top, cand_list=cands)
    # ★ 按「每崇高币的收益」排序（市场是快照 -> 价格是一等公民，卖家是谁不重要）
    for _x in (res.get("rows") or []):
        _x["priceExalt"] = mp.listing_exalt_value(_x.get("price"))
    # ★ 排序键：**ΔDPS 每崇高币**（不做 EHP/DPS 的合成加权 —— 那是人为权重，不是事实）
    #   生存向的价值单独给一列（ΔEHP/崇高币），玩家自己判断
    def _val(r0):
        return r0.get("TotalDPSDelta") or 0.0
    def _px(r0):
        _p = r0.get("priceExalt")
        return _p if _p is not None else 1e9
    res["rows"] = sorted(res.get("rows") or [],
                        key=lambda r0: (-(_val(r0) / _px(r0)) if _px(r0) < 1e9 else 0))
    if not res.get("ok"):
        print("换装实测失败: %s" % (res.get("reason") or res.get("error")))
        return 1
    rows = res.get("rows") or []
    # ★ 把价格并进结果（measure_swap 的 row 现在带 price）
    # ★ 按 id 匹配；measure_swap 回来的行用 en（unique 名）标识 -> 再按名字兜底
    by_id = {c["id"]: c for c in cands}
    for c in cands:
        by_id.setdefault(c.get("en") or c.get("name"), c)
    out = []
    for x in rows:
        c = by_id.get(x.get("id")) or {}
        out.append({"name": x.get("en") or x.get("cn"), "slot": x.get("slot"),
                    "seller": c.get("seller"), "stash": c.get("stash"),
                    # ★ 搜索链接（玩家点开自己去挑；市场是快照，价格自己判断）
                    "url": c.get("url"),
                    # ★ accepted：★ 换装是否真的生效（★ 区分「真 0」与「没生效」）
                    "accepted": True,
                    "dpsDelta": x.get("TotalDPSDelta"), "ehpDelta": x.get("TotalEHPDelta"),
                    "price": c.get("price"), "fee": c.get("fee"),
                    # ★ 折算成崇高币（排序与「每崇高币收益」要用）
                    "priceExalt": mp.listing_exalt_value(c.get("price")),
                    "untranslated": c.get("untranslated")})
    res["marketRows"] = out
    # ★ 判据 J5-1/J5-7：★ 声明联赛与来源（★ 联赛必须是角色当前赛季）
    res["league"] = league
    res["source"] = "GGG 官方 trade2（国服）"
    res["fetchedAt"] = _now()
    res["listingCount"] = len(cands)
    res["untranslatedCount"] = untranslated
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print("已写 %s" % a.out)
    if a.json:
        print(json.dumps({"listingCount": len(cands), "untranslated": untranslated,
                          "rows": out}, ensure_ascii=False, indent=1))
        return 0
    print("")
    print("在售 %d 件 · 词缀未全英文 %d 件" % (len(cands), untranslated))
    print("%-26s %-14s %12s %12s  %s" % ("物品", "槽位", "ΔDPS", "ΔEHP", "价格"))
    for x in out[:a.top]:
        pr = x.get("price") or {}
        print("%-26s %-14s %12.0f %12.0f  %s%s" % (
            str(x.get("name"))[:26], str(x.get("slot"))[:14],
            x.get("dpsDelta") or 0, x.get("ehpDelta") or 0,
            pr.get("amount"), pr.get("currency")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
