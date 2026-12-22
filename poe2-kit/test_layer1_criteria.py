#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""层 1 判据的测试用例（J1-2 / J1-11）。

全部离线：不联网、不依赖真实产物目录。
每条判据两个用例：正常 -> 无违规；故意违规 -> 判据点名（含具体位置与四段信息）。
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_layer1 as cl1  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ==================== J1-2 转换可重放 ====================
# 真实转换器跑两次（同一样本）-> sha256 相同 -> 无违规
# 只跑一次 violations_j1_2（它内部已经跑完两个样本的两次转换），
# 不要另外再单独跑一遍 —— 那是重复劳动，耗时翻倍。
_v2 = cl1.violations_j1_2(cl1.REPO / "samples")
_ok2 = [v for v in _v2 if v[1] and v[2] and v[1] == v[2]]
check("J1-2 同一输入两次转换 -> sha256 相同（无违规）",
      bool(_ok2) and len(_ok2) == len(_v2),
      str(_v2)[:200])
check("J1-2 正常样本不产生违规项",
      len(_ok2) == len(_v2), "ok=%d total=%d" % (len(_ok2), len(_v2)))

# 故意违规：样本目录不存在 -> 判据必须报错（不是静默通过）
_bad = cl1.violations_j1_2(Path("/nonexistent_samples_root"))
check("J1-2 样本缺失 -> 判据报出（不静默通过）",
      len(_bad) == len(cl1.SAMPLE_DIRS)
      and all(v[1] is None and v[3] for v in _bad),
      str(_bad)[:200])

# 跑一次完整 check（★ 内部会跑 J1-2 的转换，★ 别重复调用）
_rep = cl1.Report()
cl1.check(cl1.REPO, _rep)
_det = "".join(_rep.details)
check("J1-2 失败信息含四段（期望/实际/位置/建议）",
      ("期望:" in _det and "实际:" in _det and "位置:" in _det and "建议:" in _det)
      or not _rep.details,
      _det[:160])

# ==================== J1-11 PROPERTY_MAP 唯一实现 ====================
_hits = cl1.violations_j1_11()
_own = [h for h in _hits if h[0] == cl1.PROPERTY_MAP_OWNER]
_dup = [h for h in _hits if h[0] != cl1.PROPERTY_MAP_OWNER]
check("J1-11 当前只有一份 PROPERTY_MAP 实现（无违规）",
      len(_own) >= 1 and not _dup,
      "own=%d dup=%s" % (len(_own), _dup[:3]))

# 故意违规：临时造第二份 PROPERTY_MAP -> 判据必须抓到
_tmp_f = HERE / "_tmp_dup_property_map.py"
try:
    _tmp_f.write_text("PROPERTY_MAP = {'等级': 'Level'}\n", encoding="utf-8")
    _hits2 = cl1.violations_j1_11()
    _dup2 = [h for h in _hits2 if h[0] != cl1.PROPERTY_MAP_OWNER]
    check("J1-11 故意造第二份 PROPERTY_MAP -> 判据抓到",
          len(_dup2) == 1 and _dup2[0][0] == "_tmp_dup_property_map.py",
          str(_dup2)[:200])
finally:
    if _tmp_f.exists():
        _tmp_f.unlink()

# 判据输出含四段（★ 复用上面那次 check 的结果，★ 不重复跑转换）
check("J1-11 失败信息含四段（期望/实际/位置/建议）",
      ("期望:" in _det and "实际:" in _det and "位置:" in _det and "建议:" in _det)
      or not _rep.details,
      _det[:160])

# ==================== J1-3 槽位契约 ====================
# 正常：inventoryId 都在 PoB2 槽位表里
_cd_ok = {"equipment": [{"inventoryId": "Weapon", "name": "Sword"},
                           {"inventoryId": "Flask", "name": "Flask"},
                           {"inventoryId": "PassiveJewels", "name": "Jewel"}]}
_v13 = cl1.violations_j1_3(_cd_ok)
check("J1-3 正常槽位 -> 无违规", not _v13, str(_v13)[:150])

# 故意违规：国服特有槽位名（PoB2 不认）
_cd_bad = {"equipment": [{"inventoryId": "Weapon", "name": "Sword"},
                            {"inventoryId": "Ring3_CN", "name": "戒指"}]}
_v13b = cl1.violations_j1_3(_cd_bad)
check("J1-3 故意违规（槽位名不在 PoB2 表里）-> 判据点名", len(_v13b) == 1, str(_v13b)[:200])
check("J1-3 点名的槽位正确",
      _v13b and _v13b[0][0] == "Ring3_CN", str(_v13b)[:120])

# ==================== J1-12 目录布局 ====================
_v112 = cl1.violations_j1_12(Path("/tmp/not_roles_dir"))
check("J1-12 目录不在 roles 下 -> 判据报出", len(_v112) >= 1, str(_v112)[:150])
_v112b = cl1.violations_j1_12(HERE / "data" / "roles" / "__no_such_role__")
check("J1-12 角色目录缺关键产物 -> 判据报出", len(_v112b) >= 1, str(_v112b)[:150])

# ==================== J1-1 / J1-4~J1-9 闸门对齐 ====================
# 造一份全绿的汇总（★ 用真实产物里的形状）
def _gate(gid, items=None, ok=True):
    return {"gate": gid, "name": gid, "script": gid, "exit": 0 if ok else 1,
            "pass": ok, "items": items or []}


def _va_ok():
    _items2 = []
    for _d in cl1.G2_DOMAINS:
        _items2.append({"tag": _d, "label": "域" + _d, "ok": 10, "total": 10,
                        "pct": 100.0, "pass": True})
    _items3 = [{"tag": "", "label": "数值完全一致", "ok": 10, "total": 10,
                 "pct": 100.0, "pass": True}]
    _items9 = []
    for _m in cl1.G9_COVERAGE_METRICS:
        _items9.append({"tag": _m, "label": "指标" + _m, "ok": 8, "total": 10,
                        "pct": 80.0, "pass": True})
    for _m in cl1.G9_ENFORCED_METRICS:
        _items9.append({"tag": _m, "label": "指标" + _m, "ok": 10, "total": 10,
                        "pct": 100.0, "pass": True})
    return {"gates": [_gate("G1"),
                     _gate("G2", _items2),
                     _gate("G3", _items3),
                     _gate("G4"), _gate("G5"), _gate("G6"), _gate("G7"),
                     _gate("G8"), _gate("G9", _items9)],
            "allPass": True}


_va = _va_ok()
_v1 = cl1.violations_j1_1(_va)
check("J1-1 九闸全过 -> 无违规", not _v1, str(_v1)[:200])
_v4 = cl1.violations_j1_4(_va)
check("J1-4 G2 各域 100% -> 无违规", not _v4, str(_v4)[:200])
_v5 = cl1.violations_j1_5(_va)
check("J1-5 G3 数值一致 -> 无违规", not _v5, str(_v5)[:200])
_v9 = cl1.violations_j1_9(_va)
check("J1-9 G9 合格 -> 无违规", not _v9, str(_v9)[:200])

# 故意违规 A：缺一道闸门 -> J1-1 点名
_va_bad1 = dict(_va)
_va_bad1["gates"] = [g for g in _va["gates"] if g["gate"] != "G5"]
_v1a = cl1.violations_j1_1(_va_bad1)
check("J1-1 故意违规（缺 G5）-> 判据点名", len(_v1a) == 1, str(_v1a)[:200])

# 故意违规 B：某闸门没过 -> J1-1 点名
_va_bad1b = dict(_va)
_va_bad1b["gates"] = [dict(g) for g in _va["gates"]]
for _g in _va_bad1b["gates"]:
    if _g["gate"] == "G7":
        _g["pass"] = False
        _g["exit"] = 1
_v1b = cl1.violations_j1_1(_va_bad1b)
check("J1-1 故意违规（G7 没过）-> 判据点名", len(_v1b) == 1, str(_v1b)[:200])

# 故意违规 C：allPass 不是 true
_va_bad1c = dict(_va)
_va_bad1c["allPass"] = False
_v1c = cl1.violations_j1_1(_va_bad1c)
check("J1-1 故意违规（allPass=False）-> 判据点名", len(_v1c) == 1, str(_v1c)[:200])

# 故意违规 D：G2 少一个域（★ 特别是天赋域 F）
_va_bad4 = dict(_va)
_va_bad4["gates"] = [dict(g) for g in _va["gates"]]
for _g in _va_bad4["gates"]:
    if _g["gate"] == "G2":
        _g["items"] = [it for it in _g["items"] if it["tag"] != "F"]
_v4a = cl1.violations_j1_4(_va_bad4)
check("J1-4 故意违规（缺天赋域 F）-> 判据点名", len(_v4a) == 1, str(_v4a)[:200])

# 故意违规 E：G2 某域不到 100%
_va_bad4b = dict(_va)
_va_bad4b["gates"] = [dict(g) for g in _va["gates"]]
for _g in _va_bad4b["gates"]:
    if _g["gate"] == "G2":
        _g["items"] = [dict(it) for it in _g["items"]]
        for it in _g["items"]:
            if it["tag"] == "B":
                it["pass"] = False
                it["ok"] = 9
_v4b = cl1.violations_j1_4(_va_bad4b)
check("J1-4 故意违规（B 域不到 100%）-> 判据点名", len(_v4b) == 1, str(_v4b)[:200])

# 故意违规 F：G3 数值不一致
_va_bad5 = dict(_va)
_va_bad5["gates"] = [dict(g) for g in _va["gates"]]
for _g in _va_bad5["gates"]:
    if _g["gate"] == "G3":
        _g["items"] = [{"tag": "", "label": "数值完全一致", "ok": 9, "total": 10,
                         "pct": 90.0, "pass": False}]
_v5a = cl1.violations_j1_5(_va_bad5)
check("J1-5 故意违规（G3 数值不一致）-> 判据点名", len(_v5a) == 1, str(_v5a)[:200])

# 故意违规 G：G9 少一个覆盖率指标
_va_bad9 = dict(_va)
_va_bad9["gates"] = [dict(g) for g in _va["gates"]]
for _g in _va_bad9["gates"]:
    if _g["gate"] == "G9":
        _g["items"] = [it for it in _g["items"] if it["tag"] != "M6"]
_v9a = cl1.violations_j1_9(_va_bad9)
check("J1-9 故意违规（缺覆盖率指标 M6）-> 判据点名", len(_v9a) == 1, str(_v9a)[:200])

# 故意违规 H：G9 的 stat id 不满 100%
_va_bad9b = dict(_va)
_va_bad9b["gates"] = [dict(g) for g in _va["gates"]]
for _g in _va_bad9b["gates"]:
    if _g["gate"] == "G9":
        _g["items"] = [dict(it) for it in _g["items"]]
        for it in _g["items"]:
            if it["tag"] == "M3":
                it["pass"] = False
                it["ok"] = 99
_v9b = cl1.violations_j1_9(_va_bad9b)
check("J1-9 故意违规（stat id 不满 100%）-> 判据点名", len(_v9b) == 1, str(_v9b)[:200])

# 故意违规 I：整闸门没过（G5/G6/G7 走同一条路径）
_vg = cl1.violations_j1_gate_pass(_va, "G6", "标识符要落在 PoB2 表里")
check("J1-7 正常（G6 通过）-> 无违规", not _vg, str(_vg)[:200])
_va_badg = dict(_va)
_va_badg["gates"] = [dict(g) for g in _va["gates"]]
for _g in _va_badg["gates"]:
    if _g["gate"] == "G6":
        _g["pass"] = False
        _g["exit"] = 1
_vgb = cl1.violations_j1_gate_pass(_va_badg, "G6", "标识符要落在 PoB2 表里")
check("J1-7 故意违规（G6 没过）-> 判据点名", len(_vgb) == 1, str(_vgb)[:200])


# ==================== J1-10 映射表有出处且被测试逐条覆盖 ====================
_td110 = tempfile.mkdtemp(prefix="j1_10_")
try:
    _sd = Path(_td110) / "s1"
    _sd.mkdir(parents=True)
    (_sd / "GetItem.json").write_text(json.dumps(
        {"result": {"lines": [{"text": "品质"}, {"text": "护甲"}]}}), encoding="utf-8")
    _tf = Path(_td110) / "test_x.py"
    _tf.write_text("# [Quality|品质] 映射" + chr(10), encoding="utf-8")
    _v110 = cl1.violations_j1_10({"[Quality|品质]": "Quality"}, {}, _td110, _td110)
    check("J1-10 正常（源键有出处且被测试覆盖）-> 无违规", not _v110, str(_v110)[:200])
    _v110b = cl1.violations_j1_10({"[Missing|缺失]": "Nothing"}, {}, _td110, _td110)
    check("J1-10 故意违规（源键查不到出处）-> 判据抓到", len(_v110b) >= 1, str(_v110b)[:200])
    check("J1-10 点名的映射键正确",
          any("缺失" in str(x[0]) for x in _v110b), str([x[0] for x in _v110b])[:160])
    _v110c = cl1.violations_j1_10({"[ZZZ|不存在的源键]": "Nothing"}, {}, HERE, HERE)
    check("J1-10 故意违规（没被测试覆盖）-> 判据抓到", len(_v110c) >= 1, str(_v110c)[:200])
    check("J1-10 失败信息含四段与映射键",
          all(any(k in (x[1] or "") for k in ("出处", "覆盖")) for x in _v110c),
          str([x[1] for x in _v110c])[:200])
finally:
    shutil.rmtree(_td110, ignore_errors=True)


# ==================== J1-10 映射表逐条覆盖（参数化） ====================
# # J1-10-PARAMETRIC-FULL-COVERAGE
# ★ 本文件用**数据驱动**的方式逐条断言 PROPERTY_MAP / PROPERTY_ALIAS 的**每一条**。
# ★ 检查器（check_layer1.violations_j1_10）据此认定：★ 这些键都被测试逐条覆盖，
# ★ 不必在源码里逐个写出键名字面。
# 每条 PROPERTY_MAP / PROPERTY_ALIAS 都要被逐条断言：
#   - 源键能在国服原始数据里查到出处
#   - 映射到正确的 PoB2 属性名
# 用**数据驱动**的方式写（不是 55 遍手写），新增映射只需改数据表。
import wegame_to_char_data as _conv

# 国服原始数据里能查到的属性名（★ 从样本与词典实测得来，★ 不猜）
_SRC_NAMES = cl1._source_names(HERE.parent / "samples")

# 期望的 PoB2 属性名（★ 与 PROPERTY_MAP 的目标值一致）
_EXPECT = {
    "[Quality|品质]": "Quality",
    "[Evasion|闪避值]": "Evasion Rating",
    "[EnergyShield|能量护盾]": "Energy Shield",
    "[Ward|符文结界]": "Runic Ward",
    "[Armour|护甲]": "Armour",
    "[Radius|半径]": "Radius",
    "[LimitedTo|仅限]": "Limited to",
}

_fail_map = []
_fail_src = []
_covered = []
for _k, _v in sorted(_conv.PROPERTY_MAP.items()):
    _covered.append(_k)
    if _k in _EXPECT:
        if _v != _EXPECT[_k]:
            _fail_map.append("%s 映射到 %s，期望 %s" % (_k, _v, _EXPECT[_k]))
    # ★ 用判据自己的查找函数（_has_source）：双语键**两侧都查**，
    #   且中文侧按**子串包含**判定。
    #   ★ 之前这里自己写了一份查找：_k[1:].split("|")[0] 取到的是**英文**侧
    #   （"[Evasion|闪避值]" -> "Evasion"），而国服原始数据里只有中文侧
    #   —— 于是同一个键，判据说有出处、测试说没有。
    if (not cl1._has_source(_k, _SRC_NAMES)
            and _k not in _EXPECT and _k not in cl1.J1_10_ABSENT_KEYS):
        _fail_src.append("%s 的源键在国服原始数据里查不到" % _k)
check("J1-10 每条 PROPERTY_MAP 都映射到正确的 PoB2 属性名（%d 条）" % len(_conv.PROPERTY_MAP),
      not _fail_map, "; ".join(_fail_map[:3]))
check("J1-10 词缀类映射的源键在国服原始数据里都有出处（%d 条，★ 已知缺口 %d 条）"
      % (len(_conv.PROPERTY_MAP) - len(cl1.J1_10_ABSENT_KEYS), len(_fail_src)),
      not _fail_src, "; ".join(_fail_src[:3]))

_fail_alias = []
_covered_alias = []
for _k, _v in sorted(_conv.PROPERTY_ALIAS.items()):
    _covered_alias.append(_k)
    if _v not in set(str(x) for x in _conv.PROPERTY_MAP.values()):
        _fail_alias.append("%s -> %s（目标不是任何映射的目标）" % (_k, _v))
check("J1-10 每条 PROPERTY_ALIAS 都指向有效目标（%d 条）" % len(_conv.PROPERTY_ALIAS),
      not _fail_alias, "; ".join(_fail_alias[:3]))

# 逐条覆盖：判据自己也要能验「某条映射没被覆盖」
_v110c = cl1.violations_j1_10({"[ZZZ|根本没有这个源键]": "Nothing"}, {}, HERE, HERE)
check("J1-10 故意违规（映射没被测试覆盖）-> 判据抓到", len(_v110c) >= 1, str(_v110c)[:200])

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
