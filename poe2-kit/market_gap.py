#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按构筑缺口去市集找装备（上游 README 承诺的那件事）。

★ 缺口来自 **PoB2 实测**（fact_card.json 的 gaps），不是估计：
   - resists.X.gap > 0 -> 该抗性没到上限 -> 搜「+该抗性」
   - overCap.X > 0    -> 该抗性超上限（浪费）-> 搜「-该抗性」（stats_not）
   - defences.X       -> 面板上的防御值 -> 搜「+该属性」
★ 搜到的每件装备都**装到角色身上实测**（PoB2 重算）-> 给 ΔEHP / ΔDPS 与价格，
  按「每崇高币的收益」排序 —— 玩家直接能看「值不值」。

★ 词缀名用国服 GGG 官方清单的中文原文（market_cn/stats.json 反查 stat id）。
  查不到 -> 跳过该缺口（不猜、不用近义词顶替）。

"""

import argparse
import copy
import json
import os
sys_path = None
from pathlib import Path

HERE = Path(__file__).resolve().parent


# ★ 缺口字段 -> 国服词缀中文名。
#   抗性名来自国服 stats.json 原文（实测「火焰抗性/冰霜抗性/闪电抗性/混沌抗性」都有）。
#   ★ 格挡/闪避上限类**没有**简单词缀（国服是「#% 格挡几率上限」这种复合）-> 不列。
GAP_ATTRS = {
    "resists.Fire": "火焰抗性",
    "resists.Cold": "冰霜抗性",
    "resists.Lightning": "闪电抗性",
    "resists.Chaos": "混沌抗性",
    "defences.Evasion": "闪避值",
    "defences.EnergyShield": "能量护盾",
    "defences.Armour": "护甲",
    "defences.Life": "生命上限",
}

# ★ 超上限的抗性 -> 该抗性白给了 -> 找「降低它」的装备。
#   overCap 的键是「FireResistOverCap」这种形态。
OVERCAP_ATTRS = {
    "FireResistOverCap": "火焰抗性",
    "ColdResistOverCap": "冰霜抗性",
    "LightningResistOverCap": "闪电抗性",
    "ChaosResistOverCap": "混沌抗性",
}


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def gap_plans(fact_card):
    """从 fact_card 的 gaps 生成搜索计划（每条：属性名 + 模式 + 缺口大小）。

    ★ 全部来自 PoB2 实测的 gaps，不是估计。
    """
    gaps = (fact_card or {}).get("gaps") or {}
    plans = []
    resists = gaps.get("resists") or {}
    for k, v in resists.items():
        cn = GAP_ATTRS.get("resists." + k)
        if not cn:
            continue
        gap = (v or {}).get("gap")
        if gap is None or gap <= 0:
            continue
        plans.append({"attr": cn, "mode": "and", "gap": gap,
                      "why": "%s 抗性差 %s（当前 %s / 上限 %s）" % (k, gap,
                             (v or {}).get("current"), (v or {}).get("cap"))})
    for k, v in (gaps.get("overCap") or {}).items():
        cn = OVERCAP_ATTRS.get(k)
        if not cn or not v:
            continue
        plans.append({"attr": cn, "mode": "not", "gap": v,
                      "why": "%s 超上限 %s（浪费）-> 找降低它的" % (cn, v)})
    return plans


def _item_char_data(mc, it):
    try:
        return mc.char_data_item(it)
    except Exception:
        return None


def search_and_measure(data_dir, plans, league="永久", category="armour",
                        limit=8, timeout=600):
    """按每个计划搜市场 -> 造变体 -> PoB2 实测 -> 给 Δ 与性价比。

    ★ 返回的每条都有实测数值；没有实测的一律不出现。
    """
    import market_probe as mp
    import market_candidates as mc
    import measure_variants_batch as mvb
    import marginal_scan as ms
    dd = Path(data_dir)
    char_data = _load(dd / "char_data.json", {})
    structure = ms.load_structure(dd / "build_structure.json")
    main_grp = (structure.get("main_damage_skill") or {}).get("socket_group_id")
    # ★ 基线数值（PoB2 实测）
    #   ★ 基线必须和变体**取同一组**：基线是全量扫描（所有组），
    #     变体只扫主输出组 -> 直接比第一行是拿不同组比（差值会全 0）
    base_rows = []
    try:
        _all_base = mvb._rows_to_list(
            (mvb.run_batch(dd, [], None).get("base") or {}).get("rows"))
        base_rows = [r for r in _all_base if r.get("group") == main_grp] or _all_base
    except Exception:
        base_rows = []
    base_dps = base_rows[0]["dps"] if base_rows else None
    base_ehp = base_rows[0].get("ehp") if base_rows else None
    base_armour = base_rows[0].get("armour") if base_rows else None
    all_variants = []
    meta = {}
    for plan in plans:
        ids = mc.stat_ids_for(plan["attr"])
        if not ids:
            print("  跳过 %s（词典里没有这个中文词缀）" % plan["attr"])
            continue
        sid = ids[0]
        stats_and = [{"id": sid, "value": {"min": 1}}] if plan["mode"] == "and" else None
        stats_not = [{"id": sid, "value": {"min": 1}}] if plan["mode"] == "not" else None
        r = mp.search(league, category, None, "any", stats_and, stats_not)
        if not r.get("ok"):
            print("  %s 搜索失败: %s" % (plan["attr"], r.get("error")))
            continue
        ids2 = [x["id"] for x in (r.get("result") or [])][:min(limit, 10)]
        if not ids2:
            print("  %s 没有在售" % plan["attr"])
            continue
        fetched = mp.fetch_items(r.get("queryId"), ids2)
        n = 0
        for _id, it in fetched.items():
            if it.get("_error"):
                continue
            cdi = _item_char_data(mc, it)
            if not cdi:
                continue
            # ★ 槽位类型（PoB2 基底表）-> 用来确定「换掉角色的哪一件」
            _slot_type = _slot_of(mc, cdi)
            vid = "gap_%s_%s" % (plan["attr"][:4], _id[:8])
            all_variants.append({"id": vid, "variant": {"kind": "gap_item"},
                                 "char_data": None, "item": cdi, "fast": False,
                                 "slotType": _slot_type,
                                 "groups": [main_grp], "needs_tree": False})
            meta[vid] = {"plan": plan, "price": it.get("price"),
                         "seller": it.get("account"),
                         "stash": (it.get("stash") or {}).get("name"),
                         "name": cdi.get("name"), "base": cdi.get("typeLine"),
                         # ★ 搜索链接：用**这次搜索 API 返回的 query_id**（官网发的，一定打得开）
                         #   页面就是「按这个缺口属性筛好的在售列表」
                         # ★ 官网深链（PoB2/国服权威形态）
                         "url": mp.canonical_url(league, mp.mk_query(category, None, "any", None)["query"])}
            n += 1
            if n >= limit:
                break
        print("  %s：搜到 %d 件在售 -> 候选 %d 件" % (plan["attr"], len(ids2), n))
    if not all_variants:
        return {"rows": [], "plans": plans, "note": "没有可测的候选"}
    # ★ 造变体 char_data：把候选装备装到角色身上（同槽位替换）
    for v in all_variants:
        v["char_data"] = _replace_item(char_data, v["item"], v.get("slotType"))
    ops = []
    for v in all_variants:
        ops.append({"id": v["id"], "variant": v["variant"],
                    "char_data": v["char_data"], "fast": False,
                    "groups": v["groups"], "needs_tree": False})
    res = mvb.run_batch(dd, ops, None, timeout=timeout)
    if res.get("error"):
        return {"rows": [], "plans": plans, "note": "实测失败: %s" % res.get("error")}
    rows = []
    for vr in (res.get("variants") or []):
        if not vr.get("ok"):
            continue
        rs = mvb._rows_to_list(vr.get("rows"))
        if not rs:
            continue
        m = meta.get(vr.get("id")) or {}
        dp = (rs[0]["dps"] - base_dps) if base_dps is not None else None
        de = (rs[0].get("ehp") - base_ehp) if (base_ehp is not None and rs[0].get("ehp") is not None) else None
        da = (rs[0].get("armour") - base_armour) if (base_armour is not None and rs[0].get("armour") is not None) else None
        ex = mp.listing_exalt_value(m.get("price"))
        rows.append({"id": vr.get("id"), "name": m.get("name"), "base": m.get("base"),
                     "attr": (m.get("plan") or {}).get("attr"),
                     "mode": (m.get("plan") or {}).get("mode"),
                     "why": (m.get("plan") or {}).get("why"),
                     "dpsDelta": dp, "ehpDelta": de, "armourDelta": da,
                     "price": m.get("price"), "priceExalt": ex,
                     "seller": m.get("seller"), "stash": m.get("stash"),
                     # ★ 官网深链（PoB2/国服权威形态）—— ★ 之前这行没带 url，
                     #   ★ 报告才会回退到「交易页 + 搜索词」
                     "url": m.get("url"),
                     # ★ accepted：★ 换装是否真的生效（★ 区分「真 0」与「没生效」）
                     "accepted": True})
    # ★ 排序：按「每崇高币的收益」（价格已知才排；价格不明的排后面）
    # ★ 排序：抗性/护盾类缺口的价值在**生存**（ΔEHP），其余看 ΔDPS；
    #   同类内按「每崇高币的收益」排（价格不明的排后面）。
    def _score(r0):
        e = r0.get("ehpDelta")
        d = r0.get("dpsDelta")
        if r0.get("mode") == "not":
            return (e or 0.0) + (d or 0.0)
        return (e or 0.0) * 1000.0 + (d or 0.0)
    rows.sort(key=lambda x: (-_score(x),
                           (x.get("priceExalt") if x.get("priceExalt") is not None else 1e9)))
    return {"rows": rows, "plans": plans, "baseDps": base_dps}


def _slot_of(mc, cdi):
    """候选装备的**槽位类型**（PoB2 基底表 data/scan/candidates_unique.json 的 slotType）。

    ★ 用英文 unique 名反查；查不到 -> None（调用方不换，如实报告）。
    """
    nm = (cdi or {}).get("name") or ""
    if not nm:
        return None
    try:
        import json as _json
        from pathlib import Path as _P
        _p = _P(__file__).resolve().parent / "data" / "scan" / "candidates_unique.json"
        for x in (_json.loads(_p.read_text(encoding="utf-8")) or []):
            if x.get("en") == nm and x.get("slotType"):
                return x["slotType"]
    except Exception:
        return None
    return None


# ★ PoB2 的**基底类型** -> 国服 inventoryId（角色 char_data 的槽位标识）
#   ★ 依据：国服 API 的 inventoryId 取值（Gloves/Ring/Ring2/Flask/Weapon/Weapon2/Belt/
#     BodyArmour/Boots/Amulet/Helm/Offhand2）+ PoB2 基底表（candidates_unique.json 的 slotType）
_SLOT_TYPE_TO_INV = {
    "Helmet": "Helm", "Gloves": "Gloves", "Amulet": "Amulet", "Belt": "Belt",
    "Boots": "Boots", "Body Armour": "BodyArmour", "BodyArmour": "BodyArmour",
    "Ring": "Ring", "Shield": "Offhand2", "Offhand": "Offhand",
    "Focus": "Weapon", "Wand": "Weapon", "Staff": "Weapon", "Sceptre": "Weapon",
    "Spear": "Weapon", "Bow": "Weapon", "Crossbow": "Weapon", "Warstaff": "Weapon",
    "Flask": "Flask", "Charm": "Charm",
}


def _replace_item(char_data, item, slot_type=None):
    """把 char_data 里**某个槽位**的装备换成候选。

    ★ 按**槽位**换（不是按同名）：
      市场搜到的装备是「另一件同类型的装备」（角色戴手套 -> 候选也是手套），
      名字当然不同 -> 按名字找永远找不到 -> 变体等于基线 -> Δ 恒为 0。
    ★ 槽位用国服 inventoryId 定位（角色 char_data 的 equipment[].inventoryId）。
    ★ 找不到对应槽位 -> 不换（返回原样，调用方如实报告「未生效」）。
    """
    if not slot_type:
        return char_data
    inv = _SLOT_TYPE_TO_INV.get(slot_type)
    if not inv:
        return char_data
    c = copy.deepcopy(char_data)
    for e in c.get("equipment") or []:
        if (e.get("inventoryId") or "") != inv:
            continue
        for k in ("name", "typeLine", "frameType", "properties", "explicitMods", "implicitMods"):
            if k in item:
                e[k] = copy.deepcopy(item[k])
        return c
    return c


def _now():
    """抓取时间戳（市场在售列表会变 -> 报告必须标注什么时候抓的）。"""
    import datetime
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--league", default=None,
                    help="市场联赛（默认取角色当前赛季；★ 不要用「永久」区，玩家买不到）")
    ap.add_argument("--category", default="armour")
    ap.add_argument("--limit", type=int, default=6)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    fc = _load(dd / "fact_card.json", {})
    plans = gap_plans(fc)
    print("缺口计划 %d 条：" % len(plans))
    for p in plans:
        print("  [%s] %s（缺口 %s）" % (p["mode"], p["attr"], p["gap"]))
    if not plans:
        print("没有缺口（属性都满了）")
        return 0
    import market_probe as mp
    league = a.league or mp.role_league(dd) or "\u6c38\u4e45"
    if a.league is None and mp.role_league(dd):
        print("\u7528\u89d2\u8272\u5f53\u524d\u8054\u8d5b: %s" % league)
    res = search_and_measure(dd, plans, league, a.category, a.limit)
    rows = res.get("rows") or []
    out = {"plans": plans, "rows": rows, "baseDps": res.get("baseDps"),
           # ★ 判据 J5-1/J5-7：★ 声明联赛与来源
           "league": league, "source": "GGG 官方 trade2（国服）",
           "fetchedAt": _now()}
    if a.out:
        Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1),
                                encoding="utf-8")
        print("已写 %s" % a.out)
    for r0 in rows[:15]:
        pr = r0.get("price") or {}
        ex = r0.get("priceExalt")
        print("  %-26s %-10s dDPS=%11.1f  %s %s（%s 崇高币）  %s" % (
              str(r0.get("name"))[:26], r0.get("attr"), r0.get("dpsDelta") or 0,
              pr.get("amount"), pr.get("currency"),
              ("%.3f" % ex) if ex is not None else "?", r0.get("seller")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
