#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""层 2 三条核心判据（J2-1 / J2-2 / J2-3）。

只读产物 + 断言，**不做任何计算/转换**（★ 不碰 PoB2、不碰国服 API）。
失败时按 §0 固定四段输出：期望 / 实际 / 位置 / 建议动作。

判据来源：poe2-dev/JUDGE-CRITERIA.md（第 2 节）。

用法:
    python poe2-kit/check_layer2.py --data-dir <角色产物目录>
    python poe2-kit/check_layer2.py --data-dir <dir> --json
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ★ 「提升建议批次」在报告里的小节标题（★ 批次 = 这一节列出的归因记录）
BATCH_HEADING = "## 边际收益 Top 10（带归因）"

# ★ 官方交易深链形态（★ PoB2 官方的交易搜索深链，★ 见 TradeQuery.lua:1398）
CANONICAL_URL = re.compile(r"^https://poe\.game\.qq\.com/trade2/search/[^/]+/[A-Za-z0-9_\-]+$")

# ★ 市场产物文件名（★ 角色目录下的市场快照）
MARKET_ARTIFACTS = ("market_swap.json", "market_gap.json",
                   "market_find_ring.json", "market_find_jewel.json",
                   "market_find_weapon.json", "market_find_body.json")


# J2-6：面板字段集（★ 实测口径：main 11 个 + player 10 个）
PANEL_MAIN_FIELDS = ("Armour", "AverageDamage", "CritChance", "EnergyShield",
                    "Evasion", "Life", "Mana", "Speed", "Spirit",
                    "TotalDPS", "Ward")
PANEL_PLAYER_FIELDS = ("ChaosResist", "ColdResist", "Deflection", "Dex",
                      "EvadeChance", "FireResist", "Int",
                      "LightningResist", "Str", "TotalAttr")

# J2-7：抗性字段（★ 实测口径：current / Total / OverCap / Missing）
RESIST_ELEMS = ("Fire", "Cold", "Lightning", "Chaos")
RESIST_FIELDS = ("Resist", "ResistTotal", "ResistOverCap")

# J2-8：异常抗字段
AILMENT_FIELDS = ("AilmentThreshold", "EnemyAilmentThreshold")

# ★ 报告里「在售市场 / 可购买」小节标题（★ 用于判 accepted=null 不得出现在可购买小节）
PURCHASABLE_HEADINGS = ("## 在售市场", "### 在售市场", "## 可购买", "### 可购买")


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
    """产物里的行数组（★ 不同模块字段名不同）。"""
    if not isinstance(art, dict):
        return []
    for k in ("marketRows", "rows"):
        v = art.get(k)
        if isinstance(v, list):
            return v
    return []


def _dps_rows(obj):
    """★ 扫描产物 -> 行数组（★ 兼容新对象格式 {rows,...} 与旧数组格式）。"""
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        return obj.get("rows") or []
    return []


def parse_batch(report_text):
    """★ 解析报告里的「提升建议批次」小节 -> 行列表。

    每行格式（★ run_e2e.build_report 产出）：
      - <id> | <original> -> <replacement> | affectedRole=.. group=.. ws=.. | <effectKind> | Δ=<..> | conf=<..>
    """
    out = []
    lines = (report_text or "").replace("\r\n", "\n").split("\n")
    inside = False
    for i, line in enumerate(lines):
        if line.strip().startswith(BATCH_HEADING):
            inside = True
            continue
        if inside and line.startswith("## "):
            break
        if not inside or not line.strip().startswith("- "):
            continue
        parts = [x.strip() for x in line.strip()[2:].split(" | ")]
        if len(parts) < 4:
            continue
        out.append({"id": parts[0], "effectKind": parts[3], "line": i + 1,
                    "raw": line.strip()})
    return out


def violations_j2_1(batch, source):
    """★ J2-1：★ null 变体（no_effect）不得进入「提升建议批次」。

    判定：★ 批次里出现 effectKind == "no_effect" 的行 -> 违规（★ 点名该变体 id）。
    返回：★ 违规列表（★ 每条含四段定位信息）。
    """
    out = []
    for r in batch or []:
        if (r.get("effectKind") or "") != "no_effect":
            continue
        out.append({
            "id": r.get("id"),
            "text": ("[J2-1] 变体 %s 是 no_effect 却进了提升建议批次\n"
                     "  期望: 批次里不含 no_effect 变体（★ null 变体不得进提升建议）\n"
                     "  实际: effectKind=no_effect（★ 该变体无任何实测收益，★ Δ 为 null）\n"
                     "  位置: %s -> %s 第 %s 行\n"
                     "  建议: 在批次组装处过滤 effectKind=no_effect 的记录"
                     "        （★ run_e2e.build_report 的「边际收益 Top 10」批次）")
                    % (r.get("id"), source, BATCH_HEADING, r.get("line")),
        })
    return out


def _ws_deltas(records_id, scan_dir, group):
    """★ 变体 vs 基线在**指定组**上的 ws1 / ws2 Δ（★ 从扫描产物行比对）。

    返回 (d1, d2)：★ 任一缺失 -> None（★ 口径不可判定就不判，★ 不猜）。
    """
    base = _dps_rows(_load(Path(scan_dir) / "all_skill_dps.json"))
    var = _dps_rows(_load(Path(scan_dir) / str(records_id) / "all_skill_dps.json"))
    if not base or not var:
        return None, None

    def pick(rows, ws):
        for r in rows:
            if r.get("group") == group and r.get("weaponSet") == ws:
                return r.get("dps")
        return None

    out = []
    for ws in (1, 2):
        b, v = pick(base, ws), pick(var, ws)
        if b is None or v is None:
            return None, None
        out.append(round((v or 0) - (b or 0), 1))
    return out[0], out[1]


def violations_j2_2(records, scan_dir, source):
    """★ J2-2：★ 同一变体的 Δ 必须是**同一口径**（★ ws1 或 ws2），

    ★ 或显式标注分口径（deltaByWeaponSet）；★ 不得把 ws1 与 ws2 的 Δ 混着比。

    判定：★ dps_change 记录若无 deltaByWeaponSet 标注，★ 且该变体在 ws1/ws2 上的
    ★ 实测 Δ 不相等 -> 口径混用且未标注 -> 违规（★ 点名变体 id 并给出 ws1/ws2 数值）。
    """
    out = []
    for r in records or []:
        if (r.get("effectKind") or "") != "dps_change":
            continue
        if r.get("deltaByWeaponSet"):
            continue                      # ★ 已显式标注分口径 -> 通过
        gid = r.get("affectedGroupId")
        if gid is None:
            continue                      # ★ 不绑定单一组 -> 口径不可判定 -> 不猜
        d1, d2 = _ws_deltas(r.get("id"), scan_dir, gid)
        if d1 is None or d2 is None:
            continue                      # ★ 算不出分口径 -> 不判
        if abs((d1 or 0) - (d2 or 0)) <= 1e-6:
            continue                      # ★ 两套武器组 Δ 相同 -> 口径一致
        _msg = ("[J2-2] 变体 %s 混用了 ws1 与 ws2 的 Δ 且无口径标注（ws1=%s, ws2=%s）\n"
                "  期望: Δ 口径单一（ws1 或 ws2），或显式标注 deltaByWeaponSet\n"
                "  实际: affectedDeltaDps=%s affectedWeaponSet=%s 无 deltaByWeaponSet，实测 ws1=%s ws2=%s\n"
                "  位置: %s -> 记录 id=%s\n"
                "  建议: 在归因记录写回 deltaByWeaponSet（按 组/武器组 分口径），不要改归因语义本身")
        _msg = _msg % (r.get("id"), d1, d2, r.get("affectedDeltaDps"),
                       r.get("affectedWeaponSet"), d1, d2, source, r.get("id"))
        out.append({"id": r.get("id"), "text": _msg})
    return out


def _purchasable_ids(report_text):
    """★ 报告里「在售市场 / 可购买」小节提到的条目 id（★ 用于判 accepted=null 不得进可购买小节）。"""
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


def violations_j2_3(arts, report_text, source):
    """★ J2-3：★ 市场建议必须带 accepted（true/false/null）；

    ★ accepted=true 必须有**官方深链**；★ accepted=null 不得出现在可购买小节。

    arts：★ [(产物名, 产物对象, 行数组)]；★ report_text：★ 报告全文。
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
                _m = ("[J2-3] 市场条目 %s 缺 accepted 字段\n"
                      "  期望: accepted ∈ {true, false, null}\n"
                      "  实际: 字段不存在\n"
                      "  位置: %s -> rows[%d]\n"
                      "  建议: 在测量层回写 accepted（★ 区分「真 0」与「没生效」）")
                out.append({"id": rid, "text": _m % (rid, name, i)})
                continue
            if acc not in (True, False, None):
                _m = ("[J2-3] 市场条目 %s 的 accepted 取值非法\n"
                      "  期望: accepted ∈ {true, false, null}\n"
                      "  实际: accepted=%r\n"
                      "  位置: %s -> rows[%d]\n"
                      "  建议: accepted 只能是布尔或 null（★ null = 尚未判定）")
                out.append({"id": rid, "text": _m % (rid, acc, name, i)})
                continue
            if acc is True and not (url and CANONICAL_URL.match(str(url))):
                _m = ("[J2-3] 市场条目 %s accepted=true 但没有官方深链\n"
                      "  期望: accepted=true 必须带官方深链（poe.game.qq.com/trade2/search/...）\n"
                      "  实际: url=%r\n"
                      "  位置: %s -> rows[%d]\n"
                      "  建议: 用官方交易搜索深链（★ TradeQuery.lua 的 B64GzipEncode 形态）")
                out.append({"id": rid, "text": _m % (rid, url, name, i)})
                continue
            if acc is None and rid in _purch:
                _m = ("[J2-3] 市场条目 %s accepted=null 却出现在可购买小节\n"
                      "  期望: accepted=null 不得出现在可购买/在售小节\n"
                      "  实际: accepted=null 且出现在报告的在售市场小节\n"
                      "  位置: %s -> rows[%d]\n"
                      "  建议: accepted=null 的条目移出可购买小节（★ 或先判定再列入）")
                out.append({"id": rid, "text": _m % (rid, name, i)})
    return out



def violations_j2_6(panels):
    """J2-6：ws1/ws2 各有 main 11 字段 + player 10 字段。

    返回 [(武器组, 缺失字段列表)]。
    """
    out = []
    for _ws in ("ws1", "ws2"):
        _p = (panels or {}).get(_ws) or {}
        _m = _p.get("main") or {}
        _pl = _p.get("player") or {}
        _miss_m = [f for f in PANEL_MAIN_FIELDS if f not in _m]
        _miss_p = [f for f in PANEL_PLAYER_FIELDS if f not in _pl]
        if _miss_m or _miss_p:
            out.append((_ws, ["main 缺 " + ", ".join(_miss_m) if _miss_m else "",
                        "player 缺 " + ", ".join(_miss_p) if _miss_p else ""]))
    return out


def violations_j2_7(output_all):
    """J2-7：4 抗性 × {current,Total,OverCap,Missing} 齐。

    返回 [(抗性, 缺失字段列表)]。
    """
    out = []
    for _e in RESIST_ELEMS:
        _miss = []
        for _f in RESIST_FIELDS:
            if (_e + _f) not in (output_all or {}):
                _miss.append(_e + _f)
        if ("Missing" + _e + "Resist") not in (output_all or {}):
            _miss.append("Missing" + _e + "Resist")
        if _miss:
            out.append((_e, _miss))
    return out


def violations_j2_8(output_all):
    """J2-8：AilmentThreshold 与 EnemyAilmentThreshold 存在且非 null。

    返回 [(字段, 说明)]。
    """
    out = []
    for _f in AILMENT_FIELDS:
        if _f not in (output_all or {}):
            out.append((_f, "字段缺失"))
        elif (output_all or {}).get(_f) is None:
            out.append((_f, "值为 null"))
    return out


def violations_j2_9(panels):
    """J2-9：ws1 与 ws2 各有一份完整面板。

    返回 [(武器组, 说明)]。
    """
    out = []
    for _ws in ("ws1", "ws2"):
        _p = (panels or {}).get(_ws) or {}
        if not _p:
            out.append((_ws, "该武器组没有面板（★ 单武器组构筑时 ws2 可能缺）"))
            continue
        if not _p.get("main"):
            out.append((_ws, "main 段为空"))
        if not _p.get("player"):
            out.append((_ws, "player 段为空"))
    return out


def violations_j2_10(char_data):
    """J2-10：每颗珠宝 inventoryId == PassiveJewels、x 唯一、有 typeLine/explicitMods。

    返回 [(说明, 细节)]。
    """
    out = []
    _seen = {}
    for _j in ((char_data or {}).get("jewels") or []):
        _iid = _j.get("inventoryId")
        _x = _j.get("x")
        if _iid != "PassiveJewels":
            out.append(("inventoryId 不是 PassiveJewels",
                        "inventoryId=%s x=%s" % (_iid, _x)))
            continue
        if _x is None:
            out.append(("缺插槽索引 x", "inventoryId=%s" % _iid))
            continue
        if _x in _seen:
            out.append(("插槽索引 x 不唯一", "x=%s 出现多次" % _x))
        _seen[_x] = 1
        if not _j.get("typeLine"):
            out.append(("缺 typeLine", "x=%s" % _x))
        # explicitMods 可以是**空数组**（★ 没有显式词缀的宝石合法），
        # 所以只判「字段不存在」，不判「为空」。
        if "explicitMods" not in _j:
            out.append(("缺 explicitMods 字段", "x=%s" % _x))
    return out


def violations_j2_5(structure, records):
    """J2-5：结构层声明的主输出 group/ws == 变体测量所用 group/ws。

    ★ 「变体测量所用」= 每条变体记录的 socketGroupId / weaponSet / mainRow
    ★ （★ 变体**实测**的口径）；★ 不是 affectedGroupId（★ 那是「这次改动影响哪个组」，
    ★ 本来就可以不是主输出组）。

    返回 [(说明, 细节)]。
    """
    out = []
    _m = (structure or {}).get("main_damage_skill") or {}
    _q = _m.get("dps_quadruple") or {}
    _g = _q.get("group") if _q.get("group") is not None else _m.get("socket_group_id")
    _ws = _q.get("weaponSet") if _q.get("weaponSet") is not None else _m.get("weapon_set")
    if _g is None or _ws is None:
        out.append(("结构层没声明主输出 group/ws",
                    "dps_quadruple.group=%r weaponSet=%r" % (_q.get("group"), _q.get("weaponSet"))))
        return out
    if not records:
        out.append(("没有变体记录可判", "★ 扫描层没产出记录，★ 没法比对测量口径"))
        return out
    for _r in records:
        _rid = _r.get("id")
        _mr = _r.get("mainRow") or {}
        if _r.get("socketGroupId") != _g or _r.get("weaponSet") != _ws:
            out.append(("变体测量口径与结构层声明不一致",
                        "%s socketGroupId=%s weaponSet=%s（★ 声明是 %s/%s）"
                        % (_rid, _r.get("socketGroupId"), _r.get("weaponSet"), _g, _ws)))
            continue
        if _mr and (_mr.get("group") != _g or _mr.get("weaponSet") != _ws):
            out.append(("变体实测行与结构层声明不一致",
                        "%s mainRow=%s/%s（★ 声明是 %s/%s）"
                        % (_rid, _mr.get("group"), _mr.get("weaponSet"), _g, _ws)))
    return out

def check(data_dir, rep):
    dd = Path(data_dir)

    # ---------- J2-6/7/8/9/10 面板与产物契约 ----------
    _po_path = dd / "pob2_output.json"
    _cd_path = dd / "char_data.json"
    _po = {}
    _cd = {}
    if _po_path.is_file():
        try:
            _po = json.loads(_po_path.read_text(encoding="utf-8"))
        except Exception:
            _po = {}
    if _cd_path.is_file():
        try:
            _cd = json.loads(_cd_path.read_text(encoding="utf-8"))
        except Exception:
            _cd = {}
    _panels = _po.get("panels") or {}
    _oa = _po.get("outputAll") or {}

    # J2-6 面板字段集
    _v6 = violations_j2_6(_panels)
    for _ws, _miss in _v6:
        rep.details.append(
            ("[J2-6] 面板字段不齐\\n"
             "  期望: %s 的 main 有 %d 字段、player 有 %d 字段\\n"
             "  实际: %s\\n"
             "  位置: %s -> panels.%s\\n"
             "  建议: 查 run_build 的面板产出，★ 或更新字段清单（★ 引擎变了就同步这里）")
            % (_ws, len(PANEL_MAIN_FIELDS), len(PANEL_PLAYER_FIELDS),
               " / ".join([m for m in _miss if m]), _po_path, _ws))
    _n6 = len(_panels) * (len(PANEL_MAIN_FIELDS) + len(PANEL_PLAYER_FIELDS))
    rep.add("J2-6", "面板 main 11 字段 + player 10 字段",
            max(0, _n6 - len(_v6) * (len(PANEL_MAIN_FIELDS) + len(PANEL_PLAYER_FIELDS))), _n6)

    # J2-7 抗性四值
    _v7 = violations_j2_7(_oa)
    for _e, _miss in _v7:
        rep.details.append(
            ("[J2-7] 抗性字段不齐\\n"
             "  期望: %s 抗性有 current/Total/OverCap/Missing 四个值\\n"
             "  实际: 缺 %s\\n"
             "  位置: %s -> outputAll\\n"
             "  建议: 查引擎 CalcDefence 的抗性输出，★ 或更新字段清单")
            % (_e, ", ".join(_miss), _po_path))
    _n7 = len(RESIST_ELEMS) * (len(RESIST_FIELDS) + 1)
    rep.add("J2-7", "4 抗性的 current/Total/OverCap/Missing 齐",
            max(0, _n7 - len(_v7) * 4), _n7)

    # J2-8 异常抗
    _v8 = violations_j2_8(_oa)
    for _f, _why in _v8:
        rep.details.append(
            ("[J2-8] 异常抗字段缺失或为 null\\n"
             "  期望: %s 存在且非 null\\n"
             "  实际: %s\\n"
             "  位置: %s -> outputAll\\n"
             "  建议: 查引擎的异常抗输出")
            % (_f, _why, _po_path))
    rep.add("J2-8", "AilmentThreshold 与 EnemyAilmentThreshold 非 null",
            len(AILMENT_FIELDS) - len(_v8), len(AILMENT_FIELDS))

    # J2-9 两套武器组
    _v9 = violations_j2_9(_panels)
    for _ws, _why in _v9:
        rep.details.append(
            ("[J2-9] 武器组面板缺失\\n"
             "  期望: ws1 与 ws2 各有一份完整面板\\n"
             "  实际: %s —— %s\\n"
             "  位置: %s -> panels\\n"
             "  建议: 单武器组构筑时 ws2 可以缺，★ 但要显式标注而不是静默")
            % (_ws, _why, _po_path))
    _n9 = 2
    rep.add("J2-9", "ws1 与 ws2 各有一份完整面板",
            max(0, _n9 - len(_v9)), _n9)

    # J2-10 珠宝字段
    _v10 = violations_j2_10(_cd)
    for _why, _detail in _v10:
        rep.details.append(
            ("[J2-10] 珠宝记录不合契约\\n"
             "  期望: inventoryId == PassiveJewels、x 唯一、有 typeLine/explicitMods\\n"
             "  实际: %s —— %s\\n"
             "  位置: %s -> jewels[]\\n"
             "  建议: 查转换器的珠宝导入路径（★ PoB2 按 x 定位插槽）")
            % (_why, _detail, _cd_path))
    _n10 = len(_cd.get("jewels") or [])
    rep.add("J2-10", "珠宝 inventoryId/x/typeLine/explicitMods 合契约",
            max(0, _n10 - len(_v10)), _n10)

    # ---------- J2-5 结构层声明 vs 变体测量口径 ----------
    _st5 = _load(dd / "build_structure.json") or {}
    _recs5 = []
    _rp5 = dd / "scan" / "records_full.jsonl"
    if _rp5.is_file():
        try:
            for _ln in _rp5.read_text(encoding="utf-8").splitlines():
                if not _ln.strip():
                    continue
                try:
                    _recs5.append(json.loads(_ln))
                except Exception:
                    pass
        except Exception:
            _recs5 = []
    _v5 = violations_j2_5(_st5, _recs5)
    for _why, _detail in _v5:
        rep.details.append(
            ("[J2-5] 变体测量口径与结构层声明不一致\\n"
             "  期望: 结构层声明的主输出 group/ws == 变体测量所用 group/ws\\n"
             "  实际: %s —— %s\\n"
             "  位置: %s -> scan/records_full.jsonl\\n"
             "  建议: 变体实测要跟结构层声明的主输出口径一致，★ 不然 Δ 对不上口径")
            % (_why, _detail, _rp5))
    _n5 = len(_recs5) or 1
    rep.add("J2-5", "变体测量口径 == 结构层声明的主输出 group/ws",
            max(0, _n5 - len(_v5)), _n5)


    # ---------- J2-1 提升建议批次不含 null 变体 ----------
    rp = _find_report(dd)
    if not rp.is_file():
        rep.add("J2-1", "提升建议批次不含 no_effect 变体", 0, 0,
                "[J2-1] 报告缺失，无法判定提升建议批次\n"
                "  期望: 有 bd_report.md（★ 批次在报告里）\n"
                "  实际: %s 不存在\n"
                "  位置: %s\n"
                "  建议: 先跑 run_e2e.py 生成报告" % (rp, dd))
    else:
        _batch = parse_batch(rp.read_text(encoding="utf-8"))
        _txt = rp.read_text(encoding="utf-8")
        if not _batch:
            rep.add("J2-1", "提升建议批次不含 no_effect 变体", 0, 0,
                    "[J2-1] 报告里没有提升建议批次小节\n"
                    "  期望: 报告含「%s」小节\n"
                    "  实际: 小节缺失或为空\n"
                    "  位置: %s\n"
                    "  建议: 跑扫描层产出 records_full.jsonl 后再生成报告"
                    % (BATCH_HEADING, rp))
        else:
            _v1 = violations_j2_1(_batch, rp)
            for _x in _v1:
                rep.details.append(_x["text"])
            rep.add("J2-1", "提升建议批次不含 no_effect 变体",
                    len(_batch) - len(_v1), len(_batch))

    # ---------- J2-2 同一变体的 Δ 口径一致 ----------
    _recs_p = dd / "scan" / "records_full.jsonl"
    _recs = []
    if _recs_p.is_file():
        for _l in _recs_p.read_text(encoding="utf-8").splitlines():
            if _l.strip():
                try:
                    _recs.append(json.loads(_l))
                except Exception:
                    pass
    if not _recs:
        rep.add("J2-2", "同一变体的 Δ 口径一致", 0, 0,
                "[J2-2] 归因记录缺失，无法判定 Δ 口径\n"
                "  期望: 有 records_full.jsonl（★ 归因记录）\n"
                "  实际: %s 不存在或为空\n"
                "  位置: %s\n"
                "  建议: 先跑 marginal_scan.py 产出全量归因记录" % (_recs_p, _recs_p))
    else:
        _v2 = violations_j2_2(_recs, dd / "scan", _recs_p)
        for _x in _v2:
            rep.details.append(_x["text"])
        _cand2 = [r for r in _recs
                  if (r.get("effectKind") or "") == "dps_change"
                  and r.get("affectedGroupId") is not None]
        rep.add("J2-2", "同一变体的 Δ 口径一致",
                max(0, len(_cand2) - len(_v2)), len(_cand2))

    # ---------- J2-3 市场建议的 accepted 与深链 ----------
    _arts = []
    for _an in MARKET_ARTIFACTS:
        _ap = dd / _an
        if not _ap.is_file():
            continue
        _a = _load(_ap)
        if _a is None:
            continue
        _arts.append((_an, _a, _rows_of(_a)))
    if not _arts:
        rep.add('J2-3', '市场建议带 accepted 且 accepted=true 有深链', 0, 0,
                '[J2-3] 无市场产物，无法判定 accepted\n'
                '  期望: 至少 1 个市场产物\n'
                '  实际: 0 个（%s）\n'
                '  位置: %s\n'
                '  建议: 先跑 market_find/market_swap 出市场快照'
                % (', '.join(MARKET_ARTIFACTS), dd))
    else:
        _v3 = violations_j2_3(_arts, _txt, dd)
        for _x in _v3:
            rep.details.append(_x['text'])
        _n3 = sum(len(_rows) for _n, _a, _rows in _arts)
        rep.add('J2-3', '市场建议带 accepted 且 accepted=true 有深链',
                max(0, _n3 - len(_v3)), _n3)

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
