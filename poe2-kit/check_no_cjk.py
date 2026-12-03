#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""输出无中文检查：PoB2 的计算引擎**零中文支持**。

证据（PoE2Game 源码实测）：
  - Modules/ModParser.lua 里 0 个汉字、0 条 CJK 匹配规则
  - 整个引擎只有 Data/TradeSiteStats_CN.lua 含中文，那是**交易站展示**用，不进计算
=> 转换后的 char_data 里任何中文都可能是"PoB2 读不到"的地方。

本检查把 char_data 里的中文按**是否影响 PoB2 计算**分级：
  - calc   : PoB2 会按文本匹配的字段（词缀、quest stat、技能/装备属性值）-> 必须全英文
  - display: 只做显示（角色名、物品标题）-> 不影响计算，但列出供人工确认
  - ours   : 我们自己加的字段（不在 PoB2 的接口清单里）-> 无害，但要标注

用法：
    python poe2-kit/check_no_cjk.py                    # 报告
    python poe2-kit/check_no_cjk.py --json             # 机器可读
    python poe2-kit/check_no_cjk.py --data-dir <dir>   # 指定角色产物目录
"""
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DATA_DIR") or (HERE / "data")).resolve()
# ★ 共享词典目录（恒为 kit/data）：stat_templates / lexicon / support_gem 对照表等
#   是**源码资产**，不属于某个角色的产物目录 -> 与 --data-dir 分开。
DICT = HERE / "data"
CJK = re.compile(r"[\u4e00-\u9fff]")

# PoB2 会**按文本匹配**的路径前缀（=> 这些路径里的中文 = PoB2 读不到）
CALC_PREFIX = (
    ".equipment[].explicitMods",
    ".equipment[].implicitMods",
    ".equipment[].enchantMods",
    ".equipment[].runeMods",
    ".equipment[].socketedItems[].explicitMods",
    ".equipment[].socketedItems[].implicitMods",
    ".skills[].socketedItems[].explicitMods",
    ".skills[].socketedItems[].implicitMods",
    ".passives.quest_stats",
)
# PoB2 根本不读的路径（实测源码确认）—— 这些中文不影响计算，但应尽量翻掉（输出整洁）。
#   依据：
#   - passives.jewel_data：ImportTab:930 只把整个表拷进 spec.jewel_data，
#     而 PassiveSpec:2134-2145 只读 value.subgraph（集群珠宝的子图节点）；
#     珠宝真正的词缀来自 charData.jewels（那边是英文的）。
#   - skills[].socketedItems[].properties：ImportTab:1180-1214 只在
#     Spectre/Companion 分支读 properties 的 Reservation；普通宝石不看它。
HARMLESS_PREFIX = (
    ".skills[].properties",
    ".equipment[].properties",
    ".passives.jewel_data[].jewel.display_name",
    ".passives.jewel_data[].jewel.mod_descriptions",
    ".passives.jewel_data[].jewel.name",
    ".passives.jewel_data[].socket_name",
    ".skills[].socketedItems[].properties",
)
# 只做显示的路径前缀
DISPLAY_PREFIX = (
    ".character.name",
    ".character.accountName",
    ".equipment[].name",
)


def _norm(path):
    """把具体路径归到 calc / display / ours。"""
    import re as _re
    p = _re.sub(r"\[\d+\]", "[]", path)
    for pat in CALC_PREFIX:
        if pat in p:
            return pat, "calc"
    for pat in HARMLESS_PREFIX:
        if pat in p:
            return pat, "harmless"
    for pat in DISPLAY_PREFIX:
        if pat in p:
            return pat, "display"
    return "(其他)", "ours"


def scan(char_data_path=None):
    cp = Path(char_data_path) if char_data_path else (DATA / "char_data.json")
    if cp.is_dir():
        cp = cp / "char_data.json"
    if not cp.is_file():
        return {"ok": False, "reason": "找不到 char_data.json：%s" % cp}
    cd = json.loads(cp.read_text(encoding="utf-8"))
    hits = []

    def walk(obj, path):
        if isinstance(obj, str):
            if CJK.search(obj):
                hits.append({"path": path, "text": obj})
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, "%s[%d]" % (path, i))
        elif isinstance(obj, dict):
            for k, v in obj.items():
                if CJK.search(k):
                    hits.append({"path": path + "." + k, "text": "(键名) " + k})
                walk(v, path + "." + k)

    walk(cd, "$")
    for h in hits:
        h["pattern"], h["kind"] = _norm(h["path"])
    calc = [h for h in hits if h["kind"] == "calc"]
    disp = [h for h in hits if h["kind"] == "display"]
    ours = [h for h in hits if h["kind"] == "ours"]
    harm = [h for h in hits if h["kind"] == "harmless"]
    by_pat = {}
    for h in calc:
        by_pat.setdefault(h["pattern"], []).append(h)
    return {"ok": True, "total": len(hits),
            "calc_total": len(calc), "display_total": len(disp), "ours_total": len(ours),
            "harmless_total": len(harm),
            "calc_by_pattern": {k: len(v) for k, v in sorted(by_pat.items())},
            "calc_hits": calc[:60], "display_hits": disp[:20], "ours_hits": ours[:20],
            "harmless_hits": harm[:20],
            "note": ("PoB2 计算引擎零中文支持（ModParser 里 0 个汉字、0 条 CJK 规则）；"
                     "calc 类路径里的中文 = PoB2 读不到。")}


def main():
    args = sys.argv[1:]
    dd = None
    if "--data-dir" in args:
        dd = Path(args[args.index("--data-dir") + 1]).resolve()
    r = scan(dd)
    if "--json" in args:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if (r.get("ok") and r.get("calc_total") == 0) else 1
    if not r.get("ok"):
        print(r.get("reason"))
        return 1
    print("=" * 70)
    print("输出无中文检查（PoB2 零中文支持）")
    print("  中文残留共 %d 处：影响计算 %d / PoB2 不读 %d / 仅显示 %d / 我们自己的字段 %d"
          % (r["total"], r["calc_total"], r.get("harmless_total", 0), r["display_total"], r["ours_total"]))
    if r["calc_by_pattern"]:
        print("-" * 70)
        print("影响计算的（PoB2 按文本匹配 -> 读不到）：")
        for k, v in r["calc_by_pattern"].items():
            print("   %-46s %d 处" % (k, v))
        for h in r["calc_hits"][:12]:
            print("      %-44s %s" % (h["path"][:44], h["text"][:48]))
    return 0 if r["calc_total"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
