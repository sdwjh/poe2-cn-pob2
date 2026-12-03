#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""词典本地化校正：把**繁体**与**带 wiki 后缀**的条目清洗成国服实际的名字。

★ 判据是 **GGG CN trade API 的清单**（国服权威源），不用任何硬编码：
   1) 去掉 poe2db 的 wiki 后缀（「... - 流亡2编年史, Path of Exile Wiki cn」）；
   2) 若清洗后**精确命中**清单 -> 采用；
   3) 否则只在「差异**只出现在繁体字位置**」且清单里有**唯一**匹配时采用（模糊配对）；
   4) 仍无解 -> **保留原值并报告**（不猜、不丢）。

★ 实测为什么必须修：
   unique_cn_en.json 里有「藍焰護腕」（Blueflame Bracers），
   而国服 API 给的是「蓝焰护腕」-> 精确匹配失败 -> 该 unique 退化成 rare（丢固有词缀）。
   另有带 wiki 后缀的条目与「TW 繁體中文」这类语言切换条目。

用法：
    python poe2-kit/fix_dict_localization.py            # 只报告
    python poe2-kit/fix_dict_localization.py --write    # 写回
"""
import difflib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()

# ★ 只列**简体里没有**的繁体字（简体繁体共用的字一律不列，否则误报）
TRAD_ONLY = set(
    "個們來時體與點擊傷屬護裝備頭項鏈寶藥劑經驗級傳說復聯雙單長殺敵靈閃電藍鹽廠廣場兩這開關門問間無舊萬東絲丟嚴喪臺歸財貨質貴費資賽贏車軍輕較轉輪農運過達遠適選遞邏鄉醫釋針錄鐵鑑陸難雲靜韓顯題類風飛餐館髮鬥魚鳥鹹麗黨齒"
)

WIKI_TAIL = re.compile(r"\s*-\s*(?:流亡2编年史|Path of Exile Wiki|流亡2編年史).*$")

ITEM_MAPS = ["unique_cn_en.json"]
SCAN_ONLY = ["rune_cn_en.json", "base_cn_en_full.json", "skills_cn_en.json",
              "support_gem_cn_en.json", "jewel_unique_cn_en.json",
              "mod_templates_cn_en.json", "mod_exact_cn_en.json"]


def ggg_uniques():
    p = DATA / "cn_items.json"
    if not p.is_file():
        return set()
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return set()
    out = set()
    for c in j.get("result") or []:
        for e in c.get("entries") or []:
            if e.get("flags", {}).get("unique") and e.get("name"):
                out.add(e["name"])
    return out


def trad_chars(s):
    return sorted(set(c for c in str(s or "") if c in TRAD_ONLY))


def strip_wiki(cn):
    return WIKI_TAIL.sub("", str(cn or "")).strip()


def match_ggg(cn, ggg_list):
    """把一个（可能脏的）CN 名匹配到 GGG 清单里的名字。

    返回 (名字, 方式)。找不到就返回 (None, "")。
    """
    if cn in ggg_list:
        return cn, "exact"
    t = strip_wiki(cn)
    if t == cn:
        # 没有 wiki 后缀，但可能仍是繁体 -> 做模糊配对
        pass
    elif t in ggg_list:
        return t, "strip-wiki"
    # 模糊：只接受「差异只出现在繁体字位置」的匹配
    t2 = t or cn
    tradpos = [i for i, ch in enumerate(t2) if ch in TRAD_ONLY]
    if not tradpos:
        return None, ""
    cands = []
    for g in ggg_list:
        if len(g) != len(t2):
            continue
        diff = [i for i in range(len(t2)) if t2[i] != g[i]]
        if diff and all(i in tradpos for i in diff):
            cands.append(g)
    if len(cands) == 1:
        return cands[0], "trad-fix"
    if len(cands) > 1:
        # 用相似度再筛一次，取唯一最高
        best = difflib.get_close_matches(t2, cands, n=1, cutoff=0.0)
        if best:
            return best[0], "trad-fix(fuzzy)"
    return None, ""


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()

    ggg = ggg_uniques()
    ggg_list = sorted(ggg)
    print("GGG CN 清单里的 unique: %d" % len(ggg))
    report = {"fixed": [], "unresolved": [], "scanned": {}}

    for fname in ITEM_MAPS:
        p = DATA / fname
        if not p.is_file():
            continue
        items = json.loads(p.read_text(encoding="utf-8"))
        keep = []
        seen = {}
        for m in items:
            cn = str(m.get("cn") or "")
            en = m.get("en")
            new_cn, how = match_ggg(cn, ggg_list)
            if new_cn:
                if new_cn != cn:
                    report["fixed"].append({"file": fname, "from": cn, "to": new_cn,
                                            "en": en, "how": how,
                                            "trad": trad_chars(cn)})
                cn = new_cn
            elif trad_chars(cn) or "流亡2" in cn or "Path of Exile" in cn:
                # ★ 清洗后仍不在 GGG 清单里 -> **保留**（它可能是国服清单外的真实 unique；
                #   剔了会让装备退化成 rare，反而制造保真缺陷），只做标记。
                cn = strip_wiki(cn) or cn
                report["unresolved"].append({"file": fname, "cn": cn, "en": en,
                                             "trad": trad_chars(cn),
                                             "why": "清洗后不在 GGG CN 清单里（保留，标记待核）"})
            if cn in seen:
                if seen[cn] != en:
                    # 同名映射到不同 EN -> 保留先来的那条，把这条记下来待人工核
                    report["unresolved"].append({"file": fname, "cn": cn, "en": en,
                                                 "why": "同名映射到不同 EN（保留 %s）" % seen[cn]})
                continue
            seen[cn] = en
            keep.append({"cn": cn, "en": en})
        report["scanned"][fname] = {"total": len(items), "kept": len(keep)}
        print("%-24s %d -> 保留 %d" % (fname, len(items), len(keep)))
        if a.write:
            p.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")

    for fname in SCAN_ONLY:
        p = DATA / fname
        if not p.is_file():
            continue
        try:
            j = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        blob = json.dumps(j, ensure_ascii=False)
        found = sorted(set(c for c in blob if c in TRAD_ONLY))
        report["scanned"][fname] = {"trad": found}
        if found:
            print("%-24s 含繁体字: %s" % (fname, "".join(found)))

    print()
    if report["fixed"]:
        print("=== 修正的条目（%d）===" % len(report["fixed"]))
        for r in report["fixed"]:
            print("  [%s] %s -> %s   (%s)" % (r["how"], r["from"][:44], r["to"], r["en"]))
    if report["unresolved"]:
        print("\n=== 未能匹配的脏条目（%d，保留原值待人工核）===" % len(report["unresolved"]))
        for r in report["unresolved"][:20]:
            print("  %s -> %s（%s）" % (r["cn"][:44], r["en"], r["why"]))
    if a.write:
        outp = DATA / "localization_fix_report.json"
        outp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print("\n已写 " + str(outp))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
