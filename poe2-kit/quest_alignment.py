#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""国服 quest 加成与 PoB2 任务表的**逐条对照** —— 回答"我们喂准了吗"。

背景：PoB2 的 quest 奖励不是"直接加数值"，而是**配置驱动**：
  Classes/ImportTab.lua:829 ImportQuestRewardConfig(questStats)
    -> 把我们给的每条 stat 归一化成"数量无关的 key + 数值"，累积成 statTotals
    -> 遍历 PoB2 内置的 Data/QuestRewards.lua（**逐任务**表）
    -> 某任务的奖励行所需总量都够 -> 标记该任务已完成（configTab.input）
    -> 已完成任务的奖励通过 configTab 生效
所以：**PoB2 任务表里没有的任务，我们喂了也白喂**（匹配不到 -> 奖励丢失）。

这个对照表把三件事分开说清：
  matched        —— 喂了且 PoB2 有对应任务 -> 已生效
  pob2_missing  —— 我们喂了，但 PoB2 任务表里没有这条 -> **PoB2 侧数据缺口**，无法表达
  we_missing    —— PoB2 有对应任务，但我们没喂（或喂的数量不够）-> **我们少喂了**，可补

归一化口径与 PoB2 一致（ImportTab.lua:833 statKey）：
  去 [CN|EN] 的 CN 部分、lower、去数字、统一空格。
"""
import json
import re
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# ★ 产物目录：默认 here/data；可用环境变量 POE2_DATA_DIR 指向**别的角色目录**。
#   角色隔离（每个角色一个产物目录）靠它生效 —— 整条链的模块都得认同一个目录，
#   否则某个模块读了别的角色的产物，就是**数据污染**（症状常常是"缺小节"而不是报错）。
DATA = Path(os.environ.get("POE2_DATA_DIR") or (HERE / "data")).resolve()


def _engine_dir():
    import engine_path
    return engine_path.find_engine()


def stat_key(text):
    """与 PoB2 的 statKey 同口径（ImportTab.lua:833）。"""
    t = str(text or "").lower()
    t = re.sub(r"\[\w+\|([^\]]*)\]", r"\1", t)      # [CN|EN] -> EN
    t = re.sub(r"\d+", "#", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def pob2_quests():
    """读 PoB2 的 Data/QuestRewards.lua -> [{info, stat, key}]。"""
    eng = _engine_dir()
    if eng is None:
        return None
    p = eng / "Data" / "QuestRewards.lua"
    if not p.is_file():
        return None
    txt = p.read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r'\["Info"\]\s*=\s*"([^"]+)"[\s\S]{0,300}?\["Stat"\]\s*=\s*"([^"]+)"', txt):
        out.append({"info": m.group(1), "stat": m.group(2), "key": stat_key(m.group(2))})
    return out


def align(our_lines):
    """对照我们喂的 quest 条目与 PoB2 任务表。"""
    quests = pob2_quests()
    if quests is None:
        return {"ok": False, "reason": "未找到 PoB2 的 Data/QuestRewards.lua（无引擎数据，无法对照）"}
    totals = {}
    for q in quests:
        totals.setdefault(q["key"], []).append(q)
    our_totals = {}
    for s in our_lines or []:
        k = stat_key(s)
        if not k:
            continue
        our_totals[k] = our_totals.get(k, 0) + 1
    matched, pob2_missing, we_missing = [], [], []
    for k, n in sorted(our_totals.items()):
        if k in totals:
            matched.append({"key": k, "ours": n, "pob2_quests": [q["info"] for q in totals[k]],
                            "pob2_stat": totals[k][0]["stat"]})
        else:
            pob2_missing.append({"key": k, "ours": n})
    for k, qs in sorted(totals.items()):
        # PoB2 的武器组天赋点等任务：国服 quest_stats 里没有对应条目
        if k not in our_totals:
            we_missing.append({"key": k, "pob2_quests": [q["info"] for q in qs],
                               "pob2_stat": qs[0]["stat"]})
    return {"ok": True,
            "matched": matched, "pob2_missing": pob2_missing, "we_missing": we_missing,
            "counts": {"matched": len(matched), "pob2_missing": len(pob2_missing),
                       "we_missing": len(we_missing)},
            "note": ("pob2_missing = PoB2 任务表里没有这条 -> 喂了也不生效（PoB2 侧数据缺口）；"
                     "we_missing = PoB2 有但我们没喂 -> 我们少喂了（可补）")}


def run(char_data_path=None):
    cp = Path(char_data_path) if char_data_path else (DATA / "char_data.json")
    if not cp.is_file():
        return {"ok": False, "reason": "找不到 char_data.json：%s" % cp}
    cd = json.loads(cp.read_text(encoding="utf-8"))
    lines = ((cd.get("passives") or {}).get("quest_stats")) or []
    r = align(lines)
    r["our_lines"] = lines
    return r


if __name__ == "__main__":
    _r = run()
    print(json.dumps(_r, ensure_ascii=False, indent=1))
    raise SystemExit(0 if _r.get("ok") else 1)
