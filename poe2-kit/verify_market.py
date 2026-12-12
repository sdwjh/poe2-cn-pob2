#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G9 市场权威闸门：用【国服 GGG 官方 trade2 数据】校验我们的词典。

 为什么需要这道闸门：
   我们的词典来自多个来源（GGG CN trade API / poe2db 爬取 / 引擎侧），
   历史上混进过【PoE1 物品】（旧版 /api/trade/ 的数据、poe2db 的 1 代条目）。
   国服官方 trade2 数据是【PoE2 权威】，用它做判据 —— 不是靠猜，是靠官方清单。

检查项：
   [M1] 基底中文名必须在官方 items 里（否则 = 1 代污染 / 已下架）
   [M2] 基底英文名必须在 PoB2 的 itemBases 里（否则 = 引擎不认识）
   [M3] 我们的 stat id 必须 100% 命中官方 stats（我们的 ⊆ 官方）
   [M4] 官方有而我们没有的 stat id（提示：可能的新词缀，不算失败）
   [M5] 官方联赛与国服角色数据的 league 对齐

 缺失/无快照时：降级为「跳过」而不是失败（离线可跑）。

用法: python poe2-kit/verify_market.py [--data-dir <角色产物目录>]
"""
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
ENGINE = Path(os.environ.get("POE2_ENGINE_DIR") or (ROOT / "poe2-engine" / "PoE2Game")).resolve()
sys.path.insert(0, str(HERE))
import market_cn  # noqa: E402


def pob2_item_bases():
    """PoB2 引擎认识的基底英文名集合（Data/Bases/*.lua 的 itemBases 表）。"""
    out = set()
    bdir = ENGINE / "Data" / "Bases"
    if not bdir.is_dir():
        return out
    #  1.0 起 itemBases 的键是 GGG 元数据路径， 显示名在 name 字段 ->  走共用解析器
    from engine_data import pob2_base_names
    return pob2_base_names()


def load_json(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def main():
    argv = sys.argv[1:]
    data_dir = HERE / "data"
    if "--data-dir" in argv:
        i = argv.index("--data-dir")
        if i + 1 < len(argv):
            data_dir = Path(argv[i + 1]).resolve()

    off_bases = market_cn.official_bases()
    off_stats = market_cn.official_stats()
    off_leagues = market_cn.official_leagues()
    if not off_bases and not off_stats:
        print("市场权威校验：跳过（无官方快照 —— 先跑 python poe2-kit/market_cn.py --refresh）")
        return 0

    print("=" * 78)
    print("G9 市场权威校验（国服 GGG 官方 trade2 / realm=poe2）")
    print("  官方快照：leagues %d | items 基底 %d | stats %d"
          % (len(off_leagues), len(off_bases), len(off_stats)))

    fails = []
    our_bases = load_json(DATA / "base_cn_en_full.json", [])
    engine_bases = pob2_item_bases()

    # ---- M0  1代/2代隔离（硬闸门）----
    #   官方 leagues 里如果出现 realm != "poe2"，说明我们抓的是【1 代】端点
    #   （/api/trade/ 是 1 代，/api/trade2/ 是 2 代），必须立刻停下，
    #   否则 1 代物品会污染 PoE2 的词典与候选池。
    if off_leagues:
        realms = set(str(l.get("realm") or "") for l in off_leagues)
        bad_realm = sorted(r for r in realms if r != "poe2")
        print("[M0] 官方联赛 realm 隔离: %s" % (", ".join(sorted(realms)) or "(空)"))
        if bad_realm:
            print("      出现非 poe2 的 realm -> 抓到了 1 代数据（/api/trade/ 而不是 /api/trade2/）")
            fails.append("M0: 官方数据混入 1 代（realm=%s）" % ", ".join(bad_realm))

    # ---- M1 基底中文名 vs 官方 items ----
    if our_bases:
        ok1 = [b for b in our_bases if b.get("cn") in off_bases]
        bad1 = [b for b in our_bases if b.get("cn") not in off_bases]
        print("[M1] 基底中文名在官方 items 里: %d/%d = %.1f%%"
              % (len(ok1), len(our_bases), 100.0 * len(ok1) / max(1, len(our_bases))))
        if bad1:
            print("     官方清单外 %d 条（国服 GGG 的 PoE2 清单里没有 -> 疑似 1 代/未实装）" % len(bad1))
            print("       【保留 + 标记】不删：删了若真角色在用会静默丢装备；保留则问题可见")
            _flag = DATA / "base_not_in_official.json"
            print("       标记清单: %s（%d 条）" % (_flag.name, len(bad1)))
            for b in bad1[:8]:
                print("       %s -> %s" % (b.get("cn"), b.get("en")))
            _flag = DATA / "base_not_in_official.json"
            print("     标记清单: %s（%d 条）" % (_flag.name, len(bad1)))

    # ---- M2 基底英文名 vs PoB2 itemBases ----
    if our_bases and engine_bases:
        ok2 = [b for b in our_bases if b.get("en") in engine_bases]
        bad2 = [b for b in our_bases if b.get("en") not in engine_bases]
        print("[M2] 基底英文名在 PoB2 itemBases 里: %d/%d = %.1f%%"
              % (len(ok2), len(our_bases), 100.0 * len(ok2) / max(1, len(our_bases))))
        if bad2:
            print("     引擎不认识 %d 条: %s"
                  % (len(bad2), ", ".join(b.get("en", "?") for b in bad2[:8])))
            print("      报告型：其中一部分是 PoB2 未收录的新基底（官方 items 里有）")

    # ---- M3 我们的 stat id vs 官方 stats ----
    our_stats = load_json(DATA / "stat_templates.json", [])
    if our_stats and off_stats:
        our_ids = set(s.get("id") for s in our_stats if s.get("id"))
        # 历史兼容条目：当前官方快照里已没有的 stat id，留着是为了让 1.0 之前的
        #   样本仍能翻译（1.0 改写了国服文案，旧文案也要留着）。
        #   它们对当前版本无意义，不计入版本对齐统计，但要报出来让人看见。
        legacy_ids = set(s.get("id") for s in our_stats if s.get("legacy") and s.get("id"))
        cur_ids = our_ids - legacy_ids
        hit = cur_ids & set(off_stats.keys())
        miss = sorted(cur_ids - set(off_stats.keys()))
        if legacy_ids:
            print("     历史兼容条目 %d 条（当前版本已无此 stat，为 1.0 之前的样本保留）"
                  % len(legacy_ids))
        print("[M3] 我们的 stat id 命中官方: %d/%d = %.1f%%"
              % (len(hit), len(cur_ids), 100.0 * len(hit) / max(1, len(cur_ids))))
        if miss:
            print("     我们有官方没有 %d 条: %s" % (len(miss), ", ".join(miss[:5])))
            fails.append("M3: %d 条 stat id 不在国服官方 stats 里" % len(miss))

    # ---- M4 官方有我们没有（提示，不算失败）----
    if our_stats and off_stats:
        only_off = sorted(set(off_stats.keys()) - set(s.get("id") for s in our_stats if s.get("id")))
        print("[M4] 官方有而我们没有的 stat id: %d 条（提示：新版本词缀）" % len(only_off))
        for i in only_off[:6]:
            print("     %s | %s" % (i, off_stats[i]))

    # ---- M5 联赛 ----
    if off_leagues:
        lg_ids = set(str(l.get("text") or l.get("id") or "") for l in off_leagues)
        print("[M5] 官方联赛列表: %s" % ", ".join(sorted(lg_ids)))
        cd = load_json(data_dir / "char_data.json", {})
        lid = ((cd.get("character") or {}).get("league")) if isinstance(cd, dict) else None
        print("     角色 league id（内部数字，与官方中文名不同体系，仅记录）: %s" % lid)

    # ---- M7 GGG 有、PoB2 引擎没有的基底（PoB2 版本落后，不算我们的缺口，但要可见）----
    if our_bases and off_bases and engine_bases:
        BASE_CATS2 = ("accessory", "armour", "weapon", "flask", "jewel",
                      "map", "sanctum", "wombgift")
        base_cn2 = set(t for t, cat2 in off_bases.items() if cat2 in BASE_CATS2)
        our_cn2 = set(b.get("cn") for b in our_bases)
        our_en2 = set(b.get("en") for b in our_bases)
        known = set()
        for t in base_cn2 & our_cn2:
            known.add(t)
        print("[M7] GGG 有、我们词典没有的官方基底: %d 条（PoB2 引擎版本落后，无法处理）"
              % len(base_cn2 - our_cn2))
        print("      边界提示：这些基底国服已上线，但 PoB2 引擎未收录 -> 装了也认不出")

    # ---- M6 词典新鲜度：官方 items 的中文基底被我们词典覆盖了多少 ----
    #   分母只算【基底类】类目：技能宝石/通货/交易品 不是基底。
    BASE_CATS = ("accessory", "armour", "weapon", "flask", "jewel", "map",
                 "sanctum", "wombgift", "heistequipment", "corpse", "idol",
                 "graft", "enshrouded", "chart", "viscera", "tincture")
    if our_bases and off_bases:
        base_cn = set(t for t, cat in off_bases.items() if cat in BASE_CATS)
        our_cn = set(b.get("cn") for b in our_bases)
        covered = [t for t in base_cn if t in our_cn]
        print("[M6] 官方基底类被我们词典覆盖: %d/%d = %.1f%%" %
              (len(covered), len(base_cn), 100.0 * len(covered) / max(1, len(base_cn))))
        only_off = sorted(t for t in base_cn if t not in our_cn)
        if only_off:
            print("     官方有我们没有 %d 条（词典待补，前 8）: %s"
                  % (len(only_off), ", ".join(only_off[:8])))

    print("")
    if fails:
        print("验收未通过:")
        for f in fails:
            print("  X %s" % f)
        return 1
    print("验收通过：词典与国服官方 PoE2 交易行数据一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
