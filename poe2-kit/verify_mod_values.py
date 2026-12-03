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
# ★ 共享词典目录（恒为 kit/data）：stat_templates / lexicon / support_gem 对照表等
#   是**源码资产**，不属于某个角色的产物目录 -> 与 --data-dir 分开。
DICT = HERE / "data"
def _parse_data_dir(default):
    """支持 --data-dir <dir>：让闸门能验证**任意角色**的产物目录（不只当前角色）。

    多角色场景（对比/批量分析）需要每个角色都有自己完整的闸门产物。
    """
    argv = sys.argv[1:]
    if "--data-dir" in argv:
        i = argv.index("--data-dir")
        if i + 1 < len(argv):
            return Path(argv[i + 1]).resolve()
    return default
sys.path.insert(0, str(HERE))
from mod_translator import ModTranslator
from pob2_not_modeled import load_declarations, declared_entry

NUM = re.compile(r"-?\d+(?:\.\d+)?")
# 国服原文里的数值词（等级/范围）也会变成数字，需要成对比较


def nums(s):
    return NUM.findall(s)


def main():
    global DATA
    DATA = _parse_data_dir(DATA)
    # 样本目录：--samples/位置参数优先，否则按当前角色(data/char_data.json)自动匹配配套样本
    import sample_match
    sdir, err = sample_match.resolve_samples(DATA / "char_data.json", ROOT / "samples", sys.argv[1:])
    if err:
        print("样本解析失败: %s" % err)
        return 1
    cd = json.loads((DATA / "char_data.json").read_text(encoding="utf-8"))
    mt = ModTranslator()
    decl = load_declarations(HERE)
    conv = {e.get("inventoryId"): e for e in cd.get("equipment", [])}

    print("=" * 74)
    print("词缀数值对齐验收（基准：国服原文的数字序列）")
    print("=" * 74)
    tot = ok = 0
    bad = []
    declared = []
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
                tr = mt.translate(src)
                if tr is None:
                    d_decl = declared_entry(decl, src, e.get("inventoryId"), k)
                    if d_decl:
                        declared.append(d_decl)
                        continue
                    tot += 1
                    bad.append(("%s/%s" % (e.get("inventoryId"), k), src.replace("\n", " "),
                                "[PoB2 无此规则]"))
                    continue
                tot += 1
                want = [x.strip() for x in str(tr).split(" ||| ")]
                # ★ 附魔/点化配置行比对口径（修3，根因=C 比对口径）：国服行形如
                #   "配置 [stat_key|显示名]"，方括号里的 key 段（如 energy_shield_recovery13）
                #   是 GGG 的 stat 键标识（PoB2 tree.lua 里的键名），其中的数字是键名的一部分，
                #   不是词缀数值；GGG 自己的 CN 显示文本（TradeSiteStats_CN.lua:9135
                #   "配置 灵魂子午线"，stat id explicit.stat_2954116742|52971）无数字，
                #   EN 侧（TradeSiteStats.lua:9128 "Allocates The Soul Meridian"）也无数字。
                #   所以配置行的数值比对只取显示名段；普通词缀口径不变。
                _m_cfg = re.match(r"^配置 \[[^|\]]*\|([^\]]*)\]$", src)
                srcn = nums("配置 " + _m_cfg.group(1)) if _m_cfg else nums(src)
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
    if declared:
        print("已声明 pob2_not_modeled（不计入失败，供核对）: %d 条" % len(declared))
        for d in declared:
            print("  - %s/%s %s" % (d["slot"], d["field"], d["cn"][:52]))
        print("##DECLARED## " + json.dumps(declared, ensure_ascii=False))
    if bad:
        print("\n未对齐明细:")
        for slot, src, why in bad[:24]:
            print("  X %-22s %-54s %s" % (slot, src[:54], why))
        return 1
    print("验收通过：所有词缀的数值与国服原文逐位一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
