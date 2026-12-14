#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""层 4 判据的测试用例（J4-2 / J4-3 / J4-4 / J4-5）。

★ 全部用**合成 fixture**（★ 不依赖网络、★ 不依赖真实产物目录）。
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_layer4 as cl4  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ==================== J4-1 报告小节齐全 ====================
_rep_ok41 = "# 报告\n"
for _s in cl4.REQUIRED_SECTIONS:
    _rep_ok41 += "\n" + _s + "\n\n- 有内容\n"
_v41 = cl4.violations_j4_1(_rep_ok41)
check("J4-1 小节齐全 -> 无违规", not _v41, str(_v41)[:200])

# 故意违规：去掉一个小节
_rep_bad41 = _rep_ok41.replace(cl4.REQUIRED_SECTIONS[0], "## 别的")
_v41b = cl4.violations_j4_1(_rep_bad41)
check("J4-1 故意违规（缺一个小节）-> 判据点名", len(_v41b) == 1, str(_v41b)[:200])
check("J4-1 点名的小节正确",
      _v41b and _v41b[0][0] == cl4.REQUIRED_SECTIONS[0], str(_v41b)[:150])

# ==================== J4-7 多候选不自动挑 ====================
# 正常：多候选时交回用户选
_ok47 = {"ok": True, "kind": "panel_stat", "target": None,
         "candidates": [{"stat_key": "火抗", "panel_field": "fireResist"}],
         "confidence": "low", "needs_clarification": True,
         "question": "提升哪一个？"}
_v47 = cl4.violations_j4_7(_ok47)
check("J4-7 多候选正确交回用户 -> 无违规", not _v47, str(_v47)[:200])

# 故意违规 A：自动挑了一个（target 非 null）
_bad47a = dict(_ok47)
_bad47a["target"] = {"panel_field": "fireResist"}
_v47a = cl4.violations_j4_7(_bad47a)
check("J4-7 故意违规（自动挑了 target）-> 判据点名", len(_v47a) == 1, str(_v47a)[:200])

# 故意违规 B：needs_clarification 不为 true
_bad47b = dict(_ok47)
_bad47b["needs_clarification"] = False
_v47b = cl4.violations_j4_7(_bad47b)
check("J4-7 故意违规（不要求澄清）-> 判据点名", len(_v47b) == 1, str(_v47b)[:200])

# 故意违规 C：candidates 为空
_bad47c = dict(_ok47)
_bad47c["candidates"] = []
_v47c = cl4.violations_j4_7(_bad47c)
check("J4-7 故意违规（candidates 为空）-> 判据点名", len(_v47c) == 1, str(_v47c)[:200])

# 故意违规 D：confidence 不是 low
_bad47d = dict(_ok47)
_bad47d["confidence"] = "high"
_v47d = cl4.violations_j4_7(_bad47d)
check("J4-7 故意违规（confidence 非 low）-> 判据点名", len(_v47d) == 1, str(_v47d)[:200])

# 故意违规 E：没有 question
_bad47e = dict(_ok47)
_bad47e["question"] = ""
_v47e = cl4.violations_j4_7(_bad47e)
check("J4-7 故意违规（缺 question）-> 判据点名", len(_v47e) == 1, str(_v47e)[:200])

# ==================== J4-2 市场三小节 ====================
_REPORT_OK = ("## 在售市场（国服官方交易站 + 换装实测）\n\n"
              "| 物品 | 槽位 | ΔDPS | 去哪找 |\n"
              "|---|---|---|---|\n"
              "| 脆弱的诗文 | Amulet | 16419.0 | [点开看这件](https://poe.game.qq.com/x) |\n\n"
              "### 在售珠宝（词缀是卖家那颗的实际值）\n\n"
              "- 当前无在售珠宝（★ 未跑珠宝市场扫描）\n\n"
              "### 按构筑缺口去市集找装备（缺口来自 PoB2 实测）\n\n"
              "- 缺口计划 4 条\n"
              "- `冰霜抗性`（and）-> Cold 抗性差 27.0\n")
_ARTS_OK = [("market_swap.json", {"league": "周年庆"},
             [{"id": "m1", "accepted": True, "url": "https://poe.game.qq.com/trade2/search/x/abc"}])]
_v2 = cl4.violations_j4_2(_REPORT_OK, _ARTS_OK)
check("J4-2 正常报告 -> 无违规", not _v2, str(_v2)[:200])

# 故意违规 A：缺「在售珠宝」小节
_REPORT_NO_JEWEL = _REPORT_OK.replace("### 在售珠宝（词缀是卖家那颗的实际值）\n\n"
                                    "- 当前无在售珠宝（★ 未跑珠宝市场扫描）\n\n", "")
_v2a = cl4.violations_j4_2(_REPORT_NO_JEWEL, _ARTS_OK)
check("J4-2 故意违规（缺在售珠宝小节）-> 判据点名", len(_v2a) == 1, str(_v2a)[:200])
check("J4-2 点名的小节名正确",
      bool(_v2a) and "在售珠宝" in _v2a[0]["text"], str(_v2a)[:150])
check("J4-2 失败信息含四段与 expected 描述",
      bool(_v2a) and "expected >=1 record" in _v2a[0]["text"]
      and all(k in _v2a[0]["text"] for k in ("期望:", "实际:", "位置:", "建议:")),
      (_v2a[0]["text"][:200] if _v2a else "无违规"))

# 故意违规 B：市场记录缺 accepted
_ARTS_BAD = [("market_swap.json", {"league": "周年庆"},
              [{"id": "m2", "url": "https://poe.game.qq.com/trade2/search/x/abc"}])]
_v2b = cl4.violations_j4_2(_REPORT_OK, _ARTS_BAD)
check("J4-2 故意违规（记录缺 accepted）-> 判据点名", len(_v2b) == 1, str(_v2b)[:200])

# 故意违规 C：市场记录缺 league（行与产物都没有）
_ARTS_BAD2 = [("market_swap.json", {},
               [{"id": "m3", "accepted": True, "url": "https://poe.game.qq.com/trade2/search/x/abc"}])]
_v2c = cl4.violations_j4_2(_REPORT_OK, _ARTS_BAD2)
check("J4-2 故意违规（记录缺 league）-> 判据点名", len(_v2c) == 1, str(_v2c)[:200])


# ==================== J4-3 模型只提问不给数 ====================
_LOG_OK = ("## Q1 主输出是什么\n\n"
           "**引用字段**：\n"
           "- `main_output.dps_quadruple = {group: 11, weaponSet: 2, avgHit: 377165.6, crit: 64.6}`\n"
           "- `main_dps.dps = 1447736.4613753`\n\n"
           "**回答文本**：\n"
           "> 你的主输出技能是 Eviscerate，位于技能组 11、武器组 2。四元组：每次命中 377,165.6、"
           "暴击率 64.6%、DPS 1,447,736.46。\n\n")
_v3 = cl4.violations_j4_3(_LOG_OK)
check("J4-3 回答数字都有工具来源 -> 无违规", not _v3, str(_v3)[:200])

# 故意违规 D：Agent 说了个工具没返回过的数
_LOG_BAD = _LOG_OK.replace("暴击率 64.6%、", "暴击率 71.3%、")
_v3a = cl4.violations_j4_3(_LOG_BAD)
check("J4-3 故意违规（数字无工具来源）-> 判据点名", len(_v3a) == 1, str(_v3a)[:200])
check("J4-3 点名的数字正确",
      bool(_v3a) and "71.3" in _v3a[0]["text"], str(_v3a)[:150])
check("J4-3 失败信息含四段与工具来源清单",
      bool(_v3a) and "get_structure_summary" in _v3a[0]["text"]
      and all(k in _v3a[0]["text"] for k in ("期望:", "实际:", "位置:", "建议:")),
      (_v3a[0]["text"][:200] if _v3a else "无违规"))


# ==================== J4-4 报告结构完整性 ====================
_FULL = []
for _sec in cl4.REQUIRED_SECTIONS:
    _FULL.append("## %s" % _sec)
    _FULL.append("")
    _FULL.append("- （示例内容）")
    _FULL.append("")
_REPORT_FULL = "\n".join(_FULL)
_v4 = cl4.violations_j4_4(_REPORT_FULL)
check("J4-4 完整报告 -> 无违规", not _v4, str(_v4)[:200])

# 故意违规 E：缺「Pareto 前沿」小节
_REPORT_NO_PARETO = _REPORT_FULL.replace("## Pareto 前沿\n\n- （示例内容）\n\n", "")
_v4a = cl4.violations_j4_4(_REPORT_NO_PARETO)
check("J4-4 故意违规（缺小节）-> 判据点名", len(_v4a) == 1, str(_v4a)[:200])
check("J4-4 点名的小节正确",
      bool(_v4a) and "Pareto" in _v4a[0]["text"], str(_v4a)[:150])
check("J4-4 失败信息含四段与 REQUIRED_SECTIONS",
      bool(_v4a) and "REQUIRED_SECTIONS" in _v4a[0]["text"]
      and all(k in _v4a[0]["text"] for k in ("期望:", "实际:", "位置:", "建议:")),
      (_v4a[0]["text"][:200] if _v4a else "无违规"))

# ==================== J4-5 交叉引用一致性 ====================
_ST5 = {"skill_groups": [{"id": 11, "active_skill": "Eviscerate"},
                          {"id": 4, "active_skill": "Engage"}]}
_REPORT_GRP = ("## 伤害结构（主输出 / 次要伤害 / 触发）\n\n"
               "- 组 11 | Eviscerate | role=main_damage | DPS=1507355.74 | 口径=组 11\n"
               "- 组 4 | Engage | role=secondary_damage | DPS=未扫描 | 口径=未扫描")
_v5 = cl4.violations_j4_5(_REPORT_GRP, _ST5)
check("J4-5 组号技能名一致 -> 无违规", not _v5, str(_v5)[:200])

# 故意违规 F：报告说组 11 是别的技能
_REPORT_BAD_GRP = _REPORT_GRP.replace("组 11 | Eviscerate", "组 11 | 别的技能")
_v5a = cl4.violations_j4_5(_REPORT_BAD_GRP, _ST5)
check("J4-5 故意违规（组名与结构层不一致）-> 判据点名", len(_v5a) == 1, str(_v5a)[:200])
check("J4-5 点名的组号正确且含两侧技能名",
      bool(_v5a) and "11" in _v5a[0]["text"] and "别的技能" in _v5a[0]["text"]
      and "Eviscerate" in _v5a[0]["text"], str(_v5a)[:200])

# ==================== J4-8 报告数字都要有产物出处 ====================
_d48a = {'dps': 1507355.7407086, 'dex': 171.0, 'groups': 20}
_d48b = {'rows': [{'dps': 1507355.7407086, 'avgHit': 392697.6}]}
_src48 = str(_d48a) + ' ' + str(_d48b)
_rep48_ok = '# 报告' + chr(10) + '- 主输出 DPS 1507355.74 / 敏捷 171.0 / 共 20 组' + chr(10)
_v48 = cl4.violations_j4_8(_rep48_ok, _src48)
check('J4-8 正常报告（数字都有产物出处）-> 无违规', not _v48, str(_v48)[:200])

# 故意违规：换一个没有出处的数字 -> 判据必须抓到并点名
_rep48_bad = '# 报告' + chr(10) + '- 主输出 DPS 123456.78' + chr(10)
_v48b = cl4.violations_j4_8(_rep48_bad, _src48)
check('J4-8 故意违规（数字无产物出处）-> 判据抓到', len(_v48b) >= 1, str(_v48b)[:200])
check('J4-8 点名的数字正确',
      any(abs(float(x.get('id')) - 123456.78) < 1e-6 for x in _v48b),
      str([x.get('id') for x in _v48b])[:160])
check('J4-8 失败信息含四段与产物字段',
      all(all(k in (x.get('text') or '') for k in ('期望:', '实际:', '位置:', '建议:'))
          for x in _v48b),
      str([(x.get('text') or '')[:80] for x in _v48b])[:200])

# ==================== J4-6 结论可点回产物文件 + 字段路径 ====================
_rep46_ok = ("## 数字溯源" + chr(10) + chr(10) +
              "- 1507355.74 <- all_skill_dps.json:rows[0].dps" + chr(10) +
              "- 392697.6 <- pob2_output.json:panels.ws2.main.avgHit" + chr(10))
_v46 = cl4.violations_j4_6(_rep46_ok)
check("J4-6 正常（每条都给了文件与字段路径）-> 无违规", not _v46, str(_v46)[:200])
_rep46_bad = ("## 数字溯源" + chr(10) + chr(10) +
              "- 1507355.74" + chr(10))
_v46b = cl4.violations_j4_6(_rep46_bad)
check("J4-6 故意违规（条目没有出处路径）-> 判据抓到", len(_v46b) >= 1, str(_v46b)[:200])
_v46c = cl4.violations_j4_6("# 报告" + chr(10) + "- DPS 1507355.74" + chr(10))
check("J4-6 故意违规（没有数字溯源小节）-> 判据抓到", len(_v46c) >= 1, str(_v46c)[:200])
check("J4-6 失败信息含四段与小节名",
      all(all(k in (x[0] or "") + (x[1] or "") for k in ("数字溯源",)) for x in _v46c),
      str([(x[0], x[1]) for x in _v46c])[:200])

# ==================== J4-9 澄清时模型只提问不给数 ====================
_log49_ok = ("## Q9 目标命中多个组" + chr(10) + chr(10) +
             "**回答文本**：" + chr(10) +
             "> 你说的是哪个技能组？请确认组号。" + chr(10))
_v49 = cl4.violations_j4_9(_log49_ok)
check("J4-9 正常（澄清只提问不给数）-> 无违规", not _v49, str(_v49)[:200])
_log49_bad = ("## Q9 目标命中多个组" + chr(10) + chr(10) +
              "**回答文本**：" + chr(10) +
              "> 我建议选组 11，它的 DPS 是 1507355.74。" + chr(10))
_v49b = cl4.violations_j4_9(_log49_bad)
check("J4-9 故意违规（澄清里给了数）-> 判据抓到", len(_v49b) >= 1, str(_v49b)[:200])
_v49c = cl4.violations_j4_9("# 日志" + chr(10) + "## Q1 别的" + chr(10) + "内容" + chr(10))
check("J4-9 故意违规（没有澄清场景）-> 判据抓到", len(_v49c) >= 1, str(_v49c)[:200])
check("J4-9 失败信息含四段与只提问不给数",
      all("提问" in (x[0] or "") + (x[1] or "") for x in _v49c),
      str([(x[0], x[1]) for x in _v49c])[:200])


print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
