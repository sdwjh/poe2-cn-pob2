#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pareto 前沿输出（边际收益扫描后处理）

- 记录表：按 ΔDPS 降序，生存面板第二排序键（ws1+ws2 生存评分和，公式见 marginal_scan）
- 前沿组合 1：ΔDPS>=0 约束下生存最优组合
- 前沿组合 2：Δ生存>=0 约束下 DPS 最优组合
- 组合 = 贪心取互不冲突（不同槽位）的正增益单替换，再经管线复算验证
- 每条记录标注来源桥接工具；组合可复现（替换清单 + 管线调用参数）
- 结果只经桥接层读取（组合验证目录用 Bridge 读）
"""
import json, subprocess, sys, copy, itertools
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# 桥接层与扫描层在 poe2-kit 下（本文件在 poe2-dev/，原来导入不到）
sys.path.insert(0, str(HERE.parent / "poe2-kit"))
from pob2_bridge import Bridge  # noqa: E402
import marginal_scan as ms  # noqa: E402

# 管线脚本（run_build.py / scan_all_dps.py）在 poe2-kit 下
KIT = HERE.parent / "poe2-kit"

DATA, SCAN = ms.DATA, ms.SCAN
PY = sys.executable


def load_records():
    recs = []
    for p in SCAN.glob("records_full.jsonl"):
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                recs.append(json.loads(line))
    return recs


def slot_of(rec):
    """冲突判定键：同一槽位/同一辅助槽互斥。

    优先用记录里的槽位信息（scannedGroupId + dimension + replacement），
    不依赖 id 前缀（id 前缀已随结构化改造变化）。
    """
    return conflict_keys(rec)[0]


def conflict_keys(rec):
    """一条记录占用的槽位（一条记录可能动多处，所以是列表）。

    互斥口径：
      - 辅助宝石替换 / 辅助宝石替换(对照) / 辅助组合替换：按 (组, 原辅助) 判定。
        这三个维度动的是**同一颗辅助**，必须落在同一个键上才互斥。
        旧口径只判 startswith("辅助宝石替换")，匹配不到「辅助组合替换」，
        两者会被选进同一个组合，复算时第二个找不到原辅助直接报错。
      - 组合变更：它内部的每一项辅助替换各占一个辅助槽。
      - 装备单件替换：按替换物。
      - 珠宝单颗替换：按原珠宝。
      - 其它：按记录 id（自身唯一）。
    """
    dim = rec.get("dimension") or ""
    gid = rec.get("scannedGroupId")
    repl = str(rec.get("replacement") or "")
    if dim.startswith("辅助宝石替换") or dim.startswith("辅助组合替换"):
        # 同一组内的同一辅助槽互斥：按 (组, 原辅助) 判定
        # （对照组与主组是不同组 -> 不同键，可同时入选）
        _orig = rec.get("original") or rec.get("removed")
        return ["sup:%s:%s" % (gid, _orig)]
    if dim == "组合变更":
        _keys = []
        for _ch in (rec.get("changes") or []):
            if _ch.get("kind") == "support_swap":
                _g = _ch.get("group") if _ch.get("group") is not None else _ch.get("group_id")
                _rm = _ch.get("remove") or _ch.get("removed")
                _keys.append("sup:%s:%s" % (_g, _rm))
        return _keys or [rec.get("id") or ""]
    if dim.startswith("装备单件替换"):
        return ["equip:" + repl]
    if dim.startswith("珠宝单颗替换"):
        return ["jewel:" + str(rec.get("original"))]
    return [rec.get("id") or ""]


def surv_total(rec):
    a, b = rec.get("ws1Survival"), rec.get("ws2Survival")
    if a is None or b is None:
        return None
    return round(a + b, 1)


def main():
    recs = load_records()
    if not recs:
        print("无记录（records_full.jsonl 不存在）")
        return 1
    # id → 全部归因记录（一条变体可能拆成多条记录，每个受影响组一条）
    recs_by_id = {}
    for r in recs:
        recs_by_id.setdefault(r["id"], []).append(r)
    # 基线（经桥接层）
    br = Bridge(DATA)
    b_main = br.get_main_dps()
    b_p1 = br.get_panel_by_weapon_set(1)
    b_p2 = br.get_panel_by_weapon_set(2)
    if not (b_main.get("ok") and b_p1.get("ok") and b_p2.get("ok")):
        print("基线桥接读取失败")
        return 2
    s1, s2 = ms.survival_score(b_p1["panel"]), ms.survival_score(b_p2["panel"])
    b_surv = s1 + s2
    # 契约透出：基线两套武器组生存评分（pareto.json baseline 字段，供 get_pareto 直读）
    b_main["ws1Survival"], b_main["ws2Survival"] = s1, s2

    # ---- 记录表：ΔDPS 降序，生存第二键 ----
    def sort_key(r):
        d = r.get("deltaDps")
        return (-(d if d is not None else -1e18), -(surv_total(r) or 0))
    table = sorted(recs, key=sort_key)
    print("=" * 100)
    print("基线: %s | 生存评分(ws1+ws2)=%s" % (b_main["caliber"], b_surv))
    print("%-24s %-28s %-30s %10s %10s %s" % ("维度", "原对象", "替换对象", "ΔDPS", "Δ生存", "已知偏差"))
    for r in table:
        st = surv_total(r)
        ds = (st - b_surv) if st is not None else None
        print("%-24s %-28s %-30s %10s %10s %s" % (
            r["dimension"], str(r["original"])[:28], str(r["replacement"])[:30],
            r.get("deltaDps"), ds, r.get("knownDeviationNote", "")[:20]))

    # ---- 前沿组合 ----
    def greedy(cands):
        used, picked = set(), []
        for r in cands:
            ks = conflict_keys(r)
            # 一条记录可能占多个槽位，任意一个撞了就整条不选
            if any(k in used for k in ks):
                continue
            used.update(ks)
            picked.append(r)
        return picked

    # 诊断维度（技能组消融）不进组合候选：它的 Δ 是对批量路径自有基线算的，口径不同。
    recs = [r for r in recs if r.get("dimension") != "技能组消融"]
    pos_dps = [r for r in recs if (r.get("deltaDps") or 0) >= 0 and (surv_total(r) or 0) > b_surv]
    pos_dps.sort(key=lambda r: -(surv_total(r) or 0))
    combo_surv = greedy(pos_dps)  # ΔDPS>=0 约束下生存最优

    pos_surv = [r for r in recs if (surv_total(r) or 0) >= b_surv and (r.get("deltaDps") or 0) > 0]
    pos_surv.sort(key=lambda r: -(r.get("deltaDps") or 0))
    combo_dps = greedy(pos_surv)  # Δ生存>=0 约束下 DPS 最优
    combo_dps_note = ""
    if not combo_dps:
        # 严格约束（Δ生存>=0 且 ΔDPS>0）无候选：回退取前沿上 DPS 最优点（标注生存损失）
        pos_dps_only = [r for r in recs if (r.get("deltaDps") or 0) > 0]
        pos_dps_only.sort(key=lambda r: -(r.get("deltaDps") or 0))
        combo_dps = greedy(pos_dps_only)
        combo_dps_note = ("严格约束 Δ生存>=0 且 ΔDPS>0 无候选；回退取非支配前沿上 DPS 最优点（生存损失见 ws1Delta/ws2Delta）")

    # ---- 组合复算验证（管线生成路径 + 桥接层读取） ----
    # 组合验证用的变体表：同样由 build_structure.json 派生（不硬编码组号）
    try:
        structure = ms.load_structure()
        structure_path = ms._resolve_data_dir() / "build_structure.json"
        if not structure_path.is_file():
            structure_path = ms.STRUCTURE_FILE
    except RuntimeError as e:
        print("%s" % e)
        return 1
    # 变体表按**当前角色**生成（不带 char 会退回写死旧角色的静态表）
    _char = None
    try:
        _char = json.loads((Path(DATA) / "char_data.json").read_text(encoding="utf-8"))
    except Exception:
        _char = None
    structure_variants = {v["id"]: v for v in ms.build_variants(structure, char=_char)}
    main_id = structure["main_damage_skill"]["socket_group_id"]
    main_ws = structure["main_damage_skill"].get("weapon_set")

    def verify_combo(name, picked):
        if not picked:
            return None
        # 一条变体可能有多条归因记录：按 id 去重后再应用变体（避免重复应用）
        seen, uniq = set(), []
        for r in picked:
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            uniq.append(r)
        picked = uniq
        cdir = SCAN / ("combo_" + name)
        cdir.mkdir(parents=True, exist_ok=True)
        char = json.loads((DATA / "char_data.json").read_text(encoding="utf-8"))
        base_bridge = Bridge(DATA)
        idx_map = {}
        for r in picked:
            v = structure_variants.get(r["id"])
            if v is None:
                continue
            if v["kind"] == "support" and v["group"] not in idx_map:
                idx_map[v["group"]] = ms.group_skill_index(base_bridge, char, v["group"])
            char = ms.apply_variant(char, v, idx_map)
        (cdir / "char_data.json").write_text(json.dumps(char, ensure_ascii=False), encoding="utf-8")
        for f in ("verify_all.json", "char_data_alignment.json"):
            (cdir / f).write_bytes((DATA / f).read_bytes())
        wsu = structure.get("weapon_set_usage") or {}
        ws1_group = (wsu.get("ws1") or {}).get("mainGroup")
        ws2_group = (wsu.get("ws2") or {}).get("mainGroup")
        for cmd in ([PY, str(KIT / "run_build.py"), "--char", str(cdir / "char_data.json"), "--out", str(cdir),
                     "--ws1-group", str(ws1_group), "--ws2-group", str(ws2_group)],
                    [PY, str(KIT / "scan_all_dps.py"), str(cdir / "char_data.json"), "--out", str(cdir)]):
            rr = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if rr.returncode != 0:
                print("组合 %s 管线失败: %s" % (name, (rr.stdout or "")[-200:]))
                return None
        cb = Bridge(cdir)
        m = cb.get_main_dps()
        p1, p2 = cb.get_panel_by_weapon_set(1), cb.get_panel_by_weapon_set(2)
        rows = cb.get_dps_rows()
        if not (m.get("ok") and p1.get("ok") and p2.get("ok") and rows.get("ok")):
            print("组合 %s 桥接拒绝" % name)
            return None
        tw = next((x for x in rows["rows"]
                   if x.get("group") == main_id and (main_ws is None or x.get("weaponSet") == main_ws)), None)
        # 组合贡献归因：每个成员的全部归因记录（affectedRole/affectedGroupId/effectKind 来自记录）
        contributions = []
        for r in picked:
            for rec in recs_by_id.get(r["id"], [r]):
                contributions.append({
                    "id": rec["id"], "original": rec.get("original"), "replacement": rec.get("replacement"),
                    "affectedRole": rec.get("affectedRole"), "affectedGroupId": rec.get("affectedGroupId"),
                    "affectedWeaponSet": rec.get("affectedWeaponSet"), "effectKind": rec.get("effectKind"),
                    "affectedDeltaDps": rec.get("affectedDeltaDps"), "deltaDps": rec.get("deltaDps"),
                    "attributionSource": rec.get("attributionSource"),
                    "confidence": rec.get("confidence"), "unresolvedReason": rec.get("unresolvedReason")})
        return {
            "combo": name,
            "note": combo_dps_note if name == "dps" else "",
            "members": [r["id"] for r in picked],
            "contributions": contributions,
            "mainDps": {k: m.get(k) for k in ("skill", "group", "weaponSet", "dps", "avgHit", "crit", "caliber")},
            "deltaDps": round(tw["dps"] - b_main["dps"], 1) if tw else None,
            "ws1Delta": ms.panel_delta(b_p1["panel"], p1["panel"]),
            "ws2Delta": ms.panel_delta(b_p2["panel"], p2["panel"]),
            "ws1Survival": ms.survival_score(p1["panel"]),
            "ws2Survival": ms.survival_score(p2["panel"]),
            "survivalTotal": round(ms.survival_score(p1["panel"]) + ms.survival_score(p2["panel"]), 1),
            "sourceTools": ["get_main_dps", "get_panel_by_weapon_set(ws1)", "get_panel_by_weapon_set(ws2)", "get_dps_rows"],
            "repro": {"char": str(cdir / "char_data.json"),
                      "structure": str(structure_path),
                      "swaps": [{"id": r["id"], "original": r["original"], "replacement": r["replacement"],
                                 "socketGroupId": r.get("socketGroupId"), "weaponSet": r.get("weaponSet")} for r in picked],
                      "cmds": ["run_build.py --char <组合> --out <目录> --ws1-group %s --ws2-group %s"
                                % (ws1_group, ws2_group),
                               "scan_all_dps.py <组合> --out <目录>"],
                      "note": "主输出口径：组 %s / 武器组 %s（来自 build_structure.json）" % (main_id, main_ws)},
        }

    c1 = verify_combo("surv", combo_surv)
    c2 = verify_combo("dps", combo_dps)
    print("\n=== Pareto 前沿 ===")
    for c in (c1, c2):
        if c:
            print(json.dumps(c, ensure_ascii=False, indent=1))
    # 支配检查
    if c1 and c2:
        dom = (c1["deltaDps"] >= c2["deltaDps"] and c1["survivalTotal"] >= c2["survivalTotal"]) or               (c2["deltaDps"] >= c1["deltaDps"] and c2["survivalTotal"] >= c1["survivalTotal"])
        print("组合间支配关系:", "存在支配（应无支配）" if dom else "无支配关系 OK")
    (SCAN / "pareto.json").write_text(json.dumps({"baseline": b_main, "table_ids": [r["id"] for r in table],
                                                   "combo_surv": c1, "combo_dps": c2}, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
    print("pareto.json 已写")
    return 0


if __name__ == "__main__":
    sys.exit(main())
