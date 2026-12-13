#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按当前角色生成扫描层候选池（scan/candidates.json）。

为什么要按角色生成：
  旧的 scan/candidates.json 是**手写**的固定候选池（10 件装备 + 19 件珠宝），
  写死的是某一个历史角色的基底（War Spear / Solar Amulet / Prismatic Ring…）。
  换角色后候选池的基底跟角色对不上 -> 装备替换变体 0 个 ->
  报告的「定向扫描」与「形态变更实测」两节是空的。

口径：
  候选来源 = **PoB2 自己的 uniqueDB**（data/pob2_uniques_db.json）：
  只有 PoB2 真收录的物品才会进候选池，**不猜 PoB2 里没有的东西**。
  每个槽位只取**同基底**的 unique；某个基底在 PoB2 里没有对应 unique，
  就跳过并记录，**不拿别的基底的充数**。

用法：
  python poe2-kit/build_role_candidates.py --data-dir <角色产物目录>
  python poe2-kit/build_role_candidates.py --char <char_data.json> --out <candidates.json>
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"

_TAG_RE = re.compile(r"^(\{[^}]*\})+")


def _strip_tags(line):
    """去掉 PoB2 raw 里的标签前缀（{base:1,2}{range:0.5}…）。"""
    return _TAG_RE.sub("", str(line or "")).strip()


# PoB2 uniqueDB raw 里的**属性行**（不是词缀）。这份清单是从 447 条 raw 里统计出来的，
# 不猜；不在清单里的 "Key: value" 行按词缀处理。
_PROP_KEYS = (
    "Rarity", "Variant", "Selected Variant", "Has Alt Variant", "Has Alt Variant Two",
    "Has Alt Variant Three", "Selected Alt Variant", "Selected Alt Variant Two",
    "Selected Alt Variant Three", "Limited to", "League", "Source", "Version",
    "Radius", "Sockets", "Requires Level", "Only affects Passives in", "Corrupted",
)


def _is_property_line(line, name="", base=""):
    """这一行是不是 raw 的属性行（不是词缀）。

    属性键是**显式清单**（_PROP_KEYS），不在清单里的 "Key: value" 行按词缀处理。
    """
    _s = _strip_tags(line)
    if not _s:
        return False
    if _s == name or _s == base:
        return True
    for _k in _PROP_KEYS:
        if _s == _k or _s.startswith(_k + ":") or _s.startswith(_k + " "):
            return True
    return False
def parse_raw(raw, name="", base=""):
    """PoB2 uniqueDB 的 raw -> (显式词缀行, 隐式词缀行)。

    结构一：属性块 -> "Implicits: N" -> N 行隐式 -> 其余是显式。
    结构二：没有 Implicits 标记（41 条，主要是珠宝）-> 第一条真正的词缀行之后全是显式。
    """
    lines = [l for l in str(raw or "").replace(chr(13), "").split(chr(10))]
    _idx = None
    _n = 0
    for i, l in enumerate(lines):
        if l.strip().startswith("Implicits:"):
            _idx = i
            try:
                _n = int(l.split(":", 1)[1].strip())
            except Exception:
                _n = 0
            break
    if _idx is not None:
        _body = lines[_idx + 1:]
        _imp = [_strip_tags(x) for x in _body[:_n]]
        _exp = [_strip_tags(x) for x in _body[_n:]]
        _exp = [x for x in _exp if x and not _is_property_line(x, name, base)]
        return ([x for x in _exp if x], [x for x in _imp if x])
    # 没有 Implicits 标记：跳过头部行，第一条词缀行之后全是显式
    _start = None
    for i, l in enumerate(lines):
        if not str(l).strip():
            continue
        if _is_property_line(l, name, base):
            continue
        _start = i
        break
    if _start is None:
        return [], []
    _exp = [_strip_tags(x) for x in lines[_start:]]
    _exp = [x for x in _exp if x and not _is_property_line(x, name, base)]
    return ([x for x in _exp if x], [])


def load_uniques():
    """PoB2 的 uniqueDB -> {基底: [条目]}。"""
    p = DATA / "pob2_uniques_db.json"
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for u in (j.get("uniques") or []):
        _nm = str(u.get("name") or "").strip()
        _base = str(u.get("base") or "").strip()
        if not _nm or not _base or not u.get("raw"):
            continue
        if ", " in _nm:
            # 名字里带逗号 -> 变体应用按 ", " 切基底会切错，跳过（不猜）
            continue
        out.setdefault(_base, []).append(u)
    return out


def _jewel_radius(raw):
    """珠宝的半径（raw 里的 Radius 行）；没有就是 0（普通珠宝）。"""
    for l in str(raw or "").split(chr(10)):
        if l.strip().startswith("Radius:"):
            try:
                return int(l.split(":", 1)[1].strip()), ""
            except Exception:
                return 0, ""
    return 0, ""


def build(char):
    """按角色生成候选池 -> (池, 跳过记录)。"""
    unis = load_uniques()
    equip = {}
    jewels = {}
    skipped = []
    for it in (char.get("equipment") or []):
        _base = str(it.get("baseType") or "").strip()
        if not _base:
            continue
        _cands = unis.get(_base) or []
        if not _cands:
            skipped.append({"slot": it.get("inventoryId"), "base": _base,
                            "reason": "PoB2 的 uniqueDB 里没有这个基底的任何 unique"})
            continue
        for u in _cands:
            _exp, _imp = parse_raw(u.get("raw"), u.get("name"), _base)
            if not _exp and not _imp:
                continue
            _nm = "%s, %s" % (u["name"], _base)
            equip[_nm] = {"explicitLines": _exp, "implicitLines": _imp,
                          "name": _nm, "raw": u.get("raw")}
    for j in (char.get("jewels") or []):
        _base = str(j.get("typeLine") or "").strip()
        if not _base:
            continue
        _cands = unis.get(_base) or []
        if not _cands:
            skipped.append({"slot": "jewel x=%s" % j.get("x"), "base": _base,
                            "reason": "PoB2 的 uniqueDB 里没有这个基底的任何 unique"})
            continue
        for u in _cands:
            _exp, _imp = parse_raw(u.get("raw"), u.get("name"), _base)
            if not _exp and not _imp:
                continue
            _ri, _rl = _jewel_radius(u.get("raw"))
            _nm = "%s, %s" % (u["name"], _base)
            jewels[_nm] = {"baseName": _base, "explicitLines": _exp,
                          "jewelRadiusIndex": _ri, "jewelRadiusLabel": _rl, "name": _nm}
    pool = {"equip": list(equip.values()), "jewels": list(jewels.values())}
    return pool, skipped


def main():
    ap = argparse.ArgumentParser(description="按当前角色生成扫描层候选池")
    ap.add_argument("--char", default=None, help="char_data.json 路径")
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("--out", default=None, help="输出路径（默认 <角色目录>/scan/candidates.json）")
    a = ap.parse_args()
    if a.char:
        cp = Path(a.char)
        if cp.is_dir():
            cp = cp / "char_data.json"
    elif a.data_dir:
        cp = Path(a.data_dir) / "char_data.json"
    else:
        from test_paths import resolve_role_data
        cp = Path(resolve_role_data()) / "char_data.json"
    if not cp.is_file():
        print("找不到 char_data: %s" % cp)
        return 2
    char = json.loads(cp.read_text(encoding="utf-8"))
    pool, skipped = build(char)
    out = Path(a.out) if a.out else (cp.parent / "scan" / "candidates.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(pool, ensure_ascii=False, indent=1), encoding="utf-8")
    print("候选池已写 %s" % out)
    print("  装备候选 %d 件 · 珠宝候选 %d 件" % (len(pool["equip"]), len(pool["jewels"])))
    if skipped:
        print("  跳过（PoB2 里没有对应物品，%d 个槽位）：" % len(skipped))
        for s in skipped:
            print("    %s %s —— %s" % (s["slot"], s["base"], s["reason"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
