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





# J5-8：advice.live 的 reason 必须指向实测（★ 非推断）

MEASURED_MARK = "\u5b9e\u6d4b"



# J5-9：fact_card 的缺口必须标明来自 PoB2 实测（★ 非估计）

FACT_SOURCE_MARK = "PoB2"

NON_ESTIMATE_MARK = "\u4e0d\u63a8\u7b97"



# ★ PoB2 官方的交易搜索深链形态（TradeQuery.lua:1398）

#   https://poe.game.qq.com/trade2/search/<league>/<B64GzipEncode(query)>

CANONICAL_URL = re.compile(r"^https://poe\.game\.qq\.com/trade2/search/[^/]+/[A-Za-z0-9_\-]+$")

# 报告里「在售市场 / 可购买」小节标题（用于判 accepted=null 不得出现在可购买小节）
PURCHASABLE_HEADINGS = ("## 在售市场", "### 在售市场", "## 可购买", "### 可购买")





def _find_report(dd):
    """找报告文件（★ 判据读的是产物实际在哪，★ 不是约定在哪）。

    候选顺序：角色目录下的 bd_report.md / regress_report.md，
    ★ 再回退到 kit 目录的同名文件。
    """
    dd = Path(dd)
    cands = []
    for _base in (dd, HERE):
        for _name in ("bd_report.md", "regress_report.md"):
            cands.append(_base / _name)
    for _p in cands:
        if _p.is_file():
            return _p
    return dd / "bd_report.md"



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







def violations_j5_8(advice):

    """J5-8：advice.live 每条 reason 指向实测产物（非推断）。



    判定：reason 以「实测」开头，★ 且带 source（★ 说清来自哪个维度）。

    返回 [(说明, 细节)]。

    """

    out = []

    for _i, _x in enumerate(((advice or {}).get("live") or [])):

        _r = str(_x.get("reason") or "")

        if MEASURED_MARK not in _r:

            out.append(("reason \u4e0d\u6307\u5411\u5b9e\u6d4b",

                        "live[%d] reason=%s" % (_i, _r[:80] or "(\u7a7a)")))

            continue

        if not str(_x.get("source") or "").strip():

            out.append(("\u7f3a source",

                        "live[%d] \u6ca1\u8bf4\u6e05\u6765\u81ea\u54ea\u4e2a\u7ef4\u5ea6" % _i))

    return out





def violations_j5_9(fact_card):

    """J5-9：缺口来自 fact_card.gaps（PoB2 实测），★ 不是估计。



    判定：fact_card.source 标明来自 PoB2 且声明「不推算」，

    ★ 且 gaps 里真的有数值（★ 有缺口结构、★ 数值非空）。

    返回 [(说明, 细节)]。

    """

    out = []

    _fc = fact_card or {}

    _src = str(_fc.get("source") or "")

    if not _src:

        out.append(("\u7f3a source", "fact_card \u6ca1\u8bf4\u660e\u7f3a\u53e3\u6765\u81ea\u54ea\u91cc"))

    else:

        if FACT_SOURCE_MARK not in _src:

            out.append(("source \u4e0d\u6307\u5411 PoB2", "source=%s" % _src[:80]))

        if NON_ESTIMATE_MARK not in _src:

            out.append(("source \u672a\u58f0\u660e\u975e\u4f30\u7b97", "source=%s" % _src[:80]))

    _gaps = _fc.get("gaps") or {}

    if not _gaps:

        out.append(("gaps \u4e3a\u7a7a", "fact_card \u6ca1\u6709\u7f3a\u53e3\u6570\u636e"))

        return out

    # gaps.resists 里每种抗性都要有 current/cap/gap 三个实测值

    _res = _gaps.get("resists") or {}

    if not _res:

        out.append(("gaps.resists \u4e3a\u7a7a", "\u6ca1\u6709\u6297\u6027\u7f3a\u53e3\u6570\u636e"))

    for _e, _v in sorted(_res.items()):

        if not isinstance(_v, dict):

            out.append(("\u6297\u6027\u7f3a\u53e3\u975e\u5b57\u5178", "%s=%r" % (_e, _v)))

            continue

        for _f in ("current", "cap", "gap"):

            if _v.get(_f) is None:

                out.append(("\u6297\u6027\u7f3a\u53e3\u7f3a\u5b9e\u6d4b\u503c",

                            "%s \u7f3a %s" % (_e, _f)))

    return out



def _purchasable_ids(report_text):

    """ 报告里「在售市场 / 可购买」小节提到的条目 id（ 用于判 accepted=null 不得进可购买小节）。"""

    ids = set()

    lines = (report_text or "").replace("\r\n", "\n").split("\n")

    inside = False

    for line in lines:

        if line.startswith("#"):

            inside = any(line.startswith(h) for h in PURCHASABLE_HEADINGS)

            continue

        if not inside or not line.strip().startswith("- "):

            continue

        first = line.strip()[2:].split(" | ")[0].strip()

        if first:

            ids.add(first)

    return ids





def violations_j5_2(arts, report_text, source):

    """ J5-2： 市场建议必须带 accepted（true/false/null）；



     accepted=true 必须有**官方深链**； accepted=null 不得出现在可购买小节。



    arts： [(产物名, 产物对象, 行数组)]； report_text： 报告全文。

    """

    out = []

    _purch = _purchasable_ids(report_text)

    for name, art, rows in arts or []:

        for i, r in enumerate(rows or []):

            if not isinstance(r, dict):

                continue

            acc = r.get("accepted", "__MISSING__")

            url = r.get("url")

            rid = r.get("id") or r.get("name") or ("rows[%d]" % i)

            if acc == "__MISSING__":

                _m = ("[J5-2] 市场条目 %s 缺 accepted 字段\n"

                      "  期望: accepted ∈ {true, false, null}\n"

                      "  实际: 字段不存在\n"

                      "  位置: %s -> rows[%d]\n"

                      "  建议: 在测量层回写 accepted（ 区分「真 0」与「没生效」）")

                out.append({"id": rid, "text": _m % (rid, name, i)})

                continue

            if acc not in (True, False, None):

                _m = ("[J5-2] 市场条目 %s 的 accepted 取值非法\n"

                      "  期望: accepted ∈ {true, false, null}\n"

                      "  实际: accepted=%r\n"

                      "  位置: %s -> rows[%d]\n"

                      "  建议: accepted 只能是布尔或 null（ null = 尚未判定）")

                out.append({"id": rid, "text": _m % (rid, acc, name, i)})

                continue

            if acc is True and not (url and CANONICAL_URL.match(str(url))):

                _m = ("[J5-2] 市场条目 %s accepted=true 但没有官方深链\n"

                      "  期望: accepted=true 必须带官方深链（poe.game.qq.com/trade2/search/...）\n"

                      "  实际: url=%r\n"

                      "  位置: %s -> rows[%d]\n"

                      "  建议: 用官方交易搜索深链（ TradeQuery.lua 的 B64GzipEncode 形态）")

                out.append({"id": rid, "text": _m % (rid, url, name, i)})

                continue

            if acc is None and rid in _purch:

                _m = ("[J5-2] 市场条目 %s accepted=null 却出现在可购买小节\n"

                      "  期望: accepted=null 不得出现在可购买/在售小节\n"

                      "  实际: accepted=null 且出现在报告的在售市场小节\n"

                      "  位置: %s -> rows[%d]\n"

                      "  建议: accepted=null 的条目移出可购买小节（ 或先判定再列入）")

                out.append({"id": rid, "text": _m % (rid, name, i)})

    return out









def _rec_delta(r):
    """这条变体记录的 ΔDPS（记录层几种写法都认）。"""
    for _k in ("deltaDps", "delta_dps", "affectedDeltaDps"):
        _v = r.get(_k)
        if isinstance(_v, (int, float)) and not isinstance(_v, bool):
            return float(_v)
    return None


def _rec_reason(r):
    """这条记录带的原因说明（真 0 / 没生效 的区分）。"""
    for _k in ("levelNote", "reason", "unresolvedReason", "note"):
        _v = r.get(_k)
        if _v and str(_v).strip():
            return str(_v).strip()
    return ""


def _md_section_body(text, keyword):
    """取 markdown 小节正文（到下一个二级标题为止）。"""
    _out = []
    _on = False
    for _ln in (text or "").split("\n"):
        if _ln.startswith("## "):
            if _on:
                break
            if keyword in _ln:
                _on = True
            continue
        if _on:
            _out.append(_ln)
    return "\n".join(_out)


def _zero_line_has_reason(line):
    """报告里这行 Δ=0 有没有写出原因。

    形态变更实测的行形如：
      组 11：移除 Verglas，加入 Physical Mastery（未指定等级） -> ΔDPS 0.0（accepted=true）
    原因写在描述部分的括号里；没有括号就是没给原因。
    """
    _desc = line.split("→")[0].split("->")[0]
    _i = _desc.find("（")
    _j = _desc.rfind("）")
    if _i < 0 or _j <= _i + 1:
        return False
    return bool(_desc[_i + 1:_j].strip())


def _j5_3_zero_records(records):
    """accepted 且 ΔDPS=0 的变体记录（★ 这批是「必须给原因」的对象）。"""
    _out = []
    for r in (records or []):
        if not isinstance(r, dict):
            continue
        if r.get("accepted") is True and _rec_delta(r) == 0:
            _out.append(r)
    return _out


def violations_j5_3(records, report_text=""):
    """J5-3：Δ 全为 0 的批次，报告必须给出原因。

    判定（两层）：
    (1) 记录层：accepted 且 ΔDPS=0 的变体记录，必须带原因说明；
    (2) 报告层：报告若含「形态变更实测」小节，其中的 Δ=0 行必须写出原因。

    「真 0」与「没生效」必须分开写：一个是数值恰好为零，
    一个是这次替换根本没被施加（辅助没插上 / 效果没被 PoB2 计入）。
    两者混在一起，读者会把「没生效」当成「没收益」。

    返回 [{"kind": "记录"/"报告", "id": ..., "text": 四段式}]。
    """
    out = []
    _zero = _j5_3_zero_records(records)
    for r in _zero:
        if _rec_reason(r):
            continue
        _dim = r.get("dimension") or r.get("variant_type") or "未标维度"
        _m = ("[J5-3] Δ 为 0 的变体记录没写原因" + "\n"
              "  期望: 每条 Δ=0 的变体都写明是「真 0」还是「没生效」" + "\n"
              "  实际: 记录 %s（维度 %s）没有原因说明" + "\n"
              "  位置: scan/records_*.jsonl -> 记录 %s" + "\n"
              "  建议: 给这批记录补原因说明（别让读者把「没生效」当成「没收益」）")
        out.append({"kind": "记录", "id": r.get("id"),
                    "text": _m % (r.get("id"), _dim, r.get("id"))})
    if report_text:
        _body = _md_section_body(report_text, "形态变更实测")
        for _ln in _body.split("\n"):
            _t = _ln.strip()
            if "ΔDPS 0" not in _t and "ΔDPS +0" not in _t:
                continue
            if _zero_line_has_reason(_t):
                continue
            _m2 = ("[J5-3] 报告里 Δ=0 的行没写原因" + "\n"
                   "  期望: Δ=0 的行写明是「真 0」还是「没生效」" + "\n"
                   "  实际: %s" + "\n"
                   "  位置: 报告 -> 形态变更实测小节" + "\n"
                   "  建议: 这一行补上原因说明")
            out.append({"kind": "报告", "id": _t[:40], "text": _m2 % _t[:120]})
    return out

def _variant_records(dd):
    """读角色目录的变体扫描记录（★ J5-3 用）。"""
    _out = []
    _scan = Path(dd) / "scan"
    if not _scan.is_dir():
        return _out
    for _p in sorted(_scan.glob("records_*.jsonl")):
        try:
            for _ln in _p.read_text(encoding="utf-8", errors="replace").splitlines():
                if not _ln.strip():
                    continue
                try:
                    _out.append(json.loads(_ln))
                except Exception:
                    pass
        except Exception:
            pass
    return _out


def check(data_dir, rep):

    dd = Path(data_dir)

    cd = _load(dd / "char_data.json") or {}

    league = ((cd.get("character") or {}).get("leagueName") or "").strip()

    # ★ J5-2 要判「accepted=null 不得出现在可购买小节」，★ 需要报告全文
    _rp = _find_report(dd)
    _txt = _rp.read_text(encoding="utf-8") if _rp.is_file() else ""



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



    # ---------- J5-8 / J5-9 提升建议与缺口必须来自实测 ----------

    # 这两条读 advice.json / fact_card.json（事实层产物），不依赖市场产物，

    # 所以放在「无市场产物就早退」之前 —— 否则市场没跑时这两条永远判不了。

    _adv_path = dd / "advice.json"

    _fc_path = dd / "fact_card.json"

    if not _adv_path.is_file():

        rep.details.append(

            ("[J5-8] advice.json 缺失，无法判定提升建议来源\n"

             "  期望: 有 advice.json\n"

             "  实际: %s 不存在\n"

             "  位置: %s\n"

             "  建议: 先跑 poe2_advice.py 或 run_e2e.py")

            % (_adv_path, dd))

        rep.add("J5-8", "advice.live 每条 reason 指向实测", 0, 0)

    else:

        _adv = _load(_adv_path) or {}

        _v58 = violations_j5_8(_adv)

        for _why, _detail in _v58:

            rep.details.append(

                ("[J5-8] 提升建议不是实测得出的\n"

                 "  期望: 每条 live 的 reason 指向实测产物（非推断）\n"

                 "  实际: %s —— %s\n"

                 "  位置: %s -> live[]\n"

                 "  建议: 不要写推断结论，要写实测数值")

                % (_why, _detail, _adv_path))

        _n58 = len(_adv.get("live") or [])

        rep.add("J5-8", "advice.live 每条 reason 指向实测",

                max(0, _n58 - len(_v58)), _n58)



    if not _fc_path.is_file():

        rep.details.append(

            ("[J5-9] fact_card.json 缺失，无法判定缺口来源\n"

             "  期望: 有 fact_card.json\n"

             "  实际: %s 不存在\n"

             "  位置: %s\n"

             "  建议: 先跑 make_fact_card.py 或 run_e2e.py")

            % (_fc_path, dd))

        rep.add("J5-9", "缺口来自 fact_card.gaps（PoB2 实测）", 0, 0)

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


    # 变体扫描批次：accepted 且 Δ=0 的记录必须带原因说明
    _recs53 = _variant_records(dd)
    _v53 = violations_j5_3(_recs53, _txt)
    _zero53 = _j5_3_zero_records(_recs53)
    _bad53 = len([x for x in _v53 if x.get("kind") == "记录"])
    ok += len(_zero53) - _bad53
    total += len(_zero53)
    for _x53 in _v53:
        rep.details.append(_x53["text"])

    if total:

        rep.add("J5-3", "\u5168 0 \u65f6\u5fc5\u987b\u8bf4\u660e\u539f\u56e0", ok, total)




    else:

        _fc = _load(_fc_path) or {}

        _v59 = violations_j5_9(_fc)

        for _why, _detail in _v59:

            rep.details.append(

                ("[J5-9] 缺口不是实测得出的\n"

                 "  期望: 来自 fact_card.gaps（PoB2 实测），非估算\n"

                 "  实际: %s —— %s\n"

                 "  位置: %s -> gaps\n"

                 "  建议: 缺口必须有实测估算依据，不要估算")

                % (_why, _detail, _fc_path))

        _n59 = len(((_fc.get("gaps") or {}).get("resists") or {}))

        rep.add("J5-9", "缺口来自 fact_card.gaps（PoB2 实测）",

                max(0, _n59 - len(_v59)), _n59)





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



    # ---------- J5-2 accepted 标记 + 官方深链 ----------
    _v52 = violations_j5_2(arts, _txt, dd)
    for _x in _v52:
        rep.details.append(_x['text'])
    _n52 = sum(len(_rows) for _n, _a, _rows in arts)
    rep.add('J5-2', '每行带 accepted，且 accepted=true 有官方深链',
            max(0, _n52 - len(_v52)), _n52)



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

