#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 char_data.json 喂给 PoB2 并输出结果（适配层 -> 导入 -> BuildOutput）

两次独立进程计算（A4：同进程多次计算会被武器组切换污染）：
  run A = 武器组 1（主技能组 1）  run B = 武器组 2（主技能组 11 = 旋龙，桥接层主输出口径）
合并为 pob2_output.json：保留原顶层字段（= ws1 口径，向后兼容），
新增 panels = {ws1: {...}, ws2: {...}} 供桥接层分列输出。

用法:
  python run_build.py                      # 默认: data/char_data.json -> data/pob2_output.json
  python run_build.py --char X.json --out DIR  # 变体模式: 读变体 char_data，输出到 DIR
                                          # （DIR 同时写单行 all_skill_dps.json，供桥接层 get_main_dps 读取变体口径）
"""
import argparse, json, os, subprocess, sys
import _proc  # noqa: E402  (无弹窗子进程)
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable


# ★ PoB2 无头模式要靠 CI=1 关掉交互等待（continuousIntegrationMode = os.getenv("CI")）；
#   没有它，PoB2 会停在交互等待上（表现为「进程还在、CPU 为 0、永远不返回」）。
#   在这里设一次 -> 本进程的所有子进程都继承。
os.environ.setdefault("CI", "1")


def run_probe(main_group, cd, ws=None, export_dir=None):
    args = [PY, str(HERE / "run_lua.py"),
            str(ROOT / "poe2-engine" / "PoE2Game"),
            str(HERE / "load_probe.lua"), str(cd), str(main_group),
            str(HERE / "pob2_adapter.lua")]
    if ws:
        args.append(str(ws))
    # ★ 导出 PoB 原生 build（与国际服 / poe.ninja 同形态）
    if export_dir:
        os.environ["CN_EXPORT_BUILD"] = str(export_dir)
    r = _proc.run(args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    lines = [l for l in r.stdout.splitlines() if l.strip().startswith("{")]
    if not lines:
        print("PoB2 无输出（main_group=%s ws=%s）：" % (main_group, ws))
        print(r.stdout[-1500:])
        print(r.stderr[-800:])
        return None
    return json.loads(lines[-1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--char", default=None, help="变体 char_data.json 路径")
    ap.add_argument("--export-build", action="store_true",
                    help="同时导出 PoB 原生 build XML（.build，与国际服同形态）")
    ap.add_argument("--out", default=None, help="输出目录（变体模式）")
    ap.add_argument("--ws1-group", type=int, default=1,
                    help="武器组1 面板的主技能组（默认 1；扫描时由 build_structure.json 传入）")
    ap.add_argument("--ws2-group", type=int, default=11,
                    help="武器组2 面板的主技能组（默认 11；扫描时由 build_structure.json 传入）")
    a = ap.parse_args()
    cd = Path(a.char) if a.char else HERE / "data" / "char_data.json"
    out_dir = Path(a.out) if a.out else HERE / "data"
    if not cd.is_file():
        print("char_data 不存在: %s" % cd)
        return 1
    out_dir.mkdir(parents=True, exist_ok=True)

    _exp = str(out_dir) if a.export_build else None
    j = run_probe(a.ws1_group, cd, export_dir=_exp)
    if j is None:
        return 1
    j2 = run_probe(a.ws2_group, cd, ws=2, export_dir=_exp)
    if j2 is None:
        return 1
    if j.get("weaponSet") != 1:
        print("  ! 警告：run A weaponSet=%s（应为 1）" % j.get("weaponSet"))
    if j2.get("weaponSet") != 2:
        print("  ! 警告：run B weaponSet=%s（应为 2）" % j2.get("weaponSet"))
    j["panels"] = {
        "ws1": {"weaponSet": j.get("weaponSet"), "mainSocketGroup": j.get("mainSocketGroup"),
                "groupName": j.get("groupName"), "main": j.get("main"), "player": j.get("player")},
        "ws2": {"weaponSet": j2.get("weaponSet"), "mainSocketGroup": j2.get("mainSocketGroup"),
                "groupName": j2.get("groupName"), "main": j2.get("main"), "player": j2.get("player")},
    }
    (out_dir / "pob2_output.json").write_text(
        json.dumps(j, ensure_ascii=False, indent=1), encoding="utf-8")
    # 变体模式：写单行 all_skill_dps.json（run B 主输出 = 组 11 / 武器组 2 口径）
    if a.out:
        m2 = j2.get("main") or {}
        row = [{"skill": j2.get("groupName"), "dps": m2.get("TotalDPS"),
                "group": j2.get("mainSocketGroup"), "weaponSet": j2.get("weaponSet"),
                "avgHit": m2.get("AverageDamage"), "speed": m2.get("Speed"),
                "crit": m2.get("CritChance")}]
        (out_dir / "all_skill_dps.json").write_text(
            json.dumps({"rows": row, "mode": "limited",
                        "scannedGroups": [j2.get("mainSocketGroup")],
                        "totalGroups": None},
                       ensure_ascii=False, indent=1), encoding="utf-8")
    m = j.get("main") or {}
    p = j.get("player") or {}
    m2 = (j["panels"]["ws2"] or {}).get("main") or {}
    p2 = (j["panels"]["ws2"] or {}).get("player") or {}
    print("PoB2 计算完成（ws1+ws2）-> %s" % (out_dir / "pob2_output.json"))
    print("  ws1: 生命 %s | 护盾 %s | 闪避 %s | 护甲 %s | 智 %s" % (
        m.get("Life"), m.get("EnergyShield"), m.get("Evasion"), m.get("Armour"), p.get("Int")))
    print("  ws2: 生命 %s | 护盾 %s | 闪避 %s | 护甲 %s | 智 %s | 主DPS %s" % (
        m2.get("Life"), m2.get("EnergyShield"), m2.get("Evasion"), m2.get("Armour"),
        p2.get("Int"), m2.get("TotalDPS")))
    print("  快照: 装备 %d | 珠宝 %d | 技能组 %d" % (
        len(j.get("items") or []), len(j.get("jewels") or []),
        len(j.get("socketGroupsDetail") or [])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
import os
