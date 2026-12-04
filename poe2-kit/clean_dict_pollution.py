#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""词典污染清理：剔除【PoE1 遗留】的基础类型条目。

★ 判据（两个独立硬判据，都不靠猜）：
   判据 A（官方）：中文基底名不在【国服 GGG 官方 PoE2 items】里 -> 该基底国服 PoE2 不存在
   判据 B（引擎）：英文基底名不在【PoB2 Data/Bases/*.lua 的 itemBases】里 -> 引擎不认识

★ 剔除规则（保守）：**只有 A 与 B 同时判污染才剔除**。
   只被 A 判的（官方清单没有、但引擎认识）-> 可能是官方数据不全，保留并报告；
   只被 B 判的（引擎没有、但官方有）-> 可能是引擎未收录，保留并报告。

★ 为什么不一刀切：剔错了会让真实装备退化成 rare（丢固有词缀）——
   那比留着 1 代条目更糟。宁可报告，不可静默丢失。

用法：
    python poe2-kit/clean_dict_pollution.py            # 只报告
    python poe2-kit/clean_dict_pollution.py --apply    # 剔除并写回
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
sys.path.insert(0, str(HERE))
import market_cn  # noqa: E402
from verify_market import pob2_item_bases  # noqa: E402


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="写回（默认只报告）")
    ap.add_argument("--out", default=None, help="报告输出路径")
    a = ap.parse_args()

    off = market_cn.official_bases()
    eng = pob2_item_bases()
    if not off:
        print("没有官方快照 —— 先跑 python poe2-kit/market_cn.py --refresh")
        return 2
    p = DATA / "base_cn_en_full.json"
    items = json.loads(p.read_text(encoding="utf-8"))

    buckets = {"both": [], "cn_only": [], "en_only": []}
    for b in items:
        cn_bad = b.get("cn") not in off
        en_bad = b.get("en") not in eng
        if cn_bad and en_bad:
            buckets["both"].append(b)
        elif cn_bad:
            buckets["cn_only"].append(b)
        elif en_bad:
            buckets["en_only"].append(b)

    print("=" * 78)
    print("词典污染扫描（基底共 %d 条）" % len(items))
    print("-" * 78)
    print("  A+B 双判污染（确定性 1 代遗留，可剔）: %d" % len(buckets["both"]))
    print("  仅 A 判（官方清单没有，引擎认识）    : %d" % len(buckets["cn_only"]))
    print("  仅 B 判（引擎没有，官方有）          : %d" % len(buckets["en_only"]))
    for b in buckets["both"][:20]:
        print("    [剔] %s -> %s" % (b.get("cn"), b.get("en")))
    for b in buckets["cn_only"][:10]:
        print("    [留] %s -> %s（引擎认识，官方清单没有）" % (b.get("cn"), b.get("en")))
    for b in buckets["en_only"][:10]:
        print("    [留] %s -> %s（官方有，引擎未收录）" % (b.get("cn"), b.get("en")))

    report = {
        "total": len(items),
        "removed": [{"cn": b.get("cn"), "en": b.get("en")} for b in buckets["both"]],
        "kept_cn_only": [{"cn": b.get("cn"), "en": b.get("en")} for b in buckets["cn_only"]],
        "kept_en_only": [{"cn": b.get("cn"), "en": b.get("en")} for b in buckets["en_only"]],
    }
    # ★ 双判污染（官方无 + 引擎无）-> 剔除：PoB2 都不认识，留着无用
    if a.apply and buckets["both"]:
        drop = set(id(b) for b in buckets["both"])
        keep = [b for b in items if id(b) not in drop]
        p.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
        print("  已写 %s：%d -> %d 条" % (p, len(items), len(keep)))
    else:
        print("  （未写回；加 --apply 才剔除）")
    # ★ 单判「官方无、引擎有」的条目：**保留**（不删！删了若真角色在用会静默丢装备），
    #   但要单独成清单 -> 报告与转换器据此显式提示（显式报错 > 静默错误）
    onlyA = [{"cn": b.get("cn"), "en": b.get("en")} for b in buckets["cn_only"]]
    op = DATA / "base_not_in_official.json"
    op.write_text(json.dumps(onlyA, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  官方清单外（引擎认识）的基底：%d 条 -> %s（保留 + 标记）" % (len(onlyA), op.name))
    if a.out:
        Path(a.out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print("  报告: %s" % a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
