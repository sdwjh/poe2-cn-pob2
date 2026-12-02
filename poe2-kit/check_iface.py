#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""接口形态检查：把我们给 PoB2 的数据，按 **PoB2 自己的匹配规则**过一遍。

思路（不做任何推算，只做"接口对没对上"的判定）：
  PoB2 的 Classes/ImportTab.lua 按**下标 + 正则**读数据，例如技能等级：
      properties[i]   name == "Level"              -> 技能等级
      properties[i+1] "N Level from Gem"           -> 宝石提供的等级
      properties[i+2] "N Level from Corruption"     -> 腐化提供的等级
  我们只要**按同样的规则**跑一遍我们的 char_data，就能知道：
      哪些字段 PoB2 读得到（接口对上）、哪些读不到（接口没对上）。

判定全是"读得到/读不到"，不含任何推算。
"""
import json
import re
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# ★ 产物目录：默认 here/data；可用环境变量 POE2_DATA_DIR 指向**别的角色目录**。
#   角色隔离（每个角色一个产物目录）靠它生效 —— 整条链的模块都得认同一个目录，
#   否则某个模块读了别的角色的产物，就是**数据污染**（症状常常是"缺小节"而不是报错）。
DATA = Path(os.environ.get("POE2_DATA_DIR") or (HERE / "data")).resolve()

# PoB2 ImportTab.lua:1224-1239 的规则（原样照抄）
P_RULES = [
    # (属性名, PoB2 读的偏移, PoB2 的正则, 说明)
    ("Level", +1, r"(%d+) Level[s]? from Gem", "宝石提供的等级 -> gemInstance.level"),
    ("Level", +2, r"(-?%d+) Level[s]? from Corruption", "腐化提供的等级 -> gemInstance.corruptLevel"),
    ("Level", +0, r"%d+", "技能等级本身 -> gemInstance.level（兜底）"),
    ("Quality", +0, r"%d+", "品质 -> gemInstance.quality"),
    ("Reservation", +0, r"(%d+)", "预留消耗（灵体）-> gemInstance.reservation"),
]


def check_skill_properties(char_data_path=None):
    """按 PoB2 的规则检查我们给的技能属性形态。"""
    cp = Path(char_data_path) if char_data_path else (DATA / "char_data.json")
    if not cp.is_file():
        return {"ok": False, "reason": "找不到 char_data.json：%s" % cp}
    cd = json.loads(cp.read_text(encoding="utf-8"))
    hits = []
    for sk in (cd.get("skills") or []):
        props = sk.get("properties") or []
        names = [str(p.get("name") or "") for p in props]
        if "Level" not in names:
            continue
        i = names.index("Level")
        rec = {"skill": sk.get("typeLine"), "level_prop": (props[i].get("values") or [[None]])[0][0],
               "gem": None, "corruption": None, "quality": None, "reservation": None,
               "matched": [], "unmatched": []}
        # 按 PoB2 的下标规则取 _+1 / _+2
        for pname, off, pat, desc in P_RULES:
            j = i + off
            if j < 0 or j >= len(props):
                continue
            vals = props[j].get("values") or []
            if not vals or not isinstance(vals[0], list) or len(vals[0]) < 1:
                continue
            text = str(vals[0][0])
            m = re.match(pat, text)
            tag = "%s[%+d]" % (pname, off)
            if m:
                rec["matched"].append({"rule": tag, "text": text, "desc": desc})
                if off == +1:
                    rec["gem"] = int(m.group(1))
                elif off == +2:
                    rec["corruption"] = int(m.group(1))
                elif pname == "Level" and off == 0:
                    rec["level_prop_num"] = int(m.group(0))
                elif pname == "Quality":
                    rec["quality"] = int(m.group(0))
                elif pname == "Reservation":
                    rec["reservation"] = int(m.group(1))
            else:
                rec["unmatched"].append({"rule": tag, "text": text, "desc": desc})
        hits.append(rec)
    # 汇总：PoB2 读不到的（unmatched 里有 from Gem / from Corruption 的）就是接口没对上
    miss_gem = [h for h in hits if h.get("gem") is None]
    miss_cor = [h for h in hits if h.get("corruption") is None]
    return {"ok": True, "skills": hits,
            "counts": {"skills_with_level": len(hits),
                       "gem_level_matched": len(hits) - len(miss_gem),
                       "corruption_matched": len(hits) - len(miss_cor)},
            "note": ("PoB2 的 ImportTab.lua:1224-1239 按**下标+正则**读技能等级；"
                     "这里用同样的规则跑我们的 char_data，判定「接口对没对上」。"
                     "读不到 = 形态没对上（不是数值错）。")}


def main():
    as_json = "--json" in sys.argv
    r = check_skill_properties()
    if as_json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if r.get("ok") else 1
    if not r.get("ok"):
        print(r.get("reason"))
        return 1
    c = r["counts"]
    print("=" * 70)
    print("接口形态检查（按 PoB2 的匹配规则跑我们的数据）")
    print("  有 Level 属性的技能: %d" % c["skills_with_level"])
    print("  PoB2 能读到宝石等级: %d | 读不到: %d" % (c["gem_level_matched"], c["skills_with_level"] - c["gem_level_matched"]))
    print("  PoB2 能读到腐化等级: %d | 读不到: %d" % (c["corruption_matched"], c["skills_with_level"] - c["corruption_matched"]))
    print("-" * 70)
    for h in r["skills"][:12]:
        print("  %-22s Level=%-6s gem=%-5s corruption=%-5s quality=%-5s reservation=%s" % (
            str(h.get("skill"))[:22], h.get("level_prop"), h.get("gem"),
            h.get("corruption"), h.get("quality"), h.get("reservation")))
        for u in h.get("unmatched") or []:
            print("       未匹配 %-14s %-34s (%s)" % (u["rule"], u["text"][:34], u["desc"][:40]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
