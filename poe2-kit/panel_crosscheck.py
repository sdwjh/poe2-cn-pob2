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
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip())
    except Exception:
        return None


def load_cn_panel(samples_dir):
    """读国服原始面板（GetPanelAttr.json）。"""
    p = Path(samples_dir) / "GetPanelAttr.json"
    if not p.is_file():
        return None
    j = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(j, dict):
        return None
    out = {}
    for cn_key, pob_key in FIELD_MAP.items():
        if cn_key in j:
            v = _num(j.get(cn_key))
            if v is not None:
                out[pob_key] = v
    return out or None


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
                         "cn": cv, "pob2": pv, "delta": round(d, 4), "status": status})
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
    cn = load_cn_panel(samples_dir)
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
    res["ok"] = True
    res["samples_dir"] = str(samples_dir)
    return res


if __name__ == "__main__":
    print(__doc__)
