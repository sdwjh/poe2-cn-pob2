#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""结论层：把三张表（乘区 / 缺口 / 梯度）变成排序后的行动清单。

原则：
  1. 判断只依据实测数据与 PoB2 给的当前值/上限，不推算、不猜；
  2. 每条结论能自证：给出单位收益、当前状态、判定依据；
  3. 能提供它的词缀来自 ModParser 反查 + 我们的中英词缀词典；
  4. 不给潜在收益（需要知道具体能加多少，那是建议不是数据）。

用法：python poe2-kit/poe2_advice.py --data-dir <角色产物目录>
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

CURRENT_LOOKUP = {
    "inc_crit_chance": ("core", "CritChance", "final"),
    "inc_crit_multi": ("core", "CritMultiplier", "final"),
    "inc_speed": ("core", "Speed", "final"),
    "gem_level": ("core", "GemLevel", "final"),
}

# 维度 -> 该维度用的 ModFlag（PoE2 靠 flag 区分 melee/projectile/attack/spell/...）
DIM_FLAG = {
    "inc_melee_damage": "Melee",
    "inc_projectile_damage": "Projectile",
    "inc_attack_damage": "Attack",
    "inc_spell_damage": "Spell",
    "inc_hit_damage": "Hit",
    "inc_dot_damage": "Dot",
    "inc_ailment_damage": "Ailment",
}

RESIST_DIM_TO_EL = {
    "fire_res": "Fire",
    "cold_res": "Cold",
    "lightning_res": "Lightning",
    "chaos_res": "Chaos",
}


def _dig(obj, path):
    for k in path:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(k)
        if obj is None:
            return None
    return obj


def _affix_matches_tag(affix, tag):
    """词缀措辞是否与 mod 类型（BASE/INC/MORE）相符。

    ★ 我们测的维度都是「越高越好」的，所以：
      INC  只认 increased（reduced 是反向的，不算"提升"）
      MORE 只认 more（less 同理）
      BASE 排除四类乘区措辞（只留固定值）
    """
    s = (affix or "").lower()
    if tag == "MORE":
        return ("more" in s) and ("less" not in s)
    if tag == "INC":
        return ("increased" in s) and ("reduced" not in s)
    return not any(w in s for w in ("increased", "reduced", "more", "less"))


def _unit_label(dim, unit):
    """单位标签：每 1 级 / 每 1% / 每 1 点 …"""
    if dim == "gem_level":
        return "每 1 级"
    u = unit or 1
    if u == 10:
        return "每 1%"
    return "每 1 点"


def _source_of(dim):
    """该维度的来源类型（具体位置属于建议，不属于数据）。"""
    if dim == "gem_level":
        return "技能/辅助宝石等级"
    if dim.endswith("_res"):
        return "装备词缀 / 天赋 / 珠宝（抗性）"
    if dim.startswith("inc_") or dim.startswith("flat_"):
        return "装备词缀 / 天赋 / 珠宝"
    return "装备 / 天赋 / 技能"


def load_affix_index():
    """stat -> [{kw, flag, affix, cn}]（ModParser 反查 + 中英词缀词典）。"""
    p = HERE / "data" / "stat_affix_index.json"
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _current_of(dim, card):
    """该维度的当前值与上限（只从 fact_card 的实测数据取）。"""
    g = card.get("gaps") or {}
    el = RESIST_DIM_TO_EL.get(dim)
    if el and (g.get("resists") or {}).get(el):
        r = g["resists"][el]
        return {"current": r.get("current"), "cap": r.get("cap"),
                "gap": r.get("gap"), "full": r.get("full"),
                "total": r.get("total")}
    p = CURRENT_LOOKUP.get(dim)
    if p:
        v = _dig(card.get("zones") or {}, ("core",) + p[:-1])
        if isinstance(v, dict) and v.get(p[-1]) is not None:
            return {"current": v.get(p[-1])}
    return {}


def build(card):
    grad = (card.get("gradient") or {}).get("results") or []
    dims = {d["id"]: d for d in ((card.get("gradient") or {}).get("dims") or [])}
    affix = load_affix_index()
    actions = []
    for r in grad:
        did = r.get("id")
        d = dims.get(did) or {}
        dps = r.get("CombinedDPSPerUnit") or 0.0
        ehp = r.get("TotalEHPPerUnit") or 0.0
        cur = _current_of(did, card)
        verdict = "有效"
        reason = "实测：每 1 单位 ΔDPS %s / ΔEHP %s" % (round(dps, 4), round(ehp, 4))
        if dps == 0 and ehp == 0:
            verdict = "已满" if cur.get("full") else "无效"
            if cur.get("full"):
                reason = "已达 PoB2 给出的有效上限（当前 %s / 上限 %s），投入没有收益" % (cur.get("current"), cur.get("cap"))
            else:
                reason = "实测投入无收益（该维度对当前构筑不生效）"
        elif cur.get("full"):
            verdict = "已满"
            reason = "当前 %s 已达有效上限 %s" % (cur.get("current"), cur.get("cap"))
        stat = r.get("stat")
        tag = r.get("tag")
        affs = []
        _want = DIM_FLAG.get(did)
        for a in (affix.get(stat) or []):
            # ★ flag 要与维度一致：inc_projectile_damage 只认 ModFlag.Projectile 的词缀，
            #   inc_damage（无 flag）只认无 flag 的通用词缀。
            if (a.get("flag") or None) != (_want or None):
                continue
            if not _affix_matches_tag(a.get("affix") or "", tag):
                continue
            affs.append({"keyword": a.get("kw"), "flag": a.get("flag"),
                        "en": a.get("affix"), "cn": a.get("cn")})
            if len(affs) >= 4:
                break
        # ★ 来源标签按【实际找到的装备词缀】给，不硬编码：
        #   没有对应词缀的维度（PoE2 的通用增伤多来自天赋/技能）就说清楚，
        #   避免把「装备词缀 / 天赋 / 珠宝」当成都有装备词缀。
        _src = _source_of(did)
        if did != "gem_level":
            if affs:
                _src = "装备词缀（%d 条）+ 天赋 / 珠宝" % len(affs)
            else:
                _src = "天赋 / 技能 / 雕纹（该维度无对应装备词缀）"
        actions.append({"dim": did, "group": d.get("group"), "note": d.get("note"),
                        "unit": r.get("unit"),
                        "unitLabel": _unit_label(did, r.get("unit")),
                         "source": _src,
                        "dpsPerUnit": dps, "ehpPerUnit": ehp,
                        "current": cur, "verdict": verdict, "reason": reason,
                        "affixes": affs})
    # 排序：先按组（组的顺序 = 玩家关心的顺序），组内按 DPS 收益，再按 EHP 收益；
    # 无效/已满的沉底（但保留在末尾，方便核对「哪些不用管」）。
    _order = {"技能等级": 0, "伤害乘区": 1, "资源生存": 2, "消耗效率": 3, "抗性": 4}

    def _key(a):
        live = 0 if a["verdict"] in ("无效", "已满") else 1
        return (-live, _order.get(a.get("group"), 9),
                -max(a["dpsPerUnit"], 0), -a["ehpPerUnit"])
    actions.sort(key=_key)
    for i, a in enumerate(actions):
        a["rank"] = i + 1
    return {"actions": actions,
            "live": [a for a in actions if a["verdict"] == "有效"],
            "capped": [a for a in actions if a["verdict"] == "已满"],
            "inert": [a for a in actions if a["verdict"] == "无效"]}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    cp = dd / "fact_card.json"
    if not cp.is_file():
        print("找不到 fact_card.json（先跑 make_fact_card.py）")
        return 1
    card = json.loads(cp.read_text(encoding="utf-8"))
    adv = build(card)
    print("=" * 100)
    print("行动清单（全部依据实测数据）  有效 %d / 已满 %d / 无效 %d"
          % (len(adv["live"]), len(adv["capped"]), len(adv["inert"])))
    print("  ★ 「单位」列说明这一行的收益按什么单位算；不同组的单位不同，不可跨组比数值")
    print("-" * 100)
    _cur = None
    for x in adv["actions"]:
        if x["group"] != _cur:
            _cur = x["group"]
            print("  【" + str(_cur) + "】")
        print("  %-3s %-22s %-6s %-9s %12.4f %12.4f  %s" % (
            x["rank"], str(x["dim"])[:22], x["verdict"], str(x.get("unitLabel") or "")[:9],
            x["dpsPerUnit"], x["ehpPerUnit"], str(x["reason"])[:40]))
    if adv["live"]:
        print("")
        print("前 3 条的可用词缀（ModParser 反查 + 中英词缀词典）：")
        for x in adv["live"][:3]:
            print("  " + x["dim"] + "  [" + str(x.get("source") or "") + "]")
            for af in x["affixes"][:3]:
                print("      %-36s %s" % (str(af["en"])[:36], af["cn"]))
    if a.json:
        print(json.dumps(adv, ensure_ascii=False, indent=1))
    if a.out:
        Path(a.out).write_text(json.dumps(adv, ensure_ascii=False, indent=1), encoding="utf-8")
        print("")
        print("已写 " + a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())