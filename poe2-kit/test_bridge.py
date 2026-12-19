#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""桥接层独立测试（不依赖 PoB2 运行，只验证工具层行为）。

覆盖：
  T1 主输出 DPS 口径完整（四元组：组/武器组/每次命中/暴击）
  T2 ws1/ws2 面板存在且不同（武器组分列）
  T3 闸门为红 => 拒绝分析
  T4 --strict 失败（lexiconUnresolved 非空）=> 拒绝分析
  T5 产物缺失 => 拒绝分析
  T6 口径不完整（crit=null）=> 拒绝，不猜测
"""
import json, shutil, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_paths
from pob2_bridge import Bridge

# ★ 角色产物目录（★ 支持多角色布局；见 test_paths.py）
FILES = ["pob2_output.json", "all_skill_dps.json", "verify_all.json", "char_data_alignment.json"]
PASS = 0


# ★ 角色产物目录（★ 桥接层测试必须读角色目录，★ 不是 kit/data）
REAL = test_paths.resolve_role_data()
# 期望值从**当前角色的结构层**派生（不写死组号与技能名，换连接也成立）
_ST = json.loads((REAL / "build_structure.json").read_text(encoding="utf-8"))
_MAIN = _ST.get("main_damage_skill") or {}
_EXP_GROUP = _MAIN.get("socket_group_id")
_EXP_WS = _MAIN.get("weapon_set")
_EXP_SKILL = _MAIN.get("skill_name")

def fixture(mutate=None):
    """复制真实产物到临时目录；mutate(fname, obj) 可改内容。"""
    d = Path(tempfile.mkdtemp(prefix="bridge_fix_"))
    for f in FILES:
        shutil.copy(REAL / f, d / f)
    if mutate:
        mutate(d)
    return d


def check(name, cond, detail=""):
    global PASS
    if cond:
        PASS += 1
        print("  PASS %s" % name)
    else:
        print("  FAIL %s  %s" % (name, detail))


def main():
    print("T1 主输出 DPS 四元组口径")
    b = Bridge(REAL)
    r = b.get_main_dps()
    check("ok", r.get("ok"), str(r)[:120])
    check("组号与结构层一致", r.get("group") == _EXP_GROUP, "%s vs %s" % (r.get("group"), _EXP_GROUP))
    check("武器组与结构层一致", r.get("weaponSet") == _EXP_WS, "%s vs %s" % (r.get("weaponSet"), _EXP_WS))
    check("每次命中>0", (r.get("avgHit") or 0) > 0, str(r.get("avgHit")))
    check("暴击率>0", (r.get("crit") or 0) > 0, str(r.get("crit")))
    cal = r.get("caliber") or ""
    check("口径含四元组", all(k in cal for k in ("组", "武器组", "每次命中", "暴击")), cal)
    check("主输出技能与结构层一致", r.get("skill") == _EXP_SKILL, "%s vs %s" % (r.get("skill"), _EXP_SKILL))

    print("T2 ws1/ws2 面板分列且不同")
    p1 = b.get_panel_by_weapon_set(1)
    p2 = b.get_panel_by_weapon_set(2)
    check("ws1 ok", p1.get("ok"), str(p1)[:120])
    check("ws2 ok", p2.get("ok"), str(p2)[:120])
    if p1.get("ok") and p2.get("ok"):
        diff = [k for k in p1["panel"] if p1["panel"][k] != p2["panel"][k]]
        check("ws1!=ws2 存在差异字段", len(diff) > 0, "无差异")
        print("     差异字段: %s (ws1.Int=%s ws2.Int=%s)" % (
            diff, p1["panel"].get("int"), p2["panel"].get("int")))
    check("非法武器组拒绝", not b.get_panel_by_weapon_set(3).get("ok"))

    print("T3 闸门为红 => 拒绝分析")
    def red(d):
        j = json.loads((d / "verify_all.json").read_text(encoding="utf-8-sig"))
        j["gates"][0]["pass"] = False
        j["allPass"] = False
        (d / "verify_all.json").write_text(json.dumps(j, ensure_ascii=False), encoding="utf-8")
    d = fixture(red)
    r = Bridge(d).get_main_dps()
    check("拒绝", r.get("ok") is False and r.get("refused") is True, str(r)[:120])
    check("原因含闸门", "闸门" in (r.get("reason") or ""), r.get("reason", ""))
    r2 = Bridge(d).get_panel_by_weapon_set(1)
    check("面板也拒绝", r2.get("refused") is True)
    shutil.rmtree(d, ignore_errors=True)

    print("T4 --strict 失败 => 拒绝分析")
    def strict(d):
        j = json.loads((d / "char_data_alignment.json").read_text(encoding="utf-8-sig"))
        j["lexiconUnresolved"] = ["base: 測試未知基底"]
        j["lexiconUnresolvedCount"] = 1
        (d / "char_data_alignment.json").write_text(json.dumps(j, ensure_ascii=False), encoding="utf-8")
    d = fixture(strict)
    r = Bridge(d).get_main_dps()
    check("拒绝", r.get("ok") is False and r.get("refused") is True, str(r)[:120])
    check("原因含 strict", "strict" in (r.get("reason") or ""), r.get("reason", ""))
    shutil.rmtree(d, ignore_errors=True)

    print("T5 产物缺失 => 拒绝分析")
    d = Path(tempfile.mkdtemp(prefix="bridge_empty_"))
    r = Bridge(d).get_main_dps()
    check("拒绝", r.get("ok") is False and r.get("refused") is True, str(r)[:120])
    r = Bridge(d).check_gates()
    check("闸门报告缺失即红", r.get("ok") is False)
    shutil.rmtree(d, ignore_errors=True)

    print("T6 口径不完整 => 拒绝，不猜测")
    def nocrit(d):
        j = json.loads((d / "all_skill_dps.json").read_text(encoding="utf-8-sig"))
        # ★ 扫描产物是新对象格式 {rows, mode, ...}（★ 旧的是数组）-> ★ 两种都吃得下
        _rows = j.get("rows") if isinstance(j, dict) else j
        top = max(_rows, key=lambda r: r.get("dps") or 0)
        top["crit"] = None
        (d / "all_skill_dps.json").write_text(json.dumps(j, ensure_ascii=False), encoding="utf-8")
    d = fixture(nocrit)
    r = Bridge(d).get_main_dps()
    check("拒绝", r.get("ok") is False, str(r)[:120])
    check("原因含口径", "口径" in (r.get("reason") or ""), r.get("reason", ""))
    shutil.rmtree(d, ignore_errors=True)

    print("T7 技能组口径（静态绑定 + 扫描有效武器组）")
    sg = b.get_skill_groups()
    check("ok", sg.get("ok"), str(sg)[:120])
    g11 = next((g for g in sg.get("socketGroups", []) if g.get("group") == _EXP_GROUP), None)
    check("主输出组有效武器组与结构层一致", g11 and g11.get("effectiveWeaponSet") == _EXP_WS, str(g11 and g11.get("effectiveWeaponSet")))
    # All 是 PoB2 对「技能不绑武器组」的合法取值（旧角色的主输出组恰好落在 Both，
    #   所以一直没暴露这个取值）
    # ★ "Sets 1, 2" 同样是 PoB2 的合法取值：SkillsTab.lua:1462-1480
    #   GetSocketGroupWeaponSetLabel —— 「组落在若干个武器组里」时返回
    #   ("Set " / "Sets ") .. 逗号连接的组号；角色只有 1/2 两套武器组、
    #   而引擎配置了第三套（未被占用）时，主输出组拿到的就是 "Sets 1, 2"。
    check("主输出组静态标签存在",
          g11 and g11.get("weaponSetLabel") in ("All", "Both", "Set 1", "Set 2", "Sets 1, 2"),
          str(g11 and g11.get("weaponSetLabel")))
    it = b.get_equipped_items()
    check("items ok", it.get("ok"), str(it)[:120])
    rare = [x for x in it.get("items", []) if x.get("cnName")]
    check("稀有装备带管线原始名", len(rare) > 0, "无 cnName")
    check("note 说明 sanitiseText", "sanitiseText" in (it.get("note") or ""), it.get("note", "")[:80])

    print("T8 includeInFullDPS 暴露（schema 1.2 桥接层）")
    gf = b.get_group_facts()
    check("每组含 includeInFullDPS(bool)",
          gf.get("ok") and all(isinstance(g.get("includeInFullDPS"), bool) for g in gf.get("groups", [])),
          str(gf)[:120])
    m = b.get_include_in_full_dps()
    # ★ 组数**与产物自洽**（★ 不写死 19/20：★ 改 PoB2 或换角色后组数会变）
    _gf_n = len((json.loads((REAL / "pob2_output.json").read_text(encoding="utf-8-sig"))
                 .get("groupFacts") or []))
    check("get_include_in_full_dps 返回的组数与 pob2_output.groupFacts 一致",
          m.get("ok") and len(m.get("includeInFullDps", {})) == _gf_n
          and all(isinstance(v, bool) for v in m.get("includeInFullDps", {}).values()),
          "%s vs groupFacts=%s" % (len(m.get("includeInFullDps", {})), _gf_n))

    print()
    print("结果: %d 项断言通过" % PASS)
    if PASS < 25:
        print("断言数量不足（%d < 20），视为失败" % PASS)
        return 1
    return 0 if PASS >= 25 else 1


if __name__ == "__main__":
    sys.exit(main())
