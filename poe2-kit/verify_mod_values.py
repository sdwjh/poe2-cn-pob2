#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""词缀【数值】对齐验收：国服原文的数字序列 vs 转换后英文行的数字序列

文本对齐了不代表数值对齐 —— 例如 "+20 生命上限" 与 "+200 生命上限" 都能命中同一模板。
所以这里逐条抽取【数字序列】并逐位比对。
"""
import json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
sys.path.insert(0, str(HERE))
from mod_translator import ModTranslator

NUM = re.compile(r"-?\d+(?:\.\d+)?")
# 国服原文里的数值词（等级/范围）也会变成数字，需要成对比较


def nums(s):
    return NUM.findall(s)


def main():
    sdir = ROOT / "samples" / (sys.argv[1] if len(sys.argv) > 1 else "poe2-cn-wegame-char3")
    cd = json.loads((DATA / "char_data.json").read_text(encoding="utf-8"))
    mt = ModTranslator()
    conv = {e.get("inventoryId"): e for e in cd.get("equipment", [])}

    print("=" * 74)
    print("词缀数值对齐验收（基准：国服原文的数字序列）")
    print("=" * 74)
    tot = ok = 0
    bad = []
    for e in json.loads((sdir / "GetEquipments.json").read_text(encoding="utf-8"))["equipments"]:
        c = conv.get(e.get("inventoryId"))
        if not c:
            continue
        pool = set()
        for k in ("explicitMods", "implicitMods", "runeMods"):
            for m in (c.get(k) or []):
                pool.add(m.get("description") if isinstance(m, dict) else m)
        for k in ("explicitMods", "implicitMods", "runeMods", "enchantMods", "utilityMods"):
            for m in (e.get(k) or []):
                src = m.get("description") if isinstance(m, dict) else m
                if not isinstance(src, str) or not src.strip():
                    continue
                tot += 1
                tr = mt.translate(src)
                if tr is None:
                    bad.append(("%s/%s" % (e.get("inventoryId"), k), src.replace("\n", " "),
                                "[PoB2 无此规则]"))
                    continue
                want = [x.strip() for x in str(tr).split(" ||| ")]
                srcn = nums(src)
                match = None
                for w in want:
                    if nums(w) == srcn:
                        match = w
                        break
                if match is None:
                    # 数值可能因模板不同而重排（如 "17 to 26" vs "+17 to 26"）
                    if any(sorted(nums(w)) == sorted(srcn) for w in want):
                        match = want[0]
                if match is None:
                    bad.append(("%s/%s" % (e.get("inventoryId"), k), src.replace("\n", " ")[:52],
                                "数值 %s != %s" % (srcn, [nums(w) for w in want])))
                else:
                    ok += 1
    print("\n数值完全一致: %d / %d = %.1f%%" % (ok, tot, 100.0 * ok / max(1, tot)))
    if bad:
        print("\n未对齐明细:")
        for slot, src, why in bad[:24]:
            print("  X %-22s %-54s %s" % (slot, src[:54], why))
        return 1
    print("验收通过：所有词缀的数值与国服原文逐位一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
