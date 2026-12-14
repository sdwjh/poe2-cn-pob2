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
    """保证扫描行集覆盖：**已有组** × 两个武器组，外加 need_groups 里点名的组。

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
    """补齐**全部组**的行（给需要改「组 1 的行」的 fixture 用）。"""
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
    # 方案 A：transform 只看**数组**（tf_a/tf_b/tf_c 不改）
    _is_obj = isinstance(dps, dict)
    _rows = (dps.get("rows") or []) if _is_obj else (dps or [])
    po, _rows = transform(po, _rows)
    # 写回时保住对象的 mode/scannedGroups（否则结构层读到 unknown -> 拿不到 reason）
    if _is_obj:
        _o = dict(dps)
        _o["rows"] = _rows
        dps = _o
    else:
        dps = _rows
    # 写回两份产物（R6：清单 4.2 漏了这两行 -> transform 的效果全丢）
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


# 目标组从**当前角色的数据**里选（不写死组号，换连接后这些夹具依然成立）
_DPS0 = json.loads((DATA / "all_skill_dps.json").read_text(encoding="utf-8-sig"))
_ROWS0 = (_DPS0.get("rows") or []) if isinstance(_DPS0, dict) else (_DPS0 or [])
_ST0 = json.loads((DATA / "build_structure.json").read_text(encoding="utf-8"))
_ROLES0 = {g["id"]: g.get("role") for g in (_ST0.get("skill_groups") or [])}


def _top_ws1_group(rows=None):
    """ws1 DPS 最高的组（夹具把它改造成召唤/触发 BD，主输出就该是它）。"""
    _rs = _ROWS0 if rows is None else rows
    _best = None
    for _r in _rs:
        if _r.get("weaponSet") != 1:
            continue
        if _best is None or (_r.get("dps") or 0) > (_best.get("dps") or 0):
            _best = _r
    return (_best or {}).get("group")


def _ws2_only_damage_group(rows=None):
    """只有武器组 2 有 DPS 行的伤害组（删掉 ws2 后它必须降级 + 写明原因）。"""
    _rs = _ROWS0 if rows is None else rows
    _by = {}
    for _r in _rs:
        _by.setdefault(_r.get("group"), set()).add(_r.get("weaponSet"))
    _cands = [g for g, _ws in _by.items()
              if 2 in _ws and 1 not in _ws
              and _ROLES0.get(g) in ("secondary_damage", "main_damage")]
    if not _cands:
        return None
    _cands.sort(key=lambda g: max((r.get("dps") or 0) for r in _rs if r.get("group") == g),
                 reverse=True)
    return _cands[0]


def gf_of(po, gid):
    return next(g for g in po["groupFacts"] if g["group"] == gid)


# --------------------------------------------------------------------------
# Fixture A：纯召唤 BD
# --------------------------------------------------------------------------
def tf_a(po, dps, gid=None, new_id=None):
    """纯召唤 BD：把目标组改成召唤/法术技能（目标组从数据里选，不写死组号）。"""
    gid = gid if gid is not None else _top_ws1_group(dps)
    g = gf_of(po, gid)
    g["activeSkill"]["skillTypes"] = ["Minion", "Spell"]
    g["activeSkill"]["tags"] = ["minion", "spell"]
    g["supports"].append({"name": "Minion Damage", "gemType": "Support",
                            "tags": ["minion", "support"], "gemFamily": ""})
    po["jewels"] = []
    po["jewelFacts"] = []
    if new_id is not None and new_id != gid:
        gf_of(po, gid)["group"] = new_id
        for r in dps:
            if r["group"] == gid:
                r["group"] = new_id
        for _ws in ("ws1", "ws2"):
            _pn = (po.get("panels") or {}).get(_ws)
            if isinstance(_pn, dict) and _pn.get("mainSocketGroup") == gid:
                _pn["mainSocketGroup"] = new_id
    return po, dps


# --------------------------------------------------------------------------
# Fixture B：纯触发 BD
# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
def tf_b(po, dps, gid=None, new_id=None):
    """纯触发 BD：把目标组的 DPS 抬到全场最高（目标组从数据里选）。"""
    gid = gid if gid is not None else _top_ws1_group(dps)
    for r in dps:
        if r["group"] == gid and r["weaponSet"] == 1:
            r["dps"], r["avgHit"], r["crit"] = 2000000.0, 50000.0, 30.0
        elif r["group"] == gid:
            r["dps"] = 0.0
    if new_id is not None and new_id != gid:
        gf_of(po, gid)["group"] = new_id
        for r in dps:
            if r["group"] == gid:
                r["group"] = new_id
    return po, dps


# --------------------------------------------------------------------------
# Fixture C：单武器组近战 BD
# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
def tf_c(po, dps, gid=None, new_id=None):
    """单武器组近战 BD：删 panels.ws2 与全部 ws2 行，目标组抬到最高。"""
    gid = gid if gid is not None else _top_ws1_group(dps)
    po["panels"].pop("ws2", None)
    # 单武器组构筑：allocMode 的 ws2 节点也必须清空（get_alloc_mode_facts() 读
    # pob2_output.json.allocModeFacts，独立于 panels.ws2；不清会假阳性 weapon_set_swap）
    po["allocModeFacts"]["ws2"] = []
    dps = [r for r in dps if r.get("weaponSet") == 1]
    g1 = next(r for r in dps if r["group"] == gid)
    g1["dps"], g1["avgHit"], g1["crit"] = 900000.0, 30000.0, 40.0
    if new_id is not None and new_id != gid:
        gf_of(po, gid)["group"] = new_id
        for r in dps:
            if r["group"] == gid:
                r["group"] = new_id
        po["panels"]["ws1"]["mainSocketGroup"] = new_id
    return po, dps



def run_fixture(tag, tf, expect_main, expect_ws, extra, need_groups=(), pick=None):
    """跑一个 fixture（基础断言 + 组号改 99 的受控变换）。"""
    tmp = tempfile.mkdtemp(prefix="struct_fx_" + tag + "_")
    try:
        _gid = pick() if pick else expect_main
        d = make_fixture(tmp, lambda po, dps: tf(po, dps, _gid), need_groups)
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
        # 组号受控变换：主输出组 id → 99，结果跟着变
        tmp2 = tempfile.mkdtemp(prefix="struct_fx_" + tag + "_99_")
        try:
            d2 = make_fixture(tmp2, lambda po, dps: tf(po, dps, _gid, 99), need_groups)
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
def extra_a(st, gid=None):
    check("A archetype=minion", st["build_archetype"]["primary_tag"] == "minion",
          st["build_archetype"]["primary_tag"])
    check("A 无改树珠宝依赖",
          not [x for x in st["mechanic_dependencies"]
               if x["type"] == "timeless_jewel_tree_override"], "")
    g5 = next((g for g in st["skill_groups"] if g["id"] == gid), None)
    check("A 目标组不再被当成 aura", g5 and g5["role"] != "aura", str(g5 and g5["role"]))
    check("A 主输出 confidence=high", st["main_damage_skill"]["confidence"] == "high",
          st["main_damage_skill"]["confidence"])


# --fixture-dir：仅构建 fixture 数据目录（供 run_e2e / test_agent_api 端到端验收复用），不跑断言
_FIXDIR = "--fixture-dir" in sys.argv

if not _FIXDIR:
    print("=== Fixture A：纯召唤 BD ===")
    run_fixture("A", tf_a, _top_ws1_group(), 1, extra_a, need_groups=(_top_ws1_group(),), pick=_top_ws1_group)

# ============================ Fixture B ============================
def extra_b(st, gid=None):
    g10 = next((g for g in st["skill_groups"] if g["id"] == gid), None)
    check("B 目标组 role=main_damage", g10 and g10["role"] == "main_damage",
          str(g10 and g10["role"]))
    check("B confidence=high（四元组与桥接层一致）",
          st["main_damage_skill"]["confidence"] == "high",
          st["main_damage_skill"]["confidence"])
    check("B 四元组完整", all(st["main_damage_skill"]["dps_quadruple"].get(k) is not None
                          for k in ("group", "weaponSet", "avgHit", "crit")), "")


if not _FIXDIR:
    print("=== Fixture B：纯触发 BD ===")
    run_fixture("B", tf_b, _top_ws1_group(), 1, extra_b, need_groups=(_top_ws1_group(),), pick=_top_ws1_group)

# ============================ Fixture C ============================
def extra_c(st, gid=None):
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
    # 只绑定武器组 2 的伤害组：删掉 ws2 行后该组无任何 DPS 行，
    # 伤害组缺行必须 low + unresolved_reason，不得静默留空。
    _g4id = _ws2_only_damage_group()
    g4 = next((g for g in st["skill_groups"] if g["id"] == _g4id), None)
    check("C 只有 ws2 行的伤害组缺 DPS 行 → low + unresolved_reason（不静默留空）",
          g4 is not None and g4["role"] == "secondary_damage" and g4["confidence"] == "low"
          and bool(g4["unresolved_reason"]) and g4["evidence"]["dps"] is None,
          "组=%s role=%s conf=%s reason=%s" % (_g4id, g4 and g4["role"],
                                        g4 and g4["confidence"], g4 and g4["unresolved_reason"]))


if not _FIXDIR:
    print("=== Fixture C：单武器组近战 BD ===")
    run_fixture("C", tf_c, _top_ws1_group(), 1, extra_c, need_groups=(_top_ws1_group(),), pick=_top_ws1_group)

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
