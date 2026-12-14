#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""resolve_goal 的**反向对照测试**：★ 输入不存在的名字 -> 必须澄清，绝不默默命中。

★ 目的（★ 12 号版本更新后要能自动回归）：
  ★ 新版词典一改，★ 新增/改名的技能名可能触发新的「兜底抢走语义」路径；
  ★ 这个文件把「不猜原则」钉成断言，★ 12 号后跑一遍就知道有没有新漏洞。

★ ★ 核心断言（★ 两条都要）：
  (1) needs_clarification=true 或 ok=false（★ 必须让用户澄清）；
  (2) **没有默默命中**：target 为 None 或 confidence 不为 high
      （★ 只断言 (1) 会漏掉「ok=True + confidence=high + target=某个技能组」这种最坏情况）。

★ 不 mock、不构造假输入：★ 全部是真实 resolve_goal 调用，★ 测的是实际行为。
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_paths  # noqa: E402
os.environ["POE2_DATA_DIR"] = str(test_paths.resolve_role_data())
import agent_api as api  # noqa: E402
import json  # noqa: E402

# 技能名从**当前角色的结构层**派生（不写死组号与技能名，换连接也成立）
_ROLE = test_paths.resolve_role_data()
_ST = json.loads((_ROLE / "build_structure.json").read_text(encoding="utf-8"))
_MAIN_SKILL = (_ST.get("main_damage_skill") or {}).get("skill_name")

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


def must_clarify(tag, goal):
    """★ 必须澄清，★ 且**没有默默命中**。"""
    r = api.resolve_goal(goal)
    _t = r.get("target")
    _quiet = (r.get("ok") is True and (r.get("confidence") == "high")
              and isinstance(_t, dict) and _t.get("socket_group_id") is not None)
    check("%s：必须澄清（ok=false 或 needs_clarification）" % tag,
          (r.get("ok") is False) or bool(r.get("needs_clarification")),
          "ok=%s conf=%s clar=%s kind=%s" % (r.get("ok"), r.get("confidence"),
          r.get("needs_clarification"), r.get("kind")))
    check("%s：没有默默命中（target 为 None 或 confidence 不为 high）" % tag,
          (not _quiet),
          "★ 默默命中了 %s（confidence=%s）" % (_t, r.get("confidence")))
    return r


print("--- A 技能名不存在（英文）---")
must_clarify("A1 英文不存在", "提升 Zzzznotaskill 伤害")
must_clarify("A2 英文不存在（像真名）", "提升 %sX 伤害" % _MAIN_SKILL)

print("--- B 技能名不存在（中文）---")
must_clarify("B1 中文不存在", "提升 不存在的技能伤害")

print("--- C 词边界不符（已修的三个，★ 回归用例）---")
must_clarify("C1 %sX" % _MAIN_SKILL, "提升 %sX 伤害" % _MAIN_SKILL)
must_clarify("C2 sparkling", "提升 sparkling 伤害")
must_clarify("C3 GrenadeX", "提升 GrenadeX 伤害")

print("--- D 面板关键词：多候选 -> 澄清（回归用例）---")
_r = api.resolve_goal("让角色更硬")
check("D1 让角色更硬 -> 澄清并列候选",
      bool(_r.get("needs_clarification")) and len(_r.get("candidates") or []) >= 1
      and (_r.get("target") is None),
      "ok=%s clar=%s cand=%s" % (_r.get("ok"), _r.get("needs_clarification"),
      len(_r.get("candidates") or [])))

print("--- E 面板关键词：不存在 -> 不得兜底到某个面板字段 ---")
must_clarify("E1 不存在的面板属性", "提升幸运值")
must_clarify("E2 不存在的面板属性2", "提升敏捷之外的属性")

print("--- F 跨武器组联动：措辞不完整 -> 不得判 unsupported_by_pob2 ---")
_r = api.resolve_goal("提升 ws1 的技能")
check("F1 只说 ws1 -> 不是 unsupported_by_pob2",
      _r.get("kind") != "unsupported_by_pob2",
      "kind=%s" % _r.get("kind"))
check("F2 只说 ws1 -> 没有默默命中",
      not (_r.get("ok") is True and _r.get("confidence") == "high"
           and isinstance(_r.get("target"), dict)
           and _r.get("target").get("socket_group_id") is not None),
      "★ 默默命中 %s" % (_r.get("target"),))

print("--- G 空输入 / 纯符号 ---")
must_clarify("G1 空输入", "")
must_clarify("G2 纯符号", "???")

print("--- H 正常输入不受影响（★ 防过度拦截）---")
_r = api.resolve_goal("提升 %s 伤害" % _MAIN_SKILL)
check("H1 正常技能名仍精确命中",
      _r.get("ok") and _r.get("confidence") == "high"
      and _r.get("target", {}).get("socket_group_id") is not None,
      str(_r)[:120])
_r = api.resolve_goal("提升伤害")
check("H2 通用伤害目标仍落到主输出",
      _r.get("ok") and _r.get("target", {}).get("socket_group_id") is not None,
      str(_r)[:120])

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
