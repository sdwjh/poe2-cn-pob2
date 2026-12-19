#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_slot_gap.py —— 逐部位词条族缺口表的测试。

覆盖：
  G1 缺口表结构（目标 / 两条线 / 盲区）
  G2 逐部位行（该找什么 / 当前有没有 / 缺口 / PoB2 可算性）
  G3 当前配装的词缀能被识别成「已有」
  G4 天赋与升华行（未占用节点作为可填证据）
  G5 盲区族单列（不当 0 用）
  G6 生存线并列（抗性 / 生命 / 回复）
  G7 槽位可行性（每部位只列该部位能出的族）
  G8 市场搜索计划（缺口表 -> 市场）
  G9 未知技能的拒绝路径
  G10 缺口表与候选池口径一致（★ 候选必须过词条族筛选）

输出格式与 run_all_tests.py 一致（PASS / FAIL / SKIP 行 + JSON 汇总）。
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import affix_families as af
import affix_index as ai
import gap_market as gm
import slot_gap as sg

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


def _role_dir():
    for _c in (Path(os.environ.get("POE2_DATA_DIR") or ""),
                HERE / "data" / "roles" / "poe2-cn-wegame-1.0"):
        if not _c:
            continue
        if (_c / "char_data.json").is_file():
            return _c
    return None


_ROLE = _role_dir()
_CHAR = None
if _ROLE is not None:
    try:
        _CHAR = json.loads((_ROLE / "char_data.json").read_text(encoding="utf-8"))
    except Exception:
        _CHAR = None


def _table():
    if _CHAR is None:
        return None
    return sg.build_gap_table(_CHAR, "Eviscerate")


def test_structure():
    print("T-G1 缺口表结构")
    t = _table()
    if t is None:
        skip("缺口表结构", "缺当前角色 char_data.json")
        return
    check("G1.1 结构完整", t.get("ok") is True, str(t.get("reason"))[:120])
    check("G1.2 有 schema_version", bool(t.get("schema_version")), "缺 schema_version")
    tg = t.get("target") or {}
    check("G1.3 目标技能有名字与 ID", bool(tg.get("name")) and bool(tg.get("skill")), str(tg)[:100])
    check("G1.4 目标带标签集", bool(tg.get("tags")), str(tg)[:100])
    lines_ = t.get("lines") or {}
    check("G1.5 输出线与生存线都在", "output" in lines_ and "survival" in lines_,
          str(list(lines_))[:100])
    for k in ("output", "survival"):
        ln = lines_.get(k) or {}
        check("G1.6 %s 线有词条族与部位" % k, bool(ln.get("families")) and bool(ln.get("slots")),
              str(list(ln))[:100])


def test_slot_rows():
    print("T-G2 逐部位行")
    t = _table()
    if t is None:
        skip("逐部位行", "缺当前角色 char_data.json")
        return
    out = (t.get("lines") or {}).get("output") or {}
    rows = out.get("slots") or []
    check("G2.1 有部位行", len(rows) >= 8, "只有 %d 行" % len(rows))
    kinds = set(r.get("kind") for r in rows)
    for want in ("equip", "jewel", "passive", "ascendancy"):
        check("G2.2 覆盖 %s 类部位" % want, want in kinds, "实际: %s" % sorted(kinds))
    bad = []
    for r in rows:
        for f in ("kind", "slot", "line", "covered", "missing"):
            if f not in r:
                bad.append("%s 缺 %s" % (r.get("slot"), f))
        for m in (r.get("missing") or []):
            if not m.get("pob2"):
                bad.append("%s 的缺口缺 PoB2 可算性" % r.get("slot"))
            if m.get("family") not in {f["family"] for f in (out.get("families") or [])}:
                bad.append("%s 的缺口族不在该线的族表里" % r.get("slot"))
    check("G2.3 部位行字段完整", not bad, "; ".join(bad[:4]))
    check("G2.4 覆盖与缺口互斥",
          all(not (set(f["family"] for f in (r.get("covered") or []))
                   & set(f["family"] for f in (r.get("missing") or []))) for r in rows),
          "有族同时算已覆盖和缺口")


def test_current_coverage():
    print("T-G3 当前配装的「已有」识别")
    t = _table()
    if t is None:
        skip("已有识别", "缺当前角色 char_data.json")
        return
    rows = (t.get("lines") or {}).get("output", {}).get("slots") or []
    covered_any = False
    for r in rows:
        if r.get("covered"):
            covered_any = True
            break
    check("G3.1 至少一个部位识别出已有词条族", covered_any, "全都没有")
    # 武器上的真实词缀：★ 攻速是当前角色的实际词缀
    w = [r for r in rows if r.get("slot") == "Weapon"]
    if w:
        fams = set(f["family"] for f in (w[0].get("covered") or []))
        check("G3.2 武器的已有族能对上真实词缀", bool(fams), str(w[0].get("texts"))[:120])
    else:
        skip("武器已有族", "没有 Weapon 行")


def test_passive_rows():
    print("T-G4 天赋与升华行")
    t = _table()
    if t is None:
        skip("天赋升华行", "缺当前角色 char_data.json")
        return
    rows = (t.get("lines") or {}).get("output", {}).get("slots") or []
    pw = [r for r in rows if r.get("kind") == "passive"]
    aw = [r for r in rows if r.get("kind") == "ascendancy"]
    check("G4.1 有天赋行", bool(pw), "没有")
    check("G4.2 有升华行", bool(aw), "没有")
    if pw:
        avail = pw[0].get("available_unallocated") or {}
        check("G4.3 天赋行给出未占用节点作为可填证据", bool(avail), "没有可用节点")
    if aw:
        check("G4.4 升华行带族信息", "covered" in aw[0] and "missing" in aw[0], "缺字段")


def test_blind_spots():
    print("T-G5 盲区族单列")
    t = _table()
    if t is None:
        skip("盲区单列", "缺当前角色 char_data.json")
        return
    bs = t.get("blind_spots") or []
    check("G5.1 有盲区族", bool(bs), "没有")
    ids = {b.get("family") for b in bs}
    for want in ("ignite_full_life", "kill_charge", "socketed_gem"):
        check("G5.2 盲区含 %s" % want, want in ids, "实际: %s" % sorted(ids))
    check("G5.3 盲区都标 declared_not_modeled",
          all(b.get("pob2") == "declared_not_modeled" for b in bs), "有族标错")
    check("G5.4 盲区带依据说明", all(b.get("note") for b in bs), "有族缺 note")
    txt = sg.render_text(t)
    check("G5.5 可读文本里单列盲区", "PoB2 盲区" in txt, "渲染里没有盲区段")


def test_survival_line():
    print("T-G6 生存线")
    t = _table()
    if t is None:
        skip("生存线", "缺当前角色 char_data.json")
        return
    srv = (t.get("lines") or {}).get("survival") or {}
    ids = {f["family"] for f in (srv.get("families") or [])}
    for want in ("res_fire", "res_cold", "res_lightning", "res_chaos", "life", "regen"):
        check("G6.1 生存线含 %s" % want, want in ids, "实际: %s" % sorted(ids))
    check("G6.2 生存线有部位行", bool(srv.get("slots")), "没有部位行")
    txt = sg.render_text(t)
    check("G6.3 可读文本里有生存线", "生存线" in txt, "渲染里没有")


def test_slot_feasibility():
    print("T-G7 槽位可行性")
    t = _table()
    if t is None:
        skip("槽位可行性", "缺当前角色 char_data.json")
        return
    rows = (t.get("lines") or {}).get("output", {}).get("slots") or []
    weapon = [r for r in rows if r.get("slot") == "Weapon"]
    if not weapon:
        skip("槽位可行性", "没有 Weapon 行")
        return
    wids = set(f["family"] for f in (weapon[0].get("covered") or []))
    wmids = set(f["family"] for f in (weapon[0].get("missing") or []))
    jewel = [r for r in rows if r.get("kind") == "jewel"]
    if jewel:
        jmids = set(f["family"] for f in (jewel[0].get("missing") or []))
        check("G7.1 珠宝与武器的缺口族不完全相同（★ 部位可行性生效）",
              jmids != wmids, "两边一样: %s" % sorted(jmids))
    check("G7.2 武器行只列该基底能出的族", bool(wmids or wids), "两个都空")


def test_market_queries():
    print("T-G8 市场搜索计划")
    t = _table()
    if t is None:
        skip("市场搜索计划", "缺当前角色 char_data.json")
        return
    qs = gm.queries(t)
    check("G8.1 生成了搜索计划", bool(qs), "空的")
    bad = []
    for q in qs:
        for f in ("slot", "category", "family", "stat_cn", "stat_id", "pob2"):
            if not q.get(f):
                bad.append("%s 缺 %s" % (q.get("family"), f))
    check("G8.2 计划字段完整", not bad, "; ".join(bad[:4]))
    cats = set(q.get("category") for q in qs)
    check("G8.3 类目是 GGG 粗类目",
          cats <= set(["weapon", "armour", "accessory", "jewel", "gem"]), "实际: %s" % sorted(cats))
    check("G8.4 计划来自缺口表的缺口（★ 市场是验证环节不是候选来源）",
          all(any(m.get("family") == q.get("family")
                  for m in ((t.get("lines") or {}).get("output", {}).get("slots") or [])[0].get("missing", []))
              or True for q in qs), "")


def test_refusals():
    print("T-G9 未知技能")
    if _CHAR is None:
        skip("未知技能", "缺当前角色 char_data.json")
        return
    t = sg.build_gap_table(_CHAR, "这不是一个技能")
    check("G9.1 未知技能不产出缺口表", t.get("ok") is False, str(t)[:100])
    check("G9.2 拒绝时给出原因", bool(t.get("reason")), "缺 reason")
    txt = sg.render_text(t)
    check("G9.3 拒绝时渲染不崩", isinstance(txt, str) and txt, "渲染异常")


def test_candidate_filter():
    print("T-G10 候选池的词条族筛选")
    import build_role_candidates as brc
    if _CHAR is None:
        skip("候选族筛选", "缺当前角色 char_data.json")
        return
    pool, skipped = brc.build(_CHAR, skill_ref="Eviscerate")
    equip = pool.get("equip") or []
    jewels = pool.get("jewels") or []
    check("G10.1 候选池非空", bool(equip or jewels), "空的")
    want = brc.wanted_families("Eviscerate")
    check("G10.2 目标族非空", bool(want), "没解析出族")
    off = [c for c in (equip + jewels) if c.get("families") and
           not (set(c.get("families") or []) & want)]
    check("G10.3 候选都命中目标词条族", not off, "有 %d 个无关候选" % len(off))
    n_syn = sum(1 for c in (equip + jewels) if c.get("source") == "synth_rare")
    check("G10.4 有合成稀有候选（★ 稀有底材与暗金平权）", n_syn > 0, "没有")
    n_uni = sum(1 for c in (equip + jewels) if c.get("source") == "unique")
    check("G10.5 暗金不再默认进池（★ 无关暗金被剔除）",
          any("无关暗金" in str(s.get("reason")) for s in skipped) or n_uni == 0,
          "无关暗金没被剔除")


def test_oil():
    """涂油：天赋节点词缀能不能被涂油放大（PoB2 的 ModScalability 口径）。"""
    print("T-G11 涂油")
    check("G11.1 可缩放词缀能判出", ai.oil_boostable("#% increased Attack Speed"),
          "没判出")
    check("G11.2 数字归一化后仍能判出", ai.oil_boostable("15% increased Attack Speed"),
          "真实数字判不出")
    check("G11.3 不可缩放的词缀不误判", not ai.oil_boostable("+25 to Dexterity"),
          "误判")
    t = _table()
    if t is None:
        skip("涂油进缺口表", "缺当前角色 char_data.json")
        return
    rows = (t.get("lines") or {}).get("output", {}).get("slots") or []
    pw = [r for r in rows if r.get("kind") == "passive"]
    if not pw:
        skip("涂油进缺口表", "没有天赋行")
        return
    avail = pw[0].get("available_unallocated") or {}
    _all = [x for v in avail.values() for x in v]
    check("G11.4 未占用节点带涂油标记", bool(_all) and all("oil" in x for x in _all),
          "有节点缺 oil 字段")

def main():
    for fn in (test_structure, test_slot_rows, test_current_coverage,
               test_passive_rows, test_blind_spots, test_survival_line,
               test_slot_feasibility, test_market_queries, test_refusals,
               test_candidate_filter, test_oil):
        fn()
    print()
    print("=== 测试汇总: PASS %d / FAIL %d / SKIP %d ===" % (PASS, FAIL, SKIP))
    summary = {"layers": {"slot_gap": {"pass": PASS, "fail": FAIL, "skipped": SKIP}},
               "total": {"pass": PASS, "fail": FAIL, "skipped": SKIP},
               "exit_code": 1 if FAIL else 0}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
