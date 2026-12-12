#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""J2-13 与 J5-3 的回归测试。

J2-13：护符与药剂的效果声明对照表（poe2-dev/POB2-NOT-MODELED.md 的 flask_charm_effects）。
  - 对照表存在，每条 not_modeled 都带源码依据（文件 + 行号或搜索词）。
  - 每条护符效果都要有声明条目。
  - 标为 modList 的 mod 名必须真的出现在 pob2_output 的 modNames 里。
J5-3：accepted 且 Δ=0 的变体记录必须带原因说明（区分真 0 与没生效）。

全部用合成 fixture，不依赖网络，也不依赖真实产物目录。
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_layer2 as cl2  # noqa: E402
import check_market as cmk  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


DECL_MD = HERE.parent / "poe2-dev" / "POB2-NOT-MODELED.md"


def _real_declarations():
    """仓库里的真声明清单。"""
    try:
        text = DECL_MD.read_text(encoding="utf-8")
    except Exception:
        return {}
    m = re.search(r"```json\s*([\s\S]*?)```", text)
    if not m:
        return {}
    try:
        return json.loads(m.group(1))
    except Exception:
        return {}


ENT_MODELED = {"en_template": "immunity to freeze", "pob2_status": "modeled",
               "pob2_mod_names": ["FreezeImmune"], "pob2_container": "modList",
               "evidence": [{"file": "Modules/ModParser.lua", "where": ":5267"}]}
ENT_NOTMODELED = {"en_template": "Energy Shield Recharge starts on use",
                  "pob2_status": "not_modeled", "pob2_mod_names": [], "pob2_container": None,
                  "evidence": [{"file": "Modules/ModParser.lua",
                                "where": "搜索 energy shield recharge starts = 0 命中"}]}


def _cd():
    return {"equipment": [{"inventoryId": "Flask", "typeLine": "Thawing Charm",
                           "explicitMods": [{"description": "immunity to freeze"},
                                            {"description": "Energy Shield Recharge starts on use"}]}]}


def _po():
    return {"items": [{"baseName": "Thawing Charm",
                       "modNames": ["FreezeImmune", "Multiplier:QualityOnCharm"]}]}


def _decl(entries):
    return {"flask_charm_effects": entries}


# ---------- J2-13 ----------
_real = _real_declarations()
_real_eff = _real.get("flask_charm_effects") or []
check("J2-13 T1 真声明清单有 flask_charm_effects", bool(_real_eff),
      "POB2-NOT-MODELED.md 里没有 flask_charm_effects")
_no_ev = [e.get("id") for e in _real_eff
          if e.get("pob2_status") == "not_modeled"
          and not any((ev or {}).get("file") and (ev or {}).get("where")
                      for ev in (e.get("evidence") or []))]
check("J2-13 T2 每条 not_modeled 都带源码依据", not _no_ev,
      "缺依据的条目: %s" % _no_ev)
_no_tpl = [e.get("id") for e in _real_eff if not e.get("en_template")]
check("J2-13 T3 每条声明都有效果模板", not _no_tpl, "缺模板的条目: %s" % _no_tpl)

_v = cl2.violations_j2_13(_cd(), _po(), _decl([ENT_MODELED, ENT_NOTMODELED]))
check("J2-13 T4 声明齐备时没有违规", not _v, str(_v)[:120])

_v = cl2.violations_j2_13(_cd(), _po(), _decl([ENT_MODELED]))
check("J2-13 T5 少一条声明要报", len(_v) == 1 and "没有声明" in _v[0][0], str(_v)[:140])

_e2 = dict(ENT_NOTMODELED)
_e2["evidence"] = []
_v = cl2.violations_j2_13(_cd(), _po(), _decl([ENT_MODELED, _e2]))
check("J2-13 T6 未建模声明缺依据要报", len(_v) == 1 and "缺源码依据" in _v[0][0], str(_v)[:140])

_e3 = dict(ENT_MODELED)
_e3["pob2_mod_names"] = ["FreezeImmuneX"]
_v = cl2.violations_j2_13(_cd(), _po(), _decl([_e3, ENT_NOTMODELED]))
check("J2-13 T7 口径写错要报", len(_v) == 1 and "对不上" in _v[0][0], str(_v)[:140])

_v = cl2.violations_j2_13(_cd(), _po(), _decl([]))
check("J2-13 T8 对照表为空要报", len(_v) == 1 and "对照表" in _v[0][0], str(_v)[:140])

# ---------- J5-3 ----------
_rec = {"id": "x1", "accepted": True, "deltaDps": 0.0, "dimension": "辅助宝石替换",
        "effectKind": "no_effect", "affectedRole": "main_damage",
        "measurementPath": "daemon", "charDataDiff": {"changed": True}}
_v = cmk.violations_j5_3([_rec], "")
check("J5-3 T9 Δ=0 且没写原因要报", len(_v) == 1, str(_v)[:140])
_rec2 = dict(_rec)
_rec2["reason"] = "真 0：替换已生效，DPS 行逐行比对无变化"
_v = cmk.violations_j5_3([_rec2], "")
check("J5-3 T10 Δ=0 且写了原因不报", not _v, str(_v)[:140])
_rec3 = dict(_rec)
_rec3["deltaDps"] = 12.5
_v = cmk.violations_j5_3([_rec3], "")
check("J5-3 T11 Δ 不为 0 不报（判定逻辑没动）", not _v, str(_v)[:140])
_rec4 = dict(_rec)
_rec4["accepted"] = False
_v = cmk.violations_j5_3([_rec4], "")
check("J5-3 T12 没被接受的变体不报", not _v, str(_v)[:140])

print("")
print("通过 %d / 失败 %d" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
