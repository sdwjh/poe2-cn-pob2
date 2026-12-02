#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""角色数据隔离：分析前把上一个角色的产物清干净。

**为什么必须有**：产物目录（data/ 与 data/scan/）是按角色覆盖的。若不清，
换角色分析时可能读到上一个角色的 char_data / pob2_output / 变体产物 ——
结果就是"算的是 A 角色、显示的是 B 角色的数据"，而且**很难发现**
（数值看着都合理）。这属于数据污染，不是数值错误。

清理范围（data/ 下）：
  char_data*.json          转换产物（含我们临时生成的 char_q*/char_data_regress 等）
  pob2_output.json         PoB2 产物
  all_skill_dps.json       全组 DPS
  verify_all.json          闸门汇总
  char_data_alignment.json 对齐报告
  build_structure.json     结构层
  scan/*（除 candidates.json 候选池源码外全删）

用法：
    python poe2-kit/clean_workspace.py           # 清理（dry-run 先打印要删什么）
    python poe2-kit/clean_workspace.py --apply   # 真删
"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"

FILES = ["char_data*.json", "pob2_output.json", "all_skill_dps.json",
         "verify_all.json", "char_data_alignment.json", "build_structure.json",
         "records_full.jsonl", "pareto.json", "regress_report.md", "bd_report.md"]
KEEP_IN_SCAN = {"candidates.json"}


def targets(data_dir=None):
    """列出将被清理的路径（不删）。"""
    d = Path(data_dir) if data_dir else DATA
    out = []
    if not d.is_dir():
        return out
    for pat in FILES:
        for p in sorted(d.glob(pat)):
            if p.is_file():
                out.append(p)
    scan = d / "scan"
    if scan.is_dir():
        for p in sorted(scan.iterdir()):
            if p.is_dir() and p.name not in KEEP_IN_SCAN:
                out.append(p)
    return out


def clean(data_dir=None, apply=False):
    """清理；apply=False 时只报告。"""
    ts = targets(data_dir)
    if not ts:
        return {"ok": True, "removed": [], "count": 0,
                "note": "没有需要清理的产物"}
    removed = []
    for p in ts:
        if not apply:
            continue
        try:
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
            removed.append(str(p))
        except OSError as e:
            return {"ok": False, "error": "清理 %s 失败: %s" % (p, e),
                    "removed": removed}
    return {"ok": True, "removed": removed, "count": len(ts),
            "note": ("已清理 %d 项" % len(ts)) if apply
                    else ("将清理 %d 项（加 --apply 执行）" % len(ts))}


def main():
    apply = "--apply" in sys.argv
    r = clean(apply=apply)
    if not r.get("ok"):
        print(r.get("error"))
        return 1
    if apply:
        for p in r["removed"]:
            print("  已删 " + p)
    else:
        for p in targets():
            print("  将删 " + str(p))
    print(r["note"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
