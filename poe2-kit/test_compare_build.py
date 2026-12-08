#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""compare_build_to_ladder() 的测试（★ BD 形态对照）。"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_paths  # noqa: E402
os.environ["POE2_DATA_DIR"] = str(test_paths.resolve_role_data())
import agent_api as api  # noqa: E402

SNAP = HERE / "data" / "ladder_snapshot.json"
PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ---------- 1 正常对照 ----------
_r = api.compare_build_to_ladder()
check("1 正常对照 ok=true", _r.get("ok") is True, str(_r)[:120])
check("1 top_differences 恰好 3 项", len(_r.get("top_differences") or []) == 3,
      "项数=%d" % len(_r.get("top_differences") or []))
check("1 每项都带 confidence", all(d.get("confidence") in ("high", "medium", "low")
                                   for d in (_r.get("top_differences") or [])),
      str(_r.get("top_differences"))[:120])
check("1 archetype 带技能/升华/占比/样本量",
      all(_r.get("archetype", {}).get(k) is not None
          for k in ("skill", "ascendancy", "ladder_share", "sample_size")),
      str(_r.get("archetype"))[:120])
check("1 all_dimensions 有五组维度",
      len(_r.get("all_dimensions") or {}) >= 5,
      str(list((_r.get("all_dimensions") or {}).keys()))[:120])

# ---------- 2 快照缺失 ----------
_bk = tempfile.mkdtemp(prefix="ladder_bak_")
_b = os.path.join(_bk, "ladder_snapshot.json")
shutil.copy2(SNAP, _b)
try:
    os.remove(SNAP)
    _r2 = api.compare_build_to_ladder()
    check("2 快照缺失 -> ok=false + reason",
          _r2.get("ok") is False and bool(_r2.get("reason")), str(_r2)[:120])
    check("2 快照缺失不抛异常（不阻塞后续计算）", isinstance(_r2, dict), str(type(_r2)))
finally:
    shutil.copy2(_b, SNAP)
    shutil.rmtree(_bk, ignore_errors=True)

# ---------- 3 样本量不足 -> confidence=low ----------
_bk2 = tempfile.mkdtemp(prefix="ladder_bak2_")
_b2 = os.path.join(_bk2, "ladder_snapshot.json")
shutil.copy2(SNAP, _b2)
try:
    _snap = json.loads(Path(_b2).read_text(encoding="utf-8"))
    # ★ 新契约：★ 样本量**按维度独立**，★ 不再共享顶层值
    _snap["archetype"]["sample_size"] = 5
    _snap["defense"]["sample_size"] = 5
    for _e in (_snap.get("supports") or {}).values():
        _e["sample_size"] = 5
    SNAP.write_text(json.dumps(_snap, ensure_ascii=False, indent=1), encoding="utf-8")
    _r3 = api.compare_build_to_ladder()
    check("3 样本量=5 -> confidence=low",
          all(d.get("confidence") == "low" for d in (_r3.get("top_differences") or [])),
          str(_r3.get("top_differences"))[:160])
    check("3 样本不足带提示",
          any("样本不足" in (d.get("note") or "") for d in (_r3.get("top_differences") or [])),
          str(_r3.get("top_differences"))[:160])
finally:
    shutil.copy2(_b2, SNAP)
    shutil.rmtree(_bk2, ignore_errors=True)

# ---------- 4 非主流不判错 ----------
_r4 = api.compare_build_to_ladder()
_notes = " ".join((d.get("note") or "") for d in (_r4.get("top_differences") or []))
check("4 非主流项写的是「非主流，建议确认」",
      ("非主流" in _notes and "建议确认" in _notes) or ("非主流" not in _notes),
      _notes[:160])
check("4 不出现「错误」这类判定词",
      ("错误" not in _notes) and ("不配" not in _notes) and ("不该" not in _notes),
      _notes[:160])

# ---------- 5 只输出前三，全量留在 all_dimensions ----------
_r5 = api.compare_build_to_ladder()
check("5 top_differences 只 3 项", len(_r5.get("top_differences") or []) == 3,
      "项数=%d" % len(_r5.get("top_differences") or []))
check("5 all_dimensions 保留完整五组",
      len(_r5.get("all_dimensions") or {}) >= 5,
      str(list((_r5.get("all_dimensions") or {}).keys()))[:120])
check("5 note 说明全量不进报告",
      "不进报告" in (_r5.get("note") or ""), str(_r5.get("note"))[:100])


# ---------- 6 维度 unavailable 不崩（★ status 显式，★ 不静默消失）----------
_bk3 = tempfile.mkdtemp(prefix="ladder_bak3_")
_b3 = os.path.join(_bk3, "ladder_snapshot.json")
shutil.copy2(SNAP, _b3)
try:
    _snap6 = json.loads(Path(_b3).read_text(encoding="utf-8"))
    _snap6.pop("quest_rewards", None)          # ★ 整个字段删掉
    SNAP.write_text(json.dumps(_snap6, ensure_ascii=False, indent=1), encoding="utf-8")
    _r6 = api.compare_build_to_ladder()
    check("6 缺 quest_rewards 字段 -> ok=true 不崩", _r6.get("ok") is True, str(_r6)[:120])
    _q6 = (_r6.get("all_dimensions") or {}).get("quest_rewards") or {}
    check("6 quest_rewards 维度 status=unavailable", _q6.get("status") == "unavailable", str(_q6)[:120])
    check("6 quest_rewards 有 reason 且 data 为 None",
          bool(_q6.get("reason")) and _q6.get("data") is None, str(_q6)[:120])
    check("6 五组维度都在 all_dimensions 里",
          len(_r6.get("all_dimensions") or {}) >= 5,
          str(list((_r6.get("all_dimensions") or {}).keys()))[:120])
finally:
    shutil.copy2(_b3, SNAP)
    shutil.rmtree(_bk3, ignore_errors=True)

# ---------- 7 独立 sample_size -> confidence 各自算 ----------
_bk4 = tempfile.mkdtemp(prefix="ladder_bak4_")
_b4 = os.path.join(_bk4, "ladder_snapshot.json")
shutil.copy2(SNAP, _b4)
try:
    _snap7 = json.loads(Path(_b4).read_text(encoding="utf-8"))
    _snap7["defense"]["sample_size"] = 5          # ★ 防御维度样本极少
    _snap7["archetype"]["sample_size"] = 9766     # ★ 身份维度样本多
    SNAP.write_text(json.dumps(_snap7, ensure_ascii=False, indent=1), encoding="utf-8")
    _r7 = api.compare_build_to_ladder()
    _def7 = [d for d in (_r7.get("top_differences") or []) if d.get("dimension", "").startswith("defense")]
    check("7 defense 维度 confidence=low（用它自己的样本量 5）",
          bool(_def7) and all(d.get("confidence") == "low" for d in _def7),
          str(_def7)[:160])
    check("7 archetype 维度 confidence=high（9766）",
          (_r7.get("archetype") or {}).get("confidence") == "high",
          str(_r7.get("archetype"))[:120])
finally:
    shutil.copy2(_b4, SNAP)
    shutil.rmtree(_bk4, ignore_errors=True)

# ---------- 8 Keystone 状态随数据可用性变化 ----------
_bk5 = tempfile.mkdtemp(prefix="ladder_bak5_")
_b5 = os.path.join(_bk5, "ladder_snapshot.json")
shutil.copy2(SNAP, _b5)
try:
    # 8a: unavailable -> 不进 top_differences，但出现在 all_dimensions
    _r8a = api.compare_build_to_ladder()
    _ks8a = (_r8a.get("all_dimensions") or {}).get("keystone") or {}
    check("8a keystones unavailable -> 出现在 all_dimensions",
          _ks8a.get("status") == "unavailable" and bool(_ks8a.get("reason")), str(_ks8a)[:140])
    check("8a keystones unavailable -> 不进 top_differences",
          not any(d.get("dimension") == "keystone" for d in (_r8a.get("top_differences") or [])),
          str(_r8a.get("top_differences"))[:140])
    # 8b: available -> 进候选池
    _snap8 = json.loads(Path(_b5).read_text(encoding="utf-8"))
    _snap8["keystones"] = {"status": "available", "sample_size": 500,
                           "source": "poe2db 2026-12-08", "source_type": "same_archetype",
                           "mainstream": ["Elemental Focus"]}
    SNAP.write_text(json.dumps(_snap8, ensure_ascii=False, indent=1), encoding="utf-8")
    _r8b = api.compare_build_to_ladder()
    _ks8b = (_r8b.get("all_dimensions") or {}).get("keystone") or {}
    check("8b keystones available -> all_dimensions status=available",
          _ks8b.get("status") == "available", str(_ks8b)[:140])
    check("8b keystones available -> 进 top_differences 候选池",
          any(d.get("dimension") == "keystone" for d in (_r8b.get("top_differences") or [])),
          str(_r8b.get("top_differences"))[:200])
finally:
    shutil.copy2(_b5, SNAP)
    shutil.rmtree(_bk5, ignore_errors=True)


# ---------- 9 confidence 两维判断（★ 样本量 × 来源类型）----------
_bk6 = tempfile.mkdtemp(prefix="ladder_bak6_")
_b6 = os.path.join(_bk6, "ladder_snapshot.json")
shutil.copy2(SNAP, _b6)
try:
    # 9a: same_archetype + 样本 5 -> low
    _s9a = json.loads(Path(_b6).read_text(encoding="utf-8"))
    _s9a["archetype"]["source_type"] = "same_archetype"
    _s9a["archetype"]["sample_size"] = 5
    SNAP.write_text(json.dumps(_s9a, ensure_ascii=False, indent=1), encoding="utf-8")
    _r9a = api.compare_build_to_ladder()
    check("9a same_archetype + 样本5 -> confidence=low",
          (_r9a.get("archetype") or {}).get("confidence") == "low",
          str(_r9a.get("archetype"))[:140])
    # 9b: generic_reference + 样本 500 -> medium
    _s9b = json.loads(Path(_b6).read_text(encoding="utf-8"))
    _s9b["defense"]["source_type"] = "generic_reference"
    _s9b["defense"]["sample_size"] = 500
    SNAP.write_text(json.dumps(_s9b, ensure_ascii=False, indent=1), encoding="utf-8")
    _r9b = api.compare_build_to_ladder()
    _d9b = (_r9b.get("all_dimensions") or {}).get("defense") or {}
    check("9b generic_reference + 样本500 -> confidence=medium",
          _d9b.get("confidence") == "medium", str(_d9b)[:160])
    # 9c: generic_reference + 样本 5 -> low
    _s9c = json.loads(Path(_b6).read_text(encoding="utf-8"))
    _s9c["defense"]["source_type"] = "generic_reference"
    _s9c["defense"]["sample_size"] = 5
    SNAP.write_text(json.dumps(_s9c, ensure_ascii=False, indent=1), encoding="utf-8")
    _r9c = api.compare_build_to_ladder()
    _d9c = (_r9c.get("all_dimensions") or {}).get("defense") or {}
    check("9c generic_reference + 样本5 -> confidence=low",
          _d9c.get("confidence") == "low", str(_d9c)[:160])
    # 9d: source_type 缺失 -> low（★ 不默认 high）
    _s9d = json.loads(Path(_b6).read_text(encoding="utf-8"))
    _s9d["archetype"].pop("source_type", None)
    _s9d["archetype"]["sample_size"] = 9766
    SNAP.write_text(json.dumps(_s9d, ensure_ascii=False, indent=1), encoding="utf-8")
    _r9d = api.compare_build_to_ladder()
    check("9d source_type 缺失 -> confidence=low（★ 不默认 high）",
          (_r9d.get("archetype") or {}).get("confidence") == "low",
          str(_r9d.get("archetype"))[:140])
finally:
    shutil.copy2(_b6, SNAP)
    shutil.rmtree(_bk6, ignore_errors=True)

# ---------- 10 来源限定带进差异项的 note ----------
_r10 = api.compare_build_to_ladder()
_top10 = _r10.get("top_differences") or []
_def10 = [d for d in _top10 if d.get("dimension", "").startswith("defense")]
check("10 defense 差异项在 top_differences 里", bool(_def10), str(_top10)[:160])
check("10 defense 差异项 note 带「非精确同 BD / 通用参考」限定",
      all(("非精确同 BD" in (d.get("note") or "")) or ("通用参考" in (d.get("note") or ""))
          for d in _def10), str(_def10)[:220])
_sup10 = [d for d in _top10 if d.get("dimension") == "support_non_mainstream"]
check("10 辅助差异项 note 也带来源限定（★ 通用参考）",
      all(("非精确同 BD" in (d.get("note") or "")) or ("通用参考" in (d.get("note") or ""))
          for d in _sup10), str(_sup10)[:220])

# ---------- 11 ascendancy 与 keystone 是两个独立子维度 ----------
_r11 = api.compare_build_to_ladder()
_ad = _r11.get("all_dimensions") or {}
check("11 all_dimensions 里 ascendancy 与 keystone 是两个独立 key",
      ("ascendancy" in _ad) and ("keystone" in _ad), str(list(_ad.keys()))[:160])
check("11 ascendancy reason 非空（★ 没写对照逻辑）",
      bool((_ad.get("ascendancy") or {}).get("reason")), str(_ad.get("ascendancy"))[:160])
check("11 keystone reason 非空（★ 没数据源）",
      bool((_ad.get("keystone") or {}).get("reason")), str(_ad.get("keystone"))[:160])
check("11 两个 reason 不同（★ Agent 能分辨缺的是逻辑还是数据）",
      (_ad.get("ascendancy") or {}).get("reason") != (_ad.get("keystone") or {}).get("reason"),
      str([(_ad.get("ascendancy") or {}).get("reason"),
           (_ad.get("keystone") or {}).get("reason")])[:240])
check("11 覆盖行区分 Ascendancy 与 Keystone",
      ("Ascendancy" in (_r11.get("coverage") or "")) and ("Keystone" in (_r11.get("coverage") or "")),
      str(_r11.get("coverage"))[:160])


# ---------- 12 confidence 分布说明存在（★ 计数必须与实际一致）----------
_r12 = api.compare_build_to_ladder()
_cs12 = _r12.get("confidence_summary") or {}
_t12 = _r12.get("top_differences") or []
check("12 返回值含 confidence_summary", bool(_cs12), str(_cs12)[:160])
check("12 high/medium/low 计数之和 == top_differences 长度",
      (_cs12.get("high_count") or 0) + (_cs12.get("medium_count") or 0) + (_cs12.get("low_count") or 0) == len(_t12),
      str(_cs12)[:160])
check("12 计数与实际 confidence 分布一致（★ 不硬编码）",
      (_cs12.get("high_count") or 0) == sum(1 for _d in _t12 if _d.get("confidence") == "high")
      and (_cs12.get("medium_count") or 0) == sum(1 for _d in _t12 if _d.get("confidence") == "medium")
      and (_cs12.get("low_count") or 0) == sum(1 for _d in _t12 if _d.get("confidence") == "low"),
      str(_cs12)[:160])
check("12 confidence_summary.text 说明「当前无 high confidence 差异项」",
      ("当前无 high confidence 差异项" in (_cs12.get("text") or "")),
      str(_cs12.get("text"))[:240])

# ---------- 13 unavailable 维度**没有** confidence（★ 没有对照结果就没有可信度）----------
_r13 = api.compare_build_to_ladder()
_ad13 = _r13.get("all_dimensions") or {}
_un13 = {k: v for k, v in _ad13.items() if (v or {}).get("status") == "unavailable"}
check("13 存在 unavailable 维度", bool(_un13), str(list(_ad13.keys()))[:160])
check("13 unavailable 维度的 confidence 字段不存在或为 null",
      all((_un13[k] or {}).get("confidence") is None for k in _un13),
      str({k: (_un13[k] or {}).get("confidence") for k in _un13})[:200])
check("13 ascendancy / keystone / quest_rewards 都是 unavailable 且无 confidence",
      all(((_ad13.get(k) or {}).get("status") == "unavailable")
          and ((_ad13.get(k) or {}).get("confidence") is None)
          for k in ("ascendancy", "keystone", "quest_rewards")),
      str([(k, (_ad13.get(k) or {}).get("status"), (_ad13.get(k) or {}).get("confidence"))
           for k in ("ascendancy", "keystone", "quest_rewards")])[:240])

# ---------- 14 报告含 confidence 分布行与数据边界行 ----------
import run_e2e as _e2e
_lines14 = []
_e2e._render_ladder_compare(_lines14, {"ladder_compare": api.compare_build_to_ladder()})
_rep14 = "\n".join(_lines14)
_bk7 = tempfile.mkdtemp(prefix="ladder_rep_")
_rep_path14 = os.path.join(_bk7, "bd_report.md")
Path(_rep_path14).write_text(_rep14, encoding="utf-8")
_txt14 = Path(_rep_path14).read_text(encoding="utf-8")
check("14 报告含「confidence 分布」", ("confidence 分布" in _txt14), _txt14[:200])
check("14 报告含「当前无 high confidence 差异项」",
      ("当前无 high confidence 差异项" in _txt14), _txt14[:240])
check("14 报告含「数据边界」并指向 VERSION-UPGRADE Step 8",
      ("数据边界" in _txt14) and ("Step 8" in _txt14), _txt14[:240])
shutil.rmtree(_bk7, ignore_errors=True)


# ---------- 15 差异项 ↔ 变体实测关联（★ 只读已有记录，★ 不跑实测、★ 不猜替换目标）----------
_bk15 = tempfile.mkdtemp(prefix="ladder_mv_")
_empty15 = os.path.join(_bk15, "empty")
os.makedirs(_empty15, exist_ok=True)
Path(_empty15, "records_full.jsonl").write_text("", encoding="utf-8")
_r15 = api.compare_build_to_ladder(scan_dir=_empty15)
_sup15 = next((d for d in (_r15.get("top_differences") or [])
               if d.get("dimension") == "support_non_mainstream"), None)
check("15a 差异项存在", _sup15 is not None, str(_r15.get("top_differences"))[:160])
# ★ 造一条对应记录（★ group_id / removed 取自差异项本身，★ 不硬编码）
_rec15 = {"id": "supswap_fixture", "dimension": "辅助组合替换", "variant_type": "support_swap",
          "group_id": (_sup15 or {}).get("group_id"), "removed": (_sup15 or {}).get("your_value"),
          "added": "Elemental Armament III", "added_level": None, "added_quality": None,
          "accepted": True, "delta_dps": -12345.6, "delta_ehp": -50.2, "deltaDps": -12345.6,
          "effectKind": "dps_change"}
_full15 = os.path.join(_bk15, "full")
os.makedirs(_full15, exist_ok=True)
Path(_full15, "records_full.jsonl").write_text(json.dumps(_rec15, ensure_ascii=False) + "\n", encoding="utf-8")
_r15b = api.compare_build_to_ladder(scan_dir=_full15)
_sup15b = next((d for d in (_r15b.get("top_differences") or [])
                if d.get("dimension") == "support_non_mainstream"), None)
_mv15 = (_sup15b or {}).get("measured_variant")
check("15a 有实测记录 -> measured_variant 非空", bool(_mv15), str(_sup15b)[:200])
check("15a measured_variant 含 delta_dps/accepted/source",
      (_mv15 or {}).get("delta_dps") == -12345.6 and (_mv15 or {}).get("accepted") is True
      and bool((_mv15 or {}).get("source")), str(_mv15)[:220])
check("15a 替换目标来自记录（★ 不是猜的）",
      (_mv15 or {}).get("added") == _rec15.get("added"), str(_mv15)[:200])
# 15b 无实测记录
check("15b 无记录 -> measured_variant=null", (_sup15 or {}).get("measured_variant") is None,
      str(_sup15)[:200])
check("15b 无记录 -> note 含「未实测」", ("未实测" in ((_sup15 or {}).get("note") or "")),
      str((_sup15 or {}).get("note"))[:200])
# 15c 不可实测维度
_def15 = next((d for d in (_r15.get("top_differences") or [])
               if d.get("dimension") == "defense_ehp"), None)
check("15c defense_ehp -> measured_variant=null", (_def15 or {}).get("measured_variant") is None,
      str(_def15)[:180])
check("15c defense_ehp note 含「不支持单变体实测」",
      ("不支持单变体实测" in ((_def15 or {}).get("note") or "")),
      str((_def15 or {}).get("note"))[:220])
# 15d 不自动跑实测（★ 只读不写）
_before15 = len(Path(_full15, "records_full.jsonl").read_text(encoding="utf-8").splitlines())
api.compare_build_to_ladder(scan_dir=_full15)
_after15 = len(Path(_full15, "records_full.jsonl").read_text(encoding="utf-8").splitlines())
check("15d 只读不写（★ records 行数不变）", _before15 == _after15,
      "%d -> %d" % (_before15, _after15))
# 15e 不猜替换目标
_r15c = api.compare_build_to_ladder(scan_dir=_empty15)
_sup15c = next((d for d in (_r15c.get("top_differences") or [])
                if d.get("dimension") == "support_non_mainstream"), None)
check("15e 无对应记录 -> 不自动挑替换目标",
      (_sup15c or {}).get("measured_variant") is None, str(_sup15c)[:180])
check("15e 不含自动推荐的替换目标",
      ("Elemental Armament III" not in json.dumps(_sup15c, ensure_ascii=False)),
      str(_sup15c)[:220])
shutil.rmtree(_bk15, ignore_errors=True)


# ---------- 16 prefer 语义（★ 多条命中怎么取舍）----------
_bk16 = tempfile.mkdtemp(prefix="ladder_pref_")
_rows16 = [
    {"id": "v1", "variant_type": "support_swap", "group_id": 11,
     "removed": "Garukhan's Resolve", "added": "Elemental Armament II",
     "accepted": True, "delta_dps": -500000.0, "delta_ehp": 0.0, "effectKind": "dps_change"},
    {"id": "v2", "variant_type": "support_swap", "group_id": 11,
     "removed": "Garukhan's Resolve", "added": "Elemental Armament III",
     "accepted": True, "delta_dps": -860000.0, "delta_ehp": 0.0, "effectKind": "dps_change"}]
_d16 = os.path.join(_bk16, "rec")
os.makedirs(_d16, exist_ok=True)
Path(_d16, "records_full.jsonl").write_text(
    "\n".join(json.dumps(r, ensure_ascii=False) for r in _rows16) + "\n", encoding="utf-8")
_q16 = {"variant_type": "support_swap", "group_id": 11, "removed": "Garukhan's Resolve"}
_best16 = api.get_measured_variant(scan_dir=_d16, prefer="best", **_q16)
_worst16 = api.get_measured_variant(scan_dir=_d16, prefer="worst", **_q16)
_mag16 = api.get_measured_variant(scan_dir=_d16, prefer="magnitude", **_q16)
check("16 prefer=best -> ΔDPS 最大的（★ -50 万）", (_best16 or {}).get("delta_dps") == -500000.0,
      str(_best16)[:180])
check("16 prefer=worst -> ΔDPS 最小的（★ -86 万）", (_worst16 or {}).get("delta_dps") == -860000.0,
      str(_worst16)[:180])
check("16 prefer=magnitude -> 绝对值最大的（★ -86 万）", (_mag16 or {}).get("delta_dps") == -860000.0,
      str(_mag16)[:180])
_def16 = api.get_measured_variant(scan_dir=_d16, **_q16)
check("16 默认就是 best", (_def16 or {}).get("delta_dps") == -500000.0, str(_def16)[:180])

# ---------- 17/18 run_variant_measurement 参数校验（★ 不跑实测）----------
_r17a = api.run_variant_measurement("equip_swap", add="X")
check("17 变体类型不合法 -> ok=false + reason",
      _r17a.get("ok") is False and bool(_r17a.get("reason")), str(_r17a)[:160])
_r17b = api.run_variant_measurement("support_swap", group_id=11, remove="Y")
check("17 support_swap 缺 add -> 「必须指定要加入的辅助」",
      _r17b.get("ok") is False and ("必须指定要加入的辅助" in (_r17b.get("reason") or "")),
      str(_r17b)[:160])
_r17c = api.run_variant_measurement("passive_toggle")
check("17 passive_toggle 缺 hash -> 「必须指定要新增或移除的天赋节点 hash」",
      _r17c.get("ok") is False and ("hash" in (_r17c.get("reason") or "")),
      str(_r17c)[:180])
_r17d = api.run_variant_measurement("support_swap", remove="Y", add="Z")
check("17 support_swap 缺 group_id -> ok=false + reason",
      _r17d.get("ok") is False and bool(_r17d.get("reason")), str(_r17d)[:160])

# ---------- 18 不自动推荐替换目标 ----------
_r18 = api.run_variant_measurement("support_swap", group_id=11, remove="Garukhan's Resolve")
check("18 add 为空 -> ok=false + 「必须指定要加入的辅助」",
      _r18.get("ok") is False and ("必须指定要加入的辅助" in (_r18.get("reason") or "")),
      str(_r18)[:160])
check("18 不自动推荐替换目标（★ reason 里没有候选辅助名）",
      ("Elemental Armament" not in (_r18.get("reason") or ""))
      and ("Perfection" not in (_r18.get("reason") or "")), str(_r18.get("reason"))[:160])

# ---------- 19 实测后记录可读（★ runner 模拟一次实测的写回）----------
_dd19 = os.path.join(_bk16, "role")
os.makedirs(os.path.join(_dd19, "scan"), exist_ok=True)


def _fake_runner(argv):
    """★ 模拟 marginal_scan：★ 把一条实测记录写回 records_full.jsonl。"""
    _rec = os.path.join(_dd19, "scan", "records_full.jsonl")
    _row = {"id": "supswap_fake", "variant_type": "support_swap", "group_id": 11,
            "removed": "Garukhan's Resolve", "added": "Elemental Armament III",
            "accepted": True, "delta_dps": -860403.5, "delta_ehp": 0.0,
            "effectKind": "dps_change"}
    with open(_rec, "a", encoding="utf-8") as _fh:
        _fh.write(json.dumps(_row, ensure_ascii=False) + "\n")
    return 0, "ok", ""


_r19 = api.run_variant_measurement("support_swap", group_id=11, remove="Garukhan's Resolve",
                                  add="Elemental Armament III", data_dir=_dd19, runner=_fake_runner)
check("19 实测成功 -> ok=true + record.delta_dps",
      _r19.get("ok") is True and (_r19.get("record") or {}).get("delta_dps") == -860403.5,
      str(_r19)[:200])
check("19 返回 duration_seconds（★ Agent 知道花了多久）",
      isinstance(_r19.get("duration_seconds"), (int, float)), str(_r19)[:160])
_mv19 = api.get_measured_variant("support_swap", group_id=11, removed="Garukhan's Resolve",
                                scan_dir=os.path.join(_dd19, "scan"))
check("19 写回后 get_measured_variant 能读到", (_mv19 or {}).get("delta_dps") == -860403.5,
      str(_mv19)[:200])

# ---------- 20 compare_build_to_ladder 不自动触发实测（★ 只读不写）----------
_rec20 = Path(_dd19, "scan", "records_full.jsonl")
_n20 = len([x for x in _rec20.read_text(encoding="utf-8").splitlines() if x.strip()])
api.compare_build_to_ladder(scan_dir=os.path.join(_dd19, "scan"))
_n20b = len([x for x in _rec20.read_text(encoding="utf-8").splitlines() if x.strip()])
check("20 对照层不触发实测（★ 记录行数不变）", _n20 == _n20b, "%d -> %d" % (_n20, _n20b))
shutil.rmtree(_bk16, ignore_errors=True)


# ---------- 21 防御维度 ↔ 组合实测（★ combined 记录）----------
_bk21 = tempfile.mkdtemp(prefix="ladder_comb_")
_d21 = os.path.join(_bk21, "rec")
os.makedirs(_d21, exist_ok=True)
_rec21 = {"id": "combined_x", "variant_type": "combined", "accepted": True,
          "delta_dps": 8900.2, "delta_ehp": -120.0, "effectKind": "dps_change",
          "changes": [{"kind": "support_swap", "group_id": 11, "remove": "A", "add": "B"},
                      {"kind": "passive_toggle", "add_hashes": [12345], "remove_hashes": []}]}
Path(_d21, "records_full.jsonl").write_text(json.dumps(_rec21, ensure_ascii=False) + "\n", encoding="utf-8")
_r21 = api.compare_build_to_ladder(scan_dir=_d21)
_def21 = next((d for d in (_r21.get("top_differences") or [])
               if d.get("dimension") == "defense_ehp"), None)
check("21 defense_ehp 有 combined 记录 -> measured_variant 非空",
      bool((_def21 or {}).get("measured_variant")), str(_def21)[:200])
_mv21 = (_def21 or {}).get("measured_variant") or {}
check("21 combined 记录带回 delta_dps / accepted / source",
      _mv21.get("delta_dps") == 8900.2 and _mv21.get("accepted") is True
      and bool(_mv21.get("source")), str(_mv21)[:200])
# 21b 无 combined 记录时
_d21b = os.path.join(_bk21, "rec2")
os.makedirs(_d21b, exist_ok=True)
Path(_d21b, "records_full.jsonl").write_text("", encoding="utf-8")
_r21b = api.compare_build_to_ladder(scan_dir=_d21b)
_def21b = next((d for d in (_r21b.get("top_differences") or [])
                if d.get("dimension") == "defense_ehp"), None)
check("21b defense_ehp 无 combined 记录 -> measured_variant=null",
      (_def21b or {}).get("measured_variant") is None, str(_def21b)[:180])
check("21b note 含「需组合扫描，可手动跑 run_combined_measurement()」",
      ("需组合扫描，可手动跑 run_combined_measurement()" in ((_def21b or {}).get("note") or "")),
      str((_def21b or {}).get("note"))[:240])
shutil.rmtree(_bk21, ignore_errors=True)

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
