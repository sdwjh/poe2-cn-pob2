#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重建 stat_templates.json（GGG stat id 锚定的词缀模板库）。

为什么需要这个脚本：
  stat_templates.json 是**版本绑定**的数据（ 它的 cn 是国服词缀文案， 而 GGG 1.0
  改写了 600+ 条国服文案）。 版本更新后必须跟着重建。

数据来源（三条，与 poe2-dev/FORMULA.md 2.2 一致）：
  - CN 侧：GGG 国服 trade API data/stats（ data/market_cn/stats.json）
  - EN 侧：PoB2 Data/TradeSiteStats.lua（ stat id -> 英文原文， 权威）
  - 引擎的 Data/ModCache.lua 是**按文本**索引的（ 给不了 id 映射）， 不参与

 累加而非替换：
  同一个 stat id 在 1.0 里可能换了国服文案。 旧文案要留着，
   否则 1.0 之前采集的样本会全部翻译失败（ 词缀静默丢失）。

用法:
  python poe2-kit/build_stat_templates.py            # 重建并落盘
  python poe2-kit/build_stat_templates.py --check    # 只报告差异，不落盘
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ENGINE = HERE.parent / "poe2-engine" / "PoE2Game"

SNAPSHOT = DATA / "market_cn" / "stats.json"
TEMPLATES = DATA / "stat_templates.json"
TRADE_STATS = ENGINE / "Data" / "TradeSiteStats.lua"

_ID_TEXT = re.compile(r'\["id"\]\s*=\s*"([^"]+)"[\s\S]{0,120}?\["text"\]\s*=\s*"((?:[^"\\]|\\.)*)"')


def engine_texts():
    """stat id -> 英文原文（ 取引擎的 TradeSiteStats.lua）。"""
    out = {}
    if not TRADE_STATS.is_file():
        return out
    text = TRADE_STATS.read_text(encoding="utf-8", errors="replace")
    for m in _ID_TEXT.finditer(text):
        if m.group(1) not in out:
            out[m.group(1)] = m.group(2)
    return out


def snapshot_texts():
    """stat id -> 国服文案（ 取国服 trade API 快照）。"""
    out = {}
    if not SNAPSHOT.is_file():
        return out
    data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    for seg in (data.get("result") or []):
        for e in (seg.get("entries") or []):
            if e.get("id") and e.get("text") and e["id"] not in out:
                out[e["id"]] = e["text"]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只报告，不落盘")
    a = ap.parse_args()

    base = []
    if TEMPLATES.is_file():
        try:
            base = json.loads(TEMPLATES.read_text(encoding="utf-8"))
        except Exception:
            base = []
    eng = engine_texts()
    cn = snapshot_texts()
    print("基线 stat_templates: %d 条" % len(base))
    print("引擎 stat id: %d 个" % len(eng))
    print("国服快照 stat id: %d 个" % len(cn))

    have = set((x.get("id"), x.get("cn")) for x in base)
    added = []
    no_en = []
    for sid, text in cn.items():
        if (sid, text) in have:
            continue
        en = eng.get(sid)
        if not en:
            no_en.append((sid, text))
            continue
        added.append({"id": sid, "cn": text, "en": en})
    #  旧文案对应的 id 若 EN 变了， 也要更新（ 同一个 id 的 en 以引擎为准）
    _eng_updated = 0
    for x in base:
        _e = eng.get(x.get("id"))
        if _e and x.get("en") and x["en"] != _e:
            x["en"] = _e
            _eng_updated += 1

    print("")
    print("新增条目（ 国服 1.0 新文案）: %d 条" % len(added))
    for x in added[:10]:
        print("  %-34s %s" % (x["id"], x["cn"][:44]))
    print("旧条目的 EN 按引擎更新: %d 条" % _eng_updated)
    print("只在国服、引擎无 EN（ 需人工补）: %d 条" % len(no_en))
    for sid, text in no_en[:12]:
        print("  %-34s %s" % (sid, text[:40]))

    if a.check:
        print("")
        print("(--check: 未落盘)")
        return 0
    out = base + added
    # 历史兼容标记：当前官方快照里已没有的 stat id，保留是为了让 1.0 之前采集的样本
    #   仍能翻译（同一 id 的国服文案被 1.0 改写过，旧文案也要留着）。
    #   这类条目不计入 M3 的版本对齐统计（它们对当前版本无意义）。
    _live_ids = set(cn.keys())
    _legacy = 0
    for x in out:
        if x.get("id") in _live_ids:
            x.pop("legacy", None)
        else:
            if not x.get("legacy"):
                _legacy += 1
            x["legacy"] = True
    TEMPLATES.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("历史兼容条目（当前版本已无此 stat）: %d 条" % _legacy)
    print("")
    print("已写 %s（%d 条）" % (TEMPLATES, len(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
