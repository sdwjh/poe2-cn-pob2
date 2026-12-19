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
#  共享词典目录（恒为 kit/data）：stat_templates / lexicon / support_gem 对照表等
#   是**源码资产**，不属于某个角色的产物目录 -> 与 --data-dir 分开。
DICT = HERE / "data"
def _parse_data_dir(default):
    """支持 --data-dir <dir>：让闸门能验证**任意角色**的产物目录（不只当前角色）。

    多角色场景（对比/批量分析）需要每个角色都有自己完整的闸门产物。
    """
    argv = sys.argv[1:]
    if "--data-dir" in argv:
        i = argv.index("--data-dir")
        if i + 1 < len(argv):
            return Path(argv[i + 1]).resolve()
    return default
GAME = ROOT / "poe2-engine" / "PoE2Game"
sys.path.insert(0, str(HERE))
from mod_translator import ModTranslator
from pob2_not_modeled import load_declarations, declared_entry

CJK = re.compile(r"[\u4e00-\u9fff]")
# ★ 插槽里的【宝石基底】：PoB2 的 Classes/ImportTab.lua:1674 走专门分支，
#   以【物品】导入该装备的宝石插槽位（不进 item.runes）-> 不查 ModRunes。
JEWEL_SOCKET_BASES = {"Diamond", "Emerald", "Ruby", "Sapphire"}
#  插槽里若是**技能宝石**，按 gemTabs/gemSkill/gemSockets 判定（通用规则）——
#   不再硬编码某个角色的技能名清单（那会让换角色时判定失效）。
def is_skill_gem(csi):
    return (str(csi.get("frameTypeId") or "") == "Gem"
            or "gemSockets" in csi or "gemTabs" in csi or "gemSkill" in csi)


def jload(p, d=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return d


def pob_bases():
    out = set()
    #  1.0 起 itemBases 的键是 GGG 元数据路径， 显示名在 name 字段 ->  走共用解析器
    from engine_data import pob2_base_names
    return pob2_base_names()
    return out


def pob_runes():
    t = (GAME / "Data" / "ModRunes.lua").read_text(encoding="utf-8")
    return set(m.group(1) for m in re.finditer(r'^\t\["((?:[^"\\]|\\.)+)"\]\s*=\s*\{', t, re.M))


def pob_uniques():
    # 含程序化生成的 unique（Prism of Belief 等，只看字面块会漏）
    from engine_data import pob2_unique_names
    return pob2_unique_names()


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
    global DATA
    DATA = _parse_data_dir(DATA)
    # 样本目录：--samples/位置参数优先，否则按当前角色(data/char_data.json)自动匹配配套样本
    import sample_match
    sdir, err = sample_match.resolve_samples(DATA / "char_data.json", ROOT / "samples", sys.argv[1:])
    if err:
        print("样本解析失败: %s" % err)
        return 1
    cd = jload(DATA / "char_data.json", {}) or {}
    cn_eq = jload(sdir / "GetEquipments.json", {}) or {}
    cn_sk = jload(sdir / "GetSkills.json", {}) or {}
    cn_tt = jload(sdir / "GetTalentTree.json", {}) or {}
    bases, runes, uniq, gems = pob_bases(), pob_runes(), pob_uniques(), pob_gems()
    mt = ModTranslator()
    decl = load_declarations(HERE)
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
        if is_skill_gem(e):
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
    declB = []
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
                tr = mt.translate(d)
                if tr is None:
                    dn = declared_entry(decl, d, e.get("inventoryId"), k)
                    if dn:
                        declB.append(dn)
                        continue
                    tot += 1
                    failm.append("%s/%s [PoB2 无此规则] %s" % (e.get("inventoryId"), k, d.replace("\n", " ")[:48]))
                    continue
                tot += 1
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
    if declB:
        print("      （已声明 pob2_not_modeled，不计入失败：B 项 %d 条）" % len(declB))
        for x in declB:
            print("      - %s/%s %s" % (x["slot"], x["field"], x["cn"][:52]))
        print("##DECLARED## " + json.dumps(declB, ensure_ascii=False))
    if failm: fails.append("B: %d 条词缀未对齐" % len(failm))

    # C 镶嵌物
    #  计数口径：逐插槽物统计（原实现按装备统计且 cn/got/name 跨装备泄漏：
    #   无插槽物的装备会继承上一装备的 cn/got -> 假阳性。新角色实测 9 条"失败"中
    #   7 条即此泄漏产物，2 条为真实的插槽技能宝石）。
    #  识别"插槽技能宝石被有意剔除"：转换器（wegame_to_char_data.py）把插槽里的技能宝石
    #   从 socketedItems 剔除 —— PoB2 的 ImportSocketedItems 会把非珠宝插槽物塞进 item.runes，
    #   技能宝石不在 ModRunes -> canRebuildRunes=false -> 雕纹词缀丢失；技能宝石由技能组另行提供。
    #   剔除是正确设计，不是数据缺口。识别条件（两条都要满足，不猜）：
    #     a) 国服原始插槽物带技能宝石标记：frameTypeId=="Gem" 或有 gemSockets/gemTabs/gemSkill；
    #     b) lexicon.json 的 gem_skill 域能查到（CN 或 EN 任一方向）。
    okt = badt = 0
    failt = []
    excluded = []
    rmap = {}
    for _f in ("rune_cn_en.json", "base_cn_en_full.json"):
        for _x in (jload(DATA / _f, []) or []):
            if _x.get("cn") and _x.get("en"):
                rmap[_x["cn"]] = _x["en"]
    _gs = ((jload(DICT / "lexicon.json", {}) or {}).get("domains") or {}).get("gem_skill") or {}
    _gs_cn = _gs.get("cn") or {}
    _gs_en = set(_gs_cn.values())
    for e in cn_eq.get("equipments", []):
        c = conv_eq.get(e.get("inventoryId")) or {}
        for csi_index, csi in enumerate(e.get("socketedItems") or []):
            cn = csi.get("baseType") or ""
            if is_skill_gem(csi):
                continue
            #  通用做法：转换层保序 -> char_data 的 socketedItems[j] 对应原始 socketedItems[j]；
            #   直接验转换出的英文名是否在 ModRunes（不要求词典穷举每个插槽物的中文名 ——
            #   插槽物是随机的，词典穷举不了；转换层走的是 GGG 资产名等通用路径）。
            _csis = c.get("socketedItems") or []
            _j = csi_index
            got = _csis[_j] if _j < len(_csis) else None
            if got is None:
                en_guess = rmap.get(cn, cn)
                for si in _csis:
                    if (si.get("baseType") or "") == en_guess or (si.get("typeLine") or "") == en_guess:
                        got = si
                        break
            name = (got or {}).get("baseType") or (got or {}).get("typeLine") or ""
            if name and name in runes:
                okt += 1
                continue
            # ★ 插槽里的【宝石】（红玉/蓝玉/翡翠/宝钻）：PoB2 不当雕纹处理。
            #   Classes/ImportTab.lua:1674：`if isValueInTable({ "Diamond", "Emerald",
            #   "Ruby", "Sapphire" }, socketedItem.baseType) then self:ImportItem(socketedItem,
            #   slotName .. " Jewel Socket "..jewelSocketIndex)` —— 以【物品】导入宝石插槽位，
            #   不进 item.runes -> 不该去 ModRunes 找。这是 PoB2 的既定导入路径，不是数据缺口。
            if name in JEWEL_SOCKET_BASES:
                excluded.append({"slot": e.get("inventoryId"), "cn": cn, "en": name,
                                 "reason": "插槽宝石：PoB2 ImportSocketedItems 按 ImportTab.lua:1674 "
                                           "以物品形式导入宝石插槽位（不进 item.runes -> 不查 ModRunes）"})
                continue
            _is_gem = (str(csi.get("frameTypeId") or "") == "Gem"
                       or "gemSockets" in csi or "gemTabs" in csi or "gemSkill" in csi)
            _known = cn in _gs_cn or cn in _gs_en
            if _is_gem and _known:
                excluded.append({"slot": e.get("inventoryId"), "cn": cn,
                                 "en": _gs_cn.get(cn) or cn,
                                 "reason": "插槽技能宝石：转换器有意剔除（PoB2 ImportSocketedItems 会把非珠宝插槽物"
                                           "塞进 item.runes，技能宝石不在 ModRunes -> canRebuildRunes=false -> "
                                           "雕纹词缀丢失；技能宝石由技能组另行提供）"})
            else:
                badt += 1
                failt.append("%s: %s -> %s" % (e.get("inventoryId"), cn, name or "(未映射)"))
    print("\n[C] 镶嵌物命中 ModRunes   : %d/%d = %.1f%%" % (okt, okt + badt, 100.0 * okt / max(1, okt + badt)))
    for f in failt[:6]:
        print("      X " + f)
    if excluded:
        print("      （有意剔除，不计入失败：插槽技能宝石 %d 个）" % len(excluded))
        for x in excluded:
            print("      - %s: %s -> %s" % (x["slot"], x["cn"], x["en"]))
        print("##EXCLUDES## " + json.dumps(excluded, ensure_ascii=False))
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
    for _i, s in enumerate(cn_sk.get("skills", [])):
        cn = s.get("baseType") or ""
        #  通用做法：转换层保序 -> char_data.skills[i] 对应原始 skills[i]；
        #   同时用词典的 gem_skill 域做中文->英文映射交叉验证（不硬编码任何角色）。
        _cds = cd.get("skills", [])
        c = _cds[_i] if _i < len(_cds) else None
        if c is None:
            c = next((x for x in _cds if x.get("typeLine") == cn), None)
        if c is None:
            _en_guess = _gs_cn.get(cn)
            if _en_guess:
                c = next((x for x in _cds if x.get("typeLine") == _en_guess), None)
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
    # 对照表用【词典源】support_gem_bulk.json（与 lexicon 的 gem_support 域同源；
    #   之前读 support_gem_cn_en.json，那是另一份旧表，会把已补的条目报成「无对照」）。
    # 一个中文名可能对应**多个** PoB2 英文名（国服同名不同等级：定身 = Pin 与 Pinned；
    #   生命偷取 III = Life Leech III 与 Oisins Oath），所以收集全部候选，任一命中即算对齐。
    supmap = {}
    for _r in (jload(DICT / "support_gem_bulk.json", []) or []):
        if _r.get("cn") and _r.get("en"):
            supmap.setdefault(_r["cn"], []).append(_r["en"])
    for s in cn_sk.get("skills", []):
        for si in (s.get("socketedItems") or []):
            cn = si.get("baseType") or ""
            # 主动技能插在插槽里的情况按【国服原始 support 字段】判定，
            #   不用硬编码技能名白名单（1.0 有「裂地斩」这类主动技能插槽，白名单漏了）。
            if not si.get("support"):
                continue
            sup_tot += 1
            ens = supmap.get(cn) or []
            if not ens:
                sup_bad.append("%s: 无对照" % cn); continue
            found = False
            for x in cd.get("skills", []):
                for y in (x.get("socketedItems") or []):
                    if (y.get("typeLine") or "") in ens:
                        found = True
            if found:
                sup_ok += 1
            else:
                sup_bad.append("%s -> %s 未进 char_data" % (cn, " / ".join(ens)))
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
    #  打印成其它域同款「N/N = Z%」（ 这样 verify_all.parse() 收得到，
    #    汇总 verify_all.json 里就能看到天赋域； 原来只印「国服 N -> char_data N」，
    #    parse() 抓不到 -> 天赋域在汇总里**看不见**（ 但闸门本身一直有判））。
    _matched = min(cn_nodes, cd_nodes)
    _total = max(cn_nodes, cd_nodes)
    print("\n[F] 天赋节点             : %d/%d = %.1f%%  (国服 %d -> char_data %d)"
          % (_matched, _total, 100.0 * _matched / max(1, _total), cn_nodes, cd_nodes))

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
