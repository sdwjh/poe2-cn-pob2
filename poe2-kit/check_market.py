#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""市场层判据检查（层 5 的 J5-1 ~ J5-7）。

★ 只读产物 + 断言，**不做任何计算/转换**（★ 本文件不碰 PoB2、不碰国服 API）。
★ 失败时按统一四段输出：期望 / 实际 / 位置 / 建议动作。

★ 判据来源：poe2-dev/JUDGE-CRITERIA.md（第 5 节）。

用法:
    python poe2-kit/check_market.py --data-dir <角色产物目录>
    python poe2-kit/check_market.py --data-dir <dir> --json
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ★ 市场产物文件名（★ 数据层产物，不是角色产物）
ARTIFACTS = ("market_swap.json", "market_gap.json", "market_find_ring.json",
             "market_find_jewel.json", "mf_ring.json", "mf_jewel.json",
             "mf_body.json", "mf_weapon.json", "market_jewel.json",
             # ★ 按名精确搜的产物（★ 名字由 --name 决定，★ 这里列出已知的）
             "mf_kalandra.json", "mf_heart.json", "mf_calamity.json")

# ★ 币种折算表（★ 只列确知比例的；机会币等不猜比例 -> 不折算 -> J5-4 判它「不折算」并要求标注）
KNOWN_CURRENCY = {"exalted": 1.0, "regal": 0.05, "chaos": 0.0012}
# ★ alch/fusing/annul **不折算**：★ PoE2 货币间没有固定汇率（价格浮动），
#   ★ 跨币种折算属「推算」-> ★ 违反「只提供数据，不做推算」-> ★ 只标「未折算」
UNCONVERTED_CURRENCY = {"chance", "mirror", "vaal", "awakened-sextant",
                      "alch", "fusing", "annul"}

# ★ PoB2 官方的交易搜索深链形态（TradeQuery.lua:1398）
#   https://poe.game.qq.com/trade2/search/<league>/<B64GzipEncode(query)>
CANONICAL_URL = re.compile(r"^https://poe\.game\.qq\.com/trade2/search/[^/]+/[A-Za-z0-9_\-]+$")


class Report(object):
    def __init__(self):
        self.items = []
        self.details = []

    def add(self, tag, label, ok, total, detail=None):
        self.items.append({"tag": tag, "label": label, "ok": int(ok),
                           "total": int(total),
                           "pct": (100.0 * ok / total) if total else 0.0,
                           "pass": bool(total) and int(ok) == int(total)})
        if detail:
            self.details.append(detail)

    def allpass(self):
        return all(i["pass"] for i in self.items)


def _load(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return None


def _rows_of(art):
    """★ 市场产物的行数组（不同模块字段名不同）。"""
    if not isinstance(art, dict):
        return []
    for k in ("marketRows", "rows"):
        v = art.get(k)
        if isinstance(v, list):
            return v
    return []


def check(data_dir, rep):
    dd = Path(data_dir)
    cd = _load(dd / "char_data.json") or {}
    league = ((cd.get("character") or {}).get("leagueName") or "").strip()

    # ---------- 收集市场产物 ----------
    arts = []
    for name in ARTIFACTS:
        p = dd / name
        if not p.is_file():
            continue
        art = _load(p)
        if art is None:
            continue
        arts.append((name, art, _rows_of(art)))

    if not arts:
        rep.add("J5-0", "有市场产物", 0, 1,
                "期望: 至少 1 个市场产物\n实际: 0 个\n位置: %s\n建议: 先跑 market_find/market_swap" % dd)
        return
    rep.add("J5-0", "有市场产物", 1, 1)

    # ---------- J5-1 联赛 = 角色当前赛季 ----------
    ok = 0
    total = 0
    for name, art, rows in arts:
        if not rows:
            continue
        total += 1
        got = str(art.get("league") or "").strip()
        if league and got == league:
            ok += 1
        else:
            rep.details.append(
                "[J5-1] \u8054\u8d5b != \u89d2\u8272\u5f53\u524d\u8d5b\u5b63\n"
                "  \u671f\u671b: %s\n  \u5b9e\u9645: %s\n  \u4f4d\u7f6e: %s -> league\n"
                "  \u5efa\u8bae: \u6539\u7528 character.leagueName\uff08\u7981\u300c\u6c38\u4e45\u533a\u300d\uff09"
                % (league or "(\u672a\u77e5)", got or "(\u7f3a)", name))
    if total:
        rep.add("J5-1", "\u8054\u8d5b=\u89d2\u8272\u5f53\u524d\u8d5b\u5b63", ok, total)

    # ---------- J5-2 accepted 标记 ----------
    ok = 0
    total = 0
    for name, art, rows in arts:
        if not rows:
            continue
        for i, r in enumerate(rows):
            total += 1
            if isinstance(r, dict) and isinstance(r.get("accepted"), bool):
                ok += 1
            else:
                rep.details.append(
                    "[J5-2] \u884c\u7f3a accepted \u6807\u8bb0\n"
                    "  \u671f\u671b: accepted \u4e3a bool\n  \u5b9e\u9645: %r\n  \u4f4d\u7f6e: %s -> rows[%d]\n"
                    "  \u5efa\u8bae: \u5728\u6d4b\u91cf\u5c42\u56de\u5199 accepted\uff08\u57fa\u7ebf\u6bd4\u5bf9\uff09"
                    % (r.get("accepted") if isinstance(r, dict) else r, name, i))
    if total:
        rep.add("J5-2", "\u6bcf\u884c\u5e26 accepted", ok, total)

    # ---------- J5-3 \u771f 0 vs \u6ca1\u751f\u6548 ----------
    ok = 0
    total = 0
    for name, art, rows in arts:
        if not rows:
            continue
        total += 1
        ds = [r.get("dpsDelta") for r in rows if isinstance(r, dict)]
        ds = [d for d in ds if isinstance(d, (int, float))]
        if not ds:
            ok += 1
            continue
        if any(abs(d) > 1e-9 for d in ds):
            ok += 1
            continue
        why = art.get("zeroReason") or art.get("allZeroReason")
        if why:
            ok += 1
        else:
            rep.details.append(
                "[J5-3] \u5168\u6279 \u0394=0 \u4f46\u6ca1\u8bf4\u660e\u539f\u56e0\n"
                "  \u671f\u671b: \u4ea7\u7269\u5e26 zeroReason\uff08\u533a\u5206\u300c\u771f 0\u300d\u4e0e\u300c\u672a\u751f\u6548\u300d\uff09\n"
                "  \u5b9e\u9645: \u65e0 zeroReason\uff0c\u4e14 %d \u884c \u7684\u0394DPS \u5168\u4e3a 0\n  \u4f4d\u7f6e: %s\n"
                "  \u5efa\u8bae: \u533a\u5206\u5e76\u5199\u660e\uff08\u5982\u300c\u57fa\u5e95\u7c7b\u578b\u4e0d\u5339\u914d\u300d\uff09"
                % (len(ds), name))
    if total:
        rep.add("J5-3", "\u5168 0 \u65f6\u5fc5\u987b\u8bf4\u660e\u539f\u56e0", ok, total)

    # ---------- J5-4 \u5e01\u79cd\u8986\u76d6 ----------
    ok = 0
    total = 0
    for name, art, rows in arts:
        for r in rows:
            if not isinstance(r, dict):
                continue
            pr = r.get("price") or {}
            cur = str(pr.get("currency") or "").strip()
            if not cur:
                continue
            total += 1
            if cur in KNOWN_CURRENCY:
                ok += 1
            elif cur in UNCONVERTED_CURRENCY:
                # \u4e0d\u786e\u77e5\u6bd4\u4f8b\u7684\u5e01\u79cd -> \u4e0d\u6298\u7b97\u662f\u5bf9\u7684\uff0c\u4f46\u8981\u6c42\u663e\u5f0f\u6807\u6ce8
                if r.get("priceExalt") is None and (art.get("unconvertedCurrency") or {}).get(cur):
                    ok += 1
                else:
                    rep.details.append(
                        "[J5-4] \u5e01\u79cd\u672a\u6298\u7b97\u4e14\u672a\u6807\u6ce8\n"
                        "  \u671f\u671b: \u65e0\u786e\u77e5\u6bd4\u4f8b\u7684\u5e01\u79cd\u9700\u5728 unconvertedCurrency \u4e2d\u58f0\u660e\n"
                        "  \u5b9e\u9645: %s \u672a\u58f0\u660e\n  \u4f4d\u7f6e: %s -> %s\n"
                        "  \u5efa\u8bae: \u52a0\u5165 art[\"unconvertedCurrency\"][\"%s\"] = True"
                        % (cur, name, r.get("name") or "(unnamed)", cur))
            else:
                rep.details.append(
                    "[J5-4] \u672a\u77e5\u5e01\u79cd\n"
                    "  \u671f\u671b: \u5e01\u79cd\u5728\u6298\u7b97\u8868\u5185\uff0c\u6216\u5df2\u663e\u5f0f\u58f0\u660e\u4e0d\u6298\u7b97\n"
                    "  \u5b9e\u9645: \u5e01\u79cd %r \u4e0d\u5728\u8868\u5185\n  \u4f4d\u7f6e: %s -> %s\n"
                    "  \u5efa\u8bae: \u8865\u5165\u6298\u7b97\u8868\uff08\u4e0d\u786e\u77e5\u6bd4\u4f8b\u7684\u5e01\u79cd\u4e0d\u786e\u5b9a\u6bd4\u4f8b\uff09"
                    % (cur, name, r.get("name") or "(unnamed)"))
    if total:
        rep.add("J5-4", "\u5e01\u79cd\u5747\u5728\u6298\u7b97\u8868\u6216\u5df2\u58f0\u660e", ok, total)

    # ---------- J5-5 \u94fe\u63a5\u5f62\u6001 ----------
    ok = 0
    total = 0
    for name, art, rows in arts:
        for i, r in enumerate(rows):
            if not isinstance(r, dict):
                continue
            u = str(r.get("url") or "")
            if not u:
                continue
            total += 1
            if CANONICAL_URL.match(u):
                ok += 1
            else:
                rep.details.append(
                    "[J5-5] \u94fe\u63a5\u4e0d\u662f PoB2 \u5b98\u65b9\u5f62\u6001\n"
                    "  \u671f\u671b: https://poe.game.qq.com/trade2/search/<league>/<B64Gzip>\n"
                    "  \u5b9e\u9645: %s\n  \u4f4d\u7f6e: %s -> rows[%d].url\n"
                    "  \u5efa\u8bae: \u7528 PoB2 \u7684 query \u5f62\u6001\uff08status/stats/name/type \u5728 query \u5c42\uff09\u91cd\u5efa\u94fe\u63a5"
                    % (u[:160], name, i))
    if total:
        rep.add("J5-5", "\u94fe\u63a5\u4e3a PoB2 \u5b98\u65b9\u5f62\u6001", ok, total)

    # ---------- J5-6 \u6293\u53d6\u65f6\u95f4 ----------
    ok = 0
    total = 0
    for name, art, rows in arts:
        if not rows:
            continue
        total += 1
        if art.get("fetchedAt"):
            ok += 1
        else:
            rep.details.append(
                "[J5-6] \u4ea7\u7269\u7f3a\u6293\u53d6\u65f6\u95f4\u6233\n"
                "  \u671f\u671b: fetchedAt\n  \u5b9e\u9645: \u65e0\n  \u4f4d\u7f6e: %s\n"
                "  \u5efa\u8bae: \u5199\u5165\u5e02\u573a\u4ea7\u7269\u65f6\u8bb0\u4e00\u6b21\u6293\u53d6\u65f6\u95f4"
                % name)
    if total:
        rep.add("J5-6", "\u5e02\u573a\u4ea7\u7269\u5e26\u6293\u53d6\u65f6\u95f4", ok, total)

    # ---------- J5-7 \u6765\u6e90 ----------
    ok = 0
    total = 0
    for name, art, rows in arts:
        if not rows:
            continue
        total += 1
        src = str(art.get("source") or "")
        if "trade2" in src or "GGG" in src:
            ok += 1
        else:
            rep.details.append(
                "[J5-7] \u5e02\u573a\u6570\u636e\u6765\u6e90\u672a\u58f0\u660e\n"
                "  \u671f\u671b: source \u5305\u542b GGG/trade2\n  \u5b9e\u9645: %r\n  \u4f4d\u7f6e: %s\n"
                "  \u5efa\u8bae: \u5728\u4ea7\u7269\u91cc\u5199\u660e\u6765\u6e90\uff08\u4e0d\u6df7\u7528\u8bcd\u5178/\u63a8\u6d4b\u503c\uff09"
                % (src or None, name))
    if total:
        rep.add("J5-7", "\u5e02\u573a\u6570\u636e\u6765\u6e90\u5df2\u58f0\u660e", ok, total)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    rep = Report()
    check(dd, rep)
    if a.json:
        print(json.dumps({"items": rep.items, "details": rep.details,
                          "allPass": rep.allpass()}, ensure_ascii=False, indent=1))
        return 0 if rep.allpass() else 1
    for it in rep.items:
        print("[%s] %s: %d/%d = %.1f%%" % (it["tag"], it["label"], it["ok"],
                                          it["total"], it["pct"]))
    _by = {}
    for d in rep.details:
        _t = d.split("]")[0].strip("[")
        _by.setdefault(_t, []).append(d)
    for _t, _ds in _by.items():
        for _d in _ds[:5]:
            print(_d)
        if len(_ds) > 5:
            print("[%s] ... 另有 %d 条同类（完整列表见 --json）" % (_t, len(_ds) - 5))
    if rep.allpass():
        print("\u9a8c\u6536\u901a\u8fc7")
        return 0
    print("\u9a8c\u6536\u4e0d\u901a\u8fc7")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
