#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""部位最优词条组合：在 3 前缀 + 3 后缀的容量约束下选出一组最优词缀。

与「单条族补缺」的区别：词缀位有限（3 前 + 3 后），补一条就挤掉一条，
真实换装是「用 A+B+C 换 D+E+F」，所以要按组合比，不是按单条比。

这套东西是通用框架：入口只有技能 ID / 名称，不认具体技能。

流程：

  1. 候选池：该部位可出 + 命中目标技能词条族的全部词缀（复用 slot_ceiling.slot_pool）
  2. 前后缀分开预筛：每池压到 8-10 条（按当前伤害构成加权）
  3. 组合枚举：前缀 <= 3 + 后缀 <= 3，同互斥组不同时取
  4. 组合评分：按乘区权重 × 当前伤害构成打分，不逐组合喂 PoB2
  5. 两档输出：理论天花板组合（T1 × 核心族）+ 性价比组合（中档 T、覆盖率较高）

枚举阶段不逐组合跑 PoB2：PoB2 只验证最终 top 组合、当前装备与市场候选。
"""
import json
import os
import sys
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import affix_families as af
import affix_index as ai
import slot_ceiling as sc

MAX_PREFIX = 3
MAX_SUFFIX = 3
PRE_POOL = 10
SUF_POOL = 10
RARE_COVERAGE = 0.05


def _family_table():
    return af._table()


def _elem_of(fid):
    """族 -> 元素（来自映射表，不用硬编码）。"""
    return (_family_table().get("family_element") or {}).get(fid) or "any"


def _family_weight(fid, families):
    """族权重：core 1.0，secondary 0.5。"""
    for _f in families or []:
        if _f.get("family") == fid:
            return 1.0 if (_f.get("weight") or "") == "core" else 0.5
    return 0.4


def _elem_weight(elem, profile):
    """元素权重：按当前技能的伤害构成。"""
    _els = (profile or {}).get("elements") or {}
    if elem == "any":
        return 1.0
    if elem == "elem":
        if not _els:
            return 1.0
        return round(sum(_els.values()) / max(len(_els), 1), 4)
    return float(_els.get(elem) or 0.0)


def _tier_of(recs, rec):
    """T 等编号：同族内按 level 降序。"""
    _lv = sorted(set((r.get("level") or 0) for r in recs), reverse=True)
    try:
        return _lv.index(rec.get("level") or 0) + 1
    except ValueError:
        return len(_lv) + 1


def _rec_score(rec, fid, families, profile, same_fam_levels):
    """单条词缀的评分。

    族权重 × 元素权重 × T 等系数 × 覆盖率系数。
    T 等越高数值越强，但 T1 往往覆盖率极低，所以覆盖率低要扣分。
    """
    _fw = _family_weight(fid, families)
    _ew = _elem_weight(_elem_of(fid), profile)
    _tn = _tier_of(same_fam_levels, rec)
    _tf = {1: 1.0, 2: 0.82, 3: 0.68, 4: 0.56, 5: 0.46}.get(_tn, 0.38)
    _cov = rec.get("coverage")
    _cf = 1.0
    if _cov is not None and _cov < RARE_COVERAGE:
        _cf = 0.3
    elif _cov is not None and _cov < 0.15:
        _cf = 0.75
    return round(_fw * _ew * _tf * _cf, 5)



def prescreen(base_name, families, profile, index=None, tags_map=None,
              blind=None, pre_limit=PRE_POOL, suf_limit=SUF_POOL):
    """候选池预筛：前后缀分开，各压到 8-10 条。

    返回 {"prefix": [...], "suffix": [...], "blind": [...], "poolSizes": {...}}

    ★ PoB2 盲区词缀（★ blind_spot_families 里的族）★ 单列，★ 不进组合搜索
    ★ 因为 PoB2 算不出它们的收益，★ 混进组合只会让实测失真。
    """
    _pool = sc.slot_pool(base_name, families, index, tags_map)
    _want = set(f.get("family") for f in (families or []))
    _bl = blind if blind is not None else (ai.blind_spot_families(index) or [])
    _blind_fams = set((b.get("family") or b.get("id")) for b in _bl if isinstance(b, dict))
    _blind = []
    _blind = []
    _pre = []
    _suf = []
    for _fid, _p in (_pool or {}).items():
        if _fid not in _want:
            continue
        if _fid in _blind_fams:
            for _slot_key, _dst in (("prefix", _blind), ("suffix", _blind)):
                for _rec in (_p.get(_slot_key) or []):
                    _dst.append(dict(_rec, family=_fid,
                                    familyName=(_f_name(families, _fid)),
                                    tier="T%d" % _tier_of(_p.get(_slot_key) or [], _rec)))
            continue
        for _slot_key, _dst in (("prefix", _pre), ("suffix", _suf)):
            _recs = _p.get(_slot_key) or []
            for _rec in _recs:
                _sc = _rec_score(_rec, _fid, families, profile, _recs)
                _dst.append(dict(_rec, family=_fid, familyName=_f_name(families, _fid),
                                 tier="T%d" % _tier_of(_recs, _rec),
                                 score=_sc, slotKind=_slot_key))
    _pre.sort(key=lambda r: (-(r.get("score") or 0), r.get("family") or "", r.get("text") or ""))
    _suf.sort(key=lambda r: (-(r.get("score") or 0), r.get("family") or "", r.get("text") or ""))
    # ★ 同一族只留评分最高的一条（★ 组合里同族重复没意义）
    _pre = _dedupe_family(_pre)[:pre_limit]
    _suf = _dedupe_family(_suf)[:suf_limit]
    return {"prefix": _pre, "suffix": _suf, "blind": _blind,
            "poolSizes": {k: len(v) for k, v in (_pool or {}).items()}}


def _f_name(families, fid):
    for _f in families or []:
        if _f.get("family") == fid:
            return _f.get("name_cn") or fid
    return fid


def _dedupe_family(recs):
    """同一族只留评分最高的一条。"""
    _seen = set()
    _out = []
    for _r in recs:
        _f = _r.get("family")
        if _f in _seen:
            continue
        _seen.add(_f)
        _out.append(_r)
    return _out


def _groups_conflict(items):
    """组合内是否有互斥组冲突。"""
    _g = set()
    for _it in items:
        _grp = _it.get("group")
        if _grp:
            if _grp in _g:
                return True
            _g.add(_grp)
    return False


def _combos_of(pool, cap):
    """池里选 <= cap 条的所有组合（★ 按条数从多到少）。"""
    _out = []
    for _k in range(min(cap, len(pool)), -1, -1):
        for _c in combinations(pool, _k):
            _out.append(list(_c))
    return _out


def score_combo(pre_items, suf_items):
    """组合评分：★ 各条评分之和（★ 乘区在同一乘区内是乘法，★ 所以这是排序近似，★ 最终由 PoB2 实测确认）。"""
    _s = 0.0
    for _it in list(pre_items) + list(suf_items):
        _s += _it.get("score") or 0.0
    return round(_s, 5)


def enumerate_combos(pre_pool, suf_pool, max_pre=MAX_PREFIX, max_suf=MAX_SUFFIX,
                    top_pre=4, top_suf=4, final_top=5):
    """枚举可行组合。

    ★ 前缀组合与后缀组合**分别**打分排序（★ 乘区可加的近似），
    ★ 再交叉取候选（★ 这就是「前缀组合分 + 后缀组合分分别缓存」的增量思路），
    ★ ★ 组合数不会爆炸：★ 前缀池 10 条 -> 176 个组合，★ 后缀同样。
    """
    _pre_c = _combos_of(pre_pool, max_pre)
    _suf_c = _combos_of(suf_pool, max_suf)
    for _c in _pre_c:
        _c.append({"comboScore": score_combo(_c, []), "kind": "comboScore"})
    for _c in _suf_c:
        _c.append({"comboScore": score_combo([], _c), "kind": "comboScore"})
    _pre_c.sort(key=lambda c: -(c[-1].get("comboScore") or 0))
    _suf_c.sort(key=lambda c: -(c[-1].get("comboScore") or 0))
    _pre_top = _pre_c[:top_pre]
    _suf_top = _suf_c[:top_suf]
    _out = []
    for _pc in _pre_top:
        for _sc in _suf_top:
            _items = [x for x in _pc if x.get("kind") != "comboScore"] + \
                     [x for x in _sc if x.get("kind") != "comboScore"]
            if _groups_conflict(_items):
                continue
            _out.append({
                "prefix": [x for x in _pc if x.get("kind") != "comboScore"],
                "suffix": [x for x in _sc if x.get("kind") != "comboScore"],
                "score": round((_pc[-1].get("comboScore") or 0) + (_sc[-1].get("comboScore") or 0), 5),
            })
    _out.sort(key=lambda c: -(c.get("score") or 0))
    return _out[:final_top], len(_pre_c), len(_suf_c)



def split_current(item, families, index=None, pool=None):
    """当前装备的词缀 -> 逐条分类：该留 / 该换（废词缀）。

    ★ 判据：★ 命中天花板组合核心族的词缀 => 该留；
    ★ 命中目标技能词条族但不在最优组合里 => 可换；
    ★ 完全不命中目标族 => 废词缀（★ 占位，★ 换掉它不亏）。
    """
    _idx = index if index is not None else ai.family_index()
    _keep_fams = set()
    _want_fams = set(f.get("family") for f in (families or []))
    _hits = sc.current_affixes(item or {}, _idx, (pool or {}).get("pool"))
    _by_fam = {}
    for _h in _hits:
        _by_fam.setdefault(_h["family"], []).append(_h)
    _rows = []
    for _m in (item or {}).get("explicitMods") or []:
        _d = _m.get("description") if isinstance(_m, dict) else None
        if not _d:
            continue
        _fams = ai.classify_text(_d)
        _role = "废词缀"
        _why = "不命中目标技能的任何词条族，占着词缀位"
        if _fams:
            _role = "可换"
            _why = "命中 %s，但不在最优组合里" % "、".join(_fams)
            for _f in _fams:
                if _f in _want_fams:
                    _role = "该留"
                    _why = "命中目标族 %s" % _f
                    _keep_fams.add(_f)
        _rows.append({"text": str(_d), "families": list(_fams),
                      "role": _role, "why": _why})
    for _k in ("implicitMods", "runeMods"):
        for _m in (item or {}).get(_k) or []:
            _d = _m.get("description") if isinstance(_m, dict) else None
            if _d:
                _rows.append({"text": str(_d), "families": [], "role": "基底隐含",
                              "why": "基底隐含，★ 整件换会丢，★ add 语义保留"})
    return _rows


def combo_to_text(combo):
    """组合 -> 可读文本。"""
    return {"prefix": [x.get("text") for x in combo.get("prefix") or []],
            "suffix": [x.get("text") for x in combo.get("suffix") or []]}


def pick_two_tiers(combos, best=None):
    """两档组合：理论天花板 + 性价比。

    理论天花板：★ 分数最高且各条尽量是 T1 的；
    性价比：★ 覆盖率较高（T2/T3）且分数接近天花板的。
    """
    if not combos:
        return {"theoretical": None, "value": None}
    _theo = combos[0]
    # ★ 性价比：★ 覆盖率均值更高，★ 分数不低于天花板的 70%
    _cands = []
    for _c in combos:
        _items = list(_c.get("prefix") or []) + list(_c.get("suffix") or [])
        if not _items:
            continue
        _covs = [x.get("coverage") for x in _items if x.get("coverage") is not None]
        _avg = (sum(_covs) / len(_covs)) if _covs else 0.0
        _cands.append((_avg, _c))
    _cands.sort(key=lambda x: (-(x[0] or 0), -(x[1].get("score") or 0)))
    _value = None
    for _avg, _c in _cands:
        if (_c.get("score") or 0) >= (_theo.get("score") or 0) * 0.7:
            _value = dict(_c, avgCoverage=round(_avg, 4))
            break
    if _value is None and _cands:
        _value = dict(_cands[0][1], avgCoverage=round(_cands[0][0], 4))
    _theo2 = dict(_theo)
    _items = list(_theo.get("prefix") or []) + list(_theo.get("suffix") or [])
    _covs = [x.get("coverage") for x in _items if x.get("coverage") is not None]
    _theo2["avgCoverage"] = round((sum(_covs) / len(_covs)) if _covs else 0.0, 4)
    return {"theoretical": _theo2, "value": _value}


def combo_anchor(combo):
    """组合级市场搜索锚：★ 核心族清单 + 建议 T 档。"""
    _out = []
    for _it in list(combo.get("prefix") or []) + list(combo.get("suffix") or []):
        _out.append({"family": _it.get("family"), "familyName": _it.get("familyName"),
                     "slotKind": _it.get("slotKind"), "tier": _it.get("tier"),
                     "coverage": _it.get("coverage"), "rare": _it.get("coverage") is not None
                     and _it.get("coverage") < RARE_COVERAGE,
                     "text": _it.get("text")})
    return _out
