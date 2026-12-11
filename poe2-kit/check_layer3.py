#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""层 3 三条判据（J3-6 / J3-8 / J3-9）。

只读产物 + 断言，**不做任何计算/转换**（★ 不碰 PoB2、★ 不改底层判定语义）。
失败时按 §0 固定四段输出：期望 / 实际 / 位置 / 建议动作。

判据来源：poe2-dev/JUDGE-CRITERIA.md（第 3 节）。

用法:
    python poe2-kit/check_layer3.py --data-dir <角色产物目录>
    python poe2-kit/check_layer3.py --data-dir <dir> --json
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

TRIGGER_HEADING = "## 触发链"
DAMAGE_HEADING = "## 伤害结构"
DEFENSE_HEADING = "## 防御画像"
DEVIATION_HEADING = "## 四条已知偏差"



# J3-7：光环/旗帜/工具/触发类组（★ 这几类不直接产出伤害，★ 但要对主输出有交代）
SUPPORT_ROLES = ("aura", "herald", "utility", "trigger")

# J3-10：护符/药水（★ PoB2 的 Charm/Flask 槽位）
CHARM_SLOT_PREFIXES = ("Charm", "Flask")
CHARM_ATTRIBUTION_FIELD = "gradeDims"      # ★ 归到主输出：改善了哪些实测维度
CHARM_NO_CONTRIB_FIELD = "mainOutputNote"  # ★ 无主输出贡献 + 原因

# J3-11：utility 组的正面判定特征（★ 「非 aura/…」这种硬排除不算判定依据）
UTILITY_POSITIVE_SKILL_TYPES = ("Buff", "HasReservation", "OngoingSkill",
                                 "Persistent", "Duration", "Cooldown",
                                 "ConsumesCharges", "EmpowersOtherSkill",
                                 "ModifiesNextSkill", "Aura", "Herald",
                                 "Triggers", "Movement")

# J3-11：兜底 rule（★ 靠排除 + 猜 -> 不接受）
FALLBACK_RULES = ("fallback_unclassified",)

# J3-2：四元组数值比对容差（★ 结构层做过四舍五入）
QUAD_TOLERANCE = 1e-3

# ★ 防御画像必须覆盖的字段（★ 生命/护甲/闪避/护盾/四抗/精魂）
DEFENSE_FIELDS = ("life", "armour", "evasion", "energyShield",
                 "fireResist", "coldResist", "lightningResist", "chaosResist", "spirit")


# J3-1：主输出四元组的字段与口径
QUAD_FIELDS = ("group", "weaponSet", "avgHit", "crit")

# J3-4：computed 的合法取值
#   产物里 computed 是**字符串** true/false/partial，或**真正的 JSON null**（Python None）。
#   注意：不是字符串 "null" —— 判据要能区分「未判定」和「判定为 null 字面量」。
COMPUTED_VALUES = ("true", "false", "partial")

# ★ 伤害类角色（★ 伤害结构必须覆盖这些组）
DAMAGE_ROLES = ("main_damage", "secondary_damage", "trigger")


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


def _section(text, heading):
    """★ 取报告里某个小节的正文（★ 到下一个标题为止）。"""
    lines = (text or "").replace("\r\n", "\n").split("\n")
    out = []
    inside = False
    for line in lines:
        if line.startswith("## "):
            if inside:
                break
            if line.startswith(heading):
                inside = True
            continue
        if inside:
            out.append(line)
    return "\n".join(out)


def _trigger_nodes(section_text):
    """★ 触发链节点（★ 一行一个节点，★ 字段用 | 分隔）。"""
    out = []
    for line in (section_text or "").split("\n"):
        if not line.strip().startswith("- "):
            continue
        parts = [x.strip() for x in line.strip()[2:].split(" | ")]
        if len(parts) < 5 or parts[0] != "触发节点":
            continue
        _m = re.match(r"组\s*(\d+)", parts[1])
        _ev = ""
        for x in parts:
            if x.startswith("机制依据:"):
                _ev = x.split(":", 1)[1].strip()
        out.append({"id": int(_m.group(1)) if _m else None, "raw_id": parts[1],
                    "skill": parts[2], "evidence": _ev, "raw": line.strip()})
    return out


def _damage_rows(section_text):
    """★ 伤害结构行（★ 一行一个组）。"""
    out = []
    for line in (section_text or "").split("\n"):
        if not line.strip().startswith("- "):
            continue
        parts = [x.strip() for x in line.strip()[2:].split(" | ")]
        if len(parts) < 5 or not parts[0].startswith("组"):
            continue
        _m = re.match(r"组\s*(\d+)", parts[0])
        _cal = ""
        for x in parts:
            if x.startswith("口径="):
                _cal = x.split("=", 1)[1].strip()
        out.append({"id": int(_m.group(1)) if _m else None, "skill": parts[1],
                    "role": parts[2].split("=", 1)[1].strip() if "=" in parts[2] else "",
                    "caliber": _cal, "raw": line.strip()})
    return out


def _defense_blocks(section_text):
    """★ 防御画像：★ 按 ws 分块 -> {ws: {字段: 值}}。"""
    out = {}
    cur = None
    for line in (section_text or "").split("\n"):
        s = line.strip()
        if s.startswith("### "):
            cur = s[4:].strip()
            out.setdefault(cur, {})
            continue
        if not s.startswith("- ") or cur is None:
            continue
        body = s[2:]
        if body.startswith("已知偏差标注"):
            out[cur]["__annotation__"] = body.split(":", 1)[1].strip() if ":" in body else body
            continue
        if ":" not in body:
            continue
        # ★ 字段名按**已知字段名**精确取（★ 中文标签在前，★ 别让 \w+ 把中文当键）
        _fm = None
        for _f in DEFENSE_FIELDS:
            if re.search(_f + r"\s*:", body):
                _fm = _f
                break
        if _fm:
            out[cur][_fm] = body.split(":", 1)[1].strip()
    return out

def violations_j3_6(section_text, structure):
    """★ J3-6：★ 触发链必须**显式表达**，★ 每个节点都要有机制依据。

    判定：★ (1) 节点的组号必须存在于结构层 skill_groups；
    ★       (2) 必须有机制依据（★ Triggers 类型 / trigger 标签），★ 不得为空。
    """
    out = []
    known = {}
    for g in (structure or {}).get("skill_groups") or []:
        known[g.get("id")] = g
    for n in _trigger_nodes(section_text):
        if known.get(n.get("id")) is None:
            _m = ("[J3-6] 触发链节点 %s（%s）不在结构层 skill_groups 里\n"
                  "  期望: 触发链节点的组号必须是结构层实际存在的组\n"
                  "  实际: 组号 %s 不在 skill_groups\n"
                  "  位置: 报告 -> %s\n"
                  "  建议: 触发链只列结构层里的实际组（★ 不要凭空造组）")
            out.append({"id": n.get("raw_id"),
                        "text": _m % (n.get("raw_id"), n.get("skill"), n.get("raw_id"), TRIGGER_HEADING)})
            continue
        _ev = (n.get("evidence") or "").strip()
        if not _ev or _ev in ("（无）", "无", "none"):
            _m = ("[J3-6] 触发链节点 %s（%s）没有机制依据\n"
                  "  期望: Triggers/trigger 标签（★ skill_types 或 tags 里的触发标记）\n"
                  "  实际: 机制依据=%r\n"
                  "  位置: 报告 -> %s\n"
                  "  建议: 用结构层 evidence.matchedSkillTypes / evidence.gemTags 里的触发标记作依据")
            out.append({"id": n.get("id"),
                        "text": _m % (n.get("raw_id"), n.get("skill"), _ev, TRIGGER_HEADING)})
    return out


def violations_j3_8(section_text, structure):
    """★ J3-8：★ 伤害结构必须**覆盖所有**伤害类组，★ 且每个组都要有 DPS 口径。

    判定：★ (1) 结构层 role ∈ {main_damage, secondary_damage, trigger} 的组
    ★       都必须出现在伤害结构小节；
    ★       (2) 每行必须有口径（★ 四元组口径，★ 或显式「未扫描」）。
    """
    out = []
    rows = _damage_rows(section_text)
    listed = {}
    for r in rows:
        listed[r.get("id")] = r
    need = [g for g in (structure or {}).get("skill_groups") or []
            if g.get("role") in DAMAGE_ROLES]
    for g in need:
        if g.get("id") not in listed:
            _m = ("[J3-8] 伤害组 %s（%s, role=%s）没出现在伤害结构小节\n"
                  "  期望: 每个伤害类组都要列出并带口径\n"
                  "  实际: 伤害结构里缺这一组\n"
                  "  位置: 报告 -> %s（★ 结构层 skill_groups）\n"
                  "  建议: 把该组补进伤害结构小节（★ DPS 未扫描就显式标「未扫描」）")
            out.append({"id": g.get("id"),
                        "text": _m % (g.get("id"), g.get("active_skill"), g.get("role"), DAMAGE_HEADING)})
    for r in rows:
        if not (r.get("caliber") or "").strip():
            _m = ("[J3-8] 伤害组 %s（%s, role=%s）缺 DPS 口径\n"
                  "  期望: 每行带口径（★ 四元组口径，★ 或显式「未扫描」）\n"
                  "  实际: 口径字段为空\n"
                  "  位置: 报告 -> %s\n"
                  "  建议: 补口径（★ 没扫到就写「未扫描」，★ 不要留空）")
            out.append({"id": r.get("id"),
                        "text": _m % (r.get("id"), r.get("skill"), r.get("role"), DAMAGE_HEADING)})
    return out


def violations_j3_9(section_text, deviation_keys):
    """★ J3-9：★ 防御画像必须覆盖生命/护甲/闪避/护盾/四抗/精魂，★ 且 ws 分列；

    ★ 已知偏差字段必须标注「含 PoB2 已知偏差」。
    """
    out = []
    blocks = _defense_blocks(section_text)
    if not blocks:
        _m = ("[J3-9] 防御画像缺失\n"
              "  期望: 报告含「%s」小节（★ ws1 / ws2 分列）\n"
              "  实际: 小节缺失或为空\n"
              "  位置: 报告 -> %s\n"
              "  建议: 补防御画像小节（★ 从面板实测字段出）")
        out.append({"id": None, "text": _m % (DEFENSE_HEADING, DEFENSE_HEADING)})
        return out
    for ws in ("ws1", "ws2"):
        blk = blocks.get(ws)
        if blk is None:
            _m = ("[J3-9] 防御画像缺 %s 分列\n"
                  "  期望: ws1 与 ws2 各一份\n"
                  "  实际: 只有 %s\n"
                  "  位置: 报告 -> %s\n"
                  "  建议: 两套武器组的防御面板分列列出")
            out.append({"id": ws,
                        "text": _m % (ws, ", ".join(blocks.keys()), DEFENSE_HEADING)})
            continue
        for f in DEFENSE_FIELDS:
            if f not in blk:
                _m = ("[J3-9] 防御画像缺 %s 的 %s\n"
                      "  期望: life/armour/evasion/ES/四抗/spirit 每套武器组都齐\n"
                      "  实际: %s 里没有 %s\n"
                      "  位置: 报告 -> %s -> %s\n"
                      "  建议: 补该字段（★ 面板实测值，★ 没测到就显式标注）")
                out.append({"id": "%s/%s" % (ws, f),
                            "text": _m % (ws, f, ws, f, DEFENSE_HEADING, ws)})
    for k in deviation_keys or []:
        _hit = False
        for ws, blk in blocks.items():
            _ann = blk.get("__annotation__") or ""
            if k in _ann:
                _hit = True
            _val = blk.get(k)
            if _val and "已知偏差" in _val:
                _hit = True
        if not _hit:
            _m = ("[J3-9] 防御字段 %s 是已知偏差但没标注\n"
                  "  期望: 已知偏差字段标注「含 PoB2 已知偏差」\n"
                  "  实际: %s 未被标注\n"
                  "  位置: 报告 -> %s\n"
                  "  建议: 在该字段后加「（★ 含 PoB2 已知偏差）」，★ 并在末行列全偏差字段")
            out.append({"id": k, "text": _m % (k, k, DEFENSE_HEADING)})
    return out


def violations_j3_1(structure):
    """J3-1：主输出四元组齐 + confidence 不是 low。

    返回 [(说明, 细节)]。
    """
    out = []
    _m = (structure or {}).get("main_damage_skill") or {}
    _q = _m.get("dps_quadruple") or {}
    _miss = [f for f in QUAD_FIELDS if _q.get(f) is None]
    if _miss:
        out.append(("四元组字段缺失", "缺 %s" % ", ".join(_miss)))
    if str(_m.get("confidence") or "") == "low":
        out.append(("主输出 confidence 是 low",
                    "confidence=low（★ 低置信的主输出不能当作测量口径）"))
    if not (_m.get("confidence") or "").strip():
        out.append(("主输出缺 confidence", "confidence 为空"))
    return out


def violations_j3_3(structure):
    """J3-3：每个技能组都有 role + confidence + evidence。

    返回 [(组 id, 说明)]。
    """
    out = []
    for _g in ((structure or {}).get("skill_groups") or []):
        _gid = _g.get("id")
        if not (_g.get("role") or "").strip():
            out.append((_gid, "缺 role"))
        if not (_g.get("confidence") or "").strip():
            out.append((_gid, "缺 confidence"))
        if not (_g.get("evidence") or {}):
            out.append((_gid, "缺 evidence（★ role 判定不能没有依据）"))
    return out


def violations_j3_4(structure):
    """J3-4：computed 在四值内；computed=null 时 confidence=low 且有 reason。

    返回 [(组 id, 说明)]。
    """
    out = []
    _ents = ((structure or {}).get("pob2_computation_boundaries") or {}).get("entries") or []
    for _e in _ents:
        _gid = _e.get("group_id")
        _raw = _e.get("computed")
        _is_null = _raw is None
        _c = str(_raw)
        if not _is_null and _c not in COMPUTED_VALUES:
            out.append((_gid, "computed=%s 不在 %s/null 里" % (_c, "/".join(COMPUTED_VALUES))))
            continue
        if _is_null:
            if str(_e.get("confidence") or "") != "low":
                out.append((_gid, "computed=null 但 confidence=%s（★ null 必须 low）"
                            % _e.get("confidence")))
            if not (_e.get("reason") or "").strip():
                out.append((_gid, "computed=null 但没有 reason（★ 不猜）"))
    return out


def _asd_rows(all_skill_dps):
    """all_skill_dps.json 的行列表。

    产物有两种形态：{rows: [...]}（当前）与裸数组（★ 旧版 scan_all_dps 的输出）。
    两种都要认，★ 否则判据脚本会在旧产物上崩掉。
    """
    if isinstance(all_skill_dps, list):
        return [r for r in all_skill_dps if isinstance(r, dict)]
    if isinstance(all_skill_dps, dict):
        _rows = all_skill_dps.get("rows")
        if isinstance(_rows, list):
            return [r for r in _rows if isinstance(r, dict)]
    return []


def violations_j3_2(structure, all_skill_dps):
    """J3-2：结构层显式声明「本次测量的 group/ws」，★ 且与层 2 实测一致。

    结构层：main_damage_skill.dps_quadruple.{group,weaponSet} + socket_group_id + weapon_set。
    层 2 实测：all_skill_dps.json 里 DPS 最大的那一行。

    返回 [(说明, 细节)]。
    """
    out = []
    _m = (structure or {}).get("main_damage_skill") or {}
    _q = _m.get("dps_quadruple") or {}
    _g = _q.get("group")
    _ws = _q.get("weaponSet")
    if _g is None or _ws is None:
        out.append(("结构层没显式声明本次测量的 group/ws",
                    "dps_quadruple.group=%r weaponSet=%r" % (_g, _ws)))
        return out
    # 结构层内部自洽：socket_group_id / weapon_set 与四元组一致
    if _m.get("socket_group_id") is not None and _m.get("socket_group_id") != _g:
        out.append(("结构层内部不一致",
                    "socket_group_id=%s 但 dps_quadruple.group=%s" % (_m.get("socket_group_id"), _g)))
    if _m.get("weapon_set") is not None and _m.get("weapon_set") != _ws:
        out.append(("结构层内部不一致",
                    "weapon_set=%s 但 dps_quadruple.weaponSet=%s" % (_m.get("weapon_set"), _ws)))
    # 与层 2 实测对齐
    _rows = _asd_rows(all_skill_dps)
    if not _rows:
        out.append(("层 2 实测数据缺失",
                    "all_skill_dps.json 没有 rows（★ 没法比对本次测量的 group/ws）"))
        return out
    _best = max(_rows, key=lambda r: (r.get("dps") or 0))
    if _best.get("group") != _g or _best.get("weaponSet") != _ws:
        out.append(("声明与层 2 实测不一致",
                    "结构层声明 group=%s ws=%s，★ 层 2 实测最大 DPS 是 group=%s ws=%s"
                    % (_g, _ws, _best.get("group"), _best.get("weaponSet"))))
    else:
        for _f, _rk in (("avgHit", "avgHit"), ("crit", "crit")):
            _sv = _q.get(_f)
            _mv = _best.get(_rk)
            if _sv is None or _mv is None:
                continue
            if abs(float(_sv) - float(_mv)) > max(QUAD_TOLERANCE,
                                             abs(float(_mv)) * QUAD_TOLERANCE):
                out.append(("四元组与层 2 实测对不上",
                            "%s 结构层=%s 实测=%s" % (_f, _sv, _mv)))
    return out


def violations_j3_11(structure):
    """J3-11：每个 role=utility 的组有独立依据（★ 不接受「非 aura/…」硬排除）。

    三点：(1) 每个 utility 组有**正面命中**的特征（★ 不是靠排除）；
    ★ (2) 不是兜底 rule（★ 兜底 = 没命中任何已知规则）；
    ★ (3) 各组的依据不是**完全一样**（★ 一样就等于用一条通用规则打发所有组）。

    返回 [(说明, 细节)]。
    """
    out = []
    _groups = [g for g in ((structure or {}).get("skill_groups") or [])
               if g.get("role") == "utility"]
    if not _groups:
        return out
    _sigs = {}
    for _g in _groups:
        _gid = _g.get("id")
        _rule = str(_g.get("rule") or "")
        if _rule in FALLBACK_RULES:
            out.append(("靠兜底判定（★ 等于没判定）",
                        "组%s rule=%s" % (_gid, _rule)))
            continue
        _ev = _g.get("evidence") or {}
        _hit = [t for t in (_ev.get("matchedSkillTypes") or [])
                if t in UTILITY_POSITIVE_SKILL_TYPES]
        _gt = str(_ev.get("gemType") or "")
        if not _hit and _gt != "Buff":
            out.append(("没有正面判定依据",
                        "组%s 只有 rule=%s，★ matchedSkillTypes=%s gemType=%s"
                        % (_gid, _rule, _ev.get("matchedSkillTypes"), _gt)))
            continue
        if not str(_g.get("active_skill") or "").strip():
            out.append(("说不出它是什么",
                        "组%s 没有 active_skill（★ 读者定位不到这个 utility 组）" % _gid))
        _sigs.setdefault(json.dumps([_hit, _gt], ensure_ascii=False), []).append(_gid)
    if len(_groups) > 1 and len(_sigs) <= 1:
        out.append(("所有 utility 组用同一条依据",
                    "%d 个组共用同一依据 %s（★ 等于一条通用规则打发所有组）"
                    % (len(_groups), list(_sigs.keys())[0] if _sigs else "(空)")))
    return out


def violations_j3_5(structure):
    """J3-5：unresolved[] 每条有 unresolved_reason + 收敛判据。

    收敛判据 = 能回答「缺哪个 PoB2 机制」（★ mechanisms / declaredOnlyMechanisms）
    ★ + 有可核对的 evidence + 说清是谁判的（★ source_tool）。

    返回 [(说明, 细节)]。
    """
    out = []
    for _u in ((structure or {}).get("unresolved") or []):
        _typ = _u.get("type") or _u.get("source") or "?"
        if not str(_u.get("unresolved_reason") or "").strip():
            out.append(("缺 unresolved_reason", "%s：★ 没说清为什么没结论" % _typ))
        _mech = _u.get("mechanisms") or []
        _decl = _u.get("declaredOnlyMechanisms") or []
        if not _mech and not _decl:
            out.append(("缺收敛判据",
                        "%s：★ 没写缺哪个 PoB2 机制（★ mechanisms / declaredOnlyMechanisms 都空）" % _typ))
        if not (_u.get("evidence") or {}):
            out.append(("缺 evidence", "%s：★ 没有可核对的依据" % _typ))
        if not str(_u.get("source_tool") or "").strip():
            out.append(("缺 source_tool", "%s：★ 没说清这条是谁判的" % _typ))
    return out


def violations_j3_7(structure):
    """J3-7：光环/旗帜/工具/触发类组，每个对主输出有 ΔDPS 或显式 null + reason。

    「有 ΔDPS」：结构层 evidence.dps 有值（★ 实测出来的）。
    「显式 null + reason」：output_source_audit.zero_output_groups 里有这一组，
    ★ 且 verdict + message 都非空（★ 说清为什么是 0）。

    返回 [(说明, 细节)]。
    """
    out = []
    _groups = ((structure or {}).get("skill_groups") or [])
    _zmap = {}
    for _z in (((structure or {}).get("output_source_audit") or {}).get("zero_output_groups") or []):
        _zmap[_z.get("group_id")] = _z
    for _g in _groups:
        if _g.get("role") not in SUPPORT_ROLES:
            continue
        _gid = _g.get("id")
        _ev = _g.get("evidence") or {}
        if _ev.get("dps") is not None:
            continue
        _z = _zmap.get(_gid)
        if not _z:
            out.append(("既没有 ΔDPS 也没显式说明",
                        "组%s（role=%s）★ 既没实测 DPS、★ 也没进 zero_output_groups"
                        % (_gid, _g.get("role"))))
            continue
        if not str(_z.get("verdict") or "").strip():
            out.append(("缺 verdict", "组%s 的 zero_output_groups 条目没有 verdict" % _gid))
        if not str(_z.get("message") or "").strip():
            out.append(("缺原因说明",
                        "组%s 的 zero_output_groups 条目没有 message（★ 说清为什么是 0）" % _gid))
    return out


def violations_j3_10(swap_advice):
    """J3-10：护符/药水建议，每个能归到主输出技能或标「无主输出贡献」+ 原因。

    「归到主输出」：gradeDims 非空（★ 改善了哪些实测维度）。
    「无主输出贡献 + 原因」：mainOutputNote 非空。

    返回 [(说明, 细节)]。
    """
    out = []
    for _r in ((swap_advice or {}).get("rows") or []):
        _slot = str(_r.get("slot") or "")
        if not _slot.startswith(CHARM_SLOT_PREFIXES):
            continue
        _who = "%s（%s）" % (_r.get("cn") or _r.get("en") or "?", _slot)
        if _r.get(CHARM_ATTRIBUTION_FIELD):
            continue
        if str(_r.get(CHARM_NO_CONTRIB_FIELD) or "").strip():
            continue
        out.append(("既没归到主输出、也没标无贡献",
                    "%s ★ 没有 %s 归因、★ 也没有 %s 说明"
                    % (_who, CHARM_ATTRIBUTION_FIELD, CHARM_NO_CONTRIB_FIELD)))
    return out

def check(data_dir, rep):
    dd = Path(data_dir)
    rp = _find_report(dd)
    _labels = (("J3-6", "触发链节点有机制依据"),
               ("J3-8", "伤害结构覆盖全部伤害组且带口径"),
               ("J3-9", "防御画像字段齐全且已知偏差已标注"))
    # ---------- J3-1 / J3-3 / J3-4 结构层契约（★ 不依赖报告）----------
    _st_path = dd / "build_structure.json"
    _st = _load(_st_path) or {}
    if not _st_path.is_file():
        for _tag, _lb in (("J3-1", "主输出四元组齐且 confidence 不为 low"),
                         ("J3-3", "每个技能组有 role/confidence/evidence"),
                         ("J3-4", "computed 四值合法且 null 有 confidence=low 与 reason")):
            rep.details.append(
                ("[%s] 结构层产物缺失，无法判定\\n"
                 "  期望: 有 build_structure.json\\n"
                 "  实际: %s 不存在\\n"
                 "  位置: %s\\n"
                 "  建议: 先跑 build_structure.py")
                % (_tag, _st_path, dd))
            rep.add(_tag, _lb, 0, 0)
    else:
        # J3-1 主输出四元组
        _v1 = violations_j3_1(_st)
        for _why, _detail in _v1:
            rep.details.append(
                ("[J3-1] 主输出四元组不合契约\\n"
                 "  期望: group/weaponSet/avgHit/crit 四个值都在，★ 且 confidence 不是 low\\n"
                 "  实际: %s —— %s\\n"
                 "  位置: %s -> main_damage_skill\\n"
                 "  建议: 查结构层的主输出判定，★ 低置信时不要把它当测量口径")
                % (_why, _detail, _st_path))
        rep.add("J3-1", "主输出四元组齐且 confidence 不为 low",
                1 if not _v1 else 0, 1)
        # J3-3 每组三要素
        _v3 = violations_j3_3(_st)
        for _gid, _why in _v3:
            rep.details.append(
                ("[J3-3] 技能组要素缺失\\n"
                 "  期望: 每组都有 role + confidence + evidence\\n"
                 "  实际: 组%s %s\\n"
                 "  位置: %s -> skill_groups[]\\n"
                 "  建议: role 判定必须留依据，★ 没有 evidence 就等于没判定")
                % (_gid, _why, _st_path))
        _n3 = len(_st.get("skill_groups") or [])
        rep.add("J3-3", "每个技能组有 role/confidence/evidence",
                max(0, _n3 - len(_v3)), _n3)
        # J3-2 结构层声明的本次测量 vs 层 2 实测
        _asd = _load(dd / "all_skill_dps.json") or {}
        _v2 = violations_j3_2(_st, _asd)
        for _why, _detail in _v2:
            rep.details.append(
                ("[J3-2] 结构层声明与层 2 实测不一致\\n"
                 "  期望: 结构层显式声明本次测量的 group/ws，★ 且与层 2 实测一致\\n"
                 "  实际: %s —— %s\\n"
                 "  位置: %s -> main_damage_skill + all_skill_dps.json\\n"
                 "  建议: 查结构层的主输出判定，★ 别和层 2 实测脱节")
                % (_why, _detail, dd))
        rep.add("J3-2", "结构层声明的本次测量 group/ws 与层 2 实测一致",
                1 if not _v2 else 0, 1)

        # J3-5 unresolved 的收敛判据
        _v5 = violations_j3_5(_st)
        for _why, _detail in _v5:
            rep.details.append(
                ("[J3-5] unresolved 条目缺收敛判据\\n"
                 "  期望: 每条有 unresolved_reason + 收敛判据（★ 缺哪个 PoB2 机制 / 能否本地判定）\\n"
                 "  实际: %s —— %s\\n"
                 "  位置: %s -> unresolved[]\\n"
                 "  建议: 说清缺哪个机制、★ 有没有可核对的依据")
                % (_why, _detail, _st_path))
        _n5 = len(_st.get("unresolved") or [])
        rep.add("J3-5", "unresolved 每条有 unresolved_reason + 收敛判据",
                max(0, _n5 - len(_v5)), _n5)

        # J3-7 光环/工具类组对主输出有交代
        _v7 = violations_j3_7(_st)
        for _why, _detail in _v7:
            rep.details.append(
                ("[J3-7] 光环/工具类组对主输出没有交代\\n"
                 "  期望: 每个光环/旗帜/工具/触发组要么有实测 ΔDPS、★ 要么显式 null + reason\\n"
                 "  实际: %s —— %s\\n"
                 "  位置: %s -> skill_groups[] + output_source_audit.zero_output_groups[]\\n"
                 "  建议: 消融测一下，★ 或者显式写清为什么不是输出源")
                % (_why, _detail, _st_path))
        _sp7 = len([g for g in (_st.get("skill_groups") or [])
                    if g.get("role") in SUPPORT_ROLES])
        rep.add("J3-7", "光环/工具类组有 ΔDPS 或显式 null + reason",
                max(0, _sp7 - len(_v7)), _sp7)

        # J3-10 护符/药水的归因
        _sa = _load(dd / "swap_advice.json") or {}
        _v10 = violations_j3_10(_sa)
        for _why, _detail in _v10:
            rep.details.append(
                ("[J3-10] 护符/药水建议没有主输出归因\\n"
                 "  期望: 每个能归到主输出技能（%s），★ 或标「无主输出贡献」+ 原因（%s）\\n"
                 "  实际: %s —— %s\\n"
                 "  位置: %s -> rows[]\\n"
                 "  建议: 药剂效果需触发时，★ 显式写「无主输出贡献 + 原因」，★ 别只留一个 0")
                % (CHARM_ATTRIBUTION_FIELD, CHARM_NO_CONTRIB_FIELD, _why, _detail,
                   dd / "swap_advice.json"))
        _ch10 = len([r for r in (_sa.get("rows") or [])
                     if str(r.get("slot") or "").startswith(CHARM_SLOT_PREFIXES)])
        rep.add("J3-10", "护符/药水建议有主输出归因或无贡献说明",
                max(0, _ch10 - len(_v10)), _ch10)

        # J3-11 utility 组要有独立依据
        _v11 = violations_j3_11(_st)
        for _why, _detail in _v11:
            rep.details.append(
                ("[J3-11] utility 组的判定依据不合规\\n"
                 "  期望: 每个 role=utility 的组有正面命中特征 + 独立依据（★ 不接受「非 aura/…」硬排除）\\n"
                 "  实际: %s —— %s\\n"
                 "  位置: %s -> skill_groups[]\\n"
                 "  建议: role 判定要有正面依据，★ 不要靠排除法")
                % (_why, _detail, _st_path))
        _u11 = len([g for g in (_st.get("skill_groups") or []) if g.get("role") == "utility"])
        rep.add("J3-11", "utility 组有正面且独立的判定依据",
                max(0, _u11 - len(_v11)), _u11)

        # J3-4 computed 契约
        _v4 = violations_j3_4(_st)
        for _gid, _why in _v4:
            rep.details.append(
                ("[J3-4] 计算边界条目不合契约\\n"
                 "  期望: computed ∈ {true,false,partial,null}；★ computed=null 时 confidence=low 且有 reason\\n"
                 "  实际: 组%s %s\\n"
                 "  位置: %s -> pob2_computation_boundaries.entries[]\\n"
                 "  建议: 算不了就标 null + reason，★ 别猜成 true/false")
                % (_gid, _why, _st_path))
        _ents = ((_st.get("pob2_computation_boundaries") or {}).get("entries") or [])
        _n4 = len(_ents)
        rep.add("J3-4", "computed 四值合法且 null 有 confidence=low 与 reason",
                max(0, _n4 - len(_v4)), _n4)

    if not rp.is_file():
        for _tag, _lb in _labels:
            _m = ("[%s] 报告缺失，无法判定\n"
                  "  期望: 有 bd_report.md\n"
                  "  实际: %s 不存在\n"
                  "  位置: %s\n"
                  "  建议: 先跑 run_e2e.py 生成报告")
            rep.add(_tag, _lb, 0, 0, _m % (_tag, rp, dd))
        return rep
    txt = rp.read_text(encoding="utf-8")
    st = _load(dd / "build_structure.json") or {}

    # ---------- J3-6 触发链 ----------
    _sec6 = _section(txt, TRIGGER_HEADING)
    _nodes = _trigger_nodes(_sec6)
    if not _nodes:
        _m = ("[J3-6] 报告里没有触发链小节或没有节点\n"
              "  期望: 触发链显式表达（★ 有 trigger 角色的组时必须列节点）\n"
              "  实际: 「%s」小节为空或缺失\n"
              "  位置: 报告 -> %s\n"
              "  建议: 报告里补触发链小节（★ 节点 + 机制依据）")
        rep.add("J3-6", "触发链节点有机制依据", 0, 0, _m % (TRIGGER_HEADING, TRIGGER_HEADING))
    else:
        _v6 = violations_j3_6(_sec6, st)
        for _x in _v6:
            rep.details.append(_x["text"])
        rep.add("J3-6", "触发链节点有机制依据", len(_nodes) - len(_v6), len(_nodes))

    # ---------- J3-8 伤害结构 ----------
    _sec8 = _section(txt, DAMAGE_HEADING)
    _rows8 = _damage_rows(_sec8)
    if not _rows8:
        _m = ("[J3-8] 报告里没有伤害结构小节\n"
              "  期望: 伤害结构列出所有伤害类组\n"
              "  实际: 「%s」小节缺失或为空\n"
              "  位置: 报告 -> %s\n"
              "  建议: 报告里补伤害结构小节")
        rep.add("J3-8", "伤害结构覆盖全部伤害组且带口径", 0, 0,
                _m % (DAMAGE_HEADING, DAMAGE_HEADING))
    else:
        _v8 = violations_j3_8(_sec8, st)
        for _x in _v8:
            rep.details.append(_x["text"])
        rep.add("J3-8", "伤害结构覆盖全部伤害组且带口径",
                max(0, len(_rows8) - len(_v8)), len(_rows8))

    # ---------- J3-9 防御画像 ----------
    _sec9 = _section(txt, DEFENSE_HEADING)
    _devkeys = []
    for _d in (st.get("known_deviations") or {}).get("items") or []:
        if _d.get("key"):
            _devkeys.append(_d.get("key"))
    for _line in _section(txt, DEVIATION_HEADING).split("\n"):
        _mm = re.search(r"（(\w+)）", _line)
        if _mm and _mm.group(1) not in _devkeys:
            _devkeys.append(_mm.group(1))
    _v9 = violations_j3_9(_sec9, _devkeys)
    for _x in _v9:
        rep.details.append(_x["text"])
    _n9 = len(_defense_blocks(_sec9)) or 1
    rep.add("J3-9", "防御画像字段齐全且已知偏差已标注",
            max(0, _n9 - len(_v9)), _n9)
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
