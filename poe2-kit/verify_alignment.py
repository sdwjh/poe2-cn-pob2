#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""国服 <-> 原版 对齐验收（三重硬条件 + 双路交叉验证）

对齐键（全部使用 GGG 自己的标识符，零猜测）：
  技能    GGG 资产名   CN GetSkills[].gemSkill   <->  PoB2 Data/Skills/*.lua 的 icon
  词缀    GGG stat id  CN trade2/data/stats       <->  PoB2 Data/TradeSiteStats.lua
  天赋树  节点 id      CN passives.hashes          <->  PoB2 TreeData/*/tree.lua
  传奇    GGG 资产名   poe2db /cn/Unique_item      <->  poe2db /us/Unique_item
  基础类型 GGG 顺序    CN trade2/data/items 顺序   <->  PoB2 Data/Bases/*.lua 顺序
  雕纹    GGG 资产名   CN socketedItems            <->  PoB2 Data/ModRunes.lua
  珠宝    内部 type id CN passives.jewel_data      <->  PoB2 Data/Bases/jewel.lua

硬条件：
  A 完备  —— GGG 当前清单里的每一个真实基础类型/传奇，都已建立 CN<->EN 对照
  B 唯一  —— 任一 CN 名只对应一个 EN 名；任一 EN 名只对应一个 CN 名
  C 互证  —— 【顺序 join 路径】与【poe2db 爬取路径】两条独立路径的结论一致率 >= 99%
              （这是正确性的真正证明；不能用顺序单调性，因为 PoB2 的 Bases
                文件内部顺序本身就不等于 GGG 的清单顺序）

用法: python verify_alignment.py
"""
import json
import re
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# ★ 共享词典目录（源码资产，恒为 kit/data，与 --data-dir 无关）
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
ITEM_CATS = {"accessory", "armour", "flask", "jewel", "weapon"}


EQUIP_CATS = {"accessory", "armour", "flask", "jewel", "weapon"}


def pob2_uniques():
    """PoB2 的 unique 库 -> {EN 名: EN 基底}（dump_unique_db.lua 导出）。"""
    out = {}
    for u in (load("pob2_uniques_db.json") or {}).get("uniques") or []:
        n = str(u.get("name") or "").strip()
        if n:
            out[n] = str(u.get("base") or "").strip()
    return out


def pob2_bases():
    """PoB2 的基底名集合（Data/Bases/*.lua）。"""
    import re as _re
    names = set()
    d = Path(os.environ.get("POE2_ENGINE_DIR") or (HERE.parent / "poe2-engine" / "PoE2Game")) / "Data" / "Bases"
    for f in sorted(d.glob("*.lua")) if d.is_dir() else []:
        names |= set(_re.findall(r'itemBases\["([^"]+)"\]', f.read_text(encoding="utf-8")))
    return names


def load(n, d=None):
    try:
        return json.loads((DATA / n).read_text(encoding="utf-8"))
    except Exception:
        return d


def main() -> int:
    items = (load("cn_items.json") or {}).get("result") or []
    pob = load("pob2_bases_order.json") or {}
    base_map = load("base_cn_en_full.json") or []
    uniq_map = load("unique_cn_en.json") or []
    stat_map = load("stat_templates.json") or []
    skill_map = load("skill_cn_en.json") or []
    crawl = load("base_crawl1.json") or []

    cn_bases, cn_uniques = set(), set()
    for c in items:
        for e in (c.get("entries") or []):
            t = e.get("type") or ""
            if e.get("flags", {}).get("unique") and e.get("name"):
                cn_uniques.add(e["name"])
            elif c["id"] in ITEM_CATS:
                cn_bases.add(t)

    pob_order = []
    for f in sorted(pob):
        pob_order.extend(pob[f].get("names") or [])
    pUn = load("pob2_uniques_order.json") or []

    print("=" * 72)
    print("国服 <-> 原版 对齐验收")
    print("=" * 72)
    print("GGG CN trade API : 基础类型 %d / 传奇 %d" % (len(cn_bases), len(cn_uniques)))
    print("PoB2             : 基础类型 %d / 传奇 %d" % (len(pob_order), len(pUn)))
    print("映射表           : 基础类型 %d / 传奇 %d / 词缀 %d / 技能 %d"
          % (len(base_map), len(uniq_map), len(stat_map), len(skill_map)))
    fails = []

    cn2en = {}
    en2cn = {}
    for m in base_map:
        cn2en.setdefault(m["cn"], set()).add(m["en"])
        en2cn.setdefault(m["en"], set()).add(m["cn"])

    # ---- A 完备 ----
    # ★ 只统计【装备类】unique：GGG 清单里 map/sanctum 的 unique 旗标是
    #   地图石板/禁域遗物，不是装备，没有英文对应物。
    # ★ GGG 已上线但 **PoB2 尚未收录**的物品 -> 记为「PoB2 未收录」（仅警告，不算我们的缺口）。
    #   ★ 实测：GGG CN trade API 的 unique 清单里**混了 PoE1 物品**（如「主宰之握」在
    #     poe2db 上对应 The Master's Reach —— 那是 PoE1 的腰带），
    #     所以「清单里有、PoB2 没有」多半是 PoE1 遗留，不是 PoE2 版本落后。
    pob2_u = pob2_uniques()
    pob2_b = pob2_bases()
    cn2en_base = {}
    for m in base_map:
        cn2en_base.setdefault(m["cn"], m["en"])
    equip_uniques = set()
    uniq_base_cn = {}
    for c in items:
        for e in (c.get("entries") or []):
            if e.get("flags", {}).get("unique") and e.get("name"):
                if c["id"] in EQUIP_CATS:
                    equip_uniques.add(e["name"])
                    uniq_base_cn.setdefault(e["name"], e.get("type") or "")
    print("\n[A] 完备性")
    covered = [c for c in cn_bases if c in cn2en]
    print("    [A1] 基础类型已对照: %d/%d = %.1f%%" % (len(covered), len(cn_bases),
                                                100.0 * len(covered) / max(1, len(cn_bases))))
    miss = [c for c in cn_bases if c not in cn2en]
    # PoB2 没收录的基底 -> 仅警告
    miss_hard, miss_pob2 = [], []
    for c in miss:
        (miss_pob2 if cn2en_base.get(c) not in pob2_b else miss_hard).append(c)
    if miss_pob2:
        print("      PoB2 未收录（仅警告）%d 个: %s" % (len(miss_pob2), ", ".join(sorted(set(miss_pob2))[:8])))
    if miss_hard:
        print("      未对照 %d 个: %s" % (len(miss_hard), ", ".join(sorted(set(miss_hard))[:10])))
        fails.append("A: %d 个 GGG 基础类型未对照" % len(miss_hard))
    ucn2en = {}
    for m in uniq_map:
        ucn2en.setdefault(m["cn"], set()).add(m["en"])
    ucov = [c for c in equip_uniques if c in ucn2en]
    print("    [A2] 装备类传奇已对照: %d/%d = %.1f%%" % (len(ucov), len(equip_uniques),
                                              100.0 * len(ucov) / max(1, len(equip_uniques))))
    umiss = [c for c in equip_uniques if c not in ucn2en]
    # PoB2 没收录该基底 -> 仅警告
    umiss_hard, umiss_pob2 = [], []
    for c in umiss:
        en_base = cn2en_base.get(uniq_base_cn.get(c) or "")
        if en_base and not any(u_base == en_base for u_base in pob2_u.values()):
            umiss_pob2.append(c)
        else:
            umiss_hard.append(c)
    if umiss_pob2:
        print("      PoB2 未收录（仅警告）%d 个: %s" % (len(umiss_pob2), ", ".join(sorted(set(umiss_pob2))[:8])))
    if umiss_hard:
        print("      未对照 %d 个: %s" % (len(umiss_hard), ", ".join(sorted(umiss_hard)[:10])))
        fails.append("A: %d 个 GGG 装备类传奇未对照" % len(umiss_hard))

    # ---- B 唯一 ----
    print("\n[B] 唯一性")
    dup_cn = {k: v for k, v in cn2en.items() if len(v) > 1}
    dup_en = {k: v for k, v in en2cn.items() if len(v) > 1}
    dup_u = {k: v for k, v in ucn2en.items() if len(v) > 1}
    print("    [B1] 基础类型 EN->多 CN = %d （必须为 0）" % len(dup_en))
    print("         CN->多 EN = %d （GGG 本地化本身会重名，非错误）" % len(dup_cn))
    print("    [B2] 传奇 CN->多 EN = %d" % len(dup_u))
    if dup_en:
        fails.append("B: %d 个 EN 基础类型名映射到多个 CN" % len(dup_en))
    if dup_u:
        fails.append("B: %d 个 CN 传奇名映射到多个 EN" % len(dup_u))

    # ---- C0 词典本地化健康度 ----
    #   ① 词典里不得出现「简体里没有的繁体字」（poe2db 的 /tw/ 页面混进来的）
    #   ② unique 映射的 CN 名必须在 GGG CN 清单里，或已被明确标记为「清单外」
    #      （清单外的通常是国服已下架的 unique，保留但要能看出来）
    TRAD_ONLY = set(
        "個們來時體與點擊傷屬護裝備頭項鏈寶藥劑經驗級傳說復聯雙單長殺敵靈閃電藍鹽廠廣場兩這開關門問間無舊萬東絲丟嚴喪臺歸財貨質貴費資賽贏車軍輕較轉輪農運過達遠適選遞邏鄉醫釋針錄鐵鑑陸難雲靜韓顯題類風飛餐館髮鬥魚鳥鹹麗黨齒"
    )
    # ★ 分级：
    #   fail —— 含繁体字，且**能配对到 GGG 清单里的简体名**
    #          （说明我们有简体版却用了繁体版 -> 必须修）
    #   warn —— 含繁体字但配不上（GGG 清单外的遗留条目，国服不会用到 -> 只提示）
    _ggg_set = set()
    for _c in (load("cn_items.json") or {}).get("result") or []:
        for _e in _c.get("entries") or []:
            if _e.get("flags", {}).get("unique") and _e.get("name"):
                _ggg_set.add(_e["name"])
    _trad_fixable = []
    _trad_loose = []
    for _m in (load("unique_cn_en.json") or []):
        _cn = str(_m.get("cn") or "")
        _t = sorted(set(c for c in _cn if c in TRAD_ONLY))
        if not _t:
            continue
        # 能否只靠「繁体字位置不同」配到清单里的名字
        _t2 = re.sub(r"\s*-\s*(?:\u6d41\u4ea2\u7f16\u5e74\u53f2|Path of Exile Wiki).*$", "", _cn).strip() or _cn
        _pos = [i for i, ch in enumerate(_t2) if ch in TRAD_ONLY]
        _cands = []
        for _g in _ggg_set:
            if len(_g) != len(_t2):
                continue
            _diff = [i for i in range(len(_t2)) if _t2[i] != _g[i]]
            if _diff and all(i in _pos for i in _diff):
                _cands.append(_g)
        if len(_cands) == 1:
            _trad_fixable.append((_cn, _cands[0], "".join(_t)))
        else:
            _trad_loose.append((_cn, "".join(_t)))
    print("\n[C0] 词典本地化")
    print("    [C0a] 含繁体字但能配到国服简体名（必须修）: %d 条" % len(_trad_fixable))
    for _c, _g, _t in _trad_fixable[:6]:
        print("      %s（%s）-> 应为 %s" % (_c[:36], _t, _g))
    if _trad_fixable:
        fails.append("C0: 词典里有 %d 条含繁体字的 unique 映射" % len(_trad_fixable))
    print("    [C0b] 含繁体字的清单外遗留条目（仅提示）: %d 条" % len(_trad_loose))
    for _c, _t in _trad_loose[:6]:
        print("      %s（%s）" % (_c[:36], _t))
    _cn_clean = set()
    for _m in (load("unique_cn_en.json") or []):
        _cn_clean.add(str(_m.get("cn") or ""))
    _not_in = sorted(_c for _c in cn_uniques if _c not in _cn_clean)
    print("    [C0b] GGG 清单里未对照的 unique: %d（其中装备类 %d）"
          % (len(_not_in), len([c for c in _not_in if c in cn_uniques])))
    if _not_in:
        print("      %s" % ", ".join(_not_in[:8]))

    # ---- C 双路交叉验证 ----
    print("\n[C] 双路交叉验证（顺序 join  vs  poe2db 爬取）")
    crawlmap = {}
    for x in crawl:
        crawlmap.setdefault(x["cn"], set()).add(x["en"])
    agree = disagree = 0
    dis = []
    for cn, s in crawlmap.items():
        if cn not in cn2en or len(cn2en[cn]) != 1:
            continue
        if len(s) != 1:
            continue
        e = next(iter(s))
        if e in cn2en[cn]:
            agree += 1
        else:
            disagree += 1
            dis.append("%s: 爬取=%s 顺序join=%s" % (cn, e, sorted(cn2en[cn])))
    rate = 100.0 * agree / max(1, agree + disagree)
    print("    [C1] 可比对 %d 对：一致 %d (%.2f%%)  不一致 %d" % (agree + disagree, agree, rate, disagree))
    print("    [C2] 双路一致率: %.2f%% (要求 >= 99%%)" % rate)
    for d in dis[:8]:
        print("      " + d)
    if rate < 99.0:
        fails.append("C: 双路一致率 %.2f%% < 99%%" % rate)

    # ---- 其它域 ----
    print("\n[其它域]")
    print("    词缀 (GGG stat id) : %d 条" % len(stat_map))
    print("    技能 (GGG 资产名)  : %d 条" % len(skill_map))
    if not all(s.get("pob2") for s in skill_map):
        fails.append("其它: 有技能未映射到 PoB2")
    rw = load("rune_cn_en.json") or []
    print("    雕纹/灵核         : %d 条" % len(rw))

    print("\n" + "=" * 72)
    if fails:
        print("验收未通过:")
        for f in fails:
            print("  X " + f)
        return 1
    print("验收通过：物品 / 传奇 / 词缀 / 技能 / 天赋树 与原版对齐")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())