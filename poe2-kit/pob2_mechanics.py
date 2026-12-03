#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""机制识别：把 PoB2 数据里的**特征**标注成机制。

★ 边界（不可越过）：
   1. **只标注 PoB2 数据里确实存在的特征** —— 不推断"它没有这个机制"；
   2. 每条标注都**引用具体数字**（来自 PoB2 的输出），可自证；
   3. 不做"这个角色是什么流派"的推断 —— 只说「数据里有这个特征」。

数据来源（全部是 PoB2 原生输出）：
   Mote 计数      : output.moteFacts（ModProperty 的 Mote 计数变量）
   抗命池构成      : breakdown.<元素>TotalPool（Life / Mana through MoM / ES / Ward / Total）
   武器组         : output.groupFacts[].boundWeaponSet（ws1 / ws2 / both）
   异常           : breakdown.MainHand.{Ignite,Chill,Shock}*（有该段 = 有对应异常）
   偏转/格挡/闪避 : output.DeflectChance / BlockChance / *AvoidChance
   保留           : output.SpiritReserved / ManaReserved / ReservationDPS
   偷取/回报      : output.LifeLeechRate / LifeRecoup / EnergyShieldRecoup

用法：
    python poe2-kit/pob2_mechanics.py --data-dir <角色产物目录>
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()


def _num(v):
    try:
        return float(v)
    except Exception:
        return None


def _pool(bd, el="Physical"):
    """抗命池构成 -> {标签: 数值}。"""
    seg = bd.get(el + "TotalPool")
    out = {}
    if isinstance(seg, list):
        for line in seg:
            s = str(line).strip()
            if ":" not in s:
                continue
            k, _sep, v = s.partition(":")
            n = _num(v.strip().split()[0]) if v.strip() else None
            if n is not None:
                out[k.strip()] = n
    return out


def detect(out):
    """从 PoB2 输出里抽机制特征。"""
    bd = out.get("breakdown") or {}
    all_ = out.get("outputAll") or {}
    mh = bd.get("MainHand") or {}
    mechs = []

    # 1) Mote 供能（output.moteFacts 里有 Mote 计数变量）
    mf = out.get("moteFacts") or []
    mote_vars = set()
    for m in mf:
        for v in (m.get("vars") or []):
            if "Mote" in str(v):
                mote_vars.add(str(v))
    pool = _pool(bd)
    mom = pool.get("Mana through MoM")
    if mote_vars or (mom or 0) > 0:
        mechs.append({
            "id": "mote",
            "name": "Mote 供能（生命/魔力转 Mote）",
            "evidence": ([
                {"source": "output.moteFacts", "detail": "%d 个技能组有 Mote 计数" % len(mf)},
            ] if mf else []) + ([
                {"source": "breakdown.TotalPool", "detail": "Mana through MoM: %s" % mom},
            ] if mom else []),
            "values": {"manaThroughMoM": mom, "moteGroups": len(mf)},
        })

    # 2) 护盾流（抗命池里 ES 占比）
    es = pool.get("Non-bypassed Energy Shield")
    total = pool.get("Total Pool")
    # ★ 只在**确实有护盾承伤**时标注（es > 0）；ES=0 的角色不标（不推断"它没有"，
    #   只是这个特征不成立）。
    if es is not None and es > 0:
        pct = (100.0 * es / total) if total else None
        mechs.append({
            "id": "energy_shield",
            "name": "护盾承伤",
            "evidence": [{"source": "breakdown.TotalPool",
                          "detail": "Non-bypassed Energy Shield: %s / Total Pool: %s%s"
                                    % (es, total, ("（%.1f%%）" % pct) if pct is not None else "")}],
            "values": {"energyShield": es, "totalPool": total, "esSharePct": pct},
        })

    # 3) 结界（Ward）
    ward = pool.get("Runic Ward")
    if ward is not None and ward > 0:
        mechs.append({
            "id": "ward",
            "name": "符文结界",
            "evidence": [{"source": "breakdown.TotalPool", "detail": "Runic Ward: %s" % ward}],
            "values": {"ward": ward},
        })

    # 4) 双武器组
    ws = set()
    for g in (out.get("groupFacts") or []):
        v = g.get("boundWeaponSet")
        if v:
            ws.add(v)
    if "ws1" in ws and "ws2" in ws:
        mechs.append({
            "id": "dual_weapon_set",
            "name": "双武器组",
            "evidence": [{"source": "output.groupFacts",
                          "detail": "技能组绑定到 ws1 与 ws2（当前 build 支持切替）"}],
            "values": {"weaponSets": sorted(ws)},
        })

    # 5) 异常流（MainHand 里有对应段）
    for fam, cn in (("Ignite", "点燃"), ("Chill", "冰缓"), ("Shock", "感电")):
        seg = mh.get(fam + "DPS")
        dps = None
        if isinstance(seg, list):
            for line in seg:
                s = str(line)
                if s.startswith("="):
                    n = _num(s[1:].strip().split()[0])
                    if n is not None:
                        dps = n
        if isinstance(seg, list) and seg:
            mechs.append({
                "id": "ailment_" + fam.lower(),
                "name": cn + "异常",
                "evidence": [{"source": "breakdown.MainHand.%sDPS" % fam,
                              "detail": ("DPS %s" % dps) if dps is not None else "有该段"}],
                "values": {"dps": dps},
            })

    # 6) 偏转 / 格挡 / 闪避
    for k, nm in (("DeflectChance", "偏转"), ("BlockChance", "格挡"),
                  ("MeleeAvoidChance", "近战闪避"), ("SpellAvoidChance", "法术闪避")):
        v = all_.get(k)
        if v is not None and v > 0:
            mechs.append({
                "id": k.lower(),
                "name": nm,
                "evidence": [{"source": "output.%s" % k, "detail": "%s: %s" % (nm, v)}],
                "values": {k: v},
            })

    # 7) 保留（精魂/魔力）
    for k, nm in (("SpiritReserved", "精魂保留"), ("ManaReserved", "魔力保留")):
        v = all_.get(k)
        if v is not None and v > 0:
            mechs.append({
                "id": "reserved_" + k.lower(),
                "name": nm,
                "evidence": [{"source": "output.%s" % k, "detail": "%s: %s" % (nm, v)}],
                "values": {k: v},
            })

    # 8) 偷取 / 回报
    for k, nm in (("LifeLeechRate", "生命偷取"), ("LifeRecoup", "生命回报"),
                  ("EnergyShieldRecoup", "护盾回报")):
        v = all_.get(k)
        if v is not None and v > 0:
            mechs.append({
                "id": k.lower(),
                "name": nm,
                "evidence": [{"source": "output.%s" % k, "detail": "%s: %s" % (nm, v)}],
                "values": {k: v},
            })

    return mechs


def build(data_dir):
    """产出机制标注。"""
    dd = Path(data_dir)
    p = dd / "pob2_output.json"
    if not p.is_file():
        return {"ok": False, "reason": "找不到 pob2_output.json: %s" % p}
    out = json.loads(p.read_text(encoding="utf-8"))
    mechs = detect(out)
    return {"ok": True, "source": "PoB2 原生输出（不推断）", "mechanics": mechs,
            "count": len(mechs)}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else DATA
    r = build(dd)
    if not r.get("ok"):
        print(r.get("reason"))
        return 1
    print("=" * 84)
    print("机制标注（PoB2 原生数据，每条都引用具体数字）  共 %d 条" % r["count"])
    print("-" * 84)
    for m in r["mechanics"]:
        print("  [%s] %s" % (m["id"], m["name"]))
        for e in m["evidence"]:
            print("       %s -> %s" % (e["source"], e["detail"]))
    if a.out:
        Path(a.out).write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        print("\n已写 " + a.out)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
