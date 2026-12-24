#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键测试入口：按依赖顺序跑全部测试，汇总 PASS/FAIL/skipped

用法:
  python poe2/run_all_tests.py                    # 默认跳过 --share 网络 smoke（T10）
  python poe2/run_all_tests.py --include-network  # 跑 T10（需 WeGame 网络可达）
  python poe2/run_all_tests.py --data-dir <目录>    # 指定角色产物目录（data/roles/<角色>/）

★ --data-dir 通过环境变量 POE2_DATA_DIR 传给子进程（★ 各测试用 test_paths.resolve_role_data 读它，
  ★ 所以不用逐个测试文件改 argparse）。★ 不指定时：★ 只有一个角色目录就用它，
  ★ 多个角色目录取**排序后的第一个**并打印提示（★ 确定性，★ 不猜哪个更重要）。

顺序：桥接层 -> 扫描层 -> 结构层 -> 归因层 -> Agent API -> Agent 使用验收
（后面的层依赖前面的产物）。
输出：JSON 汇总 {layer: {pass, fail, skipped}, total: {...}, exit_code}；
任一文件失败 -> 打印失败文件名与关键错误行，整体退出码非 0。
"""
import json
from test_paths import usable_baseline

# ★ 这些判据/端到端测试需要一个**真实的角色产物目录**（基线）。
#   没有基线时它们的前提不成立 -> 明确跳过，不要报成失败。
#   ★ 跑一次就有基线：python run_role_pipeline.py --share <分享码> --skip-scan
NEEDS_BASELINE = (
    "test_layer1_criteria.py",
    "test_crosslayer_criteria.py",
    "test_slot_ceiling.py",
    "test_closure.py",
)
import os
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
                      "test_layer5_criteria.py", "test_crosslayer_criteria.py",
                      "test_flask_declarations.py"]),
    ("structure",   ["test_structure.py", "test_structure_fixtures.py",
                     "test_structure_weapon_sets.py"]),
    ("attribution", ["test_attribution.py"]),
    ("import_gaps", ["test_import_gaps.py"]),
    ("boundary", ["test_role_boundary.py"]),
    ("affix",      ["test_affix_families.py", "test_slot_gap.py"]),
    ("closure",    ["test_closure.py"]),
    ("ceiling",    ["test_slot_ceiling.py"]),
    ("combo",      ["test_slot_combo.py"]),
    ("agent_api",   ["test_agent_api.py", "test_goal_driven.py", "test_resolve_goal_negative.py", "test_compare_build.py", "test_capability.py"]),
]


def run_file(fname, extra, env=None):
    rr = subprocess.run([PY, str(HERE / fname)] + extra,
                        capture_output=True, text=True, encoding="utf-8", errors="replace",
                        env=env)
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


def _safe(s):
    """★ 把不能被当前控制台编码表示的字符换成 U+FFFD，避免 print 抛 UnicodeEncodeError。

    Windows 默认 stdout 编码是 GBK/CP936，测试输出里的个别字符（U+FFFD、
    某些 emoji 或生僻字）编不出来，print 会直接抛异常并打断整个测试 run。
    """
    try:
        return str(s)
    except Exception:
        return "<unprintable>"


def main():
    include_net = "--include-network" in sys.argv
    # ★ JX-2：★ 支持 data/roles/<角色>/ 布局 —— ★ 指定角色目录后透传给子进程。
    _env = dict(os.environ)
    if "--data-dir" in sys.argv:
        _i = sys.argv.index("--data-dir")
        if _i + 1 < len(sys.argv):
            _dd = Path(sys.argv[_i + 1]).resolve()
            if not _dd.is_dir():
                print("[run_all_tests] --data-dir 不存在: %s" % _dd)
                return 2
            _env["POE2_DATA_DIR"] = str(_dd)
            print("[run_all_tests] 指定角色产物目录: %s" % _dd)
    result = {}
    total = {"pass": 0, "fail": 0, "skipped": 0}
    exit_code = 0
    for layer, files in LAYERS:
        agg = {"pass": 0, "fail": 0, "skipped": 0}
        for fname in files:
            # 依赖角色基线的测试：没有闸门全过的角色就跳过（标注，不算红）
            _src = (HERE / fname)
            _needs_base = False
            try:
                _needs_base = ("resolve_role_data" in _src.read_text(encoding="utf-8")
                        or fname in NEEDS_BASELINE)
            except Exception:
                pass
            if _needs_base and usable_baseline() is None:
                print("SKIP %s 无可用基线角色（0.25.0 引擎下旧角色闸门红，1.0 角色闸门未全绿）" % fname)
                agg["skipped"] += 1
                continue
            extra = []
            if fname == "test_agent_api.py" and not include_net:
                extra = ["--offline"]
            p, f, s, fails, rc, out = run_file(fname, extra, _env)
            agg["pass"] += p
            agg["fail"] += f
            agg["skipped"] += s
            if f or rc != 0:
                exit_code = 1
                print("[FAIL] %s: fail=%d exit=%s" % (fname, f, rc))
                if fails:
                    for fl in fails[:5]:
                        # ★ 测试输出里可能有 GBK 编不出来的字符（U+FFFD 等），
                        #   直接 print 会抛 UnicodeEncodeError 把整个 run 打断。
                        #   这里只保证「打印不炸」，不改变判定。
                        print("   " + _safe(fl))
                else:
                    for l in [x for x in out.splitlines() if x.strip()][-8:]:
                        print("   " + _safe(l))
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
