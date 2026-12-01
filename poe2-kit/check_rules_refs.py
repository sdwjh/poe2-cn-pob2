#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 poe2-dev/POE2-RULES.md 里的行号引用是否仍然有效。

规则文档的价值全在"行号可复查"——引擎升级后行号会漂移，这份脚本让漂移**可被机器发现**，
而不是等到某天算错了才发现。升级复查时跑一次：
    python poe2-kit/check_rules_refs.py
有失效引用就非 0 退出（提醒更新文档行号）。
"""
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
import engine_path
ENGINE = engine_path.find_engine()
DOC = ROOT / "poe2-dev" / "POE2-RULES.md"
REF_RE = re.compile(r"([A-Za-z]+\.lua):(\d+)")


def main():
    if not DOC.is_file():
        print("找不到规则文档: %s" % DOC)
        return 2
    if ENGINE is None or not ENGINE.is_dir():
        # 没有 PoB2 引擎数据就**无法校验**行号 —— 这不是"引用失效"（CI 环境就是如此）。
        # 跳过并明确标注，不把"查不了"当成"坏了"。
        print("未找到 PoB2 引擎目录（%s），跳过行号校验" % ENGINE)
        return 0
    doc = DOC.read_text(encoding="utf-8")
    cache = {}
    bad = []
    total = 0
    for i, line in enumerate(doc.split("\n"), 1):
        for m in REF_RE.finditer(line):
            total += 1
            fname, lineno = m.group(1), int(m.group(2))
            src_lines = None
            where = None
            for rel in ("Modules" + os.sep + fname, "Data" + os.sep + fname):
                if rel not in cache:
                    p = ENGINE / rel
                    try:
                        cache[rel] = p.read_text(encoding="utf-8", errors="replace").split("\n")
                    except Exception:
                        cache[rel] = None
                if cache[rel]:
                    src_lines = cache[rel]
                    where = rel
                    break
            if not src_lines:
                bad.append((i, "%s:%d（文件缺失）" % (fname, lineno)))
                continue
            text = (src_lines[lineno - 1] or "").strip()
            if not text:
                bad.append((i, "%s:%d（该行为空）" % (where, lineno)))
    print("规则文档行号引用: %d 处，失效 %d 处" % (total, len(bad)))
    for doc_line, why in bad:
        print("  !! 文档第 %d 行 -> %s" % (doc_line, why))
    if bad:
        print("请更新 poe2-dev/POE2-RULES.md 的行号（引擎升级后行号会漂移）")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
