#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""物品级验收：PoB2 的 armourData  vs  腾讯 GetEquipments.properties（游戏原值）

这是【纯游戏原值 vs 纯游戏原值】的比对 —— 不涉及截图、不涉及腾讯 AI 面板，
因此是对转换层正确性最硬的证明。

用法: python poe2/verify_items.py
"""
import json, subprocess, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE.parent / "samples"
PY = r"C:\Users\sdwjh\AppData\Local\Programs\Python\Python311\python.exe"
PROBE = HERE / "diag_item.lua"
# PoB2 武器槽命名（Classes/ItemsTab.lua:32 baseSlots + :2696-2699）：
#   "Weapon 1"=set1 主手, "Weapon 2"=set1 副手, "Weapon 1 Swap"=set2 主手, "Weapon 2 Swap"=set2 副手
# 国服 inventoryId: Weapon=set1 主手, Offhand=set1 副手, Weapon2=set2 主手, Offhand2=set2 副手
SLOTMAP = {"Helmet":"Helm","Body Armour":"BodyArmour","Gloves":"Gloves","Boots":"Boots",
  "Weapon 1":"Weapon","Weapon 2":"Offhand","Weapon 1 Swap":"Weapon2","Weapon 2 Swap":"Offhand2",
  "Amulet":"Amulet","Belt":"Belt","Ring 1":"Ring","Ring 2":"Ring2","Flask 1":"Flask"}
PROP = {"Armour":"护甲","Evasion":"闪避","EnergyShield":"能量护盾","Ward":"符文结界"}
CHAR = [("char1","char_data.json",1,"poe2-cn-wegame"), ("char2","char_data2.json",3,"poe2-cn-wegame-char2")]

ok = 0
tot = 0
for tag, cdf, gi, sdir in CHAR:
    pr = subprocess.run([PY, str(HERE/"run_lua.py"), str(HERE.parent/"poe2-engine"/"PoE2Game"),
                         str(PROBE), str(HERE/"data"/cdf), str(gi), str(HERE/"pob2_adapter.lua")],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    ls = [l for l in pr.stdout.splitlines() if l.strip().startswith("{")]
    if not ls:
        print("%s 探针失败" % tag)
        continue
    j = json.loads(ls[-1])
    eq = json.loads((S/sdir/"GetEquipments.json").read_text(encoding="utf-8"))
    game = {}
    for e in eq["equipments"]:
        g = {}
        for p in (e.get("properties") or []):
            m = re.match(r"^\[([^|\]]+)", str(p.get("name") or ""))
            if m and p.get("values"):
                try: g[m.group(1)] = float(p["values"][0][0])
                except Exception: pass
        game[e["inventoryId"]] = g
    print("=" * 70)
    print("%s  物品级：PoB2 armourData  vs  腾讯 GetEquipments.properties（游戏原值）" % tag)
    print("=" * 70)
    for it in j.get("items") or []:
        gid = SLOTMAP.get(it["slot"])
        g = game.get(gid) or {}
        parts = []
        for k in ("Armour","Evasion","EnergyShield","Ward"):
            a = it.get(k) or 0
            b = g.get(k) or 0
            if a == 0 and b == 0: continue
            tot += 1
            mk = "OK" if abs(a-b) < 0.5 else "XX"
            if mk == "OK": ok += 1
            parts.append("%s %g/%g %s" % (PROP[k], a, b, mk))
        if parts:
            print("  %-13s %-27s %s" % (it["slot"], str(it["base"])[:26], "  |  ".join(parts)))
print("=" * 70)
print("★★ 物品级一致 %d / %d" % (ok, tot))
sys.exit(0 if tot and ok == tot else 1)
