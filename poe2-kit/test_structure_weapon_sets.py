#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""武器组角色 / 技能组绑定 / 辅助服务关系 测试（schema 1.1 三新字段）。

覆盖：当前角色（ws2 核心/ws1 副输出/倾向/三桶）、Fixture C（单武器组降级）、
Fixture A（珠宝删后不误判 + 桶按 role 分类）、组号受控变换（不硬编码组号）、
关键词表未覆盖节点（mixed + low）。
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
PY = sys.executable
import test_paths
from test_structure_fixtures import _ensure_rows
DATA = test_paths.resolve_role_data()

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


def build(data_dir, out):
    return subprocess.run([PY, str(HERE / "build_structure.py"),
                           "--data-dir", str(data_dir), "--out", str(out)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def make_fixture(tag):
    tmp = Path(tempfile.mkdtemp(prefix="wsrole_" + tag + "_"))
    rr = subprocess.run([PY, str(HERE / "test_structure_fixtures.py"),
                         "--fixture-dir", str(tmp), "--tag", tag],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert rr.returncode == 0, rr.stdout + rr.stderr
    return tmp


def copy_artifacts(dst):
    dst.mkdir(parents=True, exist_ok=True)
    for f in ("pob2_output.json", "all_skill_dps.json", "verify_all.json",
              "char_data_alignment.json"):
        shutil.copy(DATA / f, dst / f)
    # ★ 补齐扫描行集（★ limited 扫描只有部分组 -> fixture 要改的组得先有行）
    _dps = json.loads((dst / "all_skill_dps.json").read_text(encoding="utf-8-sig"))
    (dst / "all_skill_dps.json").write_text(
        json.dumps(_ensure_groups(_dps), ensure_ascii=False), encoding="utf-8")
    return dst

    # ★ 补齐扫描行集（★ 真实产物可能是「限定组扫描」只有 1~2 行 ->
    #   fixture 要改「组 1 的行」才改得到 -> 缺什么按现有行补模板）
    _dps = json.loads((dst / "all_skill_dps.json").read_text(encoding="utf-8-sig"))
    (dst / "all_skill_dps.json").write_text(
        json.dumps(_ensure_groups(_dps), ensure_ascii=False), encoding="utf-8")

# ---------------------------------------------------------------- T1 当前角色
print("--- T1 当前角色 weapon_set_role / bindings / support_to_main ---")
st = json.loads((DATA / "build_structure.json").read_text(encoding="utf-8"))
# ★ 主组 DPS 从**产物**读（★ 断言「结构层与产物层自洽」，★ 不写死某次跑出来的数字）
_po = json.loads((DATA / "pob2_output.json").read_text(encoding="utf-8"))
def _main_dps(ws):
    return ((_po.get("panels") or {}).get(ws) or {}).get("main") or {}
_ws2_dps = _main_dps("ws2").get("TotalDPS") or 0
_ws1_dps = _main_dps("ws1").get("TotalDPS") or 0
check("T1a schema_version=1.2", st.get("schema_version") == "1.2")
w = st["weapon_set_role"]
check("T1b ws2=core_damage high", w["ws2"]["role"] == "core_damage" and w["ws2"]["confidence"] == "high")
check("T1c ws2 evidence 含 main_damage 组 11",
      11 in (w["ws2"]["evidence"].get("bound_main_damage_group_ids") or []))
check("T1d ws2 面板主组 DPS 与 pob2_output 自洽",
      abs((w["ws2"]["evidence"].get("panel_main_group_dps") or 0) - _ws2_dps) < 1,
      "structure=%s vs pob2_output=%s" % (w["ws2"]["evidence"].get("panel_main_group_dps"), _ws2_dps))
check("T1e ws2 倾向=damage_oriented", w["ws2"]["alloc_mode_tendency"]["tendency"] == "damage_oriented")
check("T1f ws1=secondary_damage high",
      w["ws1"]["role"] == "secondary_damage" and w["ws1"]["confidence"] == "high")
check("T1g ws1 ratio_vs_core 与产物自洽（null 时 panel DPS 也应 null）",
      (w["ws1"]["evidence"].get("ratio_vs_core") is None
       and w["ws1"]["evidence"].get("panel_main_group_dps") is None)
      or (w["ws1"]["evidence"].get("ratio_vs_core") is not None
          and _ws2_dps > 0
          and abs(w["ws1"]["evidence"]["ratio_vs_core"] - _ws1_dps / _ws2_dps) < 1e-3),
      "ratio=%s panel=%s（产物 ws1=%s ws2=%s）" % (w["ws1"]["evidence"].get("ratio_vs_core"),
                                              w["ws1"]["evidence"].get("panel_main_group_dps"),
                                              _ws1_dps, _ws2_dps))
check("T1h ws1 倾向=defense_oriented", w["ws1"]["alloc_mode_tendency"]["tendency"] == "defense_oriented")
sgb = {g["group_id"]: g for g in st["skill_group_bindings"]}
check("T1i bindings 组数与 skill_groups 自洽", len(sgb) == len(st.get("skill_groups") or []),
      "%d vs %d" % (len(sgb), len(st.get("skill_groups") or [])))
check("T1j 每组带 alloc_mode_tendency",
      all(g.get("alloc_mode_tendency") in ("damage_oriented", "defense_oriented", "mixed")
          for g in sgb.values()))
check("T1k 组1(ws1)=defense_oriented 组4(ws2)=damage_oriented",
      sgb[1]["alloc_mode_tendency"] == "defense_oriented"
      and sgb[4]["alloc_mode_tendency"] == "damage_oriented")
s2m = st["support_to_main"]
both_ids = set(e["group_id"] for e in s2m["bound_both"])
check("T1l bound_both 含 5(光环)/6(Buff)/12/14(捷)", {5, 6, 12, 14} <= both_ids, str(sorted(both_ids)))
check("T1m bound_both 条目 role 全在辅助枚举",
      all(e["role"] in ("aura", "herald", "utility", "trigger") for e in s2m["bound_both"]))
check("T1n support_to_main 三桶与辅助组总数自洽",
      len(s2m.get("bound_both") or []) + len(s2m.get("bound_core_ws") or [])
      + len(s2m.get("bound_support_ws") or [])
      == len([g for g in (st.get("skill_groups") or [])
               if g.get("role") not in ("main_damage", "secondary_damage")]),
      "both=%d core=%d support=%d" % (len(s2m.get("bound_both") or []),
                                  len(s2m.get("bound_core_ws") or []),
                                  len(s2m.get("bound_support_ws") or [])))
import agent_api as api  # noqa: E402
s = api.get_structure_summary(DATA / "build_structure.json")
check("T1o summary 含 weapon_set_role 摘要",
      s["weapon_set_role"].get("ws2", {}).get("role") == "core_damage"
      and s["weapon_set_role"].get("ws1", {}).get("role") == "secondary_damage"
      and s["weapon_set_role"]["ws2"].get("evidence_summary"))
check("T1p summary 含 support_to_main 桶计数",
      s["support_to_main_counts"]["bound_both"] >= 4)

# ---------------------------------------------------------------- T2 Fixture C
print("--- T2 Fixture C 单武器组近战 ---")
d = make_fixture("C")
out = d / "bs.json"
rr = build(d / "data", out)
check("T2a build 成功", rr.returncode == 0, (rr.stdout + rr.stderr)[-200:])
st2 = json.loads(out.read_text(encoding="utf-8"))
w2 = st2["weapon_set_role"]
check("T2b ws1=core_damage（含 main_damage 组 1）",
      w2["ws1"]["role"] == "core_damage"
      and 1 in (w2["ws1"]["evidence"].get("bound_main_damage_group_ids") or []))
check("T2c ws2=support + low + unresolved_reason（面板不可用）",
      w2["ws2"]["role"] == "support" and w2["ws2"]["confidence"] == "low"
      and w2["ws2"].get("unresolved_reason"), str(w2["ws2"])[:150])

# ---------------------------------------------------------------- T3 Fixture A
print("--- T3 Fixture A 纯召唤（珠宝删除后不误判） ---")
d = make_fixture("A")
out = d / "bs.json"
rr = build(d / "data", out)
check("T3a build 成功", rr.returncode == 0, (rr.stdout + rr.stderr)[-200:])
st3 = json.loads(out.read_text(encoding="utf-8"))
wa = st3["weapon_set_role"]
check("T3b ws2=core_damage（珠宝删除不影响武器组角色判定）",
      wa["ws2"]["role"] == "core_damage"
      and 11 in (wa["ws2"]["evidence"].get("bound_main_damage_group_ids") or []))
s2ma = st3["support_to_main"]
check("T3c 三桶条目 role 全在辅助枚举",
      all(e["role"] in ("aura", "herald", "utility", "trigger")
          for b in ("bound_both", "bound_core_ws", "bound_support_ws") for e in s2ma[b]))
g5 = next(g for g in st3["skill_groups"] if g["id"] == 5)
check("T3d 组5 改 Minion 后不进 aura 桶", g5["role"] != "aura"
      and 5 not in set(e["group_id"] for e in s2ma["bound_both"]))

# ---------------------------------------------------------------- T4 组号受控变换
print("--- T4 主输出组 id 11 -> 99（core 判定不依赖硬编码组号） ---")
tmp = copy_artifacts(Path(tempfile.mkdtemp(prefix="wsrole_t4_")) / "data")
po = json.loads((tmp / "pob2_output.json").read_text(encoding="utf-8"))
for g in po["groupFacts"]:
    if g["group"] == 11:
        g["group"] = 99
po["panels"]["ws2"]["mainSocketGroup"] = 99
(tmp / "pob2_output.json").write_text(json.dumps(po, ensure_ascii=False), encoding="utf-8")
_obj = json.loads((tmp / "all_skill_dps.json").read_text(encoding="utf-8"))
# ★ 对象形态下 rows 在 obj["rows"] 里（★ 直接迭代 obj 会迭代出**键名字符串**）
rows = (_obj.get("rows") or []) if isinstance(_obj, dict) else _obj
for r in rows:
    if r.get("group") == 11:
        r["group"] = 99
# ★ 写回时**保住 mode/scannedGroups**（★ 否则结构层读到 unknown -> 拿不到 reason）
if isinstance(_obj, dict):
    _obj["rows"] = rows
    rows = _obj
(tmp / "all_skill_dps.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
out = tmp / "bs.json"
rr = build(tmp, out)
check("T4a build 成功", rr.returncode == 0, (rr.stdout + rr.stderr)[-200:])
st4 = json.loads(out.read_text(encoding="utf-8"))
w4 = st4["weapon_set_role"]
check("T4b ws2=core_damage 且 evidence 组号跟着变 99",
      w4["ws2"]["role"] == "core_damage"
      and w4["ws2"]["evidence"]["bound_main_damage_group_ids"] == [99],
      str(w4["ws2"]["evidence"])[:150])
check("T4c 主输出 socket_group_id=99", st4["main_damage_skill"]["socket_group_id"] == 99)

# ---------------------------------------------------------------- T5 关键词表覆盖
print("--- T5 allocMode 节点名不在关键词表 -> mixed + low ---")
tmp = copy_artifacts(Path(tempfile.mkdtemp(prefix="wsrole_t5_")) / "data")
po = json.loads((tmp / "pob2_output.json").read_text(encoding="utf-8"))
for i, n in enumerate(po["allocModeFacts"]["ws2"]):
    n["dn"] = "Unknown Node %d" % i
    n["name"] = "Unknown Node %d" % i
(tmp / "pob2_output.json").write_text(json.dumps(po, ensure_ascii=False), encoding="utf-8")
out = tmp / "bs.json"
rr = build(tmp, out)
check("T5a build 成功", rr.returncode == 0, (rr.stdout + rr.stderr)[-200:])
st5 = json.loads(out.read_text(encoding="utf-8"))
t5 = st5["weapon_set_role"]["ws2"]["alloc_mode_tendency"]
check("T5b ws2 倾向=mixed + low + unresolved_reason（不猜）",
      t5["tendency"] == "mixed" and t5["confidence"] == "low" and t5.get("unresolved_reason"),
      str(t5)[:150])

# ---------------------------------------------------------------- T6 联动型 fixture
print("--- T6 联动型 fixture（enabler + empower 链路 + 边界 false + 组号变换） ---")
tmp = copy_artifacts(Path(tempfile.mkdtemp(prefix="wsrole_t6_")) / "data")
po = json.loads((tmp / "pob2_output.json").read_text(encoding="utf-8"))
g1 = next(g for g in po["groupFacts"] if g["group"] == 1)
g1["activeSkill"]["skillTypes"] = (g1["activeSkill"].get("skillTypes") or []) + ["EmpowersOtherSkill"]
(tmp / "pob2_output.json").write_text(json.dumps(po, ensure_ascii=False), encoding="utf-8")
out = tmp / "bs.json"
rr = build(tmp, out)
check("T6a build 成功", rr.returncode == 0, (rr.stdout + rr.stderr)[-200:])
st6 = json.loads(out.read_text(encoding="utf-8"))
w6 = st6["weapon_set_role"]
check("T6b ws1=enabler high", w6["ws1"]["role"] == "enabler" and w6["ws1"]["confidence"] == "high")
check("T6c enabler evidence 源组 1 目标组 11",
      w6["ws1"]["evidence"]["enabler_source_groups"][0]["source_group_id"] == 1
      and w6["ws1"]["evidence"]["enabler_target_main_damage_group_ids"] == [11])
check("T6d ws2 仍 core_damage", w6["ws2"]["role"] == "core_damage")
lk6 = st6["cross_weapon_set_links"]
check("T6e links empower 组1(ws1)->组11(ws2) high",
      lk6["count"] == 1 and lk6["links"][0]["mechanism"] == "empower"
      and lk6["links"][0]["source_group_id"] == 1 and lk6["links"][0]["source_weapon_set"] == "ws1"
      and lk6["links"][0]["target_group_id"] == 11 and lk6["links"][0]["target_weapon_set"] == "ws2"
      and lk6["links"][0]["confidence"] == "high", str(lk6)[:200])
bd6 = {e["group_id"]: e for e in st6["pob2_computation_boundaries"]["entries"]}
check("T6f 边界组1=false 含 issue #510 依据",
      bd6[1]["computed"] == "false" and "510" in bd6[1]["reason"], str(bd6.get(1))[:150])
# 组号受控变换叠加：11 -> 99，enabler 目标与 links 目标跟着变
for g in po["groupFacts"]:
    if g["group"] == 11:
        g["group"] = 99
po["panels"]["ws2"]["mainSocketGroup"] = 99
(tmp / "pob2_output.json").write_text(json.dumps(po, ensure_ascii=False), encoding="utf-8")
_obj = json.loads((tmp / "all_skill_dps.json").read_text(encoding="utf-8"))
# ★ 对象形态下 rows 在 obj["rows"] 里（★ 直接迭代 obj 会迭代出**键名字符串**）
rows = (_obj.get("rows") or []) if isinstance(_obj, dict) else _obj
for r in rows:
    if r.get("group") == 11:
        r["group"] = 99
# ★ 写回时**保住 mode/scannedGroups**（★ 否则结构层读到 unknown -> 拿不到 reason）
if isinstance(_obj, dict):
    _obj["rows"] = rows
    rows = _obj
(tmp / "all_skill_dps.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
rr = build(tmp, out)
check("T6g build(99) 成功", rr.returncode == 0, (rr.stdout + rr.stderr)[-200:])
st6b = json.loads(out.read_text(encoding="utf-8"))
check("T6h 组号 99：enabler 目标与 links 目标跟着变（不硬编码）",
      st6b["weapon_set_role"]["ws1"]["evidence"]["enabler_target_main_damage_group_ids"] == [99]
      and st6b["cross_weapon_set_links"]["links"][0]["target_group_id"] == 99,
      str(st6b["cross_weapon_set_links"]["links"])[:200])

# ---------------------------------------------------------------- T7 防御切换型 fixture
print("--- T7 防御切换型 fixture（defensive_pivot） ---")
tmp = copy_artifacts(Path(tempfile.mkdtemp(prefix="wsrole_t7_")) / "data")
po = json.loads((tmp / "pob2_output.json").read_text(encoding="utf-8"))
po["panels"]["ws1"]["main"]["Evasion"] = (po["panels"]["ws1"]["main"].get("Evasion") or 0) + 6000
(tmp / "pob2_output.json").write_text(json.dumps(po, ensure_ascii=False), encoding="utf-8")
out = tmp / "bs.json"
rr = build(tmp, out)
check("T7a build 成功", rr.returncode == 0, (rr.stdout + rr.stderr)[-200:])
st7 = json.loads(out.read_text(encoding="utf-8"))
w7 = st7["weapon_set_role"]
check("T7b ws1=defensive_pivot high",
      w7["ws1"]["role"] == "defensive_pivot" and w7["ws1"]["confidence"] == "high",
      str(w7["ws1"])[:150])
ev7 = w7["ws1"]["evidence"]
check("T7c evidence 两套防御之和/比值/DPS比值",
      ev7.get("defense_sum_ws1") and ev7.get("defense_sum_ws2")
      and ev7["defense_ratio"] >= 1.20 and ev7["dps_ratio_vs_core"] < 0.50, str(ev7)[:200])
check("T7d ws2 仍 core_damage", w7["ws2"]["role"] == "core_damage")

# ---------------------------------------------------------------- T8 双核心型 fixture
print("--- T8 双核心型 fixture（dual_core） ---")
tmp = copy_artifacts(Path(tempfile.mkdtemp(prefix="wsrole_t8_")) / "data")
po = json.loads((tmp / "pob2_output.json").read_text(encoding="utf-8"))
for i, n in enumerate(po["allocModeFacts"]["ws1"]):
    n["dn"] = "Damage Node %d" % i
    n["name"] = "Damage Node %d" % i
(tmp / "pob2_output.json").write_text(json.dumps(po, ensure_ascii=False), encoding="utf-8")
_obj = json.loads((tmp / "all_skill_dps.json").read_text(encoding="utf-8"))
# ★ 对象形态下 rows 在 obj["rows"] 里（★ 直接迭代 obj 会迭代出**键名字符串**）
rows = (_obj.get("rows") or []) if isinstance(_obj, dict) else _obj
for r in rows:
    if r.get("group") == 1 and r.get("weaponSet") == 1:
        r["dps"] = 1158189.0
# ★ 写回时**保住 mode/scannedGroups**（★ 否则结构层读到 unknown -> 拿不到 reason）
if isinstance(_obj, dict):
    _obj["rows"] = rows
    rows = _obj
(tmp / "all_skill_dps.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
out = tmp / "bs.json"
rr = build(tmp, out)
check("T8a build 成功", rr.returncode == 0, (rr.stdout + rr.stderr)[-200:])
st8 = json.loads(out.read_text(encoding="utf-8"))
w8 = st8["weapon_set_role"]
check("T8b 两套都 dual_core high",
      w8["ws1"]["role"] == "dual_core" and w8["ws2"]["role"] == "dual_core"
      and w8["ws1"]["confidence"] == "high" and w8["ws2"]["confidence"] == "high",
      str(w8["ws1"])[:120])
check("T8c evidence 比值 0.8 在 0.5~2.0",
      abs(w8["ws1"]["evidence"]["panel_dps_ratio_ws1_over_ws2"] - 0.8) < 0.01)

# ---------------------------------------------------------------- T9 当前角色边界/links 显式
print("--- T9 当前角色 pob2_computation_boundaries / links 空说明 ---")
bd = st["pob2_computation_boundaries"]
bmap = {e["group_id"]: e for e in bd["entries"]}
check("T9a 组5/12/14/6 computed=true",
      all(bmap[g]["computed"] == "true" for g in (5, 12, 14, 6)))
check("T9b 组10 trigger -> partial", bmap[10]["computed"] == "partial")
check("T9c links 空 + 显式说明无跨组专属联动",
      st["cross_weapon_set_links"]["count"] == 0
      and "无跨组专属联动" in st["cross_weapon_set_links"]["note"])

# ---------------------------------------------------------------- T10 桥接层 includeInFullDPS
print("--- T10 桥接层 includeInFullDPS 暴露 ---")
from pob2_bridge import Bridge
br = Bridge(str(DATA))
gf = br.get_group_facts()
check("T10a get_group_facts 每组含 includeInFullDPS(bool)",
      gf["ok"] and all(isinstance(g.get("includeInFullDPS"), bool) for g in gf["groups"]))
m = br.get_include_in_full_dps()
check("T10b get_include_in_full_dps 返回 19 组 bool 映射",
      m["ok"] and len(m["includeInFullDps"]) == 19
      and all(isinstance(v, bool) for v in m["includeInFullDps"].values()))

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
