#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""市场在售珠宝 -> 换装实测（带价格）。

★ 为什么单独一个模块：
   PoB2 的 unique 库里**没有珠宝**（447 条全是装备/武器/首饰）
   -> 珠宝不能用「文本 -> Item -> 装」（PoB2 认不出 base，会在 IsItemValidForSlot 崩）
   -> 只能走 char_data 导入路径（和角色自己的珠宝一样）。

★ 价值：在售物品的词缀是**那个玩家的实际值**（确定值）
   -> 角色珠宝变体候选池里的词缀是**范围值**（(40-60)% 这种）-> Δ 不权威
   -> 用市场在售的珠宝，Δ 才是可信的。

★ 口径：物品与价格全部来自国服 GGG 官方交易站；Δ 来自 PoB2 实测。
"""

import argparse
import copy
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DATA_DIR") or (HERE / "data")).resolve()


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def base_jewel_names(char_data):
    """角色自己戴的珠宝（名字 -> 槽位 x）。"""
    out = {}
    for j in (char_data.get("jewels") or []):
        nm = (j.get("name") or "").strip()
        if nm:
            out.setdefault(nm, []).append(j.get("x"))
    return out


def build_variants(char_data, items, slot_by_name, league="\u6c38\u4e45", query_id=None):
    """市场在售珠宝 -> 变体 char_data（每个变体换掉一颗同名珠宝）。

    ★ 只替换**同款**（同 unique 名）-> 槽位类型一定匹配（不会被 PoB2 拒绝）。
    ★ 找不到同款 -> 跳过（不做「换类型」的猜测）。
    ★ 链接按**该卖家**收窄（上游 seller_url 的做法：卖家通常只有一件匹配该词缀的装备
      -> 玩家点开就落在那件上）。
    """
    out = []
    for it in items:
        cd = it.get("_char_data_item")
        if not cd:
            continue
        nm = cd.get("name")
        xs = slot_by_name.get(nm) or []
        if not xs:
            continue
        x = xs[0]
        c = copy.deepcopy(char_data)
        hit = False
        for j in c.get("jewels") or []:
            if j.get("x") == x:
                j["name"] = cd["name"]
                j["typeLine"] = cd["typeLine"]
                j["frameType"] = cd["frameType"]
                j["properties"] = cd["properties"]
                j["explicitMods"] = cd["explicitMods"]
                j["implicitMods"] = []
                hit = True
                break
        if not hit:
            continue
        out.append({"id": "mktj_%s_x%s" % (nm.replace(" ", "_"), x),
                    "name": nm, "x": x, "char_data": c,
                    "price": it.get("price"), "seller": it.get("account"),
                    "stash": (it.get("stash") or {}).get("name"),
                    "url": mp.search_url_for_query(league, query_id)})
    return out


def _now():
    """抓取时间戳（市场在售列表会变 -> 报告必须标注什么时候抓的）。"""
    import datetime
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--rarity", default="UNIQUE")
    ap.add_argument("--league", default=None,
                    help="市场联赛（默认取角色当前赛季；★ 不要用「永久」区，玩家买不到）")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    # ★ 联赛：默认用**角色当前赛季**（国服 API 的装备数据里带中文 league）
    #   ★ 不要用「永久」区 —— 那是无赛季区，玩家当前赛季买不到。
    import market_probe as mp
    league = a.league or mp.role_league(dd) or "\u6c38\u4e45"
    if a.league is None and mp.role_league(dd):
        print("\u7528\u89d2\u8272\u5f53\u524d\u8054\u8d5b: %s" % league)
    dd = Path(a.data_dir).resolve() if a.data_dir else DATA
    cd_path = dd / "char_data.json"
    if not cd_path.is_file():
        print("char_data.json 缺失: %s" % cd_path)
        return 1
    import market_probe as mp
    import market_candidates as mc
    char_data = _load(cd_path, {})
    r = mp.search(league, "jewel", a.rarity, "any", None)
    if not r.get("ok"):
        print("搜索失败: %s" % r.get("error"))
        return 1
    ids = [x["id"] for x in (r.get("result") or [])][:min(a.limit, 10)]
    fetched = mp.fetch_items(r.get("queryId"), ids)
    items = []
    skipped = 0
    for _id, it in fetched.items():
        if it.get("_error"):
            continue
        cdi = mc.char_data_item(it)
        if not cdi:
            skipped += 1
            continue
        it["_char_data_item"] = cdi
        items.append(it)
    print("在售 %d 件（映射不全跳过 %d 件）" % (len(items), skipped))
    slot_by_name = base_jewel_names(char_data)
    variants = build_variants(char_data, items, slot_by_name, league, r.get("queryId"))
    print("可换装 %d 个（角色有同款插槽）" % len(variants))
    if not variants:
        print("没有可换装的（角色没有同款珠宝插槽）")
        return 0
    # ★ 走变体扫描（char_data 路径 -> PoB2 真实导入 -> 数值权威）
    import measure_variants_batch as mvb
    import marginal_scan as ms
    structure = ms.load_structure(dd / "build_structure.json")
    idx_map = {}
    ops = []
    for v in variants:
        ops.append({"id": v["id"], "variant": {"kind": "jewel_market", "x": v["x"]},
                    "char_data": v["char_data"], "fast": False,
                    "groups": None, "needs_tree": False})
    res = mvb.run_batch(dd, ops, None)
    if res.get("error"):
        print("实测失败: %s" % res.get("error"))
        return 1
    base_rows = mvb._rows_to_list((res.get("base") or {}).get("rows"))
    base_dps = base_rows[0]["dps"] if base_rows else None
    rows = []
    by_id = {v["id"]: v for v in variants}
    for vr in (res.get("variants") or []):
        if not vr.get("ok"):
            continue
        rs = mvb._rows_to_list(vr.get("rows"))
        if not rs or base_dps is None:
            continue
        v = by_id.get(vr.get("id")) or {}
        rows.append({"id": vr.get("id"), "name": v.get("name"), "x": v.get("x"),
                     "dps": rs[0]["dps"], "dpsDelta": rs[0]["dps"] - base_dps,
                     "price": v.get("price"), "seller": v.get("seller"),
                     "stash": v.get("stash")})
    rows.sort(key=lambda x: -(x.get("dpsDelta") or 0))
    out = {"league": league, "listingCount": len(items), "skippedMapping": skipped,
           "rows": rows, "fetchedAt": _now()}
    if a.out:
        Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1),
                                encoding="utf-8")
        print("已写 %s" % a.out)
    for r0 in rows[:10]:
        pr = r0.get("price") or {}
        print("  %-24s x=%-3s dDPS=%12.1f  %s %s  卖家 %s" % (
              str(r0.get("name"))[:24], r0.get("x"), r0.get("dpsDelta") or 0,
              pr.get("amount"), pr.get("currency"), r0.get("seller")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
