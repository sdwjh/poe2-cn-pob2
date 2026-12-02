#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""静态检查：% 格式化的占位符个数必须与参数个数一致。

为什么需要：报告层大量用 "..." % (...) 拼字符串。占位符与参数个数不一致时
**Python 不会在语法层面报错**，只会在**运行时**抛 TypeError —— 而报告往往在
整轮扫描跑完之后才写，于是"算了两小时，最后一步崩了"。这个 bug 我们在开发中
实际犯过两次（属性求解节、目标渲染节）。

这里用 AST 静态数一遍：字符串里的 % 占位符个数 vs 提供的参数个数。
纯静态，不需要跑管线 —— 所以可以放进 CI。

检查范围：poe2-kit/*.py（报告层与工具层）。
"""
import ast
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# 常见转换符（%s %d %r %f %.2f %% 等）；%% 是转义，不计为占位符
_PLACEHOLDER = re.compile(r"%(?:%|\((?P<name>[^)]+)\))?[#0\- +]?(?:\*|\d+)?(?:\.\*|\.\d+)?[hlL]?[diouxXeEfFgGcrsa]")


def count_placeholders(fmt):
    """数字符串里的 % 占位符个数（%% 转义不计）。"""
    if not isinstance(fmt, str):
        return None
    # 去掉 %% 转义，避免 %s%% 里的 %% 被当成占位符
    s = fmt.replace("%%", "\x00")
    n = 0
    for m in _PLACEHOLDER.finditer(s):
        if m.group(0) == "\x00":
            continue
        n += 1
    return n


def _fmt_call(node):
    """判断 ast 节点是不是 "str % args" 形式，返回 (fmt_value, args_node) 或 None。"""
    if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Mod):
        return None
    left = node.left
    if not isinstance(left, ast.Constant) or not isinstance(left.value, str):
        return None
    return left.value, node.right


def _arg_count(args_node):
    """实参数个数：tuple/list 取长度；单值取 1；dict（映射形式）取 None（不校验个数）。"""
    if isinstance(args_node, (ast.Tuple, ast.List)):
        return len(args_node.elts)
    if isinstance(args_node, ast.Dict):
        return None
    return 1


def check_file(path):
    """检查一个文件里的 % 格式化调用，返回问题列表。"""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError as e:
        return [{"file": path.name, "line": e.lineno or 0, "detail": "语法错误: %s" % e.msg}]
    problems = []
    for node in ast.walk(tree):
        pair = _fmt_call(node)
        if not pair:
            continue
        fmt, args_node = pair
        n_ph = count_placeholders(fmt)
        if n_ph is None:
            continue
        n_args = _arg_count(args_node)
        if n_args is None:
            continue          # 映射形式（%(name)s）按字典处理，不校验个数
        if n_ph != n_args:
            # 多给与少给都会在运行时抛 TypeError（not enough arguments / not all arguments converted）
            problems.append({"file": path.name, "line": getattr(node, "lineno", 0),
                             "detail": "占位符 %d 个但给了 %d 个参数：%r" % (n_ph, n_args, fmt[:70])})
    return problems


def check_dir(here=None):
    d = Path(here) if here else HERE
    problems = []
    for p in sorted(d.glob("*.py")):
        problems += check_file(p)
    return problems


def main():
    problems = check_dir()
    if problems:
        print("%% 格式化占位符/参数个数不匹配: %d 处" % len(problems))
        for p in problems[:20]:
            print("  !! %s:%s  %s" % (p["file"], p["line"], p["detail"]))
        return 1
    print("%% 格式化检查: 全部一致")
    return 0


def self_test():
    """自证：检查器必须仍能抓到问题（否则是空转）。"""
    import tempfile
    bad = 'x = "a %s b %s" % (1, 2, 3)\n'
    p = Path(tempfile.gettempdir()) / "_fmt_self_test.py"
    p.write_text(bad, encoding="utf-8")
    try:
        probs = check_file(p)
    finally:
        try:
            p.unlink()
        except OSError:
            pass
    return {"ok": bool(probs), "found": len(probs),
            "note": "检查器必须仍能抓到占位符/参数不匹配（空转的检查等于没有检查）"}


if __name__ == "__main__":
    raise SystemExit(main())
