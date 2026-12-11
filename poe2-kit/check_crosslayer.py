#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨层判据（JX-1 / JX-2 / JX-4）。

只读代码 + 断言，**不碰 PoB2、不碰国服 API**。
失败时按 §0 固定四段输出：期望 / 实际 / 位置 / 建议动作。

判据来源：poe2-dev/JUDGE-CRITERIA.md（跨层一节）。

用法:
    python poe2-kit/check_crosslayer.py --data-dir <角色产物目录>
    python poe2-kit/check_crosslayer.py --data-dir <dir> --json
"""
import argparse
import ast
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

# JX-1：regress.py 的换装自检白名单变量名（★ 必须是具名白名单）
KNOWN_BAD_WHITELIST = "_KNOWN_SELFCHECK_BAD"

# JX-1：数字额度形态（★ 这些形态说明还在用「宽恕几个」的老写法）
NUMERIC_TOLERANCE = re.compile(r"len\(\s*_bad\s*\)\s*<=|\b_bad\b\s*<=\s*\d")

# JX-2：runner 必须把角色目录透传给子进程的环境变量
DATA_DIR_ENV = "POE2_DATA_DIR"

# JX-2：★ 要看**真实代码形态**，★ 不是「文档里提一句」。
#   环境变量必须真的被写进子进程 env（★ 字典下标赋值），
#   --data-dir 必须真的被从 argv 里读出来（★ index / in sys.argv）。
ENV_ASSIGN_RE = re.compile(r"\[\s*[\"']" + DATA_DIR_ENV + r"[\"']\s*\]\s*=")
ARGV_READ_RE = re.compile(r"(?:index\(\s*[\"']--data-dir[\"']|[\"']--data-dir[\"']\s+in\s+sys\.argv)")

# JX-4：判据失败输出的四段（★ 缺一段 agent 就还得读 stdout）
FOUR_SECTIONS = ("期望:", "实际:", "位置:", "建议:")

# JX-4：受检的判据脚本（★ 判据脚本本身）
CRITERIA_SCRIPTS = ("check_layer1.py", "check_layer2.py", "check_layer3.py",
                    "check_layer4.py", "check_market.py", "check_crosslayer.py")

# JX-5：可选外部源（只能被显式查询调用，不能被主流程 import）
OPTIONAL_SOURCES = ("knowledge_graph", "poe2_mcp")

# JX-5：受检的主流程模块
MAIN_FLOW_MODULES = ("agent_api.py", "run_e2e.py", "build_structure.py",
                    "marginal_scan.py")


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


def _read(name):
    try:
        return (HERE / name).read_text(encoding="utf-8")
    except Exception:
        return ""


def violations_jx_1():
    """JX-1：换装自检用具名白名单，不用数字额度。

    返回 [(说明, 细节)]。
    """
    out = []
    src = _read("regress.py")
    if not src:
        out.append(("读不到 regress.py", str(HERE / "regress.py")))
        return out
    if KNOWN_BAD_WHITELIST not in src:
        out.append(("没有具名白名单",
                    "regress.py 里找不到 %s" % KNOWN_BAD_WHITELIST))
    for m in NUMERIC_TOLERANCE.finditer(src):
        _ln = src[:m.start()].count("\n") + 1
        out.append(("还在用数字额度",
                    "第 %d 行: %s" % (_ln, m.group(0))))
    return out


def violations_jx_2():
    """JX-2：runner 能对 data/roles/<角色>/ 布局运行。

    判定：(1) run_all_tests.py 接受 --data-dir 并透传环境变量；
    ★ (2) test_paths.resolve_role_data 能按该目录解析（★ 功能性验证）。

    返回 [(说明, 细节)]。
    """
    out = []
    src = _read("run_all_tests.py")
    if not src:
        out.append(("读不到 run_all_tests.py", str(HERE / "run_all_tests.py")))
        return out
    if not ARGV_READ_RE.search(src):
        out.append(("runner 不接受 --data-dir",
                    "run_all_tests.py 里没有从 argv 读 --data-dir 的代码"))
    if not ENV_ASSIGN_RE.search(src):
        out.append(("runner 不透传角色目录",
                    "run_all_tests.py 里没有把 %s 写进子进程 env 的代码" % DATA_DIR_ENV))
    # 功能性：resolve_role_data 能按 --data-dir 解析出那个目录
    try:
        sys.path.insert(0, str(HERE))
        import test_paths
        # role_candidates 的 base 是 **kit/data**（★ 它自己再拼 /roles）
        _probe = HERE / "data"
        _cands = test_paths.role_candidates(_probe)
        _roles_dir = _probe / "roles"

        if not _cands:
            out.append(("找不到角色产物目录",
                        "%s 下没有有产物的角色目录" % _roles_dir))
        else:
            _want = _cands[0]
            _got = test_paths.resolve_role_data(["--data-dir", str(_want)])
            if Path(_got).resolve() != Path(_want).resolve():
                out.append(("resolve_role_data 没按 --data-dir 解析",
                            "期望 %s，实际 %s" % (_want, _got)))
    except Exception as _e:
        out.append(("resolve_role_data 调用失败", str(_e)[:120]))
    return out


def violations_jx_4():
    """JX-4：判据脚本的失败输出含四段。

    返回 [(脚本, 说明)]。
    """
    out = []
    for _name in CRITERIA_SCRIPTS:
        _src = _read(_name)
        if not _src:
            out.append((_name, "读不到（★ 判据脚本缺失）"))
            continue
        _miss = [s for s in FOUR_SECTIONS if s not in _src]
        if _miss:
            out.append((_name, "失败输出缺 %s" % " / ".join(_miss)))
    return out


def violations_jx_5():
    """JX-5：主流程不 import 可选外部源。

    可选外部源只能被「显式查询」调用；一旦被主流程 import，主流程就有了
    隐式依赖，缺了它整条链就跑不起来。

    判定：四个主流程模块的 import 语句里不得出现可选外部源
    （含 import x.y 与 from x import ... 两种形态）。

    返回 [(模块, 说明)]。
    """
    out = []
    for _name in MAIN_FLOW_MODULES:
        _src = _read(_name)
        if not _src:
            out.append((_name, "读不到主流程模块"))
            continue
        try:
            _tree = ast.parse(_src)
        except SyntaxError as _e:
            out.append((_name, "源码解析失败: %s" % str(_e)[:80]))
            continue
        for _node in ast.walk(_tree):
            if isinstance(_node, ast.Import):
                for _a in _node.names:
                    if _a.name.split(".")[0] in OPTIONAL_SOURCES:
                        out.append((_name, "第 %d 行 import %s" % (_node.lineno, _a.name)))
            elif isinstance(_node, ast.ImportFrom):
                if (_node.module or "").split(".")[0] in OPTIONAL_SOURCES:
                    out.append((_name, "第 %d 行 from %s import ..." % (_node.lineno, _node.module)))
    return out


def check(data_dir, rep):
    dd = Path(data_dir)

    # ---------- JX-1 换装自检用具名白名单 ----------
    _v1 = violations_jx_1()
    for _why, _detail in _v1:
        rep.details.append(
            ("[JX-1] 换装自检还用数字宽恕额度\n"
             "  期望: 用具名白名单（%s）\n"
             "  实际: %s —— %s\n"
             "  位置: %s -> regress.py\n"
             "  建议: 换成具名白名单，★ 不要「宽恕 N 个」")
            % (KNOWN_BAD_WHITELIST, _why, _detail, HERE))
    rep.add("JX-1", "换装自检用具名白名单（不用数字额度）",
            1 if not _v1 else 0, 1)

    # ---------- JX-2 runner 支持角色目录布局 ----------
    _v2 = violations_jx_2()
    for _why, _detail in _v2:
        rep.details.append(
            ("[JX-2] runner 跑不了 data/roles/<角色>/ 布局\n"
             "  期望: run_all_tests.py 接受 --data-dir 并透传 %s\n"
             "  实际: %s —— %s\n"
             "  位置: %s\n"
             "  建议: 让 runner 把角色目录透传给子进程，★ 测试层用 test_paths 解析")
            % (DATA_DIR_ENV, _why, _detail, dd))
    rep.add("JX-2", "runner 能对 data/roles/<角色>/ 布局运行",
            1 if not _v2 else 0, 1)

    # ---------- JX-4 判据失败输出四段 ----------
    _v4 = violations_jx_4()
    for _name, _why in _v4:
        rep.details.append(
            ("[JX-4] 判据脚本的失败输出不合规\n"
             "  期望: 含 期望/实际/位置/建议动作 四段\n"
             "  实际: %s —— %s\n"
             "  位置: %s\n"
             "  建议: 失败信息补齐四段，★ 否则 agent 还得读 stdout")
            % (_name, _why, HERE / _name))
    _n4 = len(CRITERIA_SCRIPTS)
    rep.add("JX-4", "判据脚本的失败输出含四段",
            max(0, _n4 - len(_v4)), _n4)

    # ---------- JX-5 主流程不 import 可选外部源 ----------
    _v5 = violations_jx_5()
    for _name, _why in _v5:
        rep.details.append(
            ("[JX-5] 主流程 import 了可选外部源\n"
             "  期望: %s 里没有 import %s 的语句\n"
             "  实际: %s\n"
             "  位置: %s -> %s\n"
             "  建议: 去掉这条 import；可选外部源只能被显式查询调用，不能进主流程的 import 链")
            % (", ".join(MAIN_FLOW_MODULES), " / ".join(OPTIONAL_SOURCES),
               _why, HERE, _name))
    _n5 = len(MAIN_FLOW_MODULES)
    rep.add("JX-5", "主流程不 import 可选外部源",
            max(0, _n5 - len(_v5)), _n5)

    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    rep = Report()
    check(a.data_dir, rep)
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
