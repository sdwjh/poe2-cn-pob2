#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""端到端验收脚本：char_data.json（或已有产物目录 / WeGame 标识）-> bd_report.md

用法:
  python run_e2e.py --char <char_data.json> [--out <bd_report.md>]
  python run_e2e.py --data-dir <已有产物目录> [--scan-dir <扫描产物目录>] [--out ...]
  python run_e2e.py --share <share_code>            # 走转换器（WeGame 网络）

规则：
- 闸门红或 strict 失败 -> 打印原因、退出码 2、不产出报告。
- 扫描产物（records_full.jsonl / pareto.json）缺失 -> 报告里标注"未扫描"，不视为失败。
- 报告内容全部来自桥接层/结构层/扫描层产物，无 LLM 参与。
"""
import argparse
import _proc  # noqa: E402  (无弹窗子进程)
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ★ 角色隔离：--data-dir 必须在 import agent_api **之前**生效 ——
#   agent_api 等模块在 import 时就按 POE2_DATA_DIR 决定产物目录。
#   （否则整条链会读默认的 here/data，也就是**别的角色**的产物 -> 数据污染。）
_argv = sys.argv[1:]
for _i, _a in enumerate(_argv):
    if _a == "--data-dir" and _i + 1 < len(_argv):
        os.environ["POE2_DATA_DIR"] = _argv[_i + 1]
        break
    if _a.startswith("--data-dir="):
        os.environ["POE2_DATA_DIR"] = _a.split("=", 1)[1]
        break

sys.path.insert(0, str(HERE))
import agent_api as api  # noqa: E402

DATA, SCAN = api.DATA, api.SCAN


def fmt_quad(q):
    return "组 %s / 武器组 %s / 每次命中 %s / 暴击 %s%% / DPS %s" % (
        q.get("group"), q.get("weaponSet"), q.get("avgHit"), q.get("crit"), q.get("dps"))


def _load_json(d, name):
    """读产物目录下的 JSON（缺失返回 None）。"""
    p = Path(d) / name
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def _render_narrative(L, res):
    """表达层：把 fact_card + advice 写成人类可读的分析（数字全部来自 PoB2 实测）。

    ★ 只读：analysis.md 由 poe2_narrative.py 生成，不回写任何闸门输入。
    ★ AI 润色是可选的（需 --ai-endpoint），且 AI 的每个数字都要能在 fact_card 里找到，
      否则整段丢弃 -> 所以「AI 只表达、不判断、不加计算」。
    """
    p = Path(res.get("data_dir") or "") / "analysis.md"
    if not p.is_file():
        return
    try:
        txt = p.read_text(encoding="utf-8")
    except Exception:
        return
    rows = [l for l in txt.splitlines()]
    # 去掉 analysis.md 自己的一级标题（报告已有标题）
    if rows and rows[0].startswith("# "):
        rows = rows[1:]
    while rows and not rows[0].strip():
        rows = rows[1:]
    if not rows:
        return
    # 作为报告的一个二级节，原文的小节降一级（避免和报告里已有的小节标题撞车）
    L.append("## 角色分析（表达层：数字全部来自 PoB2 实测）")
    L.append("")
    for l in rows:
        L.append(("#" + l) if l.startswith("## ") else l)
    L.append("")


def _render_market_boundary(L):
    """市场权威带来的边界（国服 GGG 官方 trade2 数据 vs 我们的词典 / PoB2 引擎）。

    ★ 这不是「我们的缺口」，而是【GGG 已上线但 PoB2 引擎版本落后】的边界，
      以及【我们词典里官方清单没有的疑似 1 代条目】——都要让读者看见。
    """
    import json as _json
    _mk = HERE / "data" / "market_cn"
    _items = _mk / "items.json"
    if not _items.is_file():
        return
    try:
        _j = _json.loads(_items.read_text(encoding="utf-8"))
    except Exception:
        return
    _cat = {}
    for _c in (_j.get("result") or []):
        for _e in (_c.get("entries") or []):
            if _e.get("type"):
                _cat[_e["type"]] = _c.get("id")
    _BASE = ("accessory", "armour", "weapon", "flask", "jewel", "map", "sanctum", "wombgift")
    _off = set(t for t, c in _cat.items() if c in _BASE)
    try:
        _our = _json.loads((HERE / "data" / "base_cn_en_full.json").read_text(encoding="utf-8"))
    except Exception:
        _our = []
    _ourcn = set(b.get("cn") for b in _our)
    _miss = sorted(_off - _ourcn)
    _nf = 0
    try:
        _nf = len(_json.loads((HERE / "data" / "base_not_in_official.json").read_text(encoding="utf-8")))
    except Exception:
        pass
    L.append("### 市场权威边界（国服 GGG 官方 trade2 清单 vs 词典 / PoB2）")
    L.append("")
    L.append("- 官方基底类 %d 个（国服 GGG 的 PoE2 清单，去重）-> 我们词典覆盖 %d 个 = %.1f%%"
             % (len(_off), len(_off) - len(_miss), 100.0 * (len(_off) - len(_miss)) / max(1, len(_off))))
    if _miss:
        L.append("  - GGG 有、我们没有的 %d 个基底：%s"
                 % (len(_miss), ", ".join(_miss[:6]) + (" ..." if len(_miss) > 6 else "")))
        L.append("  - ★ 这些是 **PoB2 引擎未收录**（版本落后），不是词典缺口；国服角色若穿了它们，"
                 "转换器会**显式报未翻译**（不静默丢装备）")
    if _nf:
        L.append("- 我们词典里官方清单没有的 %d 条（疑似 1 代 / 未实装）：**保留 + 标记**" % _nf)
        L.append("  - 清单: `data/base_not_in_official.json`；删掉若真角色在用会静默丢装备，"
                 "保留则问题可见（G9/M1 会报告）")
    L.append("")


def _render_facts_and_swap(L, res):
    """机制标注 / 提升方向（梯度表） / 换装建议。

    全部来自 PoB2 原生实测；缺产物时降级标注（不视为失败）。
    """
    d = res.get("data_dir") or ""
    # --- 机制标注 ---
    L.append("## 机制标注（PoB2 数据里确实存在的特征）")
    L.append("")
    _mech = _load_json(d, "mechanics.json")
    if not _mech:
        L.append("- （无 mechanics.json —— 未跑机制标注，不视为失败）")
    else:
        for m in (_mech.get("mechanics") or []):
            L.append("### %s" % m.get("name"))
            for e in (m.get("evidence") or []):
                L.append("- %s -> %s" % (e.get("source"), e.get("detail")))
    L.append("")
    # --- 提升方向（梯度表）---
    L.append("## 提升方向（梯度表：每单位的实测收益）")
    L.append("")
    _fc = _load_json(d, "fact_card.json")
    if not _fc or not ((_fc.get("gradient") or {}).get("results")):
        L.append("- （无 fact_card.json / 梯度表为空 —— 未跑事实层，不视为失败）")
    else:
        _g = _fc.get("gradient") or {}
        _dims = {x.get("id"): x for x in (_g.get("dims") or [])}
        _b = _g.get("base") or {}
        L.append("- 基线：CombinedDPS %s | TotalDPS %s | TotalEHP %s" % (
            _num(_b.get("CombinedDPS")), _num(_b.get("TotalDPS")), _num(_b.get("TotalEHP"))))
        L.append("")
        L.append("| 维度 | 组 | 单位 | ΔDPS/单位 | ΔEHP/单位 | 判定 |")
        L.append("|---|---|---|---|---|---|")
        _rows = list(_g.get("results") or [])
        _rows.sort(key=lambda x: -(x.get("CombinedDPSPerUnit") or 0))
        for x in _rows[:15]:
            _dm = _dims.get(x.get("id")) or {}
            L.append("| %s | %s | 每 1 单位 | %s | %s | %s |" % (
                x.get("id"), _dm.get("group") or "",
                _num(x.get("CombinedDPSPerUnit"), 4), _num(x.get("TotalEHPPerUnit"), 4),
                "实测有收益" if (x.get("CombinedDPSPerUnit") or x.get("TotalEHPPerUnit")) else "实测无收益"))
    L.append("")
    # --- 换装建议 ---
    L.append("## 换装建议（候选逐槽位实测）")
    L.append("")
    _sw = _load_json(d, "swap_advice.json")
    if not _sw or not (_sw.get("rows") or []):
        L.append("- （无 swap_advice.json —— 未跑换装测量，不视为失败）")
    else:
        _sc = _sw.get("selfCheck") or {}
        _bad = [k for k, v in _sc.items()
                if abs(v.get("dTotalDPS") or 0) > 0.01 or abs(v.get("dTotalEHP") or 0) > 0.01]
        L.append("- 候选 %s 件 · 槽位 %s 个 · 实测 %s 次（%s ms）" % (
            _sw.get("candidateCount"), _sw.get("slotCount"), _sw.get("measured"), _sw.get("elapsedMs")))
        L.append("- 自检（换回自己 Δ 必须为 0）：%d 个槽位，异常 %d%s" % (
            len(_sc), len(_bad), ("（%s，已排除）" % ", ".join(_bad[:5])) if _bad else ""))
        L.append("")
        L.append("| 候选 | 槽位 | 换掉 | Δ主DPS | Δ合并DPS | ΔEHP | 关联维度 |")
        L.append("|---|---|---|---|---|---|---|")
        for x in (_sw.get("rows") or [])[:15]:
            _gd = []
            for g in (x.get("gradeDims") or [])[:2]:
                if g.get("dpsPerUnit"):
                    _gd.append("%s(+%.0f%%)" % (g.get("dim"), g.get("dpsPerUnit")))
                elif g.get("ehpPerUnit"):
                    _gd.append("%s(+%.0f%%)" % (g.get("dim"), g.get("ehpPerUnit")))
            L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
                x.get("cn"), x.get("slot"), x.get("replacing") or "（空槽）",
                _num(x.get("TotalDPSDelta")), _num(x.get("CombinedDPSDelta")),
                _num(x.get("TotalEHPDelta")), ", ".join(_gd)))
    L.append("")


    # --- 药剂去水（flasks 维度）---
    # --- 在售市场（国服官方交易站）---
    L.append("## 在售市场（国服官方交易站 + 换装实测）")
    L.append("")
    _mk = _load_json(d, "market_swap.json")
    if not _mk or not (_mk.get("marketRows") or []):
        L.append("- （无 market_swap.json —— 未跑在售实测，不视为失败）")
        L.append("- 跑法：`python poe2-kit/market_swap.py --data-dir <角色产物目录> --category armour --limit 10`")
    else:
        L.append("- 在售 %s 件 · 词缀未全英文 %s 件（未全英文的数值会偏低，**不静默忽略**）" % (
            _mk.get("listingCount"), _mk.get("untranslatedCount")))
        L.append("- ΔDPS/ΔEHP = 装到该槽位后的 PoB2 实测；价格 = 国服官方 listing")
        L.append("- ★ 抓取时间：%s（**在售快照**：物品随时可能被别人买走，价格与库存随时变，下单前请自己再确认）" % (_mk.get("fetchedAt") or "?"))
        L.append("- ★ 排序按**每崇高币的收益**（市场是快照 -> 价格是一等公民；卖家是谁不重要，能买到就行）")
        L.append("")
        L.append("| 物品 | 槽位 | ΔDPS | ΔEHP | 价格 | ΔDPS/崇高币 | ΔEHP/崇高币 | 卖家 | 仓库 | 去哪找 |")
        L.append("|---|---|---|---|---|---|---|---|---|---|")
        for _x in (_mk.get("marketRows") or [])[:15]:
            _pr = _x.get("price") or {}
            _ex = _x.get("priceExalt")
            _gd = (_x.get("dpsDelta") or 0) / _ex if _ex else None
            _ge = (_x.get("ehpDelta") or 0) / _ex if _ex else None
            # ★ 去哪找：**官方深链**（PoB2/国服权威形态 /trade2/search/<联赛>/<B64Gzip>）
            #   ★ 按卖家收窄 -> 点开就落在那件装备上；★ 没有 url 才回退到「交易页 + 搜索词」
            _u = _x.get("url") or ""
            _link = ("[点开看这件](" + _u + ")") if _u else ("[交易页](https://poe.game.qq.com/trade) 搜「%s」" % (_x.get("name") or ""))
            L.append("| %s | %s | %s | %s | %s %s | %s | %s | %s | %s | %s |" % (
                     _x.get("name"), _x.get("slot"),
                     _num(_x.get("dpsDelta"), 0), _num(_x.get("ehpDelta"), 0),
                     _pr.get("amount"), _pr.get("currency") or "",
                     ("%.0f" % _gd) if _gd is not None else "-",
                     ("%.0f" % _ge) if _ge is not None else "-",
                     _x.get("seller") or "-", _x.get("stash") or "-",
                     _link))
        L.append("")

    # --- 市场在售珠宝（确定值词缀 -> Δ 可信）---
    _mj = _load_json(d, "market_jewel.json")
    L.append("")
    L.append("### 在售珠宝（词缀是**卖家那颗的实际值**，不是范围）")
    L.append("")
    if not _mj or not (_mj.get("rows") or []):
        # ★ J4-2：★ 小节必须存在；★ 没有数据就**显式标注当前无**，★ 不静默缺失
        L.append("- 当前无在售珠宝（★ 未跑珠宝市场扫描，★ 或当前国服无在售记录）")
    else:
        L.append("- 池子：在售 %s 件（映射不全跳过 %s 件）· 可换装 %s 件" % (
                 _mj.get("listingCount"), _mj.get("skippedMapping"), len(_mj.get("rows") or [])))
        L.append("- ★ 角色珠宝变体候选池里的词缀是**范围值**（如 (40-60)%），Δ 不权威；市场在售的这颗是**确定值** -> 这里的 Δ 才可信")
        L.append("- ★ PoB2 的 unique 库里没有珠宝 -> 珠宝只能走 char_data 导入路径（数值口径与角色自己的珠宝一致）")
        L.append("")
        L.append("| 珠宝 | 槽位 | ΔDPS | 价格 | 卖家 | 仓库 |")
        L.append("|---|---|---|---|---|---|")
        for _r0 in (_mj.get("rows") or [])[:10]:
            _pr0 = _r0.get("price") or {}
            L.append("| %s | %s | %s | %s %s | %s | %s |" % (
                     _r0.get("name"), _r0.get("x"), _num(_r0.get("dpsDelta"), 0),
                     _pr0.get("amount"), _pr0.get("currency") or "",
                     _r0.get("seller") or "-", _r0.get("stash") or "-"))

    # --- 按缺口找装备（上游 README 承诺的那件事）---
    _mg = _load_json(d, "market_gap.json")
    L.append("")
    L.append("### 按构筑缺口去市集找装备（缺口来自 PoB2 实测）")
    L.append("")
    if not _mg or not (_mg.get("rows") or []):
        # 产物缺失时**显式标注**（与上面两个市场小节同款降级）：
        # 判据 J4-2 允许「当前无 / 未跑 / 不视为失败」这类标注，只有「缺失且未标注」才红。
        L.append("- （无 market_gap.json —— 未跑按缺口找装备，不视为失败）")
        L.append("- 跑法：`python poe2-kit/market_gap.py --data-dir <角色产物目录>`")
    else:
        L.append("- 缺口计划 %d 条（抗性缺口 + 超上限浪费）" % len(_mg.get("plans") or []))
        for _pl in (_mg.get("plans") or []):
            L.append("  - `%s`（%s）-> %s" % (_pl.get("attr"), _pl.get("mode"), _pl.get("why")))
        L.append("- ★ 抓取时间：%s（市场在售列表会变）" % (_mg.get("fetchedAt") or "?"))
        L.append("")
        L.append("| 装备 | 补的属性 | ΔDPS | ΔEHP | 价格 | ΔDPS/崇高币 | ΔEHP/崇高币 | 卖家 | 仓库 | 去哪找 |")
        L.append("|---|---|---|---|---|---|---|---|---|---|")
        for _r1 in (_mg.get("rows") or [])[:15]:
            _pr1 = _r1.get("price") or {}
            _ex1 = _r1.get("priceExalt")
            _gd1 = (_r1.get("dpsDelta") or 0) / _ex1 if _ex1 else None
            _ge1 = (_r1.get("ehpDelta") or 0) / _ex1 if _ex1 else None
            # ★ 去哪找：**官方深链**（PoB2/国服权威形态）
            #   ★ 缺口小节的链接按「该缺口属性」搜 -> 那一页就是按该词缀筛好的在售列表
            _u1 = _r1.get("url") or ""
            _link1 = ("[点开看这件](" + _u1 + ")") if _u1 else ("[交易页](https://poe.game.qq.com/trade) 搜「%s」" % (_r1.get("attr") or ""))
            L.append("| %s | %s | %s | %s | %s %s | %s | %s | %s | %s | %s |" % (
                     _r1.get("name"), _r1.get("attr"), _num(_r1.get("dpsDelta"), 0),
                     _num(_r1.get("ehpDelta"), 0),
                     _pr1.get("amount"), _pr1.get("currency") or "",
                     ("%.0f" % _gd1) if _gd1 is not None else "-",
                     ("%.0f" % _ge1) if _ge1 is not None else "-",
                     _r1.get("seller") or "-", _r1.get("stash") or "-",
                     _link1))
    L.append("")
    L.append("")
    L.append("## 药剂去水（逐瓶卸下实测）")
    _fw = _load_json(d, "flask_water.json")
    if not _fw or not (_fw.get("rows") or []):
        L.append("- （无 flask_water.json —— 未跑药剂去水测量，不视为失败）")
    else:
        L.append("- 做法：每瓶药剂**单独跑一次 PoB2**（卸下该瓶），对比基线；零残留、基线干净")
        L.append("- ★ 定位：这是上游 de-watering 的 **flasks 维度**；国服场景下 config/customMods 不适用，skills 维度已有（消融贡献度）")
        L.append("- ★ 内容边界：只有 PoB2 建模了的药剂效果才会显出差异（当前 PoB2 未建模符咒持续效果 -> 显示为无变化）")
        L.append("- ★ 只报实测差异，不下该不该用的结论")
        L.append("")
        L.append("| 槽位 | 药剂 | ΔDPS | 面板差异 |")
        L.append("|---|---|---|---|")
        for x in (_fw.get("rows") or []):
            _pd = {k: v for k, v in (x.get("panelDelta") or {}).items() if abs(v or 0) > 0.0001}
            L.append("| %s | %s | %s | %s |" % (
                x.get("slot"), x.get("name") or "?",
                _num(x.get("dpsDelta"), 0),
                (", ".join("%s %s" % (k, _num(v, 0)) for k, v in list(_pd.items())[:4]) or "无变化")))
        L.append("")
        L.append("- ★ 注：基线里 `CharmEffect`/`FlaskEffect` 为 0 时，说明 **PoB2 未建模**该药剂的持续效果 -> 卸下前后无差异属 PoB2 侧边界，不是数据缺失")

def _ensure_facts(data_dir):
    """事实层产物缺失就补跑（报告要完整）。

    只补**缺的那几个**，不重跑已有产物；每一步都是独立工具，失败不影响其它。
    """
    d = Path(data_dir)
    plan = [
        ("mechanics.json", [str(HERE / "pob2_mechanics.py"), "--data-dir", str(d),
                          "--out", str(d / "mechanics.json")]),
        ("fact_card.json", [str(HERE / "make_fact_card.py"), "--data-dir", str(d)]),
        ("advice.json", [str(HERE / "poe2_advice.py"), "--data-dir", str(d),
                        "--out", str(d / "advice.json")]),
        ("swap_advice.json", [str(HERE / "measure_swap.py"), "--data-dir", str(d),
                             "--out", str(d / "swap_advice.json"), "--top", "40"]),
        ("flask_water.json", [str(HERE / "measure_flask_water.py"), "--data-dir", str(d),
                             "--out", str(d / "flask_water.json")]),
        # 表达层（分析）：依赖 fact_card + advice -> 放最后
        ("analysis.md", [str(HERE / "poe2_narrative.py"), "--data-dir", str(d)]),
    ]
    for name, cmd in plan:
        if (d / name).is_file():
            continue
        print("补跑事实层产物: %s" % name, flush=True)
        try:
            _proc.run([sys.executable] + cmd, cwd=str(HERE), timeout=1800,
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
        except Exception as e:
            print("  失败: %s" % str(e)[:120])


def _render_layer3(L, res):
    """层 3 表达：触发链 / 伤害结构 / 防御画像。

    全部来自**结构层与面板实测**（★ 不重算、★ 不改底层判定语义）。
    """
    st = res.get("structure") or {}
    groups = st.get("skill_groups") or []
    main = st.get("main_damage_skill") or {}
    main_id = main.get("socket_group_id")
    main_skill = main.get("skill_name")

    # --- 触发链（谁触发谁 + 机制依据）---
    L.append("## 触发链（谁触发谁 + 机制依据）")
    L.append("")
    _trg = [g for g in groups if g.get("role") == "trigger"]
    if not _trg:
        L.append("- （无 trigger 角色的技能组 —— 本角色没有触发机制）")
    for g in _trg:
        _ev = g.get("evidence") or {}
        _types = _ev.get("matchedSkillTypes") or []
        _tags = _ev.get("gemTags") or []
        _mech = []
        if "Triggers" in _types:
            _mech.append("skill_types=Triggers")
        if "trigger" in _tags:
            _mech.append("tags=trigger")
        if "grants_active_skill" in _tags:
            _mech.append("tags=grants_active_skill")
        L.append("- 触发节点 | 组 %s | %s | role=trigger | 机制依据: %s | 触发对象: 组 %s（%s） | 绑定武器组: %s" % (
            g.get("id"), g.get("active_skill"),
            ("; ".join(_mech) if _mech else "（无）"),
            main_id, main_skill, g.get("bound_weapon_set")))
    L.append("")

    # --- 伤害结构（主输出 / 次要伤害 / 触发）---
    L.append("## 伤害结构（主输出 / 次要伤害 / 触发）")
    L.append("")
    _quad = main.get("dps_quadruple") or {}
    _dmg = [g for g in groups
            if g.get("role") in ("main_damage", "secondary_damage", "trigger")]
    if not _dmg:
        L.append("- （无伤害类角色）")
    for g in _dmg:
        _ev = g.get("evidence") or {}
        _dps = _ev.get("dps")
        if _dps is None:
            L.append("- 组 %s | %s | role=%s | DPS=未扫描 | 口径=未扫描（★ 本次扫描未覆盖该组）" % (
                g.get("id"), g.get("active_skill"), g.get("role")))
        elif g.get("id") == main_id and _quad:
            L.append("- 组 %s | %s | role=%s | DPS=%.2f | 口径=组 %s / 武器组 %s / 每次命中 %s / 暴击 %s%%" % (
                g.get("id"), g.get("active_skill"), g.get("role"), _dps,
                _quad.get("group"), _quad.get("weaponSet"),
                _num(_quad.get("avgHit")), _num(_quad.get("crit"))))
        else:
            L.append("- 组 %s | %s | role=%s | DPS=%.2f | 口径=组 %s / 武器组 %s" % (
                g.get("id"), g.get("active_skill"), g.get("role"), _dps,
                g.get("id"), _ev.get("dpsWeaponSet")))
    L.append("")

    # --- 防御画像（ws1 / ws2 分列）---
    L.append("## 防御画像（ws1 / ws2 分列）")
    L.append("")
    _panels = res.get("panels") or {}
    _dev_keys = [d.get("key") for d in (res.get("deviations") or []) if d.get("key")]
    for _it in ((st.get("known_deviations") or {}).get("items") or []):
        if _it.get("key") and _it.get("key") not in _dev_keys:
            _dev_keys.append(_it.get("key"))
    for _ws in ("ws1", "ws2"):
        _p = _panels.get(_ws) or {}
        L.append("### %s" % _ws)
        L.append("")
        for _lb, _key in (("生命", "life"), ("护甲", "armour"), ("闪避", "evasion"),
                          ("护盾", "energyShield"), ("火抗", "fireResist"),
                          ("冰抗", "coldResist"), ("闪电抗", "lightningResist"),
                          ("混沌抗", "chaosResist"), ("精魂", "spirit")):
            _mark = "（★ 含 PoB2 已知偏差）" if _key in _dev_keys else ""
            L.append("- %s %s: %s%s" % (_lb, _key, _num(_p.get(_key)), _mark))
        L.append("")
    if _dev_keys:
        L.append("- 已知偏差标注: %s（含 PoB2 已知偏差，★ 归属 PoB2 不追勿修）" % ", ".join(_dev_keys))
    else:
        L.append("- 已知偏差标注: 无（★ 本次实测无偏差字段）")
    L.append("")

def _render_variant_changes(L, res):
    """形态变更实测（★ 辅助组合替换 / 天赋节点增删）。

    ★ 只列**实测结果**（★ 改了什么 + ΔDPS/ΔEHP），★ 不判断「该不该换」；
    ★ 某类没有记录 -> ★ 标「本轮未实测」+ reason，★ 不静默消失、★ 不阻塞其他小节。
    """
    L.append("## 形态变更实测（辅助组合 / 天赋节点）")
    L.append("")
    vr = (res or {}).get("variant_records") or {}
    if not vr.get("scanned"):
        L.append("- 本轮未实测（%s）" % (vr.get("note") or "records_full.jsonl 缺失"))
        L.append("")
        return
    _recs = vr.get("records") or []
    for _vt, _label in (("support_swap", "辅助组合替换"), ("passive_toggle", "天赋节点增删"), ("combined", "组合变更")):
        _rows = [r for r in _recs if r.get("variant_type") == _vt]
        L.append("**%s**（Top 3，按 ΔDPS 排序）：" % _label)
        if not _rows:
            L.append("- 本轮未实测（%s 没有记录）" % _label)
        else:
            _ok = [r for r in _rows if r.get("accepted")]
            _ok.sort(key=lambda r: -(r.get("deltaDps") or 0))
            if not _ok:
                L.append("- 本轮未实测（%s 的记录全部被拒）" % _label)
            for _n, _r in enumerate(_ok[:3], 1):
                _d = _variant_desc(_r)
                if not _r.get("deltaDps"):
                    _rsn = ""
                    for _k in ("reason", "levelNote", "unresolvedReason", "note"):
                        _v = _r.get(_k)
                        if _v and str(_v).strip():
                            _rsn = str(_v).strip()
                            break
                    if _rsn:
                        _d = "%s（%s）" % (_d, _rsn.replace("（", "(").replace("）", ")"))
                L.append("%d. %s → ΔDPS %s（accepted=%s）" % (
                    _n, _d, _fmt_delta(_r.get("deltaDps")),
                    "true" if _r.get("accepted") else "false"))
            for _r in _rows:
                if not _r.get("accepted"):
                    L.append("- 被拒：%s（%s）" % (_r.get("id"), _r.get("reason") or "未给原因"))
        L.append("")
    L.append("- 注：本节只列实测结果，不判断「该不该换」；辅助/天赋的可行性（连通性、预算）需用户自行确认。")
    L.append("")


def _variant_desc(r):
    """变体的一行描述（★ 只说「改了什么」，★ 不做评价）。"""
    _vt = r.get("variant_type")
    if _vt == "combined":
        _parts = []
        for _c in (r.get("changes") or []):
            if _c.get("kind") == "support_swap":
                _parts.append("组 %s 换辅助 %s→%s" % (_c.get("group_id"), _c.get("remove"), _c.get("add")))
            elif _c.get("kind") == "passive_toggle":
                _a = "、".join(str(x) for x in (_c.get("add_hashes") or []))
                _rm = "、".join(str(x) for x in (_c.get("remove_hashes") or []))
                _parts.append("天赋 %s%s" % (("+" + _a) if _a else "", ("-" + _rm) if _rm else ""))
            elif _c.get("kind") == "equip":
                _parts.append("换装备 %s→%s" % (_c.get("slot"), _c.get("item_name")))
        return " + ".join(_parts) + "（%d 项变动）" % len(r.get("changes") or [])
    if _vt == "support_swap":
        _rm = r.get("removed") or "（不移除）"
        _add = r.get("added") or "（不加入）"
        _lv = r.get("added_level")
        _q = r.get("added_quality")
        _tag = ""
        if _lv is not None or _q is not None:
            _tag = "（Lv%s/Q%s）" % (_lv if _lv is not None else "?",
                                   _q if _q is not None else "?")
        _ln = r.get("levelNote")
        if _ln:
            _tag += "（%s）" % _ln
        elif not _tag:
            _tag = "（未指定等级）"
        return "组 %s：移除 %s，加入 %s%s" % (r.get("group_id"), _rm, _add, _tag)
    if _vt == "passive_toggle":
        return "新增 hash %s / 移除 hash %s" % (
            ("、".join(str(x) for x in (r.get("added") or [])) or "（无）"),
            ("、".join(str(x) for x in (r.get("removed") or [])) or "（无）"))
    return str(r.get("id") or "")


def _fmt_delta(v):
    """ΔDPS 格式化（★ 数值来自 PoB2 实测；★ None 显示为「—」）。"""
    if v is None:
        return "—"
    return ("+" if v > 0 else ("-" if v < 0 else "")) + format(abs(v), ",.1f")


# 数字溯源：把报告里的每个数字映射回产物文件 + 字段路径。
#
# 用途：让读者能把报告里的结论点回它的出处（判据 J4-6）。
# 做法：扫角色产物目录里的 JSON，收集每个数值的字段路径；
# 再按报告里数字的首次出现顺序，给出「数值 <- 产物文件:字段路径」。
# 派生值（两个来源值的和/差/比）标「由 ... 导出」。

TRACE_FILES = ("all_skill_dps.json", "pob2_output.json", "build_structure.json",
               "fact_card.json", "advice.json", "swap_advice.json", "mechanics.json",
               "flask_water.json", "verify_all.json")


def _trace_num_forms(v):
    """一个数值在报告里可能出现的几种精度形态。"""
    f = float(v)
    return (f, abs(f), round(f, 2), round(f, 1), round(f),
            -f, -abs(f), -round(f, 2), -round(f, 1), -round(f))


def _trace_collect(data_dir):
    """扫产物，收集 数值 -> [字段路径]（每个路径只留一次）。"""
    hits = {}
    dd = Path(data_dir)

    def walk(obj, path, fname):
        if isinstance(obj, dict):
            for k, v in obj.items():
                walk(v, path + "." + str(k), fname)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, path + "[%d]" % i, fname)
        elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
            for form in _trace_num_forms(obj):
                key = round(form, 6)
                if key not in hits:
                    hits[key] = []
                p = fname + ":" + path
                if p not in hits[key] and len(hits[key]) < 3:
                    hits[key].append(p)

    for fname in TRACE_FILES:
        p = dd / fname
        if not p.is_file():
            continue
        try:
            walk(json.loads(p.read_text(encoding="utf-8")), "", fname)
        except Exception:
            continue
    return hits


def _trace_report_nums(report_text):
    """报告里出现的数字（按首次出现顺序，保留原始写法）。"""
    out = []
    seen = set()
    for m in re.finditer(r"([-+]?\d[\d,]*(?:\.\d+)?)", report_text or ""):
        raw = m.group(1)
        try:
            v = float(raw.replace(",", ""))
        except ValueError:
            continue
        key = round(v, 6)
        if key in seen:
            continue
        seen.add(key)
        out.append((raw, v))
    return out


def build_trace_section(report_text, data_dir):
    """生成「数字溯源」小节正文（列表）。

    每条：数值 <- 产物文件:字段路径
    找不到字段路径的（派生值/统计量）不列 —— 那是 J4-8 的范围（J4-8 查「有没有出处」，
    这里查「出处写没写出来」）。
    """
    hits = _trace_collect(data_dir)
    rows = []
    for raw, v in _trace_report_nums(report_text):
        for form in _trace_num_forms(v):
            paths = hits.get(round(form, 6))
            if paths:
                rows.append((raw, paths[0]))
                break
    return rows


def _trace_lines(res):
    """「数字溯源」小节正文（字符串）。"""
    _L = []
    _render_trace(_L, res)
    return chr(10).join(_L)


def _render_trace(L, res):
    """报告里的「数字溯源」小节。"""
    _rows = res.get("trace_rows") or []
    L.append("## 数字溯源")
    L.append("")
    if not _rows:
        L.append("- 本次没有可溯源的数字（未扫描或产物缺失）。")
        L.append("")
        return
    L.append("- 报告里的数字可点回产物文件与字段路径（格式：数值 <- 文件:字段路径）。")
    L.append("")
    for _raw, _path in _rows[:60]:
        L.append("- %s <- %s" % (_raw, _path))
    if len(_rows) > 60:
        L.append("- （其余 %d 个数字同类，略）" % (len(_rows) - 60))
    L.append("")


def _render_ladder_compare(L, res):
    """BD 形态对照（参考 ladder 同 BD 中位数；只输出差异最大的前三项）。"""
    L.append("## BD 形态对照（参考 ladder 同 BD 中位数）")
    L.append("")
    r = (res or {}).get("ladder_compare") or {}
    if not r.get("ok"):
        if r.get("out_of_scope"):
            L.append("- 不在边界内：%s" % (r.get("reason") or ""))
            L.append("- 本报告的所有数字都来自当前这一份连接数据的 PoB2 实测，没有外部对照值。")
        else:
            L.append("- BD 形态对照未执行（%s）" % (r.get("reason") or "参考快照缺失"))
        L.append("")
        return
    a = r.get("archetype") or {}
    L.append("- 你玩的是 %s + %s，ladder 占比 %s（样本 %s，confidence=%s）" % (
        a.get("skill"), a.get("ascendancy"), a.get("ladder_share"),
        a.get("sample_size"), a.get("confidence")))
    L.append("- **差异最大的前三项**：")
    for _i, _d in enumerate(r.get("top_differences") or [], 1):
        L.append("  %d. %s：你的 %s vs ladder %s（%s，confidence=%s）—— %s" % (
            _i, _d.get("dimension"), _d.get("your_value"),
            _d.get("ladder_median") or _d.get("ladder_share"),
            _d.get("difference"), (_d.get("confidence_text") or _d.get("confidence")), _d.get("note") or ""))
        _mv = _d.get("measured_variant")
        if _mv:
            L.append("     实测：%s（accepted=%s，来源 %s）" % (
                _mv.get("note"), "true" if _mv.get("accepted") else "false", _mv.get("source")))
        elif _d.get("measure_note"):
            L.append("     实测：%s" % _d.get("measure_note"))
    _cs = (r.get("confidence_summary") or {})
    if _cs.get("text"):
        L.append("- **confidence 分布**：%s" % _cs.get("text"))
    L.append("- 数据来源：%s" % (r.get("data_source") or ""))
    if r.get("sources_text"):
        L.append("- 各维度来源与样本量：%s" % r.get("sources_text"))
    L.append("**本轮对照覆盖**：%s" % (r.get("coverage") or ""))
    for _k2, _why in (r.get("coverage_detail") or {}).items():
        L.append("- %s 未对照：%s" % (_k2, _why))
    if r.get("boundary_text"):
        L.append("- **数据边界**：%s" % r.get("boundary_text"))
    L.append("- 注：非主流不等于错；对照只标「主流 vs 非主流」，不判断对错。")
    L.append("")


_CN_EN_REV = None


def _en_to_cn(en):
    """英文标识符 -> 国服中文名：从 poe2-kit/data 的中文到英文词典反查，首次加载后缓存。"""
    global _CN_EN_REV
    if _CN_EN_REV is None:
        _m = {}
        for _fn in ("skills_cn_en.json", "support_gem_cn_en.json", "base_types_cn_en.json"):
            for _cn, _en in (_load_json(DATA, _fn) or {}).items():
                if isinstance(_en, str) and _en and _en not in _m:
                    _m[_en] = _cn
        _CN_EN_REV = _m
    return _CN_EN_REV.get(en)


def _cn_mark(en):
    """英文标识符加国服中文名标注；反查不到保留英文并标注未收录。已是中文的原样返回。"""
    if not en or not all(ord(c) < 128 for c in str(en)):
        return en
    _c = _en_to_cn(str(en))
    return "%s（%s）" % (en, _c) if _c else "%s（国服名未收录）" % en


def _render_player_summary(L, res, cand, par):
    """玩家可读摘要：把报告后面各节已有的数字用「人话」重述一遍，放在最前面。

    只提取、不重新计算；每项缺数据时逐项降级标注，不阻塞整份报告。
    英文名按 HARD-CONSTRAINTS.md 8.1 加国服中文标注；数值按 8.3 带口径说明。
    """
    d = res.get("data_dir") or ""
    L.append("## 玩家可读摘要")
    L.append("")
    L.append("本节数值均为 PoB2 内部口径，不是游戏面板数值。")
    L.append("")

    # --- 1) DPS 靠什么 ---
    _contrib = None
    if not SKIP_ABLATION:
        try:
            _contrib = api.get_output_source_contributions(reuse=True)
        except Exception:
            _contrib = None
        if _contrib and not _contrib.get("ok"):
            _contrib = None
    _mo = (_contrib or {}).get("main_output") or {}
    if not _mo:
        _mds = ((res.get("structure") or {}).get("main_damage_skill") or {})
        _mo = {"group": _mds.get("group"), "skill": _mds.get("skill_name"),
               "dps": _mds.get("dps")}
    if _mo.get("skill"):
        L.append("- 这套 BD 的输出看主输出技能：组 %s %s，DPS %s。这是 PoB2 的期望伤害，不是游戏面板的每秒 DPS。" % (
            _mo.get("group"), _cn_mark(_mo.get("skill")), _num(_mo.get("dps"))))
    else:
        L.append("- 主输出技能未定位，本条没有数据。")
    if _contrib:
        _items = [x for x in (_contrib.get("items") or []) if isinstance(x, dict)]
        _ok = [x for x in _items if x.get("status") == "ok"]
        _nz = [x for x in _ok if abs(x.get("delta_dps") or 0) >= 1e-6]
        _zero = [x for x in _ok if abs(x.get("delta_dps") or 0) < 1e-6]
        _und = [x for x in _items if x.get("status") != "ok"]
        if _nz:
            _mx = max(_nz, key=lambda x: abs(x.get("delta_dps") or 0))
            L.append("- 消融实测：%d 个组逐一移除后，主输出 DPS 最多掉 %s（约 %s%%）。" % (
                len(_nz), _num(abs(_mx.get("delta_dps"))),
                _num(abs(_mx.get("delta_pct") or 0))))
        if _zero:
            L.append("- 移除 %s 后主输出 DPS 不变（%d 个组无影响）。" % (
                "、".join("组 %s" % x.get("group_id") for x in _zero[:6]), len(_zero)))
        if _und:
            _rs = str(_und[0].get("reason") or "原因未知").split("（")[0]
            L.append("- 组 %s 消融未决（%s），没有依据。" % (
                "、".join(str(x.get("group_id")) for x in _und[:8]), _rs))
    else:
        L.append("- 消融未跑，本条没有组贡献数据。")
    L.append("")

    # --- 2) 什么值得堆 ---
    _fc = _load_json(d, "fact_card.json")
    _g = (_fc or {}).get("gradient") or {}
    _grows = [x for x in (_g.get("results") or []) if isinstance(x, dict)
              and (x.get("CombinedDPSPerUnit") or 0) > 0]
    _grows.sort(key=lambda x: -(x.get("CombinedDPSPerUnit") or 0))
    if _grows:
        _cn = {"gem_level": "宝石等级每升 1 级", "inc_hit_chance": "命中几率每点",
               "more_damage": "more 增伤每点", "inc_damage": "增伤每点",
               "inc_attack_speed": "攻击速度每点", "inc_cast_speed": "施放速度每点",
               "inc_attack_and_cast_speed": "攻击/施放速度每点",
               "inc_area": "技能范围每点", "inc_area_size": "技能范围每点",
               "crit_chance": "暴击率每点", "crit_multiplier": "暴击伤害每点"}
        for x in _grows[:3]:
            _lb = _cn.get(x.get("id")) or ("%s 每 1 单位" % x.get("id"))
            L.append("- %s，DPS +%s。" % (_lb, _num(x.get("CombinedDPSPerUnit"), 1)))
        L.append("- 以上每行是每 1 单位该维度带来的 DPS 变化。")
    else:
        L.append("- 梯度表为空，本条没有数据。")
    L.append("")

    # --- 3) 该换什么 ---
    _sw = _load_json(d, "swap_advice.json")
    _srows = sorted([x for x in ((_sw or {}).get("rows") or []) if isinstance(x, dict)],
                    key=lambda x: -(x.get("TotalDPSDelta") or 0))
    if _srows:
        for x in _srows[:3]:
            if x.get("replacing"):
                _rp = []
                for _p in str(x.get("replacing")).split(","):
                    _p = _p.strip()
                    if _p and _p not in _rp:
                        _rp.append(_p)
                _act = "%s 的 %s 换成 %s" % (
                    x.get("slot"), "、".join(_cn_mark(p) for p in _rp), x.get("cn"))
            else:
                _act = "%s 空槽放 %s" % (x.get("slot"), x.get("cn"))
            _ehp = x.get("TotalEHPDelta") or 0
            _tail = ""
            if abs(_ehp) >= 0.05:
                _tail = "，EHP %s%s" % ("+" if _ehp > 0 else "", _num(_ehp, 1))
            L.append("- %s：主DPS +%s%s。" % (_act, _num(x.get("TotalDPSDelta"), 1), _tail))
    else:
        L.append("- 换装实测为空，本条没有数据。")
    L.append("")

    # --- 4) 换辅助会怎样 ---
    _vr = res.get("variant_records") or {}
    _nzv = [x for x in (_vr.get("records") or []) if isinstance(x, dict)
            and x.get("accepted") and x.get("deltaDps") is not None
            and abs(x.get("deltaDps") or 0) >= 0.05
            and x.get("variant_type") in ("support_swap", "combined")]
    if _nzv:
        for x in _nzv[:3]:
            _dv = x.get("deltaDps")
            _vt = x.get("variant_type")
            if _vt == "support_swap":
                _rm = x.get("removed")
                _ad = x.get("added")
                _seg = "组 %s 辅助：%s 换 %s" % (
                    x.get("group_id"),
                    _cn_mark(_rm) if _rm else "（不移除）",
                    _cn_mark(_ad) if _ad else "（不加入）")
                if x.get("levelNote"):
                    _seg += "。%s" % x.get("levelNote")
            elif _vt == "combined":
                _segs = []
                for _c in (x.get("changes") or []):
                    if _c.get("kind") == "support_swap":
                        _segs.append("组 %s 换辅助 %s→%s" % (
                            _c.get("group_id"),
                            _cn_mark(_c.get("remove")), _cn_mark(_c.get("add")))
                        )
                    elif _c.get("kind") == "passive_toggle":
                        _a = "、".join(str(v) for v in (_c.get("add_hashes") or []))
                        _rm2 = "、".join(str(v) for v in (_c.get("remove_hashes") or []))
                        _segs.append("天赋 %s%s" % (
                            ("+" + _a) if _a else "", ("-" + _rm2) if _rm2 else ""))
                    elif _c.get("kind") == "equip":
                        _segs.append("换装备 %s→%s" % (
                            _c.get("slot"), _cn_mark(_c.get("item_name"))))
                _seg = " + ".join(_segs) + "（%d 项变动）" % len(x.get("changes") or [])
            else:
                _seg = _variant_desc(x)
            L.append("- %s，DPS %s%s。" % (
                _seg, "+" if _dv > 0 else "", _num(_dv, 1)))
    else:
        L.append("- 辅助组合实测里没有非零的 ΔDPS 条目。")
    L.append("")

    # --- 5) 生存和 DPS 的取舍 ---
    _combos = (par or {}).get("combos") or {}
    _cs = _combos.get("combo_surv") or {}
    _cd = _combos.get("combo_dps") or {}
    if _cs or _cd:
        for _c, _lb in ((_cs, "生存向组合"), (_cd, "输出向组合")):
            if not _c:
                continue
            _dv = _c.get("deltaDps") or 0
            L.append("- %s：DPS %s，生存 %s。" % (
                _lb,
                "不变" if abs(_dv) < 0.05 else ("%s%s" % ("+" if _dv > 0 else "", _num(_dv, 1))),
                _num(_c.get("survivalTotal"), 1)))
        L.append("- 生存值是 EHP，把护甲、闪避、抗性都算进去了，不是面板血量+护盾。")
        L.append("- 两套之间自己挑。")
    else:
        L.append("- Pareto 前沿没有数据。")
    L.append("")

    # --- 6) 哪些没数据 ---
    _miss = []
    if not ((_load_json(d, "market_swap.json") or {}).get("marketRows")):
        _miss.append("在售市场")
    if not ((_load_json(d, "market_jewel.json") or {}).get("rows")):
        _miss.append("在售珠宝")
    if not ((_load_json(d, "market_gap.json") or {}).get("rows")):
        _miss.append("按构筑缺口找装备")
    if _miss:
        L.append("- %s：这几处是空的，原因是市场扫描没跑，不是 BD 的问题。" % "、".join(_miss))
    else:
        L.append("- 市场三小节都有数据。")
    L.append("")


def build_report(res, cand, par, summary):
    L = ["# BD 报告（端到端）", ""]
    _render_player_summary(L, res, cand, par)
    _render_intent(L, res, None)
    _render_output_source_audit(L, res)
    _render_output_source_contributions(L, res)
    _render_group_table(L, res, None)
    g = res["gates"]

    _render_ladder_compare(L, res)
    L.append("## 闸门状态")
    L.append("")
    L.append("- allPass: %s | ok: %s" % (g.get("allPass"), g.get("ok")))
    for gate in g.get("gates") or []:
        L.append("- %s %s: %s" % (gate.get("gate"), gate.get("name"), "PASS" if gate.get("pass") else "FAIL"))
    L.append("")
    L.append("## 参考信息（用户未指定目标，以下为工具自动判定，仅供交叉核对，不构成 BD 结论）")
    L.append("")
    L.append("### 主输出四元组")
    L.append("")
    m = res["structure"]["main_damage_skill"]
    quad = dict(m.get("dps_quadruple") or {})
    quad["dps"] = m.get("dps")
    L.append("- %s（%s）" % (fmt_quad(quad), m.get("skill_name")))
    L.append("- 口径规则: `%s` | confidence: %s" % (m.get("rule"), m.get("confidence")))
    L.append("- 桥接层 get_main_dps(): %s" % fmt_quad(res["main_dps"]))
    L.append("")
    L.append("### 技能组 role 分布（%d 组）" % summary["group_count"])
    L.append("")
    for role, n in sorted(summary["role_distribution"].items(), key=lambda x: -x[1]):
        L.append("- %s: %d" % (role, n))
    L.append("")
    L.append("### archetype")
    L.append("")
    L.append("- primary_tag: %s（规则: %s）" % (summary["archetype"], summary.get("archetype_rule")))
    L.append("")
    L.append("### weapon_set_role")
    L.append("")
    wsr = summary.get("weapon_set_role") or {}
    for ws in ("ws1", "ws2"):
        w = wsr.get(ws) or {}
        L.append("- %s: %s（confidence=%s）" % (ws, w.get("role"), w.get("confidence")))
    L.append("")
    L.append("## 机制依赖")
    L.append("")
    for t in summary["mechanic_dependencies"]:
        L.append("- %s" % t)
    L.append("")
    L.append("## unresolved 项")
    L.append("")
    if not summary["unresolved"]:
        L.append("- （无）")
    for u in summary["unresolved"]:
        L.append("- %s: %s" % (u.get("type"), u.get("reason") or u.get("description") or ""))
    L.append("")
    _render_facts_and_swap(L, res)
    _render_market_boundary(L)
    _render_narrative(L, res)
    _render_layer3(L, res)

    L.append("## 边际收益 Top 10（带归因）")
    L.append("")
    if not cand.get("scanned"):
        L.append("- 未扫描（records_full.jsonl 缺失）—— 本次端到端验收未跑扫描，不视为失败")
    else:
        rows = []
        for kind, roles in cand["groups"].items():
            for role, recs in roles.items():
                for r in recs:
                    # ★ J2-1：★ null 变体（no_effect）不进「提升建议批次」
                    #   （★ 无任何实测收益的变体占位会挤掉真正有变化的变体）
                    if (r.get("effectKind") or "") == "no_effect":
                        continue
                    rows.append(r)
        rows.sort(key=lambda r: -(r.get("affectedDeltaDps") or 0))
        for r in rows[:10]:
            L.append("- %s | %s -> %s | affectedRole=%s group=%s ws=%s | %s | Δ=%s | conf=%s" % (
                r.get("id"), r.get("original"), r.get("replacement"), r.get("affectedRole"),
                r.get("affectedGroupId"), r.get("affectedWeaponSet"), r.get("effectKind"),
                r.get("affectedDeltaDps"), r.get("confidence")))
    L.append("")
    _render_variant_changes(L, res)
    L.append("## Pareto 前沿（带归因）")
    L.append("")
    if not par.get("scanned"):
        L.append("- 未扫描（pareto.json 缺失）—— 本次端到端验收未跑扫描，不视为失败")
    else:
        for name in ("combo_surv", "combo_dps"):
            c = par["combos"].get(name)
            if not c:
                continue
            L.append("### %s | ΔDPS=%s | 生存=%s" % (name, c.get("deltaDps"), c.get("survivalTotal")))
            for it in c.get("contributions") or []:
                L.append("- %s | affectedRole=%s group=%s ws=%s | %s | Δ=%s" % (
                    it.get("id"), it.get("affectedRole"), it.get("affectedGroupId"),
                    it.get("affectedWeaponSet"), it.get("effectKind"), it.get("affectedDeltaDps")))
    L.append("")
    L.append("## 四条已知偏差（归属 PoB2，不追、勿修）")
    L.append("")
    for d in res["deviations"]:
        L.append("- %s（%s）| 国服 %s | PoB2 %s | Δ %s" % (d.get("label"), d.get("key"),
                 d.get("cn"), d.get("pob2"), d.get("delta")))
    L.append("")
    return "\n".join(L)


# 结构层 role 的中文标签（role 字段只在结构层，桥接层没有；见 commit 说明）
_ROLE_CN = {"utility": "辅助/工具", "main_damage": "主输出", "secondary_damage": "次要伤害",
            "aura": "光环", "herald": "旗帜", "trigger": "触发", "movement": "位移"}


def _group_rows(res):
    """按技能组聚合：组号 / 技能 / 绑定武器组 / 该组最高 DPS 行 / role / 可算性标记。

    数据来源：
      - 组号/技能/DPS/该行武器组：agent_api.get_skill_dps_rows()（桥接层只读）
      - 绑定武器组与 role：结构层既有字段（run_e2e 已持有 res["structure"]，不另读文件）
      - "机制未识别"名单：结构层 pob2_computation_boundaries 里 computed 为 null 的条目
    可算性是派生标记，不直接搬 computed（computed 说的是"是否被计入主输出环境"，
    且只覆盖辅助/服务组，不是"这个组的伤害算不算得出"）。
    """
    try:
        rows = api.get_skill_dps_rows()
    except Exception as e:
        return None, str(e)
    if not rows.get("ok"):
        return None, (rows.get("reason") or "未知原因")
    st = res.get("structure") or {}
    groups = st.get("skill_groups") or []
    binds = {g.get("id"): g.get("bound_weapon_set") for g in groups}
    roles = {g.get("id"): g.get("role") for g in groups}
    unrec = {e.get("group_id") for e in
             ((st.get("pob2_computation_boundaries") or {}).get("entries") or [])
             if e.get("computed") is None}
    best = {}
    for r in rows.get("rows") or []:
        gid = r.get("group")
        cur = best.get(gid)
        if cur is None or (r.get("dps") or 0) > (cur.get("dps") or 0):
            best[gid] = r
    out = []
    for gid, r in sorted(best.items(), key=lambda kv: (-(kv[1].get("dps") or 0), kv[0] or 0)):
        dps = r.get("dps") or 0
        role = roles.get(gid)
        # 可算性三档：按 role 分流，不再把 role=伤害类 的 0 值组说成"辅助/工具类"
        if dps > 0:
            mark = "可算"
        elif role is None:
            mark = "role 未知，DPS=0 原因未验证"
        elif role in ("utility", "aura", "herald", "movement", "trigger"):
            mark = "辅助/工具类，0 属正常"
        elif gid in unrec:
            mark = "机制未识别，该组伤害不可算"
        else:
            mark = "该组 DPS=0，原因未验证"
        out.append({"group": gid, "skill": r.get("skill"), "bind": binds.get(gid),
                    "dps": dps, "ws": r.get("weapon_set"),
                    "role": _ROLE_CN.get(role, role or "-"), "mark": mark})
    return out, None


def _render_intent(L, res, gres):
    """意图确认节：这次按什么算、落在哪个组、哪些算不了。

    有目标时给"目标解读"；无目标时给"可用目标清单"（技能名 + 面板关键词）。
    不提问、不报错 —— 目标由调用方（Agent/玩家）决定后带 --goal 重跑。
    """
    L.append("## 意图确认")
    L.append("")
    st = res.get("structure") or {}
    if gres and gres.get("ok") and gres.get("target"):
        t = gres["target"]
        if gres.get("kind") == "skill_dps":
            L.append("- 目标解读: 「%s」-> 按组 %s（%s，绑定 %s）的 DPS 计算，当前 %s" % (
                gres.get("goal"), t.get("socket_group_id"), t.get("active_skill"),
                t.get("bound_weapon_set"), _num(gres.get("baseline"))))
        else:
            L.append("- 目标解读: 「%s」-> 按面板字段 %s 计算（当前 ws1=%s ws2=%s）" % (
                gres.get("goal"), t.get("panel_field"),
                _num((gres.get("baseline") or {}).get("ws1")), _num((gres.get("baseline") or {}).get("ws2"))))
    else:
        L.append("- 未给目标（--goal 缺省）：本次只列这个角色可算的目标，请据此选择后带 --goal 重跑。")
        names = [g.get("active_skill") for g in (st.get("skill_groups") or []) if g.get("active_skill")]
        L.append("- 可用技能目标（组号 -> 技能）: %s" % (
            "; ".join("组%s %s" % (g.get("id"), g.get("active_skill")) for g in (st.get("skill_groups") or [])) or "无"))
        L.append("- 可用面板目标（生存/属性类）: 更硬 / 抗性 / 魔力 / 精魂 / 生命 / 护甲 / 闪避 / 护盾")
    _swg = st.get("skills_without_group") or {}
    if _swg.get("count"):
        L.append("- 以下技能 PoB2 未建组、伤害算不了: %s" % ", ".join(
            (it.get("skill") or "?") for it in (_swg.get("items") or [])))
    L.append("")


# ★ 全局开关：--no-ablation（消融要逐组重跑 PoB2，慢）
SKIP_ABLATION = False
def _render_output_source_contributions(L, res, skip=None):
    """输出源贡献度（消融法）：哪些组改动会影响主输出，哪些完全不影响。

    ★ 性能：消融 = 逐组移除后重跑 PoB2（每个变体约 11 秒，32 个变体约 6 分钟）。
      变体产物落在 <data_dir>/scan/<变体>/，**reuse=True 时直接复用**
      -> 同一角色第二次生成报告就不再重跑（秒级）。
    """
    if skip is None:
        skip = SKIP_ABLATION
    if skip:
        L.append("## 输出源贡献度（消融法）")
        L.append("")
        L.append("- 已按 --no-ablation 跳过（消融需逐组重跑 PoB2，较慢）")
        L.append("")
        return
    try:
        contrib = api.get_output_source_contributions(reuse=True)
    except Exception as e:
        L.append("## 输出源贡献度（消融法）")
        L.append("")
        L.append("- 取不到消融结果（%s）" % str(e)[:140])
        L.append("")
        return
    if not contrib.get("ok"):
        L.append("## 输出源贡献度（消融法）")
        L.append("")
        L.append("- 取不到消融结果（%s）" % (contrib.get("reason") or "未知原因"))
        L.append("")
        return
    mo = contrib.get("main_output") or {}
    L.append("## 输出源贡献度（消融法）")
    L.append("")
    L.append("- 基线主输出: 组%s %s（武器组 %s）DPS %s" % (
        mo.get("group"), mo.get("skill"), mo.get("weapon_set"), _num(mo.get("dps"))))
    L.append("- 做法: 逐个移除非主输出组，看主输出组 DPS 掉多少；掉得多 = 该组对输出有贡献，"
             "完全不掉 = 该组对 PoB2 的输出没有影响。")
    L.append("")
    for i in (contrib.get("items") or []):
        if i.get("status") != "ok":
            L.append("- 组%s %s · role=%s · 未决（%s）" % (
                i.get("group_id"), i.get("skill"), i.get("role") or "未知", i.get("reason")))
            continue
        _d = i.get("delta_dps") or 0
        _p = i.get("delta_pct")
        _tag = "无影响（消融后主输出 DPS 不变）" if abs(_d) < 1e-6 else "影响主输出 DPS"
        L.append("- 组%s %s · role=%s · 消融后 DPS %s（Δ %s%s）· %s" % (
            i.get("group_id"), i.get("skill"), i.get("role") or "未知",
            _num(i.get("after_dps")), _num(_d),
            ("，%s%%" % _num(_p)) if _p is not None else "", _tag))
    counts = contrib.get("counts") or {}
    if counts.get("no_effect"):
        L.append("")
        L.append("- 结论: %d 个组对 PoB2 的主输出没有影响（消融后 DPS 不变）——"
                 "改这些组的装备/辅助不会体现在可算的主输出上。" % counts["no_effect"])
    L.append("")


def _render_output_source_audit(L, res):
    """输出源体检（通用检查，结构层判定，报告只负责呈现）。

    回答两个问题：哪些组是能用的输出源（PoB2 算出了伤害）、哪些组算不了（为什么）。
    """
    audit = ((res.get("structure") or {}).get("output_source_audit") or {})
    if not audit:
        return
    comp = audit.get("computable_output_sources") or []
    zero = audit.get("zero_output_groups") or []
    L.append("## 输出源体检")
    L.append("")
    if comp:
        L.append("- 可算的输出源（PoB2 给出了伤害）: %s" % "; ".join(
            "组%s %s %s" % (c.get("group_id"), c.get("skill"), _num(c.get("dps")))
            for c in comp))
    else:
        L.append("- 可算的输出源: 无（没有任何组被 PoB2 算出伤害）")
    if zero:
        L.append("- 算不了的组:")
        for z in zero:
            L.append("  - 组%s %s · role=%s · %s" % (
                z.get("group_id"), z.get("skill"), z.get("role") or "未知", z.get("message")))
            _gr = z.get("grounding") or {}
            if _gr:
                L.append("      PoB2 建模情况: %s（%s）" % (_gr.get("verdict"), _gr.get("note") or ""))
                for h in (_gr.get("ggg") or [])[:2]:
                    L.append("        GGG 数据: %s:%s %s" % (h.get("file"), h.get("line"), str(h.get("text"))[:80]))
                for h in (_gr.get("parser") or [])[:2]:
                    L.append("        解析规则: %s:%s %s" % (h.get("file"), h.get("line"), str(h.get("text"))[:80]))
    else:
        L.append("- 算不了的组: 无")
    counts = audit.get("counts") or {}
    if counts.get("mechanism_unmodeled"):
        L.append("- 结论: 有 %d 个组的机制未被 PoB2 识别，它们不能作为输出源；"
                  "换这类组的装备不会体现在任何可算组的 DPS 上。" % counts["mechanism_unmodeled"])
    if counts.get("unexplained_zero") or counts.get("role_unknown"):
        L.append("- 结论: 另有 %d 个 0 值组原因未验证（不猜）。" % (
            (counts.get("unexplained_zero") or 0) + (counts.get("role_unknown") or 0)))
    L.append("")


def _render_group_table(L, res, gres):
    """渲染「技能 / 组 / 武器组 / 可算性」确认表（目标定位之后、扫描之前）。"""
    L.append("## 技能 / 组 / 武器组 / 可算性（确认表）")
    L.append("")
    rows, err = _group_rows(res)
    if rows is None:
        L.append("- 取不到各组数据（%s）" % err)
        L.append("")
        return
    target_gid = ((gres or {}).get("target") or {}).get("socket_group_id")
    for r in rows:
        arrow = "   <- 当前目标" if r["group"] == target_gid else ""
        L.append("- 组 %s %s · 绑定 %s · DPS %s（武器组 %s）· role=%s · %s%s" % (
            r["group"], r["skill"], r["bind"] or "-", _num(r["dps"]), r["ws"],
            r["role"], r["mark"], arrow))
    L.append("")
    L.append("> 本表每组一行（取该组最高 DPS 行并注明属于哪套武器）；只列组 × 武器组，"
             "不含辅助宝石替换维度。role 与可算性来自结构层判定。")
    L.append("")


def _delta_effect(rec):
    """该变体对目标组是否有影响：Δ≠0 算有影响；Δ 是 None（未决）也算未决。"""
    d = rec.get("target_delta")
    if d is None:
        return "unknown"
    if isinstance(d, dict):
        vals = [v for v in d.values() if v is not None]
        return "effect" if any(abs(float(v)) > 1e-9 for v in vals) else "none"
    return "effect" if abs(float(d)) > 1e-9 else "none"


def _delta_direction_note(rec):
    """Δ 与面板变化方向是否相反。

    规则（通用，不看角色名/BD 类型）：统计该记录 panel_side_effects 里所有**数值型**
    面板变化的符号（升的数量 vs 降的数量，ws1 与 ws2 各计一次）；
    Δ>0 而下降项占多数、或 Δ<0 而上升项占多数 => 方向相反。
    注意：这是**符号多数决**，不是按影响大小加权（例如"护盾 -1088"与"魔力 +42"各算一票）；
    若未来发现误判，需引入字段权重（哪些字段更重要），而不是改这里的计数口径。
    """
    d = rec.get("target_delta")
    if d is None:
        return None
    if isinstance(d, dict):
        vals = [v for v in d.values() if v is not None]
        delta = max((abs(float(v)) for v in vals), default=0.0) * (1 if any(float(v) > 0 for v in vals) else -1)
    else:
        delta = float(d)
    if abs(delta) < 1e-9:
        return None
    side = rec.get("panel_side_effects") or {}
    ups = downs = 0
    for ws in ("ws1", "ws2"):
        for _k, val in (side.get(ws) or {}).items():
            v = val.get("value") if isinstance(val, dict) else val
            if not isinstance(v, (int, float)):
                continue
            if v > 1e-9:
                ups += 1
            elif v < -1e-9:
                downs += 1
    if not (ups or downs):
        return None
    if (delta > 0 and downs > ups) or (delta < 0 and ups > downs):
        return "该 Δ 与上述面板变化方向相反；原因未验证，PoB2 不提供按机制拆 DPS。"
    return None


def _candidate_mods(name):
    """按替换物名取候选池里的全部词缀（复用 marginal_scan 已加载的候选池，不新增读取路径）。

    取不到就返回 None —— 不猜词缀、不用引擎 mod 名兜底。
    """
    if not name:
        return None
    try:
        import marginal_scan as ms
    except Exception:
        return None
    for pool in (getattr(ms, "CAND_EQ", {}) or {}, getattr(ms, "CAND_JW", {}) or {}):
        entry = pool.get(name)
        if entry:
            return entry.get("explicitLines") or []
    return None


def _fmt_target(t):
    """把内部 target 结构转成人类可读表述（不泄漏内部字典）。"""
    if not isinstance(t, dict):
        return str(t)
    gid = t.get("socket_group_id")
    ws = t.get("weapon_set")
    if gid is not None:
        return "组 %s · 武器组 %s" % (gid, ws)
    return "、".join("%s=%s" % (k, v) for k, v in t.items())


def _num(v, nd=2):
    """数值格式化：None -> "—"，否则按 nd 位小数（报告可读性，不改数值本身）。"""
    if v is None:
        return "—"
    try:
        return round(float(v), nd)
    except (TypeError, ValueError):
        return str(v)


def _ws_caveat(res, gres):
    """口径提示：双武器组 / 未计入机制 / 跨武器组联动。只提醒，不改数值、不下结论。

    背景：PoB2 不支持武器组切换（issue #510），双武器组角色上两套武器的效果会合并进
    同一环境计算，得到的 DPS 与游戏内"当前装备"的数不是同一个口径（游戏端是临时切武器）。
    """
    out = []
    st = res.get("structure") or {}
    wsr = st.get("weapon_set_role") or {}
    dual = ("ws1" in wsr) and ("ws2" in wsr)
    bnd = st.get("pob2_computation_boundaries") or {}
    counts = bnd.get("counts") or {}
    missed = (counts.get("false") or 0) + (counts.get("partial") or 0)
    cwl = st.get("cross_weapon_set_links") or {}
    if dual:
        out.append("双武器组口径：PoB2 不支持武器组切换（issue #510），本表 DPS 是两套武器合并进"
                   "同一环境后的计算值，绝对值不可直接与游戏内比较；同一口径下的相对排序可用。")
    if cwl.get("count"):
        out.append("本角色存在 %d 处跨武器组联动（%s），PoB2 算不了这部分，相关数字里不含它。"
                   % (cwl.get("count"), ", ".join(cwl.get("mechanisms") or []) or "机制未列"))
    if missed:
        out.append("另有 %d 个技能组的机制未被 PoB2 完整计入（跨武器组增益不计入，issue #510），"
                   "详见「PoB2 边界提示」节。" % missed)
    pc = st.get("panel_comparability") or {}
    if pc.get("not_directly_comparable"):
        res_txt = "、".join(pc.get("affected_resources") or []) or "目标资源"
        out.append("%s 类数值按当前武器组口径计算（PoB2 不支持武器组切换，issue #510），"
                   "游戏端两套武器组同时在身：不可与游戏内直接比较，同口径可比。" % res_txt)
    unres = counts.get("unresolved") or 0
    if unres:
        names = [e.get("active_skill") for e in (bnd.get("entries") or [])
                 if e.get("computed") is None and e.get("active_skill")]
        out.append("另有 %d 个技能组的机制未被识别（%s），PoB2 是否把它们计入计算环境未验证（不猜）；"
                   "这些组上的数字请当作参考。" % (unres, "、".join(names) or "组名未列"))
    return out


def _render_common_sections(L, res, budget_result=None, cross_result=None, quest_align=None, src_result=None, rune_result=None, chain_result=None, explain_result=None):
    """渲染与「目标是否定位成功」无关的通用节（未定位/需澄清时也该给出）。

    包含: 面板乘区链 / 面板来源构成 / 任务加成喂准情况 / 面板与国服对照。
    """
    if rune_result and rune_result.get("ok"):
        L.append("## 符文 / 灵魂核心（做装）")
        L.append("")
        _rs = rune_result.get("results") or []
        if rune_result.get("measured"):
            _base = rune_result.get("base_dps")
            L.append("- 基线: %s DPS %s ｜ 实测候选 %d 个（每个都真跑了一次 PoB2）" % (
                rune_result.get("base_skill") or "?", _num(_base), len(_rs)))
            _up = [x for x in _rs if (x.get("dps_delta") or 0) > 0]
            if _up:
                L.append("- 换上后 DPS 提升的:")
                for _x in _up[:10]:
                    _pd = _x.get("panel_delta") or {}
                    L.append("  - %s 第%s格: %s → %s（ΔDPS %s%s）" % (
                        _x.get("slot"), _x.get("index"), _x.get("old"), _x.get("new"),
                        _num(_x.get("dps_delta")),
                        ("；面板 " + ", ".join("%s%s" % (k, _num(v)) for k, v in sorted(_pd.items()))) if _pd else ""))
            else:
                L.append("- 没有候选能提升该角色的主输出 DPS（换装实测为 0 或负）")
        else:
            L.append("- 候选 %d 个（未实测）" % len(rune_result.get("variants") or []))
        for _s in (rune_result.get("slots") or [])[:8]:
            _cands = _s.get("candidates") or []
            if not _cands:
                continue
            L.append("  - %s %s（槽位 %s，已插 %d，空 %d，候选 %d）: %s" % (
                _s.get("slot"), _s.get("item"), _s.get("slot_type"),
                len(_s.get("socketed") or []), _s.get("empty", 0), _s.get("candidate_total", 0),
                " / ".join("%s%s" % (c.get("name"), "(限定)" if c.get("limited") else "") for c in _cands[:4])))
        L.append("")
    if chain_result and chain_result.get("ok"):
        L.append("## 面板乘区链（差异出在哪一层）")
        L.append("")
        L.append("- 公式: (base + extra) × (1 + inc/100) × more + total   （CalcDefence.lua:96）")
        L.append("- 用法: 与国服面板不一致时，看是哪一层不同（base 基础 / inc 增减 / more 乘区 / total 总和）")
        _chains = chain_result.get("chains") or {}
        _dets = chain_result.get("details") or {}
        for _fn in ("life", "mana", "spirit", "evasion", "armour", "energyShield"):
            _c = _chains.get(_fn.capitalize()) or _chains.get(_fn)
            if not _c:
                continue
            _det = _dets.get(_fn) or []
            _by = {}
            for _m in _det:
                _k = _m.get("kind") or "其它"
                _by.setdefault(_k, []).append(_m)
            L.append("- %s: base %s · inc %s%% · more %s · total %s ⇒ %s（来源: %s）" % (
                _fn, _num(_c.get("base")), _num(_c.get("inc")), _num(_c.get("more")),
                _num(_c.get("total")), _num(_c.get("result")),
                ", ".join("%s×%d" % (k, len(v)) for k, v in sorted(_by.items()))))
        L.append("")
    if src_result and src_result.get("ok"):
        L.append("## 面板来源构成（PoB2 收到什么、各自来自哪）")
        L.append("")
        _fields = src_result.get("fields") or {}
        for _fn in ("life", "spirit", "mana", "evasion", "armour", "energyShield", "dex", "str", "int"):
            _mods = _fields.get(_fn) or []
            if not _mods:
                continue
            _by = {}
            for _m in _mods:
                _k = _m.get("kind") or "其它"
                _by.setdefault(_k, []).append(_m)
            L.append("- %s: %s" % (_fn, " + ".join(
                "%s×%d" % (k, len(v)) for k, v in sorted(_by.items()))))
        L.append("")
    if quest_align:
        L.append("## 任务加成（quest）喂准情况")
        L.append("")
        if not quest_align.get("ok"):
            L.append("- 未对照（%s）" % (quest_align.get("reason") or "未知原因"))
        else:
            _qa = quest_align.get("counts") or {}
            L.append("- 已匹配并生效 %d 类；PoB2 任务表里没有 %d 类（喂了也不生效）；我们少喂 %d 类" % (
                _qa.get("matched", 0), _qa.get("pob2_missing", 0), _qa.get("we_missing", 0)))
            if quest_align.get("we_missing"):
                for _w in quest_align["we_missing"][:4]:
                    L.append("  - ★ 我们少喂: %s（PoB2 任务: %s）" % (
                        _w.get("pob2_stat"), ", ".join((_w.get("pob2_quests") or [])[:4])))
            if quest_align.get("pob2_missing"):
                for _w in quest_align["pob2_missing"][:6]:
                    L.append("  - PoB2 任务表无此条（喂了也不生效）: %s" % _w.get("key"))
        L.append("")
    L.append("")
    L.append("## 面板与国服对照（PoB2 算出的面板 vs 国服 API 的原始面板）")
    L.append("")
    if not cross_result:
        L.append("- 未做对照（缺国服原始样本，或对照失败）")
    elif not cross_result.get("ok"):
        L.append("- 对照失败（%s）" % (cross_result.get("reason") or "未知原因"))
    else:
        _s1 = (cross_result.get("summaries") or [{}])[0]
        _tot = _s1.get("total", 0)
        _match = _s1.get("match", 0)
        _diff = _s1.get("diff", 0)
        L.append("- 武器组1: 共 %d 个字段，一致 %d，不一致 %d，PoB2 缺失 %d" % (
            _tot, _match, _diff, _s1.get("missing", 0)))
        if cross_result.get("single_weapon_set") is False:
            L.append("- 口径说明: 该角色是双武器组，PoB2 面板是「两套武器合并进同一环境」的值"
                     "（PoB2 issue #510）。但下面多数字段**完全一致**，说明本项对照的口径本身是对齐的，"
                     "因此差异应按真实差异看待，而不是一句「口径不同」带过。")
        if _tot and _match * 2 >= _tot:
            L.append("- 多数字段（%d/%d）完全一致 → 对照口径对齐，下列差异是真实差异：" % (_match, _tot))
        for _x in (cross_result.get("rows") or []):
            if _x.get("weapon_set") != "ws1":
                continue
            if _x.get("status") == "match":
                continue
            L.append("  - %s: 国服 %s · PoB2 %s（Δ %s）" % (
                _x.get("label"), _num(_x.get("cn")), _num(_x.get("pob2")), _num(_x.get("delta"))))
            if _x.get("note"):
                L.append("      归因: %s" % _x.get("note"))
        _qc = cross_result.get("quest_conservation") or []
        _miss = [q for q in _qc if q.get("verdict") == "missing_in_pob2"]
        _cnt = [q for q in _qc if q.get("verdict") == "already_counted"]
        _par = [q for q in _qc if q.get("verdict") == "likely_partial"]
        if _qc:
            L.append("- 任务加成（quest_stats）守恒核对: 已体现 %d 条，疑似未计入 %d 条，疑似部分生效 %d 条，其余 %d 条无法从面板判定" % (
                len(_cnt), len(_miss), len(_par), len(_qc) - len(_cnt) - len(_miss) - len(_par)))
            for _q in _miss[:6]:
                L.append("  - 疑似未计入: %s（该属性 国服 %s · PoB2 %s，差 %s，预期效果 %s）" % (
                    _q.get("line"), _num(_q.get("cn")), _num(_q.get("pob2")),
                    _num(_q.get("gap")), _num(_q.get("effect"))))
            for _q in _par[:6]:
                L.append("  - 疑似部分生效: %s（该属性 国服 %s · PoB2 %s，差 %s，该加成预期效果 %s）" % (
                    _q.get("line"), _num(_q.get("cn")), _num(_q.get("pob2")),
                    _num(_q.get("gap")), _num(_q.get("effect"))))
            if _cnt:
                L.append("  - 已体现（PoB2 侧另有等值来源，如天赋）: %s" % ", ".join(
                    (q.get("line") or "") for q in _cnt[:6]))
        if _s1.get("diff") == 0 and _s1.get("missing") == 0:
            L.append("- 结论: 面板字段与国服逐项一致。")
        else:
            L.append("- 结论: %d 个字段与国服不一致 —— 属于已识别的口径/数据差异，"
                     "未做修正（按「不追、勿修」原则标注，不掩盖）。" % _diff)
    L.append("")


def build_goal_report(res, gres, summary, budget_result=None, cross_result=None, quest_align=None, src_result=None, rune_result=None, chain_result=None, explain_result=None):
    """按用户目标计算模式：目标定位 -> 当前值 -> 定向扫描 Top N -> 面板副作用 -> PoB2 边界。

    结构层自动判定（main_damage_skill / weapon_set_role / archetype）降为附录，
    标注"内部参考，不构成结论"——用户是 BD 权威，工具不猜结构。
    """
    L = []
    if explain_result and explain_result.get("ok"):
        _ex = explain_result
        _ts = _ex.get("top_skill") or {}
        L.append("## 这个角色的 DPS 靠什么（准确解释）")
        L.append("")
        if _ts:
            L.append("- DPS 最高的技能: %s（组%s · 武器组%s）DPS %s" % (
                _ts.get("skill"), _ts.get("group"), _ts.get("weapon_set"), _num(_ts.get("dps"))))
        _ch = _ex.get("chains") or {}
        for _ck in ("TotalDPS", "Speed", "CritChance"):
            _cv = _ch.get(_ck) or []
            if _cv:
                L.append("- %s（PoB2 mainOutput 口径）: %s" % (_ck, "  →  ".join(_cv)))
        if _ex.get("scaling"):
            L.append("- 增伤驱动: %s" % ", ".join(_ex.get("scaling") or []))
        _co = _ex.get("contributions") or {}
        if _co.get("ok"):
            _items = [i for i in (_co.get("items") or []) if (i.get("delta_dps") or 0) != 0]
            _items.sort(key=lambda i: (i.get("delta_dps") or 0))
            if _items:
                L.append("- 各技能组对主输出的贡献（消融实测，负值=移除后掉多少）:")
                for _it in _items[:8]:
                    L.append("  - %s: ΔDPS %s" % (_it.get("skill"), _num(_it.get("delta_dps"))))
        L.append("")

    L += ["# BD 报告（按用户目标计算）", "", "## 目标定位", ""]
    L.append("- 用户目标: %s" % gres.get("goal"))
    if not gres.get("ok"):
        L.append("- 定位结果: 未定位（%s）" % (gres.get("unresolved_reason") or gres.get("reason")))
        if gres.get("kind") == "unsupported_by_pob2":
            L.append("- PoB2 边界: %s" % gres.get("unresolved_reason"))
        if gres.get("question"):
            L.append("- 澄清: %s" % gres["question"])
        for c in (gres.get("candidates") or []):
            if c.get("socket_group_id") is not None:
                L.append("  - 组 %s %s（绑定 %s，当前 DPS=%s）" % (
                    c.get("socket_group_id"), c.get("active_skill"),
                    c.get("bound_weapon_set"), c.get("current_dps")))
        L.append("")
        L.append("- 未执行定向扫描（目标未定位，不猜）。")
        L.append("")
        _render_intent(L, res, gres)
        _render_output_source_audit(L, res)
        _render_group_table(L, res, gres)
        return "\n".join(L)
    if gres.get("needs_clarification"):
        L.append("- 定位结果: 多候选（confidence=low），请用户选择，不自动选：")
        for c in (gres.get("candidates") or []):
            if c.get("socket_group_id") is not None:
                L.append("  - 组 %s %s（绑定 %s，当前 DPS=%s）" % (
                    c.get("socket_group_id"), c.get("active_skill"),
                    c.get("bound_weapon_set"), c.get("current_dps")))
            else:
                L.append("  - %s（%s，ws1=%s ws2=%s）" % (
                    c.get("stat_key"), c.get("panel_field"), c.get("ws1_value"), c.get("ws2_value")))
        L.append("- 澄清: %s" % gres.get("question"))
        L.append("")
        _render_intent(L, res, gres)
        _render_output_source_audit(L, res)
        _render_group_table(L, res, gres)
        return "\n".join(L)
    t = gres["target"]
    caveats = _ws_caveat(res, gres)
    if gres["kind"] == "skill_dps":
        L.append("- 定位: skill_dps -> 组 %s（%s，绑定 %s），confidence=%s" % (
            t["socket_group_id"], t["active_skill"], t["bound_weapon_set"], gres["confidence"]))
        L.append("- 当前值: 组 %s DPS = %s（武器组 %s）" % (
            t["socket_group_id"], _num(gres.get("baseline")), t.get("current_dps_weapon_set")))
        # 四元组（每次命中/暴击）：只在目标组就是结构层主输出组时给，
        # 缺失就不显示 —— 不用 DPS 反推。
        _quad = ((res.get("structure") or {}).get("main_damage_skill") or {}).get("dps_quadruple") or {}
        _main_gid = ((res.get("structure") or {}).get("main_damage_skill") or {}).get("socket_group_id")
        if _quad.get("avgHit") is not None and _quad.get("crit") is not None and _main_gid == t["socket_group_id"]:
            L.append("- 每次命中 %s · 暴击 %s%%" % (_num(_quad.get("avgHit")), _num(_quad.get("crit"))))
        for c in caveats:
            L.append("- 口径提示: %s" % c)
    else:
        L.append("- 定位: panel_stat -> %s（%s），confidence=%s" % (
            t["stat_key"], t["panel_field"], gres["confidence"]))
        L.append("- 当前值: ws1=%s ws2=%s" % (
            _num((gres.get("baseline") or {}).get("ws1")),
            _num((gres.get("baseline") or {}).get("ws2"))))
        for c in caveats:
            L.append("- 口径提示: %s" % c)
    L.append("")
    _render_intent(L, res, gres)
    _render_output_source_audit(L, res)
    _render_output_source_contributions(L, res)
    _render_group_table(L, res, gres)
    # Top N 只列"对目标组有影响"的候选（Δ≠0）；Δ=0 的另计一句，避免它们挤占位置。
    _eff = [r for r in gres["records"] if _delta_effect(r) == "effect"]
    _none = [r for r in gres["records"] if _delta_effect(r) == "none"]
    _unknown = [r for r in gres["records"] if _delta_effect(r) == "unknown"]
    _scanned = gres.get("scanned") or len(gres["records"])
    # 数字链闭合：总数 = 有影响 + Δ=0 无影响 + 未决 + 变化更小未列出
    _rest = max(0, _scanned - len(_eff) - len(_none) - len(_unknown))
    L.append("## 定向扫描 Top %d / 共 %d 个候选" % (len(_eff), _scanned))
    L.append("")
    L.append("> 共 %d 个候选：%d 个对目标组有影响，%d 个 Δ=0 无影响（跨武器组 / 无机制影响），"
             "%d 个变化更小未列出（**最差情况未列出**，换错可能比这里显示的更差）。" % (
                 _scanned, len(_eff), len(_none), _rest))
    if _unknown:
        L.append("> 另有 %d 个候选未决（变体产物缺失），未逐条列出。" % len(_unknown))
    L.append("")
    if not _eff:
        L.append("- 无对目标组有影响的变体（全部候选 Δ=0 或未决）")
    for rec in _eff:
        d = rec.get("target_delta")
        if isinstance(d, dict):
            ds = "ws1=%s ws2=%s" % (_num(d.get("ws1")), _num(d.get("ws2")))
        else:
            ds = str(_num(d))
        L.append("- %s | %s -> %s | 目标 %s | Δ %s | conf=%s" % (
            rec.get("variant_id"), rec.get("original"), rec.get("replacement"),
            _fmt_target(rec.get("target")), ds, rec.get("confidence")))
        if rec.get("unresolved_reason"):
            L.append("    - 未决: %s" % rec["unresolved_reason"])
        side = rec.get("panel_side_effects") or {}
        _base_panels = (res.get("panels") or {})
        # Δ=0 的解释（弱解释，只用已有字段，不猜原因）：面板无变化 = 对该组完全没有影响；
        # 面板有变化 = 只改了面板数值，对该组 DPS 无影响。
        if isinstance(d, dict):
            _vals = [v for v in d.values() if v is not None]
            _delta_zero = (not _vals) or all(abs(float(v)) < 1e-9 for v in _vals)
        else:
            _delta_zero = d is not None and abs(float(d)) < 1e-9
        if _delta_zero:
            # 注意：side 的外层恒有 ws1/ws2 两个键，要看内层是否真有变化
            _changed = any((side.get(ws) or {}) for ws in ("ws1", "ws2"))
            if not _changed:
                L.append("    - 说明: 该变体未改变任何面板数值，对该组 DPS 无影响")
            else:
                L.append("    - 说明: 该变体只改变了面板数值，对该组 DPS 无影响")
        for ws in ("ws1", "ws2"):
            sd = side.get(ws) or {}
            if sd:
                parts = []
                _base = _base_panels.get(ws) or {}
                for k, val in sorted(sd.items()):
                    _v = val.get("value") if isinstance(val, dict) else val
                    _b = _base.get(k)
                    _txt = "%s=%s" % (k, _v)
                    if _b is not None and isinstance(_v, (int, float)):
                        try:
                            _txt += "（基准 %s -> %s）" % (_num(_b), _num(float(_b) + float(_v)))
                        except (TypeError, ValueError):
                            pass
                    if isinstance(val, dict) and val.get("known_deviation"):
                        _txt += "（%s）" % val.get("note")
                    parts.append(_txt)
                L.append("    - %s 面板副作用: %s" % (ws, ", ".join(parts)))
        if rec.get("pob2_boundary_note"):
            L.append("    - PoB2 边界: %s" % rec["pob2_boundary_note"])
        # Δ≠0 的记录：并列列出「替换物词缀 + 面板变化 + Δ」三样事实，并说明因果边界。
        # 措辞只用事实词（并列 / 同时出现 / 相关），不写因果。
        if not _delta_zero:
            _mods = _candidate_mods(rec.get("replacement"))
            if _mods:
                L.append("    - 替换物词缀: %s" % "; ".join(str(x) for x in _mods))
                L.append("    - 说明: 以上为替换物全部词缀；其中哪些贡献了 Δ，PoB2 不提供拆分。")
            L.append("    - 说明: Δ 与上述面板变化同时出现；PoB2 不提供按词缀拆 DPS，"
                     "此处为并列事实而非因果拆解。")
            _dir_note = _delta_direction_note(rec)
            if _dir_note:
                L.append("    - 说明: %s" % _dir_note)
    L.append("")
    L.append("> 注：dex/life/fireResist 的差值含 PoB2 已知偏差，仅供参考，不代表真实变化。")
    L.append("")
    L.append("## PoB2 边界提示")
    L.append("")
    notes = sorted({r["pob2_boundary_note"] for r in gres["records"] if r.get("pob2_boundary_note")})
    if not notes:
        if caveats:
            L.append("- （本目标的变体记录未附边界注释；本角色的口径提示见「目标定位」节）")
        else:
            L.append("- （本目标无跨武器组边界问题；数值只来自 PoB2，不猜）")
    for n in notes:
        L.append("- %s" % n)
    _render_ladder_compare(L, res)
    _gates = res.get("gates") or {}
    L.append("## 闸门状态")
    L.append("")
    L.append("- allPass: %s | ok: %s" % (_gates.get("allPass"), _gates.get("ok")))
    for _gate in _gates.get("gates") or []:
        L.append("- %s %s: %s" % (_gate.get("gate"), _gate.get("name"),
                                 "PASS" if _gate.get("pass") else "FAIL"))
    L.append("")


    _render_narrative(L, res)
    _render_market_boundary(L)
    if budget_result:
        L.append("## 属性收益求解（哪个候选最能提高目标属性，代价是什么）")
        L.append("")
        if not budget_result.get("ok"):
            L.append("- 未求解（%s）" % (budget_result.get("reason") or "未知原因"))
        else:
            _b = budget_result.get("target") or {}
            L.append("- 目标属性: %s（%s）｜考察候选 %s 个" % (
                _b.get("label"), _b.get("field"), budget_result.get("variants_considered")))
            if budget_result.get("skipped_foreign_variants"):
                L.append("- 已跳过 %d 个属于别的角色的变体产物（变体目录名不含角色标识）" %
                         budget_result.get("skipped_foreign_variants"))
            _sb = budget_result.get("single_best") or []
            if _sb:
                L.append("- 单件最优（按该属性增益排序）:")
                for _s in _sb:
                    _pd = _s.get("panel_delta") or {}
                    _cost = ", ".join("%s%s" % (k, _num(v)) for k, v in sorted(_pd.items())
                                     if k != _b.get("field"))
                    L.append("  - %s · 该属性 %s%s · DPS Δ %s" % (
                        _s.get("id"), _b.get("label"), _num(_s.get("target_delta")),
                        _num(_s.get("dps_delta"))))
                    if _cost:
                        L.append("      代价: %s" % _cost)
            else:
                L.append("- 单件最优: 无候选能提高该属性（换这些装备不会带来该属性收益）")
            _cb = budget_result.get("combos") or []
            if _cb:
                _skipped = budget_result.get("combos_skipped_same_slot")
                L.append("- 两件组合候选（只列组合，不估收益）:")
                if _skipped:
                    L.append("  （已排除 %d 个同槽位组合 —— 同时换两件同部位的装备没有意义）" % _skipped)
                for _c in _cb:
                    L.append("  - %s · 该属性合计 %s" % (
                        " + ".join(_c.get("items") or []), _num(_c.get("target_delta"))))
                    _v = _c.get("verified_result") or {}
                    if _v.get("ok"):
                        L.append("      实跑精确值: DPS Δ %s（精确）· %s %s" % (
                            _num(_v.get("exact_dps_delta")),
                            _b.get("label"), _num((_v.get("panel_delta") or {}).get(_b.get("field")))))
                    elif _v:
                        L.append("      实跑失败: %s" % (_v.get("reason") or "未知原因"))
                    else:
                        L.append("      未实跑（未验证）")
            for _a in (budget_result.get("assumptions") or []):
                L.append("- 假设: %s" % _a)
            L.append("")
    if rune_result and rune_result.get("ok"):
        L.append("## 符文 / 灵魂核心（做装）")
        L.append("")
        _rs = rune_result.get("results") or []
        if rune_result.get("measured"):
            _base = rune_result.get("base_dps")
            L.append("- 基线: %s DPS %s ｜ 实测候选 %d 个（每个都真跑了一次 PoB2）" % (
                rune_result.get("base_skill") or "?", _num(_base), len(_rs)))
            _up = [x for x in _rs if (x.get("dps_delta") or 0) > 0]
            if _up:
                L.append("- 换上后 DPS 提升的:")
                for _x in _up[:10]:
                    _pd = _x.get("panel_delta") or {}
                    L.append("  - %s 第%s格: %s → %s（ΔDPS %s%s）" % (
                        _x.get("slot"), _x.get("index"), _x.get("old"), _x.get("new"),
                        _num(_x.get("dps_delta")),
                        ("；面板 " + ", ".join("%s%s" % (k, _num(v)) for k, v in sorted(_pd.items()))) if _pd else ""))
            else:
                L.append("- 没有候选能提升该角色的主输出 DPS（换装实测为 0 或负）")
        else:
            L.append("- 候选 %d 个（未实测）" % len(rune_result.get("variants") or []))
        for _s in (rune_result.get("slots") or [])[:8]:
            _cands = _s.get("candidates") or []
            if not _cands:
                continue
            L.append("  - %s %s（槽位 %s，已插 %d，空 %d，候选 %d）: %s" % (
                _s.get("slot"), _s.get("item"), _s.get("slot_type"),
                len(_s.get("socketed") or []), _s.get("empty", 0), _s.get("candidate_total", 0),
                " / ".join("%s%s" % (c.get("name"), "(限定)" if c.get("limited") else "") for c in _cands[:4])))
        L.append("")
    _render_facts_and_swap(L, res)
    _render_layer3(L, res)


    _cand = res.get("improvement_candidates") or {}
    L.append("## 边际收益 Top 10（带归因）")
    L.append("")
    if not _cand.get("scanned"):
        L.append("- 未扫描（records_full.jsonl 缺失）—— 本次端到端验收未跑扫描，不视为失败")
    else:
        _rows = []
        for _kind, _roles in (_cand.get("groups") or {}).items():
            for _role, _recs in _roles.items():
                for _r in _recs:
                    if (_r.get("effectKind") or "") == "no_effect":
                        continue
                    _rows.append(_r)
        _rows.sort(key=lambda r: -(r.get("affectedDeltaDps") or 0))
        for _r in _rows[:10]:
            L.append("- %s | %s -> %s | affectedRole=%s group=%s ws=%s | %s | Δ=%s | conf=%s" % (
                _r.get("id"), _r.get("original"), _r.get("replacement"), _r.get("affectedRole"),
                _r.get("affectedGroupId"), _r.get("affectedWeaponSet"), _r.get("effectKind"),
                _r.get("affectedDeltaDps"), _r.get("confidence")))
    L.append("")
    _render_variant_changes(L, res)
    _par = res.get("pareto") or {}
    L.append("## Pareto 前沿（带归因）")
    L.append("")
    if not _par.get("scanned"):
        L.append("- 未扫描（pareto.json 缺失）—— 本次端到端验收未跑扫描，不视为失败")
    else:
        for _name in ("combo_surv", "combo_dps"):
            _c = (_par.get("combos") or {}).get(_name)
            if not _c:
                continue
            L.append("### %s | ΔDPS=%s | 生存=%s" % (_name, _c.get("deltaDps"), _c.get("survivalTotal")))
            for _it in _c.get("contributions") or []:
                L.append("- %s | affectedRole=%s group=%s ws=%s | %s | Δ=%s" % (
                    _it.get("id"), _it.get("affectedRole"), _it.get("affectedGroupId"),
                    _it.get("affectedWeaponSet"), _it.get("effectKind"), _it.get("affectedDeltaDps")))
    L.append("")


    if chain_result and chain_result.get("ok"):
        L.append("## 面板乘区链（差异出在哪一层）")
        L.append("")
        L.append("- 公式: (base + extra) × (1 + inc/100) × more + total   （CalcDefence.lua:96）")
        L.append("- 用法: 与国服面板不一致时，看是哪一层不同（base 基础 / inc 增减 / more 乘区 / total 总和）")
        _chains = chain_result.get("chains") or {}
        _dets = chain_result.get("details") or {}
        for _fn in ("life", "mana", "spirit", "evasion", "armour", "energyShield"):
            _c = _chains.get(_fn.capitalize()) or _chains.get(_fn)
            if not _c:
                continue
            _det = _dets.get(_fn) or []
            _by = {}
            for _m in _det:
                _k = _m.get("kind") or "其它"
                _by.setdefault(_k, []).append(_m)
            L.append("- %s: base %s · inc %s%% · more %s · total %s ⇒ %s（来源: %s）" % (
                _fn, _num(_c.get("base")), _num(_c.get("inc")), _num(_c.get("more")),
                _num(_c.get("total")), _num(_c.get("result")),
                ", ".join("%s×%d" % (k, len(v)) for k, v in sorted(_by.items()))))
        L.append("")
    if src_result and src_result.get("ok"):
        L.append("## 面板来源构成（PoB2 收到什么、各自来自哪）")
        L.append("")
        _fields = src_result.get("fields") or {}
        for _fn in ("life", "spirit", "mana", "evasion", "armour", "energyShield", "dex", "str", "int"):
            _mods = _fields.get(_fn) or []
            if not _mods:
                continue
            _by = {}
            for _m in _mods:
                _k = _m.get("kind") or "其它"
                _by.setdefault(_k, []).append(_m)
            L.append("- %s: %s" % (_fn, " + ".join(
                "%s×%d" % (k, len(v)) for k, v in sorted(_by.items()))))
        L.append("")
    if quest_align:
        L.append("## 任务加成（quest）喂准情况")
        L.append("")
        if not quest_align.get("ok"):
            L.append("- 未对照（%s）" % (quest_align.get("reason") or "未知原因"))
        else:
            _qa = quest_align.get("counts") or {}
            L.append("- 已匹配并生效 %d 类；PoB2 任务表里没有 %d 类（喂了也不生效）；我们少喂 %d 类" % (
                _qa.get("matched", 0), _qa.get("pob2_missing", 0), _qa.get("we_missing", 0)))
            if quest_align.get("we_missing"):
                for _w in quest_align["we_missing"][:4]:
                    L.append("  - ★ 我们少喂: %s（PoB2 任务: %s）" % (
                        _w.get("pob2_stat"), ", ".join((_w.get("pob2_quests") or [])[:4])))
            if quest_align.get("pob2_missing"):
                for _w in quest_align["pob2_missing"][:6]:
                    L.append("  - PoB2 任务表无此条（喂了也不生效）: %s" % _w.get("key"))
        L.append("")
    L.append("")
    L.append("## 面板与国服对照（PoB2 算出的面板 vs 国服 API 的原始面板）")
    L.append("")
    if not cross_result:
        L.append("- 未做对照（缺国服原始样本，或对照失败）")
    elif not cross_result.get("ok"):
        L.append("- 对照失败（%s）" % (cross_result.get("reason") or "未知原因"))
    else:
        _s1 = (cross_result.get("summaries") or [{}])[0]
        _tot = _s1.get("total", 0)
        _match = _s1.get("match", 0)
        _diff = _s1.get("diff", 0)
        L.append("- 武器组1: 共 %d 个字段，一致 %d，不一致 %d，PoB2 缺失 %d" % (
            _tot, _match, _diff, _s1.get("missing", 0)))
        if cross_result.get("single_weapon_set") is False:
            L.append("- 口径说明: 该角色是双武器组，PoB2 面板是「两套武器合并进同一环境」的值"
                     "（PoB2 issue #510）。但下面多数字段**完全一致**，说明本项对照的口径本身是对齐的，"
                     "因此差异应按真实差异看待，而不是一句「口径不同」带过。")
        if _tot and _match * 2 >= _tot:
            L.append("- 多数字段（%d/%d）完全一致 → 对照口径对齐，下列差异是真实差异：" % (_match, _tot))
        for _x in (cross_result.get("rows") or []):
            if _x.get("weapon_set") != "ws1":
                continue
            if _x.get("status") == "match":
                continue
            L.append("  - %s: 国服 %s · PoB2 %s（Δ %s）" % (
                _x.get("label"), _num(_x.get("cn")), _num(_x.get("pob2")), _num(_x.get("delta"))))
            if _x.get("note"):
                L.append("      归因: %s" % _x.get("note"))
        _qc = cross_result.get("quest_conservation") or []
        _miss = [q for q in _qc if q.get("verdict") == "missing_in_pob2"]
        _cnt = [q for q in _qc if q.get("verdict") == "already_counted"]
        _par = [q for q in _qc if q.get("verdict") == "likely_partial"]
        if _qc:
            L.append("- 任务加成（quest_stats）守恒核对: 已体现 %d 条，疑似未计入 %d 条，疑似部分生效 %d 条，其余 %d 条无法从面板判定" % (
                len(_cnt), len(_miss), len(_par), len(_qc) - len(_cnt) - len(_miss) - len(_par)))
            for _q in _miss[:6]:
                L.append("  - 疑似未计入: %s（该属性 国服 %s · PoB2 %s，差 %s，预期效果 %s）" % (
                    _q.get("line"), _num(_q.get("cn")), _num(_q.get("pob2")),
                    _num(_q.get("gap")), _num(_q.get("effect"))))
            for _q in _par[:6]:
                L.append("  - 疑似部分生效: %s（该属性 国服 %s · PoB2 %s，差 %s，该加成预期效果 %s）" % (
                    _q.get("line"), _num(_q.get("cn")), _num(_q.get("pob2")),
                    _num(_q.get("gap")), _num(_q.get("effect"))))
            if _cnt:
                L.append("  - 已体现（PoB2 侧另有等值来源，如天赋）: %s" % ", ".join(
                    (q.get("line") or "") for q in _cnt[:6]))
        if _s1.get("diff") == 0 and _s1.get("missing") == 0:
            L.append("- 结论: 面板字段与国服逐项一致。")
        else:
            L.append("- 结论: %d 个字段与国服不一致 —— 属于已识别的口径/数据差异，"
                     "未做修正（按「不追、勿修」原则标注，不掩盖）。" % _diff)
    L.append("")
    L.append("## 参考信息（工具自动判定，仅供交叉核对，不构成 BD 结论）")
    L.append("")
    L.append("### 主输出四元组")
    L.append("")
    _m = res["structure"]["main_damage_skill"]
    _quad = dict(_m.get("dps_quadruple") or {})
    _quad["dps"] = _m.get("dps")
    L.append("- %s（%s）" % (fmt_quad(_quad), _m.get("skill_name")))
    L.append("- 口径规则: `%s` | confidence: %s" % (_m.get("rule"), _m.get("confidence")))
    L.append("")
    L.append("### 技能组 role 分布（%d 组）" % summary.get("group_count", 0))
    L.append("")
    for _role, _n in sorted((summary.get("role_distribution") or {}).items(), key=lambda x: -x[1]):
        L.append("- %s: %d" % (_role, _n))
    L.append("")
    L.append("### archetype")
    L.append("")
    L.append("- primary_tag: %s（规则: %s）" % (summary.get("archetype"), summary.get("archetype_rule")))
    L.append("")
    L.append("### weapon_set_role")
    L.append("")
    _wsr = summary.get("weapon_set_role") or {}
    for _ws in ("ws1", "ws2"):
        _w = _wsr.get(_ws) or {}
        L.append("- %s: %s（confidence=%s）" % (_ws, _w.get("role"), _w.get("confidence")))
    L.append("")
    L.append("## 机制依赖")
    L.append("")
    for _t in summary.get("mechanic_dependencies") or []:
        L.append("- %s" % _t)
    L.append("")
    L.append("## unresolved 项")
    L.append("")
    _un = summary.get("unresolved") or []
    if not _un:
        L.append("- （无）")
    for _u in _un:
        L.append("- %s: %s" % (_u.get("type"), _u.get("reason") or _u.get("description") or ""))
    L.append("")
    L.append("## 四条已知偏差（归属 PoB2，不追、勿修）")
    L.append("")
    for _d in res.get("deviations") or []:
        L.append("- %s（%s）| 国服 %s | PoB2 %s | Δ %s" % (_d.get("label"), _d.get("key"),
                 _d.get("cn"), _d.get("pob2"), _d.get("delta")))
    L.append("")


    L.append("## 附录：结构层自动判定（内部参考，不构成结论）")
    L.append("")
    m = res["structure"]["main_damage_skill"]
    L.append("- main_damage_skill: 组 %s（%s）" % (m.get("socket_group_id"), m.get("skill_name")))
    L.append("- 以上为工具自动判定，仅供交叉核对；BD 结构以用户目标为准，工具不猜。")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--char", default=None, help="char_data.json 路径（跑完整链）")
    ap.add_argument("--share", default=None, help="WeGame share_code（走转换器后再跑完整链）")
    ap.add_argument("--samples", default=None,
                    help="抓取到的样本放在哪（目录名或绝对路径；默认 samples/<当前角色>）")
    ap.add_argument("--data-dir", default=None, help="已有产物目录（复用，不跑管线）")
    ap.add_argument("--scan-dir", default=None, help="扫描产物目录（默认 poe2/data/scan）")
    ap.add_argument("--out", default=None, help="报告输出路径（默认 poe2/bd_report.md）")
    ap.add_argument("--goal", default=None, help="用户目标（目标驱动模式：定位 -> 定向扫描 -> 按目标排序）")
    ap.add_argument("--scan-reuse", action="store_true", help="目标模式下复用已有变体产物（不重跑管线）")
    ap.add_argument("--no-ablation", action="store_true",
                    help="跳过『输出源贡献度（消融法）』—— 它要逐组重跑 PoB2（每个角色约 6 分钟）；"
                         "变体产物会缓存，同角色第二次生成报告会很快")
    ap.add_argument("--target-field", default=None,
                    help="目标属性（spirit/mana/life/energyShield/evasion/armour）：求最能提高该属性的候选组合")
    ap.add_argument("--verify-combos", type=int, default=0,
                    help="对前 N 个组合真的跑 PoB2 出精确值（每个组合都要跑一次 PoB2，较慢）")
    a = ap.parse_args()
    global SKIP_ABLATION
    SKIP_ABLATION = a.no_ablation

    if a.data_dir:
        res = api.analyze_character(None, out_dir=a.data_dir, reuse=True)
        # ★ BD 形态对照（★ 缺快照不阻塞后续计算）
        try:
            res["ladder_compare"] = api.compare_build_to_ladder()
        except Exception as _e:
            res["ladder_compare"] = {"ok": False, "reason": str(_e)[:80]}
    elif a.char:
        res = api.analyze_character(a.char)
    elif a.share:
        import subprocess
        _sdir = a.samples
        if not _sdir:
            try:
                import test_paths as _tp
                _sdir = _tp.current_role_name() or "poe2-cn-wegame-1.0"
            except Exception:
                _sdir = "poe2-cn-wegame-1.0"
        rr = _proc.run([sys.executable, str(HERE / "pipeline_formal.py"), a.share,
                            "--samples", str(_sdir)],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(rr.stdout or "")  # 转发转换器进度（步骤 1~8）
        if rr.returncode != 0:
            print("转换器失败(exit=%s): %s" % (rr.returncode, (rr.stdout or "")[-300:]))
            return 2
        res = api.analyze_character(DATA / "char_data.json")
    else:
        res = api.analyze_character(DATA / "char_data.json")

    if not res.get("ok"):
        print("端到端拒绝: %s" % res.get("reason"))
        return 2

    # 扫描目录：显式 --scan-dir 优先；否则 <data_dir>/scan 存在才用；都没有 -> 未扫描（降级标注）
    scan_dir = None
    if a.scan_dir:
        scan_dir = Path(a.scan_dir)
    elif (Path(res["data_dir"]) / "scan").is_dir():
        scan_dir = Path(res["data_dir"]) / "scan"
    # scan_dir=None 时指向 <data_dir>/scan（通常不存在）-> 降级"未扫描"，不回落到当前角色记录
    sd = str(scan_dir) if scan_dir else str(Path(res["data_dir"]) / "scan")
    # 事实层产物（机制/梯度/缺口/换装）—— 缺就补跑，报告要完整
    _ensure_facts(res["data_dir"])
    cand = api.get_improvement_candidates(sd)
    res["variant_records"] = api.get_variant_records(sd)
    par = api.get_pareto(sd)
    # 目标模式也要用边际收益与 Pareto（★ 普通模式走参数，★ 这里放进 res 供两边共用）
    res["improvement_candidates"] = cand
    res["pareto"] = par
    summary = api.get_structure_summary(Path(res["data_dir"]) / "build_structure.json")
    if a.goal:
        gres = api.scan_for_goal(a.goal, reuse=a.scan_reuse)
        gres["goal"] = a.goal
        budget_result = None
        if a.target_field:
            try:
                budget_result = api.solve_attribute(a.target_field)
                if a.verify_combos:
                    _verified = []
                    for _c in (budget_result.get("combos") or [])[:a.verify_combos]:
                        try:
                            _v = api.verify_combination(_c.get("items") or [])
                        except Exception as e:
                            _v = {"ok": False, "reason": str(e)[:160]}
                        _c["verified_result"] = _v
                        if _v.get("ok"):
                            _verified.append(_v)
                    budget_result["verified_count"] = len(_verified)
            except Exception as e:
                budget_result = {"ok": False, "reason": str(e)[:160]}
        try:
            cross_result = api.crosscheck_panel()
        except Exception as e:
            cross_result = {"ok": False, "reason": str(e)[:160]}
        try:
            quest_align = api.quest_alignment()
        except Exception as e:
            quest_align = {"ok": False, "reason": str(e)[:160]}
        try:
            src_result = api.get_resource_sources()
        except Exception as e:
            src_result = {"ok": False, "reason": str(e)[:160]}
        try:
            rune_result = api.rune_swaps(target="dps", top_n=2, max_slots=4, reuse=a.scan_reuse)
        except Exception as e:
            rune_result = {"ok": False, "reason": str(e)[:160]}
        try:
            chain_result = api.get_resource_chains()
        except Exception as e:
            chain_result = {"ok": False, "reason": str(e)[:160]}
        try:
            explain_result = api.explain_build()
        except Exception as e:
            explain_result = {"ok": False, "reason": str(e)[:160]}
        report = build_goal_report(res, gres, summary, budget_result, cross_result, quest_align, src_result, rune_result, chain_result, explain_result)
        # 数字溯源小节（J4-6）：报告数字 -> 产物文件与字段路径
        _trace = build_trace_section(report, res.get("data_dir"))
        res["trace_rows"] = _trace
        if _trace:
            report = report.rstrip() + chr(10) * 2 + _trace_lines(res)
        out = Path(a.out) if a.out else (HERE / "bd_report.md")
        out.write_text(report, encoding="utf-8")
        print("bd_report.md（按用户目标计算）已写出: %s" % out)
        if not gres.get("ok"):
            print("目标未定位（合法结果，不猜）: %s" % (gres.get("unresolved_reason") or gres.get("reason")))
        elif gres.get("needs_clarification"):
            print("目标多候选，待用户澄清（不自动选）")
        else:
            print("目标定位: %s -> %s | 扫描 %d 条按目标排序" % (
                a.goal, gres["kind"], len(gres["records"])))
        return 0
    report = build_report(res, cand, par, summary)
    # 数字溯源小节（J4-6）：报告数字 -> 产物文件与字段路径
    _trace = build_trace_section(report, res.get("data_dir"))
    res["trace_rows"] = _trace
    if _trace:
        report = report.rstrip() + chr(10) * 2 + _trace_lines(res)
    out = Path(a.out) if a.out else (HERE / "bd_report.md")
    out.write_text(report, encoding="utf-8")
    print("bd_report.md 已写出: %s" % out)
    mq = dict(res["structure"]["main_damage_skill"].get("dps_quadruple") or {})
    mq["dps"] = res["structure"]["main_damage_skill"].get("dps")
    print("主输出口径: %s" % fmt_quad(mq))
    return 0


if __name__ == "__main__":
    sys.exit(main())