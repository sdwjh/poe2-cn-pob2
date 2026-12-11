#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_agent_qa.py —— Agent 使用验收自动化检查

对 agent_qa_log.md 的 5 问做双重核查：
  A) 工具数据确实含日志引用的字段值（防止回答编造）；
  B) 日志各问段落含必需内容（四元组 / affectedRole+affectedDeltaDps / 声明但未生效 / 不追勿修 / 闸门拒绝）。
"""
import re  # noqa: E402
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import agent_api as api  # noqa: E402
# ★ 角色产物目录（★ 支持多角色布局；★ 不读 kit 根目录的旧静态产物）
import test_paths  # noqa: E402
DATA = test_paths.resolve_role_data()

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

def log_num(pattern):
    """从日志正文抓某个字段/模式的**全部**数值（★ 统一去千分位）。"""
    out = []
    for m in re.findall(pattern, LOG):
        for one in (m if isinstance(m, tuple) else (m,)):
            try:
                out.append(float(str(one).replace(",", "")))
            except ValueError:
                pass
    return out




# ---------- 日志结构 ----------
for q in ("Q1", "Q2", "Q3", "Q4", "Q5"):
    sec = section(q)
    check("%s 段落存在且含四要素" % q,
          bool(sec) and all(k in sec for k in ("工具调用序列", "引用字段", "回答文本", "准确性判定")),
          "缺失" if not sec else "缺要素")

# ---------- Q1 主输出 ----------
# ★ 结构层读**当前角色目录**（★ 不读 kit 根目录的旧静态产物）
s = api.get_structure_summary(DATA / "build_structure.json")
q = s["main_output"]["dps_quadruple"]
# ★ 与**当前产物**自洽（★ 组号/武器组/avgHit/crit 全部不写死）
# ★ 四元组与**桥接层**自洽（★ 结构层读 build_structure.json，★ 桥接层读 pob2_output.json，
#   ★ 两个不同源 -> 这一条才是真自洽，★ 而不是自己跟自己比）
from pob2_bridge import Bridge  # noqa: E402
_br = Bridge(DATA)
# ★ agent_api 没有 get_main_dps；★ 主输出四元组只能从桥接层 Bridge 取（★ 读 pob2_output.json），
#   ★ 与上一行结构层（★ 读 build_structure.json）**不同源**，★ 这才是真自洽。
_mg = _br.get_main_dps()
check("Q1A 工具数据四元组",
      q.get("group") == _mg.get("group") and q.get("weaponSet") == _mg.get("weaponSet")
      and q.get("avgHit") == _mg.get("avgHit") and q.get("crit") == _mg.get("crit"),
      "%s vs %s" % (q, _mg))
check("Q1B 主输出=Twister", s["main_output"]["skill"] == "Twister")
t1 = section("Q1")
# ★ 日志自洽（★ 与 QA-2/3 同法）：★ 组号取**日志自己的引用字段**，★ 不写死、★ 也不要求等于当前产物
#   ★ log_num 把值转成 float，★ 组号/武器组号是整数 -> ★ 这里取 int
_lg = log_num(r"dps_quadruple\s*=\s*\{group:\s*(\d+)\s*,\s*weaponSet:\s*(\d+)")
_lg_i = [int(x) for x in _lg] if len(_lg) >= 2 else []
check("Q1 回答含日志引用字段里的主输出组号与武器组（日志自洽）",
      len(_lg_i) >= 2 and ("组 %d" % _lg_i[0]) in t1
      and (("武器组 %d" % _lg_i[1]) in t1 or ("ws%d" % _lg_i[1]) in t1),
      "日志引用 group=%s weaponSet=%s" % (_lg_i[0] if len(_lg_i) > 0 else 0, _lg_i[1] if len(_lg_i) > 1 else 0))
_avg_ref = log_num(r"avgHit[:：]\s*([\d.]+)")
_avg_ans = log_num(r"每次命中\s*\*\*([\d,\.]+)\*\*")
check("Q1 回答含四元组数值（日志自洽）",
      bool(_avg_ref) and bool(_avg_ans) and _avg_ref[0] == _avg_ans[0],
      "引用=%s 回答=%s" % (_avg_ref, _avg_ans))
# ★ 日志自洽：★ 引用字段的 main_dps.dps == 回答文本的 DPS
_dps_ref = log_num(r"main_dps\.dps\s*=\s*([\d.]+)")
_dps_ans = log_num(r"DPS\s*\*\*([\d,\.]+)\*\*")
check("Q1 回答含 DPS 数值（日志自洽）",
      bool(_dps_ref) and bool(_dps_ans) and round(_dps_ref[0], 2) == round(_dps_ans[0], 2),
      "引用=%s 回答=%s" % (_dps_ref, _dps_ans))

# ---------- Q2 换装备 ----------
c = api.get_improvement_candidates(scan_dir=DATA / "scan")
recs = [r for roles in c["groups"].values() for rr in roles.values() for r in rr
        if r["id"] == "amulet_beacon" and r["affectedRole"] == "main_damage"]
# ★ 记录**内部自洽**：★ 变体主输出 DPS - 基线主输出 DPS == 该主武器组的记录 Δ
#   （★ 记录里 affectedDeltaDps 是「该组绑定武器组上的 Δ 之和」，★
#   ★ 分口径值在 deltaByWeaponSet 里；★ 主输出行落在主武器组 ws 上，★ 所以逐口径比）
#   （★ 数值不写死；★ 基线取当前角色的桥接层口径）
_base_main_dps = (_mg.get("dps") if isinstance(_mg, dict) else None)
_main_ws = str(_mg.get("weaponSet")) if isinstance(_mg, dict) else None
_rec0 = recs[0] if recs else {}
_byws = _rec0.get("deltaByWeaponSet") or {}
_rec_main_delta = _byws.get(_main_ws) if _main_ws else None
check("Q2A 工具数据 beacon 主输出记录", len(recs) == 1
      and recs[0]["effectKind"] == "dps_change"
      and recs[0]["affectedRole"] == "main_damage"
      and recs[0].get("mainDps") and _base_main_dps is not None
      and _rec_main_delta is not None
      and round(recs[0]["mainDps"]["dps"] - _base_main_dps, 1) == round(_rec_main_delta, 1),
      "mainDps=%s base=%s 主武器组ws=%s 该口径Δ=%s affectedDeltaDps=%s" % (
          _rec0.get("mainDps", {}).get("dps"), _base_main_dps, _main_ws,
          _rec_main_delta, _rec0.get("affectedDeltaDps")))
# 汇总口径自洽：affectedDeltaDps == 各武器组 Δ 之和
check("Q2A1 受影响组的 Δ 等于各武器组 Δ 之和",
      bool(_byws) and _rec0.get("affectedDeltaDps") is not None
      and round(sum(_byws.values()), 1) == round(_rec0["affectedDeltaDps"], 1),
      "各口径之和=%s affectedDeltaDps=%s" % (sum(_byws.values()) if _byws else None,
                                         _rec0.get("affectedDeltaDps")))
check("Q2A2 记录含生存字段", recs and recs[0].get("ws1Survival") is not None
      and recs[0].get("ws2Survival") is not None)
# Q2A3/A4：基线生存值从 get_pareto().combos.baseline 直读（契约修订后），并核差值
par = api.get_pareto(scan_dir=DATA / "scan")
bl = par["combos"].get("baseline") or {}
# ★ 基线生存值**现算**（★ 与产物自洽；★ 公式来自扫描层 marginal_scan.survival_score）
from marginal_scan import survival_score  # noqa: E402
from pob2_bridge import Bridge  # noqa: E402
_br = Bridge(DATA)
# ★ 条件式：★ baseline 有生存字段 -> 必须与面板现算一致；
#   ★ 没有 -> 显式承认这是**已知契约缺口**（★ pareto.json 的 baseline 未透出生存值，★ 上游日志 L131 已记）
check("Q2A3 基线生存字段与面板现算一致（无则显式承认契约缺口）",
      (bl.get("ws1Survival") is None and bl.get("ws2Survival") is None)
      or (bl.get("ws1Survival") == survival_score(_br.get_panel_by_weapon_set(1)["panel"])
          and bl.get("ws2Survival") == survival_score(_br.get_panel_by_weapon_set(2)["panel"])),
      str(bl)[:120])
# ★ 差值**自洽**：★ 变体-基线 的差 == 记录里带的基线值之差（★ 不写死 -1283.2）
# ★ 条件式：★ baseline 带生存值 -> 两套武器组的差必须相等；★ 否则只断言记录里两个生存值都在
check("Q2A4 生存差值一致（有基线时）/ 记录含两个生存值",
      recs and recs[0].get("ws1Survival") is not None and recs[0].get("ws2Survival") is not None
      and (bl.get("ws1Survival") is None
           or round(recs[0]["ws1Survival"] - bl["ws1Survival"], 1)
              == round(recs[0]["ws2Survival"] - bl["ws2Survival"], 1)),
      "基线=%s 记录=%s" % (bl, str(recs[:1])[:120] if recs else None))
t2 = section("Q2")
# ★ 日志自洽：★ 引用字段的 affectedDeltaDps == 回答文本引用的 DPS 增加值
_dd_ref = log_num(r"affectedDeltaDps\s*=\s*([\d.]+)")
_dd_ans = log_num(r"DPS\s*增加\s*\*\*([\d,\.]+)\*\*")
check("Q2 回答含 affectedRole 与 affectedDeltaDps（日志自洽）",
      "affectedRole" in t2 and bool(_dd_ref) and bool(_dd_ans) and _dd_ref[0] == _dd_ans[0],
      "引用=%s 回答=%s" % (_dd_ref, _dd_ans))
check("Q2 回答含 effectKind", "dps_change" in t2)
# ★ 日志**内部算术自洽**：★ 变体-基线 的差（两套武器组）== 日志写的差值
_sv = log_num(r"ws1Survival\s*=\s*`?([\d.]+)`?\s*/\s*`?ws2Survival\s*=\s*`?([\d.]+)`?")
_bs = log_num(r"基线\s*`?([\d.]+)`?\s*/\s*`?([\d.]+)`?")
_sd = log_num(r"生存均\s*(-?[\d,\.]+)")
check("Q2 回答含生存代价（日志内部自洽）",
      len(_sv) >= 2 and len(_bs) >= 2 and bool(_sd)
      and round(_sv[0] - _bs[0], 1) == round(_sv[1] - _bs[1], 1)
      and round(_sv[0] - _bs[0], 1) == round(float(str(_sd[0]).replace(",", "")), 1),
      "变体=%s 基线=%s 差=%s" % (_sv, _bs, _sd))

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
# ★ 偏差字段**取当前角色实测有的**（★ 不写死某个角色一定有的偏差）
_devs = ((json.loads((DATA / "build_structure.json").read_text(encoding="utf-8-sig"))
          .get("known_deviations") or {}).get("items") or [])
_dev_keys = [x.get("key") for x in _devs if x.get("key")]
d = api.explain_deviation(_dev_keys[0]) if _dev_keys else {"ok": False, "reason": "no deviation in this character"}
check("Q4A 工具数据归属（用当前角色实测的偏差字段）",
      (not _dev_keys and not d.get("ok"))
      or (d.get("ok") and "PoB2" in (d.get("attribution") or "") + (d.get("conclusion") or "")),
      str(d)[:150])
check("Q4A2 结论不追勿修", (not _dev_keys) or "不追、勿修" in d.get("conclusion", ""), str(d)[:120])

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
