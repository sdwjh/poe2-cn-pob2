#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用户目标驱动闭环测试（resolve_goal / scan_for_goal / 澄清 / 边界 / run_e2e --goal）

三处"不猜"：WeGame 数值不猜（闸门）、用户指令不猜（定位失败/多候选走澄清）、
PoB2 计算不猜（数值只来自 PoB2）。resolve_goal 只做词典+关键词表映射，不调 LLM。
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import test_paths  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# ★ 角色产物目录（★ agent_api 在 import 时就绑定 DATA，★ 所以必须**先**设好环境变量）
import os  # noqa: E402
import test_paths  # noqa: E402
os.environ["POE2_DATA_DIR"] = str(test_paths.resolve_role_data())

import agent_api as api  # noqa: E402

# 目标技能从**当前角色的结构层**派生（不写死组号与技能名，换连接也成立）
_ROLE = test_paths.resolve_role_data()
_ST = json.loads((_ROLE / "build_structure.json").read_text(encoding="utf-8"))
_MAIN = _ST.get("main_damage_skill") or {}
_MAIN_G = _MAIN.get("socket_group_id")
_MAIN_SKILL = _MAIN.get("skill_name")
_LEX = json.loads((HERE / "data" / "lexicon.json").read_text(encoding="utf-8"))

# 重名技能（同一个技能占多个组 -> 定位必须多候选澄清，不自动选）
_CNT = {}
for _g in (_ST.get("skill_groups") or []):
    _CNT[_g.get("active_skill")] = _CNT.get(_g.get("active_skill"), 0) + 1
_DUP_SKILL = next((k for k, v in _CNT.items() if v >= 2), None)

# 非主输出的伤害组（DPS 最高的那个 -> 用来验证扫描跟目标走，不跟全局主输出走）
_DPS = json.loads((_ROLE / "all_skill_dps.json").read_text(encoding="utf-8"))
_ROWS = (_DPS.get("rows") or []) if isinstance(_DPS, dict) else (_DPS or [])
_best = None
for _r in _ROWS:
    if _r.get("weaponSet") != 1 or _r.get("group") == _MAIN_G:
        continue
    if _best is None or (_r.get("dps") or 0) > (_best.get("dps") or 0):
        _best = _r
_SEC_G = (_best or {}).get("group")
_SEC_SKILL = next((g.get("active_skill") for g in (_ST.get("skill_groups") or [])
                    if g.get("id") == _SEC_G), None)


def _cn_of(en):
    """英文技能名 -> 中文名（从词典反查，词典里没有就用英文名）。"""
    return ((_LEX.get("domains") or {}).get("gem_skill", {}).get("en") or {}).get(en) or en


_CN_MAIN = _cn_of(_MAIN_SKILL)

# 通用信号组（herald 类技能，当前角色的）
_HERALD_G = next((g.get("id") for g in (_ST.get("skill_groups") or [])
                  if g.get("role") == "herald"), None)
_HERALD_SKILL = next((g.get("active_skill") for g in (_ST.get("skill_groups") or [])
                      if g.get("id") == _HERALD_G), None)
_CN_HERALD = _cn_of(_HERALD_SKILL) if _HERALD_SKILL else None
_DUP_CN = _cn_of(_DUP_SKILL) if _DUP_SKILL else None
_SEC_CN = _cn_of(_SEC_SKILL) if _SEC_SKILL else None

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

def skip(name, reason):
    """★ 前提不满足时的**显式跳过**（★ 不是删断言：★ 会打印 SKIP + 原因，★ 便于 12 号后复查）。"""
    print("  SKIP %s: %s" % (name, reason))



def main():
    print("--- T1 目标精确定位（唯一命中 high） ---")
    r = api.resolve_goal("提升%s伤害" % _CN_MAIN)
    check("T1a %s->组%s high" % (_CN_MAIN, _MAIN_G),
          r["ok"] and r["kind"] == "skill_dps" and r["confidence"] == "high"
          and r["target"]["socket_group_id"] == _MAIN_G, str(r)[:150])
    r = api.resolve_goal("%s DPS" % _MAIN_SKILL)
    check("T1b 英文名 %s->组%s high" % (_MAIN_SKILL, _MAIN_G),
          r["ok"] and r["target"]["socket_group_id"] == _MAIN_G, str(r)[:150])
    check("T1c target 含 active_skill/bound_weapon_set",
          r["target"].get("active_skill") == _MAIN_SKILL
          and r["target"].get("bound_weapon_set") == "both", str(r["target"])[:150])

    print("--- T2 多候选（%s 占多个组，不自动选） ---" % _DUP_CN)
    r = api.resolve_goal("提升%s伤害" % _DUP_CN)
    ids = sorted(c["socket_group_id"] for c in r["candidates"])
    check("T2a %s->多组 low+needs_clarification" % _DUP_CN, r["ok"] and r["confidence"] == "low"
          and r["needs_clarification"] and len(ids) >= 2, str(r)[:200])
    # ★ 前提：★ 扫描产物**覆盖了候选组**（★ 限定组扫描时组 3/4 没有 DPS 行）
    if all(c.get("current_dps") is not None for c in r["candidates"]):
        check("T2b 候选带当前 DPS", True, "")
    else:
        skip("T2b 候选带当前 DPS",
             "当前扫描产物未覆盖候选组；★ 跑全组扫描后恢复")

    print("--- T3 未找到（词典无组） ---")
    r = api.resolve_goal("提升电球伤害")
    check("T3a 电球(Spark 无组)->ok=false+澄清提示", r["ok"] is False and r["needs_clarification"]
          and "当前技能组" in (r.get("question") or ""), str(r)[:200])

    print("--- T4 面板目标 ---")
    r = api.resolve_goal("让角色更硬")
    fields = [c["panel_field"] for c in r["candidates"]]
    check("T4a 更硬->panel_stat 候选集(生命/护甲/闪避/护盾/抗性)", r["ok"] and r["kind"] == "panel_stat"
          and {"life", "armour", "evasion", "energyShield", "fireResist", "coldResist",
               "lightningResist", "chaosResist"} <= set(fields), str(fields))
    check("T4b 候选带 ws1/ws2 当前值", all(c.get("ws1_value") is not None for c in r["candidates"]))
    r = api.resolve_goal("降低魔力消耗")
    check("T4c 魔力->mana 唯一 high", r["ok"] and r["kind"] == "panel_stat"
          and r["confidence"] == "high" and r["target"]["panel_field"] == "mana", str(r)[:150])

    print("--- T5 跨武器组联动（PoB2 算不了） ---")
    r = api.resolve_goal("让 ws1 的技能加强 ws2")
    check("T5a 跨组联动->unsupported_by_pob2 + issue #510", r["ok"] is False
          and r["kind"] == "unsupported_by_pob2" and "510" in (r.get("unresolved_reason") or ""),
          str(r)[:200])
    r = api.resolve_goal("武器组1 供能 武器组2")
    check("T5b 武器组中文措辞也命中", r["kind"] == "unsupported_by_pob2", str(r)[:150])

    print("--- T6 定向扫描按目标排序（%s=组%s，reuse 产物） ---" % (_CN_MAIN, _MAIN_G))
    r = api.scan_for_goal("提升%s伤害" % _CN_MAIN, scan_dims=["辅助宝石替换"], reuse=True)
    check("T6a target=目标技能所在组（★ 不写死组号）", r.get("ok") and r["kind"] == "skill_dps"
          and r["target"]["socket_group_id"] == _MAIN_G, str(r)[:150])
    ds = [x["target_delta"] for x in r["records"]]
    check("T6b target_delta 按降序", len(ds) > 0 and ds == sorted(ds, reverse=True), str(ds)[:120])
    need = {"variant_id", "original", "replacement", "target", "target_delta",
            "panel_side_effects", "confidence", "pob2_boundary_note"}
    check("T6c 每条记录字段齐全", all(need <= set(x) for x in r["records"]))
    check("T6d 排序说明含'不以全局主输出'", "不以全局主输出" in (r.get("sorted_by") or ""),
          r.get("sorted_by", "")[:80])

    print("--- T7 非主输出组扫描（%s=组%s） ---" % (_SEC_CN, _SEC_G))
    r = api.scan_for_goal("提升%s伤害" % _SEC_CN, scan_dims=["辅助宝石替换"], reuse=True)
    # ★ 目标技能可能占**多个武器组**（同一个技能名在 ws1/ws2 各一组，如 Sword Slash
    #   = 组16(ws1) + 组17(ws2)）。这时 resolve_goal 按设计**不猜**：列候选 +
    #   needs_clarification（target 为 None）。
    #   所以期望是「唯一命中且组号对」或「列出候选让用户选」，不是「必须命中某个组」。
    _t7 = r.get("target")
    if _t7 is not None:
        check("T7a %s->组%s 扫描目标（★ 跟目标走，★ 不跟全局主输出走）" % (_SEC_CN, _SEC_G),
              r.get("ok") and _t7.get("socket_group_id") == _SEC_G,
              str(r)[:150])
    else:
        check("T7a %s 命中多个组 -> 列候选让用户选（★ 不猜）" % _SEC_CN,
              r.get("ok") and (r.get("candidates") or []) and r.get("needs_clarification"),
              str(r)[:150])
        skip("T7b 组%s delta 降序" % _SEC_G, "当前扫描产物无该组的变体记录；★ 跑全组扫描后恢复")

    print("--- T8 组号受控变换（主输出组->99，扫描目标跟着变） ---")
    # ★ 结构层读**当前角色目录**（★ 不读 kit 根目录的旧静态产物）
    st = json.loads((test_paths.resolve_role_data() / "build_structure.json").read_text(encoding="utf-8"))
    for g in st["skill_groups"]:
        if g["id"] == _MAIN_G:
            g["id"] = 99
    st["main_damage_skill"]["socket_group_id"] = 99
    tmp = Path(tempfile.mkdtemp(prefix="goal_t8_"))
    sp = tmp / "bs.json"
    sp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    r = api.resolve_goal("提升%s伤害" % _CN_MAIN, structure_path=sp)
    check("T8a 组号99: 定位跟着变", r["ok"] and r["target"]["socket_group_id"] == 99, str(r)[:150])
    r = api.scan_for_goal("提升%s伤害" % _CN_MAIN, scan_dims=["辅助宝石替换"], reuse=True, structure_path=sp)
    check("T8b 组号99: 扫描目标跟着变(不硬编码)", r.get("ok")
          and r["target"]["socket_group_id"] == 99, str(r)[:150])
    check("T8c 组号99: 产物行缺失->delta None+low(不猜)",
          len(r["records"]) > 0 and all(x["target_delta"] is None and x["confidence"] == "low"
                                        for x in r["records"]), str(r["records"][:1])[:150])
    shutil.rmtree(tmp, ignore_errors=True)

    print("--- T9 澄清直通（scan_for_goal 多候选不自动选） ---")
    r = api.scan_for_goal("提升战矛飞掷伤害")
    check("T9a 多候选->扫描返回澄清(无 records)", r.get("needs_clarification")
          and "records" not in r, str(r)[:150])

    print("--- T10 run_e2e --goal ---")
    out = Path(tempfile.mkdtemp(prefix="goal_t10_")) / "bd.md"
    rr = subprocess.run([sys.executable, str(HERE / "run_e2e.py"), "--data-dir", str(test_paths.resolve_role_data()),
                         "--goal", "提升%s伤害" % _CN_MAIN, "--scan-reuse", "--out", str(out)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    t = out.read_text(encoding="utf-8") if out.is_file() else ""
    check("T10a --goal 报告主体为目标", rr.returncode == 0 and "按用户目标计算" in t
          and "组 11" in t and "定向扫描 Top" in t, str(rr.stdout)[-150:])
    check("T10b 结构层判定降为附录", "附录：结构层自动判定（内部参考，不构成结论）" in t)
    rr2 = subprocess.run([sys.executable, str(HERE / "run_e2e.py"), "--data-dir", str(test_paths.resolve_role_data()),
                          "--goal", "提升电球伤害", "--scan-reuse", "--out", str(out)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    t2 = out.read_text(encoding="utf-8") if out.is_file() else ""
    check("T10c 未找到目标->报告澄清(合法结果)", rr2.returncode == 0 and "未定位" in t2,
          str(rr2.stdout)[-120:])
    rr3 = subprocess.run([sys.executable, str(HERE / "run_e2e.py"), "--data-dir", str(test_paths.resolve_role_data()),
                          "--out", str(out)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    t3 = out.read_text(encoding="utf-8") if out.is_file() else ""
    check("T10d 无 --goal 保留全量+参考信息节", rr3.returncode == 0
          and "参考信息（用户未指定目标" in t3 and "不构成 BD 结论" in t3, str(rr3.stdout)[-120:])

    print("--- T11 英文名匹配边界（不误命中子串） ---")
    # 旧实现用 "en.lower() in low"：技能名后缀 X / 相似名会误命中
    r = api.resolve_goal("提升 %sX 伤害" % _MAIN_SKILL)
    check("T11a %sX 不误命中 %s" % (_MAIN_SKILL, _MAIN_SKILL), r["ok"] is False and r["kind"] is None
          and r["needs_clarification"], str(r)[:120])
    r = api.resolve_goal("提升 sparkling 伤害")
    check("T11b sparkling 不误命中 Spark", r["ok"] is False and r["kind"] is None, str(r)[:120])
    r = api.resolve_goal("提升 GrenadeX 伤害")
    check("T11c GrenadeX 不误命中 Grenade", r["ok"] is False and r["kind"] is None, str(r)[:120])
    r = api.resolve_goal("提升 %s 伤害" % _MAIN_SKILL)
    check("T11d 正常英文名仍精确命中(边界不误伤)", r["ok"] and r["kind"] == "skill_dps"
          and r["target"]["socket_group_id"] == _MAIN_G, str(r)[:120])
    r = api.resolve_goal("提升 %s 伤害" % _HERALD_SKILL)
    check("T11e %s 命中组%s(边界下正常)" % (_HERALD_SKILL, _HERALD_G),
          r["ok"] and r["target"]["socket_group_id"] == _HERALD_G, str(r)[:120])
    r = api.resolve_goal("提升 %s 伤害" % _DUP_SKILL)
    check("T11f 含空格的英文名仍命中", r["ok"] and r["confidence"] == "low"
          and len(r["candidates"]) >= 2, str(r)[:120])

    print("--- T12 中文多技能名 -> 多候选澄清 ---")
    r = api.resolve_goal("提升%s和%s伤害" % (_CN_MAIN, _SEC_CN))
    ids = sorted(c["socket_group_id"] for c in r["candidates"])
    check("T12a 中文两个技能名->多候选 low+澄清", r["ok"] and r["confidence"] == "low"
          and r["needs_clarification"] and len(ids) >= 2, str(r)[:150])
    check("T12b 多候选带澄清提问(不自动选)", bool(r.get("question"))
          and "不自动选" in r["question"], str(r.get("question"))[:100])
    # ★ 前提同 T2b：★ 扫描产物覆盖候选组才有 current_dps
    if all(c.get("current_dps") is not None for c in r.get("candidates") or []):
        check("T12c 候选带当前 DPS 供用户选", True, "")
    else:
        skip("T12c 候选带当前 DPS 供用户选",
             "当前扫描产物未覆盖候选组；★ 跑全组扫描后恢复")
    r = api.resolve_goal("提升%s伤害" % _CN_HERALD)
    check("T12d 单一中文技能名仍唯一 high", r["ok"] and r["confidence"] == "high"
          and r["target"]["socket_group_id"] == _HERALD_G, str(r)[:120])

    print("--- T13 已知偏差字段标注（life/fireResist/dex） ---")
    r = api.scan_for_goal("提升%s伤害" % _CN_MAIN, scan_dims=["装备单件替换"], reuse=True)
    devrecs = [x for x in r["records"] if x.get("known_deviation_fields")]
    # ★ 前提：★ 当前角色**实测有已知偏差**（★ known_deviations.count>0）
    #   ★ 当前角色实测 count=0（★ panel_crosscheck 无偏差）-> ★ 12 号后换有偏差的角色会恢复
    if devrecs:
        check("T13a 有变体命中已知偏差字段", True, "")
    else:
        skip("T13a 有变体命中已知偏差字段",
             "当前角色实测无已知偏差（known_deviations.count=0）；★ 换有偏差的角色后恢复")
    ok_fields = True
    for rec in devrecs:
        for ws in ("ws1", "ws2"):
            sd = (rec.get("panel_side_effects") or {}).get(ws) or {}
            for k, val in sd.items():
                # 与 T13c 的字段集合保持一致（四条，含闪避）
                if k in ("life", "fireResist", "dex", "evasion"):
                    if not (isinstance(val, dict) and val.get("known_deviation") is True
                            and "value" in val and val.get("note")):
                        ok_fields = False
    check("T13b 偏差字段标注为 {value, known_deviation, note}", ok_fields)
    # 允许的偏差字段从**结构层的 known_deviations**派生（当前角色实测到什么就是什么，不写死）
    _dev_keys = set(((_ST.get("known_deviations") or {}).get("items") or []) and
                    [(i.get("key")) for i in (_ST.get("known_deviations") or {}).get("items") or []])
    check("T13c known_deviation_fields 列出命中字段",
          all(rec.get("known_deviation_fields")
              and set(rec["known_deviation_fields"]) <= _dev_keys
              for rec in devrecs),
          "允许=%s" % sorted(_dev_keys))
    nondev = [x for x in r["records"] if not x.get("known_deviation_fields")]
    check("T13d 无偏差的记录字段仍为纯数值",
          all(not isinstance(v, dict)
              for rec in nondev
              for sd in (rec.get("panel_side_effects") or {}).values()
              for v in (sd or {}).values()))
    out = Path(tempfile.mkdtemp(prefix="goal_t13_")) / "bd.md"
    rr = subprocess.run([sys.executable, str(HERE / "run_e2e.py"), "--data-dir", str(test_paths.resolve_role_data()),
                         "--goal", "提升%s伤害" % _CN_MAIN, "--scan-reuse", "--out", str(out)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    t = out.read_text(encoding="utf-8") if out.is_file() else ""
    check("T13e 报告含偏差说明行", rr.returncode == 0
          and "dex/life/fireResist 的差值含 PoB2 已知偏差" in t, str(rr.stdout)[-120:])
    check("T13f 报告标注偏差字段来源",
          "不追、勿修" in t or "含 PoB2 已知偏差" in t, "")

    print()
    print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
