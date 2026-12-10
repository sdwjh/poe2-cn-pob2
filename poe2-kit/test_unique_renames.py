#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""1.0 唯一装备改名映射（EN 侧）的测试。

只读校验 data/unique_renames_1_0.json：条数、字段完整、每条都标来源与
"EN 侧待 CN 对齐"，避免半边映射（EN 有新名、CN 还是旧名）被误用。
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"

PASS = []
FAIL = []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS" if cond else "FAIL") + " " + name + (" | " + detail if detail else ""))


# 1.0 的六个改名（依据：poe2-dev/VERSION-1.0-UNDERSTANDING.md 第 1.4 节的改名表）
EXPECTED = [
    ("Radiant Grief", "Runemastered Lace Hood"),
    ("Aerisvane's Wings", "Pledge of Absolution"),
    ("Keeper's Oblation", "Benevolence"),
    ("Dead Ringer", "Graveturn Bell"),
    ("Rod of Enervation", "Sable Edge"),
    ("Feast of Entropy", "Vile Communion"),
]

_p = DATA / "unique_renames_1_0.json"
check("1 映射文件存在", _p.is_file(), str(_p))
_doc = {}
if _p.is_file():
    _doc = json.loads(_p.read_text(encoding="utf-8"))
_rows = _doc.get("renames") or []

check("2 恰好六条改名", len(_rows) == len(EXPECTED), "got=%d" % len(_rows))

_got = [(r.get("en_old"), r.get("en_new")) for r in _rows]
check("3 旧名到新名的对应关系与依据一致", _got == EXPECTED, str(_got))

# 每条都必须标来源与 EN 侧待 CN 对齐
_no_src = [r.get("en_old") for r in _rows if not (r.get("source") or "").strip()]
check("4 每条都标了来源", not _no_src, "缺来源: %s" % (_no_src,))
_no_align = [r.get("en_old") for r in _rows if r.get("en_side") != "en_pending_cn_align"]
check("5 每条都标 EN 侧待 CN 对齐", not _no_align, "未标: %s" % (_no_align,))

# CN 侧状态只能是两种取值，且 CN 名要么有值要么为 null
_bad_status = [r.get("en_old") for r in _rows
               if r.get("cn_status") not in ("cn_pending_new_sample", "cn_unknown")]
check("6 CN 侧状态取值合法", not _bad_status, "非法: %s" % (_bad_status,))
_bad_cn = [r.get("en_old") for r in _rows
           if r.get("cn_status") == "cn_unknown" and r.get("cn") is not None]
check("7 CN 侧未知时 cn 为 null", not _bad_cn, "违规: %s" % (_bad_cn,))
_bad_cn2 = [r.get("en_old") for r in _rows
            if r.get("cn_status") == "cn_pending_new_sample" and not (r.get("cn") or "").strip()]
check("8 CN 侧待新样本时 cn 有值", not _bad_cn2, "违规: %s" % (_bad_cn2,))

# 已知 CN 名要与现有词典对得上（防止手写错字）
_uce = json.loads((DATA / "unique_cn_en.json").read_text(encoding="utf-8"))
_en2cn = {}
for _x in _uce:
    _en2cn.setdefault(_x.get("en"), _x.get("cn"))
_mismatch = []
for _r in _rows:
    _cn = _r.get("cn")
    if not _cn:
        continue
    _have = _en2cn.get(_r.get("en_old"))
    if _have is not None and _have != _cn:
        _mismatch.append("%s: 映射写 %s，词典是 %s" % (_r.get("en_old"), _cn, _have))
check("9 映射里的 CN 名与现有词典一致", not _mismatch, "; ".join(_mismatch))

# 映射只补 EN 侧：CN 侧词典本身不应被本次改动（仍保留旧 EN 名对应）
_still_old = [r.get("en_old") for r in _rows if r.get("en_old") in _en2cn]
check("10 CN 侧词典未被改名污染（旧名仍在）", len(_still_old) == 2,
      "旧名仍在词典: %s" % (_still_old,))

print("\n=== 测试汇总: PASS %d / FAIL %d ===" % (len(PASS), len(FAIL)))
sys.exit(1 if FAIL else 0)
