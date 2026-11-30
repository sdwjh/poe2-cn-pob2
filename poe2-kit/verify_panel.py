#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""面板验收：PoB2 输出 vs 国服 API 游戏连接原值

基准分级：
  A 游戏连接原值 = GetRoleKeyData（角色级）+ GetEquipments.properties（物品级）  <- 唯一基准
  B 腾讯 AI 面板  = GetPanelAttr（含 estimated_*，仅参考）
  C 截图                                                              <- 不用
"""
import json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable
SAMPLES = ROOT / "samples" / "poe2-cn-wegame-char3"


def jload(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def num(v):
    if v is None:
        return None
    try:
        return float(str(v).replace("%", ""))
    except Exception:
        return None


def main():
    cd = jload(HERE / "data" / "char_data.json")
    kd = jload(SAMPLES / "GetRoleKeyData.json")["data"]
    pa = jload(SAMPLES / "GetPanelAttr.json")
    pr = subprocess.run([PY, str(HERE / "run_lua.py"),
                         str(ROOT / "poe2-engine" / "PoE2Game"),
                         str(HERE / "load_probe.lua"),
                         str(HERE / "data" / "char_data.json"), "1",
                         str(HERE / "pob2_adapter.lua")],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = [l for l in pr.stdout.splitlines() if l.strip().startswith("{")]
    if not lines:
        print("PoB2 output parse failed:")
        print(pr.stderr[-600:])
        return 1
    j = json.loads(lines[-1])
    m, p = j["main"], j["player"]
    ra = kd.get("resist_attr") or {}
    ab = kd.get("abilities") or {}
    rows = [
        ("life", num(kd.get("life")), m.get("Life")),
        ("mana", num(kd.get("mana")), m.get("Mana")),
        ("spirit", num(kd.get("spirit")), m.get("Spirit")),
        ("strength", num(ab.get("strength")), p.get("Str")),
        ("intelligence", num(ab.get("intelligence")), p.get("Int")),
        ("dexterity", num(ab.get("dexterity")), p.get("Dex")),
        ("fire_res", num(ra.get("fire_resistance")), p.get("FireResist")),
        ("cold_res", num(ra.get("cold_resistance")), p.get("ColdResist")),
        ("light_res", num(ra.get("lightning_resistance")), p.get("LightningResist")),
        ("chaos_res", num(ra.get("chaos_resistance")), p.get("ChaosResist")),
    ]
    print("=" * 62)
    print("面板验收  基准 = GetRoleKeyData (游戏连接原值)  角色: %s" % (cd.get("character") or {}).get("name"))
    print("=" * 62)
    print("%-14s %10s %10s %9s" % ("attr", "PoB2", "game", "diff"))
    ok = tot = 0
    for name, g, pob in rows:
        if g is None or pob is None:
            continue
        tot += 1
        d = pob - g
        mark = "OK" if abs(d) < 1 else ("~" if abs(d) / max(1.0, abs(g)) < 0.02 else "X")
        if mark == "OK":
            ok += 1
        print("%-14s %10.1f %10.1f %9.1f  %s" % (name, pob, g, d, mark))
    print("-" * 62)
    print("一致 %d / %d" % (ok, tot))
    print("")
    print("[参考] GetPanelAttr (腾讯 AI 面板, 仅参考):")
    for k in ("armour", "evasion_rating", "estimated_evasion_chance", "life", "energy_shield", "mana"):
        print("   %-28s %s" % (k, pa.get(k)))
    print("")
    print("[参考] GetRoleKeyData.skills (游戏原值 DPS):")
    for s in (kd.get("skills") or []):
        print("   %-34s %s" % (s.get("name"), s.get("total_dps")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
