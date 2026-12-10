#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成【角色分析面板】：单文件 HTML，双击即用、可分享。

★ 定位（M0 只读版）：
   - **只读**：读角色产物目录里的既有 JSON/MD，不重算、不触发任何计算
   - **不产生任何数值**：面板里的每个数字都来自 PoB2 实测产物；
     排序/筛选只是把已有数字重新排列
   - **闸门状态可见**：九道闸门（G1~G9）全绿才显示「已通过」

★ 用法：
    python poe2-kit/build_panel.py --data-dir <角色产物目录> --out panel.html
"""
import argparse
import html
import json
import os
import re
import sys
import time
from pathlib import Path
import role_dirs  # noqa: E402  (角色目录动态发现)

HERE = Path(__file__).resolve().parent


def _load(d, name, default=None):
    p = Path(d) / name
    if not p.is_file():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def _read(d, name):
    p = Path(d) / name
    if not p.is_file():
        return ""
    try:
        return p.read_text(encoding="utf-8")
    except Exception:
        return ""


def _f(v, nd=0):
    try:
        return ("%." + str(nd) + "f") % float(v)
    except Exception:
        return str(v)


def _md_cell(t):
    t = html.escape(t or "")
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    return t

def md_to_html(md):
    """极简 markdown -> HTML（标题/表格/列表/粗体/引用/分隔线）。"""
    if not md:
        return ""
    out = []
    lines = md.splitlines()
    i = 0
    in_ul = False
    while i < len(lines):
        l = lines[i]
        if l.startswith("|"):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
            cells = [c for c in cells if not all(re.match(r"^:?-{2,}:?$", x or "-") for x in c)]
            if cells:
                out.append("<table class=\"mdt\">")
                if len(cells) > 1:
                    out.append("<thead><tr>" + "".join("<th>" + html.escape(c) + "</th>" for c in cells[0]) + "</tr></thead>")
                    body = cells[1:]
                else:
                    body = cells
                out.append("<tbody>")
                for r in body:
                    out.append("<tr>" + "".join("<td>" + _md_cell(c) + "</td>" for c in r) + "</tr>")
                out.append("</tbody></table>")
            continue
        if re.match(r"^#{1,6}\s+", l):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            lv = min(len(l) - len(l.lstrip("#")), 6)
            tx = html.escape(l.strip("#").strip())
            out.append("<h%d>%s</h%d>" % (lv, tx, lv))
        elif l.startswith("> "):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            out.append("<blockquote>%s</blockquote>" % _md_cell(l[2:]))
        elif l.strip() == "---":
            out.append("<hr>")
        elif re.match(r"^[-*]\s+", l):
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append("<li>%s</li>" % _md_cell(re.sub(r"^[-*]\s+", "", l)))
        else:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if l.strip():
                out.append("<p>%s</p>" % _md_cell(l))
        i += 1
    if in_ul:
        out.append("</ul>")
    return "\n".join(out)

def build_payload(d, top_n=80):
    """把角色产物压成面板要用的数据（**只搬运，不计算**）。"""
    d = Path(d)
    fc = _load(d, "fact_card.json", {}) or {}
    adv = _load(d, "advice.json", {}) or {}
    sw = _load(d, "swap_advice.json", {}) or {}
    mech = _load(d, "mechanics.json", {}) or {}
    gates = _load(d, "verify_all.json", {}) or {}
    cd = _load(d, "char_data.json", {}) or {}
    grad = fc.get("gradient") or {}
    dims = {x.get("id"): x for x in (grad.get("dims") or [])}
    gres = {r.get("id"): r for r in (grad.get("results") or [])}

    live = []
    for a in (adv.get("live") or []):
        g = gres.get(a.get("dim")) or {}
        d0 = dims.get(a.get("dim")) or {}
        live.append({
            "dim": a.get("dim"), "group": a.get("group"), "note": a.get("note"),
            "unitLabel": a.get("unitLabel"), "source": a.get("source"),
            "dps": a.get("dpsPerUnit"), "ehp": a.get("ehpPerUnit"),
            "affixes": [x.get("cn") or x.get("en") for x in (a.get("affixes") or [])][:4],
            "reason": a.get("reason"), "current": a.get("current") or {},
            "stat": g.get("stat"), "tag": g.get("tag"), "note2": d0.get("note"),
        })
    capped = [{"dim": a.get("dim"), "group": a.get("group"), "note": a.get("note"),
               "current": a.get("current") or {}, "reason": a.get("reason"),
               "unitLabel": a.get("unitLabel"), "source": a.get("source")}
              for a in (adv.get("capped") or [])]
    inert = [{"dim": a.get("dim"), "group": a.get("group"), "note": a.get("note"),
              "reason": a.get("reason"), "source": a.get("source"),
              "affixes": [x.get("cn") or x.get("en") for x in (a.get("affixes") or [])][:3]}
             for a in (adv.get("inert") or [])]

    rows = list(sw.get("rows") or [])
    rows.sort(key=lambda r: -(r.get("TotalDPSDelta") or 0))
    keep = list(rows[:top_n])
    seen_slot = set()
    for r in rows:
        s = r.get("slot")
        if s and s not in seen_slot:
            seen_slot.add(s)
            if r not in keep:
                keep.append(r)
    swaps = []
    for r in keep:
        gd = []
        for g in (r.get("gradeDims") or [])[:2]:
            gd.append({"dim": g.get("dim"), "dps": g.get("dpsPerUnit"), "ehp": g.get("ehpPerUnit")})
        swaps.append({
            "cn": r.get("cn"), "en": r.get("en"), "slot": r.get("slot"),
            "replacing": r.get("replacing"), "base": r.get("base"),
            "dps": r.get("TotalDPSDelta"), "cdps": r.get("CombinedDPSDelta"),
            "ehp": r.get("TotalEHPDelta"), "gd": gd, "mods": r.get("explicitMods"),
        })

    zones = (fc.get("zones") or {}).get("core") or {}
    po = _load(d, "pob2_output.json", {}) or {}
    bd = po.get("breakdown") or {}
    # ★ KPI 的 DPS/EHP 用 gradient.base（合并口径）；zones.core 的 final 是单武器组口径
    gb = grad.get("base") or {}
    card = {}
    for k in ("CombinedDPS", "TotalDPS", "TotalEHP"):
        if k in gb:
            card[k] = gb[k]
    for k in ("Life", "Mana"):
        v = zones.get(k)
        if isinstance(v, dict) and v.get("final") is not None:
            card[k] = {"final": v.get("final"), "lines": v.get("lines") or []}
    # ★ 护盾/结界：用 PoB2 已经算好的池子行（**不自己求和**，多槽位求和属于计算）
    _pool_lines = []
    for _k in ("PhysicalTotalPool",):
        _v = bd.get(_k)
        if isinstance(_v, list):
            _pool_lines = _v
            break
    if not _pool_lines:
        for _k, _v in bd.items():
            if _k.endswith("TotalPool") and isinstance(_v, list):
                _pool_lines = _v
                break
    for _l in _pool_lines:
        if ":" not in _l:
            continue
        _kk, _vv = _l.split(":", 1)
        _kk = _kk.strip()
        _vv = _vv.strip()
        try:
            _num = float(_vv.split()[0])
        except Exception:
            continue
        if _kk == "Non-bypassed Energy Shield":
            card["EnergyShield"] = {"final": _num, "lines": [_l]}
        elif _kk == "Runic Ward":
            card["Ward"] = {"final": _num, "lines": [_l]}
    # 护甲：只有单一来源槽位时可直接取（多槽位不展示，避免求和）
    _arm = zones.get("Armour")
    if isinstance(_arm, dict) and len(_arm.get("slots") or []) == 1:
        card["Armour"] = {"final": _arm["slots"][0].get("total"), "lines": []}
    # 承伤池：PoB2 breakdown 里的 *TotalPool（Life/MoM/ES/Ward/Total Pool）
    pools = {}
    for k, v in bd.items():
        if k.endswith("TotalPool") and isinstance(v, list):
            pools[k.replace("TotalPool", "")] = v

    return {
        "generatedAt": time.strftime("%Y-%m-%d %H:%M"),
        "character": cd.get("character") or {},
        "gates": [{"gate": g.get("gate"), "name": g.get("name"), "pass": g.get("pass")}
                  for g in (gates.get("gates") or [])],
        "allPass": gates.get("allPass"),
        "card": card,
        "pools": pools,
        "mechanics": [{"id": m.get("id"), "name": m.get("name"),
                       "evidence": [{"s": e.get("source"), "d": e.get("detail")}
                                    for e in (m.get("evidence") or [])]}
                      for m in (mech.get("mechanics") or [])],
        "live": live, "capped": capped, "inert": inert,
        "swaps": swaps,
        "swapMeta": {"candidateCount": sw.get("candidateCount"), "slotCount": sw.get("slotCount"),
                     "measured": sw.get("measured"), "elapsedMs": sw.get("elapsedMs"),
                     "badSlots": sw.get("badSlots"), "total": len(rows)},
        "analysis": md_to_html(_read(d, "analysis.md")),
        "buildFile": next((f.name for f in sorted(d.glob("*.build"))), None),
        "gaps": (fc.get("gaps") or {}).get("resists") or {},
    }

ASSETS = HERE / "panel_assets"


def _asset(name, default=""):
    """读 panel_assets/<name>（JS/CSS 独立成文件 -> 可以直接用 node --check 校验）。"""
    f = ASSETS / name
    if not f.is_file():
        return default
    try:
        return f.read_text(encoding="utf-8")
    except Exception:
        return default


CSS = _asset("panel.css")
JS = _asset("panel.js")
JS = _asset("panel.js")
HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PoE2 国服角色分析</title>
<style>__CSS__</style></head><body><div class="wrap">
<h1>PoE2 国服角色分析</h1>
<div class="sub">数据来源：Path of Building 2 原生实测 ｜ 与国服 GGG 数据逐项对照 ｜ 本页只展示，不计算</div>
<div id="app"></div>
</div>
<script type="application/json" id="payload">__PAYLOAD__</script>
<script>__JS__</script>
</body></html>"""


def render(payload):
    """把 payload 渲染成单文件 HTML。"""
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    # ★ 不能出现 "</script>"，否则会提前闭合脚本标签
    blob = blob.replace("</", "<\\/")
    return (HTML.replace("__CSS__", CSS).replace("__PAYLOAD__", blob)
            .replace("__JS__", JS))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("--out", default="panel.html", help="输出 HTML 路径")
    ap.add_argument("--top", type=int, default=80, help="换装建议最多带多少条")
    ap.add_argument("--open", action="store_true", help="生成后用默认浏览器打开")
    ap.add_argument("--all", action="store_true", help="给所有角色各生成一个面板（输出到 data/panels/）")
    ap.add_argument("--outdir", default=None, help="--all 时的输出目录")
    a = ap.parse_args()
    if a.all:
        outdir = Path(a.outdir) if a.outdir else (HERE / "data" / "panels")
        outdir.mkdir(parents=True, exist_ok=True)
        roles = HERE / "data" / "roles"
        made = []
        if roles.is_dir():
            for rd in sorted(roles.iterdir()):
                if not rd.is_dir() or not (rd / "fact_card.json").is_file():
                    continue
                payload = build_payload(rd, a.top)
                fp = outdir / ("%s.html" % rd.name)
                fp.write_text(render(payload), encoding="utf-8")
                made.append((rd.name, fp, payload))
                print("面板已写: %s（%.0f KB）%s" % (fp, fp.stat().st_size / 1024,
                      "  闸门全绿" if payload.get("allPass") else "  ★闸门未全绿"))
        if made:
            idx = ["<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">",
                   "<title>PoE2 国服角色分析</title><style>",
                   "body{background:#0f1115;color:#e6e9ef;font-family:system-ui,Microsoft YaHei,sans-serif;padding:30px}",
                   "a{color:#4a9eff;text-decoration:none;font-size:17px;display:block;margin:12px 0}",
                   "p{color:#98a2b3;font-size:13px}",
                   "</style></head><body><h1>PoE2 国服角色分析</h1>",
                   "<p>每个面板都是单文件 HTML，双击即用，可直接分享。</p>"]
            for name, fp, payload in made:
                ch = payload.get("character") or {}
                idx.append("<a href=\"%s.html\">%s · %s · 等级 %s</a>" % (
                           name, html.escape(ch.get("name") or name),
                           html.escape(ch.get("class") or ""), html.escape(str(ch.get("level") or "?"))))
            idx.append("</body></html>")
            (outdir / "index.html").write_text("\n".join(idx), encoding="utf-8")
            print("索引页: %s" % (outdir / "index.html"))
        return 0
    # 角色产物目录：显式 --data-dir 优先，否则动态发现；★ 不兜底到写死的角色名。
    dd = a.data_dir
    if not dd:
        _prod = role_dirs.first_product()
        if _prod is None:
            print("无角色产物目录（data/roles/ 下没有可用角色，★ 先跑一次管线或用 --data-dir 指定）")
            return 1
        dd = _prod
    if not Path(dd).is_dir():
        print("找不到角色产物目录: %s" % dd)
        return 1
    payload = build_payload(dd, a.top)
    out = Path(a.out)
    out.write_text(render(payload), encoding="utf-8")
    print("面板已写: %s（%.0f KB）" % (out, out.stat().st_size / 1024))
    print("  角色: %s %s" % (payload["character"].get("name"), payload["character"].get("class")))
    print("  闸门: %s" % ("全绿" if payload.get("allPass") else "未全绿"))
    print("  含: 角色卡 / 机制 %d / 提升方向 %d / 换装 %d / 已满无效 %d" % (
        len(payload.get("mechanics") or []), len(payload.get("live") or []),
        len(payload.get("swaps") or []), len(payload.get("capped") or []) + len(payload.get("inert") or [])))
    if a.open:
        try:
            os.startfile(str(out.resolve()))  # noqa
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
