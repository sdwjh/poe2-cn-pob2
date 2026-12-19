#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""部位天花板词条组合。

回答的问题：这个部位在词缀层面能堆到的上限长什么样，离现在差多远。

缺口表（slot_gap.py）是**逐族**列缺口（这个部位缺哪几条族）；
本模块是**按部位**算上限组合（3 前缀 + 3 后缀的容量约束下，
命中目标技能词条族的最优组合长什么样），然后与现有装备对照。

算法（确定性规则，不调 LLM、不做数值推算）：

  1. 从全游戏词缀索引（data/passive_nodes.json 的 item_mods）里筛出
     「该部位能出」且「命中目标技能词条族」的词缀。
     部位可行性用 PoB2 自己的规则（Classes/Item.lua:1991-2008）：
     词缀的 weightKey 撞基底的 tags，首个命中键说了算，权重大于 0 才算出。
  2. 前缀池与后缀池分开；每族按 level 排档，T1 = 该族在该部位的数值上限档。
  3. 互斥检查：同 group 的词缀不能同时取。
  4. 组合：前缀取 <= 3 条核心族各自 T1，后缀取 <= 3 条核心族各自 T1；
     次要族作为备选档。
  5. 天花板组合与当前装备**各喂一次 PoB2**，两者之差 = 离天花板多远。
     枚举阶段不逐条喂 PoB2：组合按族权重拼，PoB2 只验证天花板与当前值。

用法:
  python poe2-kit/slot_ceiling.py --data-dir <角色产物目录> --skill Eviscerate
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
PY = sys.executable

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import affix_families as af
import affix_index as ai

MAX_PREFIX = 3
MAX_SUFFIX = 3

_MODS = None
_TAGS = None


def _mods():
    """全游戏词缀条目表（带 type / level / group / keys）。"""
    global _MODS
    if _MODS is None:
        try:
            j = json.loads((DATA / "passive_nodes.json").read_text(encoding="utf-8"))
        except Exception:
            j = {}
        _MODS = j.get("item_mods") or []
    return _MODS


def _base_tags():
    """基底 -> {"type": 类型, "tags": [...]}"""
    global _TAGS
    if _TAGS is None:
        try:
            j = json.loads((DATA / "passive_nodes.json").read_text(encoding="utf-8"))
        except Exception:
            j = {}
        _TAGS = j.get("base_tags") or {}
    return _TAGS


def mod_allowed_on_base(mod, base_name, tags_map=None):
    """这条词缀能不能出现在这个基底上（PoB2 规则：首个命中 weightKey 的键说了算）。"""
    _tags = (tags_map if tags_map is not None else _base_tags()).get(str(base_name or "")) or {}
    _bt = set((_tags or {}).get("tags") or [])
    if not _bt:
        return False
    _keys = mod.get("keys") or []
    _vals = mod.get("vals") or []
    # PoB2 的规则（Classes/Item.lua:1994-1999）：weightKey 按顺序找，
    # 第一个命中基底 tags 的键说了算，取它的权重，然后就 break。
    # 所以命中键的权重是 0 时，这条词缀在这个基底上就是出不来。
    for _i, _k in enumerate(_keys):
        if _k not in _bt:
            continue
        _v = _vals[_i] if _i < len(_vals) else 0
        return _v > 0
    return False


def _flatten_ranges(text):
    # 词缀原文的数值是区间（(19-35)%、+(10-19)），
    # 匹配式里的 # 是数字占位，# 所以先把区间压成单值再匹配。
    return re.sub(r"[0-9]+(?:[.][0-9]+)?-[0-9]+(?:[.][0-9]+)?", "0", str(text or ""))


def family_for_mod(mod, index):
    # 词缀条目 -> 它命中的词条族。
    # 词缀原文的数值是区间（(19-35)%），# 先归一化成 #% 的形态，
    # 再用族的匹配式（# 是字面占位符）去对。
    _hits = []
    _txt = ai.normalize_text(mod.get("text"))
    for _fid in (index or {}):
        for _field, _rx in af._family_matchers(_fid, as_text=False):
            if _field != "en":
                continue
            if _rx.search(_txt):
                _hits.append(_fid)
                break
    return _hits
def slot_pool(base_name, families, index=None, tags_map=None):
    """某部位的候选词缀池（只留命中目标族且该部位能出的）。

    返回 {族: {"prefix": [...], "suffix": [...]}}，每池按 level 降序（T1 在前）。
    """
    idx = index if index is not None else ai.family_index()
    _tm = tags_map if tags_map is not None else _base_tags()
    out = {}
    for _mod in _mods():
        _hits = family_for_mod(_mod, idx)
        if not _hits:
            continue
        if not mod_allowed_on_base(_mod, base_name, _tm):
            continue
        for _fid in _hits:
            _slot = out.setdefault(_fid, {"prefix": [], "suffix": []})
            _rec = {"id": _mod.get("id"), "text": _mod.get("text"),
                    "level": _mod.get("level"), "group": _mod.get("group"),
                    "type": _mod.get("type")}
            if _mod.get("type") == "Prefix":
                _slot["prefix"].append(_rec)
            elif _mod.get("type") == "Suffix":
                _slot["suffix"].append(_rec)
    for _fid in out:
        out[_fid]["prefix"].sort(key=lambda r: -(r.get("level") or 0))
        out[_fid]["suffix"].sort(key=lambda r: -(r.get("level") or 0))
    return out


def _t1_of(recs):
    """池里最高档（level 最大）的那条 = T1。"""
    return recs[0] if recs else None

def build_ceiling(base_name, families, index=None, tags_map=None):
    """部位天花板组合。

    families: [{"family","name_cn","weight","pob2"}...]（来自缺口表的该线族表）
    返回 {"base", "prefix": [...], "suffix": [...], "alternates": [...], "notes": [...]}
    """
    pool = slot_pool(base_name, families, index, tags_map)
    _core = [f for f in families if (f.get("weight") or "") == "core"]
    _sec = [f for f in families if (f.get("weight") or "") != "core"]
    pre, suf, alt, notes = [], [], [], []
    _used_groups = set()

    def _pick(fam_list, slot_key, cap, used_groups):
        """从族列表里取互不冲突的最多 cap 条（每族取 T1）。"""
        got = []
        for _f in fam_list:
            if len(got) >= cap:
                break
            _p = pool.get(_f.get("family")) or {}
            _rec = _t1_of(_p.get(slot_key) or [])
            if not _rec:
                continue
            _g = _rec.get("group")
            if _g and _g in used_groups:
                notes.append("族 %s 的 %s 与已选同组（%s）互斥，换次要族" % (_f.get("family"), _rec.get("id"), _g))
                continue
            if _g:
                used_groups.add(_g)
            got.append({"family": _f.get("family"), "name_cn": _f.get("name_cn"),
                        "weight": _f.get("weight"), "pob2": _f.get("pob2"),
                        "tier": "T1", "level": _rec.get("level"),
                        "id": _rec.get("id"), "text": _rec.get("text"),
                        "group": _g})
        return got

    pre = _pick(_core, "prefix", MAX_PREFIX, _used_groups)
    suf = _pick(_core, "suffix", MAX_SUFFIX, _used_groups)
    for _f in _sec:
        _p = pool.get(_f.get("family")) or {}
        _rp = _t1_of(_p.get("prefix") or [])
        _rs = _t1_of(_p.get("suffix") or [])
        if not _rp and not _rs:
            continue
        alt.append({"family": _f.get("family"), "name_cn": _f.get("name_cn"),
                    "weight": _f.get("weight"), "pob2": _f.get("pob2"),
                    "prefix": (_rp or {}).get("text"),
                    "suffix": (_rs or {}).get("text"),
                    "prefixLevel": (_rp or {}).get("level"),
                    "suffixLevel": (_rs or {}).get("level")})
    return {"base": base_name, "prefix": pre, "suffix": suf,
            "alternates": alt, "notes": notes,
            "poolSizes": {k: {"prefix": len(v["prefix"]), "suffix": len(v["suffix"])}
                          for k, v in pool.items()}}


def current_affixes(item, index=None):
    """当前装备的词缀 -> 命中的族与档位。"""
    _texts = []
    for _k in ("explicitMods", "implicitMods"):
        for _m in (item.get(_k) or []):
            _d = _m.get("description") if isinstance(_m, dict) else None
            if _d:
                _texts.append(str(_d))
    for _r in (item.get("runeMods") or []):
        _d = _r.get("description") if isinstance(_r, dict) else None
        if _d:
            _texts.append(str(_d))
    _by_text = {}
    for _m in _mods():
        _by_text.setdefault(_m.get("text"), _m.get("level"))
    _out = []
    for _t in _texts:
        for _fid in ai.classify_text(_t):
            _out.append({"family": _fid, "text": _t, "level": _by_text.get(_t)})
    return _out


def compare(ceiling, current_hits, index=None):
    """天花板组合 vs 当前装备的逐族对照。"""
    idx = index if index is not None else ai.family_index()
    _cur = {}
    for _h in current_hits or []:
        _cur.setdefault(_h["family"], []).append(_h)
    _cov, _mis, _gap = [], [], []
    for _slot in ("prefix", "suffix"):
        for _c in ceiling.get(_slot) or []:
            _f = _c["family"]
            _hit = _cur.get(_f) or []
            if _hit:
                _best = max((_h.get("level") or 0) for _h in _hit)
                _cov.append({"family": _f, "name_cn": _c.get("name_cn"),
                             "slot": _slot, "ceilingLevel": _c.get("level"),
                             "currentLevel": _best,
                             "currentText": [h.get("text") for h in _hit]})
                if _best < (_c.get("level") or 0):
                    _gap.append({"family": _f, "name_cn": _c.get("name_cn"),
                                 "slot": _slot, "ceilingLevel": _c.get("level"),
                                 "currentLevel": _best,
                                 "tierGap": round((_c.get("level") or 0) - _best, 1)})
            else:
                _mis.append({"family": _f, "name_cn": _c.get("name_cn"),
                             "slot": _slot, "ceilingLevel": _c.get("level"),
                             "text": _c.get("text"), "pob2": _c.get("pob2")})
    _want = set(c["family"] for c in (ceiling.get("prefix") or []) + (ceiling.get("suffix") or []))
    _un = [{"family": _f, "texts": [h.get("text") for h in _v]}
           for _f, _v in _cur.items() if _f not in _want]
    return {"covered": _cov, "missing": _mis, "tierGap": _gap, "unrelated": _un}


def market_anchors(comparison, ceiling):
    """市场搜索锚：核心族清单 + 建议 T 档（中档优先，不是逐条词缀试）。"""
    out = []
    for _slot in ("prefix", "suffix"):
        for _c in ceiling.get(_slot) or []:
            _lv = _c.get("level") or 0
            _mid = max(1, round(_lv * 0.6))
            out.append({"slot": _slot, "family": _c["family"],
                        "name_cn": _c.get("name_cn"),
                        "weight": _c.get("weight"), "pob2": _c.get("pob2"),
                        "ceilingLevel": _lv,
                        "suggestedLevel": _mid,
                        "tierHint": "T%d 左右（T1 上限 %d）" % (_mid, _lv),
                        "note": "该族在 T1 档权重极低（理论天花板），市场实际对应低一档性价比"})
    return out


def apply_ceiling_to_item(item, ceiling):
    """把天花板组合的词缀写进装备条目（只改显式词缀，基底隐含不动）。

    返回新的 explicitMods 列表。
    """
    _mods = []
    for _slot in ("prefix", "suffix"):
        for _c in ceiling.get(_slot) or []:
            if _c.get("text"):
                _mods.append({"description": _c["text"], "flags": {}})
    return _mods


def _concrete(text):
    """把词缀模板里的区间落成具体数值。

    PoB2 的物品文本要具体数字，而 Data/ModItem.lua 里的词缀是区间模板。
    这里取区间上界（代表这个部位能拿到的最好一条）。
    """
    import re as _re
    return _re.sub(r"\((\d+)-(\d+)\)", lambda m: m.group(2), str(text or ""))


def ceiling_variant(char, slot, ceiling):
    """造一个「该部位换成天花板组合」的构筑变体。"""
    _chars = json.loads(json.dumps(char))
    _new = apply_ceiling_to_item(None, ceiling)
    for _e in _chars.get("equipment") or []:
        if str(_e.get("inventoryId")) == str(slot):
            _e["explicitMods"] = [{"description": _concrete(m["description"]), "flags": {}}
                                   for m in _new]
            break
    return _chars


def measure_ceiling(dd, char, slot, ceiling, tag):
    """天花板组合喂一次 PoB2，返回该部位的 DPS 与生存。

    PoB2 只验证天花板与当前值，不做逐词条枚举。
    """
    import gap_closure as gc
    try:
        _vc = ceiling_variant(char, slot, ceiling)
    except Exception as e:
        return {"ok": False, "reason": "变体构造失败: %s" % str(e)[:120]}
    _res = gc.measure(dd, _vc, "ceiling_" + tag)
    if not _res.get("ok"):
        return {"ok": False, "reason": _res.get("reason")}
    return {"ok": True, "dps": _res.get("dps"), "survival": _res.get("survival")}

def verify_all(dd, char, table, only_slots=None):
    dd = Path(dd).resolve()
    """逐部位验证天花板：天花板组合喂一次 PoB2，当前值喂一次，两者之差 = 离天花板多远。

    only_slots: 只验这些部位（默认全验）。
    """
    import gap_closure as gc
    _base = gc.baseline(dd)
    _base_dps = _base.get("dps")
    _base_surv = ((_base.get("survival") or {}).get("ws1") or {}).get("score")
    _ceilings = table.get("ceilings") or {}
    out = {}
    for _key, _cv in sorted(_ceilings.items()):
        _line, _slot = (_key.split("|", 1) + [""])[:2]
        if only_slots and _slot not in only_slots:
            continue
        _ceil = _cv.get("ceiling") or {}
        _tag = re.sub(r"[^A-Za-z0-9]+", "_", _key)
        _m = measure_ceiling(dd, char, _slot, _ceil, _tag)
        if not _m.get("ok"):
            out[_key] = {"ok": False, "reason": _m.get("reason")}
            continue
        _dps = _m.get("dps")
        _sv = ((_m.get("survival") or {}).get("ws1") or {}).get("score")
        out[_key] = {
            "ok": True,
            "baseDps": _base_dps, "ceilingDps": _dps,
            "deltaDps": round((_dps or 0) - (_base_dps or 0), 1),
            "baseSurvival": _base_surv, "ceilingSurvival": _sv,
            "deltaSurvival": round((_sv or 0) - (_base_surv or 0), 1),
            "prefixCount": len(_ceil.get("prefix") or []),
            "suffixCount": len(_ceil.get("suffix") or []),
        }
    return {"baseDps": _base_dps, "baseSurvival": _base_surv, "slots": out}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("--skill", default=None, help="目标技能")
    ap.add_argument("--out", default=None, help="输出 JSON")
    ap.add_argument("--verify", action="store_true", help="把每个部位的天花板组合喂一次 PoB2")
    a = ap.parse_args()
    import slot_gap as sg
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    char = json.loads((dd / "char_data.json").read_text(encoding="utf-8"))
    table = sg.build_gap_table(char, a.skill)
    if not table.get("ok"):
        print("缺口表没建起来：%s" % table.get("reason"))
        return 1
    idx = ai.family_index()
    # 优先用缺口表算好的 ceilings 段（★ 同一套算法，★ 避免两处漂移）
    _tbl_ceilings = table.get("ceilings") or {}
    if _tbl_ceilings:
        out = {"schema_version": "1.0", "skill": a.skill, "slots": _tbl_ceilings}
        if a.verify:
            out["verify"] = verify_all(dd, char, table)
        if a.out:
            Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
            print("已写 " + a.out)
        for _slot, _v in out["slots"].items():
            _c = _v.get("ceiling") or {}
            _cur = _v.get("current") or {}
            print("%-18s %-9s %-18s 前缀 %d 后缀 %d | 覆盖 %d 缺 %d 档差 %d" % (
                  _slot, _v.get("line", "")[:6], str(_v.get("base"))[:18],
                  len(_c.get("prefix") or []), len(_c.get("suffix") or []),
                  len(_cur.get("covered") or []), len(_cur.get("missing") or []),
                  len(_cur.get("tierGap") or [])))
        return 0
    out = {"schema_version": "1.0", "skill": a.skill, "slots": {}}
    for _line in ("output", "survival"):
        _ln = (table.get("lines") or {}).get(_line) or {}
        _fams = _ln.get("families") or []
        for _row in (_ln.get("slots") or []):
            if _row.get("kind") not in ("equip", "jewel"):
                continue
            _base = str(_row.get("base") or "")
            if not _base:
                continue
            _ceil = build_ceiling(_base, _fams, idx)
            _item = None
            for _e in (char.get("equipment") or []):
                if str(_e.get("inventoryId")) == str(_row.get("slot")):
                    _item = _e
                    break
            _hits = current_affixes(_item or {}, idx)
            _cmp = compare(_ceil, _hits, idx)
            out["slots"]["%s|%s" % (_line, _row.get("slot"))] = {
                "line": _line, "kind": _row.get("kind"), "base": _base,
                "item": _row.get("item"),
                "ceiling": _ceil, "current": _cmp,
                "marketAnchors": market_anchors(_cmp, _ceil)}
    if a.out:
        Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print("已写 " + a.out)
    for _slot, _v in out["slots"].items():
        _c = _v["ceiling"]
        print("%-18s %-9s %-18s 前缀 %d 后缀 %d | 覆盖 %d 缺 %d 档差 %d" % (
              _slot, _v["line"][:6], _v["base"][:18], len(_c["prefix"]), len(_c["suffix"]),
              len(_v["current"]["covered"]), len(_v["current"]["missing"]),
              len(_v["current"]["tierGap"])))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
