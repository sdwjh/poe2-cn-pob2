#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按当前角色与目标技能生成扫描层候选池（scan/candidates.json）。

为什么要按角色生成：
  旧的 scan/candidates.json 是手写的固定候选池（10 件装备 + 19 件珠宝），
  写死的是某一个历史角色的基底，换角色后候选池的基底跟角色对不上。

为什么要按词条族筛：
  ★ 旧的候选池只收暗金（PoB2 uniqueDB 里同基底的 unique），★ 于是暗金在候选里占主导，
  ★ 而稀有底材同样能承载增益词条，★ 旧做法看不到它们。
  ★ 现在候选来源是「命中目标技能词条族的东西」：
      1) 暗金：★ 只有自带命中词条族时才进候选，★ 与稀有底材平权；无关暗金不进候选池。
      2) 合成稀有：★ 按缺口表里缺的词条族，★ 从 PoB2 自己的词缀表取一条真实词缀，
         ★ 合成一件该部位的稀有装备。
  ★ 候选进入 PoB2 实测前必须过词条族筛选（build() 里做，★ marginal_scan 再兜一层）。

用法:
  python poe2-kit/build_role_candidates.py --data-dir <角色产物目录> [--skill <技能>]
  python poe2-kit/build_role_candidates.py --char <char_data.json> --out <candidates.json> --skill <技能>
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import affix_families as af
import affix_index as ai

_TAG_RE = re.compile(r"^(\{[^}]*\})+")


def _strip_tags(line):
    """去掉 PoB2 raw 里的标签前缀（{base:1,2}{range:0.5}…）。"""
    return _TAG_RE.sub("", str(line or "")).strip()


# PoB2 uniqueDB raw 里的属性行（不是词缀）。
# 这份清单是从 447 条 raw 里统计出来的，不猜；不在清单里的 "Key: value" 行按词缀处理。
_PROP_KEYS = (
    "Armour", "Evasion", "Energy Shield", "Ward", "Accuracy Rating",
    "Quality", "Radius", "Physical Damage", "Fire Damage", "Cold Damage",
    "Lightning Damage", "Chaos Damage", "Critical Strike Chance",
    "Critical Damage Bonus", "Attacks per Second", "Mana", "Life",
    "Requirements", "Level", "Str", "Dex", "Int",
)


def _is_property_line(line, name, base):
    """判断一行是不是属性行（而不是词缀）。"""
    s = _strip_tags(line)
    if not s or ":" not in s:
        return False
    k = s.split(":", 1)[0].strip()
    if k in _PROP_KEYS:
        return True
    if k in (str(name or ""), str(base or "")):
        return True
    if re.match(r"^[A-Z][A-Za-z ]*(\s\([A-Za-z]+\))?$", k):
        return True
    return False


def parse_raw(raw, name="", base=""):
    """PoB2 uniqueDB 的 raw -> (显式词缀行, 隐式词缀行)。

    结构一：属性块 -> "Implicits: N" -> N 行隐式 -> 其余是显式。
    结构二：没有 Implicits 标记 -> 第一条真正的词缀行之后全是显式。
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


def load_uniques(data_dir=None):
    """PoB2 uniqueDB -> {基底名: [unique 记录]}。"""
    d = Path(data_dir or DATA)
    p = d / "pob2_uniques_db.json"
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for u in (j.get("uniques") or []):
        out.setdefault(str(u.get("base") or ""), []).append(u)
    return out


def _jewel_radius(raw):
    """宝石半径（Radius 属性）。"""
    for l in str(raw or "").replace(chr(13), "").split(chr(10)):
        s = _strip_tags(l)
        if s.lower().startswith("radius:"):
            v = s.split(":", 1)[1].strip()
            return (v, v)
    return (None, None)


def wanted_families(skill_ref=None, structure=None):
    """目标技能 -> 要的词条族 id 集合。

    skill_ref 优先；没有就用结构层的主输出技能。
    ★ 生存线的族不进候选筛选（★ 它们不决定装备候选，★ 那是缺口表的事）。
    """
    ref = skill_ref
    if not ref and structure:
        ref = ((structure.get("main_damage_skill") or {}).get("skill_name"))
    if not ref:
        return set()
    fam = af.families_for_skill(ref)
    if not fam.get("ok"):
        return set()
    return set(f.get("id") for f in (fam.get("families") or [])
               if f.get("line") == "output" and f.get("weight") != "irrelevant")


def _concrete(text):
    """把词缀模板里的区间落成具体数值。

    PoB2 的物品文本要具体数字（GGG 交易行返回的形态是 "Adds 1 to 1 Physical Damage to Attacks"），
    而 Data/ModItem.lua 里的词缀是区间模板（"Adds (1-2) to 3 Physical Damage to Attacks"）。
    区间形态 PoB2 解析不了，整条词缀会被丢掉，★ 数值就偏低。
    这里取区间上界（★ 代表这个部位能拿到的最好一条）。
    """
    return re.sub(r"\((\d+)-(\d+)\)", lambda m: m.group(2), str(text or ""))


def _base_implicit(base_name):
    """基底的隐含词缀（★ 合成稀有必须带上，★ 否则换装凭空丢词缀）。"""
    try:
        import json as _json
        _p = DATA / "passive_nodes.json"
        _j = _json.loads(_p.read_text(encoding="utf-8"))
        _t = (_j.get("base_implicits") or {}).get(str(base_name or ""))
        return [_t] if _t else []
    except Exception:
        return []


def build(char, skill_ref=None, structure=None):
    """按角色与目标技能生成候选池 -> (池, 跳过记录)。

    候选来源：
      1) 暗金：★ 只有自带命中词条族时才进候选。
      2) 合成稀有：★ 按该部位能承载的词条族，★ 各合成一件。
    """
    unis = load_uniques()
    want = wanted_families(skill_ref, structure)
    equip = {}
    jewels = {}
    skipped = []
    dropped_uniques = 0

    for it in (char.get("equipment") or []):
        _base = str(it.get("baseType") or "").strip()
        if not _base:
            continue
        _slot = it.get("inventoryId")
        _is_charm = _base.endswith("Charm")
        # ---- 暗金：只收命中词条族的 ----
        for u in (unis.get(_base) or []):
            _exp, _imp = parse_raw(u.get("raw"), u.get("name"), _base)
            if not _exp and not _imp:
                continue
            _fams = set()
            for _t in (list(_exp) + list(_imp)):
                _fams.update(ai.classify_text(_t))
            _hit = sorted(_fams & want)
            if want and not _hit:
                dropped_uniques += 1
                continue
            _nm = "%s, %s" % (u["name"], _base)
            _rec = {"explicitLines": _exp, "implicitLines": _imp,
                    "name": _nm, "raw": u.get("raw"),
                    "source": "unique", "families": _hit}
            if _is_charm:
                jewels[_nm] = _rec
            else:
                equip[_nm] = _rec
        # ---- 合成稀有：按该基底能承载的词条族 ----
        for _fid in sorted(want):
            _txt = ai.family_affix(_base, _fid)
            if not _txt:
                continue
            _nm = "Rare %s, %s" % (_fid, _base)
            _rec = {"explicitLines": [_concrete(_txt)], "implicitLines": [],
                    "name": _nm, "source": "synth_rare",
                    "families": [_fid], "baseName": _base,
                    "slot": _slot}
            if _is_charm:
                jewels[_nm] = _rec
            else:
                equip[_nm] = _rec

    for j in (char.get("jewels") or []):
        _base = str(j.get("typeLine") or "").strip()
        if not _base:
            continue
        for u in (unis.get(_base) or []):
            _exp, _imp = parse_raw(u.get("raw"), u.get("name"), _base)
            if not _exp and not _imp:
                continue
            _fams = set()
            for _t in (list(_exp) + list(_imp)):
                _fams.update(ai.classify_text(_t))
            _hit = sorted(_fams & want)
            if want and not _hit:
                dropped_uniques += 1
                continue
            _ri, _rl = _jewel_radius(u.get("raw"))
            _nm = "%s, %s" % (u["name"], _base)
            jewels[_nm] = {"baseName": _base, "explicitLines": _exp,
                          "jewelRadiusIndex": _ri, "jewelRadiusLabel": _rl,
                          "name": _nm, "source": "unique", "families": _hit}
        for _fid in sorted(want):
            _txt = ai.family_affix(_base, _fid)
            if not _txt:
                continue
            _nm = "Rare %s, %s" % (_fid, _base)
            jewels[_nm] = {"baseName": _base, "explicitLines": [_concrete(_txt)], "implicitLines": [],
                          "jewelRadiusIndex": None, "jewelRadiusLabel": None,
                          "name": _nm, "source": "synth_rare", "families": [_fid],
                          "slot": "Jewel x=%s" % j.get("x")}

    if dropped_uniques:
        skipped.append({"reason": "无关暗金不进候选池（★ 不命中目标词条族）",
                        "dropped": dropped_uniques})
    pool = {"equip": list(equip.values()), "jewels": list(jewels.values())}
    return pool, skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--char", default=None, help="char_data.json 路径")
    ap.add_argument("--out", default=None, help="输出 candidates.json 路径")
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("--skill", default=None, help="目标技能（英文名/技能ID/中文名）")
    a = ap.parse_args()

    d = Path(a.data_dir).resolve() if a.data_dir else None
    char_path = Path(a.char) if a.char else (d / "char_data.json")
    char = json.loads(char_path.read_text(encoding="utf-8"))
    structure = None
    _sp = (d / "build_structure.json") if d else None
    if _sp and _sp.is_file():
        try:
            structure = json.loads(_sp.read_text(encoding="utf-8"))
        except Exception:
            structure = None
    pool, skipped = build(char, skill_ref=a.skill, structure=structure)
    out = Path(a.out) if a.out else ((d / "scan" / "candidates.json") if d
                                     else (DATA / "scan" / "candidates.json"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(pool, ensure_ascii=False, indent=1), encoding="utf-8")
    _n_uni = sum(1 for x in pool["equip"] + pool["jewels"] if x.get("source") == "unique")
    _n_syn = sum(1 for x in pool["equip"] + pool["jewels"] if x.get("source") == "synth_rare")
    print("候选池: 装备 %d 件，珠宝 %d 颗（暗金 %d / 合成稀有 %d）"
          % (len(pool["equip"]), len(pool["jewels"]), _n_uni, _n_syn))
    for s in skipped:
        print("  跳过 %d 条：%s" % (s.get("dropped", 0), s.get("reason")))
    print("已写 " + str(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
