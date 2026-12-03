#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""候选池：可生成、可按词缀筛选的替换候选。

★ 设计（国服事实优先，poe2db 只做补充与交叉校验）：
   基准集合   : GGG CN trade API 的 unique 清单（data/cn_items.json）—— **国服权威源**
   中文名     : 直接取 GGG CN 清单（简体、国服实际文本）
   英文名     : data/unique_cn_en.json（GGG CN <-> EN 对照，词缀 id 锚定）
   基底 + 词缀原文(raw) : PoB2 自己的 uniqueDB 导出（data/pob2_uniques_db.json）
   槽位类型   : PoB2 的 Data/Bases/*.lua（itemBases[].type）
   补充/校验  : poe2db.tw/cn/Unique_item —— 用来
                ① 补 GGG 清单里但我们词典缺的条目
                ② **交叉校验中文名**（poe2db 的中文名与国服不一致 -> 报告出来，
                   例如繁体混入；国服以 GGG 清单为准）

★ 为什么不用 poe2db 的中文名做主源：
   poe2db 是国际服资产的本地化页面（/cn/ 简体中文），不是国服 realm；
   实测它的索引里混进了繁体条目（如「藍焰護腕」「致命一擊」），
   而国服 API 给的是简体（「蓝焰护腕」）-> 用它做主源会让这些 unique 匹配失败。

用法：
    python poe2-kit/build_candidates.py            # 生成 data/scan/candidates_unique.json
    python poe2-kit/build_candidates.py --refresh  # 重新抓 poe2db 做补充/校验
"""
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
GAME = Path(os.environ.get("POE2_ENGINE_DIR") or (ROOT / "poe2-engine" / "PoE2Game")).resolve()
SCAN = HERE / "data" / "scan"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"}
POE2DB_URL = "https://poe2db.tw/cn/Unique_item"

_P2D_RE = re.compile(
    r'<a class="UniqueItem"[^>]*href="/cn/([A-Za-z0-9_]+)"[^>]*>'
    r'\s*<span class="uniqueName">([^<]*)</span>'
    r'\s*<span class="uniqueTypeLine">([^<]*)</span>')


def _nokey(s):
    """撇号无关的键（poe2db 的 slug 去撇号，PoB2 保留）。"""
    return re.sub(r"[^a-z0-9]+", "", str(s or "").lower())


def fetch_poe2db_uniques():
    """抓 poe2db 的 unique 索引 -> [{slug, cn, cn_base}]。"""
    req = urllib.request.Request(POE2DB_URL, headers=UA)
    raw = urllib.request.urlopen(req, timeout=90).read()
    t = raw.decode("utf-8", "replace")
    return [{"slug": s, "cn": c.strip(), "cn_base": b.strip()}
            for s, c, b in _P2D_RE.findall(t)]


def load_poe2db(refresh=False):
    cache = SCAN / "poe2db_uniques.json"
    if cache.is_file() and not refresh:
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except Exception:
            pass
    poe = fetch_poe2db_uniques()
    SCAN.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(poe, ensure_ascii=False, indent=1), encoding="utf-8")
    return poe


def ggg_cn_uniques():
    """GGG CN trade API 的 unique 清单 -> {CN名: 条目}。"""
    p = DATA / "cn_items.json"
    if not p.is_file():
        return {}
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for c in j.get("result") or []:
        for e in c.get("entries") or []:
            if e.get("flags", {}).get("unique") and e.get("name"):
                out[e["name"]] = {"cn_base": e.get("type") or "", "cat": c.get("id")}
    return out


def load_cn_en():
    """unique_cn_en.json -> {CN名: EN名}。"""
    p = DATA / "unique_cn_en.json"
    if not p.is_file():
        return {}
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return {m["cn"]: m["en"] for m in j if m.get("cn") and m.get("en")}


def load_pob2_uniques():
    """pob2_uniques_db.json -> {EN名: {raw, base}}（含 Special/Generated 的）。"""
    p = DATA / "pob2_uniques_db.json"
    if not p.is_file():
        return {}
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for u in j.get("uniques") or []:
        n = str(u.get("name") or "").strip()
        if n and u.get("raw"):
            out[n] = {"raw": u["raw"], "base": str(u.get("base") or "").strip()}
    return out


def pob2_base_types():
    """PoB2 的基底 -> type（槽位大类）。"""
    out = {}
    d = GAME / "Data" / "Bases"
    if not d.is_dir():
        return out
    for f in sorted(d.glob("*.lua")):
        t = f.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'itemBases\["([^"]+)"\]\s*=\s*\{([^}]*?)\}', t, re.S):
            ty = re.search(r'type\s*=\s*"(\w+)"', m.group(2))
            if ty:
                out[m.group(1)] = ty.group(1)
    return out


def build(refresh=False):
    """生成候选池。"""
    ggg = ggg_cn_uniques()
    cn_en = load_cn_en()
    pob2 = load_pob2_uniques()
    btypes = pob2_base_types()
    poe = load_poe2db(refresh)
    print("GGG CN unique: %d | 词典对照: %d | PoB2 unique: %d | poe2db: %d"
          % (len(ggg), len(cn_en), len(pob2), len(poe)))

    pob2_by_key = {}
    for n, v in pob2.items():
        pob2_by_key.setdefault(_nokey(n), (n, v))

    out = []
    no_en = []          # GGG 有、我们词典缺英文
    no_pob2 = []        # GGG 有、PoB2 没有（PoB2 未收录）
    for cn, meta in ggg.items():
        en = cn_en.get(cn)
        if not en:
            no_en.append(cn)
            continue
        hit = pob2.get(en)
        if not hit:
            alt = pob2_by_key.get(_nokey(en))
            if alt:
                en, hit = alt[0], alt[1]
        if not hit:
            no_pob2.append(cn)
            continue
        out.append({
            "cn": cn, "en": en, "base": hit["base"],
            "cn_base": meta.get("cn_base"), "raw": hit["raw"],
            "slotType": btypes.get(hit["base"]),
            "cat": meta.get("cat"),
            "source": "GGG CN trade API + PoB2 uniqueDB",
        })

    # poe2db 补充：GGG 清单里没有、但 poe2db 有且 PoB2 也有 -> 单独标记（待核）
    extra = []
    p2d_by_cn = {}
    for it in poe:
        p2d_by_cn.setdefault(it["cn"], it)
    have_cn = {x["cn"] for x in out}
    for cn, it in p2d_by_cn.items():
        if cn in have_cn:
            continue
        en = it["slug"].replace("_", " ")
        hit = pob2.get(en)
        if not hit:
            alt = pob2_by_key.get(_nokey(en))
            if alt:
                en, hit = alt[0], alt[1]
        if hit:
            extra.append({"cn": cn, "en": en, "base": hit["base"], "raw": hit["raw"],
                          "cn_base": it["cn_base"], "slotType": btypes.get(hit["base"]),
                          "source": "poe2db 补充（GGG CN 清单未收录，待核）"})
    out += extra

    # ★ 交叉校验：poe2db 的中文名 与 国服中文名 是否一致（不一致 -> 报告）
    p2d_only = []
    for it in poe:
        cn = it["cn"]
        if cn in have_cn:
            continue
        # 国服清单里没有这个名字，但 poe2db 有 -> 可能是本地化差异（繁体/旧名）
        p2d_only.append({"cn": cn, "slug": it["slug"]})

    print("候选池: %d 条（GGG 基准 %d + poe2db 补充 %d）"
          % (len(out), len(out) - len(extra), len(extra)))
    print("  GGG 有但词典缺英文: %d %s" % (len(no_en), no_en[:5]))
    print("  GGG 有但 PoB2 未收录: %d %s" % (len(no_pob2), no_pob2[:5]))
    print("  poe2db 有但国服清单没有（本地化差异/旧名，待核）: %d" % len(p2d_only))
    for x in p2d_only[:10]:
        print("     %s  <- poe2db %s" % (x["cn"], x["slug"]))
    return out


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    out = build(refresh=a.refresh)
    dst = Path(a.out) if a.out else (SCAN / "candidates_unique.json")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("候选池已写 %s（%d 条）" % (dst, len(out)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
