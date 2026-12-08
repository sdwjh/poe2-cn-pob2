#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""层 3 三条判据的测试用例（J3-6 / J3-8 / J3-9）。

★ 全部用**合成 fixture**（★ 不依赖网络、★ 不依赖真实产物目录），
★ 每条判据两个用例：★ 正常 -> 无违规；★ 故意违规 -> 判据点名（★ 含具体 id/字段）。
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_layer3 as cl3  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ★ 合成结构层：★ 三个伤害类组 + 一个 trigger 组
ST = {"skill_groups": [
        {"id": 11, "active_skill": "Twister", "role": "main_damage"},
        {"id": 4, "active_skill": "Spear Throw", "role": "secondary_damage"},
        {"id": 10, "active_skill": "Cast on Elemental Ailment", "role": "trigger"}
       ],
      "known_deviations": {"items": [{"key": "life"}]}}

# ==================== J3-6 触发链 ====================
_sec_ok = ("- 触发节点 | 组 10 | Cast on Elemental Ailment | role=trigger"
           " | 机制依据: skill_types=Triggers; tags=trigger | 触发对象: 组 11（Twister）")
_v6 = cl3.violations_j3_6(_sec_ok, ST)
check("J3-6 正常触发链 -> 无违规", not _v6, str(_v6)[:150])

# 故意违规 A：节点没有机制依据
_sec_bad = ("- 触发节点 | 组 10 | Cast on Elemental Ailment | role=trigger"
            " | 机制依据: （无） | 触发对象: 组 11（Twister）")
_v6b = cl3.violations_j3_6(_sec_bad, ST)
check("J3-6 故意违规（节点无机制依据）-> 判据点名", len(_v6b) == 1, str(_v6b)[:200])
check("J3-6 点名的节点 id 正确",
      bool(_v6b) and _v6b[0]["id"] == 10, str(_v6b)[:120])
check("J3-6 失败信息含四段与 Triggers 字样",
      bool(_v6b) and "Triggers" in _v6b[0]["text"]
      and all(k in _v6b[0]["text"] for k in ("期望:", "实际:", "位置:", "建议:")),
      (_v6b[0]["text"][:200] if _v6b else "无违规"))

# 故意违规 B：节点组号不在结构层
_sec_bad2 = ("- 触发节点 | 组 99 | 凭空组 | role=trigger"
             " | 机制依据: tags=trigger | 触发对象: 组 11（Twister）")
_v6c = cl3.violations_j3_6(_sec_bad2, ST)
check("J3-6 故意违规（节点组号不存在）-> 判据点名", len(_v6c) == 1, str(_v6c)[:200])

# ==================== J3-8 伤害结构 ====================
_dmg_ok = ("- 组 11 | Twister | role=main_damage | DPS=1507355.74"
           " | 口径=组 11 / 武器组 2 / 每次命中 392697.6 / 暴击 64.6%\n"
           "- 组 4 | Spear Throw | role=secondary_damage | DPS=未扫描"
           " | 口径=未扫描（★ 本次扫描未覆盖该组）\n"
           "- 组 10 | Cast on Elemental Ailment | role=trigger | DPS=未扫描"
           " | 口径=未扫描（★ 本次扫描未覆盖该组）")
_v8 = cl3.violations_j3_8(_dmg_ok, ST)
check("J3-8 正常伤害结构 -> 无违规", not _v8, str(_v8)[:150])

# 故意违规 C：漏列一个伤害组
_dmg_bad = ("- 组 11 | Twister | role=main_damage | DPS=1507355.74"
            " | 口径=组 11 / 武器组 2\n"
            "- 组 10 | Cast on Elemental Ailment | role=trigger | DPS=未扫描"
            " | 口径=未扫描")
_v8b = cl3.violations_j3_8(_dmg_bad, ST)
check("J3-8 故意违规（漏列伤害组）-> 判据点名", len(_v8b) == 1, str(_v8b)[:200])
check("J3-8 点名的组 id 正确",
      bool(_v8b) and _v8b[0]["id"] == 4, str(_v8b)[:120])
check("J3-8 失败信息含四段",
      bool(_v8b) and all(k in _v8b[0]["text"] for k in ("期望:", "实际:", "位置:", "建议:")),
      (_v8b[0]["text"][:200] if _v8b else "无违规"))

# ==================== J3-9 防御画像 ====================
_def_ok = ("### ws1\n"
           "- 生命 life: 1944.0（★ 含 PoB2 已知偏差）\n"
           "- 护甲 armour: 2508.0\n"
           "- 闪避 evasion: 10016.0\n"
           "- 护盾 energyShield: 3639.0\n"
           "- 火抗 fireResist: 80.0\n"
           "- 冰抗 coldResist: 53.0\n"
           "- 闪电抗 lightningResist: 73.0\n"
           "- 混沌抗 chaosResist: 45.0\n"
           "- 精魂 spirit: 167.0\n"
           "- 已知偏差标注: life（含 PoB2 已知偏差，★ 归属 PoB2 不追勿修）\n"
           "### ws2\n"
           "- 生命 life: 1944.0（★ 含 PoB2 已知偏差）\n"
           "- 护甲 armour: 2283.0\n"
           "- 闪避 evasion: 8551.0\n"
           "- 护盾 energyShield: 3416.0\n"
           "- 火抗 fireResist: 80.0\n"
           "- 冰抗 coldResist: 53.0\n"
           "- 闪电抗 lightningResist: 73.0\n"
           "- 混沌抗 chaosResist: 45.0\n"
           "- 精魂 spirit: 267.0\n"
           "- 已知偏差标注: life（含 PoB2 已知偏差，★ 归属 PoB2 不追勿修）")
_v9 = cl3.violations_j3_9(_def_ok, ["life"])
check("J3-9 正常防御画像 -> 无违规", not _v9, str(_v9)[:150])

# 故意违规 D：漏一个防御字段
_def_bad = _def_ok.replace("- 护盾 energyShield: 3639.0\n", "")
_v9b = cl3.violations_j3_9(_def_bad, ["life"])
check("J3-9 故意违规（漏防御字段）-> 判据点名", len(_v9b) >= 1, str(_v9b)[:200])
check("J3-9 点名的字段正确",
      bool(_v9b) and "energyShield" in _v9b[0]["text"], str(_v9b)[:150])

# 故意违规 E：已知偏差字段没标注
_def_bad2 = _def_ok.replace("（★ 含 PoB2 已知偏差）", "").replace("- 已知偏差标注: life（含 PoB2 已知偏差，★ 归属 PoB2 不追勿修）", "- 已知偏差标注: 无")
_v9c = cl3.violations_j3_9(_def_bad2, ["life"])
check("J3-9 故意违规（已知偏差未标注）-> 判据点名", len(_v9c) >= 1, str(_v9c)[:200])

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
