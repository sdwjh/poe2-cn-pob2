#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐部位缺口表：当前角色每个部位缺什么词条族。

这是「该要什么装备」的答案。★ 市场是拿着缺口表去搜，★ 不是反过来。

两条线并列：
  输出线：由目标技能的标签 -> 词条族决定（见 affix_families）。
  生存线：生命/护盾/抗性/回复/减伤/异常免疫，★ 对任何角色都成立。

每个部位给出：该找的词条族 / 当前有没有 / 缺口 / PoB2 可算性。

部位覆盖：装备槽位 / 珠宝 / 护符 / 天赋节点 / 升华节点。
每个部位都跟全游戏来源池比对（affix_index.source_pool），
所以缺口能回答「这条词缀全游戏有没有、有哪些来源」。

输出既可读（render_text）又可机读（build_gap_table 的返回值）。
"""
import json
import os
from pathlib import Path

import affix_families as af
import affix_index as ai

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()

CHARM_BASES = ("Charm",)


def _is_charm(item):
    """护符：基底名以 Charm 结尾（PoE2 1.0 把护符做成 Flask 槽位的物品）。"""
    for f in ("baseType", "typeLine"):
        v = str(item.get(f) or "")
        if v.endswith("Charm"):
            return True
    return False


def _is_flask(item):
    v = str(item.get("baseType") or item.get("typeLine") or "")
    return "Flask" in v


def _item_texts(item):
    """物品身上的所有词缀文本（显式 + 隐式 + 插槽雕纹）。"""
    out = []
    for key in ("explicitMods", "implicitMods"):
        for m in (item.get(key) or []):
            d = m.get("description") if isinstance(m, dict) else None
            if d:
                out.append(str(d))
    for r in (item.get("runeMods") or []):
        d = r.get("description") if isinstance(r, dict) else None
        if d:
            out.append(str(d))
    return out


def _covered_families(texts, idx):
    """这个物品覆盖了哪些词条族。"""
    got = {}
    for t in texts:
        for fid in ai.classify_text(t):
            got.setdefault(fid, []).append(t)
    return got


def _wanted(line, families, idx):
    """该部位要找的词条族（按 line 过滤 + 权重过滤）。"""
    out = []
    for f in families:
        if f.get("line") != line:
            continue
        if f.get("weight") == "irrelevant":
            continue
        spec = (idx.get(f["id"]) or {})
        out.append({
            "family": f["id"],
            "line": line,
            "name_cn": f.get("name_cn") or f["id"],
            "weight": f.get("weight"),
            "pob2": f.get("pob2"),
            "stat_count": spec.get("stat_count", 0),
            "cn_available": spec.get("cn_available", False),
            "note": spec.get("note"),
        })
    return out


def _slot_rows(char, wanted, idx, sources):
    """装备槽位 + 珠宝 + 护符 + 药剂的缺口行。

    ★ 每个部位对**两条线**都算一遍：★ 装备槽既承载输出词缀也承载生存词缀
    （生命/护甲/抗性哪个部位都能出），★ 所以 covered / missing 是两条线的并集，
    ★ 渲染时再按线拆开。
    """
    rows = []
    for item in (char.get("equipment") or []):
        slot = str(item.get("inventoryId") or "?")
        base = str(item.get("baseType") or item.get("typeLine") or "")
        name = str(item.get("name") or "")
        if _is_charm(item):
            kind = "charm"
        elif _is_flask(item):
            kind = "flask"
        else:
            kind = "equip"
        want = _wanted("output", wanted, idx)
        want += _wanted("survival", wanted, idx)
        if kind == "equip":
            # ★ 输出线受部位可行性约束；★ 生存线（生命/护甲/抗性）★ 哪个部位都能出
            want = ai.families_for_slot(base, [f for f in want if f.get("line") == "output"])
            want += [f for f in _wanted("survival", wanted, idx)]
        texts = _item_texts(item)
        got = _covered_families(texts, idx)
        covered = [f for f in want if f["family"] in got]
        missing = [f for f in want if f["family"] not in got]
        rows.append({
            "kind": kind,
            "slot": slot,
            "item": name,
            "base": base,
            "line": "output",
            "texts": texts,
            "covered": covered,
            "missing": missing,
            "covered_texts": got,
        })
    for j in (char.get("jewels") or []):
        base = str(j.get("typeLine") or "")
        want = _wanted("output", wanted, idx)
        want += _wanted("survival", wanted, idx)
        want = ai.families_for_slot(base, [f for f in want if f.get("line") == "output"])
        want += [f for f in _wanted("survival", wanted, idx)]
        texts = _item_texts(j)
        got = _covered_families(texts, idx)
        rows.append({
            "kind": "jewel",
            "slot": "Jewel x=%s" % j.get("x"),
            "item": str(j.get("name") or base),
            "base": base,
            "line": "output",
            "texts": texts,
            "covered": [f for f in want if f["family"] in got],
            "missing": [f for f in want if f["family"] not in got],
            "covered_texts": got,
        })
    return rows

def _passive_rows(char, wanted, idx, sources):
    """天赋节点与升华节点的缺口行。"""
    nodes = (ai.passive_nodes().get("nodes") or {})
    taken = set(str(h) for h in ((char.get("passives") or {}).get("hashes") or []))
    asc_taken = set()
    for _set, ids in ((char.get("passives") or {}).get("specialisations") or {}).items():
        for i in (ids or []):
            asc_taken.add(str(i))
    rows = []
    for kind, is_taken in (("passive", lambda nid: nid in taken),
                            ("ascendancy", lambda nid: nid in asc_taken)):
        want = _wanted("output", wanted, idx)
        # 全游戏这一类来源里，每族有哪些节点提供
        by_family = {}
        for s in sources.get(kind) or []:
            by_family.setdefault(s["family"], []).append(s)
        got = {}
        for nid, nd in nodes.items():
            is_asc = bool(nd.get("ascendancy"))
            if (kind == "ascendancy") != is_asc:
                continue
            if is_taken(nid):
                for txt in (nd.get("stats") or []):
                    for fid in ai.classify_text(txt):
                        got.setdefault(fid, []).append({"node": nid, "text": txt,
                                                       "name": nd.get("name"),
                                                       "taken": True})
        # 未占用的节点里提供的词条族（这就是「缺口但可以填」的证据）
        available = {}
        # ★ 涂油：★ 节点词缀能不能被涂油放大（PoB2 的 ModScalability 口径），
        #   ★ 涂油是可填缺口的一种手段，★ 所以标出来
        for nid, nd in nodes.items():
            is_asc = bool(nd.get("ascendancy"))
            if (kind == "ascendancy") != is_asc or is_taken(nid):
                continue
            for txt in (nd.get("stats") or []):
                for fid in ai.classify_text(txt):
                    available.setdefault(fid, []).append({"node": nid, "text": txt,
                                                         "name": nd.get("name"),
                                                         "taken": False,
                                                         "oil": ai.oil_boostable(txt)})
        rows.append({
            "kind": kind,
            "slot": "天赋树" if kind == "passive" else "升华",
            "item": "已占 %d 个节点" % (len(taken) if kind == "passive" else len(asc_taken)),
            "base": "",
            "line": "output",
            "texts": [],
            "covered": [f for f in want if f["family"] in got],
            "missing": [f for f in want if f["family"] not in got],
            "covered_texts": got,
            "available_unallocated": {k: v for k, v in available.items()
                                      if k not in got},
        })
    return rows


def build_gap_table(char, skill_ref, index=None):
    """建缺口表。

    char: char_data.json 的内容
    skill_ref: 目标技能（英文名 / 技能 ID / 中文名）
    返回 {schema_version, target, lines:{output:{...},survival:{...}}, blind_spots:[...]}
    """
    idx = index if index is not None else ai.family_index()
    fam = af.families_for_skill(skill_ref)
    if not fam.get("ok"):
        return {"schema_version": "1.0", "ok": False,
                "reason": fam.get("reason") or "目标技能没定位到",
                "target": {"skill": skill_ref},
                "lines": {}, "blind_spots": []}
    out_fams = list(fam.get("families") or [])
    srv_fams = af.survival_families()
    wanted = out_fams + srv_fams
    sources = {
        "passive": ai.source_pool("passive", idx),
        "ascendancy": ai.source_pool("ascendancy", idx),
    }
    out_rows = _slot_rows(char, wanted, idx, sources)
    out_rows += _passive_rows(char, wanted, idx, sources)
    # 每个部位对两条线各出一份视图：covered / missing 按词条族所属线拆开
    def _for_line(row, line):
        _c = dict(row)
        _c["covered"] = [f for f in (row.get("covered") or []) if f.get("line") == line]
        _c["missing"] = [f for f in (row.get("missing") or []) if f.get("line") == line]
        _c["line"] = line
        return _c

    def _line_rows(line):
        _out = []
        for _r in out_rows:
            _v = _for_line(_r, line)
            if _v["covered"] or _v["missing"]:
                _out.append(_v)
        return _out

    out_rows_only = _line_rows("output")
    srv_rows = _line_rows("survival")
    blind = ai.blind_spot_families(idx)
    # 部位天花板对照：该部位在 3 前缀 + 3 后缀的容量下能堆到的上限，
    # 以及当前装备逐族对照（命中哪几族、档差几档、缺哪几条核心族）。
    _ceil_rows = {}
    try:
        import slot_ceiling as _sc
        # ★ 天花板按两条线各算一份：★ 同一部位，★ 输出线与生存线的核心族不同，
        # ★ 所以天花板组合也不同（★ 不是同一份结果换个标签）。
        for _line in ("output", "survival"):
            for _r in _line_rows(_line):
                if _r.get("kind") not in ("equip", "jewel"):
                    continue
                _base = str(_r.get("base") or "")
                if not _base:
                    continue
                _fams = _wanted(_line, wanted, idx)
                _ceil = _sc.build_ceiling(_base, _fams, idx)
                _item = None
                for _e in (char.get("equipment") or []):
                    if str(_e.get("inventoryId")) == str(_r.get("slot")):
                        _item = _e
                        break
                _hits = _sc.current_affixes(_item or {}, idx, _ceil.get("pool"))
                _cmp = _sc.compare(_ceil, _hits, idx)
                _ceil_rows["%s|%s" % (_line, _r.get("slot"))] = {
                    "line": _line, "kind": _r.get("kind"), "base": _base,
                    "item": _r.get("item"),
                    "ceiling": _ceil, "current": _cmp,
                    "marketAnchors": _sc.market_anchors(_cmp, _ceil)}
    except Exception:
        _ceil_rows = {}

        _ceil_rows = {}

    return {
        "schema_version": "1.0",
        "ok": True,
        "target": {
            "skill": fam.get("skill"),
            "skillRef": fam.get("skill") or fam.get("name"),
            "name": fam.get("name"),
            "tags": fam.get("tags") or [],
            "raw_tags": fam.get("raw_tags") or [],
        },
        "lines": {
            "output": {
                "families": _wanted("output", wanted, idx),
                "slots": out_rows_only,
            },
            "survival": {
                "families": _wanted("survival", wanted, idx),
                "slots": srv_rows,
            },
        },
        "ceilings": _ceil_rows,
        "blind_spots": [{"family": b["id"], "name_cn": b["name_cn"],
                        "pob2": b["pob2"], "note": b.get("note"),
                        "stat_count": b.get("stat_count"),
                        "cn_available": b.get("cn_available")} for b in blind],
    }


def render_text(table):
    """缺口表的可读渲染（给人看）。"""
    if not table.get("ok"):
        return "缺口表：目标技能没定位到（%s）" % (table.get("reason") or "")
    L = []
    t = table.get("target") or {}
    L.append("目标技能：%s（%s）" % (t.get("name") or t.get("skill"), t.get("skill")))
    L.append("标签集：%s" % ("、".join(t.get("tags") or []) or "-"))
    for line_key, title in (("output", "输出线"), ("survival", "生存线")):
        line = (table.get("lines") or {}).get(line_key) or {}
        L.append("")
        L.append("=== %s ===" % title)
        fams = line.get("families") or []
        L.append("要找的词条族 %d 个：%s" % (len(fams),
                 "、".join("%s(%s)" % (f["name_cn"], f["weight"]) for f in fams)))
        for row in (line.get("slots") or []):
            L.append("  [%s] %s%s" % (row["kind"], row["slot"],
                     ("  " + row["item"]) if row.get("item") else ""))
            if row.get("covered"):
                L.append("      已有：%s" % "、".join(f["name_cn"] for f in row["covered"]))
            if row.get("missing"):
                L.append("      缺：%s" % "、".join("%s[%s]" % (f["name_cn"], f["pob2"])
                                                 for f in row["missing"]))
            avail = row.get("available_unallocated") or {}
            if avail:
                L.append("      可填（未占用节点）：%s" %
                         "、".join("%s×%d" % (k, len(v)) for k, v in sorted(avail.items())))
    # 部位天花板对照（★ 缺口表之上的一层：★ 这个部位能堆到的上限长什么样）
    _cv = table.get("ceilings") or {}
    if _cv:
        L.append("")
        L.append("=== 部位天花板词条组合（3 前缀 + 3 后缀的容量约束）===")
        for _line_key, _line_title in (("output", "输出线"), ("survival", "生存线")):
            _rows = [(_k, _v) for _k, _v in sorted(_cv.items()) if _k.startswith(_line_key + "|")]
            if not _rows:
                continue
            L.append("")
            L.append("--- %s ---" % _line_title)
            for _k, _v in _rows:
                _c = _v.get("ceiling") or {}
                _cur = _v.get("current") or {}
                L.append("  [%s] 前缀 %d 条 / 后缀 %d 条" % (
                    _k.split("|", 1)[-1], len(_c.get("prefix") or []), len(_c.get("suffix") or [])))
                for _pfx in (_c.get("prefix") or []):
                    L.append("      前缀 %s %s：%s%s" % (
                        _pfx.get("tier") or "T1", _pfx.get("name_cn"), _pfx.get("text"),
                        "（稀有：覆盖率 %.2f%%）" % ((_pfx.get("coverage") or 0) * 100) if _pfx.get("rare") else ""))
                if _cur.get("covered"):
                    L.append("      已覆盖：%s" % "、".join(
                        "%s(T%s→%s)" % (x.get("name_cn"), x.get("currentTier") or "-", x.get("ceilingTier") or "-")
                        for x in _cur["covered"]))
                if _cur.get("missing"):
                    L.append("      缺核心族：%s" % "、".join(
                        "%s(%s)" % (x.get("name_cn"), x.get("slot")) for x in _cur["missing"]))
                if _cur.get("tierGap"):
                    L.append("      档差：%s" % "、".join(
                        "%s 差 %s 档" % (x.get("name_cn"), x.get("tierGap")) for x in _cur["tierGap"]))
                if _cur.get("unrelated"):
                    L.append("      无关词缀占位：%s" % "、".join(
                        x.get("family") for x in _cur["unrelated"]))
                if _v.get("marketAnchors"):
                    L.append("      市场要找：%s" % "、".join(
                        "%s %s" % (x.get("name_cn"), x.get("tierHint")) for x in _v["marketAnchors"]))

    blind = table.get("blind_spots") or []
    if blind:
        L.append("")
        L.append("=== PoB2 盲区（走上界估算，不当 0 用）===")
        for b in blind:
            L.append("  %s（%s）：%s" % (b["name_cn"], b["family"], b.get("note") or ""))
    return "\n".join(L)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--char", default=None)
    ap.add_argument("--skill", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    char_path = a.char or (DATA / "roles" / "poe2-cn-wegame-1.0" / "char_data.json")
    char = json.loads(Path(char_path).read_text(encoding="utf-8"))
    _ref = a.skill
    if not _ref:
        # 目标技能没给就用结构层的主输出技能（不猜 BD）
        try:
            _st = json.loads((DATA / "roles" / "poe2-cn-wegame-1.0" / "build_structure.json").read_text(encoding="utf-8"))
            _ref = (_st.get("main_damage_skill") or {}).get("skill_name")
        except Exception:
            _ref = None
    table = build_gap_table(char, _ref)
    txt = render_text(table)
    if a.out:
        Path(a.out).write_text(json.dumps(table, ensure_ascii=False, indent=1),
                                encoding="utf-8")
        print("已写 " + a.out)
    print(txt)
