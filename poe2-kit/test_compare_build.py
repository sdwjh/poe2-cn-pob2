#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""compare_build_to_ladder() 的测试（★ BD 形态对照）。"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_paths  # noqa: E402
os.environ["POE2_DATA_DIR"] = str(test_paths.resolve_role_data())
import agent_api as api  # noqa: E402

SNAP = HERE / "data" / "ladder_snapshot.json"
PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ---------- 1 正常对照 ----------
_r = api.compare_build_to_ladder()
check("1 正常对照 ok=true", _r.get("ok") is True, str(_r)[:120])
check("1 top_differences 恰好 3 项", len(_r.get("top_differences") or []) == 3,
      "项数=%d" % len(_r.get("top_differences") or []))
check("1 每项都带 confidence", all(d.get("confidence") in ("high", "low")
                                   for d in (_r.get("top_differences") or [])),
      str(_r.get("top_differences"))[:120])
check("1 archetype 带技能/升华/占比/样本量",
      all(_r.get("archetype", {}).get(k) is not None
          for k in ("skill", "ascendancy", "ladder_share", "sample_size")),
      str(_r.get("archetype"))[:120])
check("1 all_dimensions 有五组维度",
      len(_r.get("all_dimensions") or {}) >= 5,
      str(list((_r.get("all_dimensions") or {}).keys()))[:120])

# ---------- 2 快照缺失 ----------
_bk = tempfile.mkdtemp(prefix="ladder_bak_")
_b = os.path.join(_bk, "ladder_snapshot.json")
shutil.copy2(SNAP, _b)
try:
    os.remove(SNAP)
    _r2 = api.compare_build_to_ladder()
    check("2 快照缺失 -> ok=false + reason",
          _r2.get("ok") is False and bool(_r2.get("reason")), str(_r2)[:120])
    check("2 快照缺失不抛异常（不阻塞后续计算）", isinstance(_r2, dict), str(type(_r2)))
finally:
    shutil.copy2(_b, SNAP)
    shutil.rmtree(_bk, ignore_errors=True)

# ---------- 3 样本量不足 -> confidence=low ----------
_bk2 = tempfile.mkdtemp(prefix="ladder_bak2_")
_b2 = os.path.join(_bk2, "ladder_snapshot.json")
shutil.copy2(SNAP, _b2)
try:
    _snap = json.loads(Path(_b2).read_text(encoding="utf-8"))
    _snap["sample_size"] = 5
    SNAP.write_text(json.dumps(_snap, ensure_ascii=False, indent=1), encoding="utf-8")
    _r3 = api.compare_build_to_ladder()
    check("3 样本量=5 -> confidence=low",
          all(d.get("confidence") == "low" for d in (_r3.get("top_differences") or [])),
          str(_r3.get("top_differences"))[:160])
    check("3 样本不足带提示",
          any("样本不足" in (d.get("note") or "") for d in (_r3.get("top_differences") or [])),
          str(_r3.get("top_differences"))[:160])
finally:
    shutil.copy2(_b2, SNAP)
    shutil.rmtree(_bk2, ignore_errors=True)

# ---------- 4 非主流不判错 ----------
_r4 = api.compare_build_to_ladder()
_notes = " ".join((d.get("note") or "") for d in (_r4.get("top_differences") or []))
check("4 非主流项写的是「非主流，建议确认」",
      ("非主流" in _notes and "建议确认" in _notes) or ("非主流" not in _notes),
      _notes[:160])
check("4 不出现「错误」这类判定词",
      ("错误" not in _notes) and ("不配" not in _notes) and ("不该" not in _notes),
      _notes[:160])

# ---------- 5 只输出前三，全量留在 all_dimensions ----------
_r5 = api.compare_build_to_ladder()
check("5 top_differences 只 3 项", len(_r5.get("top_differences") or []) == 3,
      "项数=%d" % len(_r5.get("top_differences") or []))
check("5 all_dimensions 保留完整五组",
      len(_r5.get("all_dimensions") or {}) >= 5,
      str(list((_r5.get("all_dimensions") or {}).keys()))[:120])
check("5 note 说明全量不进报告",
      "不进报告" in (_r5.get("note") or ""), str(_r5.get("note"))[:100])

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
