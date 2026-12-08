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
    # ★ 新契约：★ 样本量**按维度独立**，★ 不再共享顶层值
    _snap["archetype"]["sample_size"] = 5
    _snap["defense"]["sample_size"] = 5
    for _e in (_snap.get("supports") or {}).values():
        _e["sample_size"] = 5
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


# ---------- 6 维度 unavailable 不崩（★ status 显式，★ 不静默消失）----------
_bk3 = tempfile.mkdtemp(prefix="ladder_bak3_")
_b3 = os.path.join(_bk3, "ladder_snapshot.json")
shutil.copy2(SNAP, _b3)
try:
    _snap6 = json.loads(Path(_b3).read_text(encoding="utf-8"))
    _snap6.pop("quest_rewards", None)          # ★ 整个字段删掉
    SNAP.write_text(json.dumps(_snap6, ensure_ascii=False, indent=1), encoding="utf-8")
    _r6 = api.compare_build_to_ladder()
    check("6 缺 quest_rewards 字段 -> ok=true 不崩", _r6.get("ok") is True, str(_r6)[:120])
    _q6 = (_r6.get("all_dimensions") or {}).get("quest_rewards") or {}
    check("6 quest_rewards 维度 status=unavailable", _q6.get("status") == "unavailable", str(_q6)[:120])
    check("6 quest_rewards 有 reason 且 data 为 None",
          bool(_q6.get("reason")) and _q6.get("data") is None, str(_q6)[:120])
    check("6 五组维度都在 all_dimensions 里",
          len(_r6.get("all_dimensions") or {}) >= 5,
          str(list((_r6.get("all_dimensions") or {}).keys()))[:120])
finally:
    shutil.copy2(_b3, SNAP)
    shutil.rmtree(_bk3, ignore_errors=True)

# ---------- 7 独立 sample_size -> confidence 各自算 ----------
_bk4 = tempfile.mkdtemp(prefix="ladder_bak4_")
_b4 = os.path.join(_bk4, "ladder_snapshot.json")
shutil.copy2(SNAP, _b4)
try:
    _snap7 = json.loads(Path(_b4).read_text(encoding="utf-8"))
    _snap7["defense"]["sample_size"] = 5          # ★ 防御维度样本极少
    _snap7["archetype"]["sample_size"] = 9766     # ★ 身份维度样本多
    SNAP.write_text(json.dumps(_snap7, ensure_ascii=False, indent=1), encoding="utf-8")
    _r7 = api.compare_build_to_ladder()
    _def7 = [d for d in (_r7.get("top_differences") or []) if d.get("dimension", "").startswith("defense")]
    check("7 defense 维度 confidence=low（用它自己的样本量 5）",
          bool(_def7) and all(d.get("confidence") == "low" for d in _def7),
          str(_def7)[:160])
    check("7 archetype 维度 confidence=high（9766）",
          (_r7.get("archetype") or {}).get("confidence") == "high",
          str(_r7.get("archetype"))[:120])
finally:
    shutil.copy2(_b4, SNAP)
    shutil.rmtree(_bk4, ignore_errors=True)

# ---------- 8 Keystone 状态随数据可用性变化 ----------
_bk5 = tempfile.mkdtemp(prefix="ladder_bak5_")
_b5 = os.path.join(_bk5, "ladder_snapshot.json")
shutil.copy2(SNAP, _b5)
try:
    # 8a: unavailable -> 不进 top_differences，但出现在 all_dimensions
    _r8a = api.compare_build_to_ladder()
    _ks8a = (_r8a.get("all_dimensions") or {}).get("ascendancy") or {}
    check("8a keystones unavailable -> 出现在 all_dimensions",
          _ks8a.get("status") == "unavailable" and bool(_ks8a.get("reason")), str(_ks8a)[:140])
    check("8a keystones unavailable -> 不进 top_differences",
          not any(d.get("dimension") == "keystone" for d in (_r8a.get("top_differences") or [])),
          str(_r8a.get("top_differences"))[:140])
    # 8b: available -> 进候选池
    _snap8 = json.loads(Path(_b5).read_text(encoding="utf-8"))
    _snap8["keystones"] = {"status": "available", "sample_size": 500,
                           "source": "poe2db 2026-12-08",
                           "mainstream": ["Elemental Focus"]}
    SNAP.write_text(json.dumps(_snap8, ensure_ascii=False, indent=1), encoding="utf-8")
    _r8b = api.compare_build_to_ladder()
    _ks8b = (_r8b.get("all_dimensions") or {}).get("ascendancy") or {}
    check("8b keystones available -> all_dimensions status=available",
          _ks8b.get("status") == "available", str(_ks8b)[:140])
    check("8b keystones available -> 进 top_differences 候选池",
          any(d.get("dimension") == "keystone" for d in (_r8b.get("top_differences") or [])),
          str(_r8b.get("top_differences"))[:200])
finally:
    shutil.copy2(_b5, SNAP)
    shutil.rmtree(_bk5, ignore_errors=True)

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
