#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""结构提取层泛化验证（test_structure_fixtures.py）—— 回归测试

在真实管线产物副本上做受控变换（复用 --data-dir 覆盖机制），3 个结构差异极大的 fixture：
  A 纯召唤 BD：archetype=minion、主输出=组 11、无改树珠宝依赖、组 5 不再是 aura
  B 纯触发 BD：trigger 组成为主输出（main=组 10）、rule 文案不再声称排除 trigger
  C 单武器组近战 BD：ws2 面板删除 → available=false + unresolved_reason、主输出=组 1/ws1、archetype=melee
每个 fixture 额外断言：把主输出组 id 改成 99（受控变换）→ main_damage_skill.socket_group_id 跟着变，
其余结果不变 —— 证明判定不依赖组号硬编码。

硬约束：只经桥接层读数据（build_structure.py 子进程）；不修改任何 PoB2 输入。
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
import test_paths
DATA = test_paths.resolve_role_data()
PY = sys.executable
PASS = []
FAIL = []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS" if cond else "FAIL") + " " + name + (" | " + detail if detail else ""))


def _ensure_rows(dps, need_groups=()):
    """保证扫描行集覆盖：**已有组** × 两个武器组，★ 外加 need_groups 里点名的组。

    ★ 产物有两种形态（★ 绝不能直接迭代对象 —— 那会迭代出**键名字符串**）：
      ★ 新格式 {rows, mode, scannedGroups, totalGroups}
      ★ 旧格式 纯数组（★ mode=unknown）
    ★ 按 mode 决定补不补：
      full    -> 全组都扫过，★ 不用补
      limited -> 只扫了部分组，★ 按 need_groups 补
      unknown -> ★ 保守补（旧逻辑）
    ★ ★ 只补 need_groups 点名的组：★ 各 fixture 的需求相反 ——
      Fixture B 要「组 10 有行」（把它设成最高 -> 主输出应变组 10），
      Fixture C 要「组 4 没有行」（单武器组构筑 -> 组 4 缺行应报 low）。
    """
    _is_obj = isinstance(dps, dict)
    _rows = (dps.get("rows") or []) if _is_obj else (dps or [])
    _mode = (dps.get("mode") or "unknown") if _is_obj else "unknown"
    if _mode == "full":
        return dps                      # ★ 全组已有，★ 不补
    have = {(r.get("group"), r.get("weaponSet")) for r in _rows}   # ★ 只迭代 rows
    if not have:
        return dps
    _groups = sorted({g for (g, _ws) in have if g is not None} | set(need_groups or ()))
    _t = dict(_rows[0])
    out = list(_rows)
    for g in _groups:
        for ws in (1, 2):
            if (g, ws) in have:
                continue
            r = dict(_t)
            r["group"] = g
            r["weaponSet"] = ws
            r["dps"] = 0.0
            r["avgHit"] = 0.0
            r["crit"] = 0.0
            out.append(r)
    if _is_obj:
        _o = dict(dps)
        _o["rows"] = out
        return _o
    return out


def _ensure_groups(dps, max_group=20):
    """补齐**全部组**的行（★ 给需要改「组 1 的行」的 fixture 用）。"""
    _is_obj = isinstance(dps, dict)
    _rows = (dps.get("rows") or []) if _is_obj else (dps or [])
    have = {(r.get("group"), r.get("weaponSet")) for r in _rows}
    if not have:
        return dps
    _t = dict(_rows[0])
    out = list(_rows)
    for g in range(1, max_group + 1):
        for ws in (1, 2):
            if (g, ws) in have:
                continue
            r = dict(_t)
            r["group"] = g
            r["weaponSet"] = ws
            r["dps"] = 0.0
            r["avgHit"] = 0.0
            r["crit"] = 0.0
            out.append(r)
    if _is_obj:
        _o = dict(dps)
        _o["rows"] = out
        return _o
    return out


def make_fixture(tmp, transform, need_groups=()):
    """复制真实产物到临时目录，应用受控变换。"""
    d = Path(tmp) / "data"
    d.mkdir(parents=True, exist_ok=True)
    for f in ("pob2_output.json", "all_skill_dps.json", "verify_all.json",
              "char_data_alignment.json"):
        (d / f).write_bytes((DATA / f).read_bytes())
    po = json.loads((d / "pob2_output.json").read_text(encoding="utf-8-sig"))
    dps = json.loads((d / "all_skill_dps.json").read_text(encoding="utf-8-sig"))
    dps = _ensure_rows(dps, need_groups)
    # ★ 方案 A：★ transform 只看**数组**（★ tf_a/tf_b/tf_c 不改）
    _is_obj = isinstance(dps, dict)
    _rows = (dps.get("rows") or []) if _is_obj else (dps or [])
    po, _rows = transform(po, _rows)
    # ★ 写回时保住对象的 mode/scannedGroups（★ 否则结构层读到 unknown -> 拿不到 reason）
    if _is_obj:
        _o = dict(dps)
        _o["rows"] = _rows
        dps = _o
    else:
        dps = _rows
    # ★★★ 写回两份产物（★ R6：★ 清单 4.2 漏了这两行 -> transform 的效果全丢）
    (d / "pob2_output.json").write_text(json.dumps(po, ensure_ascii=False), encoding="utf-8")
    (d / "all_skill_dps.json").write_text(json.dumps(dps, ensure_ascii=False), encoding="utf-8")
    return d


def run_structure(d, out):
    r = subprocess.run([PY, str(HERE / "build_structure.py"),
                        "--data-dir", str(d), "--out", str(out)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r


def load(out):
    return json.loads(Path(out).read_text(encoding="utf-8"))


def gf_of(po, gid):
    return next(g for g in po["groupFacts"] if g["group"] == gid)


# --------------------------------------------------------------------------
# Fixture A：纯召唤 BD
# --------------------------------------------------------------------------
def tf_a(po, dps, main_id=11):
    g11 = gf_of(po, 11)
    g11["activeSkill"]["skillTypes"] = ["Minion", "Spell"]
    g11["activeSkill"]["tags"] = ["minion", "spell"]
    g11["supports"].append({"name": "Minion Damage", "gemType": "Support",
                            "tags": ["minion", "support"], "gemFamily": ""})
    gf_of(po, 5)["activeSkill"]["skillTypes"] = ["Minion"]
    po["jewels"] = []
    po["jewelFacts"] = []
    if main_id != 11:
        gf_of(po, 11)["group"] = main_id
        for r in dps:
            if r["group"] == 11:
                r["group"] = main_id
        po["panels"]["ws2"]["mainSocketGroup"] = main_id
    return po, dps


# --------------------------------------------------------------------------
# Fixture B：纯触发 BD —— 组 10（trigger）DPS 设为全场最高
# --------------------------------------------------------------------------
def tf_b(po, dps, main_id=10):
    for r in dps:
        if r["group"] == 10 and r["weaponSet"] == 1:
            r["dps"], r["avgHit"], r["crit"] = 2000000.0, 50000.0, 30.0
        elif r["group"] == 10:
            r["dps"] = 0.0
        if r["group"] == 11 and r["weaponSet"] == 2:
            r["dps"] = 100000.0
    if main_id != 10:
        gf_of(po, 10)["group"] = main_id
        for r in dps:
            if r["group"] == 10:
                r["group"] = main_id
    return po, dps


# --------------------------------------------------------------------------
# Fixture C：单武器组近战 BD —— 删 panels.ws2 与全部 ws2 行，组 1 为最高 DPS
# --------------------------------------------------------------------------
def tf_c(po, dps, main_id=1):
    po["panels"].pop("ws2", None)
    # 单武器组构筑：allocMode 的 ws2 节点也必须清空（get_alloc_mode_facts() 读
    # pob2_output.json.allocModeFacts，独立于 panels.ws2；不清会假阳性 weapon_set_swap）
    po["allocModeFacts"]["ws2"] = []
    dps = [r for r in dps if r.get("weaponSet") == 1]
    g1 = next(r for r in dps if r["group"] == 1)
    g1["dps"], g1["avgHit"], g1["crit"] = 900000.0, 30000.0, 40.0
    if main_id != 1:
        gf_of(po, 1)["group"] = main_id
        for r in dps:
            if r["group"] == 1:
                r["group"] = main_id
        po["panels"]["ws1"]["mainSocketGroup"] = main_id
    return po, dps


def run_fixture(tag, tf, expect_main, expect_ws, extra, need_groups=()):
    """跑一个 fixture（基础断言 + 组号改 99 的受控变换）。"""
    tmp = tempfile.mkdtemp(prefix="struct_fx_" + tag + "_")
    try:
        d = make_fixture(tmp, lambda po, dps: tf(po, dps), need_groups)
        out = Path(tmp) / "structure.json"
        r = run_structure(d, out)
        check("%s 跑通（exit 0）" % tag, r.returncode == 0,
              (r.stdout or "")[-200:] + (r.stderr or "")[-200:])
        if r.returncode != 0:
            return None
        st = load(out)
        mds = st["main_damage_skill"]
        check("%s 主输出=组 %s" % (tag, expect_main), mds["socket_group_id"] == expect_main,
              str(mds["socket_group_id"]))
        check("%s 主输出武器组=%s" % (tag, expect_ws), mds["weapon_set"] == expect_ws,
              str(mds["weapon_set"]))
        check("%s rule 不再声称排除 trigger" % tag, "trigger" not in mds["rule"], mds["rule"])
        check("%s 无 unknown_mechanic（规则全覆盖）" % tag,
              not [x for x in st["mechanic_dependencies"] if x["type"] == "unknown_mechanic"], "")
        check("%s unresolved 无重复项" % tag,
              len(st["unresolved"]) == len({(x.get("type"), x.get("source")) for x in st["unresolved"]}), "")
        extra(st)
        # 组号受控变换：主输出组 id → 99，结果跟着变
        tmp2 = tempfile.mkdtemp(prefix="struct_fx_" + tag + "_99_")
        try:
            d2 = make_fixture(tmp2, lambda po, dps: tf(po, dps, main_id=99), need_groups)
            out2 = Path(tmp2) / "structure.json"
            r2 = run_structure(d2, out2)
            check("%s 组号改 99 跑通" % tag, r2.returncode == 0,
                  (r2.stdout or "")[-200:] + (r2.stderr or "")[-200:])
            if r2.returncode == 0:
                st2 = load(out2)
                m2 = st2["main_damage_skill"]
                check("%s 组号 99 → 主输出跟着变" % tag, m2["socket_group_id"] == 99,
                      str(m2["socket_group_id"]))
                check("%s 组号 99 → 武器组不变" % tag, m2["weapon_set"] == expect_ws,
                      str(m2["weapon_set"]))
                check("%s 组号 99 → confidence 不变" % tag, m2["confidence"] == mds["confidence"],
                      str(m2["confidence"]))
                check("%s 组号 99 → archetype 不变" % tag,
                      st2["build_archetype"]["primary_tag"] == st["build_archetype"]["primary_tag"],
                      str(st2["build_archetype"]["primary_tag"]))
        finally:
            shutil.rmtree(tmp2, ignore_errors=True)
        return st
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ============================ Fixture A ============================
def extra_a(st):
    check("A archetype=minion", st["build_archetype"]["primary_tag"] == "minion",
          st["build_archetype"]["primary_tag"])
    check("A 无改树珠宝依赖",
          not [x for x in st["mechanic_dependencies"]
               if x["type"] == "timeless_jewel_tree_override"], "")
    g5 = next(g for g in st["skill_groups"] if g["id"] == 5)
    check("A 组 5 不再是 aura", g5["role"] != "aura", g5["role"])
    check("A 主输出 confidence=high", st["main_damage_skill"]["confidence"] == "high",
          st["main_damage_skill"]["confidence"])


# --fixture-dir：仅构建 fixture 数据目录（供 run_e2e / test_agent_api 端到端验收复用），不跑断言
_FIXDIR = "--fixture-dir" in sys.argv

if not _FIXDIR:
    print("=== Fixture A：纯召唤 BD ===")
    run_fixture("A", tf_a, 11, 2, extra_a, need_groups=(11,))

# ============================ Fixture B ============================
def extra_b(st):
    g10 = next(g for g in st["skill_groups"] if g["id"] == 10)
    check("B 组 10 role=main_damage", g10["role"] == "main_damage", g10["role"])
    check("B confidence=high（四元组与桥接层一致）",
          st["main_damage_skill"]["confidence"] == "high",
          st["main_damage_skill"]["confidence"])
    check("B 四元组完整", all(st["main_damage_skill"]["dps_quadruple"].get(k) is not None
                          for k in ("group", "weaponSet", "avgHit", "crit")), "")


if not _FIXDIR:
    print("=== Fixture B：纯触发 BD ===")
    run_fixture("B", tf_b, 10, 1, extra_b, need_groups=(10, 11))

# ============================ Fixture C ============================
def extra_c(st):
    ws2 = st["weapon_set_usage"]["ws2"]
    check("C ws2 available=false", ws2.get("available") is False, str(ws2.get("available")))
    check("C ws2 unresolved_reason 非空", bool(ws2.get("unresolved_reason")),
          str(ws2.get("unresolved_reason")))
    check("C archetype=melee", st["build_archetype"]["primary_tag"] == "melee",
          st["build_archetype"]["primary_tag"])
    from pob2_bridge import Bridge
    p1 = Bridge(DATA).get_panel_by_weapon_set(1)
    check("C ws1.mainGroup == 面板 mainSocketGroup",
          st["weapon_set_usage"]["ws1"]["mainGroup"] == p1.get("mainSocketGroup"),
          "%s vs %s" % (st["weapon_set_usage"]["ws1"]["mainGroup"], p1.get("mainSocketGroup")))
    check("C 无 weapon_set_swap（allocMode ws2 已清空）",
          not [x for x in st["mechanic_dependencies"] if x["type"] == "weapon_set_swap"],
          str([x["type"] for x in st["mechanic_dependencies"]]))
    # 组 4（Spear Throw）只绑定武器组 2：删掉 ws2 行后该组无任何 DPS 行，
    # 伤害组缺行必须 low + unresolved_reason，不得静默留空。
    g4 = next(g for g in st["skill_groups"] if g["id"] == 4)
    check("C 组 4 缺 DPS 行 → low + unresolved_reason（不静默留空）",
          g4["role"] == "secondary_damage" and g4["confidence"] == "low"
          and bool(g4["unresolved_reason"]) and g4["evidence"]["dps"] is None,
          "role=%s conf=%s reason=%s" % (g4["role"], g4["confidence"], g4["unresolved_reason"]))


if not _FIXDIR:
    print("=== Fixture C：单武器组近战 BD ===")
    run_fixture("C", tf_c, 1, 1, extra_c, need_groups=(1,))

if not _FIXDIR:
    print()
    print("=== 测试汇总: PASS %d / FAIL %d ===" % (len(PASS), len(FAIL)))
    sys.exit(1 if FAIL else 0)
else:
    import argparse as _ap
    _p = _ap.ArgumentParser()
    _p.add_argument("--fixture-dir", required=True)
    _p.add_argument("--tag", default="A")
    _a = _p.parse_known_args()[0]
    _d = make_fixture(Path(_a.fixture_dir), {"A": tf_a, "B": tf_b, "C": tf_c}[_a.tag])
    print(_d)
    sys.exit(0)
