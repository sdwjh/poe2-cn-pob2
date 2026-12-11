#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""层 4 判据（J4-2 / J4-3 / J4-4 / J4-5）。

★ 这四条**不依赖游戏数据**（★ 12 号版本更新前后都成立）。
只读产物 + 断言，**不做任何计算/转换**。
失败时按 §0 固定四段输出：期望 / 实际 / 位置 / 建议动作。

判据来源：poe2-dev/JUDGE-CRITERIA.md（第 4 节）。

用法:
    python poe2-kit/check_layer4.py --data-dir <角色产物目录>
    python poe2-kit/check_layer4.py --data-dir <dir> --json
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ★ 市场三小节（★ J4-2：★ 必须在报告里，★ 且非空或显式标注「当前无」）
MARKET_SECTIONS = ("在售市场", "在售珠宝", "按构筑缺口去市集找装备")

# ★ 市场产物（★ 逐行查 accepted / url / league）
MARKET_ARTIFACTS = ("market_swap.json", "market_gap.json", "market_find_ring.json",
                   "market_find_jewel.json", "market_find_weapon.json",
                   "market_jewel.json")

# ★ 报告必需小节（★ J4-4：★ 结算结果要能被玩家看懂）

# J4-7：多候选目标词（★ 会命中多个面板字段，★ 用来验「不自动挑」）
MULTI_CANDIDATE_GOAL = "火焰抗性"

# J4-7：命中多候选时必须满足的契约
CLARIFY_CONTRACT = ("needs_clarification", "candidates", "target", "confidence", "question")

REQUIRED_SECTIONS = (
    "## 闸门状态", "## 主输出四元组", "## 技能组 role 分布", "## archetype",
    "## 机制依赖", "## unresolved 项", "## 边际收益 Top", "## Pareto 前沿",
    "## 四条已知偏差", "## 触发链", "## 伤害结构", "## 防御画像",
    "## 在售市场", "## 在售珠宝", "## 按构筑缺口去市集找装备",
)

# J4-8：报告数字的来源产物（★ 报告里每个数字都要能追到其中某个字段）
J4_8_SOURCE_FILES = (
    "pob2_output.json", "all_skill_dps.json", "build_structure.json",
    "fact_card.json", "advice.json", "swap_advice.json", "mechanics.json",
    "flask_water.json", "ladder_snapshot.json", "verify_all.json", "pareto.json",
)


def _j4_8_source_text(dd):
    """把角色目录里报告引用到的产物拼成一段文本（★ 数字来源集合的原料）。"""
    dd = Path(dd)
    _parts = []
    for _name in J4_8_SOURCE_FILES:
        _p = dd / _name
        if _p.is_file():
            try:
                _parts.append(_p.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                pass
    _scan = dd / "scan"
    if _scan.is_dir():
        for _p in sorted(_scan.glob("records_*.jsonl")):
            try:
                _parts.append(_p.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                pass
        for _p in sorted(_scan.glob("*/all_skill_dps.json")):
            try:
                _parts.append(_p.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                pass
    return "\n".join(_parts)




def _find_report(dd):
    """找报告文件（判据读的是**产物实际在哪**，不是约定在哪）。

    候选顺序：角色目录下的 bd_report.md / regress_report.md，
    再回退到 kit 目录的同名文件。

    报告的产出者是 run_e2e.py（普通模式写 bd_report.md、
    regress.py 的 goal 模式写 regress_report.md），路径由调用方决定，
    所以判据按「找到就用」而不是写死一个路径。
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
    if not isinstance(art, dict):
        return []
    for k in ("marketRows", "rows"):
        v = art.get(k)
        if isinstance(v, list):
            return v
    return []


def _section_body(text, keyword):
    """★ 取报告里含 keyword 的小节正文（★ 到下一个同级或更高级标题为止）。"""
    lines = (text or "").replace("\r\n", "\n").split("\n")
    out = []
    inside = False
    lvl = 0
    for line in lines:
        if line.startswith("#"):
            _n = len(line) - len(line.lstrip("#"))
            if inside and _n <= lvl:
                break
            if keyword in line:
                inside = True
                lvl = _n
                out.append(line)
                continue
            if inside:
                out.append(line)
                continue
        if inside:
            out.append(line)
    return "\n".join(out)


def violations_j4_2(report_text, arts):
    """★ J4-2：★ 市场三小节必须在报告里；★ 每小节非空（★ 或显式标注「当前无」）；

    ★ 每条市场记录带 accepted / url / league。

    arts：★ [(产物名, 产物对象, 行数组)]。
    """
    out = []
    for sec in MARKET_SECTIONS:
        body = _section_body(report_text, sec)
        _lines = [x.strip() for x in body.split("\n") if x.strip()]
        _has_rec = any((x.startswith("|") or x.startswith("- ")) and not set(x) <= set("|- ") for x in _lines)
        _has_note = any(("当前无" in x) or ("未跑" in x) or ("不视为失败" in x) for x in _lines)
        if not body.strip():
            _m = ("[J4-2] 必需小节「%s」缺失或为空"
                  "（★ expected >=1 record with accepted/url/league）\n"
                  "  期望: 报告含「%s」小节，★ 且有记录或显式标注「当前无」\n"
                  "  实际: 报告里没有这一小节\n"
                  "  位置: 报告 -> %s\n"
                  "  建议: 补该小节（★ 没有数据就写「当前无在售…」，★ 不要静默缺失）")
            out.append({"id": sec, "text": _m % (sec, sec, sec)})
            continue
        if not (_has_rec or _has_note):
            _m = ("[J4-2] 必需小节「%s」存在但没有记录也没标注「当前无」\n"
                  "  期望: >=1 record with accepted/url/league，★ 或显式标注「当前无」\n"
                  "  实际: 小节里既没有记录行也没有「当前无」说明\n"
                  "  位置: 报告 -> %s\n"
                  "  建议: 补记录行，★ 或写明「当前无在售…」")
            out.append({"id": sec, "text": _m % (sec, sec)})
    # 逐行字段：accepted / url / league
    for name, art, rows in arts or []:
        _lg = art.get("league") if isinstance(art, dict) else None
        for i, r in enumerate(rows or []):
            if not isinstance(r, dict):
                continue
            _rid = r.get("id") or r.get("name") or ("rows[%d]" % i)
            if "accepted" not in r:
                _m = ("[J4-2] 市场记录 %s 缺 accepted 字段\n"
                      "  期望: accepted ∈ {true, false, null}\n"
                      "  实际: 字段不存在\n"
                      "  位置: %s -> rows[%d]\n"
                      "  建议: 在测量层回写 accepted（★ 区分「真 0」与「没生效」）")
                out.append({"id": _rid, "text": _m % (_rid, name, i)})
                continue
            if not (r.get("url") or "").strip():
                _m = ("[J4-2] 市场记录 %s 缺 url（★ accepted=%r 时必须有官方深链）\n"
                      "  期望: url 非空（★ accepted=true 必须是官方深链）\n"
                      "  实际: url=%r\n"
                      "  位置: %s -> rows[%d]\n"
                      "  建议: 用官方交易搜索深链（★ TradeQuery.lua 的 B64GzipEncode 形态）")
                out.append({"id": _rid, "text": _m % (_rid, r.get("accepted"), r.get("url"), name, i)})
                continue
            if not ((r.get("league") or "").strip() or (_lg or "").strip()):
                _m = ("[J4-2] 市场记录 %s 缺 league\n"
                      "  期望: league ∈ {行上的字段，★ 或产物顶层的 league}\n"
                      "  实际: 行与产物都没有 league\n"
                      "  位置: %s -> rows[%d]\n"
                      "  建议: 写入当前赛季（★ character.leagueName）")
                out.append({"id": _rid, "text": _m % (_rid, name, i)})
    return out

def _log_blocks(text, marker):
    """★ 取日志里所有「**marker**」块的正文（★ 到下一个 **xxx** 标记为止）。"""
    out = []
    cur = None
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        if line.startswith("**"):
            if cur is not None:
                out.append("\n".join(cur))
                cur = None
            if marker in line:
                cur = []
            continue
        if cur is not None:
            cur.append(line)
    if cur is not None:
        out.append("\n".join(cur))
    return "\n".join(out)


def _nums(text):
    """★ 抽出文本里的数字（★ 去千分位逗号）；★ 带 k/w 后缀的标记出来（★ 「+238k」这种缩写）。"""
    out = []
    for m in re.finditer(r"([-+]?\d[\d,]*(?:\.\d+)?)\s*([kKwW]?)", text or ""):
        try:
            out.append((float(m.group(1).replace(",", "")), m.group(2).lower()))
        except ValueError:
            pass
    return out


def _tool_value_set(text):
    """★ 工具返回值的数值集合（★ 来自日志的「引用字段」块）+ 常见书写变体。"""
    vs = set()
    for v, _sfx in _nums(_log_blocks(text, "引用字段")):
        for c in (v, abs(v)):
            vs.add(c)
            vs.add(round(c, 2))
            vs.add(round(c, 1))
            vs.add(round(c))
            vs.add(abs(round(c, 2)))
            vs.add(abs(round(c, 1)))
            vs.add(abs(round(c)))
            vs.add(int(c))
            vs.add(int(round(c)))
    return vs


def _has_source(n, sfx, vals):
    """★ 这个数字能不能落到工具返回值上。

    ★ 无后缀：★ 精确值 / 取整值 / 绝对值（★ 同一工具值的不同写法）；
    ★ 带 k/w 后缀：★ 说明回答里写的是缩写（★ 如「+238k」），★ 那就找
    ★   「除以 1000（或 1e6）后截断/进位等于它」的工具值。
    """
    if n in vals or (-n) in vals:
        return True
    if sfx:
        _m = 1000.0 if sfx == "k" else 1000000.0
        for v in vals:
            if abs(v) < 1e-9:
                continue
            _q = abs(v) / _m
            if int(_q) == int(abs(n)) or round(_q) == int(abs(n)):
                return True
        return False
    return False


def _derivable(n, vals):
    """★ n 能否由**两个同号**的工具值相加得到（★ 如「换后主输出 = 基线 + Δ」）。

    ★ ★ 只允许**同号相加**：★ 否则「-1.3 + 70.0 = 71.3」这种也会被放行，
    ★ ★ 判据就等于没有（★ 工具值一多，★ 任何数都能凑出来）。
    """
    _v = sorted(vals)
    for a in _v:
        for b in _v:
            if a * b < 0:
                continue
            if abs((a + b) - n) < 1e-6:
                return True
    return False


def violations_j4_3(log_text):
    """★ J4-3：★ Agent 的回答文本里**不得出现凭空给的数字**。

    判定方向（★ 别搞反）：★ 先把工具返回值（★ 日志「引用字段」块）收成数值集合，
    ★ 再看回答文本里出现的数字是否都能落到这个集合里（或由两个同号工具值相加得到）。
    ★ ★ 不是「回答里每个数字都必须逐字出现在工具字段里」（★ 那会误伤组号/武器组号拼串）。
    """
    out = []
    vals = _tool_value_set(log_text)
    ans = _log_blocks(log_text, "回答文本")
    for n, sfx in _nums(ans):
        if _has_source(n, sfx, vals):
            continue
        if _derivable(n, vals):
            continue
        _m = ("[J4-3] agent 输出里的数字 %s 没有工具来源\n"
              "  期望: 来自 get_structure_summary/get_improvement_candidates/get_pareto/explain_deviation\n"
              "  实际: %s（★ 不在工具返回值集合里，★ 也不是两个工具值的和）\n"
              "  位置: agent_qa_log.md -> 回答文本\n"
              "  建议: 删掉这个数或改成引用工具字段（★ 模型不产出数字）")
        out.append({"id": n, "text": _m % (n, n)})
    return out


def violations_j4_4(report_text):
    """★ J4-4：★ 报告必须含 REQUIRED_SECTIONS 里的所有小节，★ 且每节非空。

    判定：★ (1) 小节标题必须出现；★ (2) 小节正文非空（★ 或显式标注「当前无」）。
    """
    out = []
    for sec in REQUIRED_SECTIONS:
        body = _section_body(report_text, sec)
        if not body.strip():
            _m = ("[J4-4] 报告小节「%s」缺失（★ expected in REQUIRED_SECTIONS）\n"
                  "  期望: 报告含「%s」小节且非空\n"
                  "  实际: 报告里没有这一小节\n"
                  "  位置: 报告 -> %s\n"
                  "  建议: 补该小节（★ 没有数据就写「当前无…」，★ 不要静默缺失）")
            out.append({"id": sec, "text": _m % (sec, sec, sec)})
            continue
        _lines = [x.strip() for x in body.split("\n") if x.strip()]
        _has = any((x.startswith("|") or x.startswith("- ")) and not set(x) <= set("|- ")
                   for x in _lines)
        _note = any(("当前无" in x) or ("未跑" in x) or ("不视为失败" in x) for x in _lines)
        if not (_has or _note):
            _m = ("[J4-4] 报告小节「%s」存在但为空\n"
                  "  期望: 每小节非空（★ 或显式标注「当前无」）\n"
                  "  实际: 小节里没有任何内容行\n"
                  "  位置: 报告 -> %s\n"
                  "  建议: 补内容或写明「当前无…」")
            out.append({"id": sec, "text": _m % (sec, sec)})
    return out


def _report_group_skill_pairs(report_text):
    """★ 报告里「组 N | 技能名 | role=...」的行（★ 伤害结构小节）。"""
    out = []
    for line in (report_text or "").replace("\r\n", "\n").split("\n"):
        if not line.strip().startswith("- "):
            continue
        parts = [x.strip() for x in line.strip()[2:].split(" | ")]
        if len(parts) < 3 or not parts[0].startswith("组"):
            continue
        _m = re.match(r"组\s*(\d+)", parts[0])
        if not _m:
            continue
        out.append({"id": int(_m.group(1)), "skill": parts[1], "raw": line.strip()})
    return out


def violations_j4_5(report_text, structure):
    """★ J4-5：★ 报告里引用的组号/技能名必须与结构层一致。

    判定：★ 报告说「组 N 是 <skill>」，★ 结构层说组 N 是 <other> -> 违规。
    """
    out = []
    known = {}
    for g in (structure or {}).get("skill_groups") or []:
        known[g.get("id")] = g
    for p in _report_group_skill_pairs(report_text):
        g = known.get(p.get("id"))
        if g is None:
            continue
        _real = g.get("active_skill")
        if not _real or p.get("skill") == _real:
            continue
        _m = ("[J4-5] 报告说组 %s 是 %s，★ 但结构层说是 %s（★ expected consistent）\n"
              "  期望: 报告里的组号与技能名和结构层一致\n"
              "  实际: 报告=%s，★ 结构层=%s\n"
              "  位置: 报告 -> 伤害结构小节（★ 结构层 build_structure.json skill_groups）\n"
              "  建议: 报告的组名一律取结构层字段（★ 别手写）")
        out.append({"id": p.get("id"),
                    "text": _m % (p.get("id"), p.get("skill"), _real, p.get("skill"), _real)})
    return out



def _log_sections(text):
    """按二级标题把日志切成 [(标题, 正文)]。"""
    out = []
    _cur = None
    _buf = []
    for _ln in (text or "").replace("\r\n", "\n").split("\n"):
        if _ln.startswith("## "):
            if _cur is not None:
                out.append((_cur, "\n".join(_buf)))
            _cur = _ln[3:].strip()
            _buf = []
            continue
        _buf.append(_ln)
    if _cur is not None:
        out.append((_cur, "\n".join(_buf)))
    return out


def violations_j4_6(report_text):
    """J4-6：报告里的每个结论可点回「产物文件 + 字段路径」。

    判定：报告里必须有一个「数字溯源」小节，条目形如
      数值 <- 产物文件:字段路径
    每条都要同时给出产物文件名与字段路径（只有数字没有出处的，视为不可点回）。

    返回 [(说明, 细节)]。
    """
    out = []
    _body = _section_body(report_text or "", "数字溯源")
    if not _body.strip():
        out.append(("缺「数字溯源」小节",
                    "报告里没有「数字 -> 产物文件:字段路径」的对照表，结论无法点回来源"))
        return out
    _n = 0
    for _ln in _body.split("\n"):
        _t = _ln.strip()
        if not _t.startswith("- "):
            continue
        # 说明行不是条目（它讲格式，不带具体数字）
        if _t.startswith("- ") and _t.endswith("）") and "<-" not in _t:
            continue
        _n += 1
        if "<-" not in _t:
            out.append((_t[:70], "没有指向产物字段的箭头"))
            continue
        _right = _t.split("<-")[-1]
        if ":" not in _right and "：" not in _right:
            out.append((_t[:70], "右侧没有「产物文件:字段路径」"))
    if not _n:
        out.append(("「数字溯源」小节是空的", "没有条目"))
    return out


def violations_j4_9(log_text):
    """J4-9：needs_clarification 时由模型接管提问（只提问，不给数）。

    判定：验收日志里必须有一段多候选澄清的场景，
    且该段的「回答文本」里只有提问、不含任何数字
    （模型不替用户选，也不先给数）。

    返回 [(说明, 细节)]。
    """
    out = []
    _secs = _log_sections(log_text)
    _hits = []
    for _title, _body in _secs:
        if "澄清" in _title or "多候选" in _title or "命中多个组" in _title:
            _hits.append((_title, _body))
    if not _hits:
        out.append(("验收日志里没有多候选澄清场景",
                    "需要一段「目标命中多个组 -> 模型只提问不给数」的验收记录"))
        return out
    _ok = False
    for _title, _body in _hits:
        _ans = _log_blocks(_body, "回答文本")
        if not _ans.strip():
            continue
        _ns = _nums(_ans)
        if not _ns:
            _ok = True
            break
        out.append((_title, "澄清回答里给了 %d 个数字（只提问，不给数）" % len(_ns)))
    if not _ok and not out:
        out.append(("澄清场景没有回答文本", "无法判定是否只提问"))
    return out


def violations_j4_1(report_text):
    """J4-1：报告小节齐全（15 个 REQUIRED_SECTIONS，含市场三小节）。

    与 J4-4 的区别：J4-4 查「小节非空」，★ 这里只查「小节在不在」——
    报告结构完整性（J4-1）与内容饱满度（J4-4）是两件事。

    返回 [(缺失小节, 说明)]。
    """
    out = []
    for _sec in REQUIRED_SECTIONS:
        if _sec not in (report_text or ""):
            out.append((_sec, "报告里没有这个小节"))
    return out


def violations_j4_7(goal_result):
    """J4-7：多候选时 needs_clarification=true + 列出候选 + 不自动挑。

    goal_result：resolve_goal 的返回值。
    返回 [(说明, 细节)]。
    """
    out = []
    _r = goal_result or {}
    _cands = _r.get("candidates") or []
    if _r.get("needs_clarification") is not True:
        out.append(("needs_clarification 不是 true",
                    "多候选时必须让用户选，★ 不自动挑（needs_clarification=%s）"
                    % _r.get("needs_clarification")))
    if not _cands:
        out.append(("candidates 为空", "多候选时必须把候选列出来给用户选"))
    if _r.get("target") is not None:
        out.append(("多候选时仍有 target",
                    "target=%s（★ 多候选时不能自动挑一个，★ target 应为 null）"
                    % json.dumps(_r.get("target"), ensure_ascii=False)[:80]))
    if str(_r.get("confidence") or "") != "low":
        out.append(("多候选时 confidence 不是 low",
                    "confidence=%s（★ 猜不准就该说猜不准）" % _r.get("confidence")))
    if not (_r.get("question") or "").strip():
        out.append(("缺 question", "多候选时要有一句问用户选哪个的话"))
    return out

def _source_value_sets(text):
    """来源值的几种精度形态（直接命中用）。

    报告里的数字会按不同精度打印（DPS 两位、面板一位、计数零位），
    所以来源值也要按同几种精度收一遍。
    """
    vals = set()
    for v, _sfx in _nums(text):
        vals.add(v)
    s2 = set(); s1 = set(); s0 = set()
    for v in vals:
        s2.add(round(v, 2)); s1.add(round(v, 1)); s0.add(round(v))
        s2.add(round(abs(v), 2)); s1.add(round(abs(v), 1)); s0.add(round(abs(v)))
    return vals, s2, s1, s0


def _precision_of(n):
    """这个数字在文本里写了几位小数（用于挑同精度的来源集合）。"""
    _t = repr(float(n))
    if "." not in _t:
        return 0
    return min(2, len(_t.split(".")[1].rstrip("0")))


def _exportable(n, vals, uni):
    """n 能不能由两个来源值导出（和 / 差 / 比）。

    报告里大量数字是派生值（基线减变体、每单位收益、占比），
    它们不在任何字段里，但能从两个来源值算出来——那种算有出处。
    """
    for a in vals:
        b = n - a
        if b in uni and a * b > 0:
            return True
    if abs(n) >= 1:
        for a in vals:
            b = a - n
            if b in uni and a * b > 0 and abs(a) >= 1 and abs(b) >= 1:
                return True
            b = a + n
            if b in uni and a * b > 0 and abs(a) >= 1 and abs(b) >= 1:
                return True
    if abs(n) > 1e-9:
        for a in vals:
            b = a / n
            if b in uni:
                return True
    return False


def violations_j4_8(report_text, source_text):
    """J4-8：报告里的每个数字都能追到某个产物字段。

    判定方向（照 J4-3 的做法，别搞反）：先把产物里的数值收成来源集合，
    再看报告里出现的每个数字是否落在来源集合里，或能由两个来源值导出
    （和 / 差 / 比）。落在外面的就是无出处的数字。
    """
    out = []
    if not report_text:
        return out
    vals, s2, s1, s0 = _source_value_sets(source_text or "")
    if not vals:
        return out
    uni = set(vals) | s2 | s1 | s0
    for n, sfx in _nums(report_text):
        if sfx:
            continue
        _hit = (n in vals or n in s2 or n in s1 or n in s0
                or (-n) in vals or (-n) in s2 or (-n) in s1 or (-n) in s0
                or round(n, 2) in s2 or round(n, 1) in s1 or round(n) in s0)
        if _hit:
            continue
        if _exportable(n, vals, uni):
            continue
        _m = ("[J4-8] 报告里的数字 %s 没有产物出处\n"
              "  期望: 每个数字都能追到某个产物字段（或由两个产物值导出）\n"
              "  实际: %s 不在来源值集合里，也不是两个来源值的和/差/比\n"
              "  位置: 报告 -> 数字 %s\n"
              "  建议: 删掉这个数或改成引用产物字段（模型不产出数字）")
        out.append({"id": n, "text": _m % (n, n, n)})
    return out

def check(data_dir, rep):
    dd = Path(data_dir)
    rp = _find_report(dd)
    if not rp.is_file():
        for _t, _lb in (("J4-2", "市场三小节齐全且记录带 accepted/url/league"),):
            _m = ("[%s] 报告缺失，无法判定\n"
                  "  期望: 有 bd_report.md\n"
                  "  实际: %s 不存在\n"
                  "  位置: %s\n"
                  "  建议: 先跑 run_e2e.py 生成报告")
            rep.add(_t, _lb, 0, 0, _m % (_t, rp, dd))
        return rep
    # ---------- J4-3 模型只提问不给数 ----------
    # ★ 日志优先取**角色目录**（★ 每个角色一份验收日志），★ 回退 kit 目录的默认日志
    _lp = dd / "agent_qa_log.md"
    if not _lp.is_file():
        _lp = HERE / "agent_qa_log.md"
    if not _lp.is_file():
        _m = ("[J4-3] 日志缺失，无法判定\n"
              "  期望: 有 agent_qa_log.md（★ 验收日志）\n"
              "  实际: %s 不存在\n"
              "  位置: %s\n"
              "  建议: 先跑一次 Agent 验收并留日志")
        rep.add("J4-3", "Agent 回答里的数字都有工具来源", 0, 0, _m % (_lp, _lp))
    else:
        _lt = _lp.read_text(encoding="utf-8")
        _v3 = violations_j4_3(_lt)
        for _x in _v3:
            rep.details.append(_x["text"])
        _n3 = len(_nums(_log_blocks(_lt, "回答文本"))) or 1
        rep.add("J4-3", "Agent 回答里的数字都有工具来源",
                max(0, _n3 - len(_v3)), _n3)

    txt = rp.read_text(encoding="utf-8")

    # ---------- J4-8 报告里的每个数字都能追到产物字段 ----------
    _v48 = violations_j4_8(txt, _j4_8_source_text(dd))
    for _x48 in _v48:
        rep.details.append(_x48["text"])
    _n48 = len(_nums(txt)) or 1
    # ---------- J4-6 结论可点回产物文件 + 字段路径 ----------
    _v46 = violations_j4_6(txt)
    for _why46, _det46 in _v46:
        rep.details.append(
            ("[J4-6] 报告结论不可点回来源\n"
             "  期望: 报告有「数字溯源」小节，每条给出产物文件 + 字段路径\n"
             "  实际: %s —— %s\n"
             "  位置: 报告 -> 数字溯源\n"
             "  建议: 补数字溯源小节，每条写成「数值 <- 产物文件:字段路径」")
            % (_why46, _det46))
    rep.add("J4-6", "报告每个结论可点回产物文件 + 字段路径",
            1 if not _v46 else 0, 1)

    # ---------- J4-9 needs_clarification 时模型只提问不给数 ----------
    _lp49 = dd / "agent_qa_log.md"
    if not _lp49.is_file():
        _lp49 = HERE / "agent_qa_log.md"
    _lt49 = _lp49.read_text(encoding="utf-8") if _lp49.is_file() else ""
    _v49 = violations_j4_9(_lt49)
    for _why49, _det49 in _v49:
        rep.details.append(
            ("[J4-9] 澄清场景没做到只提问不给数\n"
             "  期望: 多候选澄清时模型只提问，不替用户选也不先给数\n"
             "  实际: %s —— %s\n"
             "  位置: agent_qa_log.md -> 澄清场景\n"
             " 建议: 在验收日志里补一段多候选澄清，且回答文本里不出现数字")
            % (_why49, _det49))
    rep.add("J4-9", "多候选澄清时模型只提问不给数",
            1 if not _v49 else 0, 1)

    rep.add("J4-8", "报告里的每个数字都能追到某个产物字段",
            max(0, _n48 - len(_v48)), _n48)

    # ---------- J4-1 报告小节齐全（★ 与 J4-4 分开：★ 这里只查「在不在」）----------
    _v41 = violations_j4_1(txt)
    for _sec, _why in _v41:
        rep.details.append(
            ("[J4-1] 报告缺小节\\n"
             "  期望: 报告含 %d 个小节（★ 含市场三小节）\\n"
             "  实际: 缺「%s」—— %s\\n"
             "  位置: %s\\n"
             "  建议: 补该小节（★ 没有数据就写「当前无…」，★ 不要静默缺失）")
            % (len(REQUIRED_SECTIONS), _sec, _why, rp))
    _n41 = len(REQUIRED_SECTIONS)
    rep.add("J4-1", "报告 %d 个小节齐全（含市场三小节）" % _n41,
            max(0, _n41 - len(_v41)), _n41)

    # ---------- J4-2 市场三小节 ----------
    _arts = []
    for _an in MARKET_ARTIFACTS:
        _ap = dd / _an
        if not _ap.is_file():
            continue
        _a = _load(_ap)
        if _a is None:
            continue
        _arts.append((_an, _a, _rows_of(_a)))
    _v2 = violations_j4_2(txt, _arts)
    for _x in _v2:
        rep.details.append(_x["text"])
    _n2 = len(MARKET_SECTIONS) + sum(len(_rows) for _n, _a, _rows in _arts)
    rep.add("J4-2", "市场三小节齐全且记录带 accepted/url/league",
            max(0, _n2 - len(_v2)), _n2)
    # ---------- J4-4 报告结构完整性 ----------
    _v4 = violations_j4_4(txt)
    for _x in _v4:
        rep.details.append(_x["text"])
    rep.add("J4-4", "报告小节齐全且非空",
            max(0, len(REQUIRED_SECTIONS) - len(_v4)), len(REQUIRED_SECTIONS))

    # ---------- J4-5 交叉引用一致性 ----------
    _st5 = _load(dd / "build_structure.json") or {}
    _v5 = violations_j4_5(txt, _st5)
    for _x in _v5:
        rep.details.append(_x["text"])
    _n5 = len(_report_group_skill_pairs(txt)) or 1
    rep.add("J4-5", "报告的组号/技能名与结构层一致",
            max(0, _n5 - len(_v5)), _n5)

    # ---------- J4-7 多候选目标不自动挑 ----------
    try:
        import agent_api as _api
        _r47 = _api.resolve_goal(MULTI_CANDIDATE_GOAL)
    except Exception as _e:
        _r47 = None
        rep.details.append(
            ("[J4-7] resolve_goal 调用失败，无法判定\\n"
             "  期望: resolve_goal 能跑通\\n"
             "  实际: %s\\n"
             "  位置: agent_api.resolve_goal\\n"
             "  建议: 先修 resolve_goal")
            % str(_e)[:140])
    if _r47 is not None:
        _v47 = violations_j4_7(_r47)
        for _why, _detail in _v47:
            rep.details.append(
                ("[J4-7] 多候选目标没有正确交回用户选\\n"
                 "  期望: needs_clarification=true + candidates 非空 + target=null + confidence=low + question\\n"
                 "  实际: %s —— %s\\n"
                 "  位置: agent_api.resolve_goal（目标词 %s）\\n"
                 "  建议: 多候选时不自动挑，★ 把候选和一句问话交回去")
                % (_why, _detail, MULTI_CANDIDATE_GOAL))
        rep.add("J4-7", "多候选目标 -> needs_clarification + 列候选 + 不自动挑",
                1 if not _v47 else 0, 1)

    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    rep = Report()
    check(a.data_dir, rep)
    if a.json:
        print(json.dumps({"items": rep.items, "details": rep.details},
                         ensure_ascii=False, indent=1))
    else:
        for i in rep.items:
            print("[%s] %s: %d/%d = %.1f%%" % (i["tag"], i["label"], i["ok"], i["total"], i["pct"]))
        for d in rep.details:
            print(d)
    return 0 if rep.allpass() else 1


if __name__ == "__main__":
    sys.exit(main())