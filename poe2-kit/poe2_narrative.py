#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""表达层：把事实卡 + 行动清单写成人类可读的分析。

★ 边界（不可越过）：
   1. **只读** —— 输入只有 fact_card.json / advice.json；
      输出写到独立文件，**绝不回写** char_data / breakdown / 闸门输入。
   2. **不推算** —— 说的每个数字都来自 fact_card（PoB2 原生实测）；
      推出来的只能标成「建议」并写明依据。
   3. **AI 可选** —— 配了 --ai-endpoint 才让 AI 润色措辞；
      AI 的输出会被标注为「AI 生成」，且**不允许改动任何数字**
      （校验：AI 文本里的数字必须都能在 fact_card 里找到）。

用法：
    python poe2-kit/poe2_narrative.py --data-dir <角色产物目录>
    python poe2-kit/poe2_narrative.py --data-dir <目录> --ai-endpoint <url> --ai-model <m>
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

NUM_RE = re.compile(r"(?<![A-Za-z0-9_.])\d+(?:\.\d+)?")


def _fmt(n, nd=1):
    try:
        return ("%.{}f".format(nd)) % float(n)
    except Exception:
        return str(n)


def _num_in_factcard(card, text):
    """文本里的每个数字，是否都能在 fact_card 里找到（AI 输出的校验）。"""
    blob = json.dumps(card, ensure_ascii=False)
    bad = []
    for m in NUM_RE.finditer(text):
        v = m.group(0)
        if v in blob:
            continue
        try:
            if ("%.6g" % float(v)) in blob:
                continue
        except Exception:
            pass
        bad.append(v)
    return bad


def _draft_numbers(draft):
    """草稿里出现的数字集合（AI 的数字必须全在这里面）。"""
    out = set()
    for m in NUM_RE.finditer(draft or ""):
        out.add(m.group(0))
    return out


def _nums_not_in_draft(draft, text):
    """AI 输出里【草稿中没有】的数字 —— 这是被挪用的数字（张冠李戴）。"""
    allowed = _draft_numbers(draft)
    bad = []
    for m in NUM_RE.finditer(text or ""):
        v = m.group(0)
        if v in allowed:
            continue
        try:
            if ("%.6g" % float(v)) in allowed:
                continue
        except Exception:
            pass
        bad.append(v)
    return bad

def narrate(card, adv):
    """确定性叙述（模板 + 事实填充）。不猜、不推算。"""
    L = []
    L.append("# 角色分析（数据来源：PoB2 原生实测）")
    L.append("")
    base = (card.get("gradient") or {}).get("base") or {}
    L.append("## 当前强度")
    L.append("")
    L.append("- 伤害：CombinedDPS %s / TotalDPS %s" % (_fmt(base.get("CombinedDPS")), _fmt(base.get("TotalDPS"))))
    L.append("- 生存：TotalEHP %s" % _fmt(base.get("TotalEHP")))
    surv = (card.get("gaps") or {}).get("survival") or {}
    if surv.get("EHPSurvivalTime"):
        L.append("- 可承受命中数 %s / 生存时间 %s 秒" % (_fmt(surv.get("TotalNumberOfHits"), 2), _fmt(surv.get("EHPSurvivalTime"), 2)))
    pools = (card.get("gaps") or {}).get("pools") or {}
    for _el, _p in list(pools.items())[:1]:
        if isinstance(_p, dict) and _p.get("Total Pool"):
            L.append("- 承伤池（%s）：总 %s" % (_el, _fmt(_p.get("Total Pool"))))
            _parts = []
            for _k, _v in _p.items():
                if _k != "Total Pool":
                    _parts.append("%s %s" % (_k, _fmt(_v)))
            L.append("  - " + " / ".join(_parts))
    L.append("")
    L.append("## 提升方向（每条都有实测依据）")
    L.append("")
    live = adv.get("live") or []
    if not live:
        L.append("（没有实测出正收益的维度）")
    else:
        L.append("| 优先级 | 维度 | 单位收益 | 来源 | 可用词缀 |")
        L.append("|---|---|---|---|---|")
        for x in live[:12]:
            _u = x.get("unitLabel") or ""
            _g = []
            if x.get("dpsPerUnit"):
                _g.append("DPS +%s" % _fmt(x["dpsPerUnit"], 2))
            if x.get("ehpPerUnit"):
                _g.append("EHP +%s" % _fmt(x["ehpPerUnit"], 2))
            _af = []
            for a in (x.get("affixes") or [])[:2]:
                if a.get("cn"):
                    _af.append(a["cn"])
            L.append("| %s | %s | %s（%s） | %s | %s |" % (
                x.get("rank"), x.get("dim"),
                " / ".join(_g), _u,
                x.get("source") or "",
                "、".join(_af) if _af else "—"))
    L.append("")
    L.append("## 已满 / 无效（不要再投入）")
    L.append("")
    capped = adv.get("capped") or []
    inert = adv.get("inert") or []
    if capped:
        L.append("- **已满**：%s" % "、".join("%s（%s）" % (c.get("dim"), c.get("reason")) for c in capped))
    if inert:
        L.append("- **对当前构筑无效**：%s" % "、".join(str(i.get("dim")) for i in inert[:12]))
        L.append("  （实测投入没有收益，例如该构筑不吃近战/法术/异常/混沌伤害）")
    L.append("")
    L.append("> 以上数字全部来自 PoB2 原生计算与同进程实测；")
    L.append("> 「可用词缀」来自 ModParser 反查 + 中英词缀词典，仅供参考，具体数值以游戏为准。")
    return "\n".join(L)


def ai_polish(text, card, endpoint, model, timeout=60):
    """可选：让 AI 润色措辞。

  ★ 硬约束：AI 输出里的每个数字都必须能在 fact_card 里找到，
    否则**丢弃 AI 输出**（不让它污染数据）。
    """
    import urllib.request
    prompt = ("以下是某 PoE2 角色的分析草稿（所有数字均来自 Path of Building 2 的实测）。\n"
             "请润色成更通顺的中文分析，**不要新增或修改任何数字**，不要新增结论。\n\n" + text)
    body = json.dumps({"model": model, "messages": [
        {"role": "system", "content": "你只做文字润色，不做计算，不新增数字。"},
        {"role": "user", "content": prompt}]}).encode("utf-8")
    req = urllib.request.Request(endpoint, data=body, headers={
        "Content-Type": "application/json",
        "User-Agent": "poe2-cn-pob2/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            resp = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        return None, "AI 调用失败: %s" % e
    try:
        out = resp["choices"][0]["message"]["content"]
    except Exception:
        out = resp.get("content") or resp.get("text") or ""
    if not out:
        return None, "AI 返回为空"
    # ★ 双层校验（边界）：
    #   ① AI 的每个数字必须在【草稿】里出现过 —— 防止把 fact_card 里别的数字挪过来张冠李戴
    #   ② AI 的每个数字必须在【fact_card】里存在 —— 防止凭空造数
    bad_draft = _nums_not_in_draft(text, out)
    if bad_draft:
        return None, "AI 输出含草稿里没有的数字 %s（挪用/杜撰）—— 已丢弃" % bad_draft[:5]
    bad_card = _num_in_factcard(card, out)
    if bad_card:
        return None, "AI 输出含 fact_card 里没有的数字 %s —— 已丢弃" % bad_card[:5]
    return out, None


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--ai-endpoint", default=None)
    ap.add_argument("--ai-model", default="gpt-4o-mini")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    cp = dd / "fact_card.json"
    apt = dd / "advice.json"
    if not cp.is_file():
        print("找不到 fact_card.json（先跑 make_fact_card.py）"); return 1
    card = json.loads(cp.read_text(encoding="utf-8"))
    adv = json.loads(apt.read_text(encoding="utf-8")) if apt.is_file() else {"live": [], "capped": [], "inert": []}
    text = narrate(card, adv)
    if a.ai_endpoint:
        polished, err = ai_polish(text, card, a.ai_endpoint, a.ai_model)
        if polished:
            # ★ 不替换确定性叙述 —— 两者并列，读者能对照；
            #   AI 只负责表达，若它的措辞里有建议/判断，也只算建议（下面已标注）。
            text = (text + "\n\n## AI 润色版（表达层，数字已逐个校验未改动）\n\n" + polished
                    + "\n\n> 本节由 AI 生成，仅用于**表达**；其中的任何判断/建议都不是实测结论，"
                      "实测依据见上文各节。\n")
            print("[AI] 已润色（与确定性叙述并列）")
        else:
            print("[AI] %s（保留确定性叙述）" % err)
    dst = Path(a.out) if a.out else (dd / "analysis.md")
    dst.write_text(text + "\n", encoding="utf-8")
    print("分析已写 " + str(dst))
    if a.json:
        print(json.dumps({"text": text}, ensure_ascii=False, indent=1))
    else:
        print("")
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())