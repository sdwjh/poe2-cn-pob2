#!/usr/bin/env python3
"""步骤1：把探针产物蒸馏成 damage_structure.json（伤害结构样本）。

口径（实测核对结论，2026-12-15）：
- mainEnv.modDB 是玩家级 modDB：只含玩家层词条（Damage INC 按 flag、元素伤害 INC 等），
  技能级点伤/攻速/暴击率不在其中（查询为 0）。
- 技能级最终数值在 mainEnv.player.output（标量表）：CombinedDPS、各元素 StoredCombinedAvg、
  CritChance/CritMultiplier/Speed/HitChance、武器基础伤害 *OnWeapon 1 等。
- mainEnv.player.breakdown 是人可读分解串（CalcBreakdown 生成），用于人类对照，
  本脚本从中解析每元素的 武器基础/附加点伤/基础伤害倍率/有效倍率，作交叉核对。

用法：
    python poe2-kit/make_damage_structure.py --probe <探针JSON> --char <char_data.json> --out <damage_structure.json>
"""
from __future__ import annotations

import argparse
import io
import json
import re
from pathlib import Path

ELEMENTS = ["Physical", "Fire", "Cold", "Lightning", "Chaos"]

# breakdown 显示串解析（容忍 ^8 颜色码）
RE_WEAPON_BASE = re.compile(r"^(\d+) to (\d+) \^8\(damage from weapon\)$")
RE_ADDED = re.compile(r"^(\d+) to (\d+) \^8\(added damage\)$")
RE_BASE_MULT = re.compile(r"^x ([0-9.]+) \^8\(base damage multiplier\)$")
RE_EFF_EQ = re.compile(r"^= ([0-9.]+)$")


def load_json(path: Path):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def parse_element_chain(lines):
    """从 breakdown 的某元素显示链里抽结构化数字。lines 是字符串数组。"""
    out = {"weapon_base": None, "added_flat": None, "base_mult": None, "eff_mult": None}
    if not isinstance(lines, list):
        return out
    for ln in lines:
        if not isinstance(ln, str):
            continue
        m = RE_WEAPON_BASE.match(ln)
        if m:
            out["weapon_base"] = [int(m.group(1)), int(m.group(2))]
            continue
        m = RE_ADDED.match(ln)
        if m:
            out["added_flat"] = [int(m.group(1)), int(m.group(2))]
            continue
        m = RE_BASE_MULT.match(ln)
        if m:
            out["base_mult"] = float(m.group(1))
    return out


def parse_eff_mult(lines):
    if not isinstance(lines, list):
        return None
    # 最后一行 "= 0.868" 是最终有效倍率
    for ln in reversed(lines):
        if isinstance(ln, str):
            m = RE_EFF_EQ.match(ln)
            if m:
                return float(m.group(1))
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", required=True)
    ap.add_argument("--char", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    probe = load_json(Path(args.probe))
    char = load_json(Path(args.char))
    out_tbl = probe.get("output") or {}
    bd = probe.get("breakdown") or {}
    mh = bd.get("MainHand") or {}

    # 主技能名：从 char_data 的 socket group 找
    group = None
    try:
        bs = load_json(Path(args.char).parent / "build_structure.json")
        group = (bs.get("main_damage_skill") or {}).get("socket_group_id")
    except Exception:
        pass
    skill_name = None
    # char_data.skills 无 socketGroup 字段，列表顺序即导入顺序，组 N 对应下标 N-1
    skills = char.get("skills") or []
    if group is not None and 1 <= group <= len(skills):
        skill_name = (skills[group - 1] or {}).get("typeLine")

    # 各元素 DPS 占比（用 output 的 StoredCombinedAvg）
    shares = {}
    total = 0.0
    for el in ELEMENTS:
        v = out_tbl.get(el + "StoredCombinedAvg")
        if isinstance(v, (int, float)):
            shares[el] = round(float(v), 2)
            total += float(v)
    dot = out_tbl.get("TotalDotDPS")
    if isinstance(dot, (int, float)) and dot:
        shares["Dot"] = round(float(dot), 2)
    for k in shares:
        shares[k] = {
            "avg": shares[k],
            "pct": round(shares[k] / total * 100, 1) if total else 0.0,
        }

    # 每元素结构：从 MainHand breakdown 链解析
    per_element = {}
    for el in ELEMENTS:
        chain = parse_element_chain(mh.get(el))
        eff = parse_eff_mult(mh.get(el + "EffMult"))
        chain["eff_mult"] = eff
        per_element[el] = chain

    # 武器基础伤害（output 的 *OnWeapon 1 键）
    weapon_base = {}
    for k, v in out_tbl.items():
        m = re.match(r"^(\w+)(Min|Max)OnWeapon 1$", k)
        if m and isinstance(v, (int, float)):
            slot = weapon_base.setdefault(m.group(1), {})
            slot[m.group(2).lower()] = v

    structure = {
        "schema": "damage_structure/v1",
        "main_skill": {"socket_group_id": group, "name": skill_name},
        "baseline": probe.get("base"),
        "final": {
            "crit_chance": out_tbl.get("CritChance"),
            "crit_multiplier": out_tbl.get("CritMultiplier"),
            "speed": out_tbl.get("Speed"),
            "hit_chance": out_tbl.get("HitChance"),
            "average_damage": out_tbl.get("AverageDamage"),
            "total_dps": out_tbl.get("TotalDPS"),
            "combined_dps": out_tbl.get("CombinedDPS"),
            "total_ehp": out_tbl.get("TotalEHP"),
        },
        "damage_share": shares,
        "per_element": per_element,
        "weapon_base_main_hand": weapon_base,
        "moddb_player_level": probe.get("moddb"),
        "breakdown_available": bool(bd),
        "notes": [
            "moddb_player_level 是玩家级词条查询（不含技能级词条）",
            "per_element 数字来自 MainHand breakdown 显示链解析，用于口径核对",
            "final 数字来自 mainEnv.player.output 标量表",
        ],
    }

    out_path = Path(args.out)
    with io.open(out_path, "w", encoding="utf-8") as f:
        json.dump(structure, f, ensure_ascii=False, indent=1)
    print("wrote " + str(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
