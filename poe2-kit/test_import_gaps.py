#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""import_gaps.py 的测试。

两部分：
  一、单元部分：用合成的引擎上报内容验证三类缺口都能被解析出来，
      以及「纯 PoB2 缺口」与「我们词典可补」的分类规则。
  二、集成部分：对 1.0 角色真跑一次导入扫描，验证返回结构化清单、不抛异常。

缺口数量用的是**上限**而不是精确值：上游把缺口补上之后，数量只会变少，
所以断言上限，测试不会因为上游修复而变红。
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

PASS = []
FAIL = []

# 各类缺口的预期上限（上游补数据后只会变少）
UPPER = {
    "skill_or_support": 5,
    "item_base": 5,
    "tree_node": 50,
    "passive_not_in_tree": 20,
}


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS" if cond else "FAIL") + " " + name + (" | " + detail if detail else ""))


def find_char_data():
    """找一份可用的 char_data.json（优先 1.0 角色）。"""
    cands = []
    _env = os.environ.get("POE2_DATA_DIR")
    if _env:
        cands.append(Path(_env))
    roles = HERE / "data" / "roles"
    if roles.is_dir():
        for d in sorted(roles.iterdir()):
            if d.is_dir() and (d / "char_data.json").is_file():
                cands.append(d)
    if not cands:
        return None
    for d in cands:
        try:
            j = json.loads((d / "char_data.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        if j.get("treeVersion") == "1_0":
            return d / "char_data.json"
    return cands[0] / "char_data.json"


# ---------- 0. 模块与探针文件 ----------
try:
    import import_gaps
    check("1 import_gaps 模块可导入", True)
except Exception as e:
    check("1 import_gaps 模块可导入", False, str(e)[:160])
    print("\n=== 测试汇总: PASS %d / FAIL %d ===" % (len(PASS), len(FAIL)))
    raise SystemExit(1)

check("2 探针脚本已内置", bool(getattr(import_gaps, "_PROBE_LUA", "")),
      "内置 %d 字符" % len(getattr(import_gaps, "_PROBE_LUA", "")))


# ---------- 1. 单元部分：三类上报都能解析 ----------
class _FakeCtx:
    gem_pob2 = {"Known Gem", "Known Support"}
    base_pob2 = {"Known Base"}
    gem_en2cn = {"Known Gem": "已知宝石"}
    gem_cn2ens = {"已知宝石": ["Known Gem"]}
    base_en2cn = {"Known Base": "已知基底"}
    base_cn2ens = {"已知基底": ["Known Base"]}


_payload = {
    "popups": [
        {"title": "Unrecognised Gems",
         "body": "These gems are not recognised by this version of Path of Building and were not imported:\n"
                 "Totally Unknown Gem"},
    ],
    "conlog": [
        "Unrecognised base in imported item: Totally Unknown Base",
        "missing node 424242",
        "Uniques loaded",
    ],
}
_gaps = import_gaps.parse_reports(_payload, _FakeCtx())
_cats = [g["category"] for g in _gaps]
check("3 三类引擎上报都能解析出来",
      set(_cats) == {"skill_or_support", "item_base", "tree_node"},
      "解析出: %s" % _cats)

_names = {g["category"]: g["name"] for g in _gaps}
check("4 认不出的技能名取自弹窗正文", _names.get("skill_or_support") == "Totally Unknown Gem",
      str(_names.get("skill_or_support")))
check("5 认不出的基底名取自 ConPrintf", _names.get("item_base") == "Totally Unknown Base",
      str(_names.get("item_base")))
check("6 天赋树缺口取自 missing node", _names.get("tree_node") == "424242",
      str(_names.get("tree_node")))
check("7 非缺口日志不被当成缺口",
      all(g["name"] != "Uniques loaded" for g in _gaps),
      "%d 条" % len(_gaps))


# ---------- 2. 单元部分：分类规则 ----------
_cls, _why = import_gaps._classify("完全没映射的中文名", set(), {}, {}, "技能/辅助宝石")
check("8 中文名归到我们词典可补", _cls == "dictionary_fixable", _why)

_cls, _why = import_gaps._classify("Totally Unknown Gem", _FakeCtx.gem_pob2, _FakeCtx.gem_en2cn,
                                 _FakeCtx.gem_cn2ens, "技能/辅助宝石")
check("9 PoB2 不认的英文名归到纯 PoB2 缺口", _cls == "pob2_gap", _why)

# 同一个中文名还有另一个 PoB2 认识的英文名 -> 说明映射指错了，属于我们词典可补
_cls, _why = import_gaps._classify("Stale Gem Name", known={"Stale Gem Name", "Fresh Gem Name"},
                                 en2cn={"Stale Gem Name": "同名中文"},
                                 cn2ens={"同名中文": ["Stale Gem Name", "Fresh Gem Name"]},
                                 kind_label="技能/辅助宝石")
check("10 映射指错时归到我们词典可补", _cls == "dictionary_fixable", _why)


# ---------- 3. 集成部分：对 1.0 角色真跑一次 ----------
_char = find_char_data()
if not _char:
    print("SKIP 没有可用的角色产物目录（用 POE2_DATA_DIR 指定）")
    print("\n=== 测试汇总: PASS %d / FAIL %d ===" % (len(PASS), len(FAIL)))
    raise SystemExit(0)

print("\n[测试] 对 %s 跑一次导入扫描..." % _char.name)
_t0 = time.time()
_res = None
_err = ""
try:
    _res = import_gaps.collect(_char)
    check("11 扫描不抛异常", True, "用时 %.1f 秒" % (time.time() - _t0))
except Exception as e:
    check("11 扫描不抛异常", False, "%s: %s" % (type(e).__name__, str(e)[:180]))

if _res is not None:
    check("12 返回结构化清单", isinstance(_res, dict) and isinstance(_res.get("gaps"), list),
          "gaps 类型=%s" % type(_res.get("gaps")).__name__)
    _gaps = _res["gaps"]
    _need = ("category", "name", "source", "classification", "reason", "where")
    _bad = [g for g in _gaps if any(k not in g for k in _need)]
    check("13 每条缺口字段齐全", not _bad, "缺字段 %d 条" % len(_bad))
    _badcls = [g for g in _gaps if g.get("classification") not in ("pob2_gap", "dictionary_fixable")]
    check("14 分类取值合法", not _badcls, "非法 %d 条" % len(_badcls))
    _badcat = [g for g in _gaps if g.get("category") not in UPPER]
    check("15 缺口类别都在已知集合里", not _badcat, "未知类别 %d 条" % len(_badcat))
    _sum = _res.get("summary") or {}
    check("16 汇总计数与清单自洽",
          _sum.get("total") == len(_gaps),
          "total=%s 实际=%d" % (_sum.get("total"), len(_gaps)))
    _over = []
    for _cat, _lim in UPPER.items():
        _n = sum(1 for g in _gaps if g["category"] == _cat)
        if _n > _lim:
            _over.append("%s %d > %d" % (_cat, _n, _lim))
    check("17 各类缺口不超过预期上限", not _over, "; ".join(_over) or "（上游补数据后只会变少）")
    _bycat = {}
    for g in _gaps:
        _bycat[g["category"]] = _bycat.get(g["category"], 0) + 1
    print("      分布: %s" % _bycat)

print("\n=== 测试汇总: PASS %d / FAIL %d ===" % (len(PASS), len(FAIL)))
raise SystemExit(1 if FAIL else 0)
