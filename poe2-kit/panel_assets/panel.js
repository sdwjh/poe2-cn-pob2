/* PoE2 国服角色分析面板 —— 交互脚本（只展示，不计算）
   数字全部来自 PoB2 实测产物；这里的排序/筛选只是把已有数字重新排列。 */
var D = JSON.parse(document.getElementById("payload").textContent);
function esc(s){return String(s==null?"":s).replace(/[&<>]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;"}[c];});}
function num(v,d){ if(v==null) return "-"; var n=Number(v); if(!isFinite(n)) return "-";
  return n.toLocaleString("zh-CN",{maximumFractionDigits:(d==null?1:d)}); }
function sign(v,d){ var n=Number(v||0); return (n>0?"+":"")+num(n,d); }
function cls(v){ var n=Number(v||0); return n>0?"pos":(n<0?"neg":""); }

function gates(){
  var h = (D.gates||[]).map(function(g){
    return "<span class='g "+(g.pass?"ok":"bad")+"'>"+esc(g.gate)+" "+esc(g.name)+"</span>";
  }).join("");
  var ok = D.allPass === true;
  return "<div class='card'><h2>数据可信度</h2><div class='sub'>"
    +(ok?"九道闸门全通过 —— 下面的数字都来自 PoB2 原生实测，且与国服原始数据逐项对过"
          :"闸门未全通过 —— 请谨慎使用下面的数字")+"</div><div class='gates'>"+h+"</div></div>";
}

function card(){
  var c = D.card||{}, ch = D.character||{};
  var val = function(x){ var v=c[x]; return (v && typeof v === "object") ? v.final : v; };
  var dps0 = !(Number(val("CombinedDPS")) > 0);
  var k = [
    ["CombinedDPS", num(val("CombinedDPS")), "合并 DPS"],
    ["TotalDPS", num(val("TotalDPS")), "总 DPS"],
    ["TotalEHP", num(val("TotalEHP")), "有效生命"],
    ["Life", num(val("Life")), "生命"],
    ["EnergyShield", num(val("EnergyShield")), "护盾"],
    ["Armour", num(val("Armour")), "护甲"],
    ["Mana", num(val("Mana")), "魔力"],
  ].map(function(x){ return "<div class='kpi'><b>"+x[1]+"</b><span>"+x[2]+"</span></div>"; }).join("");
  var pools = Object.keys(D.pools||{}).map(function(key){
    return "<div style='margin-top:8px'><b style='font-size:13px'>承伤池（"+esc(key)+"）</b>"+
      "<div class='bd'>"+(D.pools[key]||[]).map(function(l){return esc(l);}).join("<br>")+"</div></div>";
  }).join("");
  var warn = dps0 ? "<div class='note' style='color:var(--warn);border:1px solid #6b4a12;background:#241a08;padding:8px 10px;border-radius:8px'>★ PoB2 未建模该角色的主输出机制（主输出组 DPS = 0）→ <b>下面的「提升方向」单位收益不适用</b>（任何投入都不改变 0）。这不是数据缺失，是 PoB2 侧的机制边界。</div>" : "";
  return "<div class='card'><h2>"+esc(ch.name||"角色")+" · "+esc(ch.class||"")+" · 等级 "+esc(ch.level||"?")+"</h2>"+warn+
    "<div class='row'>"+k+"</div>"+pools+
    "<div class='note'>生成时间 "+esc(D.generatedAt)+" ｜ 口径：PoB2 原生实测（双武器组为合并口径，绝对值不可与游戏内直接比较）</div></div>";
}

function mech(){
  if(!(D.mechanics||[]).length) return "";
  var h = D.mechanics.map(function(m){
    return "<div class='m'><b>"+esc(m.name)+"</b>"+
      (m.evidence||[]).map(function(e){ return "<small>"+esc(e.s)+" → "+esc(e.d)+"</small>"; }).join("")+"</div>";
  }).join("");
  return "<div class='card'><h2>机制（数据里确实存在的特征）</h2><div class='mech'>"+h+"</div></div>";
}

function live(){
  if(!(D.live||[]).length) return "";
  var rows = D.live.map(function(a){
    var aff = (a.affixes||[]).filter(Boolean);
    return "<tr><td>"+esc(a.group)+"</td><td><b>"+esc(a.dim)+"</b><div class='note'>"+esc(a.note||"")+"</div></td>"+
      "<td class='num "+cls(a.dps)+"' data-v='"+(a.dps||0)+"'>"+sign(a.dps,1)+"</td>"+
      "<td class='num "+cls(a.ehp)+"' data-v='"+(a.ehp||0)+"'>"+sign(a.ehp,1)+"</td>"+
      "<td>"+esc(a.unitLabel||"")+"</td><td>"+esc(a.source||"")+"</td>"+
      "<td>"+(aff.length?esc(aff.join(" / ")):"<span style='color:var(--dim)'>—</span>")+"</td></tr>";
  }).join("");
  return "<div class='card'><h2>提升方向（每项都有实测依据）</h2>"+
    "<div class='row' style='margin-bottom:8px'><input type='search' id='q' placeholder='搜维度/来源/词缀'>"+
    "<span class='note'>点表头排序 ｜ 数字 = 每 1 单位的实测收益</span></div>"+
    "<table id='tLive'><thead><tr><th>分组</th><th>维度</th><th class='num'>ΔDPS/单位</th><th class='num'>ΔEHP/单位</th><th>单位</th><th>来源</th><th>可用词缀</th></tr></thead>"+
    "<tbody>"+rows+"</tbody></table></div>";
}

function swaps(){
  if(!(D.swaps||[]).length) return "";
  var slots = {};
  (D.swaps||[]).forEach(function(r){ if(r.slot) slots[r.slot]=1; });
  var keys = Object.keys(slots);
  var chips = "<div class='chips'><span class='chip on' data-s=''>全部</span>"+
    keys.map(function(s){ return "<span class='chip' data-s='"+esc(s)+"'>"+esc(s)+"</span>"; }).join("")+"</div>";
  var rows = D.swaps.map(function(r){
    var gd = (r.gd||[]).map(function(g){ return esc(g.dim); }).join(" / ");
    return "<tr data-slot='"+esc(r.slot)+"'><td>"+esc(r.cn)+"<div class='note'>"+esc(r.en||"")+"</div></td>"+
      "<td>"+esc(r.slot)+"</td><td>"+esc(r.replacing||"—")+"</td>"+
      "<td class='num "+cls(r.dps)+"' data-v='"+(r.dps||0)+"'>"+sign(r.dps,0)+"</td>"+
      "<td class='num "+cls(r.cdps)+"' data-v='"+(r.cdps||0)+"'>"+sign(r.cdps,0)+"</td>"+
      "<td class='num "+cls(r.ehp)+"' data-v='"+(r.ehp||0)+"'>"+sign(r.ehp,0)+"</td>"+
      "<td>"+(gd||"—")+"</td></tr>";
  }).join("");
  var m = D.swapMeta||{};
  return "<div class='card'><h2>换装建议（逐件实测）</h2>"+
    "<div class='note'>候选 "+num(m.candidateCount)+" 件 ｜ 槽位 "+num(m.slotCount)+" 个 ｜ 实测 "+num(m.measured)+" 次"+
    (m.elapsedMs?"（"+num(m.elapsedMs,0)+" ms）":"")+" ｜ 表内 "+num((D.swaps||[]).length)+" 条</div>"+chips+
    "<table id='tSwap'><thead><tr><th>候选</th><th>槽位</th><th>换掉</th><th class='num'>Δ主DPS</th>"+
    "<th class='num'>Δ合并DPS</th><th class='num'>ΔEHP</th><th>关联维度</th></tr></thead>"+
    "<tbody>"+rows+"</tbody></table></div>";
}

function inert(){
  var c = (D.capped||[]).map(function(a){
    var cur = a.current||{};
    return "<li><b>"+esc(a.dim)+"</b>（"+esc(a.group||"")+"）· 当前 "+num(cur.current)+" / 上限 "+num(cur.cap)+" · "+esc(a.reason||"")+"</li>";
  }).join("");
  var n = (D.inert||[]).map(function(a){
    return "<li><b>"+esc(a.dim)+"</b>（"+esc(a.group||"")+"）· "+esc(a.reason||"")+
      ((a.affixes||[]).length?"<div class='note'>"+esc(a.affixes.join(" / "))+"</div>":"")+"</li>";
  }).join("");
  var h = "";
  if(c) h += "<details><summary>已满（再投入没有收益）· "+num((D.capped||[]).length)+" 项</summary><ul>"+c+"</ul></details>";
  if(n) h += "<details><summary>对当前构筑无效（不要投入）· "+num((D.inert||[]).length)+" 项</summary><ul>"+n+"</ul></details>";
  return h ? "<div class='card'><h2>不用管的</h2>"+h+"</div>" : "";
}

function bounds(){
  var g = D.gaps||{};
  var h = "";
  var gk = Object.keys(g);
  if(gk.length){
    h += "<details><summary>抗性缺口（与梯度表互相印证）· "+num(gk.length)+" 项</summary>"+
      "<table class='mdt'><thead><tr><th>抗性</th><th>当前</th><th>上限</th><th>缺口</th><th>已满</th></tr></thead><tbody>"+
      gk.map(function(k){ var r=g[k]||{}; var gp=(r.cap||0)-(r.current||0);
        return "<tr><td>"+esc(k)+"</td><td class='num'>"+num(r.current)+"</td><td class='num'>"+num(r.cap)+"</td>"+
          "<td class='num'>"+num(gp)+"</td><td>"+(r.full?"是":"否")+"</td></tr>"; }).join("")+
      "</tbody></table></details>";
  }
  var m = D.swapMeta||{};
  if((m.badSlots||[]).length){
    h += "<details><summary>换装自检：异常槽位（已自动排除）· "+num(m.badSlots.length)+" 个</summary><ul>"+
      m.badSlots.map(function(s){ return "<li>"+esc(s)+"</li>"; }).join("")+"</ul></details>";
  }
  return h ? "<div class='card'><h2>边界与口径提示</h2>"+h+"</div>" : "";
}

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
    (D.analysis ? "<div class='card'><h2>分析（表达层）</h2>"+D.analysis+"</div>" : "") +
    "<div class='card'><h2>下一步</h2><ul>"+
    "<li>想把 build 拿去玩：把角色目录里的 <code>"+esc(D.buildFile||"*.build")+"</code> 贴进 Path of Building 2（PoB2 原生格式，零中文）。</li>"+
    "<li>要改装备/技能：看上面的「换装建议」（逐件实测）与「提升方向」（每项都有实测依据）。</li>"+
    "<li>本面板只做展示：<b>所有数字都来自 PoB2 原生实测</b>，面板不参与任何计算。</li>"+
    "</ul><div class='note'>由 poe2-cn-pob2 生成 · "+esc(D.generatedAt)+"</div></div>";
  wireSort("tLive"); wireSort("tSwap"); wireChips(); wireSearch();
}
document.addEventListener("DOMContentLoaded", render);
