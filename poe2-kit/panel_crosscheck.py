#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""面板交叉验证：PoB2 算出的面板 vs 国服 API 返回的面板。

这是"单个角色跑得准"的**直接证据**：前面的 G3 闸门验的是"转换后的词缀数值
与国服原值一致"，但那只是中间量 —— 没有任何检查保证**最终面板**与国服一致。

数据来源：
  国服侧：样本目录的 GetPanelAttr.json（腾讯 API 原始返回）
  PoB2 侧：产物 panels.ws1 / panels.ws2（PoB2 自己算出的面板）

口径提醒（重要，不能一刀切判"不一致"）：
  - 单武器组角色：PoB2 的 ws1 面板应当与国服面板一致（可逐字段核对）；
  - 双武器组角色：PoB2 的面板是"两套武器合并进同一环境"的口径（issue #510），
    与国服"当前生效的一套"本就不该相等 —— 这种情况只记录事实，不判失败；
  - 护盾/精魂等受"预留"影响的字段，PoB2 与国服的计算口径也可能不同。
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# 国服 GetPanelAttr 的字段 -> PoB2 面板字段
FIELD_MAP = {
    "life": "life",
    "energy_shield": "energyShield",
    "mana": "mana",
    "spirit": "spirit",
    "armour": "armour",
    "evasion_rating": "evasion",
    "fire_resistance": "fireResist",
    "cold_resistance": "coldResist",
    "lightning_resistance": "lightningResist",
    "chaos_resistance": "chaosResist",
    "strength": "str",
    "intelligence": "int",
    "dexterity": "dex",
}

LABELS = {
    "life": "生命", "energyShield": "能量护盾", "mana": "魔力", "spirit": "精魂",
    "armour": "护甲", "evasion": "闪避", "fireResist": "火抗", "coldResist": "冷抗",
    "lightningResist": "雷抗", "chaosResist": "混沌抗",
    "str": "力量", "int": "智力", "dex": "敏捷",
}

# 相对容差：PoB2 与国服的舍入/公式差异
TOL = {
    "evasion": 0.01,      # 闪避的舍入/上限处理
    "fireResist": 0.01, "coldResist": 0.01,
    "lightningResist": 0.01, "chaosResist": 0.01,
}


def _num(v):
    """数值解析：容忍 "69%" / "1,234" / "+5" 这类写法。"""
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "").replace("%", "").replace("+", "")
    try:
        return float(s)
    except Exception:
        return None
        return None




# ★ 乘区链的适用范围（实测）：
#   CalcDefence.lua:96 的公式
#     output[res] = (base+extra) * (1+inc/100) * more + total
#   只对**单一 base 汇总**的资源成立：Life / Mana / Spirit。
#   Armour / Evasion / EnergyShield 走 resourceList 的【分槽 basePerSlot + globalBase】
#   逻辑（CalcDefence.lua:1356-1363），不能用这个简化式 —— 实测算出的值与面板不符。
#   所以这三项的"来源构成"仍可用（来自 mod 列表），但"乘区链"不可用。
CHAIN_FORMULA_OK = ("Life", "Mana", "Spirit")
CHAIN_FORMULA_BAD = ("Armour", "Evasion", "EnergyShield")

# 已知上限（出处：poe2-dev/POE2-RULES.md §1.1，全抗上限 75%）
FIELD_CAPS = {"fireResist": 75.0, "coldResist": 75.0, "lightningResist": 75.0, "chaosResist": 75.0}


# ★ 字段级归因（实测得出，不写死任何角色的结论）：
#   每条都是「受控实验 + 交叉验证」的结果，证据写在注释里。
#   按边界：PoB2 侧的口径/模型问题**只标注不补偿**。
FIELD_ATTRIBUTION = {
    "fireResist": (
        "火焰净化光环的抗性取值差异（PoB2 侧）。"
        "实测：PoB2 的 mods 里有 BASE 49 来源于 Skill:PurityOfFirePlayer（火焰净化光环）；"
        "受控实验（逐级扫描 L1..L20）得光环值 = 30 + 有效等级，"
        "而 PoB2 技能表 Data/Skills/act_int.lua 的 statSets[1].levels[L] = 22+(L-1)，"
        "即 PoB2 认定的有效等级比喂进去的高 9；"
        "交叉验证：冰抗/电抗与国服完全一致（53/73），说明其余来源都对，"
        "差异只在「只有火才有」的火焰净化光环上。"
        "排除我们喂错：去掉装备词缀/装备基底隐含/天赋/升华/辅助宝石/获得技能/珠宝里的"
        "全部技能等级来源后，光环值均不变（仍 49）=> +9 来自 PoB2 内部，不在我们的数据里。"),
}


def over_cap_note(field, pob2_value):
    """若 PoB2 的面板值超过该字段的已知上限，说明它很可能是「上限前的最大值」
    而不是国服口径的「实际值」—— 这是口径差异，不是数值算错。"""
    cap = FIELD_CAPS.get(field)
    if cap is not None and isinstance(pob2_value, (int, float)) and pob2_value > cap:
        return ("PoB2 值 %s 超过该属性上限 %s —— 该字段很可能是「上限前最大值」"
                "而非国服口径的「实际值」，属口径差异（出处 POE2-RULES.md §1.1）"
                % (pob2_value, cap))
    return None
# ★ 国服面板的**分级来源**（见 poe2-dev/FORMULA.md 第 0 节）：
#     A 级 = GetRoleKeyData.json（游戏连接原值，唯一验收基准）
#     B 级 = GetPanelAttr.json（腾讯面板；只有 estimated_* 字段是算出来的，
#             estimated_evasion_chance / estimated_physical_damage_reduction
#             **不在** FIELD_MAP 里，不会被采用）
#   实测两个端点的共同字段完全一致；闪避/护甲只有 GetPanelAttr 有（非 estimated）。
#   => 下面按 A 级优先取，并**逐字段记录来源**，让「这个数字从哪来」一眼可见。
CN_SOURCE_A = "A: GetRoleKeyData"
CN_SOURCE_B = "B: GetPanelAttr"


def _cn_from_keydata(data):
    """从 GetRoleKeyData.json 的 data 里取面板字段。"""
    out = {}
    if not isinstance(data, dict):
        return out
    for _k, _v in (("life", data.get("life")), ("mana", data.get("mana")),
                   ("spirit", data.get("spirit"))):
        _n = _num(_v)
        if _n is not None:
            out[_k] = _n
    _ab = data.get("abilities") or {}
    for _cn, _pob in (("strength", "str"), ("intelligence", "int"), ("dexterity", "dex")):
        _n = _num(_ab.get(_cn))
        if _n is not None:
            out[_pob] = _n
    _ra = data.get("resist_attr") or {}
    for _cn, _pob in (("fire_resistance", "fireResist"), ("cold_resistance", "coldResist"),
                      ("lightning_resistance", "lightningResist"),
                      ("chaos_resistance", "chaosResist")):
        _n = _num(_ra.get(_cn))
        if _n is not None:
            out[_pob] = _n
    # ★ defense_attr 的 name 会告诉它是**哪个**属性 —— 不能写死：
    #   char1 是「能量护盾」（3639），char2 是「闪避值」（16835）。
    #   写死成 energyShield 会让 char2 的能量护盾错成 16835（假偏差 16265）。
    _da = data.get("defense_attr") or {}
    _n = _num(_da.get("value"))
    _dn = str(_da.get("name") or "")
    if _n is not None and _dn:
        _key = None
        for _cn_name, _pob_key in (("能量护盾", "energyShield"), ("护盾", "energyShield"),
                                    ("闪避值", "evasion"), ("闪避", "evasion"),
                                    ("护甲值", "armour"), ("护甲", "armour")):
            if _cn_name in _dn:
                _key = _pob_key
                break
        # 认不出名字就不猜（宁缺勿错）-> 留给 B 级 GetPanelAttr 补
        if _key:
            out[_key] = _n


def load_cn_panel(samples_dir):
    """读国服原始面板。**A 级优先**（GetRoleKeyData），B 级补齐（GetPanelAttr）。

    返回 (values, sources)：sources 记录每个字段的来源，供报告展示。
    """
    src = Path(samples_dir)
    out = {}
    sources = {}
    kd_p = src / "GetRoleKeyData.json"
    if kd_p.is_file():
        try:
            _kd = json.loads(kd_p.read_text(encoding="utf-8"))
            for _k, _v in _cn_from_keydata(_kd.get("data") or {}).items():
                out[_k] = _v
                sources[_k] = CN_SOURCE_A
        except Exception:
            pass
    pa_p = src / "GetPanelAttr.json"
    if pa_p.is_file():
        try:
            j = json.loads(pa_p.read_text(encoding="utf-8"))
            if isinstance(j, dict):
                for cn_key, pob_key in FIELD_MAP.items():
                    if pob_key in out:
                        continue
                    v = _num(j.get(cn_key))
                    if v is not None:
                        out[pob_key] = v
                        sources[pob_key] = CN_SOURCE_B
        except Exception:
            pass
    if not out:
        return None, {}
    return out, sources


def crosscheck(cn_panel, pob_panels, single_weapon_set=True):
    """对比国服面板与 PoB2 面板。

    cn_panel: {pob2_field: value}
    pob_panels: {"ws1": {...}, "ws2": {...}}
    single_weapon_set: True 表示单武器组角色（可严格核对）；False 表示双武器组（合并口径）
    """
    rows = []
    for ws in ("ws1", "ws2"):
        panel = pob_panels.get(ws) or {}
        if not panel:
            continue
        for field in sorted(cn_panel):
            cv = cn_panel[field]
            pv = panel.get(field)
            pv = _num(pv)
            if pv is None:
                rows.append({"weapon_set": ws, "field": field, "label": LABELS.get(field, field),
                             "cn": cv, "pob2": None, "delta": None, "status": "missing_in_pob2"})
                continue
            d = pv - cv
            tol = TOL.get(field, 0.0) * max(1.0, abs(cv))
            status = "match" if abs(d) <= tol else "diff"
            rows.append({"weapon_set": ws, "field": field, "label": LABELS.get(field, field),
                         "cn": cv, "pob2": pv, "delta": round(d, 4), "status": status,
                          "note": FIELD_ATTRIBUTION.get(field) or over_cap_note(field, pv)})
    # 汇总：单武器组角色用 ws1 判定；双武器组不判定通过与否（口径本就不同）
    def _summary(ws):
        sel = [r for r in rows if r["weapon_set"] == ws]
        return {"weapon_set": ws, "total": len(sel),
                "match": sum(1 for r in sel if r["status"] == "match"),
                "diff": sum(1 for r in sel if r["status"] == "diff"),
                "missing": sum(1 for r in sel if r["status"] == "missing_in_pob2")}
    s1 = _summary("ws1")
    s2 = _summary("ws2")
    verdict = ("verified" if (single_weapon_set and s1["diff"] == 0 and s1["missing"] == 0
                               and s1["total"] > 0)
               else ("differences" if single_weapon_set else "not_comparable"))
    return {"rows": rows, "summaries": [s1, s2], "verdict": verdict,
            "single_weapon_set": single_weapon_set,
            "note": ("单武器组：逐字段与国服面板核对" if single_weapon_set else
                     "双武器组：PoB2 面板是合并口径（issue #510），与国服当前生效的一套本就不该相等 —— "
                     "此处只记录事实，不判通过与否")}


# ---------------------------------------------------------------- quest 守恒分析
# 国服面板 = 原版面板（同一套算法），所以「国服面板值 - PoB2 面板值」的差，
# 要么是 PoB2 没算某个来源，要么是 PoB2 多算了 —— 两种都要能自动指出。
#
# quest_stats（国服任务/剧情加成）就是一组"来源清单"。这里用**数值守恒**判定每条
# 加成在 PoB2 侧是否已经体现：
#   "+N to X"      -> 若 PoB2 的 X 比国服少 N，则该条未被计入
#   "N% increased X" -> 若 PoB2 的 X 比国服少 X*N%，则该条未被计入
# 判定基于**差值与预期效果的接近程度**，不猜、不改数值 —— 只标"疑似未计入"。


QUEST_FLAT = [
    # (正则, 字段, 是否百分比)
    (r"^\+(\d+) to (maximum Life|life)$", "life", False),
    (r"^\+(\d+) to (Spirit|maximum Spirit)$", "spirit", False),
    (r"^\+(\d+) to (maximum Mana|mana)$", "mana", False),
    (r"^(\d+)% increased (maximum Life|life)$", "life", True),
    (r"^(\d+)% increased (maximum Mana|mana)$", "mana", True),
    (r"^(\d+)% increased (EnergyShield|energy shield)$", "energyShield", True),
    (r"^(\d+)% increased (Evasion|evasion rating)$", "evasion", True),
    (r"^(\d+)% increased (Armour|armour)$", "armour", True),
    (r"^(\d+)% increased Global (Armour|armour)$", "armour", True),
    (r"^(\d+)% increased Global (Evasion|evasion rating)$", "evasion", True),
    (r"^(\d+)% increased Global (EnergyShield|energy shield)$", "energyShield", True),
    (r"^(\d+)% increased (Global )?Armour, Evasion and Energy Shield$", "evasion", True),
    (r"^\+(\d+)% to (all Elemental Resistances|all elemental resistances)$", "fireResist", True),
    (r"^\+(\d+)% to (Fire Resistance|fire resistance)$", "fireResist", True),
    (r"^\+(\d+)% to (Cold Resistance|cold resistance)$", "coldResist", True),
    (r"^\+(\d+)% to (Lightning Resistance|lightning resistance)$", "lightningResist", True),
]


def quest_conservation(quest_lines, cn_panel, pob_panel):
    """用数值守恒判断每条 quest 加成在 PoB2 侧是否已体现。

    返回 [{line, field, effect, cn, pob2, gap, verdict}]
    verdict:
      already_counted  —— 差值与该加成的效果吻合（PoB2 侧另有等值来源，如天赋）
      missing_in_pob2   —— 差值正好等于该加成的效果（PoB2 侧确实缺这一条）
      likely_partial    —— 同号且量级相近，疑似只生效了一部分（如 PoB2 对 Global 类加成的处理）
      not_assessable    —— 该条的效果无法从面板字段判断（如药剂回复、咒符槽位，或该字段被上限截断）
    """
    out = []
    for line in quest_lines or []:
        s = str(line).strip()
        hit = None
        for pat, field, is_pct in QUEST_FLAT:
            m = re.match(pat, s, re.I)
            if m:
                hit = (int(m.group(1)), field, is_pct)
                break
        if not hit:
            out.append({"line": s, "verdict": "not_assessable"})
            continue
        val, field, is_pct = hit
        cn = cn_panel.get(field)
        pob = pob_panel.get(field)
        if not isinstance(cn, (int, float)) or not isinstance(pob, (int, float)):
            out.append({"line": s, "field": field, "verdict": "not_assessable"})
            continue
        gap = pob - cn
        effect = val * (cn / 100.0) if is_pct else val
        # 判定：差值与该加成的效果接近（相对误差 2%）-> 认为这条未被计入
        if abs(effect) > 1e-9 and abs(gap + effect) <= max(1.0, abs(effect) * 0.02):
            verdict = "missing_in_pob2"
        elif abs(gap) <= max(1.0, abs(effect) * 0.02):
            verdict = "already_counted"
        elif gap < 0 and -effect <= gap <= 0:
            # 缺口为负（PoB2 偏少）且没缺满该加成的效果 -> 疑似**部分**未计入
            # （例如 PoB2 对 Global 类加成的处理只生效一部分）。
            verdict = "likely_partial"
        else:
            verdict = "not_assessable"
        out.append({"line": s, "field": field, "effect": round(effect, 2),
                    "cn": cn, "pob2": pob, "gap": round(gap, 2), "verdict": verdict})
    return out


def run(data_dir=None, samples_dir=None):
    """跑一次交叉验证（需要产物 + 原始样本）。"""
    from pob2_bridge import Bridge
    data = Path(data_dir) if data_dir else (HERE / "data")
    if not samples_dir:
        # 样本目录按角色身份自动匹配（与闸门脚本同一套规则）
        try:
            import sample_match
            sdir, err = sample_match.resolve_samples(data / "char_data.json", HERE.parent / "samples", [])
            if err:
                return {"ok": False, "reason": err}
            samples_dir = sdir
        except Exception as e:
            return {"ok": False, "reason": "找不到原始样本（%s）" % str(e)[:120]}
    cn, cn_sources = load_cn_panel(samples_dir)
    if not cn:
        return {"ok": False, "reason": "样本里没有可用的面板数据（GetPanelAttr.json）: %s" % samples_dir}
    b = Bridge(data)
    bad = b.check_gates()
    if not bad.get("ok"):
        return {"ok": False, "reason": "闸门未通过：%s" % (bad.get("reason") or bad.get("failed"))}
    panels = {}
    for ws in (1, 2):
        r = b.get_panel_by_weapon_set(ws)
        if r.get("ok"):
            panels["ws%d" % ws] = r.get("panel") or {}
    # 是不是单武器组角色？
    single = True
    try:
        out = json.loads((data / "pob2_output.json").read_text(encoding="utf-8"))
        detail = out.get("socketGroupsDetail") or []
        single = not any(x.get("weaponSet") == 2 for x in detail)
    except Exception:
        pass
    res = crosscheck(cn, panels, single_weapon_set=single)
    # quest 守恒分析：用国服面板与 PoB2 面板的差，反推每条任务加成在 PoB2 侧是否已体现
    try:
        cd = json.loads((data / "char_data.json").read_text(encoding="utf-8"))
        qlines = ((cd.get("passives") or {}).get("quest_stats")) or []
        res["quest_conservation"] = quest_conservation(qlines, cn, panels.get("ws1") or {})
    except Exception:
        res["quest_conservation"] = []
    # 逐字段标注国服侧的来源（A 级 = GetRoleKeyData，B 级 = GetPanelAttr）
    res["cn_sources"] = cn_sources
    res["ok"] = True
    res["samples_dir"] = str(samples_dir)
    return res


if __name__ == "__main__":
    import json as _json
    _r = run()
    print(_json.dumps(_r, ensure_ascii=False, indent=1))
    raise SystemExit(0 if _r.get("ok") else 1)