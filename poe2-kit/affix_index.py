#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全游戏词条来源索引：词条族 -> 全游戏 stat -> 可算性与国服存在性。

这一层回答三个问题：

  1. 某个词条族在全游戏里有哪些 stat（stat_templates.json 按族的英文正则匹配）。
  2. 这些 stat 在国服当前版本是否存在（market_cn/stats.json 是国服官方交易行清单）。
  3. PoB2 能不能算（族定义里的 pob2 字段；declared_not_modeled 的族走盲区表，
     用机制公式估上界，不当 0 混进优化器噪声）。

也提供文本归类：把一句词缀文本（装备词缀 / 天赋节点词缀 / 暗金 raw 行）
归到它命中的词条族，用于缺口表比对当前配装。

全部确定性规则，不调 LLM。
"""
import json
import os
import re
from pathlib import Path

import affix_families as af

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()

_CN_IDS = None
_PASSIVE = None
_MATCHERS = None


def cn_stat_ids():
    """国服官方交易行当前的 stat id 集合（market_cn/stats.json）。"""
    global _CN_IDS
    if _CN_IDS is None:
        ids = set()
        p = DATA / "market_cn" / "stats.json"
        try:
            j = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            j = {}
        for seg in (j.get("result") or []):
            for e in (seg.get("entries") or []):
                i = e.get("id")
                if i:
                    ids.add(str(i))
        _CN_IDS = ids
    return _CN_IDS


def passive_nodes():
    """天赋节点表（data/passive_nodes.json）。"""
    global _PASSIVE
    if _PASSIVE is None:
        p = DATA / "passive_nodes.json"
        if not p.is_file():
            raise RuntimeError("缺 data/passive_nodes.json（跑 build_affix_sources.py 重建）")
        _PASSIVE = json.loads(p.read_text(encoding="utf-8"))
    return _PASSIVE


def _matchers(as_text=False):
    global _MATCHERS
    key = "text" if as_text else "stat"
    if _MATCHERS is None:
        _MATCHERS = {}
    if key not in _MATCHERS:
        out = {}
        for fid in (af._table().get("families") or {}):
            out[fid] = af._family_matchers(fid, as_text=as_text)
        _MATCHERS[key] = out
    return _MATCHERS[key]


_PCT_RANGE = re.compile(r"\(\d+(?:\.\d+)?-\d+(?:\.\d+)?\)%")
_PCT = re.compile(r"\d+(?:\.\d+)?%")
_RANGE = re.compile(r"\(?\d+(?:\.\d+)?-\d+(?:\.\d+)?\)?")
_NUM = re.compile(r"\d+(?:\.\d+)?")


def normalize_text(text):
    """词缀文本归一化：把数字换成 #。

    ★ stat 模板里的数字占位符是 "#"（"Adds # to # Physical Damage to Attacks"），
    ★ 真实词缀文本是具体数字（"Adds (1-2) to 3 Physical Damage to Attacks"），
    ★ 归一化到同一形态后才能用同一张匹配表。
    """
    s = str(text or "")
    s = _PCT_RANGE.sub("#%", s)
    s = _PCT.sub("#%", s)
    s = _RANGE.sub("#", s)
    s = _NUM.sub("#", s)
    return s

def classify_text(text):
    """一句词缀文本 -> 命中的词条族 id 列表。

    ★ 文本先归一化数字（normalize_text），★ 再用 stat 模板形态的匹配表，
    ★ 所以 "Adds 259 to 409 Fire Damage" 与 "Adds # to # Fire Damage" 命中同一个族。
    """
    if not text:
        return []
    s = normalize_text(text)
    out = []
    for fid, ms in _matchers(as_text=False).items():
        for field, rx in ms:
            if field != "en":
                continue
            if rx.search(s):
                out.append(fid)
                break
    return out


def family_index():
    """词条族 -> 全游戏来源统计。

    每族给：stat 总数、国服当前版本存在的数量、PoB2 可算性、
    全游戏 stat 清单（id + 英文 + 中文）。
    """
    cn = cn_stat_ids()
    t = af._table()
    out = {}
    for fid, spec in (t.get("families") or {}).items():
        stats = af.stats_in_family(fid)
        cn_n = sum(1 for s in stats if str(s.get("id")) in cn)
        out[fid] = {
            "id": fid,
            "name_cn": spec.get("name_cn") or fid,
            "line": spec.get("line") or "output",
            "pob2": spec.get("pob2") or "unresolved",
            "note": spec.get("note"),
            "stat_count": len(stats),
            "cn_count": cn_n,
            "cn_available": cn_n > 0,
            "stats": [{"id": s.get("id"), "en": s.get("en"), "cn": s.get("cn"),
                       "cn_present": str(s.get("id")) in cn} for s in stats],
        }
    return out


def blind_spot_families(index=None):
    """盲区族清单（pob2 = declared_not_modeled）。

    这些族在 PoB2 里算不准或算不了，★ 走机制上界估算，★ 不当 0 混进优化器噪声。
    """
    idx = index if index is not None else family_index()
    return [v for _k, v in sorted(idx.items()) if v.get("pob2") == "declared_not_modeled"]


def base_type(base_name):
    """基底名 -> PoB2 的物品类型（data/passive_nodes.json 的 base_types）。"""
    bt = passive_nodes().get("base_types") or {}
    return bt.get(str(base_name or ""))


def _unique_mod_lines():
    """PoB2 uniqueDB -> [(基底名, 词缀文本行)]。

    词缀行用 build_role_candidates.parse_raw 解析（与候选池同一口径），
    属性行（Armour: 347 这种）不算词缀。
    """
    import build_role_candidates as brc
    p = DATA / "pob2_uniques_db.json"
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []
    out = []
    for u in (j.get("uniques") or []):
        _exp, _imp = brc.parse_raw(u.get("raw"), u.get("name"), u.get("base"))
        for t in (list(_exp or []) + list(_imp or [])):
            out.append((str(u.get("base") or ""), str(t)))
    return out





_SLOT_FAMILIES = None


def _base_slot_data():
    """基底标签表与词缀 weightKey 表（data/passive_nodes.json 里）。"""
    pn = passive_nodes()
    return (pn.get("base_tags") or {}), (pn.get("item_mods") or [])


def slot_families():
    """基底名 -> 该基底上能出现的词条族。

    判据是 PoB2 自己的规则（Classes/Item.lua:1991-2008 的 GetModSpawnWeight）：
    词缀的 weightKey 里有一个键命中该基底的 tags，且对应权重大于 0，
    ★ 这个词缀就能出现在该基底上。

    ★ 生存线的族对所有部位都成立（★ 生命/护甲这些哪个部位都能出），
    ★ 所以只对输出线做部位过滤。
    """
    global _SLOT_FAMILIES
    if _SLOT_FAMILIES is not None:
        return _SLOT_FAMILIES
    bases, mods = _base_slot_data()
    out = {}
    for base, spec in bases.items():
        tags = set(spec.get("tags") or [])
        fams = set()
        for m in mods:
            keys = m.get("keys") or []
            vals = m.get("vals") or []
            ok = False
            # ★ PoB2 的规则（Classes/Item.lua:1994-1999）：★ weightKey 按顺序找，
            #   ★ 第一个命中基底 tags 的键说了算，★ 它的权重大于 0 才算这个基底能出这条词缀
            for i, k in enumerate(keys):
                if k not in tags:
                    continue
                v = vals[i] if i < len(vals) else 0
                ok = v > 0
                break
            if not ok:
                continue
            for fid in classify_text(m.get("text") or ""):
                fams.add(fid)
        out[base] = sorted(fams)
    _SLOT_FAMILIES = out
    return out


def families_for_slot(base_name, wanted):
    """某个基底上「该找的词条族」= 想要的族 ∩ 该基底实际能出的族。

    ★ 基底查不到时返回全部想要的族（★ 不谎称该部位没有这个词缀）。
    """
    sf = slot_families()
    allow = sf.get(str(base_name or ""))
    if allow is None:
        return list(wanted)
    allow = set(allow)
    return [f for f in wanted if f.get("family") in allow or f.get("line") != "output"]

_FAMILY_AFFIX = None


_OIL_SET = None


def oil_boostable(text):
    """这条词缀能不能被涂油放大。

    ★ 判据是 PoB2 的 Data/ModScalability.lua 的 isScalable 标志
    （★ 1.0 的天赋树快照里没有涂油数据，★ 可缩放性就是 PoB2 自己的口径）。
    ★ 文本先归一化数字，★ 因为 ModScalability 用 "#" 占位而节点词缀是真实数字。
    """
    global _OIL_SET
    if _OIL_SET is None:
        _OIL_SET = set()
        for _k in (passive_nodes().get("scalable") or {}):
            _OIL_SET.add(normalize_text(_k))
    if not text:
        return False
    return normalize_text(text) in _OIL_SET

def family_affixes(base_name):
    """基底 -> {词条族: [词缀文本...]}。

    ★ 词缀文本来自 PoB2 自己的 Data/ModItem.lua / ModJewel.lua / ModCharm.lua，
    ★ 出现条件按 Classes/Item.lua:1991-2008 的规则（weightKey 撞 base.tags 且权重大于 0）。
    """
    global _FAMILY_AFFIX
    if _FAMILY_AFFIX is None:
        bases, mods = _base_slot_data()
        out = {}
        for base, spec in bases.items():
            tags = set(spec.get("tags") or [])
            fams = {}
            for m in mods:
                ok = False
                keys = m.get("keys") or []
                vals = m.get("vals") or []
                # ★ 同上：★ 首个命中键说了算
                for i, k in enumerate(keys):
                    if k not in tags:
                        continue
                    v = vals[i] if i < len(vals) else 0
                    ok = v > 0
                    break
                if not ok:
                    continue
                for fid in classify_text(m.get("text") or ""):
                    fams.setdefault(fid, []).append(m.get("text") or "")
            out[base] = fams
        _FAMILY_AFFIX = out
    return _FAMILY_AFFIX.get(str(base_name or "")) or {}


# ★ 条件型与召唤型的词缀不适合当「这个部位能补这条」的代表性候选：
#   它们要么依赖别的来源（Minions have），要么只在特定范围生效。
_SPECIAL_PREFIX = ("Minions have", "Notable Passive", "Small Passive",
                    "Allies in your Presence", "Players have", "Enemies")


# ★ 词缀里的限定语与技能标签对不上时，★ 这条词缀对当前技能无效，★ 要排除。
#   例：近战主输出 + 戒指出「对法术的暴击率提高」-> ★ 装了也不涨 DPS。
_CONTRADICT = {
    "spell": ("spell skills have", "for spells", "spell damage", "spell skills"),
    "attack": ("for spells",),
    "melee": ("for spells", "projectile damage"),
}


def _contradicts(text, tags):
    """这条词缀的限定语与技能标签是否冲突（★ 只看明确的类型限定语）。"""
    _t = str(text or "").lower()
    if "spell" in tags and "attack" not in tags:
        if any(k in _t for k in _CONTRADICT["spell"]):
            return True
    if "attack" in tags and "spell" not in tags:
        if any(k in _t for k in _CONTRADICT["attack"]):
            return True
    if "melee" in tags and "projectile" not in tags:
        if any(k in _t for k in _CONTRADICT["melee"]):
            return True
    return False


def family_affix(base_name, family, tags=None):
    """某个基底上能承载某词条族的一条真实词缀文本（没有则 None）。

    ★ 优先取标准形态的词缀（短、不带条件前缀），★ 再退到任意一条。
    ★ tags 给了技能标签时：★ 与技能冲突的限定语（★ 如「对法术的暴击率」对近战主输出）
    ★ 一律排除，★ 因为那种词缀装了也不对该技能生效。
    """
    lst = family_affixes(base_name).get(family) or []
    if not lst:
        return None
    _tags = set(tags or [])
    if _tags:
        _ok = [t for t in lst if not _contradicts(t, _tags)]
        if _ok:
            lst = _ok
    plain = [t for t in lst if not t.startswith(_SPECIAL_PREFIX)]
    pool = plain or lst
    pool = sorted(set(pool), key=lambda t: (len(t), t))
    return pool[0]


    """某个基底上能承载某词条族的一条真实词缀文本（没有则 None）。

    ★ 优先取标准形态的词缀（短、不带条件前缀），再退到任意一条。
    """
    lst = family_affixes(base_name).get(family) or []
    if not lst:
        return None
    plain = [t for t in lst if not t.startswith(_SPECIAL_PREFIX)]
    pool = plain or lst
    pool = sorted(set(pool), key=lambda t: (len(t), t))
    return pool[0]


def wanted_family_ids(families):
    """词条族列表 -> 族 id 集合（core + secondary，★ 排除 irrelevant）。"""
    out = set()
    for f in families or []:
        if f.get("weight") == "irrelevant":
            continue
        fid = f.get("family") or f.get("id")
        if fid:
            out.add(fid)
    return out

def source_pool(kind, index=None):
    """某类来源（装备 / 天赋 / 升华 / 珠宝 / 护符 / 辅助）里能命中词条族的东西。

    kind 取值：passive / ascendancy / jewel / charm / support / equip
    返回 [{family, text, cn, source, source_id}]。
    """
    out = []
    if kind in ("passive", "ascendancy"):
        nodes = (passive_nodes().get("nodes") or {})
        for nid, nd in sorted(nodes.items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else 0):
            is_asc = bool(nd.get("ascendancy"))
            if kind == "ascendancy" and not is_asc:
                continue
            if kind == "passive" and is_asc:
                continue
            for txt in (nd.get("stats") or []):
                for fid in classify_text(txt):
                    out.append({"family": fid, "text": txt, "cn": None,
                                "source": kind, "source_id": nid,
                                "name": nd.get("name"),
                                "ascendancy": nd.get("ascendancy"),
                                "isJewelSocket": bool(nd.get("isJewelSocket"))})
    return out


if __name__ == "__main__":
    import sys
    idx = family_index()
    if "--blind" in sys.argv:
        for b in blind_spot_families(idx):
            print("  %-18s %-12s %s" % (b["id"], b["name_cn"], b.get("note") or ""))
        raise SystemExit(0)
    for fid, v in sorted(idx.items()):
        print("  %-18s %-14s %-10s pob2=%-20s stat %3d / 国服 %3d"
              % (fid, v["name_cn"], v["line"], v["pob2"], v["stat_count"], v["cn_count"]))
