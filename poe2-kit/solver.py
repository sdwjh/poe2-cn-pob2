#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""属性收益求解器：在候选装备里找"最能提高某属性"的组合，并列出代价（通用，不针对具体角色）。

单件对比回答不了「我该换哪件来提高精魂/魔力/闪避」，这里按属性给出排序与代价。
这里做两件事，都只用扫描层**已经算好**的变体产物（不重跑 PoB2）：
  1) 单件最优：按目标属性增益排序，附带该变体的 DPS 变化；
  2) 组合候选：给出可能的组合清单，但**不估算组合收益**——两个变体同时改 DPS 的效果
     不可简单相加，估算就是编造；精确值需要逐个跑 PoB2。

注意：这不是「预算分配」求解（那需要升华/精魂槽规则）。PoE2 里这些属性有上限，超出部分浪费 ——
上限规则见 poe2-dev/POE2-RULES.md（本项目不自造常量，故不做超限判定）。
"""
import itertools
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

BUDGET_LABELS = {
    "spirit": "精魂", "mana": "魔力", "life": "生命",
    "energyShield": "能量护盾", "evasion": "闪避", "armour": "护甲",
}


def variant_belongs_to(variant_dir, base_char):
    """变体产物是否属于当前角色（按角色身份比对）。

    变体产物目录名不带角色标识，换角色后旧产物仍在 scan/ 里 —— 拿它跟新基线比会得到
    荒谬的差值（实测出现过 evasion +15513 这种跨角色污染）。所以复用前先核对归属。
    """
    try:
        ch = json.loads((Path(variant_dir) / "char_data.json").read_text(encoding="utf-8"))
    except Exception:
        return False
    a = (ch.get("character") or {})
    b = (base_char.get("character") or {}) if base_char else {}
    if not a or not b:
        return False
    return (a.get("name") == b.get("name") and str(a.get("level")) == str(b.get("level"))
            and a.get("class") == b.get("class"))


def conflict_key(variant):
    """变体的"冲突键"：同一个键上的两个变体不能同时应用（后者覆盖前者）。

    - 装备：槽位（slot）—— 不能同时换两个护符
    - 珠宝：槽位（x）—— 不能同时换同一颗珠宝
    - 辅助/技能组：组号 + 原对象
    """
    k = variant.get("kind")
    if k == "equip":
        return "slot:%s" % variant.get("slot")
    if k in ("jewel_remove", "jewel_swap"):
        return "jewel:%s" % variant.get("x")
    if k == "support":
        return "sup:%s:%s" % (variant.get("group"), variant.get("old"))
    return "id:%s" % variant.get("id")


def collect_variant_deltas(scan_dir=None, data_dir=None, variants=None):
    """读扫描层变体产物，算出每个变体相对基线的差值（面板 + 主输出 DPS）。

    不依赖任何目标词（不猜「提升什么」）：基线与变体取同一口径。
    """
    import marginal_scan as ms
    from pob2_bridge import Bridge
    data = Path(data_dir) if data_dir else (HERE / "data")
    scan = Path(scan_dir) if scan_dir else ms.SCAN
    base = Bridge(data)
    if not base.check_gates().get("ok"):
        return [], list(variants or [])
    bp = {ws: (base.get_panel_by_weapon_set(ws).get("panel") or {}) for ws in (1, 2)}
    brows = base.get_dps_rows().get("rows") or []
    bmain = None
    for r in brows:
        if r.get("dps") is not None and (bmain is None or (r.get("dps") or 0) > (bmain.get("dps") or 0)):
            bmain = r
    out = []
    skipped = 0
    vmeta = {}
    if not scan.is_dir():
        return [], list(variants or [])
    for v in (variants or []):
        vmeta[v.get("id")] = {"kind": v.get("kind"), "slot": v.get("slot"), "x": v.get("x"),
                              "old": v.get("old"), "new": v.get("new"),
                              "conflict_key": conflict_key(v)}
    base_char = {}
    try:
        base_char = json.loads((data / "char_data.json").read_text(encoding="utf-8"))
    except Exception:
        base_char = {}
    for vd in sorted(scan.iterdir()):
        if not vd.is_dir() or not (vd / "pob2_output.json").is_file():
            continue
        # 归属校验：变体产物必须属于当前角色，否则跳过（跨角色污染会让差值完全失真）
        if base_char and not variant_belongs_to(vd, base_char):
            skipped += 1
            continue
        vb = Bridge(vd)
        vp = {ws: (vb.get_panel_by_weapon_set(ws).get("panel") or {}) for ws in (1, 2)}
        if not vp[1] and not vp[2]:
            continue
        pd = {}
        for ws in (1, 2):
            for k, v in (bp[ws] or {}).items():
                if isinstance(v, (int, float)) and isinstance(vp[ws].get(k), (int, float)):
                    d = vp[ws][k] - v
                    if abs(d) > 1e-9:
                        pd[k] = pd.get(k, 0) + d
        dps_delta = None
        if bmain is not None:
            for r in (vb.get_dps_rows().get("rows") or []):
                if r.get("group") == bmain.get("group") and r.get("weaponSet") == bmain.get("weaponSet"):
                    if r.get("dps") is not None:
                        dps_delta = round(r["dps"] - (bmain.get("dps") or 0), 2)
                    break
        out.append({"id": vd.name, "panel_delta": pd, "dps_delta": dps_delta,
                    "main_group": bmain.get("group") if bmain else None,
                    "main_skill": bmain.get("skill") if bmain else None,
                    "main_dps": bmain.get("dps") if bmain else None,
                    "conflict_key": (vmeta.get(vd.name) or {}).get("conflict_key"),
                    "meta": vmeta.get(vd.name)})
    if skipped:
        out.append({"id": "__skipped_foreign__", "panel_delta": {}, "dps_delta": None,
                    "skipped_foreign": skipped})
    return out, list(variants or [])


def solve(deltas, target_field=None, max_combos=5, pool_size=8):
    """在给定预算下给出建议。

    - 单件最优：该预算属性增益最大者（DPS 变化作为次要排序键）
    - 组合候选：只列组合，不估值（精确值需逐个跑 PoB2）
    """
    if not target_field:
        return {"ok": False, "reason": "未指定目标属性（target_field）"}
    cand = []
    for d in deltas:
        pd = d.get("panel_delta") or {}
        if target_field not in pd:
            continue
        cand.append({"id": d.get("id"), "target_delta": pd[target_field],
                     "dps_delta": d.get("dps_delta"), "panel_delta": pd,
                     "conflict_key": d.get("conflict_key"), "meta": d.get("meta")})
    positive = [c for c in cand if (c["target_delta"] or 0) > 0]
    positive.sort(key=lambda c: (-(c["target_delta"] or 0), -(c["dps_delta"] or 0)))
    # 剪枝：只用单件收益最高的前 pool_size 个进组合池（组合数 = C(n,2) 会爆炸）
    pool = positive[:max(2, pool_size)]
    combos = []
    conflicts_skipped = 0
    for a, b in itertools.combinations(pool, 2):
        ka, kb = a.get("conflict_key"), b.get("conflict_key")
        if ka and kb and ka == kb:
            # 同槽位（两个护符 / 同一颗珠宝）—— 同时应用没有意义（后者覆盖前者）
            conflicts_skipped += 1
            continue
        combos.append({"items": [a["id"], b["id"]],
                       "target_delta": (a["target_delta"] or 0) + (b["target_delta"] or 0),
                       "dps_delta_known": [a["dps_delta"], b["dps_delta"]]})
    combos.sort(key=lambda c: -(c["target_delta"] or 0))
    return {
        "ok": True,
        "target": {"field": target_field, "label": BUDGET_LABELS.get(target_field, target_field)},
        "single_best": positive[:5],
        "combos": combos[:max_combos],
        "pool_size": len(pool),
        "combos_skipped_same_slot": conflicts_skipped,
        "combos_total_considered": len(combos),
        "assumptions": [
            "单件数据来自扫描层已算好的变体产物（同一口径）",
            "组合只列候选，不估收益：两个变体同时改 DPS 不可简单相加",
            "属性上限见 poe2-dev/POE2-RULES.md（本项目不写死上限常量，故不做超限判定）",
        ],
        "note": "这是属性收益排序，不是预算分配；精确组合收益需逐个跑 PoB2 验证（本工具不猜）",
    }


def verify_combination(variant_ids, variants_by_id, base_char, data_dir=None, ws_groups=None,
                       scan_dir=None, max_items=2):
    """真正跑 PoB2 验证一个组合，给出**精确**结果（不是估算）。

    单件变体各自的效果不可简单相加（两件都改 DPS 时尤其如此），所以组合必须实跑。
    代价：每个组合要跑一次 PoB2（run_build + scan_all_dps），因此配合剪枝只验前几个。
    """
    import marginal_scan as ms
    from pob2_bridge import Bridge
    data = Path(data_dir) if data_dir else (HERE / "data")
    scan = Path(scan_dir) if scan_dir else ms.SCAN
    vs = []
    for vid in variant_ids:
        v = variants_by_id.get(vid)
        if v is None:
            return {"ok": False, "reason": "未知变体 id: %s" % vid}
        vs.append(v)
    if len(vs) > max_items:
        return {"ok": False, "reason": "一次最多验证 %d 个变体（收到 %d）" % (max_items, len(vs))}
    # 同槽位冲突检查（不能同时换两个护符）
    keys = [conflict_key(v) for v in vs]
    if len(set(keys)) != len(keys):
        return {"ok": False, "reason": "组合里有同槽位的变体（后者会覆盖前者），无意义"}
    cid = "combo_" + "_".join(sorted(v["id"] for v in vs))
    vdir = scan / cid
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / "char_data.json").write_text(
        json.dumps(ms.apply_variants(base_char, vs, {}), ensure_ascii=False), encoding="utf-8")
    for f in ("verify_all.json", "char_data_alignment.json"):
        src = data / f
        if src.is_file():
            (vdir / f).write_bytes(src.read_bytes())
    args = [ms.PY, str(HERE / "run_build.py"), "--char", str(vdir / "char_data.json"), "--out", str(vdir)]
    if ws_groups and ws_groups[0] is not None:
        args += ["--ws1-group", str(ws_groups[0])]
    if ws_groups and ws_groups[1] is not None:
        args += ["--ws2-group", str(ws_groups[1])]
    r1 = ms.run_cmd(args)
    if r1.returncode != 0:
        return {"ok": False, "reason": "run_build 失败: %s" % ((r1.stdout or "") + (r1.stderr or ""))[-200:]}
    r2 = ms.run_cmd([ms.PY, str(HERE / "scan_all_dps.py"), str(vdir / "char_data.json"), "--out", str(vdir)])
    if r2.returncode != 0:
        return {"ok": False, "reason": "scan_all_dps 失败: %s" % ((r2.stdout or "") + (r2.stderr or ""))[-200:]}
    base = Bridge(data)
    brows = base.get_dps_rows().get("rows") or []
    vrows = Bridge(vdir).get_dps_rows().get("rows") or []
    bmain = None
    for r in brows:
        if r.get("dps") is not None and (bmain is None or (r.get("dps") or 0) > (bmain.get("dps") or 0)):
            bmain = r
    vmain = None
    if bmain is not None:
        for r in vrows:
            if r.get("group") == bmain.get("group") and r.get("weaponSet") == bmain.get("weaponSet"):
                vmain = r
                break
    bp = {ws: (base.get_panel_by_weapon_set(ws).get("panel") or {}) for ws in (1, 2)}
    vp = {ws: (Bridge(vdir).get_panel_by_weapon_set(ws).get("panel") or {}) for ws in (1, 2)}
    pd = {}
    for ws in (1, 2):
        for k, v in (bp[ws] or {}).items():
            if isinstance(v, (int, float)) and isinstance(vp[ws].get(k), (int, float)):
                d = vp[ws][k] - v
                if abs(d) > 1e-9:
                    pd[k] = pd.get(k, 0) + d
    exact_dps = None
    if bmain is not None and vmain is not None and vmain.get("dps") is not None:
        exact_dps = round(vmain["dps"] - (bmain.get("dps") or 0), 2)
    return {"ok": True, "combination_id": cid, "items": [v["id"] for v in vs],
            "exact_dps_delta": exact_dps,
            "base_dps": bmain.get("dps") if bmain else None,
            "after_dps": vmain.get("dps") if vmain else None,
            "panel_delta": pd,
            "verified": "精确（PoB2 实跑）"}


if __name__ == "__main__":
    print(__doc__)
