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

CSS = """
:root{--bg:#0f1115;--card:#171a21;--line:#252a34;--fg:#e6e9ef;--dim:#98a2b3;
--ok:#2fbf71;--warn:#f5a524;--bad:#f4506b;--acc:#4a9eff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
font-family:-apple-system,"Segoe UI","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}
.wrap{max-width:1180px;margin:0 auto;padding:22px 18px 70px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:0 0 12px}
h3{font-size:14px;margin:0 0 8px;color:var(--dim);font-weight:600}
.sub{color:var(--dim);font-size:13px;margin-bottom:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-bottom:16px}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.kpi{flex:1 1 150px;background:#12151b;border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.kpi b{display:block;font-size:20px;letter-spacing:.2px}
.kpi span{color:var(--dim);font-size:12px}
.gates{display:flex;gap:6px;flex-wrap:wrap;margin-top:10px}
.g{font-size:11px;padding:3px 8px;border-radius:999px;border:1px solid var(--line);color:var(--dim)}
.g.ok{color:var(--ok);border-color:#1d5c3c;background:#10231a}
.g.bad{color:var(--bad);border-color:#6b2436;background:#2a1218}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:7px 9px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--dim);font-weight:600;cursor:pointer;user-select:none;white-space:nowrap}
th:hover{color:var(--fg)}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
tbody tr:hover{background:#141821}
.pos{color:var(--ok)}.neg{color:var(--bad)}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}
.chip{font-size:12px;padding:4px 10px;border-radius:999px;border:1px solid var(--line);
background:#141821;color:var(--dim);cursor:pointer}
.chip.on{color:#0f1115;background:var(--acc);border-color:var(--acc);font-weight:600}
input[type=search]{background:#12151b;border:1px solid var(--line);border-radius:8px;
color:var(--fg);padding:7px 10px;font-size:13px;width:240px}
.mech{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:10px}
.m{background:#12151b;border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.m b{display:block;margin-bottom:4px}
.m small{color:var(--dim);display:block;font-size:11.5px}
details{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:#12151b;margin-bottom:10px}
summary{cursor:pointer;color:var(--dim);font-size:13px}
.mdt{margin:6px 0 12px;font-size:12.5px}
blockquote{margin:8px 0;padding:6px 12px;border-left:3px solid var(--line);color:var(--dim);font-size:13px}
code{background:#0d1015;padding:1px 5px;border-radius:4px;font-size:12px}
hr{border:0;border-top:1px solid var(--line);margin:14px 0}
a{color:var(--acc)}
.note{font-size:12px;color:var(--dim);margin-top:8px}
.bd{margin:4px 0 0;padding-left:18px;font-size:12.5px;color:var(--dim)}
"""
JS = """
var D = JSON.parse(document.getElementById("payload").textContent);
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){
  return {"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[c];});}
function num(v,d){ if(v==null) return "—"; var n=Number(v); if(!isFinite(n)) return "—";
  return n.toLocaleString("zh-CN",{maximumFractionDigits:(d==null?1:d)}); }
function sign(v,d){ var n=Number(v||0);
  return (n>0?"+":"")+num(n,d); }
function cls(v){ var n=Number(v||0); return n>0?"pos":(n<0?"neg":""); }

/* ---- 闸门 ---- */
function gates(){
  var h = D.gates.map(function(g){
    return "<span class=\"g "+(g.pass?"ok":"bad")+"\">"+esc(g.gate)+" "+esc(g.name)+"</span>";
  }).join("");
  var ok = D.allPass === true;
  return "<div class=\"card\"><h2>数据可信度</h2>"+
    "<div class=\"sub\">"+ (ok?"九道闸门全通过 —— 下面的数字都来自 PoB2 原生实测，且与国服原始数据逐项对过":"闸门未全通过 —— 请谨慎使用下面的数字") +"</div>"+
    "<div class=\"gates\">"+h+"</div></div>";
}

/* ---- 角色卡 ---- */
function card(){
  var c = D.card||{}, ch = D.character||{};
    ["CombinedDPS", num(c.CombinedDPS), "合并 DPS"],
    ["CombinedDPS", num(c.CombinedDPS), "合并 DPS"],
    ["TotalDPS", num(c.TotalDPS), "总 DPS"],
    ["TotalEHP", num(c.TotalEHP), "有效生命"],
    ["Life", num(c.Life), "生命"],
    ["EnergyShield", num(c.EnergyShield), "护盾"],
    ["Evasion", num(c.Evasion), "闪避"],
    ["Armour", num(c.Armour), "护甲"],
  ].map(function(x){ return "<div class=\"kpi\"><b>"+x[1]+"</b><span>"+x[2]+"</span></div>"; }).join("");
  var pools = Object.keys(D.pools||{}).map(function(key){
    return "<div style=\"margin-top:8px\"><b style=\"font-size:13px\">承伤池（"+esc(key)+"）</b>"+
      "<div class=\"bd\">"+(D.pools[key]||[]).map(function(l){return esc(l);}).join("<br>")+"</div></div>";
  }).join("");
  var warn = dps0 ? "<div class=\"note\" style=\"color:var(--warn);border:1px solid #6b4a12;background:#241a08;padding:8px 10px;border-radius:8px\">
    ★ PoB2 未建模该角色的主输出机制（主输出组 DPS = 0）-> <b>下面的「提升方向」单位收益不适用</b>（任何投入都不改变 0）。
    这不是数据缺失，是 PoB2 侧的机制边界。</div>" : "";
  return "<div class=\"card\"><h2>"+esc(ch.name||"角色")+" · "+esc(ch.class||"")+" · 等级 "+esc(ch.level||"?")+"</h2>"+
    warn+
    "<div class=\"row\">"+k+"</div>"+pools+
    "<div class=\"note\">生成时间 "+esc(D.generatedAt)+" ｜ 口径：PoB2 原生实测（双武器组为合并口径，绝对值不可与游戏内直接比较）</div></div>";
}

/* ---- 机制 ---- */
function mech(){
  if(!(D.mechanics||[]).length) return "";
  var h = D.mechanics.map(function(m){
    return "<div class=\"m\"><b>"+esc(m.name)+"</b>"+
      (m.evidence||[]).map(function(e){ return "<small>"+esc(e.s)+" → "+esc(e.d)+"</small>"; }).join("")+"</div>";
  }).join("");
  return "<div class=\"card\"><h2>机制（数据里确实存在的特征）</h2><div class=\"mech\">"+h+"</div></div>";
}

/* ---- 提升方向（可排序 + 搜索）---- */
function live(){
  if(!(D.live||[]).length) return "";
  var rows = D.live.map(function(a){
    var aff = (a.affixes||[]).filter(Boolean);
    return "<tr><td>"+esc(a.group)+"</td>"+
      "<td><b>"+esc(a.dim)+"</b><div class=\"note\">"+esc(a.note||"")+"</div></td>"+
      "<td class=\"num "+cls(a.dps)+"\">"+sign(a.dps,1)+"</td>"+
      "<td class=\"num "+cls(a.ehp)+"\">"+sign(a.ehp,1)+"</td>"+
      "<td>"+esc(a.unitLabel||"")+"</td>"+
      "<td>"+esc(a.source||"")+"</td>"+
      "<td>"+(aff.length?esc(aff.join(" / ")):"<span style=\"color:var(--dim)\">—</span>")+"</td></tr>";
  }).join("");
  return "<div class=\"card\"><h2>提升方向（每项都有实测依据）</h2>"+
    "<div class=\"row\" style=\"margin-bottom:8px\"><input type=\"search\" id=\"q\" placeholder=\"搜维度/来源/词缀\">"
    "<span class=\"note\">点表头排序 ｜ 数字 = 每 1 单位的实测收益</span></div>"+
    "<table id=\"tLive\"><thead><tr><th>分组</th><th>维度</th><th class=\"num\">ΔDPS/单位</th><th class=\"num\">ΔEHP/单位</th><th>单位</th><th>来源</th><th>可用词缀</th></tr></thead>"+
    "<tbody>"+rows+"</tbody></table></div>";
}

/* ---- 换装建议（槽位筛选）---- */
function swaps(){
  if(!(D.swaps||[]).length) return "";
  var slots = {};
  (D.swaps||[]).forEach(function(r){ if(r.slot) slots[r.slot]=1; });
  var keys = Object.keys(slots);
  var chips = "<div class=\"chips\"><span class=\"chip on\" data-s=\"\">全部</span>"+
    keys.map(function(s){ return "<span class=\"chip\" data-s=\""+esc(s)+"\">"+esc(s)+"</span>"; }).join("")+"</div>";
  var rows = D.swaps.map(function(r){
    var gd = (r.gd||[]).map(function(g){ return esc(g.dim); }).join(" / ");
    return "<tr data-slot=\""+esc(r.slot)+"\"><td>"+esc(r.cn)+"<div class=\"note\">"+esc(r.en||"")+"</div></td>"+
      "<td>"+esc(r.slot)+"</td><td>"+esc(r.replacing||"—")+"</td>"+
      "<td class=\"num "+cls(r.dps)+"\">"+sign(r.dps,0)+"</td>"+
      "<td class=\"num "+cls(r.cdps)+"\">"+sign(r.cdps,0)+"</td>"+
      "<td class=\"num "+cls(r.ehp)+"\">"+sign(r.ehp,0)+"</td>"+
      "<td>"+(gd||"—")+"</td></tr>";
  }).join("");
  var m = D.swapMeta||{};
  return "<div class=\"card\"><h2>换装建议（逐件实测）</h2>"+
    "<div class=\"note\">候选 "+num(m.candidateCount)+" 件 ｜ 槽位 "+num(m.slotCount)+" 个 ｜ 实测 "+num(m.measured)+" 次"
    (m.elapsedMs?"（"+num(m.elapsedMs,0)+" ms）":"")+" ｜ 表内 "+num((D.swaps||[]).length)+" 条</div>"+chips+
    "<table id=\"tSwap\"><thead><tr><th>候选</th><th>槽位</th><th>换掉</th><th class=\"num\">Δ主DPS</th>"+
    "<th class=\"num\">Δ合并DPS</th><th class=\"num\">ΔEHP</th><th>关联维度</th></tr></thead>"+
    "<tbody>"+rows+"</tbody></table></div>";
}
/* ---- 已满 / 无效 ---- */
function inert(){
  var c = (D.capped||[]).map(function(a){
    var cur = a.current||{};
    return "<li><b>"+esc(a.dim)+"</b>（"+esc(a.group||"")+"）· 当前 "+num(cur.current)+" / 上限 "+num(cur.cap)+" · "+esc(a.reason||"")+"</li>";
  }).join("");
  var n = (D.inert||[]).map(function(a){
    return "<li><b>"+esc(a.dim)+"</b>（"+esc(a.group||"")+"）· "+esc(a.reason||"")+
      ((a.affixes||[]).length?"<div class=\"note\">"+esc(a.affixes.join(" / "))+"</div>":"")+"</li>";
  }).join("");
  var h = "";
  if(c) h += "<details><summary>已满（再投入没有收益）· "+num((D.capped||[]).length)+" 项</summary><ul>"+c+"</ul></details>";
  if(n) h += "<details><summary>对当前构筑无效（不要投入）· "+num((D.inert||[]).length)+" 项</summary><ul>"+n+"</ul></details>";
  return h ? "<div class=\"card\"><h2>不用管的</h2>"+h+"</div>" : "";
}

/* ---- 边界 ---- */
function bounds(){
  var g = D.gaps||{};
  var h = "";
  var gk = Object.keys(g);
    h += "<details><summary>抗性缺口（与梯度表互相印证）· "+num(gk.length)+" 项</summary><table class=\"mdt\"><thead><tr><th>抗性</th><th>当前</th><th>上限</th><th>缺口</th><th>已满</th></tr></thead><tbody>"+
      g.map(function(x){ var t = typeof x === "string" ? x : JSON.stringify(x); return "<li>"+esc(t)+"</li>"; }).join("")+"</ul></details>";
  }
  var m = D.swapMeta||{};
  if((m.badSlots||[]).length){
    h += "<details><summary>换装自检：异常槽位（已自动排除）· "+num(m.badSlots.length)+" 个</summary><ul>"+
      m.badSlots.map(function(s){ return "<li>"+esc(s)+"</li>"; }).join("")+"</ul></details>";
  }
  return h ? "<div class=\"card\"><h2>边界与口径提示</h2>"+h+"</div>" : "";
}

/* ---- 排序 / 筛选 ---- */
function sortBy(table, idx){
  var tb = table.tBodies[0], rows = Array.prototype.slice.call(tb.rows);
  var asc = table.getAttribute("data-asc-"+idx) !== "1";
  rows.sort(function(a,b){
    var x = a.cells[idx].getAttribute("data-v");
    var y = b.cells[idx].getAttribute("data-v");
    if(x==null||y==null){ return a.cells[idx].textContent.localeCompare(b.cells[idx].textContent,"zh"); }
    var nx=Number(x), ny=Number(y);
    if(isFinite(nx)&&isFinite(ny)) return asc? nx-ny : ny-nx;
    return asc? String(x).localeCompare(String(y),"zh") : String(y).localeCompare(String(x),"zh");
  });
  rows.forEach(function(r){ tb.appendChild(r); });
  table.setAttribute("data-asc-"+idx, asc?"1":"0");
}
function wireSort(id){
  var t = document.getElementById(id); if(!t) return;
  Array.prototype.forEach.call(t.querySelectorAll("th"), function(th, i){
    th.onclick = function(){ sortBy(t, i); };
  });
}
function wireChips(){
  Array.prototype.forEach.call(document.querySelectorAll(".chip"), function(c){
    c.onclick = function(){
      Array.prototype.forEach.call(document.querySelectorAll(".chip"), function(x){ x.classList.remove("on"); });
      c.classList.add("on");
      var s = c.getAttribute("data-s");
      Array.prototype.forEach.call(document.querySelectorAll("#tSwap tbody tr"), function(r){
        r.style.display = (!s || r.getAttribute("data-slot")===s) ? "" : "none";
      });
    };
  });
}
function wireSearch(){
  var q = document.getElementById("q"); if(!q) return;
  q.oninput = function(){
    var t = q.value.toLowerCase();
    Array.prototype.forEach.call(document.querySelectorAll("#tLive tbody tr"), function(r){
      r.style.display = r.textContent.toLowerCase().indexOf(t)>=0 ? "" : "none";
    });
  };
}

function render(){
  var root = document.getElementById("app");
  root.innerHTML = gates() + card() + mech() + live() + swaps() + inert() + bounds() +
    (D.analysis ? "<div class=\"card\"><h2>分析（表达层）</h2>"+D.analysis+"</div>" : "") +
    "<div class=\"card\"><h2>下一步</h2><ul>"+
    "<li>想把 build 拿去玩：把角色目录里的 <code>"+esc(D.buildFile||"*.build")+"</code> 贴进 Path of Building 2（PoB2 原生格式，零中文）。</li>"+
    "<li>要改装备/技能：看上面的「换装建议」（逐件实测）与「提升方向」（每项都有实测依据）。</li>"+
    "<li>本面板只做展示：<b>所有数字都来自 PoB2 原生实测</b>，面板不参与任何计算。</li>"+
    "</ul><div class=\"note\">由 poe2-cn-pob2 生成 · "+esc(D.generatedAt)+"</div></div>";
  wireSort("tLive"); wireSort("tSwap"); wireChips(); wireSearch();
}
document.addEventListener("DOMContentLoaded", render);
"""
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
    a = ap.parse_args()
    dd = a.data_dir or (HERE / "data" / "roles" / "poe2-cn-wegame")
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
