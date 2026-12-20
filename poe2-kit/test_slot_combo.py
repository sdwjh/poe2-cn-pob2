#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""部位最优词条组合的测试。

★ 入口只有技能 ID / 名称，★ 不认具体技能（★ 硬编码检查在 test_slot_ceiling.py 的 K21.9）。
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

PASS = 0
FAIL = 0
SKIP = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s  %s" % (name, detail))


def skip(name, why):
    global SKIP
    SKIP += 1
    print("SKIP %s  %s" % (name, why))


ROLE = None
CHAR = None


def _load():
    global ROLE, CHAR
    for _cand in (HERE / "data" / "roles",):
        if not _cand.is_dir():
            continue
        for _d in sorted(_cand.iterdir()):
            if (_d / "char_data.json").is_file():
                ROLE = _d
                break
        if ROLE:
            break
    if ROLE:
        CHAR = json.loads((ROLE / "char_data.json").read_text(encoding="utf-8"))


def test_module():
    print("T-C1 组合模块接口")
    import slot_combo as sco
    for _fn in ("prescreen", "enumerate_combos", "score_combo", "pick_two_tiers",
                "split_current", "combo_anchor", "_groups_conflict", "_dedupe_family"):
        check("C1.%d 有 %s" % (len(_fn), _fn), hasattr(sco, _fn), "缺函数")
    check("C1.9 前缀上限是 3", sco.MAX_PREFIX == 3, str(sco.MAX_PREFIX))
    check("C1.10 后缀上限是 3", sco.MAX_SUFFIX == 3, str(sco.MAX_SUFFIX))


def test_prescreen():
    print("T-C2 候选池预筛")
    import slot_combo as sco
    import slot_gap as sg
    if CHAR is None:
        skip("C2 预筛", "没有角色数据")
        return
    _t = sg.build_gap_table(CHAR, "EvisceratePlayer")
    _fams = ((_t.get("lines") or {}).get("output") or {}).get("families") or []
    check("C2.1 缺口表有输出线族", bool(_fams), str(len(_fams)))
    _pre = sco.prescreen("Twilight Longsword", _fams, {"elements": {"physical": 0.9}})
    check("C2.2 有前缀池", isinstance(_pre.get("prefix"), list), str(type(_pre.get("prefix"))))
    check("C2.3 有后缀池", isinstance(_pre.get("suffix"), list), str(type(_pre.get("suffix"))))
    check("C2.4 前缀池不超过 10", len(_pre["prefix"]) <= 10, str(len(_pre["prefix"])))
    check("C2.5 后缀池不超过 10", len(_pre["suffix"]) <= 10, str(len(_pre["suffix"])))
    _want = set(f.get("family") for f in _fams)
    _bad = [r for r in _pre["prefix"] + _pre["suffix"] if r.get("family") not in _want]
    check("C2.6 池里只有目标族的词缀", not _bad, str(_bad[:2]))
    _dup = []
    for _k in ("prefix", "suffix"):
        _fs = [r.get("family") for r in _pre[_k]]
        if len(_fs) != len(set(_fs)):
            _dup.append(_k)
    check("C2.7 同族只留一条", not _dup, str(_dup))


def test_enumeration():
    print("T-C3 组合枚举")
    import slot_combo as sco
    _pre_items = [
        {"family": "f%d" % i, "familyName": "F%d" % i, "tier": "T1",
         "score": 1.0 - i * 0.1, "coverage": 0.3, "group": None,
         "text": "text%d" % i, "slotKind": "prefix"}
        for i in range(4)]
    _suf_items = [
        {"family": "g%d" % i, "familyName": "G%d" % i, "tier": "T1",
         "score": 1.0 - i * 0.1, "coverage": 0.3, "group": None,
         "text": "suf%d" % i, "slotKind": "suffix"}
        for i in range(4)]
    _c, _n1, _n2 = sco.enumerate_combos(_pre_items, _suf_items)
    check("C3.1 枚举出组合", bool(_c), str(len(_c)))
    _bad = [x for x in _c if len(x["prefix"]) > 3 or len(x["suffix"]) > 3]
    check("C3.2 不超过 3+3", not _bad, str(len(_bad)))
    _c2, _n1b, _n2b = sco.enumerate_combos([], _suf_items)
    check("C3.3 空前缀池也能出组合", bool(_c2), str(len(_c2)))
    check("C3.4 空前缀池时前缀都是 0 条",
          all(len(x["prefix"]) == 0 for x in _c2), "有非空")
    # 互斥
    _mu = [
        {"family": "m1", "familyName": "M1", "tier": "T1", "score": 1.0,
         "coverage": 0.3, "group": "G", "text": "m1", "slotKind": "prefix"},
        {"family": "m2", "familyName": "M2", "tier": "T1", "score": 0.9,
         "coverage": 0.3, "group": "G", "text": "m2", "slotKind": "prefix"},
    ]
    _c3, _a, _b = sco.enumerate_combos(_mu, [])
    _has = [x for x in _c3
            if len(x["prefix"]) == 2 and x["prefix"][0].get("group") == x["prefix"][1].get("group")]
    check("C3.5 同互斥组不同时取", not _has, str(len(_has)))


def test_two_tiers():
    print("T-C4 两档输出")
    import slot_combo as sco
    _items = [
        {"family": "a", "familyName": "A", "tier": "T1", "score": 1.0,
         "coverage": 0.02, "group": None, "text": "a", "slotKind": "suffix"},
        {"family": "b", "familyName": "B", "tier": "T2", "score": 0.9,
         "coverage": 0.6, "group": None, "text": "b", "slotKind": "suffix"},
    ]
    _c, _a, _b = sco.enumerate_combos([], _items)
    _two = sco.pick_two_tiers(_c)
    check("C4.1 有理论天花板", bool(_two.get("theoretical")), str(_two)[:80])
    check("C4.2 有性价比组合", bool(_two.get("value")), str(_two)[:80])
    if _two.get("value"):
        check("C4.3 性价比覆盖率更高",
              (_two["value"].get("avgCoverage") or 0) >= (_two["theoretical"].get("avgCoverage") or 0),
              str((_two["value"].get("avgCoverage"), _two["theoretical"].get("avgCoverage"))))
    _anc = sco.combo_anchor(_two.get("theoretical") or {})
    check("C4.4 组合级市场锚有内容", bool(_anc), str(len(_anc)))
    for _x in _anc:
        check("C4.5 市场锚带族与 T 等",
              bool(_x.get("family")) and bool(_x.get("tier")), str(_x)[:80])
        break


def test_current_split():
    print("T-C5 当前装备逐条对照")
    import slot_combo as sco
    import slot_gap as sg
    if CHAR is None:
        skip("C5 逐条对照", "没有角色数据")
        return
    _t = sg.build_gap_table(CHAR, "EvisceratePlayer")
    _fams = ((_t.get("lines") or {}).get("output") or {}).get("families") or []
    _item = None
    for _e in CHAR.get("equipment") or []:
        if _e.get("inventoryId") == "Amulet":
            _item = _e
            break
    if _item is None:
        skip("C5 逐条对照", "没有 Amulet")
        return
    _rows = sco.split_current(_item, _fams)
    check("C5.1 有对照结果", bool(_rows), str(len(_rows)))
    _roles = set(r.get("role") for r in _rows)
    check("C5.2 有该留/可换/废词缀/基底隐含分类",
          bool(_roles & {"该留", "可换", "废词缀"}), str(_roles))
    check("C5.3 每条都有理由",
          all(r.get("why") for r in _rows), "有缺理由的")
    # 通用性：第二技能
    _t2 = sg.build_gap_table(CHAR, "EyeOfWinterPlayer")
    _fams2 = ((_t2.get("lines") or {}).get("output") or {}).get("families") or []
    _pre2 = sco.prescreen("Twilight Longsword", _fams2, {})
    _c2, _a, _b = sco.enumerate_combos(_pre2["prefix"], _pre2["suffix"])
    check("C5.4 第二技能也能出组合", bool(_c2), str(len(_c2)))
    _f1 = set(f.get("family") for f in _fams)
    _f2 = set(f.get("family") for f in _fams2)
    check("C5.5 两技能词条族不同",
          bool(_f1 - _f2) or bool(_f2 - _f1), str((len(_f1), len(_f2))))


def test_survival_module():
    print("T-C6 生存向实测模块")
    import measure_survival as ms
    check("C6.1 有 measure", hasattr(ms, "measure"), "缺函数")
    check("C6.2 有 _variant", hasattr(ms, "_variant"), "缺函数")
    check("C6.3 生存词缀清单非空", bool(ms.SURVIVAL_AFFIXES), "空")
    if CHAR is None:
        skip("C6 生存变体", "没有角色数据")
        return
    _vc = ms._variant(CHAR, "Ring", "+(10-19) to maximum Life")
    _n = 0
    for _e in _vc.get("equipment") or []:
        if _e.get("inventoryId") == "Ring":
            _n = len(_e.get("explicitMods") or [])
    _orig = 0
    for _e in CHAR.get("equipment") or []:
        if _e.get("inventoryId") == "Ring":
            _orig = len(_e.get("explicitMods") or [])
    check("C6.4 变体比原来多一条词缀", _n == _orig + 1, str((_orig, _n)))


def test_no_hardcode():
    print("T-C7 通用性（无技能硬编码）")
    import re
    _names = ["Eviscerate", "Sandblast", "Eye of Winter", "Freezing Shards",
              "Fireball", "Decompose"]
    _hits = []
    for _f in ("slot_combo.py", "measure_survival.py", "pob2.py"):
        _p = HERE / _f
        if not _p.is_file():
            continue
        _t = _p.read_text(encoding="utf-8")
        for _nm in _names:
            for _i, _l in enumerate(_t.split("\n"), 1):
                if _nm in _l:
                    _hits.append("%s:%d" % (_f, _i))
    check("C7.1 代码里没有技能名硬编码", not _hits, str(_hits[:4]))


def main():
    _load()
    test_module()
    test_prescreen()
    test_enumeration()
    test_two_tiers()
    test_current_split()
    test_survival_module()
    test_no_hardcode()
    print("=== 测试汇总: PASS %d / FAIL %d / SKIP %d ===" % (PASS, FAIL, SKIP))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
