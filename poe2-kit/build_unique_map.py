#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重建 传奇(Unique) 的 CN<->EN 映射表 —— 【词典可重建】的一环。

数据来源（全部是 GGG / PoB2 自己的数据，不猜）：
  EN 名 + 基底  : data/pob2_uniques_db.json（dump_unique_db.lua 从 PoB2 的 main.uniqueDB 导出）
  CN 名（主源） : data/unique_bulk.json（poe2db 逐页抓取的结果，**已清洗**）
  CN 名（补充） : data/unique_cn_en.json（本表自身，用于补 bulk 没抓到的）
  权威 CN 清单 : data/cn_items.json（GGG CN trade API）
  CN 基底名     : data/base_cn_en_full.json（反查 EN 基底 -> CN 基底）

清洗规则（poe2db 页面标题形如「<CN名> <基底> - 流亡2编年史, Path of Exile Wiki cn」）：
  1) 去掉 wiki 后缀；
  2) 若剩下整串在权威 CN 清单里 -> 采用；
  3) 否则用「该 EN 传奇的基底 -> 中文基底名」切掉尾部基底；
  4) 否则在权威清单里做最长前缀匹配；
  5) 认不出 -> 标 unresolved 报告（**保留原值，不猜、不丢**）。

用法:
    python build_unique_map.py            # 只报告，不写回
    python build_unique_map.py --write    # 写回 data/unique_cn_en.json
"""
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()

WIKI_SUFFIX = re.compile(r"\s*-\s*\u6d41\u4ea2.*$")

# ★ 只列**简体里没有**的繁体字（简体繁体共用的字一律不列，否则误报）
TRAD_ONLY = set(
    "個們來時體與點擊傷屬護裝備頭項鏈寶藥劑經驗級傳說復聯雙單長殺敵靈閃電藍鹽廠廣場兩這開關門問間無舊萬東絲丟嚴喪臺歸財貨質貴費資賽贏車軍輕較轉輪農運過達遠適選遞邏鄉醫釋針錄鐵鑑陸難雲靜韓顯題類風飛餐館髮鬥魚鳥鹹麗黨齒"
)
# 非装备类别：GGG 清单里这些类别的 unique 不是装备（地图石板 / 禁域遗物等）
EQUIP_CATS = {"accessory", "armour", "flask", "jewel", "weapon"}


def load(n, d=None):
    try:
        return json.loads((DATA / n).read_text(encoding="utf-8"))
    except Exception:
        return d


def pob2_uniques():
    """{EN 名: EN 基底}（来自 PoB2 自己的 uniqueDB）。"""
    out = {}
    for u in (load("pob2_uniques_db.json") or {}).get("uniques") or []:
        n = str(u.get("name") or "").strip()
        if n:
            out[n] = str(u.get("base") or "").strip()
    return out


def authoritative():
    """GGG CN trade API -> (装备类 unique 的 CN 名集合, CN 基底名集合, 全部 unique 名集合)。"""
    items = (load("cn_items.json") or {}).get("result") or []
    eq_uniq, all_uniq, bases = set(), set(), set()
    for c in items:
        for e in (c.get("entries") or []):
            if e.get("flags", {}).get("unique") and e.get("name"):
                all_uniq.add(e["name"])
                if c["id"] in EQUIP_CATS:
                    eq_uniq.add(e["name"])
            elif c["id"] in EQUIP_CATS:
                bases.add(e.get("type") or "")
    return eq_uniq, all_uniq, bases


def cn_base_map():
    out = {}
    for m in (load("base_cn_en_full.json") or []):
        out.setdefault(m["en"], m["cn"])
    return out


def ggg_unique_names():
    """GGG CN trade API 里的 unique 名（国服权威源）。"""
    p = DATA / "cn_items.json"
    if not p.is_file():
        return []
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []
    out = set()
    for c in j.get("result") or []:
        for e in c.get("entries") or []:
            if e.get("flags", {}).get("unique") and e.get("name"):
                out.add(e["name"])
    return sorted(out)


def trad_fix(cn, ggg_list):
    """把繁体 / 带 wiki 后缀的 CN 名配对到 GGG 清单里的规范名。

    只接受「差异只出现在繁体字位置」且候选唯一 —— 认不出返回 None（不猜）。
    """
    if not ggg_list:
        return None
    s = str(cn or "").strip()
    if s in ggg_list:
        return s
    t = WIKI_SUFFIX.sub("", s).strip()
    if t and t in ggg_list:
        return t
    t = t or s
    tradpos = [i for i, ch in enumerate(t) if ch in TRAD_ONLY]
    if not tradpos:
        return None
    cands = []
    for g in ggg_list:
        if len(g) != len(t):
            continue
        diff = [i for i in range(len(t)) if t[i] != g[i]]
        if diff and all(i in tradpos for i in diff):
            cands.append(g)
    if len(cands) == 1:
        return cands[0]
    return None


def _norm(s):
    """归一化英文名（去变音符 + 小写），用于跨源匹配（Mjölner vs Mjolner）。"""
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s or ""))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def _split_cn_base(cn, cn_base):
    """CN 名可能是 "<名> <基底>"；基底已知时切掉它。"""
    s = str(cn or "").strip()
    if cn_base and s.endswith(" " + cn_base):
        return s[: -(len(cn_base) + 1)].strip()
    return s


def clean(cn_raw, en, uniq_cn, en2cn_base, pob2_uniq, ggg_list=None):
    """返回 (清洗后的 CN 名, 判定方式)。"""
    s = str(cn_raw or "").strip()
    if not s:
        return s, "empty"
    if s in uniq_cn:
        return s, "clean"
    # 0) 繁体 / wiki 后缀 -> 配对到 GGG 清单里的规范名（trad-fix）
    if ggg_list:
        _fx = trad_fix(s, ggg_list)
        if _fx:
            return _fx, "trad-fix"
    t = WIKI_SUFFIX.sub("", s).strip()
    t = re.sub(r"\s*,\s*Path of Exile Wiki.*$", "", t).strip()
    if t in uniq_cn:
        return t, "stripped-suffix"
    en_base = pob2_uniq.get(en) or ""
    cn_base = en2cn_base.get(en_base) if en_base else None
    if cn_base and t.endswith(" " + cn_base):
        return t[: -(len(cn_base) + 1)].strip(), "strip-base"
    cands = [u for u in uniq_cn if t.startswith(u)]
    if cands:
        return max(cands, key=len), "prefix-match"
    return t, "unresolved"


def main() -> int:
    pob2_uniq = pob2_uniques()
    eq_uniq, all_uniq, bases = authoritative()
    en2cn_base = cn_base_map()
    ggg_list = ggg_unique_names()
    bulk = load("unique_bulk.json") or []
    # ★ 种子是**只读**的原始表（unique_cn_en_seed.json）：本脚本的输出会被覆盖，
    #   若拿输出当种子，重建时会逐步丢条目（增量链断裂）。
    old = load("unique_cn_en_seed.json") or load("unique_cn_en.json") or []
    print("PoB2 unique 库: %d | bulk: %d | 旧表: %d | GGG 装备类 unique: %d"
          % (len(pob2_uniq), len(bulk), len(old), len(eq_uniq)))

    # 1) 主源：bulk（干净）；只保留 PoB2 认识的 EN
    out = []
    seen_en = {}
    for b in bulk:
        en = str(b.get("en") or "").strip()
        cn = str(b.get("cn") or "").strip()
        if en not in pob2_uniq or not cn:
            continue
        cn2, how = clean(cn, en, eq_uniq, en2cn_base, pob2_uniq, ggg_list)
        if cn2 and cn2 not in seen_en:
            seen_en[cn2] = en
            out.append({"cn": cn2, "en": en})

    # 1b) bulk 里 EN 与 PoB2 的 EN 不同名但**前缀相同**（如 "Guiding Palm" vs
    #     "Guiding Palm of the Heart"）-> 且该 CN 名在 GGG 清单里 -> 采纳
    bulk_by_en = {}
    for b in bulk:
        e = str(b.get("en") or "").strip()
        if e:
            bulk_by_en.setdefault(e, str(b.get("cn") or "").strip())
    for en in list(pob2_uniq):
        if en in seen_en:
            continue
        # ★ poe2db 的 unique slug 常带基底（"Atziri's Contempt Pronged Spear"），
        #   而 PoB2 用简化名（"Atziri's Contempt"）-> 方向是【PoB2 的 EN 是 bulk EN 的前缀】。
        # ★ poe2db 的 unique slug 与 PoB2 的名可能互为前缀：
        #   - poe2db 带基底: "Atziri's Contempt Pronged Spear" vs PoB2 "Atziri's Contempt"
        #   - PoB2 带全名: "Guiding Palm of the Heart"      vs poe2db "Guiding Palm"
        #   两个方向都要认。
        cands = [e for e in bulk_by_en if e != en
                 and (e.startswith(en) or en.startswith(e)) and bulk_by_en[e]]
        if not cands:
            continue
        best = max(cands, key=len)
        cn = bulk_by_en[best]
        if cn in eq_uniq and cn not in seen_en:
            seen_en[cn] = en
            out.append({"cn": cn, "en": en})

    # 1c) 规则 A/B：bulk 的 EN 与 PoB2 的 EN 不同名，但【基底相同】且 CN 名在权威清单里
    #     -> 采纳。例：bulk "沉默之雷 劫难战棒" <- Mjölner，而 PoB2 叫 "Mjolner"。
    norm_bulk = []
    for b in bulk:
        e = str(b.get("en") or "").strip()
        c = str(b.get("cn") or "").strip()
        if e and c:
            norm_bulk.append((_norm(e), e, c))
    for en in list(pob2_uniq):
        if en in seen_en:
            continue
        en_base = pob2_uniq.get(en) or ""
        cn_base = en2cn_base.get(en_base)
        if not cn_base:
            continue
        ne = _norm(en)
        cands = []
        for ne_b, e_b, c_b in norm_bulk:
            if ne_b == ne:
                cands.append((0, e_b, c_b))
            elif ne_b and (ne_b in ne or ne in ne_b):
                cands.append((1, e_b, c_b))
        if not cands:
            continue
        cands.sort(key=lambda x: x[0])
        best = cands[0]
        cn = _split_cn_base(best[2], cn_base)
        if cn and cn in eq_uniq and cn not in seen_en:
            seen_en[cn] = en
            out.append({"cn": cn, "en": en})

    # 2) 补充：旧表里 bulk 没覆盖的（清洗后再并入）
    added = []
    for o in old:
        en = str(o.get("en") or "").strip()
        cn = str(o.get("cn") or "").strip()
        if en not in pob2_uniq or not cn or cn in seen_en:
            continue
        cn2, how = clean(cn, en, eq_uniq, en2cn_base, pob2_uniq, ggg_list)
        if not cn2:
            continue
        if cn2 in seen_en:
            # ★ 清洗掉基底后与别的 unique 撞名 -> 国服确实用「名 + 基底」区分它们
            #   （例："阿兹里的蔑视 叉尖战矛" = Atziri's Contempt，
            #     而 "阿兹里的蔑视" = Atziri's Disdain）-> 回退到带基底的原值。
            cn2 = cn
            how = "kept-base"
        if cn2 in seen_en:
            continue
        if how == "unresolved":
            # 连基底都没切掉 -> 认不出，保留原值并报告（不猜、不丢）
            cn2 = cn
            how = "kept-raw"
        seen_en[cn2] = en
        out.append({"cn": cn2, "en": en})
        added.append({"cn": cn2, "en": en, "how": how, "raw": cn,
                      "in_ggg": cn2 in eq_uniq})
        # ★ 「名 + 基底」形态（poe2db 标题形如「夜临 冰川要塞」）-> 国服 API 给的是**纯名**，
        #   所以再补一条纯名（第一个空格前）。中文 unique 名本身不含空格、基底用空格分隔
        #   —— 通用规则，不针对具体物品。
        if " " in cn2:
            _pure = cn2.split(" ", 1)[0].strip()
            if _pure and _pure not in seen_en and len(_pure) >= 2:
                seen_en[_pure] = en
                out.append({"cn": _pure, "en": en})
                added.append({"cn": _pure, "en": en, "how": "pure-name", "raw": cn,
                              "in_ggg": _pure in eq_uniq})
    out.sort(key=lambda m: m["en"])
    print("\n主源(bulk) %d 条 + 旧表补充 %d 条 = %d 条" % (len(out) - len(added), len(added), len(out)))
    for a in added[:24]:
        print("  [补 %s%s] %s -> %s" % (a["how"], "" if a.get("in_ggg", True) else " ·GGG清单未收录",
              str(a["raw"])[:44], a["cn"]))

    # 3) PoB2 有但仍无 CN 名的（需网络补：fill_lexicon.py --refresh）
    got = {m["en"] for m in out}
    gaps = [u for u in pob2_uniq if u not in got]
    print("\nPoB2 里还没有 CN 名的 unique: %d / %d" % (len(gaps), len(pob2_uniq)))
    for g in gaps[:20]:
        print("  - " + g)

    # 4) GGG 装备类清单里未对照的
    covered = {m["cn"] for m in out}
    missing = sorted(eq_uniq - covered)
    print("\nGGG 装备类清单未对照: %d / %d" % (len(missing), len(eq_uniq)))
    for m in missing[:20]:
        print("  - " + m)

    if "--write" in sys.argv:
        (DATA / "unique_cn_en.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print("\n已写 %s（%d 条）" % (DATA / "unique_cn_en.json", len(out)))
    else:
        print("\n（只报告；加 --write 才写回）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())