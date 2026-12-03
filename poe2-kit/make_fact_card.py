#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""事实卡：把三张表合成一份 —— 乘区表 + 缺口表 + 梯度表。

★ 三张表的来源：
   乘区表 : PoB2 原生 breakdown（141 段）解析 -> pob2_facts.zones_from_breakdown
   缺口表 : PoB2 原生 output/breakdown       -> pob2_facts.gaps_from_output
   梯度表 : PoB2 原生重算（注入 mod 测单位收益） -> measure_gradient.py

用法：
    python poe2-kit/make_fact_card.py --data-dir <角色产物目录>
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pob2_facts as PF  # noqa: E402
import measure_gradient as MG  # noqa: E402


def build(data_dir, with_gradient=True):
    """产出一份事实卡。"""
    dd = Path(data_dir)
    out = json.loads((dd / "pob2_output.json").read_text(encoding="utf-8"))
    bd = out.get("breakdown") or {}
    caps = PF.load_caps()
    zones = PF.zones_from_breakdown(bd)
    gaps = PF.gaps_from_output(out, caps)
    card = {
        "source": "PoB2 原生（不推算）",
        "breakdownSections": len(bd),
        "caps": {k: caps.get(k) for k in ("MaxResistCap", "ResistFloor",
                                    "DeflectionChanceCap", "BlockChanceCap",
                                    "DodgeChanceCap", "AvoidChanceCap",
                                    "DamageReductionCap")},
        "zones": zones,
        "gaps": gaps,
    }
    if with_gradient:
        g = MG.measure(dd)
        if g.get("ok"):
            card["gradient"] = {"base": g.get("base"), "results": g.get("results"),
                             "elapsedMs": g.get("elapsedMs"),
                             "dims": [{"id": d["id"], "group": d["group"], "note": d["note"],
                                       "unit": d["value"]} for d in (g.get("dims") or [])]}
        else:
            card["gradient"] = {"error": g.get("reason")}
    return card


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-gradient", action="store_true")
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    card = build(dd, with_gradient=not a.no_gradient)
    dst = Path(a.out) if a.out else (dd / "fact_card.json")
    dst.write_text(json.dumps(card, ensure_ascii=False, indent=1), encoding="utf-8")
    print("事实卡已写 " + str(dst))
    print("  breakdown 段 %d | 乘区组 %d | 缺口域 %d"
          % (card["breakdownSections"], len(card["zones"]["core"]), len(card["gaps"])))
    g = card.get("gradient") or {}
    if g.get("results"):
        print("  梯度维度 %d 个（耗时 %s ms）" % (len(g["results"]), g.get("elapsedMs")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())