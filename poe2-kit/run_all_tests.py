#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键测试入口：按依赖顺序跑全部测试，汇总 PASS/FAIL/skipped

用法:
  python poe2/run_all_tests.py                    # 默认跳过 --share 网络 smoke（T10）
  python poe2/run_all_tests.py --include-network  # 跑 T10（需 WeGame 网络可达）

顺序：桥接层 -> 扫描层 -> 结构层 -> 归因层 -> Agent API -> Agent 使用验收
（后面的层依赖前面的产物）。
输出：JSON 汇总 {layer: {pass, fail, skipped}, total: {...}, exit_code}；
任一文件失败 -> 打印失败文件名与关键错误行，整体退出码非 0。
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable

LAYERS = [
    ("bridge",      ["test_bridge.py"]),
    ("dictionary",  ["test_unique_renames.py"]),
    ("scan",        ["test_scan.py", "test_variant_types.py"]),
    ("criteria",    ["test_layer1_criteria.py", "test_layer2_criteria.py",
                      "test_layer3_criteria.py", "test_layer4_criteria.py",
                      "test_layer5_criteria.py"]),
    ("structure",   ["test_structure.py", "test_structure_fixtures.py",
                     "test_structure_weapon_sets.py"]),
    ("attribution", ["test_attribution.py"]),
    ("agent_api",   ["test_agent_api.py", "test_goal_driven.py", "test_resolve_goal_negative.py", "test_compare_build.py", "test_capability.py"]),
    ("agent_qa",    ["test_agent_qa.py"]),
]


def run_file(fname, extra):
    rr = subprocess.run([PY, str(HERE / fname)] + extra,
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (rr.stdout or "") + (rr.stderr or "")
    p = f = s = 0
    fails = []
    for line in out.splitlines():
        t = line.strip()
        if t.startswith("PASS "):
            p += 1
        elif t.startswith("FAIL "):
            f += 1
            fails.append(t)
        elif t.startswith("SKIP "):
            s += 1
    return p, f, s, fails, rr.returncode, out


def main():
    include_net = "--include-network" in sys.argv
    result = {}
    total = {"pass": 0, "fail": 0, "skipped": 0}
    exit_code = 0
    for layer, files in LAYERS:
        agg = {"pass": 0, "fail": 0, "skipped": 0}
        for fname in files:
            extra = []
            if fname == "test_agent_api.py" and not include_net:
                extra = ["--offline"]
            p, f, s, fails, rc, out = run_file(fname, extra)
            agg["pass"] += p
            agg["fail"] += f
            agg["skipped"] += s
            if f or rc != 0:
                exit_code = 1
                print("[FAIL] %s: fail=%d exit=%s" % (fname, f, rc))
                if fails:
                    for fl in fails[:5]:
                        print("   " + fl)
                else:
                    for l in [x for x in out.splitlines() if x.strip()][-8:]:
                        print("   " + l)
        result[layer] = agg
        for k in total:
            total[k] += agg[k]
    summary = {"layers": result, "total": total, "exit_code": exit_code}
    if not include_net:
        summary["notes"] = ["网络测试未跑（--share）：test_agent_api T10 已跳过（--offline），"
                            "加 --include-network 可跑；T10/T10b/T10c 共 3 项网络断言计入 skipped 行"]
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
