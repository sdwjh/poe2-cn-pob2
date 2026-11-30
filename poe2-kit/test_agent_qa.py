#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_agent_qa.py —— Agent 使用验收自动化检查

对 agent_qa_log.md 的 5 问做双重核查：
  A) 工具数据确实含日志引用的字段值（防止回答编造）；
  B) 日志各问段落含必需内容（四元组 / affectedRole+affectedDeltaDps / 声明但未生效 / 不追勿修 / 闸门拒绝）。
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import agent_api as api  # noqa: E402

LOG = (HERE / "agent_qa_log.md").read_text(encoding="utf-8")
PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


def section(q):
    i = LOG.find("## " + q)
    j = LOG.find("\n## ", i + 1)
    return LOG[i:j] if i >= 0 else ""


# ---------- 日志结构 ----------
for q in ("Q1", "Q2", "Q3", "Q4", "Q5"):
    s = section(q)
    check("%s 段落存在且含四要素" % q,
          bool(s) and all(k in s for k in ("工具调用序列", "引用字段", "回答文本", "准确性判定")),
          "缺失" if not s else "缺要素")

# ---------- Q1 主输出 ----------
s = api.get_structure_summary()
q = s["main_output"]["dps_quadruple"]
check("Q1A 工具数据四元组", q == {"group": 11, "weaponSet": 2, "avgHit": 377165.6, "crit": 64.6}, str(q))
check("Q1B 主输出=Twister", s["main_output"]["skill"] == "Twister")
t1 = section("Q1")
check("Q1 回答含组 11 与武器组 2", "组 11" in t1 and ("武器组 2" in t1 or "ws2" in t1))
check("Q1 回答含四元组数值", "377165.6" in t1 and "64.6" in t1)
check("Q1 回答含 DPS 数值", "1447736" in t1.replace(",", ""))

# ---------- Q2 换装备 ----------
c = api.get_improvement_candidates()
recs = [r for roles in c["groups"].values() for rr in roles.values() for r in rr
        if r["id"] == "amulet_beacon" and r["affectedRole"] == "main_damage"]
check("Q2A 工具数据 beacon 主输出记录", len(recs) == 1
      and recs[0]["affectedDeltaDps"] == 1081322.9 and recs[0]["effectKind"] == "dps_change"
      and recs[0]["affectedRole"] == "main_damage", str(recs[:1]))
check("Q2A2 记录含生存字段", recs and recs[0].get("ws1Survival") == 30885.2
      and recs[0].get("ws2Survival") == 30493.2)
# Q2A3/A4：基线生存值从 get_pareto().combos.baseline 直读（契约修订后），并核差值
par = api.get_pareto()
bl = par["combos"].get("baseline") or {}
check("Q2A3 基线 ws1Survival/ws2Survival=32168.4/31776.4",
      bl.get("ws1Survival") == 32168.4 and bl.get("ws2Survival") == 31776.4, str(bl)[:120])
check("Q2A4 变体-基线差值=-1283.2（两套武器组）",
      recs and round(recs[0]["ws1Survival"] - bl.get("ws1Survival", 0), 1) == -1283.2
      and round(recs[0]["ws2Survival"] - bl.get("ws2Survival", 0), 1) == -1283.2,
      "ws1=%s ws2=%s" % (round(recs[0]["ws1Survival"] - bl.get("ws1Survival", 0), 1),
                         round(recs[0]["ws2Survival"] - bl.get("ws2Survival", 0), 1)))
t2 = section("Q2")
check("Q2 回答含 affectedRole 与 affectedDeltaDps", "affectedRole" in t2 and "1081322.9" in t2)
check("Q2 回答含 effectKind", "dps_change" in t2)
check("Q2 回答含生存代价", "1283.2" in t2.replace(",", ""))

# ---------- Q3 珠宝 ----------
sp = [u for u in s["unresolved"] if "Split" in json.dumps(u, ensure_ascii=False)]
check("Q3A 工具数据 unresolved 含 Split Personality", len(sp) == 1
      and sp[0]["confidence"] == "low" and bool(sp[0].get("unresolved_reason"))
      and "alternate_class_start_alloc" in (sp[0].get("declaredOnlyMechanisms") or []), str(sp)[:150])
tree = [r for roles in c["groups"].values() for rr in roles.values() for r in rr if "split" in r["id"]]
check("Q3A2 tree_effect 记录存在且 low", bool(tree)
      and all(r["confidence"] == "low" and r.get("unresolvedReason") for r in tree))
t3 = section("Q3")
check("Q3 回答含 声明但未生效", "声明但未生效" in t3)
check("Q3 回答含 confidence=low 与 unresolved_reason", "low" in t3 and "unresolved_reason" in t3)

# ---------- Q4 偏差 ----------
d = api.explain_deviation("dex")
check("Q4A 工具数据归属 TreeData 0_5", d.get("ok") and "TreeData 0_5" in d.get("attribution", ""), str(d)[:150])
check("Q4A2 结论不追勿修", "不追、勿修" in d.get("conclusion", ""))
t4 = section("Q4")
check("Q4 回答含 不追 或 归属 PoB2", ("不追" in t4) and ("归属 PoB2" in t4 or "TreeData 0_5" in t4))

# ---------- Q5 闸门拒绝 ----------
res = api.analyze_character(None, out_dir=str(HERE / "data" / "gate_red"), reuse=True)
check("Q5A 工具数据 refused:true", not res.get("ok") and res.get("refused") is True, str(res)[:150])
check("Q5A2 拒绝时无 structure", "structure" not in res)
t5 = section("Q5")
check("Q5 回答含 拒绝 或 闸门", ("拒绝" in t5) and ("闸门" in t5))
check("Q5 段落无 BD 结论产出（无 structure/主输出）", "BD 结论" in t5 or "无法分析" in t5)

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
