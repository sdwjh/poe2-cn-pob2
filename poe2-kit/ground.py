#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""机制 grounding：查"PoB2 到底建模了这条没有、在哪一行"。

报告里说「PoB2 未识别该组机制」时，光说没用 —— 需要区分：
  (a) GGG 的词缀/机制数据里根本没有（国服独有表述 / 版本更新 / 机制未收录），
  (b) GGG 数据里有，但 PoB2 的 ModParser 没有实现解析规则（文本能对齐、数值不生效），
  (c) 两边都有 -> PoB2 完整建模这条。

只读 PoB2 的 GGG 数据与 ModParser（引擎目录），不改任何东西。
查不到引擎时 verdict=skipped（不把"没引擎"当成"没建模"）。
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ENGINE = HERE.parent.parent / "poe2-engine" / "PoE2Game"
GGG_FILES = ["ModCache.lua", "ModItem.lua", "ModRunes.lua", "ModScalability.lua",
             "ModItemExclusive.lua", "ModVeiled.lua", "ModCorrupted.lua"]
PARSER_FILES = ["ModParser.lua"]


def _norm(t):
    """归一化：数字统一成 N（"5% reduced Attack Speed" -> "% reduced attack speed"）。"""
    return re.sub(r"\d+(?:\.\d+)?", "N", (t or "").lower()).strip()


def _cn_to_en(query):
    """中文 -> 英文候选：先查我们手写映射（反向），再查词典表。"""
    q = (query or "").strip()
    if not q or not re.search(r"[\u4e00-\u9fff]", q):
        return [q]
    out = []
    try:
        import mod_translator as mt
        for pat, rep in mt.FALLBACKS:
            m = re.match(pat, q)
            if m:
                en = mt._apply_groups(rep, [g or "" for g in m.groups()])
                if en and en not in out:
                    out.append(en)
    except Exception:
        pass
    try:
        st = json.loads((DATA / "stat_templates.json").read_text(encoding="utf-8"))
        for r in st or []:
            cn = r.get("cn") or ""
            en = r.get("en") or ""
            if cn and q in cn and en and en not in out:
                out.append(en)
    except Exception:
        pass
    for name in ("mod_exact_cn_en.json", "mod_templates_cn_en.json"):
        try:
            m = json.loads((DATA / name).read_text(encoding="utf-8"))
            for cn, en in (m or {}).items():
                if q in cn and en and en not in out:
                    out.append(en)
        except Exception:
            pass
    return out or [q]


def _ggg_hits(needles, limit):
    """GGG 数据里按归一化短语匹配（命中行给出文件:行号）。"""
    hits = []
    for f in GGG_FILES:
        p = ENGINE / "Data" / f
        if not p.is_file():
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").split("\n"), 1):
            low = _norm(line)
            if any(n and n in low for n in needles):
                km = re.search(r'c\["([^"]+)"\]', line)
                text = km.group(1) if km else line.strip()
                hits.append({"file": f, "line": i, "text": text[:170]})
                if len(hits) >= limit:
                    return hits
    return hits


def _parser_scan():
    """扫一遍 ModParser 的规则，返回 (规则列表, 通用前缀规则)。"""
    rules = []
    prefix = None
    for f in PARSER_FILES:
        p = ENGINE / "Modules" / f
        if not p.is_file():
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").split("\n"), 1):
            m = re.search(r'\["([^"]+)"\]', line)
            if not m:
                continue
            raw = m.group(1)
            rules.append({"file": f, "line": i, "text": raw[:170], "norm": _norm(raw)})
            if prefix is None and re.search(r"\^\(%d\+\)%%\s*(reduced|increased)", _norm(raw)):
                prefix = {"file": f, "line": i, "text": raw[:170]}
    return rules, prefix


def _needles(text):
    """检索用短语：整句去数字归一 + 核心词组。"""
    t = re.sub(r"\{[^}]*\}", " ", text)
    t = re.sub(r"%\s*N|\bN\b", " ", t)
    whole = _norm(t)
    out = []
    if whole:
        out.append(whole)
    core = re.sub(r"^(?:[\d.]+%\s*)?(reduced|increased)\s+", "", t.strip().lower())
    core = re.sub(r"\s+", " ", core).strip()
    if core and core != whole and len(core) > 3:
        out.append(core)
    return [x for x in out if len(x) >= 4]


def ground(query, limit=8):
    """查一条机制/词缀在 PoB2 里的建模情况。"""
    if not ENGINE.is_dir():
        return {"query": query, "verdict": "skipped",
                "reason": "未找到 PoB2 引擎目录（poe2-engine/PoE2Game），无法判定建模情况",
                "english_candidates": [], "ggg": [], "parser": []}
    cands = _cn_to_en(query)
    rules, prefix_rule = _parser_scan()
    ggg, parser = [], []
    for cand in cands:
        nds = _needles(cand)
        if not nds:
            continue
        ggg = _ggg_hits(nds, limit)
        parser = [r for r in rules if any(n and n in r["norm"] for n in nds)][:limit]
        if not parser:
            # 词缀型：通用前缀规则（"^(%d+)%% reduced" -> RED）+ 核心 stat 规则 -> 可组合解析
            core = re.sub(r"^(?:[\d.]+%\s*)?(reduced|increased)\s+", "", cand.strip().lower())
            core = re.sub(r"\s+", " ", core).strip()
            if core and len(core) > 3 and prefix_rule:
                cn = _norm(core)
                for r in rules:
                    if cn in r["norm"]:
                        parser = [prefix_rule, r]
                        break
        if ggg and parser:
            break
    if ggg and parser:
        verdict = "modeled"
        note = "GGG 数据与 ModParser 规则都有 -> PoB2 完整建模这条"
    elif ggg:
        verdict = "data_only"
        note = ("GGG 数据里有这条，但 PoB2 的 ModParser 没有对应解析规则 -> "
                "文本能对齐、数值不生效（PoB2 侧未实现）")
    elif parser:
        verdict = "parser_only"
        note = "ModParser 有解析规则，但 GGG 词缀清单里没搜到对应文本"
    else:
        verdict = "not_found"
        note = ("GGG 的词缀/机制数据与 ModParser 规则里都没搜到 -> "
                "可能是国服独有表述、版本更新后尚未收录，或该机制未被 PoB2 建模")
    return {"query": query, "english_candidates": cands, "verdict": verdict, "note": note,
            "ggg": ggg[:limit], "parser": parser[:limit]}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    r = ground(" ".join(sys.argv[1:]))
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
