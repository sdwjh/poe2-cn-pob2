#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建 lexicon.json（公式化：GGG 侧全集 -> CN/EN 对照）

移植自 pob4agents/poe2/build_lexicon.py（上游是官方 GGG API 轨道）。
原理：
  - 词典里的每个英文名必须在 **PoB2 原版库**（Data/{Bases,ModRunes,Gems,Uniques}）里存在，
    否则不进词典 —— 这是"不能猜"的可执行形式。
  - 词缀走 GGG stat id 锚定（stat_templates.json），不做文本翻译。
  - 可重跑：版本更新后重跑本脚本即可重建词典。

数据来源（全部为 GGG 原版，无猜测）：
  EN 侧: poe2-engine/PoE2Game/Data/{Bases,ModRunes,Gems,Uniques}/*.lua  （GGG 原版数据）
  CN 侧: GGG 国服 trade API  data/items  +  poe2db /cn/ 页面（slug 即英文名）
  词缀: GGG stat id 锚定的 stat_templates.json

用法:  python poe2/build_lexicon.py
"""
import json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
G = HERE.parent.parent / "poe2-engine" / "PoE2Game"   # 仓库级 junction


def load(n, d=None):
    try:
        return json.loads((DATA / n).read_text(encoding="utf-8"))
    except Exception:
        return d


def ggg_bases():
    s = set()
    #  1.0 起 itemBases 的键是 GGG 元数据路径， 显示名在 name 字段 ->  走共用解析器
    from engine_data import pob2_base_names
    return pob2_base_names()


def ggg_runes():
    t = (G / "Data" / "ModRunes.lua").read_text(encoding="utf-8")
    return set(re.findall(r'^\t\["((?:[^"\\]|\\.)+)"\]\s*=\s*\{', t, re.M))


def ggg_uniques():
    s = set()
    for f in (G / "Data" / "Uniques").glob("*.lua"):
        for m in re.finditer(r'\[\[\s*([\s\S]*?)\]\]', f.read_text(encoding="utf-8")):
            h = m.group(1).split("\n")[0].strip()
            if h and not h.startswith("--"):
                s.add(h.split(",")[0].strip())
    return s


def ggg_gems():
    t = (G / "Data" / "Gems.lua").read_text(encoding="utf-8")
    names = set(re.findall(r'\n\s*name = "([^"]*)"', t))
    bases = set(re.findall(r'\n\s*baseTypeName = "([^"]*)"', t))
    return names, bases


# ═══════════════════════════════════════════════════════════════════════
#  GGG 原版结构的三条确定性规则（不是猜测，是 GGG 自己的命名结构）：
#
#  1) PoB2 的 Data/Bases 里，少数 base 带 "(...)" 变体后缀（如
#     "Shrine Sceptre (Purity of Cold)"）。GGG 的基础类型只有 "Shrine Sceptre"，
#     括号里是【变体/词缀限定】。=> 归一到核心 base 名。
#  2) PoB2 的 Data/Uniques/jewel.lua 里的传奇珠宝，同时也是 GGG 的 unique，
#     所以 unique 域必须合并 jewel 域，否则闸门会误报缺失。
#  3) PoB2 的 Data/Gems.lua 里有 "Companion: {0}" / "Spectre: {0}" 这类
#     【内部占位名】（技能变体模板），不是 GGG 的物品/宝石，不该进词典。
# ═══════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════════════
#  覆盖规则：poe2db 的对照若其【英文名在 PoB2 原版库里存在】，则覆盖旧词典。
#   理由：旧词典是早期手工/模糊匹配的结果，实测有 5 处错误映射
#   （克尔的狩猎->Rune of the Hunt 实为 Kolr's Hunt；
#     乌崔德的星辰->Legacy of Starkonja's Head 实为 Uhtred's Sidereus；
#     Legacy of Mjölner/Mórrigan's Insight 的重音与撇号差异等）。
#   只有当 poe2db 的英文名能被 PoB2 原版数据确认存在时，才允许覆盖 ——
#   这样既修正错映射，又不会引入 PoB2 不认的英文名。
# ═══════════════════════════════════════════════════════════════════════

def table_of(pairs):
    """pairs: [{cn,en}] -> {"cn": {...}, "en": {...}}"""
    cn, en = {}, {}
    for x in pairs:
        c, e = x.get("cn"), x.get("en")
        if not c or not e:
            continue
        cn.setdefault(c, e)
        en.setdefault(e, c)
    return {"cn": cn, "en": en}


def main():
    src = {
        "base": load("base_cn_en_full.json") or [],
        "unique": (load("unique_cn_en.json") or []) + (load("unique_bulk.json") or []),
        "rune": (load("rune_cn_en.json") or []) + (load("rune_bulk.json") or []),
        "gem_support": load("support_gem_bulk.json") or [],
        "gem_skill": load("skill_bulk.json") or [],
        "jewel_unique": load("jewel_legendary_cn_en.json") or [],
    }
    lex = {"version": "auto", "domains": {}, "stats": load("stat_templates.json") or []}
    # ═══════════════════════════════════════════════════════════════════════
    # 手动补充：国服 1.0 改了名，但 GGG 的 CN stat 清单还没跟上 -> 重建词典时带不上。
    #   每一行都必须能对上 PoB2 原版库里的英文名，否则不许进来（同词典的规矩）。
    #   末日迫近 = Impending Doom（PoB2: Metadata/Items/Gems/SkillGemImpendingDoomSupport，
    #     gameId=SupportGemImpendingDoom, gemType=Support）。GGG 侧仍是 1.0 之前的
    #     「末日将至」。注意别和 Imminent Doom（SkillGemImpendingDoomTwoSupport，残响类）混。
    MANUAL_ALIASES = {
        "gem_support": [("末日迫近", "Impending Doom")],
    }
    # PoB2 原版英文名集合（用于验证覆盖）
    _pob_en = set()
    for _s in (ggg_bases(), ggg_runes(), ggg_uniques()):
        _pob_en |= _s
    _gs, _gu = ggg_gems()
    _pob_en |= _gs | _gu
    _valid = {}
    for _k, _v in src.items():
        _d = lex["domains"].setdefault(_k, {"cn": {}, "en": {}})
        for _x in _v:
            _c2, _e2 = _x.get("cn"), _x.get("en")
            if not _c2 or not _e2:
                continue
            #  PoB2 验证：英文名必须在 PoB2 原版库里（或属于本域）
            if _e2 in _pob_en:
                _valid.setdefault(_k, []).append({"cn": _c2, "en": _e2})
    # ═══════════════════════════════════════════════════════════════════════
    # 构建各域（纯查表，先到先得；源文件已由 fill 阶段做过 PoB2 验证）
    for k, v in src.items():
        lex["domains"][k] = table_of(v)
    # 规则 2：GGG 的 unique 库含传奇珠宝 -> unique 域合并 jewel 域
    _ju = lex["domains"].setdefault("unique", {"cn": {}, "en": {}})
    _jw = lex["domains"].get("jewel_unique") or {"cn": {}, "en": {}}
    for _c, _e in _jw.get("cn", {}).items():
        if _e and not _e.startswith("("):
            _ju["cn"].setdefault(_c, _e)
            _ju["en"].setdefault(_e, _c)
    # 规则 1：GGG 的括号变体 base -> 核心 base
    _b2 = lex["domains"]["base"]
    for _en in sorted(ggg_bases()):
        _core = re.sub(r"\s*\([^)]*\)", "", _en).strip()
        if _core != _en and _core in _b2.get("en", {}):
            _cn2 = _b2["en"][_core]
            _b2["cn"].setdefault(_cn2, _en)
            _b2["en"].setdefault(_en, _cn2)
    # 手动补充合并（放在最后：源表之外的国服 1.0 新名）
    for _dom, _pairs in MANUAL_ALIASES.items():
        _d = lex["domains"].setdefault(_dom, {"cn": {}, "en": {}})
        for _c, _e in _pairs:
            if _e in _pob_en:
                _d["cn"].setdefault(_c, _e)
                _d["en"].setdefault(_e, _c)
    (DATA / "lexicon.json").write_text(json.dumps(lex, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
    print("lexicon.json 已生成")
    for k, v in lex["domains"].items():
        print("  %-14s CN=%-6d EN=%-6d" % (k, len(v["cn"]), len(v["en"])))
    print("  %-14s %d" % ("stats", len(lex["stats"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
