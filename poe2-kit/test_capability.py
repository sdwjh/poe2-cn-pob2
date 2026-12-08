#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""能力清单（★ capability_summary）的测试。

★ 只读不计算：★ 不触发实测、★ 不读 records_full.jsonl、★ 不调 PoB2。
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

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
