#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨层判据 JX-3：性能（单测 < 2 秒；全量回归 < 15 分钟）。

★ 这是**测量型**判据（★ 每次跑都要真的跑一遍），★ 所以单独一个脚本，
  ★ 不放进 check_crosslayer.py（★ 那个要快）。

★ 「单测」的口径：**纯本地、不跑管线子进程**的测试文件。
  ★ 跑管线的那种（test_agent_api / test_structure / ...）算集成测试，
  ★ 判据对它们只要求「全量回归 < 15 分钟」。

用法:
    python poe2-kit/check_perf.py --data-dir <角色产物目录>
    python poe2-kit/check_perf.py --data-dir <dir> --json
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable

# JX-3：阈值
UNIT_LIMIT_SEC = 2.0        # 单测 < 2 秒
FULL_LIMIT_SEC = 15 * 60    # 全量回归 < 15 分钟


class Report(object):
    def __init__(self):
        self.items = []
        self.details = []

    def add(self, tag, label, ok, total, detail=None):
        self.items.append({"tag": tag, "label": label, "ok": int(ok),
                           "total": int(total),
                           "pct": (100.0 * ok / total) if total else 0.0,
                           "pass": bool(total) and int(ok) == int(total)})
        if detail:
            self.details.append(detail)

    def allpass(self):
        return all(i["pass"] for i in self.items)


def _is_pipeline_test(path):
    """这个测试文件是否跑管线子进程（★ 静态看源码）。"""
    try:
        src = Path(path).read_text(encoding="utf-8")
    except Exception:
        return False
    return bool(re.search(r"run_build\.py|run_e2e\.py|scan_all_dps\.py|build_structure\.py", src))


def measure_file(path):
    """跑一个测试文件，返回 (秒数, 退出码)。"""
    _extra = ["--offline"] if path.name == "test_agent_api.py" else []
    _t0 = time.time()
    try:
        rr = subprocess.run([PY, str(path)] + _extra,
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=1800, cwd=str(HERE))
        _rc = rr.returncode
    except subprocess.TimeoutExpired:
        _rc = -1
    return (time.time() - _t0), _rc


def check(data_dir, rep, with_full=False):
    dd = Path(data_dir)

    # ---------- 单测 < 2 秒 ----------
    _files = sorted(p for p in HERE.glob("test_*.py"))
    _unit = [p for p in _files if not _is_pipeline_test(p)]
    _ok = 0
    for _p in _unit:
        _sec, _rc = measure_file(_p)
        if _sec <= UNIT_LIMIT_SEC:
            _ok += 1
        else:
            rep.details.append(
                ("[JX-3] 单测超过 %d 秒\n"
                 "  期望: %s <= %d 秒\n"
                 "  实际: %.1f 秒\n"
                 "  位置: %s\n"
                 "  建议: 查是不是重复跑昂贵操作（★ 例如同一次转换跑两遍）")
                % (int(UNIT_LIMIT_SEC), _p.name, int(UNIT_LIMIT_SEC), _sec, _p))
    rep.add("JX-3", "单测 < %d 秒（%d 个纯本地测试文件）" % (int(UNIT_LIMIT_SEC), len(_unit)),
            _ok, len(_unit))

    # ---------- 全量回归 < 15 分钟 ----------
    if with_full:
        _t0 = time.time()
        _rc = subprocess.run([PY, str(HERE / "run_all_tests.py")],
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=1800, cwd=str(HERE)).returncode
        _sec = time.time() - _t0
        if _sec <= FULL_LIMIT_SEC:
            rep.add("JX-3b", "全量回归 < %d 分钟" % (FULL_LIMIT_SEC // 60), 1, 1)
        else:
            rep.details.append(
                ("[JX-3b] 全量回归超过 %d 分钟\n"
                 "  期望: <= %d 秒\n"
                 "  实际: %.1f 秒\n"
                 "  位置: %s -> run_all_tests.py\n"
                 "  建议: 查哪个测试文件最慢")
                % (FULL_LIMIT_SEC // 60, FULL_LIMIT_SEC, _sec, HERE))
            rep.add("JX-3b", "全量回归 < %d 分钟" % (FULL_LIMIT_SEC // 60), 0, 1)
    else:
        rep.details.append(
            ("[JX-3b] 全量回归耗时未测（★ 加 --with-full 才测，★ 因为要真跑一遍）\n"
             "  期望: 测出全量回归耗时\n"
             "  实际: 本轮没测\n"
             "  位置: %s\n"
             "  建议: 跑 check_perf.py --with-full")
            % dd)
        rep.add("JX-3b", "全量回归 < %d 分钟" % (FULL_LIMIT_SEC // 60), 0, 1)

    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--with-full", action="store_true",
                    help="also measure the full regression (slow)")
    a = ap.parse_args()
    rep = Report()
    check(a.data_dir, rep, with_full=a.with_full)
    if a.json:
        print(json.dumps({"items": rep.items, "details": rep.details},
                         ensure_ascii=False, indent=1))
    else:
        for i in rep.items:
            print("[%s] %s: %d/%d = %.1f%%" % (i["tag"], i["label"], i["ok"], i["total"], i["pct"]))
        for d in rep.details:
            print(d)
    return 0 if rep.allpass() else 1


if __name__ == "__main__":
    sys.exit(main())
