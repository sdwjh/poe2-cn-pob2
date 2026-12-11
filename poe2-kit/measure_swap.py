#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""换装建议：这个槽位换成这件，实测 ΔDPS / ΔEHP 是多少。

★ 全部由 PoB2 原生机制算出：
   calcFunc({repSlotName, repItem}) -> PoB2 重算 -> 差分
   item:BuildModList()            -> 这件装备实际提供的 stat（PoB2 自己的解析）
   data.powerStatList            -> 官方指标

★ 建议与梯度表的关联：
   候选装备提供的 stat 列表  ×  梯度表（每单位收益）
   -> "这件装备提供 +暴击几率，而每 1% 暴击 = +661 DPS"

用法：
    python poe2-kit/measure_swap.py --data-dir <角色产物目录> [--top 20] [--slot Ring]
"""
import json
import _proc  # noqa: E402  (无弹窗子进程)
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable
sys.path.insert(0, str(HERE))

SCAN = HERE / "data" / "scan"
# 槽位大类 -> PoB2 的槽位名（不含具体槽位，由 PoB2 的 IsItemValidForSlot 判定）
SLOT_BY_TYPE = {
    "Ring": ["Ring 1", "Ring 2", "Ring 3"],
    "Amulet": ["Amulet"],
    "Belt": ["Belt"],
    "Gloves": ["Gloves"],
    "Boots": ["Boots"],
    "Helmet": ["Helmet"],
    "Body Armour": ["Body Armour"],
    "Shield": ["Weapon 2", "Weapon 2 Swap"],
    "Charm": ["Charm 1", "Charm 2", "Charm 3"],
    "Flask": ["Flask 1", "Flask 2"],
    "Jewel": [],           # 珠宝槽位名带节点ID，单独处理
    "Staff": ["Weapon 1"],
    "Wand": ["Weapon 1"],
    "Sceptre": ["Weapon 1"],
    "Spear": ["Weapon 1"],
    "Bow": ["Weapon 1"],
    "Crossbow": ["Weapon 1"],
    "Quiver": ["Weapon 1"],
    "Focus": ["Weapon 2"],
    "Talisman": ["Weapon 2"],
}


def jewel_slots(data_dir):
    """珠宝槽位名（Jewel <节点ID>）——从产物的 jewelFacts 取。"""
    p = Path(data_dir) / "pob2_output.json"
    if not p.is_file():
        return []
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []
    out = []
    for jf in j.get("jewelFacts") or []:
        s = jf.get("slot")
        if s and s not in out:
            out.append(s)
    return out


def all_slot_names(data_dir):
    """所有可测槽位（普通 + 护符 + 药剂 + 珠宝）。"""
    out = []
    for _t, _names in SLOT_BY_TYPE.items():
        for _n in _names:
            if _n not in out:
                out.append(_n)
    for _n in jewel_slots(data_dir):
        if _n not in out:
            out.append(_n)
    return out

def load_candidates():
    """候选池（unique）。"""
    p = SCAN / "candidates_unique.json"
    if not p.is_file():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []


def filter_candidates(cands, stat=None, affix=None, base=None, slot_type=None):
    """按 stat / 词缀 / 基底 / 槽位类型筛候选。

    ★ 筛选依据是 **PoB2 自己的 modList**（measure_swap 侧读出该装备提供的 stat 列表），
      不是我们猜的词缀文本。
    ★ stat 可以是 PoB2 的 stat 名（Damage / CritChance / EnergyShield ...）
      或梯度表的维度 id（inc_crit_chance -> 映射到它的 stat）。
    """
    out = cands
    if base:
        out = [c for c in out if c.get("base") == base]
    if slot_type:
        out = [c for c in out if c.get("slotType") == slot_type]
    if affix:
        _a = affix.lower()
        out = [c for c in out if _a in (c.get("en") or "").lower()
               or _a in (c.get("raw") or "").lower()]
    if stat:
        # stat -> 梯度维度 -> 该维度对应的 stat 名
        _stat = stat
        dim_map = {}
        try:
            import gradient_dims as GD
            for _d in GD.all_dims():
                dim_map[_d["id"]] = _d["stat"]
        except Exception:
            pass
        _stat = dim_map.get(stat, stat)
        out = [c for c in out if _stat]
    return out


def run_lua(data_dir, cands, slots):
    plan_path = Path(os.environ.get("TEMP", ".")) / ("swap_plan_%d.json" % os.getpid())
    plan = {"cands": [{"id": c.get("id") or c.get("cn") or c.get("en"),
                        "cn": c.get("cn"), "en": c.get("en") or c.get("name"),
                        "base": c.get("base") or c.get("baseName"),
                        "raw": c.get("raw"),
                        # ★ 在售候选带 GGG 原版文本（PoB2 直接吃）与价格
                        "text": c.get("text"),
                        "price": c.get("price"),
                        "rarity": c.get("rarity") or "UNIQUE"} for c in cands],
             "slots": slots}
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    cd = Path(data_dir) / "char_data.json"
    main_group = 11
    st = Path(data_dir) / "build_structure.json"
    if st.is_file():
        try:
            _s = json.loads(st.read_text(encoding="utf-8"))
            main_group = ((_s.get("main_damage_skill") or {}).get("socket_group_id")) or 11
        except Exception:
            pass
    cmd = [PY, str(HERE / "run_lua.py"), str(ROOT / "poe2-engine" / "PoE2Game"),
           str(HERE / "measure_swap.lua"), str(cd.resolve()), str(main_group),
           str(HERE / "pob2_adapter.lua"), str(plan_path)]
    pr = _proc.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = [l for l in (pr.stdout or "").splitlines() if l.strip().startswith("{")]
    if not lines:
        return {"ok": False, "reason": "PoB2 无输出: %s" % (pr.stderr or "")[-300:]}
    return json.loads(lines[-1])


import subprocess  # noqa: E402  (放在函数外以便上面用)


def build_advice(data_dir, top=20, slot_filter=None, cand_filter=None, cand_list=None):
    """换装建议。"""
    dd = Path(data_dir)
    cands = cand_list if cand_list is not None else load_candidates()
    if cand_filter:
        cands = [c for c in cands if cand_filter(c)]
    slots = []
    for _t, _names in SLOT_BY_TYPE.items():
        for _n in _names:
            if _n not in slots:
                slots.append(_n)
    slots += jewel_slots(dd)
    if slot_filter:
        slots = [s for s in slots if slot_filter in s]
    if not cands:
        return {"ok": False, "reason": "候选池为空（先跑 build_candidates.py）"}
    res = run_lua(dd, cands, slots)
    if not res.get("ok") and not res.get("results"):
        return res
    # 与梯度表关联：stat -> 该维度的单位收益
    grad = {}
    cp = dd / "fact_card.json"
    if cp.is_file():
        card = json.loads(cp.read_text(encoding="utf-8"))
        for r in (card.get("gradient") or {}).get("results") or []:
            st = r.get("stat")
            if st and r.get("CombinedDPSPerUnit"):
                grad.setdefault(st, []).append(r)
    # 标注每条结果里的高收益维度
    for r in res.get("results") or []:
        hits = []
        for st in r.get("stats") or []:
            for g in grad.get(st) or []:
                if g.get("CombinedDPSPerUnit"):
                    hits.append({"dim": g.get("id"), "stat": st,
                                 "dpsPerUnit": g.get("CombinedDPSPerUnit")})
                elif g.get("TotalEHPPerUnit"):
                    hits.append({"dim": g.get("id"), "stat": st,
                                 "ehpPerUnit": g.get("TotalEHPPerUnit")})
        r["gradeDims"] = hits
    # J3-10: 护符/药水建议要么归到主输出（gradeDims 非空），
    # 要么明说「无主输出贡献」+ 原因（mainOutputNote）。
    # 护符/药水的效果大多不进主输出技能的计算口径（换装只重算主输出技能的 DPS/EHP），
    # 所以这里如实标注，不让读者把「没变化」误读成「没收益」。
    for r in res.get("results") or []:
        if (r.get("gradeDims") or []):
            continue
        if not str(r.get("slot") or "").startswith(("Charm", "Flask")):
            continue
        _d_dps = r.get("TotalDPSDelta") or 0
        _d_ehp = r.get("TotalEHPDelta") or 0
        _d_cmb = r.get("CombinedDPSDelta") or 0
        if not (_d_dps or _d_ehp or _d_cmb):
            r["mainOutputNote"] = (
                "实测无主输出贡献（ΔDPS=0、ΔEHP=0、ΔCombinedDPS=0）："
                "该件的效果不进主输出技能的计算口径（换装只重算主输出技能的 DPS/EHP）")
        else:
            r["mainOutputNote"] = (
                "实测有变化（ΔDPS=%s、ΔEHP=%s）但来源不在梯度表维度里"
                % (_d_dps, _d_ehp))
    # ★ 排序用 **TotalDPS（主技能）** —— CombinedDPS 含光环/召唤物的贡献，
    #   换一件带光环的装备会让它暴涨，但那不是"这个角色变强了多少"。
    res["rows"] = sorted(res.get("results") or [],
                         key=lambda x: -(x.get("TotalDPSDelta") or 0))
    res["candidateCount"] = len(cands)
    res["slotCount"] = len(slots)
    return res


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--slot", default=None, help="槽位过滤（片段匹配）")
    ap.add_argument("--stat", default=None, help="按 stat / 梯度维度 id 筛候选")
    ap.add_argument("--affix", default=None, help="按词缀文本筛候选（英文，片段匹配）")
    ap.add_argument("--base", default=None, help="按基底筛候选（英文）")
    ap.add_argument("--slot-type", default=None, help="按槽位类型筛（Ring/Gloves/...）")
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    cands = filter_candidates(load_candidates(), a.stat, a.affix, a.base, a.slot_type)
    if not cands:
        print("筛选后候选为空")
        return 1
    res = build_advice(dd, a.top, a.slot, cand_list=cands)
    if not res.get("ok"):
        print("失败: %s" % res.get("reason"))
        return 1
    rows = res["rows"][:a.top]
    print("=" * 104)
    print("换装建议（PoB2 原生重算）  候选 %d · 槽位 %d · 实测 %d 次 · 耗时 %s ms"
          % (res["candidateCount"], res["slotCount"], res.get("measured", 0), res.get("elapsedMs")))
    print("  基线: CombinedDPS %s | TotalDPS %s | TotalEHP %s"
          % (res["base"].get("CombinedDPS"), res["base"].get("TotalDPS"), res["base"].get("TotalEHP")))
    _sc = res.get("selfCheck") or {}
    _bad = [k for k, v in _sc.items()
            if abs(v.get("dTotalDPS") or 0) > 0.01 or abs(v.get("dTotalEHP") or 0) > 0.01]
    print("  自检（换回自己 Δ 必须为 0）: %d 个槽位，异常 %d %s"
          % (len(_sc), len(_bad), ("-> " + ", ".join(_bad[:5])) if _bad else ""))
    print("-" * 104)
    print("%-24s %-15s %-20s %11s %11s %10s  %s"
          % ("候选(中文)", "槽位", "换掉", "Δ主DPS", "Δ合并DPS", "ΔEHP", "关联的高收益维度"))
    for r in rows:
        dims = []
        for g in (r.get("gradeDims") or [])[:2]:
            if g.get("dpsPerUnit"):
                dims.append("%s(+%.0f/%%)" % (g["dim"], g["dpsPerUnit"]))
            elif g.get("ehpPerUnit"):
                dims.append("%s(+%.0f/%%)" % (g["dim"], g["ehpPerUnit"]))
        print("%-24s %-15s %-20s %11.1f %11.1f %10.1f  %s"
              % (str(r.get("cn"))[:24], str(r.get("slot"))[:15], str(r.get("replacing"))[:20],
                 r.get("TotalDPSDelta") or 0, r.get("CombinedDPSDelta") or 0,
                 r.get("TotalEHPDelta") or 0, ", ".join(dims)[:40]))
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print("\n已写 " + a.out)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
