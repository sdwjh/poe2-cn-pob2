#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""目标驱动诊断的 CLI（pob2 diagnose 调用它）。"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("CI", "1")


def main():
    goal = sys.argv[1] if len(sys.argv) > 1 else "提升伤害"
    data_dir = sys.argv[2] if len(sys.argv) > 2 else str(HERE / "data")
    os.environ["POE2_DATA_DIR"] = str(Path(data_dir).resolve())
    import agent_api as api
    r = api.scan_for_goal(goal)
    if not r.get("ok"):
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 1
    rows = r.get("records") or []
    print("目标: %s | 基线: %s | 扫描 %s 个变体" % (r.get("goal"), r.get("baseline"), r.get("scanned")))
    print("%-36s %14s  %s" % ("变体", "Δ", "备注"))
    for x in rows:
        d = x.get("target_delta")
        print("%-36s %14s  %s" % (str(x.get("variant_id"))[:36],
              "" if d is None else round(d, 1),
              x.get("unresolved_reason") or ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
