#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""agent_api / run_e2e 测试（端到端入口）

覆盖（用户验收）：
  T1 analyze_character 正常路径（完整链：run_build -> scan_all_dps -> verify_all -> 桥接 -> 结构层）
  T2 闸门拒绝路径（verify_all 置红 -> refused，不产出结构）
  T3 get_structure_summary 与 build_structure.json 一致
  T4 get_pareto 的 contributions 带归因
  T5 explain_deviation 不接受修正参数（传了报错）
  T6 静态核查：agent_api.py 不直接 open 管线产物（无 pob2_output.json / all_skill_dps.json 字面）
  T7 run_e2e 当前测试角色：报告与现有产物逐项一致（四元组 / role 分布 / Pareto 归因）
  T8 run_e2e Fixture A（纯召唤）：端到端跑通、archetype=minion、缺扫描产物降级"未扫描"
  T9 run_e2e 闸门红：非 0 退出且不产出报告
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
# --offline 开关（或环境变量 POE2_TESTS_OFFLINE=1）：跳过 T10 --share 网络 smoke
OFFLINE = "--offline" in sys.argv or (os.environ.get("POE2_TESTS_OFFLINE") or "") == "1"
sys.path.insert(0, str(HERE))
import agent_api as api  # noqa: E402

# ★ 角色产物目录（★ 支持多角色布局）
import test_paths
DATA = test_paths.resolve_role_data()
PY = sys.executable
PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ---------- T1 analyze_character 正常路径（完整链） ----------
print("--- T1 analyze_character 正常路径（完整链，约 40s）---")
with tempfile.TemporaryDirectory() as tmp:
    res = api.analyze_character(str(DATA / "char_data.json"), out_dir=str(Path(tmp) / "out"))
    check("T1 完整链 ok", res.get("ok"), str(res.get("reason"))[:200])
    if res.get("ok"):
        st = res["structure"]
        md = res["main_dps"]
        m = st["main_damage_skill"]
        check("T1b 主输出与桥接层一致",
              m["socket_group_id"] == md["group"] and m["weapon_set"] == md["weaponSet"]
              and m["dps_quadruple"]["avgHit"] == md["avgHit"] and m["dps_quadruple"]["crit"] == md["crit"],
              "%s vs %s" % (m["dps_quadruple"], md))
        check("T1c 返回含 structure/gates/main_dps/panels/deviations",
              all(k in res for k in ("structure", "gates", "main_dps", "panels", "deviations"))
              and res["panels"].get("ws1") and res["panels"].get("ws2"))
        check("T1d 闸门全绿", res["gates"].get("ok") and res["gates"].get("allPass") is not False)

# ---------- T2 闸门拒绝路径 ----------
print("--- T2 闸门拒绝路径 ---")
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp) / "red"
    d.mkdir()
    for f in ("pob2_output.json", "all_skill_dps.json", "verify_all.json", "char_data_alignment.json"):
        (d / f).write_bytes((DATA / f).read_bytes())
    v = json.loads((d / "verify_all.json").read_text(encoding="utf-8-sig"))
    v["allPass"] = False
    for g in v.get("gates") or []:
        g["pass"] = False
    (d / "verify_all.json").write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
    res = api.analyze_character(None, out_dir=str(d), reuse=True)
    check("T2 闸门红 -> refused", not res.get("ok") and res.get("refused"), str(res)[:150])
    check("T2b 拒绝时不产出结构", "structure" not in res)

# ---------- T3 get_structure_summary 与 build_structure.json 一致 ----------
print("--- T3 get_structure_summary 一致性 ---")
st = json.loads((HERE / "build_structure.json").read_text(encoding="utf-8"))
s = api.get_structure_summary()
roles = {}
for g in st["skill_groups"]:
    roles[g["role"]] = roles.get(g["role"], 0) + 1
check("T3 role 分布一致", s["role_distribution"] == roles, "%s vs %s" % (s["role_distribution"], roles))
check("T3b 主输出一致",
      s["main_output"]["group"] == st["main_damage_skill"]["socket_group_id"]
      and s["main_output"]["weapon_set"] == st["main_damage_skill"]["weapon_set"]
      and s["main_output"]["dps_quadruple"] == st["main_damage_skill"]["dps_quadruple"])
check("T3f main_output.dps 与结构层一致",
      s["main_output"]["dps"] == st["main_damage_skill"]["dps"],
      "%s vs %s" % (s["main_output"]["dps"], st["main_damage_skill"]["dps"]))
check("T3c archetype 一致", s["archetype"] == st["build_archetype"]["primary_tag"])
check("T3d 机制依赖一致", s["mechanic_dependencies"] == [d["type"] for d in st["mechanic_dependencies"]])
check("T3e unresolved 一致", s["unresolved"] == st["unresolved"])

# ---------- T4 get_pareto contributions 带归因 ----------
print("--- T4 get_pareto 归因 ---")
par = api.get_pareto()
check("T4 scanned", par.get("ok") and par.get("scanned"))
from marginal_scan import survival_score  # noqa: E402  扫描层已有公式
from pob2_bridge import Bridge  # noqa: E402
_br = Bridge(DATA)
_bl = par["combos"].get("baseline") or {}
check("T4e baseline 含 ws1Survival/ws2Survival",
      _bl.get("ws1Survival") == survival_score(_br.get_panel_by_weapon_set(1)["panel"])
      and _bl.get("ws2Survival") == survival_score(_br.get_panel_by_weapon_set(2)["panel"]),
      str(_bl)[:120])
cd = par["combos"].get("combo_dps") or {}
contribs = cd.get("contributions") or []
check("T4b combo_dps contributions 非空", bool(contribs), str(cd.keys()))
check("T4c 每项带归因字段", all(
    k in it for it in contribs for k in ("affectedRole", "affectedGroupId", "effectKind")),
    str(contribs[:1]))
check("T4d 主输出贡献可拆解", any(it["affectedRole"] == "main_damage" and it["affectedGroupId"] == 11
                                  for it in contribs))

# ---------- T5 explain_deviation ----------
print("--- T5 explain_deviation ---")
d1 = api.explain_deviation("life")
check("T5 life 说明返回", d1.get("ok") and "不追、勿修" in d1.get("conclusion", ""), str(d1)[:150])
try:
    api.explain_deviation("life", fix_value=1944)
    check("T5b 修正参数报错", False, "未抛异常")
except ValueError as e:
    check("T5b 修正参数报错", "不接受修正参数" in str(e), str(e)[:100])
d2 = api.explain_deviation("not_a_key")
check("T5c 非已知偏差拒绝", not d2.get("ok"))

# ---------- T6 静态核查：不直接 open 管线产物 ----------
print("--- T6 静态核查 ---")
src = (HERE / "agent_api.py").read_text(encoding="utf-8")
check("T6 agent_api 无 pob2_output.json 字面", "pob2_output.json" not in src)
check("T6b agent_api 无 all_skill_dps.json 字面", "all_skill_dps.json" not in src)

# ---------- T7 run_e2e 当前测试角色逐项一致 ----------
print("--- T7 run_e2e 当前测试角色 ---")
with tempfile.TemporaryDirectory() as tmp:
    rp = Path(tmp) / "bd_report.md"
    rr = subprocess.run([PY, str(HERE / "run_e2e.py"), "--data-dir", str(DATA), "--out", str(rp)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    check("T7 run_e2e 退出码 0", rr.returncode == 0, (rr.stdout or "")[-200:])
    txt = rp.read_text(encoding="utf-8") if rp.exists() else ""
    q = st["main_damage_skill"]["dps_quadruple"]
    check("T7b 四元组与 get_main_dps 一致",
          ("组 %s / 武器组 %s / 每次命中 %s / 暴击 %s%%" % (q["group"], q["weaponSet"], q["avgHit"], q["crit"])) in txt,
          txt[:200])
    check("T7c DPS 值一致", str(st["main_damage_skill"]["dps"]) in txt)
    ok_roles = all(("- %s: %d" % (r, n)) in txt for r, n in roles.items())
    check("T7d role 分布与 build_structure 一致", ok_roles)
    pj = json.loads((DATA / "scan" / "pareto.json").read_text(encoding="utf-8"))
    ok_par = all(("%s | affectedRole=%s" % (it["id"], it["affectedRole"])) in txt
                 for it in (pj.get("combo_dps") or {}).get("contributions") or [])
    check("T7e Pareto 归因与 pareto.json 一致", ok_par)

# ---------- T8 run_e2e Fixture A（纯召唤） ----------
print("--- T8 run_e2e Fixture A ---")
with tempfile.TemporaryDirectory() as tmp:
    fx = subprocess.run([PY, str(HERE / "test_structure_fixtures.py"),
                         "--fixture-dir", tmp, "--tag", "A"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    fdir = fx.stdout.strip()
    check("T8 fixture A 目录构建", fx.returncode == 0 and Path(fdir).is_dir(), (fx.stderr or "")[-200:])
    rp = Path(tmp) / "bd_report.md"
    rr = subprocess.run([PY, str(HERE / "run_e2e.py"), "--data-dir", fdir, "--out", str(rp)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    check("T8b Fixture A 端到端退出码 0", rr.returncode == 0, (rr.stdout or "")[-200:])
    txt = rp.read_text(encoding="utf-8") if rp.exists() else ""
    check("T8c archetype=minion", "primary_tag: minion" in txt, txt[:200])
    check("T8d 主输出=组 11", "组 11 / 武器组 2" in txt)
    check("T8e 组 5 不再是 aura（role 分布无 aura）", "- aura:" not in txt)
    check("T8f 缺扫描产物降级标注", "未扫描" in txt)

# ---------- T9 run_e2e 闸门红 ----------
print("--- T9 run_e2e 闸门红 ---")
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp) / "red"
    d.mkdir()
    for f in ("pob2_output.json", "all_skill_dps.json", "verify_all.json", "char_data_alignment.json"):
        (d / f).write_bytes((DATA / f).read_bytes())
    v = json.loads((d / "verify_all.json").read_text(encoding="utf-8-sig"))
    v["allPass"] = False
    for g in v.get("gates") or []:
        g["pass"] = False
    (d / "verify_all.json").write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
    rp = d / "bd_report.md"
    rr = subprocess.run([PY, str(HERE / "run_e2e.py"), "--data-dir", str(d), "--out", str(rp)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    check("T9 闸门红非 0 退出", rr.returncode != 0, "rc=%s" % rr.returncode)
    check("T9b 打印拒绝原因", "拒绝" in (rr.stdout or ""), (rr.stdout or "")[-150:])
    check("T9c 不产出报告", not rp.exists())

# ---------- T10 --share 入口 smoke（网络 + 转换器 + 完整链） ----------
print("--- T10 --share 入口 smoke ---")
if OFFLINE:
    print("SKIP T10 --share 网络测试未跑（--offline；T10/T10b/T10c 共 3 项断言）")
else:
    SHARE = "j60oEd09HJ9iuRODQnts8Ox8pp0Z4_-SsR6aw12rgJzl6n2Oo-DpzHr22kXZkh8J"  # 当前测试角色 share_code
    with tempfile.TemporaryDirectory() as tmp:
        # pipeline_formal 会覆写 data/ 下转换产物，备份后运行、finally 还原
        backups = {}
        for f in ("char_data.json", "char_data_alignment.json", "all_skill_dps.json", "pipeline_formal.json"):
            p = DATA / f
            if p.exists():
                backups[f] = p.read_bytes()
        try:
            rr = subprocess.run([PY, str(HERE / "run_e2e.py"), "--share", SHARE,
                                 "--out", str(Path(tmp) / "bd_report.md")],
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=420)
            out = (rr.stdout or "") + (rr.stderr or "")
            check("T10 --share 调用 pipeline_formal（步骤 1 出现）",
                  "步骤 1" in out or "转换器失败" in out, out[-150:])
            check("T10b 退出码 0（完整链）或 2（转换器失败优雅退出）",
                  rr.returncode in (0, 2), "rc=%s" % rr.returncode)
            if rr.returncode == 0:
                check("T10c 完整链产出报告", (Path(tmp) / "bd_report.md").exists())
        except subprocess.TimeoutExpired:
            check("T10 --share 超时", False, "420s")
        finally:
            for f, b in backups.items():
                (DATA / f).write_bytes(b)

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
