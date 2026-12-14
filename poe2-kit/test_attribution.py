#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描归因测试（边际收益记录的结构归因）

覆盖四项（用户验收）：
  1. 主输出归因正确（dps_change 记录的 affectedRole=main_damage、affectedGroupId=结构层主输出组）
  2. 副输出归因与主输出分开（不同组不同记录，不合并成一个笼统 ΔDPS）
  3. 珠宝改树走 tree_effect 降级（affectedGroupId=null、confidence=low + unresolved_reason）
  4. 归因字段来自结构层而非硬编码（每条记录的 role/weaponSet 与 build_structure.json 一致；
     marginal_scan.py 源码不含技能名/组号硬编码）

合成数据单测不依赖扫描产物；真实数据部分需要 records_full.jsonl（扫描完成后运行）。
"""
import json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
import test_paths
sys.path.insert(0, str(HERE))
import marginal_scan as ms  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ---------- 合成结构（与真实结构同构，仅用于规则单测） ----------
SYN = {
    "skill_groups": [
        {"id": 11, "role": "main_damage", "bound_weapon_set": "ws2"},
        {"id": 4, "role": "secondary_damage", "bound_weapon_set": "ws2"},
        {"id": 1, "role": "utility", "bound_weapon_set": "ws1"},
    ],
    "mechanic_dependencies": [{"type": "timeless_jewel_tree_override"}],
}
BASE_ROWS = [{"group": 11, "weaponSet": 2, "dps": 1000.0},
             {"group": 11, "weaponSet": 1, "dps": 1000.0},
             {"group": 4, "weaponSet": 2, "dps": 500.0},
             {"group": 1, "weaponSet": 1, "dps": 0.0}]
BP = ({"life": 100, "evasion": 50}, {"life": 100, "evasion": 60})


def attr(v, var_rows, vp=None, main_delta=0.0):
    vp = vp or BP
    return ms.attribute_records(SYN, v, BASE_ROWS, var_rows, BP, vp, main_delta)


def unit_tests():
    print("--- 合成数据单测（attribute_records 规则）---")
    equip = {"id": "t", "kind": "equip", "old": "a", "new": "b"}
    # 1) 主输出组 dps 变化 → dps_change / main_damage / high
    a = attr(equip, [{"group": 11, "weaponSet": 2, "dps": 1200.0},
                     {"group": 4, "weaponSet": 2, "dps": 500.0},
                     {"group": 1, "weaponSet": 1, "dps": 0.0}], main_delta=200.0)
    check("单测1 主输出 dps_change", len(a) == 1 and a[0]["affectedRole"] == "main_damage"
          and a[0]["affectedGroupId"] == 11 and a[0]["affectedWeaponSet"] == "ws2"
          and a[0]["effectKind"] == "dps_change" and a[0]["confidence"] == "high"
          and a[0]["affectedDeltaDps"] == 200.0, str(a))
    # 2) 主+副同时变化 → 拆成两条独立记录（不合并）
    a = attr(equip, [{"group": 11, "weaponSet": 2, "dps": 1200.0},
                     {"group": 4, "weaponSet": 2, "dps": 700.0},
                     {"group": 1, "weaponSet": 1, "dps": 0.0}], main_delta=200.0)
    check("单测2 主副拆成两条", len(a) == 2
          and {x["affectedGroupId"] for x in a} == {11, 4}
          and all(x["effectKind"] == "dps_change" for x in a)
          and all(x["affectedRole"] in ("main_damage", "secondary_damage") for x in a), str(a))
    # 3) 无 dps 变化 + 面板变化 → panel_only
    a = attr(equip, BASE_ROWS, vp=({"life": 100, "evasion": 90}, BP[1]))
    check("单测3 panel_only", len(a) == 1 and a[0]["effectKind"] == "panel_only"
          and a[0]["affectedGroupId"] is None and a[0]["affectedRole"] is None, str(a))
    # 4) 两者皆无 → no_effect
    a = attr(equip, BASE_ROWS)
    check("单测4 no_effect", len(a) == 1 and a[0]["effectKind"] == "no_effect", str(a))
    # 5) 珠宝替换 → tree_effect + low + unresolved_reason（即使 dps 变化也单条）
    a = attr({"id": "j", "kind": "jewel_swap", "old": "a", "new": "b"},
             [{"group": 11, "weaponSet": 2, "dps": 800.0},
              {"group": 4, "weaponSet": 2, "dps": 500.0},
              {"group": 1, "weaponSet": 1, "dps": 0.0}], main_delta=-200.0)
    check("单测5 珠宝 tree_effect 降级", len(a) == 1 and a[0]["affectedRole"] == "tree_effect"
          and a[0]["affectedGroupId"] is None and a[0]["confidence"] == "low"
          and a[0]["unresolvedReason"] and a[0]["effectKind"] == "dps_change", str(a))
    # 6) 非伤害角色 dps 变化 → low + unresolved（归因存疑，不猜）
    a = attr(equip, [{"group": 11, "weaponSet": 2, "dps": 1000.0},
                     {"group": 4, "weaponSet": 2, "dps": 500.0},
                     {"group": 1, "weaponSet": 1, "dps": 5.0}], main_delta=0.0)
    check("单测6 非伤害角色变化 low", len(a) == 1 and a[0]["affectedRole"] == "utility"
          and a[0]["confidence"] == "low" and a[0]["unresolvedReason"], str(a))
    # 7) 辅助替换（无变化）→ no_effect 且 affectedGroupId=被扫组（来自变体设计，非硬编码）
    a = attr({"id": "s", "kind": "support", "group": 4, "old": "a", "new": "b"}, BASE_ROWS)
    check("单测7 辅助组 no_effect 带组", len(a) == 1 and a[0]["effectKind"] == "no_effect"
          and a[0]["affectedGroupId"] == 4 and a[0]["affectedRole"] == "secondary_damage", str(a))
    # 8) 同组 ws1+ws2 两行都变化 → 聚合为一条记录（不拆成两条）
    a = attr(equip, [{"group": 11, "weaponSet": 1, "dps": 300.0},
                     {"group": 11, "weaponSet": 2, "dps": 1200.0},
                     {"group": 4, "weaponSet": 2, "dps": 500.0},
                     {"group": 1, "weaponSet": 1, "dps": 0.0}], main_delta=200.0)
    check("单测8 同组多武器组行聚合为一条", len(a) == 1 and a[0]["affectedGroupId"] == 11
          and a[0]["affectedDeltaDps"] == -500.0
          and a[0]["deltaByWeaponSet"] == {"1": -700.0, "2": 200.0}, str(a))


def real_tests():
    print("--- 真实数据核查（records_full.jsonl + build_structure.json）---")
    # ★ 结构层读**当前角色目录**（★ 不读 kit 根目录的旧静态产物）
    st = json.loads((test_paths.resolve_role_data() / "build_structure.json").read_text(encoding="utf-8"))
    role_by_group = {g["id"]: g.get("role") for g in st["skill_groups"]}
    bound_by_group = {g["id"]: g.get("bound_weapon_set") for g in st["skill_groups"]}
    main_id = st["main_damage_skill"]["socket_group_id"]
    recs = []
    p = test_paths.resolve_role_data() / "scan" / "records_full.jsonl"
    if not p.exists():
        check("records_full.jsonl 存在", False, "先跑 marginal_scan.py --tag full")
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            recs.append(json.loads(line))
    # 验收 1：一条 dps_change 且 affectedRole=main_damage（主输出组）
    m = [r for r in recs if r.get("effectKind") == "dps_change" and r.get("affectedRole") == "main_damage"]
    check("真实1 主输出 dps_change 记录存在", bool(m), "无 main_damage dps_change 记录")
    if m:
        check("真实1b affectedGroupId=结构层主输出组 %s" % main_id,
              all(r["affectedGroupId"] == main_id for r in m),
              str([r["affectedGroupId"] for r in m]))
    # 验收 2：panel_only（改面板不改 DPS）
    po = [r for r in recs if r.get("effectKind") == "panel_only"]
    check("真实2 panel_only 记录存在", bool(po), "无 panel_only 记录")
    if po:
        check("真实2b panel_only 的 deltaDps=0", all(not r.get("deltaDps") for r in po),
              str([(r["id"], r.get("deltaDps")) for r in po]))
    # 验收 3：珠宝改树 → tree_effect + low + unresolved_reason
    j = [r for r in recs if "珠宝" in str(r.get("dimension", ""))]
    check("真实3 珠宝记录全部 tree_effect", bool(j) and all(
        r.get("affectedRole") == "tree_effect" and r.get("affectedGroupId") is None
        and r.get("confidence") == "low" and r.get("unresolvedReason") for r in j),
        str([(r["id"], r.get("affectedRole"), r.get("confidence")) for r in j]))
    # 验收 4：归因字段与结构层一致（不硬编码）
    bad = []
    for r in recs:
        g = r.get("affectedGroupId")
        if g is not None:
            if r.get("affectedRole") != role_by_group.get(g):
                bad.append((r["id"], "role", r.get("affectedRole"), role_by_group.get(g)))
            if r.get("affectedWeaponSet") != bound_by_group.get(g):
                bad.append((r["id"], "ws", r.get("affectedWeaponSet"), bound_by_group.get(g)))
    check("真实4 归因字段与结构层一致", not bad, str(bad[:4]))
    # 副输出与主输出分开：secondary_damage 记录不得指向主输出组
    s = [r for r in recs if r.get("affectedRole") == "secondary_damage"]
    check("真实5 副输出记录不指向主输出组", all(r["affectedGroupId"] != main_id for r in s),
          str([(r["id"], r["affectedGroupId"]) for r in s if r["affectedGroupId"] == main_id]))
    # 每条记录五个归因字段齐全
    need = ("affectedRole", "affectedGroupId", "affectedWeaponSet", "effectKind", "attributionSource")
    miss = [r["id"] for r in recs if not all(k in r for k in need)]
    check("真实6 每条记录归因字段齐全", not miss, str(miss[:4]))
    # 源码无硬编码组号/技能名（归因不靠猜）
    src = (HERE / "marginal_scan.py").read_text(encoding="utf-8")
    # 护栏跟着**当前角色**走（技能名与组号从结构层派生，换连接也成立）
    import test_paths as _tp
    _rl = _tp.resolve_role_data()
    _st = json.loads((_rl / "build_structure.json").read_text(encoding="utf-8"))
    _mn = (_st.get("main_damage_skill") or {}).get("skill_name") or ""
    _mg = (_st.get("main_damage_skill") or {}).get("socket_group_id")
    check("真实7 marginal_scan 无硬编码组号/技能名",
          bool(_mn) and _mn not in src
          and ("group=%s" % _mg) not in src and ("group = %s" % _mg) not in src,
          "技能=%s 组=%s" % (_mn, _mg))
    # 已知偏差标注（不判失败）
    check("真实7b 偏差标注", all("knownDeviationNote" in r for r in recs))


if __name__ == "__main__":
    unit_tests()
    real_tests()
    print("\n=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
    sys.exit(1 if FAIL else 0)
