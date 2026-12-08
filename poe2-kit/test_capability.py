#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""能力清单（★ capability_summary）的测试。

★ 只读不计算：★ 不触发实测、★ 不调 PoB2、★ records_full.jsonl 只读统计（★ 不写回）。
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_paths  # noqa: E402
ROLE = test_paths.resolve_role_data()
os.environ["POE2_DATA_DIR"] = str(ROLE)
import agent_api as api  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ---------- 1 返回结构 ----------
_r = api.capability_summary()
check("1 ok=true", _r.get("ok") is True, str(_r)[:160])
check("1 tools 非空", bool(_r.get("tools")), str(list((_r.get("tools") or {}).keys()))[:160])
for _k in ("compare_build_to_ladder", "run_variant_measurement", "run_combined_measurement"):
    check("1 tools 含 %s" % _k, _k in (_r.get("tools") or {}),
          str(list((_r.get("tools") or {}).keys()))[:200])

# ---------- 2 unavailable_dimensions 与对照层实际一致 ----------
_c = api.compare_build_to_ladder()
_expect = set(k for k, v in (_c.get("all_dimensions") or {}).items()
               if (v or {}).get("status") == "unavailable")
_got = set((_r.get("unavailable_dimensions") or {}).keys())
check("2 unavailable_dimensions 与对照层一致", _got == _expect,
      "能力清单=%s 对照层=%s" % (sorted(_got), sorted(_expect)))
check("2 每个不可用维度都有 reason",
      all(bool((_r.get("unavailable_dimensions") or {}).get(k)) for k in _got),
      str(_r.get("unavailable_dimensions"))[:200])

# ---------- 3 data_boundaries 来自快照 ----------
_snap = json.loads((HERE / "data" / "ladder_snapshot.json").read_text(encoding="utf-8"))
_db = _r.get("data_boundaries") or {}
check("3 same_archetype_sample == 快照 archetype.sample_size",
      _db.get("same_archetype_sample") == (_snap.get("archetype") or {}).get("sample_size"),
      str(_db)[:200])
check("3 generic_reference_sample == 快照 defense.sample_size",
      _db.get("generic_reference_sample") == (_snap.get("defense") or {}).get("sample_size"),
      str(_db)[:200])

# ---------- 4 工具清单来自实际函数 ----------
check("4 每个 key 都有对应函数",
      all(hasattr(api, k) for k in (_r.get("tools") or {})),
      str([k for k in (_r.get("tools") or {}) if not hasattr(api, k)])[:160])
check("4 本模块定义的公开函数都被列进清单（★ 不漏）",
      all(k in (_r.get("tools") or {}) for k in dir(api)
          if not k.startswith("_") and callable(getattr(api, k, None))
          and getattr(getattr(api, k, None), "__module__", "") == api.__name__),
      str([k for k in dir(api) if not k.startswith("_") and callable(getattr(api, k, None))
           and getattr(getattr(api, k, None), "__module__", "") == api.__name__
           and k not in (_r.get("tools") or {})])[:200])

# ---------- 5 只读不计算（★ 记录行数不变）----------
_rec = Path(ROLE) / "scan" / "records_full.jsonl"
_before = len([x for x in _rec.read_text(encoding="utf-8").splitlines() if x.strip()]) if _rec.is_file() else 0
api.capability_summary()
_after = len([x for x in _rec.read_text(encoding="utf-8").splitlines() if x.strip()]) if _rec.is_file() else 0
check("5 只读不计算（★ records_full.jsonl 行数不变）", _before == _after,
      "%d -> %d" % (_before, _after))

# ---------- 6 recommended_next（★ 确定性建议）----------
_rn = _r.get("recommended_next") or {}
check("6 recommended_next 存在且为 dict", bool(_rn) and isinstance(_rn, dict),
      str(_rn)[:160])
# 6.1 blocked 集合 == unavailable_dimensions 的 key 集合（★ 派生，★ 不硬编码）
_rnb = set(_rn.get("blocked") or [])
check("6 blocked == unavailable_dimensions key 集合",
      _rnb == _got, "blocked=%s un=%s" % (sorted(_rnb), sorted(_got)))
# 6.2 can_* 与对应工具是否在 tools 里一致（★ 派生，★ 不硬编码）
for _tool, _flag in (("compare_build_to_ladder", "can_compare_bd"),
                     ("run_variant_measurement", "can_measure_variant"),
                     ("run_combined_measurement", "can_measure_combined")):
    _expect = _tool in (_r.get("tools") or {})
    check("6 %s == (%s in tools)" % (_flag, _tool), _rn.get(_flag) is _expect,
          "flag=%s in_tools=%s" % (_rn.get(_flag), _expect))
# 6.3 suggestion 含 blocked 每个维度名（★ blocked 非空时）
_sug = _rn.get("suggestion") or ""
_missing = [k for k in sorted(_rn.get("blocked") or []) if k not in _sug]
check("6 suggestion 含每个 blocked 维度名（★ blocked 非空）",
      (not _rn.get("blocked")) or not _missing,
      "missing=%s suggestion=%s" % (_missing, _sug[:200]))
# 6.4 suggestion 措辞与样本量分支一致（★ >20 与 ≤20 两分支）
_both_gt = (_db.get("same_archetype_sample") or 0) > 20 and (_db.get("generic_reference_sample") or 0) > 20
check("6 suggestion 样本量分支措辞一致（★ >20/≤20）",
      bool(_sug) and ((">20" in _sug) == _both_gt) and (("<20" in _sug or "≤20" in _sug) == (not _both_gt)),
      "both_gt=%s suggestion=%s" % (_both_gt, _sug[:200]))

# ---------- 7 measured_variants（★ 只读统计实测证据）----------
import tempfile
_scan_orig = getattr(api, "SCAN", None)
try:
    # 7.1 文件缺失 -> total_accepted=0，不抛异常
    _tmp1 = Path(tempfile.mkdtemp())
    api.SCAN = _tmp1
    _mv0 = api.capability_summary()["data_boundaries"]["measured_variants"]
    check("7.1 缺失记录文件 -> total_accepted=0 不抛（note=无实测记录）",
          _mv0.get("total_accepted") == 0 and _mv0.get("by_type") == {}
          and _mv0.get("note") == "无实测记录", str(_mv0)[:200])
    # 7.1b 格式异常 -> total_accepted=0，不抛异常
    _tmp1b = Path(tempfile.mkdtemp())
    (_tmp1b / "records_full.jsonl").write_text("not a json line\n{坏行\n", encoding="utf-8")
    api.SCAN = _tmp1b
    _mv0b = api.capability_summary()["data_boundaries"]["measured_variants"]
    check("7.1b 坏行格式异常 -> total_accepted=0 不抛", _mv0b.get("total_accepted") == 0,
          str(_mv0b)[:200])
    # 7.2 fixture：2×support_swap + 1×combined accepted=true，1×passive_toggle accepted=false 不计
    _tmp2 = Path(tempfile.mkdtemp())
    (_tmp2 / "records_full.jsonl").write_text("\n".join([
        json.dumps({"accepted": True, "variant_type": "support_swap"}, ensure_ascii=False),
        json.dumps({"accepted": True, "variant_type": "support_swap"}, ensure_ascii=False),
        json.dumps({"accepted": True, "variant_type": "combined"}, ensure_ascii=False),
        json.dumps({"accepted": False, "variant_type": "passive_toggle"}, ensure_ascii=False),
    ]) + "\n", encoding="utf-8")
    api.SCAN = _tmp2
    _mv = api.capability_summary()["data_boundaries"]["measured_variants"]
    check("7.2a fixture total_accepted==3（★ accepted=false 不计入）",
          _mv.get("total_accepted") == 3, str(_mv)[:200])
    check("7.2b by_type 只统计实际记录（★ support_swap×2 combined×1，★ 无预设 passive_toggle）",
          _mv.get("by_type") == {"support_swap": 2, "combined": 1}, str(_mv.get("by_type")))
finally:
    api.SCAN = _scan_orig
# 7.3 真实记录：capability_summary() 调用前后行数不变（★ 只读不写）
_b7 = len([x for x in _rec.read_text(encoding="utf-8").splitlines() if x.strip()]) if _rec.is_file() else 0
api.capability_summary()
_a7 = len([x for x in _rec.read_text(encoding="utf-8").splitlines() if x.strip()]) if _rec.is_file() else 0
check("7.3 measured_variants 只读（★ records_full.jsonl 行数不变）", _b7 == _a7, "%d -> %d" % (_b7, _a7))


# ---------- 8 last_used 与 mark_tool_used ----------
_r6 = api.capability_summary()
_tools6 = _r6.get("tools") or {}
check("8 每个工具条目都有 last_used 字段",
      all("last_used" in (v or {}) for v in _tools6.values()),
      str([k for k, v in _tools6.items() if "last_used" not in (v or {})])[:160])
check("8 last_used 默认是 null",
      all((v or {}).get("last_used") is None for v in _tools6.values()),
      str([(k, (v or {}).get("last_used")) for k, v in list(_tools6.items())[:3]])[:160])
_m6 = api.mark_tool_used("compare_build_to_ladder")
check("8 mark_tool_used(已存在的工具) -> ok=true",
      _m6.get("ok") is True and _m6.get("tool") == "compare_build_to_ladder", str(_m6)[:160])
_m6b = api.mark_tool_used("not_a_tool")
check("8 mark_tool_used(不存在的工具) -> ok=false + reason",
      _m6b.get("ok") is False and ("not_a_tool" in (_m6b.get("reason") or "")), str(_m6b)[:160])

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
