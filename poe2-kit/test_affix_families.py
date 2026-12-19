#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_affix_families.py —— 技能标签 -> 词条族映射层的测试。

覆盖：
  A1 映射表结构（族字段完整、tag_map 引用有效、标签别名无冲突）
  A2 每个词条族都能在全游戏 stat 里匹配到（★ 没有空族）
  A3 技能标签读取（英文名 / 技能 ID / 中文名三条路径）
  A4 标签 -> 词条族映射（权重与 PoB2 可算性）
  A5 派生标签（暴击只从攻击派生）
  A6 生存线与输出线并列
  A7 盲区族（POB2-NOT-MODELED）单列
  A8 词缀文本归类（数字归一化后与 stat 模板同形）
  A9 槽位可行性（PoB2 的 weightKey x base.tags 规则）
  A10 未知技能的拒绝路径

输出格式与 run_all_tests.py 一致（PASS / FAIL / SKIP 行 + JSON 汇总）。
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import affix_families as af
import affix_index as ai

PASS = 0
FAIL = 0
SKIP = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s  %s" % (name, detail))


def skip(name, why):
    global SKIP
    SKIP += 1
    print("SKIP %s  %s" % (name, why))


def test_table_structure():
    print("T-A1 映射表结构")
    t = af._table()
    fams = t.get("families") or {}
    check("A1.1 族非空", bool(fams), "families 为空")
    bad = []
    for fid, spec in fams.items():
        for key in ("name_cn", "line", "match", "pob2"):
            if key not in spec:
                bad.append("%s 缺 %s" % (fid, key))
        if spec.get("line") not in ("output", "survival"):
            bad.append("%s 的 line 非法" % fid)
        if spec.get("pob2") not in ("computable", "declared_not_modeled", "unresolved"):
            bad.append("%s 的 pob2 非法" % fid)
        if not spec.get("match"):
            bad.append("%s 没有匹配式" % fid)
    check("A1.2 族字段完整", not bad, "; ".join(bad[:4]))
    tmap = t.get("tag_map") or {}
    dangling = []
    for tag, entries in tmap.items():
        if tag not in (t.get("tags") or {}):
            dangling.append("tag_map 里的 %s 没在 tags 里" % tag)
        for e in entries:
            if e.get("family") not in fams:
                dangling.append("%s -> %s 族不存在" % (tag, e.get("family")))
            if e.get("weight") not in ("core", "secondary", "irrelevant"):
                dangling.append("%s 的权重非法" % tag)
    check("A1.3 tag_map 引用有效", not dangling, "; ".join(dangling[:4]))
    alias_conflict = []
    seen = {}
    for tag, spec in (t.get("tags") or {}).items():
        for a in ([tag] + list(spec.get("aliases") or [])):
            k = str(a).lower()
            if k in seen and seen[k] != tag:
                alias_conflict.append("%s 同时指向 %s 与 %s" % (k, seen[k], tag))
            seen[k] = tag
    check("A1.4 标签别名无冲突", not alias_conflict, "; ".join(alias_conflict[:4]))
    check("A1.5 映射表可增量扩充（有 version 字段）", bool(t.get("version")), "缺 version")


def test_family_coverage():
    print("T-A2 词条族的全游戏 stat 覆盖")
    idx = ai.family_index()
    empty = [k for k, v in idx.items() if not v.get("stat_count")]
    check("A2.1 没有匹配不到 stat 的空族", not empty, "空族: %s" % empty)
    too_wide = [k for k, v in idx.items() if v.get("stat_count", 0) > 400]
    check("A2.2 没有匹配过宽的族", not too_wide, "过宽: %s" % too_wide)
    no_cn = [k for k, v in idx.items() if not v.get("cn_available")]
    check("A2.3 每个族在国服当前版本都存在", not no_cn, "国服没有的族: %s" % no_cn)
    check("A2.4 每个族都带 PoB2 可算性", all(v.get("pob2") for v in idx.values()), "有族缺 pob2")


def test_skill_tags():
    print("T-A3 技能标签读取")
    st = af.skill_tags("Eviscerate")
    check("A3.1 英文宝石名能读到标签", st.get("ok"), str(st)[:100])
    tags = st.get("tags") or []
    for want in ("attack", "melee", "physical", "crit"):
        check("A3.2 标签集含 %s" % want, want in tags, "实际: %s" % tags)
    sid = af.skill_tags("EvisceratePlayer")
    check("A3.3 技能 ID 能读到标签", sid.get("ok"), str(sid)[:100])
    cn = af.skill_tags("剔骨")
    check("A3.4 中文技能名能反查", cn.get("ok"), str(cn)[:100])
    miss = af.skill_tags("这不是一个技能")
    check("A3.5 未知技能拒绝而不是乱猜", miss.get("ok") is False and not miss.get("tags"),
          str(miss)[:100])
    check("A3.6 标签集只出现映射表里的规范标签",
          set(tags) <= set(af._table().get("tags") or {}), "越界标签: %s" % tags)


def test_family_mapping():
    print("T-A4 标签 -> 词条族映射")
    r = af.families_for_skill("Eviscerate")
    check("A4.1 映射成功", r.get("ok"), str(r)[:100])
    fams = {f["id"]: f for f in (r.get("families") or [])}
    for want in ("melee_inc", "attack_speed", "crit_chance", "crit_damage", "phys_inc"):
        check("A4.2 Eviscerate 映射到 %s" % want, want in fams, "实际: %s" % sorted(fams))
    check("A4.3 每个族带权重", all(f.get("weight") in ("core", "secondary", "irrelevant")
                              for f in fams.values()), "权重非法")
    check("A4.4 每个族带 PoB2 可算性", all(f.get("pob2") for f in fams.values()), "缺 pob2")
    check("A4.5 每个族带中文名与归属标签",
          all(f.get("name_cn") and f.get("tags") is not None for f in fams.values()), "缺字段")
    fb = af.families_for_skill("Fireball")
    fb_ids = {f["id"] for f in (fb.get("families") or [])}
    check("A4.6 法术技能映射到法术族", "spell_inc" in fb_ids, "实际: %s" % sorted(fb_ids))
    check("A4.7 法术技能不映射到近战族", "melee_inc" not in fb_ids, "不该有近战族")
    check("A4.8 同一个映射表对不同技能复用（★ 不为单个技能写死）",
          len(af._table().get("families") or {}) > 30, "族太少，像是为单个技能写的")


def test_derive():
    print("T-A5 派生标签")
    t = af._table()
    der = t.get("derive") or []
    check("A5.1 有派生规则", bool(der), "derive 为空")
    for d in der:
        check("A5.2 派生 %s 有依据说明" % d.get("tag"), bool(d.get("reason")), "缺 reason")
    atk = af.skill_tags("Eviscerate")
    check("A5.3 攻击技能派生出暴击标签", "crit" in (atk.get("tags") or []),
          "标签: %s" % (atk.get("tags") or []))
    spl = af.skill_tags("Fireball")
    check("A5.4 法术技能不派生暴击标签", "crit" not in (spl.get("tags") or []),
          "标签: %s" % (spl.get("tags") or []))


def test_survival_line():
    print("T-A6 生存线与输出线并列")
    srv = af.survival_families()
    ids = {f["id"] for f in srv}
    for want in ("life", "es", "res_fire", "res_cold", "res_lightning", "res_chaos",
                 "regen", "dmg_taken", "ailment_immunity"):
        check("A6.1 生存线含 %s" % want, want in ids, "实际: %s" % sorted(ids))
    check("A6.2 生存线全部是 survival 线",
          all(f.get("line") == "survival" for f in srv), "有族线不对")
    out = af.families_for_skill("Eviscerate")
    out_ids = {f["id"] for f in (out.get("families") or [])}
    check("A6.3 输出线与生存线不是同一批（★ 并列而不是互相覆盖）",
          bool(out_ids) and bool(ids) and out_ids != ids, "两线相同")


def test_blind_spots():
    print("T-A7 盲区族")
    blind = ai.blind_spot_families()
    ids = {b["id"] for b in blind}
    for want in ("ignite_full_life", "kill_charge", "socketed_gem"):
        check("A7.1 盲区族含 %s" % want, want in ids, "实际: %s" % sorted(ids))
    check("A7.2 盲区族都标成 declared_not_modeled",
          all(b.get("pob2") == "declared_not_modeled" for b in blind), "有族标错")
    check("A7.3 盲区族带依据说明", all(b.get("note") for b in blind), "有族缺 note")
    check("A7.4 点燃族（★ 已知盲区）能被识别", "ignite_magnitude" in
          (af._table().get("families") or {}), "没有点燃族")


def test_text_classify():
    print("T-A8 词缀文本归类")
    cases = [
        ("15% increased Attack Speed", "attack_speed"),
        ("Adds 259 to 409 Fire Damage", "fire_added"),
        ("Adds (1-2) to 3 Physical Damage to Attacks", "phys_added"),
        ("122% increased Armour", "armour"),
        ("+#% total to Cold Resistance", "res_cold"),
    ]
    for text, want in cases:
        got = ai.classify_text(text)
        check("A8.1 %s -> %s" % (text[:34], want), want in got, "实际: %s" % got)
    check("A8.2 数字归一化后与 stat 模板同形",
          ai.normalize_text("Adds (1-2) to 3 Physical Damage to Attacks")
          == ai.normalize_text("Adds # to # Physical Damage to Attacks"),
          ai.normalize_text("Adds (1-2) to 3 Physical Damage to Attacks"))
    check("A8.3 空文本不命中", ai.classify_text("") == [], "空文本命中了")
    check("A8.4 无关文本不命中", ai.classify_text("Deal no Physical Damage") == [],
          "不该命中")


def test_slot_families():
    print("T-A9 槽位可行性")
    sf = ai.slot_families()
    check("A9.1 槽位族表非空", bool(sf), "空表")
    sword = sf.get("Twilight Longsword") or []
    check("A9.2 双手剑能出攻击速度", "attack_speed" in sword, "实际: %s" % sword)
    ring = sf.get("Unset Ring") or []
    # ★ PoE2 的「增加近战伤害」是珠宝专属词缀（Data/ModJewel.lua 的 JewelMeleeDamage，
    #   ★ weightKey 只有 strjewel / jewel），★ 所以戒指出不了这一族。
    check("A9.3 戒指出不了近战增伤（★ PoE2 里它是珠宝专属词缀）",
          "melee_inc" not in ring, "实际: %s" % ring)
    check("A9.3b 珠宝能出近战增伤", "melee_inc" in (sf.get("Ruby") or []),
          "实际: %s" % (sf.get("Ruby") or []))
    amulet = sf.get("Stellar Amulet") or []
    check("A9.4 项链能出暴击率", "crit_chance" in amulet, "实际: %s" % amulet)
    jewel = sf.get("Ruby") or []
    check("A9.5 珠宝槽位有族（★ 珠宝的词缀在 ModJewel.lua）", bool(jewel), "空")
    charm = sf.get("Stone Charm") or []
    check("A9.6 护符槽位有族（★ 护符的词缀在 ModCharm.lua）", bool(charm), "空")
    aff = ai.family_affix("Twilight Longsword", "attack_speed")
    check("A9.7 能按基底取到一条真实词缀", bool(aff), "取不到")
    check("A9.8 取到的词缀真的属于该族", "attack_speed" in ai.classify_text(aff or ""),
          "词缀: %s" % aff)


def test_refusals():
    print("T-A10 拒绝路径")
    r = af.families_for_skill("这不是一个技能")
    check("A10.1 未知技能不产出词条族", r.get("ok") is False and not (r.get("families") or []),
          str(r)[:100])
    check("A10.2 拒绝时给出原因", bool(r.get("reason")), "缺 reason")


def main():
    for fn in (test_table_structure, test_family_coverage, test_skill_tags,
               test_family_mapping, test_derive, test_survival_line,
               test_blind_spots, test_text_classify, test_slot_families,
               test_refusals):
        fn()
    print()
    print("=== 测试汇总: PASS %d / FAIL %d / SKIP %d ===" % (PASS, FAIL, SKIP))
    summary = {"layers": {"affix_families": {"pass": PASS, "fail": FAIL, "skipped": SKIP}},
               "total": {"pass": PASS, "fail": FAIL, "skipped": SKIP},
               "exit_code": 1 if FAIL else 0}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
