#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pob2_not_modeled 声明清单加载器（闸门 G2/G3 与 build_structure 共用）。

唯一数据源 = POB2-NOT-MODELED.md 的机器可读 JSON 块。
匹配规则（确定性，不猜）：CN 原文精确匹配，或按 cn_template 匹配（数字归一为 N）。
cn_template 由声明方提供（与 mod_translator 的"去数字归一化"同口径），非运行时模糊猜测。
"""
import json
import re
from pathlib import Path

BLOCK = re.compile(r"```json\s*([\s\S]*?)```")


def load_declarations(here):
    """读 POB2-NOT-MODELED.md 的 JSON 块 -> {"declared_at","pob2_version","entries":[...]}；缺文件返回空。"""
    p = Path(here) / "POB2-NOT-MODELED.md"
    if not p.is_file():
        return {"entries": []}
    try:
        txt = p.read_text(encoding="utf-8")
    except Exception:
        return {"entries": []}
    m = BLOCK.search(txt)
    if not m:
        return {"entries": []}
    try:
        return json.loads(m.group(1))
    except Exception:
        return {"entries": []}


def match_declaration(decl, cn):
    """CN 原文是否命中声明清单。返回命中的条目 dict 或 None。
    精确匹配 cn；或按 cn_template（数字归一为 N）匹配。"""
    if not cn:
        return None
    for e in (decl.get("entries") or []):
        if cn == e.get("cn"):
            return e
        tpl = e.get("cn_template")
        if tpl:
            # 模板里 N 是数字占位符；其余字面量精确比对
            pat = "^" + re.escape(tpl).replace(re.escape("N"), r"\d+(?:\.\d+)?") + "$"
            if re.match(pat, cn):
                return e
    return None


def declared_entry(decl, cn, slot, key):
    """命中则返回核对用条目（含追溯依据），否则 None。"""
    e = match_declaration(decl, cn)
    if not e:
        return None
    return {"slot": slot, "field": key, "cn": cn,
            "attribution": e.get("attribution"),
            "stat_id": e.get("stat_id"),
            "evidence": e.get("evidence"),
            "declared_at": e.get("declared_at"),
            "pob2_version": decl.get("pob2_version")}
