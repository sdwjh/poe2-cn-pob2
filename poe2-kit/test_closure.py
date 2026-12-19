#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_closure.py —— 闭环样例层的测试。

覆盖：
  C1 闭环模块的接口齐备（baseline / pick_samples / measure / run_samples）
  C2 样例选取：三条线（输出 / 生存 / 天赋升华）都能从缺口表选出候选
  C3 候选构造：装备类两种口径（补词缀 / 换装）与天赋类（分配节点）都成立
  C4 生存评分合并 main 与 player 两个面板（★ 只看 player 会把生命护甲算成 0）
  C5 词缀与目标技能相容（★ 法术专用词缀不进近战主输出的候选）
  C6 闭环样例报告存在且含为正的样例行（★ 关闭「天赋扫描未做」的实测依据）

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
import gap_closure as gc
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


ROLE = _role_dir()
CHAR = None
if ROLE is not None:
    try:
        CHAR = json.loads((ROLE / "char_data.json").read_text(encoding="utf-8"))
    except Exception:
        CHAR = None


def test_interface():
    print("T-C1 闭环模块接口")
    for fn in ("baseline", "pick_samples", "measure", "run_samples"):
        check("C1.%s 有 %s" % ("", fn), hasattr(gc, fn), "缺 %s" % fn)
    check("C1.2 gap_closure 在 agent_api 的工具清单里",
          "get_slot_gap" in _catalog(), "清单里没有 get_slot_gap")


def _catalog():
    try:
        import agent_api
        return json.dumps(agent_api.capability_summary(), ensure_ascii=False)
    except Exception:
        return ""


def test_pick():
    print("T-C2 样例选取")
    if CHAR is None:
        skip("样例选取", "缺当前角色 char_data.json")
        return
    t = sg.build_gap_table(CHAR, "Eviscerate")
    if not t.get("ok"):
        skip("样例选取", "缺口表没建起来")
        return
    picks = gc.pick_samples(t, CHAR)
    for b in ("output", "survival", "passive"):
        check("C2.%s 三条线都有候选" % b, bool(picks.get(b)), "%s 线没有候选" % b)
    if picks.get("output"):
        _s = picks["output"][0]
        check("C2.2 输出线样例带部位与词条族",
              bool(_s.get("slot")) and bool(_s.get("family")), str(_s)[:120])
        check("C2.3 输出线样例带真实词缀", bool(_s.get("affix")), str(_s)[:120])
    if picks.get("passive"):
        _s = picks["passive"][0]
        check("C2.4 天赋样例带节点 id 与词缀",
              _s.get("node") is not None and bool(_s.get("nodeText")), str(_s)[:120])


def test_modes():
    print("T-C3 候选构造口径")
    if CHAR is None:
        skip("候选构造", "缺当前角色 char_data.json")
        return
    _c = gc._variant_equip(CHAR, "Amulet", "(10-14)% increased Critical Hit Chance", "add")
    _am = [x for x in (_c.get("equipment") or []) if x.get("inventoryId") == "Amulet"]
    check("C3.1 补词缀后 Amulet 多一条 explicitMods",
          bool(_am) and len(_am[0].get("explicitMods") or []) >= 1, str(_am)[:120])
    _r = gc._variant_equip(CHAR, "Amulet", "(10-14)% increased Critical Hit Chance", "replace")
    _am2 = [x for x in (_r.get("equipment") or []) if x.get("inventoryId") == "Amulet"]
    check("C3.2 换装后 Amulet 只剩那一条词缀",
          bool(_am2) and len(_am2[0].get("explicitMods") or []) == 1, str(_am2)[:120])
    _p = gc._variant_passive(CHAR, 999999)
    check("C3.3 分配节点后 hashes 变多",
          len((_p.get("passives") or {}).get("hashes") or [])
          > len((CHAR.get("passives") or {}).get("hashes") or []), "hashes 没变")


def test_survival_metric():
    print("T-C4 生存评分口径")
    _panel = {"main": {"Life": 1000, "Armour": 500, "Evasion": 200, "EnergyShield": 0, "Ward": 100},
              "player": {"FireResist": 30, "ColdResist": 0, "LightningResist": 0, "ChaosResist": 0}}
    _s = gc._surv(_panel)
    # 生命1000 + 威术100 + 0.1*(闪避200+护甲500) + 100*(火抗30) = 1000+100+70+3000 = 4170
    check("C4.1 合并 main 与 player 后算得出生存评分", _s == 4170.0, "得到 %s" % _s)
    _only_player = gc._surv({"main": {}, "player": _panel["player"]})
    check("C4.2 只看 player 会把生命护甲算成 0（★ 所以必须合并）",
          _only_player == 3000.0, "得到 %s" % _only_player)


def test_skill_compat():
    print("T-C5 词缀与技能相容")
    _atk = ai.family_affix("Unset Ring", "crit_chance", ["attack", "melee", "physical", "crit"])
    check("C5.1 近战主输出的候选里没有法术专用词缀",
          not _atk or ("for Spells" not in _atk and "Spell Skills" not in _atk),
          "选中 %s" % _atk)
    _am = ai.family_affix("Stellar Amulet", "crit_chance", ["attack", "melee", "physical", "crit"])
    check("C5.2 项链的通用暴击率能被选中", bool(_am), "取不到")


def test_report():
    print("T-C6 闭环样例报告")
    _rp = HERE.parent / "poe2-dev" / "CLOSURE-SAMPLES.md"
    if not _rp.is_file():
        skip("闭环报告", "缺 poe2-dev/CLOSURE-SAMPLES.md")
        return
    _txt = _rp.read_text(encoding="utf-8")
    check("C6.1 报告存在", True)
    check("C6.2 报告含基线与实测数值",
          "主输出 DPS" in _txt and "ΔDPS" in _txt, "内容不全")
    check("C6.3 报告含为正的样例",
          _txt.count("| 是 |") >= 3, "为正的行只有 %d 行" % _txt.count("| 是 |")),
    check("C6.4 报告含 T4b/T4d 结论",
          "T4b" in _txt and "结论" in _txt, "缺结论段")
    check("C6.5 报告含市场环节结论",
          "市场环节是真执行的" in _txt, "缺市场结论")


def main():
    for fn in (test_interface, test_pick, test_modes, test_survival_metric,
               test_skill_compat, test_report):
        fn()
    print()
    print("=== 测试汇总: PASS %d / FAIL %d / SKIP %d ===" % (PASS, FAIL, SKIP))
    summary = {"layers": {"closure": {"pass": PASS, "fail": FAIL, "skipped": SKIP}},
               "total": {"pass": PASS, "fail": FAIL, "skipped": SKIP},
               "exit_code": 1 if FAIL else 0}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
