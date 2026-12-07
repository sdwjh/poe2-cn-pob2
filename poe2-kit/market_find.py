#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Find DPS-upgrading gear that is ACTUALLY for sale on the CN market (and measure it).

Why not use the unique template:
  Unique mods are fixed, but rare item mods differ per player;
  and what the player buys IS the seller's copy -> its mods are the ones that apply.
  So we use the real listing mods to compute dDPS.

Flow:
  stat -> GGG stat id -> market search -> fetch listing
  -> restore to GGG original text -> swap the matching slot -> PoB2 recompute -> dDPS
  -> sort by dDPS -> report seller + stash + price + trade page search term.

Everything (items, prices) comes from the CN GGG official trade API;
dDPS comes from PoB2 measurement.
"""
import argparse
import copy
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def base_slot_type(base_en):
    """English base name -> PoB2 slot type (data/pob2_bases_order.json groups by slot)."""
    bo = _load(HERE / "data" / "pob2_bases_order.json", {}) or {}
    for _slot, _info in bo.items():
        if base_en in (_info.get("names") or []):
            return _slot
    return None


# PoB2 slot type -> CN inventoryId (the slot key in the character char_data)
SLOT_TYPE_TO_INV = {
    "body": "BodyArmour", "helmet": "Helm", "helm": "Helm", "gloves": "Gloves",
    "boots": "Boots", "belt": "Belt", "amulet": "Amulet", "ring": "Ring",
    "weapon": "Weapon", "shield": "Offhand2", "focus": "Weapon", "wand": "Weapon",
    "staff": "Weapon", "sceptre": "Weapon", "spear": "Weapon", "bow": "Weapon",
    "crossbow": "Weapon", "claw": "Weapon", "axe": "Weapon", "sword": "Weapon",
    "dagger": "Weapon", "mace": "Weapon", "quarterstaff": "Weapon", "warstaff": "Weapon",
    "flask": "Flask", "charm": "Charm",
}


def _now():
    """抓取时间戳（市场在售列表会变 -> 报告必须标注什么时候抓的）。"""
    import datetime
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--category", default="accessory")
    ap.add_argument("--stat", default=None,
                    help="CN affix text to filter by (omit = no filter, measure all fetched)")
    ap.add_argument("--slot", default=None)
    ap.add_argument("--name", default=None,
                    help="exact CN item name (GGGs name filter is a STRING; CN accepts CN names only)")
    ap.add_argument("--jewel-x", type=int, default=None,
                    help="replace the jewel at this x index (char_data jewels[].x)")
    ap.add_argument("--rarity", default=None)
    ap.add_argument("--limit", type=int, default=8, help="how many to MEASURE")
    ap.add_argument("--scan", type=int, default=40, help="how many listings to fetch")
    ap.add_argument("--league", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    import market_probe as mp
    import market_candidates as mc
    league = a.league or mp.role_league(dd) or "\u6c38\u4e45"
    print("league: %s" % league)
    _stats_and = None
    if a.stat:
        ids = mc.stat_ids_for(a.stat)
        if not ids:
            print("no stat id for: %s" % a.stat)
            return 1
        _stats_and = [{"id": ids[0], "value": {"min": 1}}]
        print("stat id: %s" % ids[0])
    # ★ name 过滤：国服用**中文名**（★ 英文名 -> 400 Unknown item name）
    r = mp.search(league, a.category, a.rarity, "any", _stats_and, name=a.name)
    if not r.get("ok"):
        print("search failed: %s" % r.get("error"))
        return 1
    # ★ 多拉几批：accessory 类目混了项链/腰带/戒指 -> 一批 10 件里戒指只占 1~2 件
    _n = min(60, max(a.scan, 20))
    ids2 = [x["id"] for x in (r.get("result") or [])][:_n]
    print("total=%s -> fetch %d" % (r.get("total"), len(ids2)))
    fetched = mp.fetch_items(r.get("queryId"), ids2)
    # ★ 记下这次搜索用的 query 对象（★ 生成官网深链要用它：PoB2/国服形态）
    _qobj = mp.mk_query(a.category, a.rarity, "any", _stats_and, name=a.name)["query"]
    base = _load(dd / "char_data.json", {})
    cands = []
    for _id, it in fetched.items():
        if it.get("_error"):
            continue
        cdi = mc.char_data_item(it)
        if not cdi:
            continue
        _st = base_slot_type(cdi.get("typeLine") or "")
        if a.slot and (_st or "") != a.slot:
            continue
        c = copy.deepcopy(base)
        _inv = None
        if a.jewel_x is not None:
            # ★ 珠宝：char_data 的 jewels[].x（插槽下标）
            _hit = False
            for _j in c.get("jewels") or []:
                if _j.get("x") == a.jewel_x:
                    _j["name"] = cdi.get("name")
                    _j["typeLine"] = cdi.get("typeLine")
                    _j["frameType"] = cdi.get("frameType")
                    _j["properties"] = cdi.get("properties")
                    _j["explicitMods"] = cdi.get("explicitMods")
                    _j["implicitMods"] = []
                    _hit = True
                    break
            if not _hit:
                continue
            _inv = "Jewel x=%s" % a.jewel_x
        else:
            # ★ 装备：char_data 的 equipment[].inventoryId
            _inv = SLOT_TYPE_TO_INV.get(_st or "")
            if not _inv:
                continue
            _has = False
            for e in base.get("equipment") or []:
                if (e.get("inventoryId") or "") == _inv:
                    _has = True
                    break
            if not _has:
                continue
            for e in c.get("equipment") or []:
                if (e.get("inventoryId") or "") == _inv:
                    for k in ("name", "typeLine", "frameType", "properties", "explicitMods", "implicitMods"):
                        if k in cdi:
                            e[k] = copy.deepcopy(cdi[k])
                    break
        # ★ replaced: 替换**真的发生**了吗（基底类型不匹配 -> 槽位找不到 -> 没换 -> Δ 恒 0）
        _replaced = False
        for e in c.get("equipment") or []:
            if (e.get("inventoryId") or "") == _inv and e.get("name") == cdi.get("name"):
                _replaced = True
                break
        if not _replaced:
            for _j in c.get("jewels") or []:
                if _j.get("x") == a.jewel_x and _j.get("name") == cdi.get("name"):
                    _replaced = True
                    break
        cands.append({"id": "mkt_%s" % _id[:10],
                      "name": cdi.get("name"), "base": cdi.get("typeLine"),
                      "char_data": c, "slotType": _st, "inv": _inv,
                      "price": it.get("price"), "seller": it.get("account"),
                      "stash": (it.get("stash") or {}).get("name"),
                      "ilvl": it.get("ilvl"), "rarity": it.get("rarity"),
                      "mods": [m.get("description") for m in (it.get("explicitMods") or [])],
                      # ★ 官网深链（PoB2/国服权威形态 + 按卖家收窄 -> 点开就落在那件上）
                      "url": mp.seller_url(league, _qobj, it.get("account")) if it.get("account") else mp.canonical_url(league, _qobj),
                      "replaced": _replaced,
                      "text": mc.ggg_item_text(it)})
    print("candidates: %d" % len(cands))
    if not cands:
        return 0
    import measure_variants_batch as mvb
    import marginal_scan as ms
    structure = ms.load_structure(dd / "build_structure.json")
    _grp = (structure.get("main_damage_skill") or {}).get("socket_group_id")
    _base_rows = mvb._rows_to_list((mvb.run_batch(dd, [], None).get("base") or {}).get("rows"))
    _base = [r for r in _base_rows if r.get("group") == _grp] or _base_rows
    _bdps = _base[0]["dps"] if _base else None
    _behp = _base[0].get("ehp") if _base else None
    _ops = []
    for _c in cands:
        _ops.append({"id": _c["id"], "variant": {"kind": "market_find"},
                     "char_data": _c["char_data"], "fast": False,
                     "groups": [_grp], "needs_tree": False})
    _res = mvb.run_batch(dd, _ops, None)
    if _res.get("error"):
        print("measure failed: %s" % _res.get("error"))
        return 1
    _rows = []
    _by = {c["id"]: c for c in cands}
    for _vr in (_res.get("variants") or []):
        if not _vr.get("ok"):
            continue
        _rs = mvb._rows_to_list(_vr.get("rows"))
        if not _rs:
            continue
        _c = _by.get(_vr.get("id")) or {}
        _rows.append({"name": _c.get("name"), "base": _c.get("base"),
                      "rarity": _c.get("rarity"), "ilvl": _c.get("ilvl"),
                      "mods": _c.get("mods"), "slot": _c.get("inv"),
                      # ★ accepted：替换**真的生效**了吗（★ 区分「真 0」与「没生效」）
                      "accepted": bool(_c.get("replaced")),
                      "acceptedReason": ("" if _c.get("replaced") else
                                        "基底类型与槽位不匹配 -> PoB2 未接受 -> Δ 不代表效果"),
                      "url": _c.get("url"),
                      "dps": _rs[0]["dps"], "ehp": _rs[0].get("ehp"),
                      "rarity": _c.get("rarity"), "ilvl": _c.get("ilvl"),
                      "mods": _c.get("mods"), "slot": _c.get("inv"),
                      "dps": _rs[0]["dps"], "ehp": _rs[0].get("ehp"),
                      "dpsDelta": (_rs[0]["dps"] - _bdps) if _bdps is not None else None,
                      "ehpDelta": ((_rs[0].get("ehp") or 0) - (_behp or 0)) if _behp is not None else None,
                      "price": _c.get("price"), "seller": _c.get("seller"),
                      "stash": _c.get("stash"), "text": _c.get("text")})
    _rows.sort(key=lambda x: -(x.get("dpsDelta") or 0))
    # ★ 全 0 时必须说明原因（★ 区分「真 0」与「没生效」——判据 J5-3）
    _zero_reason = ""
    if _rows and all(abs(x.get("dpsDelta") or 0) < 1e-9 for x in _rows):
        _n_rej = sum(1 for x in _rows if not x.get("accepted"))
        _zero_reason = ("%d/%d 件未被 PoB2 接受（基底类型与槽位不匹配）" % (_n_rej, len(_rows))) if _n_rej else "全部已生效 -> 该槽位对主输出技能无贡献（实测 ΔDPS=0）"
    _out = {"league": league, "stat": a.stat, "slot": a.slot,
            "source": "GGG 官方 trade2（国服）", "fetchedAt": _now(),
            # ★ 未折算的币种（★ 比例未查证 -> 不折算，★ 判据 J5-4 的第二分支）
            "unconvertedCurrency": {c: True for c in sorted(set(
                str((r.get("price") or {}).get("currency") or "") for r in _rows
            )) if c and c not in ("exalted", "regal", "chaos")},
            "zeroReason": _zero_reason,
            "baseDps": _bdps, "baseEhp": _behp, "rows": _rows}
    if a.out:
        Path(a.out).write_text(json.dumps(_out, ensure_ascii=False, indent=1), encoding="utf-8")
        print("wrote %s" % a.out)
        # ★ 产出后**自动跑一遍判据**（自证：★ 这一批市场数据是否满足 J5-*）
        import subprocess as _sp
        _cm = _sp.run([sys.executable, str(Path(__file__).resolve().parent / "check_market.py"),
                      "--data-dir", str(dd), "--json"], capture_output=True, text=True,
                     encoding="utf-8")
        try:
            _cj = json.loads(_cm.stdout or "{}")
            _bi = [i for i in (_cj.get("items") or []) if not i.get("pass")]
            print("market 判据: %d 项，%d 项红" % (len(_cj.get("items") or []), len(_bi)))
            for _i in _bi:
                print("   FAIL %s %s" % (_i.get("tag"), _i.get("label")))
        except Exception:
            pass
    for _r0 in _rows[:10]:
        _pr0 = _r0.get("price") or {}
        print("  %-24s %-10s dDPS=%11.1f dEHP=%9.1f  %s %s  %s" % (
              str(_r0.get("name"))[:24], str(_r0.get("slot"))[:10],
              _r0.get("dpsDelta") or 0, _r0.get("ehpDelta") or 0,
              _pr0.get("amount"), _pr0.get("currency"),
              _r0.get("seller") or "-"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
