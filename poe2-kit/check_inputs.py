#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PoB2 输入面检查：PoB2 计算**实际读取**的输入，我们喂了没有。

方法（正向，不靠猜偏差）：
  1. 从 PoB2 源码里扫出计算代码**实际读取**的输入：
       - configInput.*        （计算口径开关，22 个）
       - configPlaceholder.*  （数值型占位，2 个）
       - charPassiveData.* / data.passives.*  （天赋侧输入，7 个）
       - itemData.*           （装备侧输入，24 个）
       - skillData.*          （技能侧输入，6 个）
  2. 对照我们的 char_data：哪些喂了、哪些没喂、没喂的影响面。
  3. 输出缺口清单（**不自动修改**，只报告）。

用法：
    python poe2-kit/check_inputs.py             # 报告
    python poe2-kit/check_inputs.py --json      # 机器可读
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
ENGINE_FILES = [
    ("Modules/CalcSetup.lua", r"configInput\.(\w+)"),
    ("Modules/CalcDefence.lua", r"configInput\.(\w+)"),
    ("Modules/CalcOffence.lua", r"configInput\.(\w+)"),
    ("Modules/CalcActiveSkill.lua", r"configInput\.(\w+)"),
    ("Modules/Calcs.lua", r"configInput\.(\w+)"),
    ("Modules/CalcPerform.lua", r"configInput\.(\w+)"),
    ("Modules/CalcSetup.lua", r"configPlaceholder\.(\w+)"),
    ("Classes/ImportTab.lua", r"itemData\.(\w+)"),
    ("Classes/ImportTab.lua", r"skillData\.(\w+)"),
    ("Classes/ImportTab.lua", r"(?:charPassiveData|data\.passives)\.(\w+)"),
]

# 影响面分类（人工标注：哪些 config 影响 DPS / 面板 / 表现）
CONFIG_IMPACT = {
    "ailmentMode": "dps", "cooldownMode": "dps", "physMode": "dps", "repeatMode": "dps",
    "ruthlessSupportMode": "dps", "TotemsSummoned": "dps", "multiplierManaBurnStacks": "dps",
    "resistancePenalty": "panel", "armourCalculationMode": "panel", "ignoreJewelLimits": "panel",
    "ignoreItemDisablers": "panel", "EHPUnluckyWorstOf": "panel", "DisableEHPGainOnBlock": "panel",
    "enemyDamageType": "panel", "ChanceToIgnoreEnemyPhysicalDamageReductionMode": "panel",
    "EEIgnoreHitDamage": "panel", "enemyLevel": "env", "enemyIsBoss": "env",
    "enemyDistance": "env", "enemySpeed": "env", "PvpScaling": "env",
    "enemyMultiplierPvpDamage": "env", "multiplierPvpTvalueOverride": "env",
}


def scan_engine(engine_dir):
    """扫 PoB2 源码，得出计算实际读取的输入。"""
    out = {"config": {}, "item": {}, "skill": {}, "passives": {}}
    for rel, pat in ENGINE_FILES:
        p = Path(engine_dir) / rel
        if not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(pat, txt):
            key = m.group(1)
            if rel.startswith("Classes"):
                if "itemData" in pat:
                    out["item"].setdefault(key, rel)
                elif "skillData" in pat:
                    out["skill"].setdefault(key, rel)
                else:
                    out["passives"].setdefault(key, rel)
            elif "configPlaceholder" in pat:
                out["config"].setdefault("placeholder:" + key, rel)
            else:
                out["config"].setdefault(key, rel)
    return out


def check(char_data_path=None):
    import engine_path
    eng = engine_path.find_engine()
    if eng is None:
        return {"ok": False, "reason": "未找到 PoB2 引擎目录（无法扫描输入面）"}
    want = scan_engine(eng)
    cp = Path(char_data_path) if char_data_path else (DATA / "char_data.json")
    if not cp.is_file():
        return {"ok": False, "reason": "找不到 char_data.json：%s" % cp}
    cd = json.loads(cp.read_text(encoding="utf-8"))
    equip = (cd.get("equipment") or [])
    item_keys = set()
    for e in equip:
        item_keys |= set(e.keys())
    skills = cd.get("skills") or []
    skill_keys = set()
    for s in skills:
        skill_keys |= set(s.keys())
    passive_keys = set((cd.get("passives") or {}).keys())
    res = {"ok": True,
           "config_total": len(want["config"]), "config_fed": 0, "config_missing": [],
           "item_total": len(want["item"]), "item_missing": [],
           "skill_total": len(want["skill"]), "skill_missing": [],
           "passives_total": len(want["passives"]), "passives_missing": []}
    for k in want["config"]:
        if k.startswith("placeholder:"):
            continue
        res["config_missing"].append({"key": k, "impact": CONFIG_IMPACT.get(k, "?"),
                                      "source": want["config"][k]})
    res["item_missing"] = [{"key": k, "source": want["item"][k]} for k in sorted(want["item"])
                           if k not in item_keys]
    res["skill_missing"] = [{"key": k, "source": want["skill"][k]} for k in sorted(want["skill"])
                            if k not in skill_keys]
    res["passives_missing"] = [{"key": k, "source": want["passives"][k]} for k in sorted(want["passives"])
                               if k not in passive_keys]
    res["item_fed"] = res["item_total"] - len(res["item_missing"])
    res["skill_fed"] = res["skill_total"] - len(res["skill_missing"])
    res["passives_fed"] = res["passives_total"] - len(res["passives_missing"])
    res["note"] = ("config 类我们一律没喂（PoB2 用默认值）—— 其中抗性惩罚档位是猜的，"
                   "已实测会影响抗性数值；item/skill/passives 类是逐字段对照")
    return res


def main():
    as_json = "--json" in sys.argv
    r = check()
    if as_json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if r.get("ok") else 1
    if not r.get("ok"):
        print(r.get("reason"))
        return 1
    print("=" * 70)
    print("PoB2 输入面检查（计算实际读取的输入 vs 我们喂的）")
    print("  config : %d 项全未喂（PoB2 用默认值）" % r["config_total"])
    print("  item   : %d/%d 已喂" % (r["item_fed"], r["item_total"]))
    print("  skill  : %d/%d 已喂" % (r["skill_fed"], r["skill_total"]))
    print("  passives: %d/%d 已喂" % (r["passives_fed"], r["passives_total"]))
    if r["item_missing"]:
        print("  缺的装备字段: %s" % ", ".join(m["key"] for m in r["item_missing"]))
    if r["passives_missing"]:
        print("  缺的天赋字段: %s" % ", ".join(m["key"] for m in r["passives_missing"]))
    print("-" * 70)
    print("config 里影响面板/DPS 的（我们全未喂，需决定口径）:")
    for m in r["config_missing"]:
        if m["impact"] in ("dps", "panel"):
            print("   %-42s 影响=%s" % (m["key"], m["impact"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
