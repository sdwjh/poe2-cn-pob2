#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PoB2 原生 breakdown 的解析层 -> 乘区表 + 缺口表。

★ 只用 PoB2 自己的数据与常量，不写死任何数值：
   乘区链 : Modules/CalcBreakdown.lua:20 multiChain 的字符串链
            "base" / "x N ^8(标签)" / "= N"
   伤害型 : Modules/CalcOffence.lua:210 的结构化表
            {source, base, inc="x N", more="x N", total}
   常量   : Modules/Data.lua:239 data.misc（MaxResistCap / ResistFloor /
            DeflectionChanceCap / BlockChanceCap / DodgeChanceCap ...）

用法：
    import pob2_facts; pob2_facts.parse_chain([...])
"""
import re


def parse_chain(lines):
    """把 PoB2 的乘区链字符串数组解析成结构化。

    例：['1555 ^8(base)', 'x 1.25 ^8(increased/reduced)', '= 1944']
      -> {'base': 1555, 'increased': 1.25, 'more': None, 'final': 1944, ...}
    """
    out = {"base": None, "increased": None, "more": None, "final": None,
           "other": [], "lines": list(lines or [])}
    for raw in (lines or []):
        s = str(raw).strip()
        if not s:
            continue
        if s.startswith("x "):
            m = re.search(r"x\s+([-\d.]+)", s)
            if not m:
                continue
            v = float(m.group(1))
            low = s.lower()
            if "increased" in low or "reduced" in low:
                out["increased"] = v
            elif "more" in low or "less" in low:
                out["more"] = v
            else:
                out["other"].append({"value": v, "label": s})
        elif s.startswith("="):
            m = re.search(r"=\s*([-\d.]+)", s)
            if m:
                out["final"] = float(m.group(1))
        elif out["base"] is None:
            m = re.match(r"^([-\d.]+)", s)
            if m:
                out["base"] = float(m.group(1))
    return out


def parse_kv_lines(lines):
    """解析 "标签: 数值" 形态的行（PoB2 的 breakdown 里大量使用）。

    例：['Life: 468', 'Total Pool: 4380'] -> {'Life': 468.0, 'Total Pool': 4380.0}
    """
    out = {}
    for raw in (lines or []):
        s = str(raw).strip()
        if ":" not in s:
            continue
        k, _sep, v = s.partition(":")
        v = v.strip()
        m = re.match(r"^([-\d.]+)", v)
        if m:
            out[k.strip()] = float(m.group(1))
    return out


def parse_damage_type(entry):
    """解析伤害类型的结构化乘区表（CalcOffence.lua:210）。

    entry: {source, base, inc, more, total, convSrc, convDst} 或字符串数组
    """
    if isinstance(entry, dict):
        d = dict(entry)
        for _k in ("inc", "more"):
            v = d.get(_k)
            if isinstance(v, str):
                m = re.search(r"x\s*([-\d.]+)", v)
                d[_k] = float(m.group(1)) if m else None
        return d
    # 字符串数组形态：Base damage: / ... / x N / = N
    d = {"source": None, "base": None, "inc": None, "more": None, "total": None,
         "converted_in": None, "converted_out": None, "lines": list(entry or [])}
    for raw in (entry or []):
        s = str(raw).strip()
        if s.startswith("Base damage:"):
            continue
        m = re.search(r"x\s*([-\d.]+)\s*\^8\((.*)\)", s)
        if m:
            v = float(m.group(1))
            lab = m.group(2).lower()
            if "base damage multiplier" in lab:
                d["base_mult"] = v
            elif "increased" in lab or "reduced" in lab:
                d["inc"] = v
            elif "more" in lab or "less" in lab:
                d["more"] = v
            elif "converted" in lab:
                d["conv_mult"] = v
            else:
                d.setdefault("other", []).append({"value": v, "label": s})
            continue
        m2 = re.search(r"=\s*([-\d.]+)", s)
        if m2 and d["total"] is None:
            d["total"] = float(m2.group(1))
            continue
        m3 = re.match(r"^([-\d.]+)\s*to\s*([-\d.]+)", s)
        if m3 and d["base"] is None:
            d["base"] = [float(m3.group(1)), float(m3.group(2))]
    return d


def zones_from_breakdown(bd, main_hand_key="MainHand"):
    """从原生 breakdown 抽乘区表。

    返回 {核心乘区: {...}, 伤害类型: {元素: {...}}, 有效伤害乘区: {...}}
    """
    bd = bd or {}
    core_keys = ["TotalDPS", "AverageHit", "CritChance", "Speed", "Duration", "GemLevel",
                 "Life", "EnergyShield", "Evasion", "Armour", "Mana", "Spirit", "Ward",
                 "CritMultiplier"]
    core = {}
    for k in core_keys:
        v = bd.get(k)
        if isinstance(v, list):
            core[k] = parse_chain(v)
        elif isinstance(v, dict) and isinstance(v.get("slots"), list):
            # 资源是 slots 形态：每槽 base/inc/more/total + item
            slots = []
            for s in v["slots"]:
                if not isinstance(s, dict):
                    continue
                item = s.get("item") or {}
                slots.append({"base": s.get("base"), "inc": s.get("inc"),
                               "more": s.get("more"), "total": s.get("total"),
                               "source": s.get("source"),
                               "item": item.get("baseName") if isinstance(item, dict) else None})
            core[k] = {"slots": slots}
    # 伤害类型（在 MainHand 下）
    mh = bd.get(main_hand_key) or {}
    dmg = {}
    if isinstance(mh, dict):
        for el in ("Physical", "Fire", "Cold", "Lightning", "Chaos"):
            v = mh.get(el)
            if isinstance(v, list):
                dmg[el] = parse_damage_type(v)
            elif isinstance(v, dict):
                dmg[el] = parse_damage_type(v)
    # 有效伤害乘区（抗性/穿透后）
    eff = {}
    if isinstance(mh, dict):
        for el in ("Physical", "Fire", "Cold", "Lightning", "Chaos"):
            v = mh.get(el + "EffMult")
            if isinstance(v, list):
                eff[el] = parse_chain(v)
    return {"core": core, "damageTypes": dmg, "effectiveDamage": eff}


def gaps_from_output(out, caps=None):
    """缺口表：全部来自 PoB2 原生 output / breakdown。

    caps: PoB2 的上限常量（由调用方从引擎读，见 load_caps）
    """
    caps = caps or {}
    o = out.get("outputAll") or {}
    bd = out.get("breakdown") or {}
    res = {"resists": {}, "survival": {}, "pools": {}, "defences": {}, "caps": {}}
    # ★ 抗性上限：优先用 **PoB2 breakdown 自己给的当前有效上限**
    #   （bd["FireResist"] = ['Min: -200%', 'Max: 80%', 'Total: 118%']）
    #   —— "Max: X%" 才是这个角色当前能达到的抗性天花板（受 75% 基础上限 +
    #   升华/装备加成影响），data.misc.MaxResistCap=90 只是全局硬上限。
    #   交叉验证：梯度表实测「+10% 火抗」的收益为 0，正对应 Fire 的 Max == current。
    max_res_fallback = caps.get("MaxResistCap")
    for el, key in (("Fire", "FireResist"), ("Cold", "ColdResist"),
                 ("Lightning", "LightningResist"), ("Chaos", "ChaosResist")):
        cur = o.get(key)
        if cur is None:
            continue
        cap = None
        floor_v = None
        total_v = None
        bdseg = bd.get(key)
        if isinstance(bdseg, list):
            for _l in bdseg:
                _s = str(_l).strip()
                if _s.startswith("Max:"):
                    _m = re.search(r"([-\d.]+)%", _s)
                    if _m:
                        cap = float(_m.group(1))
                elif _s.startswith("Min:"):
                    _m = re.search(r"([-\d.]+)%", _s)
                    if _m:
                        floor_v = float(_m.group(1))
                elif _s.startswith("Total:"):
                    _m = re.search(r"([-\d.]+)%", _s)
                    if _m:
                        total_v = float(_m.group(1))
        if cap is None:
            cap = max_res_fallback
        gap = None
        if cap is not None:
            gap = max(0.0, cap - cur)
        res["resists"][el] = {"current": cur, "cap": cap, "gap": gap,
                              "floor": floor_v, "total": total_v,
                              "full": bool(gap == 0) if gap is not None else None}
    # 已超上限的标记（PoB2 自己给：*ResistOverCap / Resist 段的 Min: -200%）
    over = {}
    for k, v in o.items():
        if "OverCap" in k and isinstance(v, (int, float)) and v > 0:
            over[k] = v
    res["overCap"] = over
    # 生存
    for k in ("TotalEHP", "EHPSurvivalTime", "TotalNumberOfHits",
             "SecondMinimalMaximumHitTaken"):
        if k in o:
            res["survival"][k] = o[k]
    # 抗命池（从 breakdown 的 *TotalPool 段）
    for el in ("Physical", "Fire", "Cold", "Lightning", "Chaos"):
        v = bd.get(el + "TotalPool")
        if isinstance(v, list):
            res["pools"][el] = parse_kv_lines(v)
    # 防御
    for k in ("Armour", "Evasion", "EnergyShield", "Ward", "Life", "Spirit"):
        if k in o:
            res["defences"][k] = o[k]
    # 上限类的实际值
    for k in ("DeflectChance", "BlockChance", "SpellBlockChance", "MeleeAvoidChance",
             "SpellAvoidChance", "ProjectileAvoidChance", "SpellDodgeChance"):
        if k in o:
            res["caps"][k] = o[k]
    return res


def load_caps(engine_dir=None):
    """从 PoB2 的 Modules/Data.lua 读 data.misc 的常量（不写死）。"""
    import os
    import re
    from pathlib import Path
    here = Path(__file__).resolve().parent
    eng = Path(engine_dir or os.environ.get("POE2_ENGINE_DIR")
                  or (here.parent / "poe2-engine" / "PoE2Game"))
    p = eng / "Modules" / "Data.lua"
    caps = {}
    if not p.is_file():
        return caps
    txt = p.read_text(encoding="utf-8", errors="replace")
    i = txt.find("data.misc = ")
    if i < 0:
        return caps
    chunk = txt[i:i + 6000]
    for m in re.finditer(r"(\w+)\s*=\s*([-\d.]+)\s*,", chunk):
        try:
            caps[m.group(1)] = float(m.group(2))
        except Exception:
            pass
    return caps