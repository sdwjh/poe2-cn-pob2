#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建 quest / 技能 / 基底 的 CN<->EN 映射表（词典可重建的一环）。

★ 离线优先：已有产物就是缓存；只有 --refresh 才重新抓。

quest  : 国服 quest 行 -> PoB2 标准措辞（措辞取自 PoB2 Data/QuestRewards.lua，数值取国服）
        —— 纯离线：从样本的 GetTalentTree.json 读 quest_stats。
skill  : poe2db 的技能页 -> PoB2 技能/宝石名的中->英映射（需要网络）。
base   : poe2db 的基础物品页 -> PoB2 基础类型的中->英映射（需要网络）。

用法:
    python build_maps.py --target quest
    python build_maps.py --target skill,base --refresh
"""
import concurrent.futures as cf
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
GAME = Path(os.environ.get("POE2_ENGINE_DIR") or (ROOT / "poe2-engine" / "PoE2Game")).resolve()
UA_BROWSER = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36")

# ===== quest（纯离线）=====
# 国服 quest 原文 -> PoB2 标准行。措辞取自 PoB2 Data/QuestRewards.lua，数值取国服。
QUEST_MAP = {
    "生命上限": ("+{v} to maximum Life", "num"),
    "魔力上限": ("{v}% increased maximum Mana", "num"),
    "生命上限提高": ("{v}% increased maximum Life", "num"),
    "魔力上限提高": ("{v}% increased Maximum Mana", "num"),
    "所有元素抗性": ("+{v}% to all Elemental Resistances", "num"),
    "火焰抗性": ("+{v}% to Fire Resistance", "num"),
    "冰霜抗性": ("+{v}% to Cold Resistance", "num"),
    "闪电抗性": ("+{v}% to Lightning Resistance", "num"),
    "药剂的生命回复提高": ("{v}% increased Life Recovery from Flasks", "num"),
    "全局护甲": ("{v}% increased Global Armour, Evasion and Energy Shield", "num"),
    "晕眩阈值提高": ("{v}% increased Stun Threshold", "num"),
    "咒符效果的持续时间提高": ("{v}% increased Charm Effect Duration", "num"),
    "咒符栏": ("+{v} Charm Slot", "num"),
    "精魂": ("+{v} to Spirit", "num"),
    # PoB2 的 stat "Broken Boss Faces"（Data/ModScalability.lua 里的 ["# Broken Boss Faces"]）
    "个毁面首领": ("{v} Broken Boss Faces", "num"),
}


def q_normalize(cn):
    """把国服 quest 行归一化成可查表的 key。"""
    s = cn
    s = re.sub(r"\[[^\]|]*\|([^\]]*)\]", r"\1", s)
    s = re.sub(r"[+%]\s*[\d.]+", "", s)
    s = s.replace("，", ",").replace("。", ".")
    s = re.sub(r"\s+", "", s)
    return s


def q_translate(cn):
    """国服 quest 行 -> PoB2 标准行；无法确定则返回 None（不猜）。"""
    nums = re.findall(r"\d+(?:\.\d+)?", cn)
    value = nums[0] if nums else None
    key = q_normalize(cn)
    for cn_key, (tpl, _k) in sorted(QUEST_MAP.items(), key=lambda x: -len(x[0])):
        if cn_key in key:
            if value is None:
                return None
            return tpl.format(v=value)
    return None


def build_quest(samples_dir=None):
    """生成 quest 映射表。

    ★ 必须同时产出【精确形态】与【通配形态】：
      转换器（wegame_to_char_data.py）查表时会把国服原文的数字归一成 "#"，
      查到模板后再把 "#" 回填成原文的实际数字 ——
      因为国服给的是**逐任务**的实际数值（"58 个毁面首领" vs "57 个…"），不固定。
    """
    out = []
    srcs = []
    if samples_dir:
        srcs = [Path(samples_dir)]
    else:
        sd = ROOT / "samples"
        srcs = [p for p in sorted(sd.glob("*")) if (p / "GetTalentTree.json").is_file()] if sd.is_dir() else []
    seen = set()
    for sd in srcs:
        tt = json.loads((sd / "GetTalentTree.json").read_text(encoding="utf-8")).get("talent_tree") or {}
        for q in (tt.get("quest_stats") or []):
            q = str(q)
            if q in seen:
                continue
            seen.add(q)
            en = q_translate(q)
            out.append({"cn": q, "en": en})
            # 通配形态：数字 -> "#"（英文里的数字也换成 "#"）
            nq = re.sub(r"[0-9]+", "#", q)
            if nq != q:
                nen = re.sub(r"[0-9]+", "#", en) if en else None
                out.append({"cn": nq, "en": nen})
    hit = sum(1 for o in out if o["en"])
    print("[quest] %d 条 -> 命中 %d" % (len(out), hit))
    for o in out:
        if not o["en"]:
            print("  MISS " + str(o["cn"])[:60])
    (DATA / "quest_stats_cn_en.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("[quest] 已写 quest_stats_cn_en.json（%d 条）" % len(out))


# ===== poe2db 抓取（skill / base）=====
MIN_GAP = 0.30
_lock = threading.Lock()
_last = [0.0]


def _throttle():
    with _lock:
        now = time.time()
        wait = MIN_GAP - (now - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()


def pob_base_names():
    names = []
    for f in sorted((GAME / "Data" / "Bases").glob("*.lua")):
        names += re.findall(r'itemBases\["([^"]+)"]', f.read_text(encoding="utf-8"))
    return names


def pob_skill_names():
    """PoB2 Data/Skills/*.lua 的 icon（技能资产名）。"""
    d = GAME / "Data" / "Skills"
    out = []
    if not d.is_dir():
        return out
    for f in sorted(d.glob("*.lua")):
        t = f.read_text(encoding="utf-8")
        for m in re.finditer(r'icon = "([^"]+)"', t):
            out.append(m.group(1))
    return out


def fetch_title(slug):
    """抓 poe2db /cn/<slug> 的页面标题 -> 本地化名。"""
    url = "https://poe2db.tw/cn/" + quote(slug.replace(" ", "_"))
    delay = 1.0
    for _a in range(3):
        req = urllib.request.Request(url, headers={"User-Agent": UA_BROWSER, "Accept": "text/html"})
        try:
            _throttle()
            with urllib.request.urlopen(req, timeout=30) as r:
                html = r.read().decode("utf-8", "replace")
            m = re.search(r"<title>(.*?)</title>", html, re.S)
            if not m:
                return slug, ""
            title = re.split(r"\s*-\s*(\u6d41\u4ea2.*|PoE2DB)", m.group(1).strip())[0].strip()
            return slug, title
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return slug, ""
            try:
                e.read()
            except Exception:
                pass
            time.sleep(delay); delay *= 2
        except Exception:
            time.sleep(delay); delay *= 2
    return slug, "ERR"


def build_crawl(names, out_file):
    """抓一批 slug -> {cn, en}，写 out_file。"""
    results = {}
    with cf.ThreadPoolExecutor(max_workers=1) as ex:
        for slug, title in ex.map(fetch_title, names):
            if title and not title.startswith(("HTTP", "ERR")):
                results[slug] = title
    out = [{"cn": v, "en": k} for k, v in sorted(results.items())]
    (DATA / out_file).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("[crawl] %s: 抓到 %d / %d" % (out_file, len(out), len(names)))


def main() -> int:
    argv = sys.argv[1:]
    targets = "quest,skill,base"
    if "--target" in argv:
        targets = argv[argv.index("--target") + 1]
    refresh = "--refresh" in argv
    for w in [t.strip() for t in targets.split(",") if t.strip()]:
        if w == "quest":
            build_quest()
        elif w == "skill":
            build_crawl(pob_skill_names(), "skills_cn_en.json")
        elif w == "base":
            build_crawl(pob_base_names(), "base_types_cn_en.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())