#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""闭环样例：缺口表 -> 候选 -> PoB2 重算 -> Δ。

★ 这一层证明「缺口表算的东西是真能兑现的」：
  1. 从缺口表取缺口（哪个部位、哪个词条族），
  2. 按缺口构造候选（在现有装备上补这条词缀 / 分配能提供它的天赋节点），
  3. 喂 PoB2 重算，
  4. 记录重算前后的 DPS 与生存评分与差值。

★ 两种候选构造口径（★ 都要报，★ 因为它们回答的问题不同）：
  - add：在现有物品的词缀上**补**这一条（★ 「如果我能拿到这条词缀，值多少」），
    ★ 这是缺口表的语义：★ 缺的是这一条。
  - replace：把整件物品换成只有这一条词缀的合成稀有（★ 与扫描层的口径一致），
    ★ 这是「换装」的口径：★ 拿一件只带这条词缀的稀有去换。

只用 PoB2 实测的数值，★ 不做任何推算。

用法:
  python poe2-kit/gap_closure.py --data-dir <角色产物目录> --skill <技能名或技能 ID>
  python poe2-kit/gap_closure.py --data-dir <目录> --out closure.json
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
PY = sys.executable

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import affix_index as ai
import marginal_scan as ms
import slot_gap as sg


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def _surv(panel):
    # 生存面板评分（文档化公式）：生命+护盾+威术 + 0.1*(闪避+护甲) + 100*四抗总和。
    # 生命/护盾/护甲/闪避/壁垒在 main 面板，抗性在 player 面板，
    # 所以两个面板要合并起来算（只看 player 会把生命与护甲算成 0）。
    # 合并口径与 pob2_bridge.get_panel_by_weapon_set 一致（同一套键名）。
    _m = (panel or {}).get("main") or {}
    _p = (panel or {}).get("player") or {}
    _merged = {"life": _m.get("Life"), "mana": _m.get("Mana"), "spirit": _m.get("Spirit"),
               "energyShield": _m.get("EnergyShield"), "evasion": _m.get("Evasion"),
               "armour": _m.get("Armour"), "ward": _m.get("Ward"),
               "fireResist": _p.get("FireResist"), "coldResist": _p.get("ColdResist"),
               "lightningResist": _p.get("LightningResist"),
               "chaosResist": _p.get("ChaosResist")}
    return ms.survival_score(_merged)

def baseline(dd):
    """基线：主技能 DPS 行 + 两个武器组的面板。"""
    dps_rows = (_load(dd / "all_skill_dps.json") or {}).get("rows") or []
    po = _load(dd / "pob2_output.json") or {}
    panels = po.get("panels") or {}
    st = _load(dd / "build_structure.json") or {}
    main_skill = ((st.get("main_damage_skill") or {}).get("skill_name")) or ""
    rows = [r for r in dps_rows if (not main_skill) or r.get("skill") == main_skill]
    if not rows:
        rows = list(dps_rows)
    best = max(rows, key=lambda r: r.get("dps") or 0) if rows else None
    out = {
        "skill": (best or {}).get("skill"),
        "group": (best or {}).get("group"),
        "weaponSet": (best or {}).get("weaponSet"),
        "dps": (best or {}).get("dps"),
        "avgHit": (best or {}).get("avgHit"),
        "crit": (best or {}).get("crit"),
        "survival": {},
        "ws1_group": ((panels.get("ws1") or {}).get("mainSocketGroup")),
        "ws2_group": ((panels.get("ws2") or {}).get("mainSocketGroup")),
    }
    for ws in ("ws1", "ws2"):
        p = panels.get(ws) or {}
        out["survival"][ws] = {
            "score": _surv(p),
            "player": {k: v for k, v in (p.get("player") or {}).items()
                       if k in ("life", "energyShield", "ward", "armour", "evasion",
                               "fireResist", "coldResist", "lightningResist", "chaosResist")},
        }
    return out


def _variant_equip(char, slot, affix, mode):
    """在指定槽位上补 / 换一条词缀 -> 新的 char_data。"""
    c = json.loads(json.dumps(char))
    hit = False
    for it in (c.get("equipment") or []):
        if str(it.get("inventoryId")) != str(slot):
            continue
        hit = True
        if mode == "add":
            _mods = list(it.get("explicitMods") or [])
            _mods.append({"description": affix, "flags": {}})
            it["explicitMods"] = _mods
        else:
            it["name"] = "Closure %s, %s" % (slot, it.get("baseType") or "")
            it["frameType"] = 3
            it["explicitMods"] = [{"description": affix, "flags": {}}]
            it["implicitMods"] = []
            it["socketedItems"] = []
            it["runeMods"] = []
            it["requirements"] = []
        break
    if not hit:
        raise RuntimeError("角色身上没有槽位 %s" % slot)
    return c


def _variant_passive(char, node_id):
    """分配一个天赋 / 升华节点。"""
    c = json.loads(json.dumps(char))
    _ps = c.setdefault("passives", {})
    _h = list(_ps.get("hashes") or [])
    if int(node_id) not in [int(x) for x in _h]:
        _h.append(int(node_id))
    _ps["hashes"] = _h
    return c


def measure(dd, vchar, tag):
    """跑 PoB2 重算（run_build + scan_all_dps）-> 变体的指标。"""
    out = Path(dd).resolve() / "scan" / "closure" / tag
    if out.exists():
        shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    cp = out / "char_data.json"
    cp.write_text(json.dumps(vchar, ensure_ascii=False), encoding="utf-8")
    b = baseline(Path(dd))
    _g1 = b.get("ws1_group") or 1
    _g2 = b.get("ws2_group") or 11
    r1 = subprocess.run([PY, str(HERE / "run_build.py"), "--char", str(cp),
                         "--out", str(out), "--ws1-group", str(_g1), "--ws2-group", str(_g2)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r1.returncode != 0:
        return {"ok": False, "reason": "run_build 失败: %s" % ((r1.stdout or "") + (r1.stderr or ""))[-200:]}
    r2 = subprocess.run([PY, str(HERE / "scan_all_dps.py"), str(cp), "--out", str(out)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r2.returncode != 0:
        return {"ok": False, "reason": "scan_all_dps 失败: %s" % ((r2.stdout or "") + (r2.stderr or ""))[-200:]}
    rows = (_load(out / "all_skill_dps.json") or {}).get("rows") or []
    po = _load(out / "pob2_output.json") or {}
    panels = po.get("panels") or {}
    _sk = b.get("skill")
    _rs = [r for r in rows if r.get("skill") == _sk] or rows
    best = max(_rs, key=lambda r: r.get("dps") or 0) if _rs else None
    res = {"ok": True, "dps": (best or {}).get("dps"), "avgHit": (best or {}).get("avgHit"),
           "crit": (best or {}).get("crit"), "survival": {}}
    for ws in ("ws1", "ws2"):
        _p = panels.get(ws) or {}
        res["survival"][ws] = {"score": _surv(_p),
                               "player": {k: v for k, v in (_p.get("player") or {}).items()
                                          if k in ("life", "energyShield", "ward", "armour", "evasion",
                                                  "fireResist", "coldResist", "lightningResist", "chaosResist")}}
    return res


def _delta(base, var):
    """基线与变体的差值。"""
    out = {"dps": None, "dpsPct": None, "survival": {}, "panel": {}}
    if var.get("dps") is not None and base.get("dps"):
        out["dps"] = round(var["dps"] - base["dps"], 1)
        out["dpsPct"] = round((var["dps"] - base["dps"]) / base["dps"] * 100.0, 2)
    for ws in ("ws1", "ws2"):
        _b = ((base.get("survival") or {}).get(ws) or {})
        _v = ((var.get("survival") or {}).get(ws) or {})
        _sb, _sv = _b.get("score"), _v.get("score")
        _d = round(_sv - _sb, 1) if (_sb is not None and _sv is not None) else None
        out["survival"][ws] = {"before": _sb, "after": _sv, "delta": _d,
                               "positive": (_d is not None and _d > 0)}
        _pd = {}
        for _k, _bv in (_b.get("player") or {}).items():
            _vv = (_v.get("player") or {}).get(_k)
            if _vv is not None and _vv != _bv:
                _pd[_k] = round(_vv - _bv, 2)
        out["panel"][ws] = _pd
    return out


def _match_pick(sample, kws):
    # 样例是否命中任一关键词（部位名 / 词条族中文名 / 族 id）
    for _k in kws:
        if _k in str(sample.get("slot")):
            return True
        if _k in str(sample.get("familyName")):
            return True
        if _k in str(sample.get("family")):
            return True
    return False

def pick_samples(table, char, index=None):
    """从缺口表里挑样例（输出线 / 生存线 / 天赋升华线各若干）。"""
    idx = index if index is not None else ai.family_index()
    # 词缀要与目标技能相容（近战主输出不能选「对法术的暴击率」那种）
    _tags = set(((table.get("target") or {}).get("tags")) or [])
    lines_ = table.get("lines") or {}
    out = {"output": [], "survival": [], "passive": []}
    # ---- 装备类：输出线与生存线 ----
    for line_key, bucket in (("output", "output"), ("survival", "survival")):
        _ln = lines_.get(line_key) or {}
        for row in (_ln.get("slots") or []):
            if row.get("kind") != "equip":
                continue
            _base = str(row.get("base") or "")
            if not _base:
                continue
            for miss in (row.get("missing") or []):
                _fid = miss.get("family")
                _affix = ai.family_affix(_base, _fid, _tags)
                if not _affix:
                    continue
                out[bucket].append({
                    "line": line_key,
                    "kind": "equip",
                    "slot": row.get("slot"),
                    "base": _base,
                    "item": row.get("item"),
                    "family": _fid,
                    "familyName": miss.get("name_cn"),
                    "weight": miss.get("weight"),
                    "pob2": miss.get("pob2"),
                    "affix": _affix,
                    "currentMods": list(row.get("texts") or []),
                })
    # ---- 天赋 / 升华：从 available_unallocated 里取 ----
    for row in ((lines_.get("output") or {}).get("slots") or []):
        if row.get("kind") not in ("passive", "ascendancy"):
            continue
        _miss_ids = set(m.get("family") for m in (row.get("missing") or []))
        for _fid, _nodes in sorted((row.get("available_unallocated") or {}).items()):
            if _fid not in _miss_ids:
                continue
            _n = _nodes[0]
            out["passive"].append({
                "line": "output",
                "kind": "passive" if row.get("kind") == "passive" else "ascendancy",
                "slot": row.get("slot"),
                "family": _fid,
                "familyName": next((m.get("name_cn") for m in (row.get("missing") or [])
                                    if m.get("family") == _fid), _fid),
                "weight": next((m.get("weight") for m in (row.get("missing") or [])
                               if m.get("family") == _fid), "secondary"),
                "pob2": next((m.get("pob2") for m in (row.get("missing") or [])
                              if m.get("family") == _fid), "computable"),
                "node": _n.get("node"),
                "nodeName": _n.get("name"),
                "nodeText": _n.get("text"),
                "oil": _n.get("oil"),
            })
    return out


def run_samples(dd, table, char, picks, modes=("add", "replace"), limit=None):
    """跑闭环样例：每个样例做一次 PoB2 重算。"""
    base = baseline(dd)
    results = []
    _n = 0
    for bucket in ("output", "survival", "passive"):
        for sp in (picks.get(bucket) or []):
            if limit and _n >= limit:
                return results
            _modes = list(modes) if sp["kind"] == "equip" else [None]
            for mode in _modes:
                _n += 1
                _id = "%s_%s_%s_%s" % (bucket, sp.get("slot"), sp.get("family"), mode or "toggle")
                _id = _id.replace(" ", "_").replace(",", "_").replace(":", "_")
                if sp["kind"] == "equip":
                    _vc = _variant_equip(char, sp["slot"], sp["affix"], mode)
                else:
                    _vc = _variant_passive(char, sp["node"])
                _t0 = time.time()
                _var = measure(dd, _vc, _id)
                _rec = dict(sp)
                _rec["mode"] = mode or ("assign_node" if sp["kind"] != "equip" else mode)
                _rec["id"] = _id
                _rec["seconds"] = round(time.time() - _t0, 1)
                _rec["base"] = base
                _rec["variant"] = _var
                if _var.get("ok"):
                    _d = _delta(base, _var)
                    _rec["delta"] = _d
                    _rec["positive"] = bool((_d.get("dps") or 0) > 0
                                           or any((_d["survival"].get(ws) or {}).get("positive")
                                                  for ws in ("ws1", "ws2")))
                else:
                    _rec["error"] = _var.get("reason")
                    _rec["positive"] = False
                results.append(_rec)
                print("  [%s] %s / %s  %s  %s  ΔDPS=%s Δ生存=%s" % (
                      bucket, sp.get("slot"), sp.get("familyName"),
                      (mode or "分配节点"), ("%.1fs" % _rec["seconds"]),
                      ((_rec.get("delta") or {}).get("dps")),
                      "/".join(str(((_rec.get("delta") or {}).get("survival") or {}).get(ws, {}).get("delta"))
                               for ws in ("ws1", "ws2"))),
                      flush=True)
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("--skill", default=None, help="目标技能（默认结构层主输出）")
    ap.add_argument("--out", default=None, help="输出 JSON")
    ap.add_argument("--limit", type=int, default=0, help="最多跑多少个样例（0=不限）")
    ap.add_argument("--modes", default="add,replace", help="装备类样例的构造口径")
    ap.add_argument("--pick", default=None, help="只跑匹配这些关键词的样例（逗号分隔）")
    ap.add_argument("--max-per-bucket", type=int, default=0, help="每条线最多跑几个（0=不限）")
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    char = _load(dd / "char_data.json")
    if char is None:
        print("缺 char_data.json：%s" % (dd / "char_data.json"))
        return 1
    table = sg.build_gap_table(char, a.skill)
    if not table.get("ok"):
        print("缺口表没建起来：%s" % table.get("reason"))
        return 1
    picks = pick_samples(table, char)
    print("样例候选：输出线 %d / 生存线 %d / 天赋升华 %d"
          % (len(picks["output"]), len(picks["survival"]), len(picks["passive"])))
    _modes = tuple(x.strip() for x in a.modes.split(",") if x.strip())
    if a.pick:
        _kw = [x.strip() for x in a.pick.split(",") if x.strip()]
        for _b in picks:
            picks[_b] = [_x for _x in picks[_b] if _match_pick(_x, _kw)]
    if a.max_per_bucket:
        for _b in picks:
            picks[_b] = picks[_b][:a.max_per_bucket]
    res = run_samples(dd, table, char, picks, modes=_modes, limit=(a.limit or None))
    pos = [r for r in res if r.get("positive")]
    print("\n闭环样例 %d 条，为正 %d 条" % (len(res), len(pos)))
    for r in res:
        _d = r.get("delta") or {}
        print("  %-46s ΔDPS=%-10s Δ生存(ws1)=%-10s 正=%s%s"
              % (r.get("id"), _d.get("dps"),
                 ((_d.get("survival") or {}).get("ws1") or {}).get("delta"),
                 r.get("positive"), ("  " + str(r.get("error"))[:60]) if r.get("error") else ""))
    if a.out:
        Path(a.out).write_text(json.dumps({"base": baseline(dd), "samples": res},
                                          ensure_ascii=False, indent=1), encoding="utf-8")
        print("已写 " + a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
