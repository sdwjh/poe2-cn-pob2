#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""层 2 三条核心判据的测试用例（J2-1 / J2-2 / J2-3）。

★ 全部用**合成 fixture**（★ 不依赖网络、★ 不依赖真实产物目录），
★ 每条判据两个用例：★ 正常记录 -> 无违规；★ 故意违规 -> 判据点名（★ 含具体 id/字段）。
"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_layer2 as cl2  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


def _batch_line(vid, kind, delta="None", role="main_damage", group="11", ws="both"):
    """★ 报告里批次小节的一行（★ 格式与 run_e2e.build_report 一致）。"""
    return ("- %s | X -> Y | affectedRole=%s group=%s ws=%s | %s | Δ=%s | conf=high"
            % (vid, role, group, ws, kind, delta))


def _report(rows):
    """★ 造一份含批次小节的报告文本。"""
    lines = ["# 报告", "", cl2.BATCH_HEADING, ""]
    lines.extend(rows)
    lines.extend(["", "## 下一节", ""])
    return "\n".join(lines)


# ==================== J2-1 null 变体进批 ====================
# 正常批次：全是 dps_change -> 无违规
_ok_rows = [_batch_line("amulet_beacon", "dps_change", "1022548.6"),
             _batch_line("belt_ingenuity", "dps_change", "362027.9")]
_vs = cl2.violations_j2_1(cl2.parse_batch(_report(_ok_rows)), "synthetic")
check("J2-1 正常批次无 no_effect -> 无违规", not _vs, str(_vs)[:150])

# 故意违规：塞一条 no_effect -> 判据必须点名它
_bad_rows = [_batch_line("amulet_beacon", "dps_change", "1022548.6"),
              _batch_line("sup_g11_verglas_1", "no_effect"),
              _batch_line("ctrl_g1_embitter_1", "no_effect")]
_vs = cl2.violations_j2_1(cl2.parse_batch(_report(_bad_rows)), "synthetic")
check("J2-1 故意违规 -> 判据点名（2 条）", len(_vs) == 2, str(_vs)[:200])
check("J2-1 点名的变体 id 正确",
      sorted(v["id"] for v in _vs) == ["ctrl_g1_embitter_1", "sup_g11_verglas_1"],
      str([v["id"] for v in _vs]))
check("J2-1 失败信息含四段（期望/实际/位置/建议）",
      all(k in _vs[0]["text"] for k in ("期望:", "实际:", "位置:", "建议:")) if _vs else False,
      (_vs[0]["text"][:120] if _vs else "无违规"))

# ==================== J2-2 同一变体的 Δ 口径一致 ====================
# 正常：已标注 deltaByWeaponSet -> 无违规
_rec_ok = [{"id": "amulet_beacon", "effectKind": "dps_change", "affectedGroupId": 11,
            "affectedWeaponSet": "both", "affectedDeltaDps": 100.0,
            "deltaByWeaponSet": {"1": 50.0, "2": 50.0}}]
_vs2 = cl2.violations_j2_2(_rec_ok, "/nonexistent", "synthetic")
check("J2-2 已标注分口径 -> 无违规", not _vs2, str(_vs2)[:150])

# 正常：算不出分口径（口径不可判定）-> 不判（★ 不猜）
_rec_na = [{"id": "j_rm_tle5", "effectKind": "dps_change", "affectedGroupId": None,
            "affectedWeaponSet": None, "affectedDeltaDps": -691336.2}]
_vs2b = cl2.violations_j2_2(_rec_na, "/nonexistent", "synthetic")
check("J2-2 口径不可判定 -> 不判（不猜）", not _vs2b, str(_vs2b)[:150])

# 故意违规：ws1/ws2 的 Δ 不同、且没有 deltaByWeaponSet 标注 -> 判据点名
#   ★ 造一个扫描目录：★ 基线与变体在组 11 的 ws1/ws2 DPS 不同
_tmp = tempfile.mkdtemp(prefix="j22_")
_sd = Path(_tmp) / "scan"
(_sd / "v_mix").mkdir(parents=True, exist_ok=True)
def _w(path, rows):
    path.write_text(json.dumps({"rows": rows, "mode": "full",
                                "scannedGroups": [11], "totalGroups": [11]},
                               ensure_ascii=False), encoding="utf-8")
_w(_sd / "all_skill_dps.json",
   [{"group": 11, "weaponSet": 1, "dps": 1000.0}, {"group": 11, "weaponSet": 2, "dps": 2000.0}])
_w(_sd / "v_mix" / "all_skill_dps.json",
   [{"group": 11, "weaponSet": 1, "dps": 1500.0}, {"group": 11, "weaponSet": 2, "dps": 2000.0}])
_rec_bad = [{"id": "v_mix", "effectKind": "dps_change", "affectedGroupId": 11,
             "affectedWeaponSet": "both", "affectedDeltaDps": 500.0}]
_vs2c = cl2.violations_j2_2(_rec_bad, _sd, "synthetic")
check("J2-2 故意违规（混用 ws1/ws2 无标注）-> 判据点名", len(_vs2c) == 1, str(_vs2c)[:200])
check("J2-2 点名的变体 id 正确",
      _vs2c and _vs2c[0]["id"] == "v_mix", str(_vs2c)[:120])
check("J2-2 失败信息含 ws1/ws2 数值与四段",
      bool(_vs2c) and "ws1=500.0" in _vs2c[0]["text"] and "ws2=0.0" in _vs2c[0]["text"]
      and all(k in _vs2c[0]["text"] for k in ("期望:", "实际:", "位置:", "建议:")),
      (_vs2c[0]["text"][:200] if _vs2c else "无违规"))

# ==================== J2-6 面板字段集 ====================
def _panel(flds):
    return dict((f, 1) for f in flds)


_pan_ok = {}
for _ws in ("ws1", "ws2"):
    _pan_ok[_ws] = {"main": _panel(cl2.PANEL_MAIN_FIELDS),
                   "player": _panel(cl2.PANEL_PLAYER_FIELDS)}
_vs6 = cl2.violations_j2_6(_pan_ok)
check("J2-6 面板字段齐全 -> 无违规", not _vs6, str(_vs6)[:150])
_pan_bad = {"ws1": {"main": {"Life": 1}, "player": {}},
             "ws2": {"main": {}, "player": {}}}
_vs6b = cl2.violations_j2_6(_pan_bad)
check("J2-6 故意违规（字段缺）-> 判据点名两个武器组", len(_vs6b) == 2, str(_vs6b)[:200])

# ==================== J2-7 抗性四值 ====================
_oa_ok = {}
for _e in cl2.RESIST_ELEMS:
    _oa_ok[_e + "Resist"] = 80
    _oa_ok[_e + "ResistTotal"] = 118
    _oa_ok[_e + "ResistOverCap"] = 38
    _oa_ok["Missing" + _e + "Resist"] = 0
_vs7 = cl2.violations_j2_7(_oa_ok)
check("J2-7 抗性四值齐 -> 无违规", not _vs7, str(_vs7)[:150])
_oa_bad = dict(_oa_ok)
del _oa_bad["FireResistOverCap"]
del _oa_bad["MissingChaosResist"]
_vs7b = cl2.violations_j2_7(_oa_bad)
check("J2-7 故意违规（缺 OverCap/Missing）-> 判据点名两个抗性",
      len(_vs7b) == 2, str(_vs7b)[:200])

# ==================== J2-8 异常抗 ====================
_vs8 = cl2.violations_j2_8({"AilmentThreshold": 1337, "EnemyAilmentThreshold": 71303})
check("J2-8 异常抗字段齐全 -> 无违规", not _vs8, str(_vs8)[:150])
_vs8b = cl2.violations_j2_8({"AilmentThreshold": None, "EnemyAilmentThreshold": 1})
check("J2-8 故意违规（值为 null）-> 判据点名", len(_vs8b) == 1, str(_vs8b)[:200])
_vs8c = cl2.violations_j2_8({})
check("J2-8 两个字段都缺 -> 判据点名两条", len(_vs8c) == 2, str(_vs8c)[:200])

# ==================== J2-9 两套武器组 ====================
_vs9 = cl2.violations_j2_9(_pan_ok)
check("J2-9 两套武器组齐全 -> 无违规", not _vs9, str(_vs9)[:150])
_vs9b = cl2.violations_j2_9({
    "ws1": {"main": {"Life": 1}, "player": {"Str": 1}},
    "ws2": {},
})

check("J2-9 故意违规（ws2 缺）-> 判据点名 ws2",
      len(_vs9b) == 1 and _vs9b[0][0] == "ws2", str(_vs9b)[:200])

# ==================== J2-10 珠宝契约 ====================
_jw_ok = {"jewels": [{"inventoryId": "PassiveJewels", "x": 4, "typeLine": "Diamond",
                       "explicitMods": ["x"]},
                      {"inventoryId": "PassiveJewels", "x": 5, "typeLine": "Ruby",
                       "explicitMods": []}]}
_vs10 = cl2.violations_j2_10(_jw_ok)
check("J2-10 珠宝合契约（explicitMods 空数组合法）-> 无违规", not _vs10, str(_vs10)[:180])
_jw_bad = {"jewels": [{"inventoryId": "PassiveJewels", "x": 4, "typeLine": "Diamond",
                        "explicitMods": ["x"]},
                       {"inventoryId": "PassiveJewels", "x": 4, "typeLine": "Ruby",
                        "explicitMods": []}]}
_vs10b = cl2.violations_j2_10(_jw_bad)
check("J2-10 故意违规（x 不唯一）-> 判据点名", len(_vs10b) == 1, str(_vs10b)[:200])
_jw_bad2 = {"jewels": [{"inventoryId": "Jewel", "x": 4, "typeLine": "Diamond",
                         "explicitMods": []}]}
_vs10c = cl2.violations_j2_10(_jw_bad2)
check("J2-10 故意违规（inventoryId 错）-> 判据点名", len(_vs10c) == 1, str(_vs10c)[:200])
_jw_bad3 = {"jewels": [{"inventoryId": "PassiveJewels", "x": 4, "typeLine": "Diamond"}]}
_vs10d = cl2.violations_j2_10(_jw_bad3)
check("J2-10 故意违规（缺 explicitMods 字段）-> 判据点名", len(_vs10d) == 1, str(_vs10d)[:200])

# ==================== J2-5 变体测量口径 vs 结构层声明 ====================
_st_ok5 = {"main_damage_skill": {"socket_group_id": 11, "weapon_set": 2,
                         "dps_quadruple": {"group": 11, "weaponSet": 2}}}
_rec_ok5 = [{"id": "amulet_beacon", "socketGroupId": 11, "weaponSet": 2,
              "mainRow": {"group": 11, "weaponSet": 2, "dps": 2529904.3},
              "affectedGroupId": 11, "affectedWeaponSet": "both"},
             {"id": "rune_x", "socketGroupId": 11, "weaponSet": 2,
              "mainRow": {"group": 11, "weaponSet": 2, "dps": 1507355.7},
              "affectedGroupId": 4, "affectedWeaponSet": "both"}]
_v5 = cl2.violations_j2_5(_st_ok5, _rec_ok5)
check("J2-5 测量口径与声明一致（★ affectedGroupId 不同不算）-> 无违规", not _v5, str(_v5)[:200])

# 故意违规 A：变体的 socketGroupId 不是声明的组
_rec_bad5 = [{"id": "x", "socketGroupId": 3, "weaponSet": 2,
               "mainRow": {"group": 3, "weaponSet": 2}}]
_v5a = cl2.violations_j2_5(_st_ok5, _rec_bad5)
check("J2-5 故意违规（socketGroupId 不符）-> 判据点名", len(_v5a) == 1, str(_v5a)[:200])

# 故意违规 B：变体的 weaponSet 不符
_rec_bad5b = [{"id": "x", "socketGroupId": 11, "weaponSet": 1,
                "mainRow": {"group": 11, "weaponSet": 1}}]
_v5b = cl2.violations_j2_5(_st_ok5, _rec_bad5b)
check("J2-5 故意违规（weaponSet 不符）-> 判据点名", len(_v5b) == 1, str(_v5b)[:200])

# 故意违规 C：mainRow 的口径不符
_rec_bad5c = [{"id": "x", "socketGroupId": 11, "weaponSet": 2,
                "mainRow": {"group": 11, "weaponSet": 2}}]
_st_bad5c = {"main_damage_skill": {"socket_group_id": 11, "weapon_set": 1,
                             "dps_quadruple": {"group": 11, "weaponSet": 1}}}
_v5c = cl2.violations_j2_5(_st_bad5c, _rec_bad5c)
check("J2-5 故意违规（mainRow 口径不符）-> 判据点名", len(_v5c) == 1, str(_v5c)[:200])

# 故意违规 D：结构层没声明 group/ws
_v5d = cl2.violations_j2_5({"main_damage_skill": {"dps_quadruple": {}}}, _rec_ok5)
check("J2-5 故意违规（结构层没声明）-> 判据点名", len(_v5d) == 1, str(_v5d)[:200])


# ==================== J2-3 / J2-4 扫描变体契约 ====================
# 正常：变体带 accepted=true + charDataDiff 有差异
_rec_ok = [{"id": "amulet_beacon", "accepted": True, "reason": "",
            "charDataDiff": {"changed": True, "count": 13,
                             "fields": ["char_data.equipment[12].explicitMods[len 6->4]"]}}]
_v3 = cl2.violations_j2_3(_rec_ok)
check("J2-3 正常（带 accepted）-> 无违规", not _v3, str(_v3)[:200])
_v4 = cl2.violations_j2_4(_rec_ok)
check("J2-4 正常（char_data 有差异）-> 无违规", not _v4, str(_v4)[:200])

# 故意违规 A：缺 accepted
_bad3a = [{"id": "x", "reason": ""}]
_v3a = cl2.violations_j2_3(_bad3a)
check("J2-3 故意违规（缺 accepted）-> 判据点名", len(_v3a) == 1, str(_v3a)[:200])

# 故意违规 B：accepted=false 但没 reason
_bad3b = [{"id": "x", "accepted": False, "reason": ""}]
_v3b = cl2.violations_j2_3(_bad3b)
check("J2-3 故意违规（accepted=false 无 reason）-> 判据点名", len(_v3b) == 1, str(_v3b)[:200])

# 正常：accepted=false 且有 reason -> 无违规
_ok3b = [{"id": "x", "accepted": False, "reason": "辅助不在词典"}]
_v3c = cl2.violations_j2_3(_ok3b)
check("J2-3 accepted=false 且有 reason -> 无违规", not _v3c, str(_v3c)[:200])

# 故意违规 C：accepted=true 但没 charDataDiff
_bad4a = [{"id": "x", "accepted": True, "reason": ""}]
_v4a = cl2.violations_j2_4(_bad4a)
check("J2-4 故意违规（缺 charDataDiff）-> 判据点名", len(_v4a) == 1, str(_v4a)[:200])

# 故意违规 D：accepted=true 但 char_data 没变
_bad4b = [{"id": "x", "accepted": True, "reason": "",
            "charDataDiff": {"changed": False, "count": 0, "fields": []}}]
_v4b = cl2.violations_j2_4(_bad4b)
check("J2-4 故意违规（char_data 等于没换）-> 判据点名", len(_v4b) == 1, str(_v4b)[:200])

# accepted=false 的记录不参与 J2-4（它没进实测）
_v4c = cl2.violations_j2_4([{"id": "x", "accepted": False, "reason": "r"}])
check("J2-4 accepted=false 的记录不判", not _v4c, str(_v4c)[:200])


# ==================== J2-12 测量路径与可信维度 ====================
_rec_ok12 = [{"id": "v1", "accepted": True, "measurementPath": "single",
              "trustedDimensions": ["dpsRows", "panels"]}]
_v12 = cl2.violations_j2_12(_rec_ok12)
check("J2-12 正常（single 路径）-> 无违规", not _v12, str(_v12)[:200])
_rec_ok12b = [{"id": "v2", "accepted": True, "measurementPath": "daemon",
               "trustedDimensions": ["dpsRows"]}]
_v12b = cl2.violations_j2_12(_rec_ok12b)
check("J2-12 daemon 路径标了可信维度 -> 无违规", not _v12b, str(_v12b)[:200])
_bad12a = [{"id": "v3", "accepted": True}]
_v12a = cl2.violations_j2_12(_bad12a)
check("J2-12 故意违规（缺 measurementPath）-> 判据点名", len(_v12a) == 1, str(_v12a)[:200])
_bad12b = [{"id": "v4", "accepted": True, "measurementPath": "daemon"}]
_v12b2 = cl2.violations_j2_12(_bad12b)
check("J2-12 故意违规（daemon 缺可信维度）-> 判据点名", len(_v12b2) == 1, str(_v12b2)[:200])
_bad12c = [{"id": "v5", "accepted": True, "measurementPath": "daemon",
            "trustedDimensions": ["dpsRows", "panels"]}]
_v12c = cl2.violations_j2_12(_bad12c)
check("J2-12 故意违规（daemon 标了 panels 可信）-> 判据点名", len(_v12c) == 1, str(_v12c)[:200])

# ==================== J2-14 面板类目标独立进程 ====================
_ok14 = [{"variant_id": "v1", "targetKind": "panel_stat", "measurementPath": "single"}]
_v14 = cl2.violations_j2_14(_ok14)
check("J2-14 面板类目标走 single -> 无违规", not _v14, str(_v14)[:200])
_bad14 = [{"variant_id": "v2", "targetKind": "panel_stat", "measurementPath": "batch"}]
_v14a = cl2.violations_j2_14(_bad14)
check("J2-14 故意违规（面板类目标走 batch）-> 判据点名", len(_v14a) == 1, str(_v14a)[:200])
_v14b = cl2.violations_j2_14([{"variant_id": "v3", "targetKind": "skill_dps",
                                "measurementPath": "batch"}])
check("J2-14 技能类目标不受约束", not _v14b, str(_v14b)[:200])

# ==================== J2-13 护符未建模效果要声明 ====================
# 判定口径：每条护符效果都要在对照表里有条目（未建模的还要写依据）
_cd_charm = {"equipment": [
    {"inventoryId": "Flask", "typeLine": "Golden Charm",
     "explicitMods": [{"description": "a"}, {"description": "b"}]}]}
_decl13 = {"flask_charm_effects": [
    {"en_template": "a", "pob2_status": "not_modeled", "pob2_mod_names": [],
     "pob2_container": None,
     "evidence": [{"file": "Modules/ModParser.lua", "where": ":1"}]},
    {"en_template": "b", "pob2_status": "modeled", "pob2_mod_names": ["B"],
     "pob2_container": "modList",
     "evidence": [{"file": "Modules/ModParser.lua", "where": ":2"}]}]}
_po_ok = {"items": [{"baseName": "Golden Charm", "slot": "Charm 1",
                      "modNames": ["Multiplier:QualityOnCharm", "FreezeImmune"]}]}
_v13 = cl2.violations_j2_13(_cd_charm, _po_ok, _decl13)
check("J2-13 有未建模效果 -> 判据点名（需声明）", len(_v13) >= 1, str(_v13)[:200])
_po_full = {"items": [{"baseName": "Golden Charm", "slot": "Charm 1",
                        "modNames": ["Multiplier:QualityOnCharm", "A", "B"]}]}
_v13b = cl2.violations_j2_13(_cd_charm, _po_full, _decl13)
check("J2-13 全部已建模 -> 无违规", not _v13b, str(_v13b)[:200])
_decl13_partial = {"flask_charm_effects": _decl13["flask_charm_effects"][:1]}
_v13d = cl2.violations_j2_13(_cd_charm, _po_full, _decl13_partial)
check("J2-13 少一条声明 -> 判据点名", len(_v13d) == 1 and "没有声明" in _v13d[0][0], str(_v13d)[:200])
_cd_gloves = {"equipment": [{"inventoryId": "Gloves", "typeLine": "Secured Wraps",
                              "explicitMods": [{"description": "x"}]}]}
_po_gloves = {"items": [{"baseName": "Secured Wraps", "slot": "Gloves",
                          "modNames": ["Speed"]}]}
_v13c = cl2.violations_j2_13(_cd_gloves, _po_gloves, _decl13)
check("J2-13 非护符装备不判", not _v13c, str(_v13c)[:200])


# ==================== J2-11 暗金珠宝表字段齐全 ====================
_jw211_ok = [{"cn": "测试珠", "en": "Test Jewel", "asset": "Test",
              "pob2": True, "effect": "增加物理伤害", "treeImpact": "占用天赋节点"}]
_v211 = cl2.violations_j2_11(_jw211_ok)
check("J2-11 正常（三个字段齐）-> 无违规", not _v211, str(_v211)[:200])
_jw211_bad = [{"cn": "缺字段珠", "en": "Bad Jewel", "asset": "Bad", "pob2": True}]
_v211b = cl2.violations_j2_11(_jw211_bad)
check("J2-11 故意违规（缺 effect 与 treeImpact）-> 判据抓到", len(_v211b) >= 1, str(_v211b)[:200])
check("J2-11 点名的珠宝名正确",
      any("缺字段珠" in str(x[0]) for x in _v211b), str([x[0] for x in _v211b])[:160])
check("J2-11 失败信息含四段与缺哪个字段",
      all(all(k in (x[1] or "") for k in ("effect", "treeImpact")) for x in _v211b),
      str([x[1] for x in _v211b])[:200])


print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
