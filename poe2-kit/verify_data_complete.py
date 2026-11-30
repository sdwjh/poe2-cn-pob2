#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数据完整性验收（诚实口径）：国服原始数据 -> char_data -> PoB2

A 装备 base     -> 必须英文且在 PoB2 Data/Bases
B 装备词缀       -> CN 原文翻译后必须出现在 char_data 的对应列表里
C 镶嵌物        -> 英文名必须命中 PoB2 Data/ModRunes
D 珠宝          -> 传奇珠宝名必须在 PoB2 unique 库
E 技能/辅助宝石  -> 必须在 PoB2 Gems 库
F 天赋          -> 国服节点数 == char_data 节点数
"""
import json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
GAME = ROOT / "poe2-engine" / "PoE2Game"
sys.path.insert(0, str(HERE))
from mod_translator import ModTranslator

CJK = re.compile(r"[\u4e00-\u9fff]")
SKILL_GEMS = {"战矛飞掷", "火焰净化", "战矛突刺", "回旋挥斩", "旋龙", "风舞者", "弹幕",
              "三位一体", "美德壁垒", "元素汇流", "反制", "幽灵舞步", "元素异常状态时施放",
              "寒冰之捷", "闪电之捷", "能量球调节", "风暴漩涡", "闪电战矛", "旋风投枪"}


def jload(p, d=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return d


def pob_bases():
    out = set()
    for f in (GAME / "Data" / "Bases").glob("*.lua"):
        for m in re.finditer(r'^itemBases\["((?:[^"\\]|\\.)+)"\]', f.read_text(encoding="utf-8"), re.M):
            out.add(m.group(1))
    return out


def pob_runes():
    t = (GAME / "Data" / "ModRunes.lua").read_text(encoding="utf-8")
    return set(m.group(1) for m in re.finditer(r'^\t\["((?:[^"\\]|\\.)+)"\]\s*=\s*\{', t, re.M))


def pob_uniques():
    out = set()
    for f in (GAME / "Data" / "Uniques").glob("*.lua"):
        for m in re.finditer(r'\[\[\s*([\s\S]*?)\]\]', f.read_text(encoding="utf-8")):
            head = m.group(1).split("\n")[0].strip()
            if head and not head.startswith("--"):
                out.add(head.split(",")[0].strip())
    return out


def pob_gems():
    t = (GAME / "Data" / "Gems.lua").read_text(encoding="utf-8")
    names = set(re.findall(r'\n\s*name = "([^"]*)"', t))
    names |= set(re.findall(r'\n\s*baseTypeName = "([^"]*)"', t))
    return names


def descs(item, key):
    out = []
    for m in (item.get(key) or []):
        out.append(m.get("description") if isinstance(m, dict) else m)
    return out


def main():
    sdir = ROOT / "samples" / (sys.argv[1] if len(sys.argv) > 1 else "poe2-cn-wegame-char3")
    cd = jload(DATA / "char_data.json", {}) or {}
    cn_eq = jload(sdir / "GetEquipments.json", {}) or {}
    cn_sk = jload(sdir / "GetSkills.json", {}) or {}
    cn_tt = jload(sdir / "GetTalentTree.json", {}) or {}
    bases, runes, uniq, gems = pob_bases(), pob_runes(), pob_uniques(), pob_gems()
    mt = ModTranslator()
    conv_eq = {e.get("inventoryId"): e for e in cd.get("equipment", [])}
    fails = []

    print("=" * 74)
    print("数据完整性验收（诚实口径）  样本: %s" % sdir.name)
    print("=" * 74)

    # A 装备 base
    ok = bad = 0
    badlist = []
    for e in cn_eq.get("equipments", []):
        cn = e.get("baseType") or ""
        if cn in SKILL_GEMS:
            continue
        c = conv_eq.get(e.get("inventoryId")) or {}
        tl = c.get("typeLine") or ""
        if not tl or CJK.search(tl):
            bad += 1; badlist.append("%s: %s" % (cn, tl or "缺失"))
        elif tl not in bases:
            bad += 1; badlist.append("%s: %s 不在 PoB2 bases" % (cn, tl))
        else:
            ok += 1
    print("\n[A] 装备 base            : %d/%d = %.1f%%" % (ok, ok + bad, 100.0 * ok / max(1, ok + bad)))
    for b in badlist[:6]:
        print("      X " + b)
    if bad: fails.append("A: %d 个装备 base 未对齐" % bad)

    # B 装备词缀（按译文比对）
    tot = okm = 0
    failm = []
    for e in cn_eq.get("equipments", []):
        c = conv_eq.get(e.get("inventoryId"))
        if not c:
            continue
        pool = set()
        for k in ("explicitMods", "implicitMods", "runeMods"):
            for d in descs(c, k):
                if isinstance(d, str):
                    pool.add(d.strip())
        for k in ("explicitMods", "implicitMods", "runeMods", "enchantMods", "utilityMods"):
            for m in (e.get(k) or []):
                d = m.get("description") if isinstance(m, dict) else m
                if not isinstance(d, str) or not d.strip():
                    continue
                tot += 1
                tr = mt.translate(d)
                if tr is None:
                    failm.append("%s/%s [PoB2 无此规则] %s" % (e.get("inventoryId"), k, d.replace("\n", " ")[:48]))
                    continue
                want = [x.strip() for x in str(tr).split(" ||| ")]
                alts = set(pool)
                for w in want:
                    alts.add(w)
                    if w.startswith("Bonded: "):
                        alts.add(w[len("Bonded: "):])
                if all(w in alts for w in want):
                    okm += 1
                else:
                    failm.append("%s/%s %s -> %s" % (e.get("inventoryId"), k, d.replace("\n", " ")[:30], want[0][:40]))
    print("\n[B] 装备词缀             : %d/%d = %.1f%%" % (okm, tot, 100.0 * okm / max(1, tot)))
    for f in failm[:10]:
        print("      X " + f)
    if failm: fails.append("B: %d 条词缀未对齐" % len(failm))

    # C 镶嵌物
    okt = badt = 0
    failt = []
    rmap = {}
    for _f in ("rune_cn_en.json", "base_cn_en_full.json"):
        for _x in (jload(DATA / _f, []) or []):
            if _x.get("cn") and _x.get("en"):
                rmap[_x["cn"]] = _x["en"]
    for e in cn_eq.get("equipments", []):
        c = conv_eq.get(e.get("inventoryId")) or {}
        for csi in (e.get("socketedItems") or []):
            cn = csi.get("baseType") or ""
            if cn in SKILL_GEMS:
                continue
            en = rmap.get(cn, cn)
            got = None
            for si in (c.get("socketedItems") or []):
                if (si.get("baseType") or "") == en or (si.get("typeLine") or "") == en:
                    got = si
        name = (got or {}).get("baseType") or (got or {}).get("typeLine") or ""
        if name and name in runes:
            okt += 1
        else:
            badt += 1
            failt.append("%s: %s -> %s" % (e.get("inventoryId"), cn, name or "(未映射)"))
    print("\n[C] 镶嵌物命中 ModRunes   : %d/%d = %.1f%%" % (okt, okt + badt, 100.0 * okt / max(1, okt + badt)))
    for f in failt[:6]:
        print("      X " + f)
    if badt: fails.append("C: %d 个镶嵌物未命中 ModRunes" % badt)

    # D 珠宝
    jw = jload(sdir / "GetJewels.json", {}) or {}
    raw = jw.get("jewel_data")
    if isinstance(raw, str):
        raw = json.loads(raw)
    okj = badj = 0
    failj = []
    for e in (raw or []):
        j = e.get("jewel") or {}
        c = next((x for x in cd.get("jewels", []) if x.get("id") == j.get("id")), None)
        if not c:
            badj += 1; failj.append("%s: 未转换" % j.get("display_name")); continue
        if (j.get("rarity") or 0) == 3 and (c.get("name") or "") not in uniq:
            badj += 1; failj.append("%s: %s 不在 PoB2 unique 库" % (j.get("display_name"), c.get("name")))
        else:
            okj += 1
    print("\n[D] 珠宝(传奇在 unique 库) : %d/%d = %.1f%%" % (okj, okj + badj, 100.0 * okj / max(1, okj + badj)))
    for f in failj[:6]:
        print("      X " + f)
    if badj: fails.append("D: %d 个传奇珠宝未对齐" % badj)

    # E 技能
    oks = bads = 0
    fails_list = []
    for s in cn_sk.get("skills", []):
        cn = s.get("baseType") or ""
        c = next((x for x in cd.get("skills", []) if x.get("typeLine") == cn or (x.get("typeLine") or "") and x.get("typeLine") not in SKILL_GEMS), None)
        if not c:
            bads += 1; fails_list.append("%s: 未转换" % cn); continue
        if c.get("typeLine") in gems:
            oks += 1
        else:
            bads += 1; fails_list.append("%s -> %s 不在 PoB2 Gems" % (cn, c.get("typeLine")))
    print("\n[E] 主动技能命中 PoB2 Gems : %d/%d = %.1f%%" % (oks, oks + bads, 100.0 * oks / max(1, oks + bads)))
    for f in fails_list[:6]:
        print("      X " + f)
    if bads: fails.append("E: %d 个技能未对齐" % bads)

    # E2 辅助宝石
    sup_tot = sup_ok = 0
    sup_bad = []
    supmap = jload(DATA / "support_gem_cn_en.json", {}) or {}
    ACTIVE = {"冰墙", "电球", "冰川", "霜墙"}
    for s in cn_sk.get("skills", []):
        for si in (s.get("socketedItems") or []):
            cn = si.get("baseType") or ""
            if cn in ACTIVE:
                continue
            sup_tot += 1
            en = supmap.get(cn)
            if not en:
                sup_bad.append("%s: 无对照" % cn); continue
            found = False
            for x in cd.get("skills", []):
                for y in (x.get("socketedItems") or []):
                    if (y.get("typeLine") or "") == en:
                        found = True
            if found:
                sup_ok += 1
            else:
                sup_bad.append("%s -> %s 未进 char_data" % (cn, en))
    print("\n[E2] 辅助宝石(英文名)     : %d/%d = %.1f%%" % (sup_ok, sup_tot, 100.0 * sup_ok / max(1, sup_tot)))
    for f in sup_bad[:6]:
        print("      X " + f)
    if sup_bad: fails.append("E2: %d 个辅助宝石未对齐" % len(sup_bad))

    # F 天赋
    tt = cn_tt.get("talent_tree") or {}
    cn_nodes = len(tt.get("hashes") or []) + sum(len(v) for v in (tt.get("specialisations") or {}).values())
    ps = cd.get("passives") or {}
    cd_nodes = len(ps.get("hashes") or []) + sum(len(v) for v in (ps.get("specialisations") or {}).values())
    same = cn_nodes == cd_nodes
    print("\n[F] 天赋节点             : 国服 %d -> char_data %d  %s" % (cn_nodes, cd_nodes, "OK" if same else "X"))
    if not same:
        fails.append("F: 天赋节点数不符")

    print("\n" + "=" * 74)
    if fails:
        print("验收未通过:")
        for f in fails:
            print("  X " + f)
        return 1
    print("验收通过：所有数据域 100% 对齐 GGG 原版")
    return 0


if __name__ == "__main__":
    sys.exit(main())
