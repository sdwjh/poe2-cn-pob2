#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""技能标签 -> 词条族的映射层。

职责（只做确定性的规则映射，不调 LLM、不做数值推算）：

  1. 给定任意技能 ID / 宝石名 / 中文技能名，取出它的标签集
     （PoB2 的 skillTypes + 宝石 tags，数据来自 data/skill_index.json）。
  2. 用一张共享映射表（data/affix_families.json）把标签翻译成词条族，
     每个族带权重（core/secondary/irrelevant）与 PoB2 可算性。
  3. 词条族 -> 该族在全游戏里有哪些 stat（data/stat_templates.json，
     按族的英文正则匹配），并标注国服当前版本是否存在。

映射表建一次全技能复用：新增一个族或一条标签映射，只改 json，不改代码。

用法:
    import affix_families as af
    af.skill_tags("<技能名或技能 ID>")
    af.families_for_skill("<技能名或技能 ID>")
"""
import json
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()

WEIGHTS = ("core", "secondary", "irrelevant")

_TABLE = None
_SKILL_INDEX = None
_STAT_TEMPLATES = None


def _table():
    global _TABLE
    if _TABLE is None:
        p = DATA / "affix_families.json"
        if not p.is_file():
            raise RuntimeError("缺 data/affix_families.json（词条族映射表）")
        _TABLE = json.loads(p.read_text(encoding="utf-8"))
    return _TABLE


def _skill_index():
    global _SKILL_INDEX
    if _SKILL_INDEX is None:
        p = DATA / "skill_index.json"
        if not p.is_file():
            raise RuntimeError("缺 data/skill_index.json（跑 build_affix_sources.py 重建）")
        _SKILL_INDEX = json.loads(p.read_text(encoding="utf-8"))
    return _SKILL_INDEX


def _stat_templates():
    global _STAT_TEMPLATES
    if _STAT_TEMPLATES is None:
        p = DATA / "stat_templates.json"
        if not p.is_file():
            raise RuntimeError("缺 data/stat_templates.json")
        _STAT_TEMPLATES = json.loads(p.read_text(encoding="utf-8"))
    return _STAT_TEMPLATES


def _alias_map():
    """别名 -> 规范标签。"""
    out = {}
    for tag, spec in (_table().get("tags") or {}).items():
        out[tag.lower()] = tag
        for a in (spec.get("aliases") or []):
            out[str(a).lower()] = tag
    return out


def _cn_to_en():
    """中文技能名 -> 英文名（走词典）。"""
    p = DATA / "skills_cn_en.json"
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if isinstance(j, dict):
        return {str(k): str(v) for k, v in j.items()}
    return {str(r.get("cn")): str(r.get("en")) for r in j if r.get("cn")}


def _resolve_skill(skill_ref):
    """技能引用 -> 记录（宝石记录或技能记录）。找不到返回 None。

    支持三种写法：
      - 宝石名（英文）
      - 技能 ID（形如 XXXPlayer）
      - 中文技能名（走词典反查，★ 任意技能都一样）
    """
    idx = _skill_index()
    ref = str(skill_ref or "").strip()
    if not ref:
        return None
    sk = (idx.get("skills") or {}).get(ref)
    if sk:
        return {"kind": "skill", "id": ref, "name": sk.get("name") or ref,
                "skillTypes": list(sk.get("types") or []),
                "tags": list(sk.get("tags") or []),
                "gemType": None}
    low = ref.lower()
    for pool in ("gems", "supports"):
        for key, g in (idx.get(pool) or {}).items():
            if str(g.get("name") or "").lower() == low:
                return {"kind": "gem", "id": g.get("grantedEffectId") or key,
                        "name": g.get("name"),
                        "skillTypes": list(g.get("skillTypes") or []),
                        "tags": list(g.get("tags") or []),
                        "gemType": g.get("gemType")}
    en = _cn_to_en().get(ref)
    if en and en != ref:
        return _resolve_skill(en)
    return None


# ★ 元素法术兜底：★ PoB2 的元素法术（火球术这类）★ 确实带 fire / cold / lightning 标签，
# ★ 但有一部分技能（★ 早期数据、★ 或者标签不全）★ 不带元素标签，★ 这时从技能名推断。
# ★ 推断出来的口径会标 tagSource = inferred（★ 非 PoB2 原生标签）。
ELEMENT_NAME_HINTS = {
    "fire": ("Fire", "Flame", "Ember", "Inferno", "Blaze"),
    "cold": ("Cold", "Frost", "Ice", "Glacial", "Winter"),
    "lightning": ("Lightning", "Shock", "Thunder", "Spark"),
    "chaos": ("Chaos", "Void", "Abyss"),
    "physical": ("Physical",),
}


def infer_element_tags(skill_name):
    """从技能名推断元素标签（★ 只在没有原生元素标签时用）。"""
    _n = str(skill_name or "").lower()
    _out = set()
    for _el, _words in ELEMENT_NAME_HINTS.items():
        for _w in _words:
            if _w.lower() in _n:
                _out.add(_el)
                break
    return _out


def skill_tags(skill_ref):
    """任意技能 ID -> 标签集。

    返回 {"ok", "id", "name", "tags"(规范标签), "raw_tags"(PoB2 原标签), "reason"}。
    """
    rec = _resolve_skill(skill_ref)
    if rec is None:
        return {"ok": False, "id": skill_ref, "name": None, "tags": [],
                "raw_tags": [], "reason": "PoB2 的技能/宝石表里没有这个技能"}
    amap = _alias_map()
    canon = []
    raw = []
    for t in list(rec.get("skillTypes") or []) + list(rec.get("tags") or []):
        raw.append(str(t))
        c = amap.get(str(t).lower())
        if c and c not in canon:
            canon.append(c)
    # 元素兜底：没有原生元素标签时，从技能名推断（标 inferred）
    _src = "native"
    if not any(e in canon for e in ("physical", "fire", "cold", "lightning", "chaos")):
        _guessed = infer_element_tags(rec.get("name"))
        if _guessed:
            for _g in _guessed:
                if _g not in canon:
                    canon.append(_g)
            _src = "inferred"
    for d in (_table().get("derive") or []):
        tag = d.get("tag")
        if not tag or tag in canon:
            continue
        if any(f in canon for f in (d.get("from") or [])):
            canon.append(tag)
    return {"ok": True, "id": rec.get("id"), "name": rec.get("name"),
            "tagSource": _src,
            "tags": canon, "raw_tags": raw,
            "gemType": rec.get("gemType"), "reason": None}


def families_for_skill(skill_ref, include_irrelevant=False):
    """技能 -> 词条族列表（带权重与 PoB2 可算性）。

    返回 {"ok", "skill", "tags", "families":[{id,name_cn,line,weight,pob2,tags}]}。
    """
    st = skill_tags(skill_ref)
    if not st.get("ok"):
        return {"ok": False, "skill": skill_ref, "tags": [], "families": [],
                "reason": st.get("reason")}
    t = _table()
    fams = t.get("families") or {}
    tmap = t.get("tag_map") or {}
    seen = {}
    for tag in st["tags"]:
        for entry in (tmap.get(tag) or []):
            fid = entry.get("family")
            spec = fams.get(fid)
            if not spec:
                continue
            w = entry.get("weight") or "secondary"
            if w not in WEIGHTS:
                w = "secondary"
            prev = seen.get(fid)
            if prev is None:
                seen[fid] = {"id": fid, "name_cn": spec.get("name_cn") or fid,
                             "line": spec.get("line") or "output",
                             "weight": w, "pob2": spec.get("pob2") or "unresolved",
                             "tags": [tag]}
            else:
                if w == "core" and prev["weight"] != "core":
                    prev["weight"] = "core"
                prev["tags"].append(tag)
    rows = list(seen.values())
    for r in rows:
        r["tags"] = sorted(set(r["tags"]))
    rows.sort(key=lambda r: (WEIGHTS.index(r["weight"]), r["id"]))
    if not include_irrelevant:
        rows = [r for r in rows if r["weight"] != "irrelevant"]
    return {"ok": True, "skill": st.get("id"), "name": st.get("name"),
            "tags": st["tags"], "raw_tags": st["raw_tags"], "families": rows}


def survival_families():
    """生存线词条族（与目标技能并列，不从技能标签派生）。"""
    t = _table()
    fams = t.get("families") or {}
    out = []
    for entry in ((t.get("survival_line") or {}).get("families") or []):
        fid = entry.get("family")
        spec = fams.get(fid)
        if not spec:
            continue
        out.append({"id": fid, "name_cn": spec.get("name_cn") or fid,
                    "line": "survival",
                    "weight": entry.get("weight") or "secondary",
                    "pob2": spec.get("pob2") or "unresolved",
                    "tags": []})
    return out


def _family_matchers(fid, as_text=False):
    """族 -> [(field, regex)]。

    as_text=True 时把匹配式里的 "#" 当成数字占位（#% -> 12%），
    用于匹配**真实词缀文本**（装备的 explicitMods 是 "15% increased Attack Speed"，
    不是 stat 模板里的 "#% increased Attack Speed"）。
    as_text=False 时 "#" 是字面占位符，用于匹配 stat_templates 的原文。
    """
    spec = (_table().get("families") or {}).get(fid) or {}
    out = []
    for field, pat in (spec.get("match") or []):
        _pat = pat
        if as_text:
            _pat = pat.replace("#", r"\d+(?:\.\d+)?")
        try:
            out.append((field, re.compile(_pat, re.IGNORECASE)))
        except re.error as e:
            raise RuntimeError("词条族 %s 的正则不合法: %s（%s）" % (fid, pat, e))
    return out


def damage_profiles_for(skill_ref):
    """技能 -> 命中的伤害类型口径（前缀族 / 后缀族分开）。

    口径表在 data/affix_families.json 的 damage_profiles 段：
    每个口径带它要求的标签、前缀族清单、后缀族清单。
    """
    t = _table()
    profs = t.get("damage_profiles") or {}
    st = skill_tags(skill_ref)
    if not st.get("ok"):
        return {"ok": False, "reason": st.get("reason"), "profiles": []}
    tags = set(st.get("tags") or [])
    out = []
    for pid, spec in profs.items():
        req = set(spec.get("tags") or [])
        # 口径的标签是**全部命中**（★ 不是任一命中）：
        # 一个「火焰法术」必须同时是 fire 与 spell，★ 才算火焰法术。
        if req and not req.issubset(tags):
            continue
        out.append({"id": pid, "name_cn": spec.get("name_cn"),
                    "tags": sorted(req),
                    "prefix": list(spec.get("prefix") or []),
                    "suffix": list(spec.get("suffix") or [])})
    # 命中的族按 affix_kind 标出前缀/后缀倾向
    kind = t.get("affix_kind") or {}
    fams = families_for_skill(skill_ref).get("families") or []
    for f in fams:
        f["kind"] = kind.get(f.get("id")) or "both"
    return {"ok": True, "skill": st.get("id"), "name": st.get("name"),
            "tags": st.get("tags"), "raw_tags": st.get("raw_tags"),
            "profiles": out, "families": fams}


def stats_in_family(fid):
    """词条族 -> 全游戏 stat 列表（按 stat_templates.json 的英文原文匹配）。"""
    matchers = _family_matchers(fid)
    if not matchers:
        return []
    out = []
    for st in _stat_templates():
        en = st.get("en") or ""
        for field, rx in matchers:
            val = en if field == "en" else (st.get("cn") or "")
            if val and rx.search(val):
                out.append(st)
                break
    return out


def family_stat_index():
    """全部词条族 -> stat 列表（一次算完）。"""
    out = {}
    for fid in (_table().get("families") or {}):
        out[fid] = stats_in_family(fid)
    return out


if __name__ == "__main__":
    import sys
    for ref in (sys.argv[1:] or []):
        r = families_for_skill(ref)
        print("%s -> tags=%s" % (ref, ",".join(r.get("tags") or [])))
        for f in r.get("families") or []:
            n = len(stats_in_family(f["id"]))
            print("    %-18s %-10s %-8s pob2=%-20s 全游戏 stat %d 条"
                  % (f["id"], f["name_cn"], f["weight"], f["pob2"], n))
