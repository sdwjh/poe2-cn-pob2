#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""缺口表 -> 市场验证环节。

★ 市场不再是候选的主要来源，★ 而是缺口表产出后的验证环节：
  1. 缺口表说「这个部位缺这些词条族」，
  2. 本模块按词条族给出市场搜索计划（类目 + 中文词缀过滤），
  3. 搜到在售物品后逐件喂 PoB2 算 ΔDPS / ΔEHP。

复用的是 market_probe / market_candidates / measure_swap 三个底层模块，
★ 与 market_swap.py 的 CLI 同一条测量路径。

用法:
  python poe2-kit/gap_market.py --data-dir <角色产物目录> --skill <技能名或技能 ID> --limit 5
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import affix_index as ai
import slot_gap as sg

# ★ 角色槽位 -> GGG 粗类目（★ market_probe.mk_query 的注释写了粗类目只有这几种）
SLOT_CATEGORY = {
    "Weapon": "weapon", "Weapon2": "weapon",
    "BodyArmour": "armour", "Helm": "armour", "Gloves": "armour",
    "Boots": "armour", "Belt": "armour", "Offhand": "armour",
    "Offhand2": "armour",
    "Amulet": "accessory", "Ring": "accessory", "Ring2": "accessory",
    "Flask": "accessory",
}
JEWEL_CATEGORY = "jewel"


def _category_for(row):
    """缺口行 -> GGG 粗类目。"""
    if row.get("kind") == "jewel":
        return JEWEL_CATEGORY
    return SLOT_CATEGORY.get(row.get("slot"))


def queries(gap_table, limit_per_family=3):
    """市场搜索计划。

    ★ 输入是「天花板对照输出的族清单 + 建议 T 档」，★ 不是逐族缺口：
    ★ 天花板对照（slot_gap 的 ceilings 段）说清了每个部位该有哪些族、
    ★ 现在缺哪几条、★ 以及每条的建议档位。★ 市场按这个清单去找性价比货。
    ★ 没有天花板对照时回退到逐族缺口（★ 旧口径，★ 只作为兼容）。

    每条计划：部位 / 词条族 / 中文词缀（用于市场 stat 过滤）/ GGG 类目 / 建议档位。
    """
    out = []
    idx = ai.family_index()
    _ceilings = gap_table.get("ceilings") or {}
    if _ceilings:
        # ★ 天花板口径：★ 按部位的 marketAnchors 出发
        for _key, _cv in sorted(_ceilings.items()):
            _line, _slot = (_key.split("|", 1) + [""])[:2]
            _row = None
            for _r in ((gap_table.get("lines") or {}).get(_line) or {}).get("slots") or []:
                if str(_r.get("slot")) == str(_slot):
                    _row = _r
                    break
            if not _row:
                continue
            _cat = _category_for(_row)
            if not _cat:
                continue
            for _anc in _cv.get("marketAnchors") or []:
                _fid = _anc.get("family")
                _spec = idx.get(_fid) or {}
                _cn_texts = []
                for _st in (_spec.get("stats") or []):
                    if _st.get("cn_present") and _st.get("cn"):
                        _cn_texts.append((_st.get("cn"), _st.get("id")))
                if not _cn_texts:
                    continue
                _cn_texts = _cn_texts[:limit_per_family]
                for _cn, _sid in _cn_texts:
                    out.append({
                        "slot": _row.get("slot"),
                        "kind": _row.get("kind"),
                        "base": _row.get("base"),
                        "category": _cat,
                        "family": _fid,
                        "family_name": _anc.get("name_cn"),
                        "weight": _anc.get("weight"),
                        "pob2": _anc.get("pob2"),
                        "stat_cn": _cn,
                        "stat_id": _sid,
                        "slotKind": _anc.get("slot"),
                        "ceilingLevel": _anc.get("ceilingLevel"),
                        "suggestedLevel": _anc.get("suggestedLevel"),
                        "tierHint": _anc.get("tierHint"),
                        "ceilingTier": _anc.get("ceilingTier"),
                        "suggestedTier": _anc.get("suggestedTier"),
                        "rare": _anc.get("rare"),
                        "source": "ceiling",
                    })
        for line_key in ("output", "survival"):
            line = ((gap_table.get("lines") or {}).get(line_key) or {})
            for row in (line.get("slots") or []):
                cat = _category_for(row)
                if not cat:
                    continue
                for miss in (row.get("missing") or []):
                    fid = miss.get("family")
                    spec = idx.get(fid) or {}
                    cn_texts = []
                    for st in (spec.get("stats") or []):
                        if st.get("cn_present") and st.get("cn"):
                            cn_texts.append((st.get("cn"), st.get("id")))
                    if not cn_texts:
                        continue
                    cn_texts = cn_texts[:limit_per_family]
                    for cn, sid in cn_texts:
                        out.append({
                            "slot": row.get("slot"),
                            "kind": row.get("kind"),
                            "base": row.get("base"),
                            "category": cat,
                            "family": fid,
                            "family_name": miss.get("name_cn"),
                            "weight": miss.get("weight"),
                            "pob2": miss.get("pob2"),
                            "stat_cn": cn,
                            "stat_id": sid,
                            "source": "gap",
                        })
    # 核心族的缺口先查（core 优先），再按部位排
    _w = {"core": 0, "secondary": 1}
    out.sort(key=lambda q: (_w.get(q.get("weight"), 2), str(q.get("slot")), q.get("family")))
    return out


def verify(data_dir=None, skill=None, limit=5, top=10, only_families=None, max_queries=0):
    """缺口表 -> 市场搜索 -> 逐件换装实测。

    返回 {"ok", "queries", "measured", "note"}。
    ★ 实测失败不静默：★ 该条查询记 error，★ 其余继续。
    """
    dd = Path(data_dir).resolve() if data_dir else (HERE / "data")
    char_path = dd / "char_data.json"
    if not char_path.is_file():
        return {"ok": False, "reason": "缺 char_data.json：%s" % char_path,
                "queries": [], "measured": []}
    char = json.loads(char_path.read_text(encoding="utf-8"))
    table = sg.build_gap_table(char, skill)
    if not table.get("ok"):
        return {"ok": False, "reason": table.get("reason"), "queries": [], "measured": []}
    qs = queries(table)
    if only_families:
        qs = [q for q in qs if q.get("family") in set(only_families)]
    import market_probe as mp
    import market_candidates as mc
    import measure_swap as mswap
    league = mp.role_league(dd) or "永恒"
    measured = []
    seen = set()
    # 搜索条数上限：★ 天花板口径的查询有上百条，★ 全搜很慢（★ 一次搜索一次往返）
    _qs = qs[:max_queries] if max_queries else qs
    for q in _qs:
        _key = (q["category"], q["stat_cn"])
        if _key in seen:
            continue
        seen.add(_key)
        try:
            sids = mc.stat_ids_for(q["stat_cn"])
        except Exception as e:
            measured.append(dict(q, error="词典查词缀失败: %s" % str(e)[:80]))
            continue
        if not sids:
            measured.append(dict(q, error="词典里没有这个中文词缀"))
            continue
        try:
            r = mp.search(league, q["category"], "RARE", "any",
                          [{"id": sids[0], "value": {"min": 1}}])
            if not r.get("ok"):
                measured.append(dict(q, error="搜索失败: %s" % r.get("error")))
                continue
            ids = [x["id"] for x in (r.get("result") or [])][:limit]
            if not ids:
                measured.append(dict(q, note="在售没有带这条词缀的物品"))
                continue
            fetched = mp.fetch_items(r.get("queryId"), ids)
            cands = []
            for _id, it in fetched.items():
                if it.get("_error"):
                    continue
                txt = mc.ggg_item_text(it)
                cands.append({"id": _id, "name": it.get("name"), "en": it.get("name"),
                              "base": mc.ggg_item_base_en(it), "rarity": it.get("rarity"),
                              "text": txt, "price": it.get("price"), "fee": it.get("fee")})
            if not cands:
                measured.append(dict(q, note="取到在售物品但取不到文本"))
                continue
            res = mswap.build_advice(dd, top=top, cand_list=cands)
            rows = res.get("rows") or []
            for x in rows:
                measured.append(dict(q, item=x.get("en") or x.get("cn"),
                                     slot=x.get("slot"),
                                     dpsDelta=x.get("TotalDPSDelta"),
                                     ehpDelta=x.get("TotalEHPDelta"),
                                     accepted=x.get("accepted", True),
                                     price=(x.get("price") or {})))
        except Exception as e:
            measured.append(dict(q, error="%s: %s" % (type(e).__name__, str(e)[:100])))
    return {"ok": True, "league": league, "queries": qs, "measured": measured,
            "note": "市场是验证环节：★ 候选来源是缺口表，★ 这里只证明缺口能填、填多少"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("--skill", default=None, help="目标技能（默认结构层主输出）")
    ap.add_argument("--limit", type=int, default=5, help="每个词缀取几件在售物品")
    ap.add_argument("--top", type=int, default=10, help="每次实测取前 N 条")
    ap.add_argument("--max-queries", type=int, default=0,
                    help="★ 最多搜多少条查询（★ 0 = 全搜，★ 每条是一次网络往返）")
    ap.add_argument("--out", default=None, help="输出 JSON")
    a = ap.parse_args()
    res = verify(a.data_dir, a.skill, a.limit, a.top, max_queries=a.max_queries)
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print("已写 " + a.out)
    print("搜索计划 %d 条，实测 %d 条" % (len(res.get("queries") or []),
                                        len(res.get("measured") or [])))
    if not res.get("ok"):
        print("失败：%s" % res.get("reason"))
        return 1
    for m in (res.get("measured") or [])[:40]:
        if m.get("error"):
            print("  [%s/%s] %s -> %s" % (m.get("slot"), m.get("family"),
                                         m.get("stat_cn"), m.get("error")))
        elif m.get("item"):
            print("  [%s] %s %s  ΔDPS=%s ΔEHP=%s" % (m.get("slot"), m.get("family"),
                                                     m.get("item"), m.get("dpsDelta"),
                                                     m.get("ehpDelta")))
        else:
            print("  [%s/%s] %s -> %s" % (m.get("slot"), m.get("family"),
                                         m.get("stat_cn"), m.get("note") or ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
