#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 poe2db 抓取 GGG 资产的**中文名**（词典可重建的一环）。

★ 离线优先：bulk 文件（*_bulk.json）就是抓取结果的缓存。
  默认只补 bulk 里**缺**的条目；已有的一律不重抓（可复现）。
  加 --refresh 才强制重抓全部。

来源：PoB2 自己的数据（GGG 资产名）-> poe2db 的 /cn/<slug> 页面标题。
  slug = 英文名（空格->下划号）。

用法:
    python fill_lexicon.py --target unique            # 只补缺的
    python fill_lexicon.py --target unique --refresh  # 全部重抓
    python fill_lexicon.py --target unique,rune,skill,support
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
GAME = Path(os.environ.get("POE2_ENGINE_DIR") or (ROOT / "poe2-engine" / "PoE2Game")).resolve()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120 Safari/537.36"}
# poe2db 页面标题的 wiki 后缀
WIKI_SUFFIX = re.compile(r"\s*-\s*\u6d41\u4ea2.*$")


def load(n, d=None):
    try:
        return json.loads((DATA / n).read_text(encoding="utf-8"))
    except Exception:
        return d


def pob2_uniques():
    out = {}
    for u in (load("pob2_uniques_db.json") or {}).get("uniques") or []:
        n = str(u.get("name") or "").strip()
        if n:
            out[n] = str(u.get("base") or "").strip()
    return out


def pob2_runes():
    """PoB2 Data/ModRunes.lua 的雕纹/灵核名。"""
    p = GAME / "Data" / "ModRunes.lua"
    if not p.is_file():
        return set()
    return set(re.findall(r'^\t\["((?:[^"\\]|\\.)+)"\]\s*=\s*\{', p.read_text(encoding="utf-8"), re.M))


def pob2_gems(support: bool):
    """PoB2 Data/Gems.lua 的宝石名（辅助宝石 gameId 含 Support）。"""
    p = GAME / "Data" / "Gems.lua"
    if not p.is_file():
        return set()
    t = p.read_text(encoding="utf-8")
    out = set()
    for m in re.finditer(r'\["(Metadata/Items/Gems/[^"]+)"\]\s*=\s*\{(.*?)\n\t\},', t, re.S):
        gid, body = m.group(1), m.group(2)
        nm = re.search(r'name = "([^"]+)"', body)
        if not nm:
            continue
        if ("Support" in gid) == support:
            out.add(nm.group(1))
    return out


def fetch_cn(slug):
    """抓 poe2db 的 /cn/<slug> 页面标题。"""
    url = "https://poe2db.tw/cn/" + slug.replace(" ", "_")   # ★ 不转义撇号
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=25) as r:
            h = r.read().decode("utf-8", "replace")
    except Exception as e:
        return None, str(e)
    m = re.search(r'<meta property="og:title" content="([^"]+)"', h)
    if m:
        return m.group(1).strip(), None
    m = re.search(r"<title>(.*?)</title>", h, re.S)
    if m:
        t = WIKI_SUFFIX.sub("", m.group(1).strip())
        return (t or None), None
    return None, "no title"


# ★ 手动补充：国服 1.0 改了名，但 GGG 的 CN stat 清单还没跟上，
#   抓 poe2db 的 /cn/<slug> 页面也只会拿到旧名 —— 这类靠这里补，且 --refresh 不会冲掉。
#   末日迫近 = Impending Doom（PoB2: Metadata/Items/Gems/SkillGemImpendingDoomSupport，
#   gameId=SupportGemImpendingDoom, gemType=Support）。别和 Imminent Doom
#   （SkillGemImpendingDoomTwoSupport，残响类）混。
MANUAL_CN_NAMES = {
    "Impending Doom": "末日迫近",
}


def fill(label, ggg_set, out_file, refresh=False, sleep=0.85):
    cur = load(out_file) or []
    have_en = set(x["en"] for x in cur)
    have_cn = set(x["cn"] for x in cur)
    missing = sorted(g for g in ggg_set if refresh or g not in have_en)
    print("[%s] GGG=%d 已有=%d 待抓=%d" % (label, len(ggg_set), len(cur), len(missing)), flush=True)
    added = 0
    for i, en in enumerate(missing):
        cn, err = fetch_cn(en)
        # 标题仍等于英文名（未本地化）或没取到 -> 试几个 slug 变体
        if (not cn) or cn == en:
            _extra = []
            _eb = pob2_uniques().get(en)
            if _eb:
                _extra.append(en + " " + _eb)
            for variant in (en.replace(chr(39), ""), en.replace(" ", ""),
                            en.replace(" of the ", " "), en.replace("'", "")) + tuple(_extra):
                if variant == en:
                    continue
                cn2, _ = fetch_cn(variant)
                if cn2 and cn2 != en:
                    cn = cn2
                    break
        if cn and cn != en and cn not in have_cn:
            cur.append({"cn": cn, "en": en})
            have_cn.add(cn)
            added += 1
        if (i + 1) % 10 == 0:
            print("   ... %d/%d 已抓 %d" % (i + 1, len(missing), added), flush=True)
            (DATA / out_file).write_text(json.dumps(cur, ensure_ascii=False, indent=1), encoding="utf-8")
        time.sleep(sleep)
    # 手动补充合并（放在最后：源表之外的国服 1.0 新名）
    for _en, _cn in MANUAL_CN_NAMES.items():
        if _en in ggg_set and _cn not in have_cn:
            cur.append({"cn": _cn, "en": _en})
            have_cn.add(_cn)
            added += 1
    (DATA / out_file).write_text(json.dumps(cur, ensure_ascii=False, indent=1), encoding="utf-8")
    print("[%s] 补了 %d 条 -> %d" % (label, added, len(cur)), flush=True)
    return added


def main() -> int:
    argv = sys.argv[1:]
    targets = "unique,rune,skill,support"
    if "--target" in argv:
        targets = argv[argv.index("--target") + 1]
    refresh = "--refresh" in argv
    for w in [t.strip() for t in targets.split(",") if t.strip()]:
        if w == "unique":
            fill("传奇", pob2_uniques(), "unique_bulk.json", refresh)
        elif w == "rune":
            fill("雕纹", pob2_runes(), "rune_bulk.json", refresh)
        elif w == "skill":
            fill("主动宝石", pob2_gems(False), "skill_bulk.json", refresh)
        elif w == "support":
            fill("辅助宝石", pob2_gems(True), "support_gem_bulk.json", refresh)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())