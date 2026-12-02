#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""准确解释：这个角色的 DPS 到底靠什么堆起来。

把已有的四项能力组织成一个解释视图（都来自 PoB2 的产物，不猜）：
  1) **乘区链**：PoB2 自己算的 base / increased / more（breakdown 段）—— DPS 的算式本身
  2) **驱动来源**：属性驱动增伤（scalingMods，如 SupportManaMultiplier = 魔力驱动）
  3) **输出源贡献**（消融法）：逐个技能组移除后主输出 DPS 掉多少 —— 哪个组在出力
  4) **面板来源**：每个面板字段由哪些来源构成（装备/天赋/任务/技能）

**边界**：PoB2 在 headless 下不填详细的元素级 breakdown（CalcOffence 的 damageTypes），
所以"机制级逐条拆解"这里给到**技能组级 + 乘区级**，不编更细的数字。
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# ★ 产物目录：默认 here/data；可用环境变量 POE2_DATA_DIR 指向**别的角色目录**。
#   角色隔离（每个角色一个产物目录）靠它生效 —— 整条链的模块都得认同一个目录，
#   否则某个模块读了别的角色的产物，就是**数据污染**（症状常常是"缺小节"而不是报错）。
DATA = Path(os.environ.get("POE2_DATA_DIR") or (HERE / "data")).resolve()


def _clean(lines):
    """去掉 PoB2 breakdown 里的颜色标记（^8(...)）。"""
    out = []
    for l in lines or []:
        s = str(l)
        if "^8(" in s:
            # PoB2 的终端颜色标记: "%g ^8(%s)" -> 去掉 "^8(" 与配对的末尾 ")"
            s = s.replace("^8(", "")
            if s.endswith(")"):
                s = s[:-1]
        out.append(s)
    return out


def explain(data_dir=None, structure_path=None):
    """组装解释视图。"""
    from pob2_bridge import Bridge
    data = Path(data_dir) if data_dir else DATA
    b = Bridge(data)
    if not b.check_gates().get("ok"):
        return {"ok": False, "reason": "闸门未通过（先跑 run_build.py）"}
    out = b._load("pob2_" + "output.json") or {}
    main = out.get("main") or {}
    analysis = out.get("analysis") or {}
    bd = out.get("breakdown") or {}
    # 1) 乘区链
    chains = {}
    for k in ("TotalDPS", "Speed", "CritChance", "AverageHit", "GemLevel"):
        v = bd.get(k)
        if isinstance(v, list):
            chains[k] = _clean(v)
        elif isinstance(v, dict):
            chains[k] = _clean([v.get(str(i)) for i in sorted(v, key=lambda x: str(x)) if v.get(str(i))])
    # 2) 驱动来源
    scaling = sorted(set(out.get("scalingMods") or []))
    # 3) 输出源贡献（消融法）
    contributions = None
    try:
        import agent_api
        contributions = agent_api.get_output_source_contributions(
            structure_path or (HERE / "build_structure.json"), reuse=True)
    except Exception:
        contributions = None
    # 4) 技能 DPS 排序
    rows = b.get_dps_rows().get("rows") or []
    rows = sorted([r for r in rows if r.get("dps")], key=lambda r: -(r.get("dps") or 0))
    top_skills = [{"skill": r.get("skill"), "group": r.get("group"),
                   "weapon_set": r.get("weaponSet"), "dps": r.get("dps")} for r in rows[:8]]
    # 乘区链是 **PoB2 mainOutput** 的口径（即 build 的 mainSocketGroup 那一组），
    # 不一定等于 DPS 最高的技能 —— 两者要分开标注，不能混。
    main_skill = top_skills[0] if top_skills else {}
    return {
        "ok": True,
        "main": {
            "group": out.get("mainSocketGroup"),
            "weapon_set": out.get("weaponSet"),
            "group_name": out.get("groupName"),
            "total_dps": main.get("TotalDPS"),
            "average_damage": analysis.get("AverageDamage") or main.get("AverageDamage"),
            "speed": analysis.get("Speed") or main.get("Speed"),
            "crit": analysis.get("CritChance") or main.get("CritChance"),
            "chain_group": out.get("mainSocketGroup"),
            "chain_group_name": out.get("groupName"),
        },
        "top_skill": main_skill,
        "chains": chains,
        "scaling": scaling,
        "contributions": contributions,
        "top_skills": top_skills,
        "note": ("乘区链与来源构成来自 PoB2 产物；技能组贡献用消融法实测。"
                 "PoB2 在 headless 下不填元素级 breakdown，故不编更细的数字。"),
    }


if __name__ == "__main__":
    print(json.dumps(explain(), ensure_ascii=False, indent=1))
