#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""结构提取层测试（test_structure.py）

覆盖：
  T1 当前角色：main_damage_skill 四元组与桥接层 get_main_dps() 完全一致
  T2 当前角色：所有组都分到 role、主输出组是 main_damage（★ 具体哪组是什么角色随连接变，★ 写死就等于把上一份连接写进断言）
  T3 当前角色：mechanic_dependencies 结构完整（★ 依赖类型与数量随连接变，★ 这里只查不变式）
  T4 假角色 fixture：结构完全不同（3 组 / 无珠宝 / 单武器组 / 含 aura+主输出+movement）
                → 不崩溃；主输出与 archetype/role 发生合理变化；confidence 反映规则确定性
  T5 假角色 fixture：未覆盖机制走 unknown_mechanic 分支，而非错误分类
  T6 扫描脚本不再硬编码组号（静态检查：marginal_scan.py 不含硬编码组 11 / 技能名）
"""
import ast
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
import test_paths
sys.path.insert(0, str(HERE))
from pob2_bridge import Bridge  # noqa: E402

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  PASS %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s  %s" % (name, detail))


def load_structure(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run_structure(data_dir, out_path):
    """以指定 data-dir 跑 build_structure.py（子进程，验证 CLI 行为）。"""
    import subprocess
    py = sys.executable
    r = subprocess.run([py, str(HERE / "build_structure.py"),
                        "--data-dir", str(data_dir), "--out", str(out_path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r


# --------------------------------------------------------------------------
# 假角色 fixture：3 个技能组、无珠宝、单武器组、含 aura / 主输出 / movement
# 用"PoB2 原生标签"构造，与真实角色结构完全不同。
# --------------------------------------------------------------------------
FAKE_POB2 = {
    "ok": True,
    "allocatedNodes": 42,
    "mainSocketGroup": 3,
    "weaponSet": 1,
    "panels": {
        "ws1": {"weaponSet": 1, "mainSocketGroup": 3, "groupName": "Fake Bolt",
                "main": {"Life": 900, "EnergyShield": 1200, "Evasion": 300, "Armour": 400,
                         "Mana": 300, "Spirit": 100, "TotalDPS": 55555.0,
                         "AverageDamage": 2222.0, "Speed": 1.0, "CritChance": 12.5},
                "player": {"Str": 10, "Dex": 55, "Int": 80, "FireResist": 20, "ColdResist": 20,
                           "LightningResist": 20, "ChaosResist": 0}},
        # 单武器组构筑：PoB2 不产出 ws2 面板（面板工具会按"无 panels.ws2"拒绝）
    },
    "items": [
        {"slot": "Weapon 1", "name": "Fake Wand, Wand", "baseName": "Wand", "title": "Fake Wand",
         "corrupted": False, "cnName": "", "modNames": ["CritChance"]},
    ],
    "jewels": [],
    "groupFacts": [
        {"group": 1, "label": "fake-aura", "boundWeaponSet": "both",
         "activeSkill": {"name": "Fake Aura", "gemType": "Buff", "gemFamily": "",
                         "tags": ["aura", "buff", "grants_active_skill", "persistent"],
                         "skillTypes": ["Aura", "Buff", "HasReservation", "OngoingSkill", "Persistent"]},
         "supports": []},
        {"group": 2, "label": "fake-move", "boundWeaponSet": "ws1",
         "activeSkill": {"name": "Fake Leap", "gemType": "Spell", "gemFamily": "",
                         "tags": ["spell", "grants_active_skill", "travel"],
                         "skillTypes": ["Movement", "Spell", "Instant"]},
         "supports": []},
        {"group": 3, "label": "fake-dmg", "boundWeaponSet": "ws1",
         "activeSkill": {"name": "Fake Bolt", "gemType": "Spell", "gemFamily": "",
                         "tags": ["spell", "grants_active_skill"],
                         "skillTypes": ["Spell", "Damage"]},
         "supports": []},
    ],
    "allocModeFacts": {"shared": [{"id": 1, "name": "FakeA", "dn": "FakeA"}],
                       "ws1": [{"id": 2, "name": "FakeB", "dn": "FakeB"}], "ws2": []},
    "jewelFacts": [],
    "moteFacts": [],
    "ascendancyFacts": {"nodes": [], "secondaryMapPresent": False},
}
FAKE_DPS_ROWS = [
    {"skill": "Fake Aura", "dps": 0.0, "group": 1, "weaponSet": 1, "avgHit": 0.0, "speed": 0.0, "crit": 0.0},
    {"skill": "Fake Leap", "dps": 0.0, "group": 2, "weaponSet": 1, "avgHit": 0.0, "speed": 0.0, "crit": 0.0},
    {"skill": "Fake Bolt", "dps": 55555.0, "group": 3, "weaponSet": 1, "avgHit": 2222.0, "speed": 1.0, "crit": 12.5},
]
FAKE_ITEMS = []
FAKE_JEWELS = []


def make_fake_fixture(tmp):
    """造一个结构完全不同的最小管线产物目录。"""
    d = Path(tmp)
    (d / "pob2_output.json").write_text(json.dumps(FAKE_POB2, ensure_ascii=False), encoding="utf-8")
    (d / "all_skill_dps.json").write_text(json.dumps(FAKE_DPS_ROWS, ensure_ascii=False), encoding="utf-8")
    (d / "verify_all.json").write_text(json.dumps({
        "allPass": True,
        "gates": [{"gate": "G1", "name": "fake", "pass": True, "exit": 0}],
    }, ensure_ascii=False), encoding="utf-8")
    (d / "char_data_alignment.json").write_text(json.dumps({
        "lexiconUnresolved": [], "lexiconUnresolvedCount": 0,
    }, ensure_ascii=False), encoding="utf-8")
    return d


def main():
    # ★ 结构层与桥接层必须**同源**（★ 同一个角色目录）
    #   之前读 kit 根目录的**静态旧产物** -> 两边不同源 -> 假不一致
    real_struct_path = test_paths.resolve_role_data() / "build_structure.json"

    print("T1 当前角色：main_damage_skill 与桥接层 get_main_dps() 四元组一致")
    check("结构文件存在", real_struct_path.is_file(), str(real_struct_path))
    if not real_struct_path.is_file():
        return 1
    st = load_structure(real_struct_path)
    mds = st.get("main_damage_skill") or {}
    b = Bridge(test_paths.resolve_role_data())
    dm = b.get_main_dps()
    check("桥接层 get_main_dps 可用", dm.get("ok"), str(dm.get("reason")))
    check("组号一致", mds.get("socket_group_id") == dm.get("group"),
          "结构 %s vs 桥接 %s" % (mds.get("socket_group_id"), dm.get("group")))
    check("武器组一致", mds.get("weapon_set") == dm.get("weaponSet"),
          "结构 %s vs 桥接 %s" % (mds.get("weapon_set"), dm.get("weaponSet")))
    q = mds.get("dps_quadruple") or {}
    check("四元组含每次命中", q.get("avgHit") == dm.get("avgHit"), "%s vs %s" % (q.get("avgHit"), dm.get("avgHit")))
    check("四元组含暴击", q.get("crit") == dm.get("crit"), "%s vs %s" % (q.get("crit"), dm.get("crit")))
    check("caliber 一致", mds.get("caliber") == dm.get("caliber"), "%s vs %s" % (mds.get("caliber"), dm.get("caliber")))
    check("confidence=high", mds.get("confidence") == "high", str(mds.get("confidence")))

    print("T2 当前角色：所有组都分到 role")
    groups = {g["id"]: g for g in st.get("skill_groups", [])}
    main_id = mds.get("socket_group_id")
    check("主输出组 role=main_damage", (groups.get(main_id) or {}).get("role") == "main_damage",
          str((groups.get(main_id) or {}).get("role")))
    check("每个组都分配了 role",
          all(g.get("role") for g in (st.get("skill_groups") or [])))
    check("所有 role 在枚举内", all(g.get("role") in (
        "main_damage", "secondary_damage", "aura", "herald", "trigger", "utility", "movement")
        for g in st.get("skill_groups", [])), "")

    print("T3 当前角色：mechanic_dependencies 结构完整")
    deps = st.get("mechanic_dependencies") or []
    kinds = {d.get("type") for d in deps}
    check("依赖项非空", bool(deps), "实际 %s" % sorted(kinds))
    check("依赖类型无重复", len(kinds) == len(deps), "实际 %s" % sorted(kinds))
    check("依赖项均有 source 与 confidence", all(d.get("source") and d.get("confidence") for d in deps), "")
    check("依赖项均有依据（evidence 非空）", all(d.get("evidence") for d in deps), "")
    check("无 unknown_mechanic（规则全覆盖）", "unknown_mechanic" not in kinds, str(sorted(kinds)))
    # 「改树珠宝」这类依赖**只在角色真带了那种珠宝时**才有；一致性由假角色 fixture 验证
    #   （T4：无珠宝 -> 无改树珠宝依赖）。
    tree_jewels = [d for d in deps if d.get("type") == "timeless_jewel_tree_override"]
    check("改树珠宝依赖项都带 activeMechanisms",
          all(d.get("activeMechanisms") for d in tree_jewels), "实际 %d 项" % len(tree_jewels))

    print("T4 假角色 fixture：结构完全不同，不崩溃且分类合理")
    tmp = tempfile.mkdtemp(prefix="struct_fake_")
    try:
        fd = make_fake_fixture(tmp)
        fout = Path(tmp) / "fake_structure.json"
        r = run_structure(fd, fout)
        check("假角色跑通（exit 0）", r.returncode == 0, (r.stdout or "")[-300:] + (r.stderr or "")[-300:])
        if r.returncode == 0:
            fs = load_structure(fout)
            fm = fs.get("main_damage_skill") or {}
            fgroups = {g["id"]: g for g in fs.get("skill_groups", [])}
            check("假角色主输出 = 组 3", fm.get("socket_group_id") == 3, str(fm.get("socket_group_id")))
            check("假角色主输出技能名正确", fm.get("skill_name") == "Fake Bolt", str(fm.get("skill_name")))
            check("假角色四元组完整", (fm.get("dps_quadruple") or {}).get("avgHit") == 2222.0,
                  str((fm.get("dps_quadruple") or {}).get("avgHit")))
            check("假角色组 1 = aura", (fgroups.get(1) or {}).get("role") == "aura",
                  str((fgroups.get(1) or {}).get("role")))
            check("假角色组 2 = movement", (fgroups.get(2) or {}).get("role") == "movement",
                  str((fgroups.get(2) or {}).get("role")))
            check("假角色组 3 = main_damage", (fgroups.get(3) or {}).get("role") == "main_damage",
                  str((fgroups.get(3) or {}).get("role")))
            fa = fs.get("build_archetype") or {}
            check("假角色 archetype 非空", bool(fa.get("primary_tag")), str(fa.get("primary_tag")))
            check("假角色 archetype 与当前角色不同", fa.get("primary_tag") != st.get("build_archetype", {}).get("primary_tag"),
                  "假 %s vs 真 %s" % (fa.get("primary_tag"), st.get("build_archetype", {}).get("primary_tag")))
            check("假角色 confidence 反映规则确定性",
                  fm.get("confidence") == "high" and all(g.get("confidence") == "high" for g in fs.get("skill_groups", [])),
                  "main=%s" % fm.get("confidence"))
            check("假角色无珠宝 → 无改树珠宝依赖",
                  not [d for d in fs.get("mechanic_dependencies", []) if d.get("type") == "timeless_jewel_tree_override"], "")
            check("假角色无 allocMode=2 节点 → ws2 无专属天赋",
                  (fs.get("weapon_set_usage", {}).get("ws2", {}) or {}).get("alloc_mode_node_count") == 0, "")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("T5 假角色 fixture：未覆盖机制走 unknown_mechanic 分支")
    tmp2 = tempfile.mkdtemp(prefix="struct_unknown_")
    try:
        fd = make_fake_fixture(tmp2)
        # 把组 2 换成 PoB2 原生标签无法归类的技能（无 Aura/Herald/Trigger/Movement/伤害类型）
        p = fd / "pob2_output.json"
        j = json.loads(p.read_text(encoding="utf-8"))
        j["groupFacts"][1]["activeSkill"] = {
            "name": "Mystery Skill", "gemType": "Odd", "gemFamily": "",
            "tags": ["totem"], "skillTypes": ["Totemable", "Brand"]}
        p.write_text(json.dumps(j, ensure_ascii=False), encoding="utf-8")
        fout = Path(tmp2) / "unknown_structure.json"
        r = run_structure(fd, fout)
        check("未覆盖机制跑通（不崩溃）", r.returncode == 0, (r.stdout or "")[-300:] + (r.stderr or "")[-300:])
        if r.returncode == 0:
            us = load_structure(fout)
            ug = {g["id"]: g for g in us.get("skill_groups", [])}
            check("未覆盖组 confidence=low", (ug.get(2) or {}).get("confidence") == "low",
                  str((ug.get(2) or {}).get("confidence")))
            check("未覆盖组有 unresolved_reason", bool((ug.get(2) or {}).get("unresolved_reason")),
                  str((ug.get(2) or {}).get("unresolved_reason")))
            ukinds = {d.get("type") for d in us.get("mechanic_dependencies", [])}
            check("输出 unknown_mechanic 依赖", "unknown_mechanic" in ukinds, str(sorted(ukinds)))
            um = [d for d in us.get("mechanic_dependencies", []) if d.get("type") == "unknown_mechanic"]
            check("unknown_mechanic 记录了原始来源", bool(um) and bool(um[0].get("rawSource")), "")
            check("unresolved 段非空", bool(us.get("unresolved")), "")
    finally:
        shutil.rmtree(tmp2, ignore_errors=True)

    print("T6 扫描脚本不再硬编码组号")
    src = (HERE / "marginal_scan.py").read_text(encoding="utf-8")
    check("无字面量 group=11", "group=11" not in src and '"group": 11' not in src, "")
    # 护栏跟着当前角色走（技能名从结构层派生，换连接也成立）
    import test_paths as _tp
    _mn = (json.loads((_tp.resolve_role_data() / "build_structure.json").read_text(encoding="utf-8"))
           .get("main_damage_skill") or {}).get("skill_name") or ""
    check("无字面量 %s" % _mn, bool(_mn) and _mn not in src, "技能=%s" % _mn)
    check("读取 build_structure.json", "build_structure.json" in src, "")
    check("variant 从结构派生", "build_variants" in src, "")
    ast.parse(src)  # 语法可解析
    check("marginal_scan.py 语法正确", True, "")

    print()
    print("结果: PASS %d / FAIL %d" % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
