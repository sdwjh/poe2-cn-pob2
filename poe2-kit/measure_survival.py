#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生存向实测：给每个装备部位补一条生存词缀，测生存评分增量。

生存侧缺口表只能挑出「缺某族」的部位，★ 所以能测的部位很少。
这个模块反过来做：★ 对每个装备部位，★ 补一条生存词缀（★ 生命 / 抗性 / 护甲 / 回复），
★ 直接测生存评分的增量，★ 这样能给出更多正向样例。

★ 只提供数据不做推算：★ 增量由 PoB2 实测给出。
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

SURVIVAL_AFFIXES = [
    ("life", "+(10-19) to maximum Life"),
    ("res_fire", "+(6-10)% to Fire Resistance"),
    ("res_cold", "+(6-10)% to Cold Resistance"),
    ("res_lightning", "+(6-10)% to Lightning Resistance"),
]


def _variant(char, slot, affix):
    """复制角色，给该部位补一条词缀。"""
    _c = json.loads(json.dumps(char))
    for _e in _c.get("equipment") or []:
        if str(_e.get("inventoryId")) != str(slot):
            continue
        _mods = list(_e.get("explicitMods") or [])
        _mods.append({"description": affix, "flags": {}})
        _e["explicitMods"] = _mods
        break
    return _c


def measure(data_dir, affixes=None, slots=None, limit_slots=14):
    """实测：每个部位补一条生存词缀 -> 生存评分增量。

    返回 {"base", "samples": [...], "elapsedSeconds"}
    """
    import gap_closure as gc
    dd = Path(data_dir).resolve()
    char = json.loads((dd / "char_data.json").read_text(encoding="utf-8"))
    base = gc.baseline(dd)
    _base_surv = (((base.get("survival") or {}).get("ws1") or {}).get("score"))
    _base_dps = base.get("dps")
    affixes = affixes or SURVIVAL_AFFIXES
    out = []
    _t0 = time.time()
    _equip = [e for e in (char.get("equipment") or [])
              if e.get("inventoryId") not in ("PassiveJewels",)]
    if slots:
        _equip = [e for e in _equip if str(e.get("inventoryId")) in set(slots)]
    for e in _equip[:limit_slots]:
        slot = e.get("inventoryId")
        for fam, aff in affixes:
            vc = _variant(char, slot, aff)
            res = gc.measure(dd, vc, "surv_%s_%s" % (slot, fam))
            if not res.get("ok"):
                out.append({"slot": slot, "family": fam, "affix": aff,
                            "error": str(res.get("reason"))[:120]})
                continue
            sv = (((res.get("survival") or {}).get("ws1") or {}).get("score"))
            dps = res.get("dps")
            out.append({
                "slot": slot, "family": fam, "affix": aff,
                "survival": sv, "dps": dps,
                "deltaSurvival": (round(sv - _base_surv, 1)
                                  if (sv is not None and _base_surv is not None) else None),
                "deltaDps": (round(dps - _base_dps, 1)
                             if (dps is not None and _base_dps is not None) else None),
            })
    return {"base": {"dps": _base_dps, "survival": _base_surv},
            "samples": out,
            "elapsedSeconds": round(time.time() - _t0, 2)}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--limit-slots", type=int, default=14)
    a = ap.parse_args(argv)
    dd = Path(a.data_dir) if a.data_dir else (HERE / "data" / "roles" / "poe2-cn-wegame-1.0")
    res = measure(dd, limit_slots=a.limit_slots)
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print("wrote " + a.out)
    pos = [s for s in res["samples"] if (s.get("deltaSurvival") or 0) > 0]
    print("samples %d, positive %d" % (len(res["samples"]), len(pos)))
    for s in pos:
        print("  [%s] %s dSurv=%s dDPS=%s" % (s.get("slot"), s.get("affix"),
                                              s.get("deltaSurvival"), s.get("deltaDps")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
