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
        {"id": 11, "active_skill": "Eviscerate", "role": "main_damage"},
        {"id": 4, "active_skill": "Engage", "role": "secondary_damage"},
        {"id": 10, "active_skill": "Cast on Elemental Ailment", "role": "trigger"}
       ],
      "known_deviations": {"items": [{"key": "life"}]}}

# ==================== J3-1 主输出四元组 ====================
_st_ok1 = {"main_damage_skill": {
    "dps_quadruple": {"group": 11, "weaponSet": 2, "avgHit": 392697.6, "crit": 64.6},
    "confidence": "high"}}
_v1 = cl3.violations_j3_1(_st_ok1)
check("J3-1 四元组齐且 confidence=high -> 无违规", not _v1, str(_v1)[:150])

# 故意违规 A：四元组缺字段
_st_bad1a = {"main_damage_skill": {
    "dps_quadruple": {"group": 11, "weaponSet": 2}, "confidence": "high"}}
_v1a = cl3.violations_j3_1(_st_bad1a)
check("J3-1 故意违规（四元组缺 avgHit/crit）-> 判据点名", len(_v1a) == 1, str(_v1a)[:200])

# 故意违规 B：confidence 是 low
_st_bad1b = {"main_damage_skill": {
    "dps_quadruple": {"group": 11, "weaponSet": 2, "avgHit": 1.0, "crit": 50.0},
    "confidence": "low"}}
_v1b = cl3.violations_j3_1(_st_bad1b)
check("J3-1 故意违规（confidence=low）-> 判据点名", len(_v1b) == 1, str(_v1b)[:200])

# ==================== J3-3 每组三要素 ====================
_st_ok3 = {"skill_groups": [
    {"id": 11, "role": "main_damage", "confidence": "high", "evidence": {"dps": 1}},
    {"id": 2, "role": "utility", "confidence": "high", "evidence": {"gemType": "Buff"}}]}
_v3 = cl3.violations_j3_3(_st_ok3)
check("J3-3 每组三要素齐 -> 无违规", not _v3, str(_v3)[:150])

# 故意违规：缺 evidence
_st_bad3 = {"skill_groups": [
    {"id": 11, "role": "main_damage", "confidence": "high", "evidence": {"dps": 1}},
    {"id": 7, "role": "utility", "confidence": "high"}]}
_v3b = cl3.violations_j3_3(_st_bad3)
check("J3-3 故意违规（缺 evidence）-> 判据点名组 id",
      len(_v3b) == 1 and _v3b[0][0] == 7, str(_v3b)[:200])

# ==================== J3-4 computed 契约 ====================
_st_ok4 = {"pob2_computation_boundaries": {"entries": [
    {"group_id": 2, "computed": "true", "confidence": "high", "reason": "x"},
    {"group_id": 7, "computed": None, "confidence": "low", "reason": "未验证（不猜）"}]}}
_v4 = cl3.violations_j3_4(_st_ok4)
check("J3-4 computed 合法（null 用真正的 JSON null）-> 无违规", not _v4, str(_v4)[:150])

# 故意违规 A：computed 取值越界
_st_bad4a = {"pob2_computation_boundaries": {"entries": [
    {"group_id": 2, "computed": "maybe", "confidence": "high", "reason": "x"}]}}
_v4a = cl3.violations_j3_4(_st_bad4a)
check("J3-4 故意违规（computed 越界）-> 判据点名", len(_v4a) == 1, str(_v4a)[:200])

# 故意违规 B：computed=null 但 confidence 不是 low
_st_bad4b = {"pob2_computation_boundaries": {"entries": [
    {"group_id": 7, "computed": None, "confidence": "high", "reason": "x"}]}}
_v4b = cl3.violations_j3_4(_st_bad4b)
check("J3-4 故意违规（null 但 confidence 非 low）-> 判据点名", len(_v4b) == 1, str(_v4b)[:200])

# 故意违规 C：computed=null 但没有 reason
_st_bad4c = {"pob2_computation_boundaries": {"entries": [
    {"group_id": 7, "computed": None, "confidence": "low"}]}}
_v4c = cl3.violations_j3_4(_st_bad4c)
check("J3-4 故意违规（null 但无 reason）-> 判据点名", len(_v4c) == 1, str(_v4c)[:200])

# ==================== J3-6 触发链 ====================
_sec_ok = ("- 触发节点 | 组 10 | Cast on Elemental Ailment | role=trigger"
           " | 机制依据: skill_types=Triggers; tags=trigger | 触发对象: 组 11（Eviscerate）")
_v6 = cl3.violations_j3_6(_sec_ok, ST)
check("J3-6 正常触发链 -> 无违规", not _v6, str(_v6)[:150])

# 故意违规 A：节点没有机制依据
_sec_bad = ("- 触发节点 | 组 10 | Cast on Elemental Ailment | role=trigger"
            " | 机制依据: （无） | 触发对象: 组 11（Eviscerate）")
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
             " | 机制依据: tags=trigger | 触发对象: 组 11（Eviscerate）")
_v6c = cl3.violations_j3_6(_sec_bad2, ST)
check("J3-6 故意违规（节点组号不存在）-> 判据点名", len(_v6c) == 1, str(_v6c)[:200])

# ==================== J3-8 伤害结构 ====================
_dmg_ok = ("- 组 11 | Eviscerate | role=main_damage | DPS=1507355.74"
           " | 口径=组 11 / 武器组 2 / 每次命中 392697.6 / 暴击 64.6%\n"
           "- 组 4 | Engage | role=secondary_damage | DPS=未扫描"
           " | 口径=未扫描（★ 本次扫描未覆盖该组）\n"
           "- 组 10 | Cast on Elemental Ailment | role=trigger | DPS=未扫描"
           " | 口径=未扫描（★ 本次扫描未覆盖该组）")
_v8 = cl3.violations_j3_8(_dmg_ok, ST)
check("J3-8 正常伤害结构 -> 无违规", not _v8, str(_v8)[:150])

# 故意违规 C：漏列一个伤害组
_dmg_bad = ("- 组 11 | Eviscerate | role=main_damage | DPS=1507355.74"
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

# ==================== J3-2 声明与层 2 实测一致 ====================
_st_ok2 = {"main_damage_skill": {
    "socket_group_id": 11, "weapon_set": 2,
    "dps_quadruple": {"group": 11, "weaponSet": 2, "avgHit": 392697.6, "crit": 64.6}}}
_asd_ok = {"rows": [{"skill": "Eviscerate", "dps": 1507355.7, "group": 11, "weaponSet": 2,
                     "avgHit": 392697.63653082, "crit": 64.633191}]}
_v2 = cl3.violations_j3_2(_st_ok2, _asd_ok)
check("J3-2 声明与实测一致 -> 无违规", not _v2, str(_v2)[:200])

# 故意违规 A：声明的 group 与实测最大 DPS 的 group 不同
_asd_bad = {"rows": [{"skill": "X", "dps": 999999.0, "group": 3, "weaponSet": 1,
                       "avgHit": 1.0, "crit": 50.0}]}
_v2a = cl3.violations_j3_2(_st_ok2, _asd_bad)
check("J3-2 故意违规（声明与实测不一致）-> 判据点名", len(_v2a) == 1, str(_v2a)[:200])

# 故意违规 B：四元组 avgHit 与实测对不上
_asd_bad2 = {"rows": [{"skill": "Eviscerate", "dps": 1507355.7, "group": 11, "weaponSet": 2,
                        "avgHit": 1.0, "crit": 64.633191}]}
_v2b = cl3.violations_j3_2(_st_ok2, _asd_bad2)
check("J3-2 故意违规（四元组数值对不上）-> 判据点名", len(_v2b) >= 1, str(_v2b)[:200])

# 故意违规 C：结构层没声明 group/ws
_st_bad2 = {"main_damage_skill": {"dps_quadruple": {}}}
_v2c = cl3.violations_j3_2(_st_bad2, _asd_ok)
check("J3-2 故意违规（没显式声明 group/ws）-> 判据点名", len(_v2c) == 1, str(_v2c)[:200])

# ==================== J3-11 utility 组要有独立依据 ====================
_st_ok11 = {"skill_groups": [
    {"id": 2, "role": "utility", "rule": "utility_skill_type", "active_skill": "Barrier",
     "evidence": {"matchedSkillTypes": ["Buff", "HasReservation"], "gemType": "Buff"}},
    {"id": 7, "role": "utility", "rule": "utility_skill_type", "active_skill": "Summon Squire",
     "evidence": {"matchedSkillTypes": ["Buff", "ConsumesCharges"], "gemType": "Spell"}}]}
_v11 = cl3.violations_j3_11(_st_ok11)
check("J3-11 正面依据 + 互不相同 -> 无违规", not _v11, str(_v11)[:200])

# 故意违规 A：靠排除判定（★ 没有正面命中特征）
_st_bad11 = {"skill_groups": [
    {"id": 2, "role": "utility", "rule": "utility_skill_type", "active_skill": "X",
     "evidence": {"matchedSkillTypes": [], "gemType": "Attack"}}]}
_v11a = cl3.violations_j3_11(_st_bad11)
check("J3-11 故意违规（没有正面依据）-> 判据点名", len(_v11a) >= 1, str(_v11a)[:200])

# 故意违规 B：兜底 rule
_st_bad11b = {"skill_groups": [
    {"id": 2, "role": "utility", "rule": "fallback_unclassified", "active_skill": "X",
     "evidence": {"matchedSkillTypes": ["Buff"], "gemType": "Buff"}}]}
_v11b = cl3.violations_j3_11(_st_bad11b)
check("J3-11 故意违规（兜底判定）-> 判据点名", len(_v11b) >= 1, str(_v11b)[:200])

# 故意违规 C：所有 utility 组用同一条依据
_st_bad11c = {"skill_groups": [
    {"id": 2, "role": "utility", "rule": "utility_skill_type", "active_skill": "X",
     "evidence": {"matchedSkillTypes": ["Buff"], "gemType": "Buff"}},
    {"id": 6, "role": "utility", "rule": "utility_skill_type", "active_skill": "Y",
     "evidence": {"matchedSkillTypes": ["Buff"], "gemType": "Buff"}}]}
_v11c = cl3.violations_j3_11(_st_bad11c)
check("J3-11 故意违规（所有组同一条依据）-> 判据点名", len(_v11c) >= 1, str(_v11c)[:200])

# 故意违规 D：说不出它是什么（缺 active_skill）
_st_bad11d = {"skill_groups": [
    {"id": 2, "role": "utility", "rule": "utility_skill_type", "active_skill": "",
     "evidence": {"matchedSkillTypes": ["Buff"], "gemType": "Buff"}},
    {"id": 6, "role": "utility", "rule": "utility_skill_type", "active_skill": "Y",
     "evidence": {"matchedSkillTypes": ["Buff", "Duration"], "gemType": "Buff"}}]}
_v11d = cl3.violations_j3_11(_st_bad11d)
check("J3-11 故意违规（缺 active_skill）-> 判据点名", len(_v11d) >= 1, str(_v11d)[:200])


# ==================== J3-5 unresolved 的收敛判据 ====================
_st_ok5 = {"unresolved": [{
    "type": "timeless_jewel_tree_override", "source": "jewel:X",
    "unresolved_reason": "PoB2 解析出改树机制，但当前天赋分配中没有该机制实际生效的节点",
    "mechanisms": ["alternate_class_start_alloc"],
    "declaredOnlyMechanisms": ["alternate_class_start_alloc"],
    "evidence": {"effectByMechanic": {"alternate_class_start_alloc": 0}},
    "source_tool": "get_jewel_facts()"}]}
_v5 = cl3.violations_j3_5(_st_ok5)
check("J3-5 unresolved 契约齐 -> 无违规", not _v5, str(_v5)[:200])

# 故意违规 A：缺 unresolved_reason
_bad5a = {"unresolved": [dict(_st_ok5["unresolved"][0])]}
_bad5a["unresolved"][0]["unresolved_reason"] = ""
_v5a = cl3.violations_j3_5(_bad5a)
check("J3-5 故意违规（缺 unresolved_reason）-> 判据点名", len(_v5a) == 1, str(_v5a)[:200])

# 故意违规 B：缺收敛判据（mechanisms 全空）
_bad5b = {"unresolved": [dict(_st_ok5["unresolved"][0])]}
_bad5b["unresolved"][0]["mechanisms"] = []
_bad5b["unresolved"][0]["declaredOnlyMechanisms"] = []
_v5b = cl3.violations_j3_5(_bad5b)
check("J3-5 故意违规（缺收敛判据）-> 判据点名", len(_v5b) == 1, str(_v5b)[:200])

# ==================== J3-7 光环/工具类组的交代 ====================
_st_ok7 = {"skill_groups": [
    {"id": 2, "role": "utility", "evidence": {"dps": None}},
    {"id": 5, "role": "aura", "evidence": {"dps": 123.0}}],
    "output_source_audit": {"zero_output_groups": [
        {"group_id": 2, "dps": 0, "verdict": "support_only", "message": "辅助/工具类组，0 属正常"}]}}
_v7 = cl3.violations_j3_7(_st_ok7)
check("J3-7 有 ΔDPS 或显式说明 -> 无违规", not _v7, str(_v7)[:200])

# 故意违规 A：既没 ΔDPS 也没进 zero_output_groups
_bad7a = {"skill_groups": [{"id": 15, "role": "utility", "evidence": {"dps": None}}],
          "output_source_audit": {"zero_output_groups": []}}
_v7a = cl3.violations_j3_7(_bad7a)
check("J3-7 故意违规（两者皆无）-> 判据点名", len(_v7a) == 1, str(_v7a)[:200])

# 故意违规 B：zero_output 条目缺 message
_bad7b = {"skill_groups": [{"id": 15, "role": "utility", "evidence": {"dps": None}}],
          "output_source_audit": {"zero_output_groups": [
              {"group_id": 15, "dps": 0, "verdict": "support_only", "message": ""}]}}
_v7b = cl3.violations_j3_7(_bad7b)
check("J3-7 故意违规（缺原因说明）-> 判据点名", len(_v7b) == 1, str(_v7b)[:200])

# ==================== J3-10 护符/药水的归因 ====================
_sa_ok10 = {"rows": [
    {"cn": "阿拉卡力的礼物", "slot": "Charm 1", "gradeDims": [{"dim": "inc_life"}]},
    {"cn": "某药剂", "slot": "Flask 1", "mainOutputNote": "药剂效果需触发，本次未测"}]}
_v10 = cl3.violations_j3_10(_sa_ok10)
check("J3-10 有归因或有无贡献说明 -> 无违规", not _v10, str(_v10)[:200])

# 故意违规：既没归因也没说明
_bad10 = {"rows": [{"cn": "阿拉卡力的礼物", "slot": "Charm 1", "gradeDims": []}]}
_v10a = cl3.violations_j3_10(_bad10)
check("J3-10 故意违规（两者皆无）-> 判据点名", len(_v10a) == 1, str(_v10a)[:200])

# 非护符行不参与判定
_sa_notcharm = {"rows": [{"cn": "某护甲", "slot": "Body Armour", "gradeDims": []}]}
_v10b = cl3.violations_j3_10(_sa_notcharm)
check("J3-10 非护符/药水行不判", not _v10b, str(_v10b)[:200])


print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
