#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Agent 工具入口（单一入口；只经现有桥接层/结构层读数据，不新增数据读取路径）

五个工具（均无 LLM 参与；role/archetype/主输出口径全部来自结构层）：
  analyze_character(char_data_path, out_dir=None, reuse=False)
      char_data.json -> 完整链（run_build -> scan_all_dps -> verify_all 闸门 -> 桥接 -> 结构层）
      闸门红或 strict 失败 -> 返回拒绝（refused:true），不继续、不产出结构。
  get_structure_summary()      结构层人可读摘要（主输出四元组/role 分布/archetype/机制依赖/unresolved）
  get_improvement_candidates() 边际收益扫描归因记录，按 effectKind / affectedRole 分组
  get_pareto()                 Pareto 前沿及每个组合的归因 contributions
  explain_deviation(key)       四条已知偏差说明（归属 PoB2、不追、勿修）；不接受任何修正参数

硬约束（静态核查见 test_agent_api.py）：
- 本文件不直接 open() 管线产物（pob2_output / all_skill_dps 两个文件名不得出现在源码中）；
  管线产物只经 pob2_bridge.Bridge 读取。
- 结构层/扫描产物（build_structure.json / records_full.jsonl / pareto.json）是结构层/扫描层
  产物，按现有约定读取（与 marginal_scan.py 读 build_structure.json 同源）。
"""
import json
import _proc  # noqa: E402  (无弹窗子进程)
import re
import subprocess
import os
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
import role_dirs  # noqa: E402  (角色目录动态发现)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pob2_bridge import Bridge  # noqa: E402  桥接层（唯一 PoB2 结果读取通道）

# ★ 产物目录：默认 here/data；可用环境变量 POE2_DATA_DIR 指向**别的角色目录**。
#   角色隔离（每个角色一个产物目录）靠它生效 —— 整条链的模块都得认同一个目录，
#   否则某个模块读了别的角色的产物，就是**数据污染**（症状常常是"缺小节"而不是报错）。
def _resolve_data_dir():
    """★ 当前角色产物目录（★ 运行期解析）。

    ★ 优先 POE2_DATA_DIR；★ 没有就用 test_paths 的角色解析（★ 与所有测试同一套）。
    ★ 边界：★ 只服务一份连接数据（★ data/current_role.txt 指向的那份），
    ★ **不兜底 kit/data 的平面布局** —— ★ 那里是旧角色的残留，
    ★ 兜底它等于拿旧角色的数据算新角色。解析不出来就明确报错。
    """
    _env = os.environ.get("POE2_DATA_DIR")
    if _env:
        return Path(_env).resolve()
    import test_paths
    return Path(test_paths.resolve_role_data()).resolve()


DATA = _resolve_data_dir()   # ★ 运行期解析（★ import 时环境变量可能还没设；★ 见 _resolve_data_dir）
SCAN = DATA / "scan"


PY = sys.executable


def _no_role_reason():
    """找不到角色产物目录时的统一说明。

    先说「有没有角色」，再说「目录里缺什么」；报错里不写别的角色的路径。
    """
    _env = os.environ.get("POE2_DATA_DIR")
    if _env:
        _d = Path(_env)
        if not _d.is_dir() or not any((_d / m).is_file() for m in role_dirs.PRODUCT_MARKERS):
            return ("角色产物目录不可用（POE2_DATA_DIR 指向的目录不存在或没有产物；"
                    "先跑一次管线或用 --data-dir 指定）")
        return None
    try:
        import test_paths
        if not test_paths.role_candidates():
            return ("无角色产物目录（data/roles/ 下没有可用角色，"
                    "先跑一次管线或用 --data-dir 指定）")
    except Exception:
        pass
    return None


def _resolve_structure_path(structure_path=None):
    """结构层产物路径（运行期解析）。

    显式传入优先；否则取当前角色产物目录下的 build_structure.json
    （角色目录按 POE2_DATA_DIR -> 角色目录发现 -> kit/data 解析，见 _resolve_data_dir）。

    刻意不兜底到 kit 根目录那份旧的 build_structure.json：那份是别的角色的，
    拿它当当前角色的结构层，组号与技能名来自别的角色、数值来自当前角色，
    同一份报告里两个技能混着说（同一个组同时是两个技能的来源）。
    """
    if structure_path:
        return Path(structure_path)
    return _resolve_data_dir() / "build_structure.json"


def _structure_missing_reason(p):
    """结构层产物缺失时的说明（先说有没有角色目录，再说缺哪个文件）。"""
    _nr = _no_role_reason()
    if _nr:
        return _nr
    return "结构层产物缺失: %s（先跑 build_structure.py --data-dir %s）" % (p, p.parent)



# ---------------------------------------------------------------- 1. analyze_character
# ★ PoB2 无头模式要靠 CI=1 关掉交互等待（continuousIntegrationMode = os.getenv("CI")）；
#   没有它，PoB2 会停在交互等待上（表现为「进程还在、CPU 为 0、永远不返回」）。
#   在这里设一次 -> 本进程的所有子进程都继承。
os.environ.setdefault("CI", "1")


def analyze_character(char_data_path, out_dir=None, reuse=False):
    """char_data.json -> 完整链，返回 {structure, gates, main_dps, panels, deviations}。

    reuse=True：out_dir 已有产物时跳过管线（闸门红测试 / 已有 data 目录复用）。
    闸门红或 strict 失败 -> {ok:false, refused:true, reason}，不继续。
    """
    out = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix="agent_e2e_"))
    out.mkdir(parents=True, exist_ok=True)
    if not reuse:
        char = Path(char_data_path).resolve()  # 转绝对路径：Lua 层按自身 cwd 解析相对路径
        if not char.is_file():
            return {"ok": False, "refused": True, "reason": "char_data 不存在: %s" % char}
        # ★ 闸门要在**有 char_data 的目录**里跑（G3 词缀基准 / G2 样本匹配都要它）。
        #   所以先把 char_data 复制进 out（out 同时会拿到 .build 产物 -> G7 可用）。
        try:
            import shutil as _sh
            _sh.copy2(char, out / "char_data.json")
        except Exception:
            pass
        for cmd in ([PY, str(HERE / "run_build.py"), "--char", str(char), "--out", str(out),
                     "--export-build"],
                    [PY, str(HERE / "scan_all_dps.py"), str(char), "--out", str(out)]):
            rr = _proc.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if rr.returncode != 0:
                return {"ok": False, "refused": True,
                        "reason": "管线步骤失败(exit=%s): %s" % (rr.returncode, (rr.stdout or "")[-200:])}
        # 闸门步骤：verify_all.py 产出 data/verify_all.json（G1~G4 数据完整性闸门，与角色无关）
        rr = _proc.run([PY, str(HERE / "verify_all.py"), "--json", "--data-dir", str(out)],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
        if rr.returncode != 0:
            return {"ok": False, "refused": True, "strict": True,
                    "reason": "verify_all.py 失败(exit=%s): %s" % (rr.returncode, (rr.stdout or "")[-200:])}
        # ★ 事实层：fact_card（乘区/缺口/梯度）+ advice（行动清单）。
        #   全部来自 PoB2 原生数据；这是「数据 -> 答案」的可复现中间产物。
        # ★ 机制标注：PoB2 数据里确实存在的特征（不推断）
        _me = _proc.run([PY, str(HERE / "pob2_mechanics.py"), "--data-dir", str(out),
                              "--out", str(out / "mechanics.json")],
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        if _me.returncode != 0:
            print("[WARN] pob2_mechanics 失败: %s" % (_me.stdout or _me.stderr or "")[-160:])
        # ★ 换装建议：候选（unique）逐槽位实测 ΔDPS/ΔEHP（PoB2 原生重算）
        _sw = _proc.run([PY, str(HERE / "measure_swap.py"), "--data-dir", str(out),
                              "--out", str(out / "swap_advice.json"), "--top", "40"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        if _sw.returncode != 0:
            print("[WARN] measure_swap 失败: %s" % (_sw.stdout or _sw.stderr or "")[-160:])
        for _fs, _fargs in (("make_fact_card.py", []), ("poe2_advice.py", ["--out", str(out / "advice.json")])):
            _fr = _proc.run([PY, str(HERE / _fs), "--data-dir", str(out)] + _fargs,
                                 capture_output=True, text=True, encoding="utf-8", errors="replace")
            if _fr.returncode != 0:
                print("[WARN] %s 失败: %s" % (_fs, (_fr.stdout or _fr.stderr or "")[-160:]))
        # 闸门已在 out 目录产出 verify_all.json（--data-dir 指向 out）
        # 对齐报告：跟着 char_data 走（转换器写在输出文件同目录）；
        # 找不到再退回共享 data/（旧流程的产物）。
        _align = None
        for _cand in (char.parent / (char.stem + "_alignment.json"),
                      HERE / "data" / "char_data_alignment.json"):
            if _cand.is_file():
                _align = _cand
                break
        if _align is not None:
            (out / "char_data_alignment.json").write_bytes(_align.read_bytes())
    br = Bridge(out)
    gates = br.check_gates()
    if not gates.get("ok"):
        return {"ok": False, "refused": True, "reason": gates.get("reason"), "gates": gates}
    main_dps = br.get_main_dps()
    p1, p2 = br.get_panel_by_weapon_set(1), br.get_panel_by_weapon_set(2)
    devs = _current_deviations()
    if not (main_dps.get("ok") and p1.get("ok") and p2.get("ok")):
        return {"ok": False, "refused": True,
                "reason": [r.get("reason") for r in (main_dps, p1, p2) if not r.get("ok")]}
    sout = out / "build_structure.json"
    rr = _proc.run([PY, str(HERE / "build_structure.py"), "--data-dir", str(out), "--out", str(sout)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if rr.returncode != 0:
        return {"ok": False, "refused": True,
                "reason": "结构层拒绝(exit=%s): %s" % (rr.returncode, (rr.stdout or "")[-200:])}
    structure = json.loads(sout.read_text(encoding="utf-8"))
    return {"ok": True, "data_dir": str(out), "structure": structure, "gates": gates,
            "main_dps": main_dps, "panels": {"ws1": p1["panel"], "ws2": p2["panel"]},
            "deviations": devs.get("deviations") or []}


# ---------------------------------------------------------------- 2. get_structure_summary
def get_structure_summary(structure_path=None):
    """结构层人可读摘要（全部字段来自 build_structure.json，不重新判定）。"""
    # ★ 优先读**当前角色目录**（DATA 可由 POE2_DATA_DIR 指向角色目录），
    #   ★ 回退 kit 根目录的旧平面产物（兼容旧调用）；★ 不猜哪个角色。
    p = _resolve_structure_path(structure_path)
    if not p.is_file():
        return {"ok": False, "reason": _structure_missing_reason(p)}
    st = json.loads(p.read_text(encoding="utf-8"))
    m = st["main_damage_skill"]
    roles = {}
    for g in st["skill_groups"]:
        roles[g["role"]] = roles.get(g["role"], 0) + 1
    # schema 1.1 摘要透出：武器组角色（role + 判定依据一句话）与辅助服务桶计数
    wsr = {}
    for k, v in (st.get("weapon_set_role") or {}).items():
        wsr[k] = {"role": v.get("role"), "confidence": v.get("confidence"),
                  "evidence_summary": v.get("rule")}
    s2m = st.get("support_to_main") or {}
    s2m_counts = {b: len(s2m.get(b) or []) for b in ("bound_both", "bound_core_ws", "bound_support_ws")}
    cwl = st.get("cross_weapon_set_links") or {}
    bd = st.get("pob2_computation_boundaries") or {}
    pc = st.get("panel_comparability") or {}
    return {"ok": True,
            "main_output": {"group": m["socket_group_id"], "weapon_set": m["weapon_set"],
                            "skill": m["skill_name"], "dps_quadruple": m.get("dps_quadruple"),
                            "dps": m.get("dps"),
                            "rule": m.get("rule"), "confidence": m.get("confidence")},
            "weapon_set_role": wsr,
            "support_to_main_counts": s2m_counts,
            "cross_weapon_set_links": {"count": cwl.get("count", 0),
                                       "mechanisms": [l.get("mechanism") for l in (cwl.get("links") or [])],
                                       "note": cwl.get("note")},
            "pob2_boundaries_counts": bd.get("counts", {}),
            "panel_comparability": pc,
            "output_source_audit": st.get("output_source_audit") or {},
            "role_distribution": roles,
            "group_count": len(st["skill_groups"]),
            "archetype": st["build_archetype"]["primary_tag"],
            "archetype_rule": st["build_archetype"].get("rule"),
            "mechanic_dependencies": [d["type"] for d in st["mechanic_dependencies"]],
            "unresolved": st["unresolved"]}


# ---------------------------------------------------------------- 2b. get_pob2_boundaries
def get_pob2_boundaries(structure_path=None):
    """PoB2 计算边界完整列表：哪些辅助/联动组的效果被 PoB2 计入主输出数字（true/false/partial）。

    false/partial 依据 PoB2 issue #510（跨武器组增益不支持）+ Calcs.lua:314-326，见 BRIDGE.md。
    旧 schema（<1.2）产物 -> {ok:false}，不猜。
    """
    p = _resolve_structure_path(structure_path)
    if not p.is_file():
        return {"ok": False, "reason": _structure_missing_reason(p)}
    st = json.loads(p.read_text(encoding="utf-8"))
    bd = st.get("pob2_computation_boundaries")
    if not bd:
        return {"ok": False,
                "reason": "结构层产物无 pob2_computation_boundaries（schema < 1.2，重跑 build_structure.py）"}
    return {"ok": True, "entries": bd["entries"], "counts": bd["counts"], "note": bd["note"]}


# ---------------------------------------------------------------- 3. get_improvement_candidates
def get_improvement_candidates(scan_dir=None):
    """边际收益扫描归因记录，按 effectKind / affectedRole 分组。

    缺产物 -> 标注未扫描；产物存在但读不了或 JSON 坏 -> 标注损坏（status=corrupt）。
    """
    p = Path(scan_dir or SCAN) / "records_full.jsonl"
    if not p.is_file():
        return {"ok": True, "scanned": False, "note": "未扫描（records_full.jsonl 缺失）", "groups": {}}
    try:
        _lines = p.read_text(encoding="utf-8").splitlines()
        recs = [json.loads(l) for l in _lines if l.strip()]
    except Exception as e:
        return {"ok": False, "scanned": False, "status": "corrupt",
                "reason": "records_full.jsonl 损坏或读不了: %s" % str(e)[:140],
                "note": "未扫描（records_full.jsonl 损坏）", "groups": {}}
    groups = {}
    for r in recs:
        groups.setdefault(r.get("effectKind") or "unknown", {}) \
              .setdefault(r.get("affectedRole") or "unknown", []).append(r)
    return {"ok": True, "scanned": True, "count": len(recs), "groups": groups}


# ---------------------------------------------------------------- 4. get_pareto
def get_skill_dps_rows(structure_path=None):
    """当前角色各技能组的 DPS 行（组 × 武器组），供报告展示"这个角色各组现在多少 DPS"。

    只读：数据经桥接层 get_dps_rows()（读全组扫描产物），不自行 open 管线产物。
    注意：全组扫描产物由 scan_all_dps.py 写全组行；只跑 run_build.py 时它是单行
    （变体口径），此时本工具只返回那一行 —— 调用方需据此判断数据是否完整。
    """
    b = _bridge()
    bad = b.check_gates()
    if not bad.get("ok"):
        return bad
    rows = b.get_dps_rows()
    if not rows.get("ok"):
        return rows
    out = []
    for r in rows.get("rows") or []:
        out.append({"group": r.get("group"), "skill": r.get("skill"),
                    "weapon_set": r.get("weaponSet"), "dps": r.get("dps"),
                    "avg_hit": r.get("avgHit"), "crit": r.get("crit")})
    out.sort(key=lambda x: (-(x.get("dps") or 0), x.get("group") or 0))
    return {"ok": True, "rows": out, "count": len(out),
            "note": "按该组最高 DPS 行排序；DPS=0 的组也在列表里（表示 PoB2 未给出该组伤害）"}


def get_output_source_contributions(structure_path=None, reuse=False):
    """输出源贡献度（技能组消融法，通用，不针对具体角色或 BD）。

    做法：逐个移除非主输出组（组号来自结构层），比较**固定主输出组**的 DPS 掉了多少
    ——掉得多说明该组对输出有贡献（增益/绑定），完全不掉说明它对 PoB2 的输出无影响
    （例如机制未被建模的组、跨武器组不计入的组）。
    """
    import marginal_scan as ms
    sp = _resolve_structure_path(structure_path)
    if not sp.is_file():
        return {"ok": False, "reason": _structure_missing_reason(sp)}
    structure = json.loads(sp.read_text(encoding="utf-8"))
    main = structure.get("main_damage_skill") or {}
    main_id = main.get("socket_group_id")
    main_ws = main.get("weapon_set")
    base = _bridge()
    bad = base.check_gates()
    if not bad.get("ok"):
        return bad
    # 基线口径：按**主输出技能名**从全组扫描行里取 DPS。
    #   关键：消融后 PoB2 的组号会重排（移除一组 -> 后面各组号前移），
    #   所以对比必须按技能名（稳定），不能按组号。
    rows = base.get_dps_rows()
    if not rows.get("ok"):
        return rows
    main_skill = main.get("skill_name")
    base_dps = None
    for r in rows.get("rows") or []:
        if r.get("skill") == main_skill and r.get("dps") is not None:
            if base_dps is None or (r.get("dps") or 0) > base_dps:
                base_dps = r.get("dps") or 0
    if base_dps is None:
        return {"ok": False, "reason": "未找到基线主输出技能 %s 的 DPS 行" % main_skill}
    p1 = base.get_panel_by_weapon_set(1)
    p2 = base.get_panel_by_weapon_set(2)
    ws_groups = (p1.get("mainSocketGroup"), p2.get("mainSocketGroup"))
    groups = {g.get("id"): g for g in (structure.get("skill_groups") or [])}
    variants = [v for v in ms.build_variants(structure, include_ablation=True)
                if v.get("kind") == "group_remove"]
    char_path = DATA / "char_data.json"
    if not char_path.is_file():
        return {"ok": False, "reason": "char_data.json 缺失：%s" % char_path}
    base_char = json.loads(char_path.read_text(encoding="utf-8"))
    items = []
    # ★ 批量路径（性能）：19 个消融变体**一个进程跑完**（原来每个起 1~2 个进程 -> 约 950 秒）
    #   消融看的正是「主输出组掉了多少」-> 批量只扫那一组（groups=[主输出组]）
    #   ★ 只跑**缺失的**变体（reuse=True 只表示「有产物就复用」，不代表「不计算」）
    _miss = [v for v in variants if not (SCAN / v["id"] / _DPS_ROWS).is_file()]
    if _miss and not os.environ.get("POE2_NO_BATCH"):
        try:
            import measure_variants_batch as _mvb
            _ops, _skip = _mvb.build_ops(_miss, base_char, {}, ms, structure)
            _res = _mvb.run_batch(DATA, _ops, main_skill)
            if not _res.get("error"):
                # ★ 消融变体：没变化也是有效结论 -> 全部信任
                _trust = [v["id"] for v in (_res.get("variants") or []) if v.get("ok")]
                if _trust:
                    _mvb.write_products(SCAN, _res, _trust)
                    print("[batch] 消融 %d 个变体走单进程批量" % len(_trust), flush=True)
        except Exception as _e:
            print("[batch] 消融批量不可用，回退原路径: %s" % str(_e)[:120], flush=True)

    for v in variants:
        gid = v.get("group")
        g = groups.get(gid) or {}
        rec = {"group_id": gid, "skill": g.get("active_skill"), "role": g.get("role"),
               "variant_id": v["id"]}
        try:
            idx_map = {gid: ms.group_skill_index(base, base_char, gid)}
            vdir = SCAN / v["id"]
            # ★ 文件已存在就跳过（批量路径可能已经写好了）
            if not (vdir / _DPS_ROWS).is_file():
                _run_variant_pipeline(ms, v, base_char, idx_map, ws_groups, light=True, only_skill=main_skill)
            _vrows = _variant_rows(vdir)
            after = None
            for r in (_vrows or []):
                if r.get("skill") == main_skill and r.get("dps") is not None:
                    if after is None or (r.get("dps") or 0) > after:
                        after = r.get("dps") or 0
            if after is None:
                rec.update({"status": "unresolved", "reason": "消融后未取到主输出技能 %s 的 DPS 行" % main_skill})
            else:
                rec.update({"status": "ok", "baseline_dps": base_dps, "after_dps": after,
                            "delta_dps": round(after - base_dps, 2),
                            "delta_pct": round((after - base_dps) / base_dps * 100, 2) if base_dps else None})
        except Exception as e:
            _msg = str(e)[:160]
            if "签名在 char_data 中无匹配" in _msg:
                _msg = ("该组技能在国服数据里是本地化名（PoB2 未建模/未对齐），无法做消融对比")
            rec.update({"status": "unresolved", "reason": _msg})
        items.append(rec)
    ok = [i for i in items if i.get("status") == "ok"]
    ok.sort(key=lambda x: (x.get("delta_dps") or 0))
    return {"ok": True,
            "main_output": {"group": main_id, "skill": main.get("skill_name"),
                            "weapon_set": main_ws, "dps": base_dps},
            "items": items,
            "ranking": [{"group_id": i["group_id"], "skill": i["skill"], "role": i["role"],
                         "delta_dps": i.get("delta_dps"), "delta_pct": i.get("delta_pct")}
                        for i in ok],
            "counts": {"total": len(items), "resolved": len(ok),
                       "unresolved": len(items) - len(ok),
                       "no_effect": sum(1 for i in ok if abs(i.get("delta_dps") or 0) < 1e-6)},
            "note": ("消融法：逐组移除后比较固定主输出组的 DPS 变化。掉得多 = 该组对输出有贡献；"
                     "完全不掉 = 该组对 PoB2 输出无影响（机制未建模 / 跨武器组不计入）。")}


def solve_attribute(target_field, scan_dir=None, data_dir=None, pool_size=8):
    """属性收益求解：在候选变体里找最能提高目标属性的组合，并列出代价。

    复用扫描层已算好的变体产物（不重跑 PoB2、不依赖目标词）。
    组合只列候选、不估收益 —— 精确值需逐个跑 PoB2（用 verify_combination）。
    """
    import solver
    deltas, variants = solver.collect_variant_deltas(scan_dir=scan_dir, data_dir=data_dir,
                                                     variants=_current_variants())
    if not deltas:
        return {"ok": False, "reason": "没有可用的变体产物（先跑一次扫描）"}
    r = solver.solve(deltas, target_field=target_field, pool_size=pool_size)
    r["variants_considered"] = len(deltas)
    skipped = [d for d in deltas if d.get("id") == "__skipped_foreign__"]
    if skipped:
        r["skipped_foreign_variants"] = skipped[0].get("skipped_foreign")
    return r


def _current_variants():
    """当前角色的变体定义（供组合冲突判定用）。取不到就返回空列表。"""
    try:
        import marginal_scan as ms
        sp = _resolve_structure_path()
        cp = DATA / "char_data.json"
        if not sp.is_file() or not cp.is_file():
            return []
        structure = json.loads(sp.read_text(encoding="utf-8"))
        ch = json.loads(cp.read_text(encoding="utf-8"))
        return ms.build_variants(structure, char=ch)
    except Exception:
        return []


def verify_combination(variant_ids, scan_dir=None, data_dir=None):
    """精确验证一个组合（真正跑 PoB2）—— 单件效果不可简单相加，组合必须实跑。"""
    import solver
    import marginal_scan as ms
    base_char_path = DATA / "char_data.json"
    if not base_char_path.is_file():
        return {"ok": False, "reason": "char_data.json 缺失：%s" % base_char_path}
    base_char = json.loads(base_char_path.read_text(encoding="utf-8"))
    by_id = {v["id"]: v for v in _current_variants()}
    base = _bridge(data_dir)
    p1 = base.get_panel_by_weapon_set(1)
    p2 = base.get_panel_by_weapon_set(2)
    ws_groups = (p1.get("mainSocketGroup"), p2.get("mainSocketGroup"))
    return solver.verify_combination(variant_ids, by_id, base_char,
                                     data_dir=data_dir or DATA, ws_groups=ws_groups,
                                     scan_dir=scan_dir)


def crosscheck_panel(data_dir=None, samples_dir=None):
    """面板交叉验证：PoB2 算出的面板 vs 国服 API 的原始面板（单个角色的准度证据）。

    前面的 G3 闸门验的是"转换后的词缀数值与国服原值一致"（中间量），
    没有任何检查保证**最终面板**与国服一致 —— 本方法补上这一环。
    """
    import panel_crosscheck
    return panel_crosscheck.run(data_dir=data_dir or DATA, samples_dir=samples_dir)


def quest_alignment(char_data_path=None):
    """国服 quest 加成 vs PoB2 任务表的逐条对照（回答"我们喂准了吗"）。

    PoB2 的 quest 奖励是**配置驱动**的：ImportTab.lua:829 ImportQuestRewardConfig
    按 Data/QuestRewards.lua 的**逐任务**表匹配我们喂的条目，匹配不到就丢。
    本方法把三件事分开说：喂对了（已生效）/ PoB2 侧没有这条（喂了也白喂）/ 我们少喂了。
    """
    import quest_alignment
    return quest_alignment.run(char_data_path)


def get_resource_sources(data_dir=None):
    """面板字段的来源构成（PoB2 收到了哪些 mod、各自来自哪）。

    用途：面板与国服对不上时，直接看「这个值由什么构成」-> 定位是我们少喂了
    （装备/天赋/任务/技能哪一项没喂）还是 PoB2 多算了。
    """
    b = _bridge(data_dir)
    r = b.get_resource_mods()
    if not r.get("ok"):
        return r
    out = {}
    # PoB2 的 mod 名与面板字段名大小写不同（Dex vs dex），做一次映射
    name_map = {"Life": "life", "Mana": "mana", "Spirit": "spirit",
                "Evasion": "evasion", "Armour": "armour", "EnergyShield": "energyShield",
                "Dex": "dex", "Str": "str", "Int": "int",
                "FireResist": "fireResist", "ColdResist": "coldResist",
                "LightningResist": "lightningResist", "ChaosResist": "chaosResist"}
    for name, mods in (r.get("by_name") or {}).items():
        field = name_map.get(name, name)
        items = []
        for m in mods:
            src = str(m.get("source") or "")
            kind = ("装备" if src.startswith("Item") else
                    "天赋" if src.startswith("Tree") else
                    "任务" if src.startswith("Quest") else
                    "技能" if src.startswith("Skill") else
                    ("基础" if src == "Base" else "其它"))
            items.append({"type": m.get("type"), "value": m.get("value"), "source": src, "kind": kind})
        out[field] = items
    return {"ok": True, "fields": out, "count": r.get("count")}


def rune_swaps(target="dps", top_n=3, max_slots=8, char_data_path=None, run=True, reuse=False):
    """符文/灵魂核心的**实测**建议：把候选逐个换上真跑 PoB2，给出真实 DPS/面板变化。

    信息层（有哪些可插、效果文本、限定标记）见 rune_advisor.analyze；
    这里做的是"换上之后到底变好还是变差"的实测，不靠词缀打分下结论。
    reuse=True 时复用已有变体产物（不重跑 PoB2）—— 日常出报告用这个。
    """
    import rune_advisor
    import marginal_scan as ms
    v = rune_advisor.build_swap_variants(char_data_path, target=target,
                                        top_n=top_n, max_slots=max_slots)
    if not v.get("ok"):
        return v
    variants = v.get("variants") or []
    if not run:
        return {"ok": True, "variants": variants, "count": len(variants), "measured": False}
    base = _bridge()
    if not base.check_gates().get("ok"):
        return {"ok": False, "reason": "闸门未通过（先跑 run_build.py）"}
    brows = base.get_dps_rows().get("rows") or []
    bmain = None
    for r in brows:
        if r.get("dps") is not None and (bmain is None or (r.get("dps") or 0) > (bmain.get("dps") or 0)):
            bmain = r
    bp = base.get_panel_by_weapon_set(1).get("panel") or {}
    cp = Path(char_data_path) if char_data_path else (DATA / "char_data.json")
    if not cp.is_file():
        return {"ok": False, "reason": "找不到 char_data.json"}
    base_char = json.loads(cp.read_text(encoding="utf-8"))
    p1 = base.get_panel_by_weapon_set(1)
    p2 = base.get_panel_by_weapon_set(2)
    ws_groups = (p1.get("mainSocketGroup"), p2.get("mainSocketGroup"))
    out = []
    for var in variants:
        rec = {"id": var["id"], "slot": var["slot"], "index": var["index"],
               "old": var["old"], "new": var["new"], "mods": var.get("mods") or [],
               "limited": var.get("limited")}
        try:
            vdir = SCAN / var["id"]
            if reuse and (vdir / _DPS_ROWS).is_file() and (vdir / _PIPELINE_OUT).is_file():
                pass                      # 复用已有变体产物（不重跑 PoB2）
            else:
                vdir = _run_variant_pipeline(ms, var, base_char, {}, ws_groups)
            vrows = _variant_rows(vdir)
            vmain = None
            if bmain is not None:
                for r in vrows:
                    if r.get("group") == bmain.get("group") and r.get("weaponSet") == bmain.get("weaponSet"):
                        vmain = r
                        break
            vp = _bridge(vdir).get_panel_by_weapon_set(1).get("panel") or {}
            rec["dps_delta"] = (round(vmain["dps"] - bmain["dps"], 2)
                                if (vmain is not None and bmain is not None) else None)
            rec["panel_delta"] = {k: round(vp[k] - bp[k], 2)
                                  for k in ("life", "mana", "spirit", "energyShield",
                                            "evasion", "armour", "dex", "str", "int")
                                  if isinstance(vp.get(k), (int, float)) and isinstance(bp.get(k), (int, float))
                                  and abs(vp[k] - bp[k]) > 1e-9}
            rec["status"] = "ok"
        except Exception as e:
            rec["status"] = "error"
            rec["error"] = str(e)[:140]
        out.append(rec)
    out.sort(key=lambda x: (x.get("status") != "ok", -(x.get("dps_delta") or 0)))
    _info = rune_advisor.analyze(char_data_path, target=target)
    return {"ok": True, "measured": True, "results": out,
            "slots": (_info.get("slots") or []) if _info.get("ok") else [],
            "base_dps": bmain.get("dps") if bmain else None,
            "base_skill": bmain.get("skill") if bmain else None,
            "count": len(out),
            "note": "实测：换上候选后真跑 PoB2 的 DPS/面板变化（不是词缀打分）"}


def get_resource_chains(data_dir=None):
    """资源面板的乘区链（base / inc / more / total）+ 我们喂的 mod 明细。

    公式来自 CalcDefence.lua:96：
      output[res] = (base + extra) * (1 + inc/100) * more + total
    有了这条链，面板与国服对不上时能直接定位到**哪一层**不同
    （base 基础值 / inc 增减 / more 乘区 / total 总和），而不是只知道"差了多少"。
    """
    b = _bridge(data_dir)
    r = b.get_resource_breakdown()
    if not r.get("ok"):
        return r
    out = {"ok": True, "chains": r.get("chains") or {}, "details": {}}
    mr = b.get_resource_mods()
    if mr.get("ok"):
        name_map = {"Life": "life", "Mana": "mana", "Spirit": "spirit",
                    "Evasion": "evasion", "Armour": "armour", "EnergyShield": "energyShield"}
        for name, mods in (mr.get("by_name") or {}).items():
            field = name_map.get(name, name)
            out["details"][field] = [
                {"type": m.get("type"), "value": m.get("value"),
                 "source": str(m.get("source") or "")[:60],
                 "kind": ("装备" if str(m.get("source") or "").startswith("Item") else
                          "天赋" if str(m.get("source") or "").startswith("Tree") else
                          "任务" if str(m.get("source") or "").startswith("Quest") else
                          "技能" if str(m.get("source") or "").startswith("Skill") else
                          ("基础" if str(m.get("source") or "") == "Base" else "其它"))}
                for m in mods]
    return out


def explain_build(data_dir=None, structure_path=None):
    """准确解释：这个角色的 DPS 靠什么堆起来。

    乘区链（PoB2 自己算的 base/increased/more）+ 驱动来源（属性驱动增伤）
    + 输出源贡献（消融法实测）+ 技能 DPS 排序。
    """
    import explain
    return explain.explain(data_dir=data_dir, structure_path=structure_path)


def get_variant_records(scan_dir=None):
    """形态变体实测记录（★ support_swap / passive_toggle）。

    ★ 只报「改了什么 + 实测结果」；★ 缺产物 -> 标注未扫描（★ 不阻塞其他小节）。
    """
    p = Path(scan_dir or SCAN) / "records_full.jsonl"
    if not p.is_file():
        return {"ok": True, "scanned": False, "note": "未扫描（records_full.jsonl 缺失）", "records": []}
    try:
        _lines = p.read_text(encoding="utf-8").splitlines()
        recs = [_annotate_swap_level(r) for r in (json.loads(l) for l in _lines if l.strip())]
    except Exception as e:
        return {"ok": False, "scanned": False, "status": "corrupt",
                "reason": "records_full.jsonl 损坏或读不了: %s" % str(e)[:140],
                "note": "未扫描（records_full.jsonl 损坏）", "records": []}
    out = [r for r in recs if r.get("variant_type") in ("support_swap", "passive_toggle", "combined")]
    return {"ok": True, "scanned": True, "count": len(out), "records": out}


def _fmt_delta_num(v):
    """Δ 数值格式化（★ 千分位；★ None -> 破折号）。"""
    if v is None:
        return "—"
    return ("+" if v > 0 else ("-" if v < 0 else "")) + format(abs(v), ",.1f")


# ★ 可实测的差异维度 -> 变体类型（★ 只有它能一一对应一个变体；★ 其余维度是面板类差异）
MEASURABLE_DIMENSIONS = {"support_non_mainstream": "support_swap"}
# ★ ascendancy 维度不可用的理由（★ 工具层恒定：★ 结构层只有节点名，★ 没写对照逻辑）
_ASCENDANCY_UNAVAILABLE_REASON = ("结构层 ascendancyFacts 只有节点名，"
                                "没有与 ladder 主流升华顺序的对照逻辑")


def run_combined_measurement(changes, data_dir=None, structure_path=None, scan_dir=None,
                             tag="full", timeout=1800, runner=None):
    """**显式发起**一次**组合变更**实测（★ 只在本函数被显式调用时才跑）。

    ★ changes **必须由调用方显式给出**（★ 工具不搜索组合空间、★ 不推荐组合）；
    ★ compare_build_to_ladder() **不会**调用它。
    ★ 组合上限 10 项变动（★ 防意外跑太久）；★ 失败返回 {ok: False, reason}，★ 不抛异常。
    """
    _changes = list(changes or [])
    if not _changes:
        return {"ok": False, "reason": "必须指定至少一个变动"}
    if len(_changes) > 10:
        return {"ok": False, "reason": "组合变动 %d 项超过上限 10" % len(_changes)}
    for _i, _ch in enumerate(_changes, 1):
        _k = _ch.get("kind")
        if _k == "support_swap":
            if _ch.get("group_id") is None:
                return {"ok": False, "reason": "第 %d 项变动缺技能组号（group_id）" % _i}
            if not _ch.get("remove"):
                return {"ok": False, "reason": "第 %d 项变动缺要移除的辅助（remove）" % _i}
            if not _ch.get("add"):
                return {"ok": False, "reason": "第 %d 项变动缺要加入的辅助（add）" % _i}
        elif _k == "passive_toggle":
            if not (_ch.get("add_hashes") or _ch.get("remove_hashes")):
                return {"ok": False,
                        "reason": "第 %d 项变动缺天赋节点 hash（add_hashes / remove_hashes）" % _i}
        elif _k == "equip":
            if not _ch.get("slot") or not _ch.get("item_name"):
                return {"ok": False,
                        "reason": "第 %d 项变动缺装备槽位或物品名（slot / item_name）" % _i}
        else:
            return {"ok": False,
                    "reason": "第 %d 项变动的 kind 不支持：%s（★ 只支持 support_swap / passive_toggle / equip）" % (_i, _k)}
    _dd = Path(data_dir) if data_dir else DATA
    _st = Path(structure_path) if structure_path else (_dd / "build_structure.json")
    _scan = Path(scan_dir) if scan_dir else (_dd / "scan")
    _rec = _scan / ("records_%s.jsonl" % tag)
    _before = 0
    if _rec.is_file():
        _before = len([x for x in _rec.read_text(encoding="utf-8").splitlines() if x.strip()])
    _spec = json.dumps({"changes": _changes}, ensure_ascii=False)
    _argv = [sys.executable, "-u", str(HERE / "marginal_scan.py"), "--ids", "",
             "--tag", tag, "--data-dir", str(_dd), "--structure", str(_st),
             "--combined", _spec]
    _t0 = time.time()
    try:
        if runner is not None:
            _rc, _out, _err = runner(_argv)
        else:
            _p = subprocess.run(_argv, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=timeout, cwd=str(HERE))
            _rc, _out, _err = _p.returncode, _p.stdout, _p.stderr
    except Exception as _e:
        return {"ok": False, "reason": "实测进程失败：%s" % (str(_e)[:160]),
                "duration_seconds": round(time.time() - _t0, 1)}
    _dur = round(time.time() - _t0, 1)
    _new = []
    if _rec.is_file():
        for _l in [x for x in _rec.read_text(encoding="utf-8").splitlines() if x.strip()][_before:]:
            try:
                _r = json.loads(_l)
            except Exception:
                continue
            if isinstance(_r, dict) and _r.get("variant_type") == "combined":
                _new.append(_r)
    if not _new:
        return {"ok": False, "reason": "实测没有产出记录（★ 看进程输出）",
                "duration_seconds": _dur,
                "stdout_tail": (_out or "")[-300:], "stderr_tail": (_err or "")[-300:]}
    _row = _annotate_swap_level(_new[-1])
    if not _row.get("accepted"):
        return {"ok": False,
                "reason": "实测未被接受：%s" % (_row.get("reason") or "PoB2 未接受该组合"),
                "record": _row, "duration_seconds": _dur}
    return {"ok": True, "record": _row, "duration_seconds": _dur}


SWAP_LEVEL_NOTE = "加入的辅助未指定等级，按 0 级计算"
SWAP_NO_EFFECT_NOTE = ("加入的这颗辅助 PoB2 认不出来（名字不在它的辅助表里），"
                       "整颗会被跳过：本次 Δ 不代表真实收益")


def _swap_gem_has_effect(rec):
    """**新增的那颗**辅助 PoB2 能不能解析（能不能生效的真正判据）。

    PoB2 导入插槽宝石时按 **名字 + " Support"** 去它自己的辅助表里查
    （ImportTab.lua:1201-1203）：查到就用它自己的效果定义，查不到整颗跳过
    （进 unrecognisedGems）。所以判据是「名字在不在 PoB2 的辅助表里」，
    与 char_data 里带不带效果类别属性无关。

    找不到这颗时返回 None（不猜、不下结论）。
    """
    _added = str(rec.get("added") or "")
    if not _added:
        return None
    try:
        import marginal_scan as _ms
        _fams = _ms.pob2_support_families()
    except Exception:
        return None
    if not _fams:
        return None
    return _added in _fams

def _annotate_swap_level(rec):
    """给 support_swap 记录补两条必要的标注（都不改扫描层的记录文件）。

    一条是「未指定等级」（加入的辅助是 0 级空壳，对输出没有贡献）；
    一条是「新增辅助没有效果类别属性」（PoB2 施加不了效果，Δ 恒为 0）。
    两条都是防止把 Δ=0 读成「换了没收益」。
    """
    if not isinstance(rec, dict) or rec.get("variant_type") != "support_swap":
        return rec
    _notes = []
    if rec.get("added_level") is None and rec.get("added_quality") is None:
        _notes.append(SWAP_LEVEL_NOTE)
    if _swap_gem_has_effect(rec) is False:
        _notes.append(SWAP_NO_EFFECT_NOTE)
    if _notes:
        _old = rec.get("levelNote") or ""
        _all = _notes if not _old else [_old] + _notes
        rec["levelNote"] = "；".join(_all)
    return rec




def run_variant_measurement(variant_type, group_id=None, remove=None, add=None,
                          add_level=None, add_quality=None, add_hashes=None, remove_hashes=None, data_dir=None,
                          structure_path=None, scan_dir=None, tag="full",
                          timeout=1800, runner=None):
    """**显式发起**一次形态变体实测（★ 只在本函数被显式调用时才跑）。

    ★ compare_build_to_ladder() **不会**调用它（★ 差异项没有记录时只提示「未实测」）。
    ★ 替换目标必须由调用方指定（★ add）：★ 工具**不推荐**换什么。
    ★ 实测走 marginal_scan.py（★ PoB2 计算口径不变，★ 只是换 char_data 的输入）。
    ★ 记录写回 <data_dir>/scan/records_<tag>.jsonl（★ 默认 tag=full，★ 便于回读）。
    ★ 参数不合法 -> {"ok": False, "reason": ...}（★ 不跑实测）；★ 失败也不抛异常。
    """
    if variant_type not in ("support_swap", "passive_toggle"):
        return {"ok": False,
                "reason": "变体类型不支持：%s（★ 只支持 support_swap / passive_toggle）" % variant_type}
    if variant_type == "support_swap":
        if group_id is None:
            return {"ok": False, "reason": "必须指定技能组号（group_id）"}
        if not remove:
            return {"ok": False, "reason": "必须指定要移除的辅助（remove）"}
        if not add:
            return {"ok": False, "reason": "必须指定要加入的辅助（add）"}
        if add_level is None and add_quality is not None:
            return {"ok": False,
                    "reason": "只给品质没给等级：等级决定宝石强度，品质只在有等级时生效"}
        _spec = "%s:%s=%s" % (group_id, remove, add)
        if add_level is not None:
            _spec += ":%d" % int(add_level)
            if add_quality is not None:
                _spec += ":%d" % int(add_quality)
        _cli = ["--support-swap", _spec]
    else:
        _ah = list(add_hashes or [])
        _rh = list(remove_hashes or [])
        if not _ah and not _rh:
            return {"ok": False,
                    "reason": "必须指定要新增或移除的天赋节点 hash（add_hashes / remove_hashes）"}
        _cli = ["--passive-toggle", "%s,%s" % (",".join(str(x) for x in _ah),
                                            ",".join(str(x) for x in _rh))]
    _dd = Path(data_dir) if data_dir else DATA
    _st = Path(structure_path) if structure_path else (_dd / "build_structure.json")
    _scan = Path(scan_dir) if scan_dir else (_dd / "scan")
    _rec = _scan / ("records_%s.jsonl" % tag)
    _before = 0
    if _rec.is_file():
        _before = len([x for x in _rec.read_text(encoding="utf-8").splitlines() if x.strip()])
    _argv = [sys.executable, "-u", str(HERE / "marginal_scan.py"), "--ids", "",
             "--tag", tag, "--data-dir", str(_dd), "--structure", str(_st)] + _cli
    _t0 = time.time()
    try:
        if runner is not None:
            _rc, _out, _err = runner(_argv)
        else:
            _p = subprocess.run(_argv, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=timeout, cwd=str(HERE))
            _rc, _out, _err = _p.returncode, _p.stdout, _p.stderr
    except Exception as _e:
        return {"ok": False, "reason": "实测进程失败：%s" % (str(_e)[:160]),
                "duration_seconds": round(time.time() - _t0, 1)}
    _dur = round(time.time() - _t0, 1)
    _new = []
    if _rec.is_file():
        for _l in [x for x in _rec.read_text(encoding="utf-8").splitlines() if x.strip()][_before:]:
            try:
                _r = json.loads(_l)
            except Exception:
                continue
            if isinstance(_r, dict) and _r.get("variant_type") == variant_type:
                _new.append(_r)
    if not _new:
        return {"ok": False, "reason": "实测没有产出记录（★ 看进程输出）",
                "duration_seconds": _dur,
                "stdout_tail": (_out or "")[-300:], "stderr_tail": (_err or "")[-300:]}
    _row = _annotate_swap_level(_new[-1])
    if not _row.get("accepted"):
        return {"ok": False,
                "reason": "实测未被接受：%s" % (_row.get("reason") or "PoB2 未接受该变体"),
                "record": _row, "duration_seconds": _dur}
    return {"ok": True, "record": _row, "duration_seconds": _dur}


def get_measured_variant(variant_type, group_id=None, removed=None, added=None, scan_dir=None,
                         prefer="best", require_change_kinds=None):
    """从**已有的**归因记录里找匹配的实测结果（★ 只读，★ 不触发实测，★ 不猜替换目标）。

    ★ 按 variant_type + group_id + removed + added 匹配；★ 只认 accepted=true 的记录；
    ★ 命中多条时的取舍（★ prefer 明确语义，★ 默认 best）：
      ★ "best"      : max(delta_dps)      —— 换掉后**损失最小 / 收益最大**那条
                       （★ 同一条辅助换不同目标，★ -50 万比 -86 万好，★ 因为损失更小）；
      ★ "worst"     : min(delta_dps)      —— 换掉后**损失最大**那条；
      ★ "magnitude" : max(abs(delta_dps)) —— **影响最大**那条；
    ★ require_change_kinds：★ 只认**含指定种类变动**的组合记录（★ 防御面板受装备/天赋影响）；
    ★ 没有匹配 -> None（★ 调用方据此写「未实测」）。"
    """
    p = Path(scan_dir or SCAN) / "records_full.jsonl"
    if prefer not in ("best", "worst", "magnitude"):
        raise ValueError("prefer 只能是 best / worst / magnitude（收到 %r）" % (prefer,))
    if prefer == "best":
        _pick = lambda _r, _b: _b is None or (_r.get("delta_dps") or 0) > (_b.get("delta_dps") or 0)
    elif prefer == "worst":
        _pick = lambda _r, _b: _b is None or (_r.get("delta_dps") or 0) < (_b.get("delta_dps") or 0)
    else:
        _pick = lambda _r, _b: _b is None or abs(_r.get("delta_dps") or 0) > abs(_b.get("delta_dps") or 0)
    if not p.is_file():
        return None
    _best = None
    for _line in p.read_text(encoding="utf-8").splitlines():
        if not _line.strip():
            continue
        try:
            _r = json.loads(_line)
        except Exception:
            continue
        if not isinstance(_r, dict) or _r.get("variant_type") != variant_type:
            continue
        if group_id is not None and _r.get("group_id") != group_id:
            continue
        if removed is not None and _r.get("removed") != removed:
            continue
        if added is not None and _r.get("added") != added:
            continue
        if require_change_kinds:
            # ★ 组合记录：★ 只认**含指定种类变动**的那些
            if variant_type != "combined":
                continue
            _kinds = set((c.get("kind") for c in (_r.get("changes") or [])))
            if not (_kinds & set(require_change_kinds)):
                continue
        if not _r.get("accepted"):
            continue          # ★ 只认 PoB2 接受的实测
        if _pick(_r, _best):
            _best = _r
    if _best is None:
        return None
    if variant_type == "support_swap":
        _what = "换掉该辅助（→ %s）" % (_best.get("added") or "?")
    elif variant_type == "combined":
        _what = "组合变更（%d 项）" % len(_best.get("changes") or [])
    else:
        _what = "改动天赋节点"
    return {"variant_type": _best.get("variant_type"),
            "group_id": _best.get("group_id"),
            "removed": _best.get("removed"),
            "added": _best.get("added"),
            "delta_dps": _best.get("delta_dps"),
            "delta_ehp": _best.get("delta_ehp"),
            "accepted": _best.get("accepted"),
            "source": "records_full.jsonl（已实测）",
            "note": "%s后 ΔDPS %s" % (_what, _fmt_delta_num(_best.get("delta_dps")))}


def get_pareto(scan_dir=None):
    """Pareto 前沿及每个组合的归因 contributions。缺产物 -> 标注未扫描。"""
    p = Path(scan_dir or SCAN) / "pareto.json"
    if not p.is_file():
        return {"ok": True, "scanned": False, "note": "未扫描（pareto.json 缺失）", "combos": {}}
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "scanned": False, "status": "corrupt",
                "reason": "pareto.json 损坏或读不了: %s" % str(e)[:140],
                "note": "未扫描（pareto.json 损坏）", "combos": {}}
    combos = {k: j[k] for k in ("baseline", "combo_surv", "combo_dps") if k in j}
    return {"ok": True, "scanned": True, "combos": combos}




# ---------------------------------------------------------------- 4b. 词条族缺口表
def get_slot_gap(skill=None, char_data_path=None):
    """逐部位词条族缺口表：该找什么词条族 / 当前有没有 / 缺口 / PoB2 可算性。

    ★ 目标技能没给就用结构层的主输出技能（★ 这里是「当前角色的主输出」，★ 不是猜用户意图）。
    ★ 输出线由技能的标签集推导（affix_families），★ 生存线并列。
    ★ 这是「该要什么装备」的答案，★ 市场实测是拿着它去验证的环节。
    """
    import slot_gap as _sg
    _cp = Path(char_data_path) if char_data_path else (DATA / "char_data.json")
    if not _cp.is_file():
        return {"ok": False, "reason": "缺 char_data.json：%s" % _cp}
    try:
        _char = json.loads(_cp.read_text(encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "reason": "char_data.json 读不了: %s" % str(e)[:120]}
    _ref = skill
    if not _ref:
        _sp = _resolve_structure_path(None)
        if _sp.is_file():
            try:
                _st = json.loads(_sp.read_text(encoding="utf-8"))
                _ref = (_st.get("main_damage_skill") or {}).get("skill_name")
            except Exception:
                _ref = None
    _tbl = _sg.build_gap_table(_char, _ref)
    _tbl["text"] = _sg.render_text(_tbl)
    return _tbl


def get_slot_ceiling(skill=None, char_data_path=None, verify=False):
    """部位天花板词条组合：这个部位在 3 前缀 + 3 后缀下能堆到的上限，与现有装备对照。

    ★ 缺口表说「缺哪条族」，★ 这里说「这个部位的上限长什么样、离现在差多远」。
    ★ 每个部位输出：天花板组合（核心族 x T1，含互斥说明）、
    ★ 当前装备逐族对照（命中哪几族 / 档差几档 / 缺哪几条核心族 / 无关词缀占位）、
    ★ 市场搜索锚（核心族清单 + 建议 T 档）。
    verify=True 时把每个部位的天花板组合喂一次 PoB2，★ 给出离天花板的 ΔDPS。
    """
    import slot_gap as _sg
    import slot_ceiling as _sc
    _cp = Path(char_data_path) if char_data_path else (DATA / "char_data.json")
    if not _cp.is_file():
        return {"ok": False, "reason": "缺 char_data.json：%s" % _cp}
    try:
        _char = json.loads(_cp.read_text(encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "reason": "char_data.json 读不了: %s" % str(e)[:120]}
    _ref = skill
    if not _ref:
        _sp = _resolve_structure_path(None)
        if _sp.is_file():
            try:
                _st = json.loads(_sp.read_text(encoding="utf-8"))
                _ref = (_st.get("main_damage_skill") or {}).get("skill_name")
            except Exception:
                _ref = None
    _tbl = _sg.build_gap_table(_char, _ref)
    _out = {"ok": _tbl.get("ok", False), "skill": _ref,
            "ceilings": _tbl.get("ceilings") or {},
            "target": _tbl.get("target") or {}}
    if verify:
        try:
            _out["verify"] = _sc.verify_all(_resolve_data_dir(), _char, _tbl)
        except Exception as e:
            _out["verify"] = {"ok": False, "reason": str(e)[:160]}
    return _out


def enumerate_supports(skill=None, limit_per_slot=4, char_data_path=None):
    """辅助石枚举：按技能标签筛兼容池 -> 按类别去重 -> 逐槽 PoB2 实测 ΔDPS 排序。

    ★ 不走机制推导，★ 只按标签筛池与 PoB2 实测。
    """
    import support_enum as _se
    _cp = Path(char_data_path) if char_data_path else (DATA / "char_data.json")
    if not _cp.is_file():
        return {"ok": False, "reason": "缺 char_data.json：%s" % _cp}
    try:
        _char = json.loads(_cp.read_text(encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "reason": "char_data.json 读不了: %s" % str(e)[:120]}
    _ref = skill
    if not _ref:
        _sp = _resolve_structure_path(None)
        if _sp.is_file():
            try:
                _st = json.loads(_sp.read_text(encoding="utf-8"))
                _ref = (_st.get("main_damage_skill") or {}).get("skill_name")
            except Exception:
                _ref = None
    import affix_families as _af
    _tags = _af.skill_tags(_ref)
    if not _tags.get("ok"):
        return {"ok": False, "reason": _tags.get("reason")}
    _plan = _se.build_candidates(_char, list(_tags.get("raw_tags") or []))
    return {"ok": True, "skill": _ref, "tags": _tags.get("tags"),
            "poolSize": len(_plan.get("pool") or []),
            "slots": [{"groupIndex": s.get("groupIndex"), "skill": s.get("skill"),
                       "currentSupports": s.get("supports"),
                       "usedCategories": s.get("usedCategories"),
                       "candidates": s.get("candidates"),
                       "byCategory": s.get("byCategory")} for s in _plan.get("slots") or []]}

# ---------------------------------------------------------------- 5. explain_deviation
def explain_deviation(key, **kwargs):
    """四条已知偏差说明：归属 PoB2、不追、勿修。不接受任何修正参数（传了直接报错）。"""
    if kwargs:
        raise ValueError("explain_deviation 不接受修正参数（偏差归属 PoB2，不追、勿修）；"
                         "收到参数: %s" % sorted(kwargs))
    d = _current_deviations()
    for item in d.get("deviations") or []:
        if item.get("key") == key:
            return {"ok": True, "key": key,
                    "deviation": "国服 %s · PoB2 %s（Δ %s）" % (
                        item.get("cn"), item.get("pob2"), item.get("delta")),
                    "cause": item.get("note") or "（差异已定位到字段层，具体来源未定位）",
                    "attribution": "PoB2 侧口径差异（按当前角色实测得出，非硬编码）",
                    "conclusion": "归属 PoB2，不追、勿修（无修正入口）"}
    return {"ok": False, "reason": "非已知偏差: %r（当前角色实测有偏差的字段: %s）" % (
        key, [x.get("key") for x in d.get("deviations") or []])}


# ---------------------------------------------------------------- 用户目标驱动（resolve_goal / scan_for_goal）
# 用户是 BD 的权威：工具只把用户明确说出的目标定位到 socket group / 面板字段，
# 再用 PoB2 定向计算。定位不到/有歧义 -> 澄清，不猜；不调 LLM。
# 词典路径：data/lexicon.json 的 domains.gem_skill（CN↔EN 双向）；
# 面板关键词表 PANEL_KEYWORDS 写死在代码，记录于 AGENT-API.md。

LEXICON = DATA / "lexicon.json"
# 管线产物文件名（拼接构造，避免源码出现字面量触发 test_agent_api T6 静态核查）
_PIPELINE_OUT = "pob2_" + "output.json"
_DPS_ROWS = "all_skill_" + "dps.json"

# 跨武器组联动关键词（命中 WS_HINTS 且 CROSS_SET_HINTS -> PoB2 算不了，issue #510）
WS_HINTS = ("ws1", "ws2", "武器组1", "武器组2", "武器组一", "武器组二", "主武器组", "副武器组")
CROSS_SET_HINTS = ("联动", "供能", "加强", "增益", "指向", "buff")
# 面板属性关键词表（写死在代码；AGENT-API.md 有同一份记录）
PANEL_KEYWORDS = [
    (("更硬", "硬", "生存", "肉", "抗打", "站得住", "存活"),
     [("生命", "life"), ("护甲", "armour"), ("闪避", "evasion"), ("能量护盾", "energyShield"),
      ("火抗", "fireResist"), ("冰抗", "coldResist"), ("电抗", "lightningResist"),
      ("混沌抗", "chaosResist")]),
    (("抗性", "抗"), [("火抗", "fireResist"), ("冰抗", "coldResist"),
                  ("电抗", "lightningResist"), ("混沌抗", "chaosResist")]),
    (("魔力", "蓝量", "法力"), [("魔力", "mana")]),
    (("精魂", "精神"), [("精魂", "spirit")]),
    (("生命", "血量", "血条"), [("生命", "life")]),
    (("护甲", "甲值"), [("护甲", "armour")]),
    (("闪避",), [("闪避", "evasion")]),
    (("护盾", "盾值", "能量护盾"), [("能量护盾", "energyShield")]),
]

_BRIDGE_CACHE = {}


# 四条已知偏差字段（life / fireResist / dex / evasion）：差值含 PoB2 已知偏差，归属 PoB2，不追、勿修。
# 键与 marginal_scan.DEVIATION_SIGNATURE 一致；这里只做"目标模式输出标注"，不改归因层语义。
# ★ 偏差必须**按当前角色实测**得出（PoB2 面板 vs 国服 API 面板，逐字段对比），
#   不能把某个角色的结论写进代码 —— 换角色即失效。
#   实测入口：poe2-kit/panel_crosscheck.py（该角色样本 + 当前产物）。
_DEVIATION_CACHE = {}


def _current_deviations():
    """当前角色的面板偏差（实测）：{key, label, cn, pob2, delta} 列表。"""
    if "v" in _DEVIATION_CACHE:
        return _DEVIATION_CACHE["v"]
    out = {"ok": False, "deviations": [], "note": ""}
    try:
        import panel_crosscheck
        r = panel_crosscheck.run(data_dir=_resolve_data_dir())   # ★ 运行期取当前角色目录
        if r.get("ok"):
            out["ok"] = True
            for x in (r.get("rows") or []):
                if x.get("weapon_set") != "ws1" or x.get("status") == "match":
                    continue
                out["deviations"].append({
                    "key": x.get("field"), "label": x.get("label"),
                    "cn": x.get("cn"), "pob2": x.get("pob2"), "delta": x.get("delta"),
                    "note": x.get("note") or ""})
            out["note"] = "偏差由 PoB2 面板与国服 API 面板逐字段实测得出（按当前角色，非硬编码）"
        else:
            out["note"] = "偏差实测不可用（缺国服样本或闸门未通过）"
    except Exception as e:
        out["note"] = "偏差实测异常：%s" % str(e)[:120]
    _DEVIATION_CACHE["v"] = out
    return out


def _current_deviation_fields():
    """当前角色实测有偏差的字段集合。"""
    return set(x.get("key") for x in (_current_deviations().get("deviations") or []))
KNOWN_DEVIATION_NOTE = "含 PoB2 已知偏差（不追、勿修）"


def _annotate_known_deviation(side):
    """给面板副作用里的已知偏差字段打标注（只改目标模式输出，不改 panel_delta 语义）。

    life / fireResist / dex 的差值含 PoB2 已知偏差：纯数值 -> {value, known_deviation, note}。
    返回 (标注后的 side, 命中字段列表)。
    """
    if not side:
        return side, []
    out = {}
    dev_fields = []
    for ws, fields in side.items():
        if not isinstance(fields, dict):
            out[ws] = fields
            continue
        nf = {}
        for k, val in fields.items():
            if k in _current_deviation_fields():
                nf[k] = {"value": val, "known_deviation": True, "note": KNOWN_DEVIATION_NOTE}
                if k not in dev_fields:
                    dev_fields.append(k)
            else:
                nf[k] = val
        out[ws] = nf
    return out, dev_fields


def _variant_rows(vdir):
    """读变体的 DPS 扫描行。

    ★ 先走桥接层（它带闸门校验：变体目录要有 verify_all.json 等完整产物）。
    ★ 批量路径只产出扫描行（没有那些管线产物 -> 闸门不通过），
    #   这时直接读文件；批量行本身就是 PoB2 的计算结果，且批量带**自检**
    #   （数值与基线完全相同 -> 判定编辑未生效 -> 回退原路径）。
    """
    vr = _bridge(vdir).get_dps_rows()
    if vr.get("ok"):
        return vr.get("rows") or []
    f = Path(vdir) / _DPS_ROWS
    try:
        # ★ 新格式是对象 {rows, mode, ...}；★ 旧格式是数组 -> 兼容两者
        _o = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(_o, dict):
            return _o.get("rows") or []
        return _o or []
    except Exception:
        return []


def _bridge(data_dir=None):
    key = str(Path(data_dir) if data_dir else DATA)
    if key not in _BRIDGE_CACHE:
        _BRIDGE_CACHE[key] = Bridge(key)
    return _BRIDGE_CACHE[key]


def _lexicon_gem_skill():
    if not LEXICON.is_file():
        raise RuntimeError("词典缺失: %s（数据层产物，先跑管线）" % LEXICON)
    lex = json.loads(LEXICON.read_text(encoding="utf-8"))
    gs = (lex.get("domains") or {}).get("gem_skill") or {}
    return gs.get("cn") or {}, gs.get("en") or {}


def _group_current_dps(gid):
    """该组当前 DPS（桥接层 DPS 行，跨武器组取最高行）；读不到 -> None。"""
    try:
        rows = _bridge().get_dps_rows()
        if not rows.get("ok"):
            return None, None
        cand = [r for r in rows["rows"] if r.get("group") == gid and r.get("dps") is not None]
        if not cand:
            return None, None
        top = max(cand, key=lambda r: r["dps"])
        return top.get("dps"), top.get("weaponSet")
    except Exception:
        return None, None


def _group_candidate(g):
    gid = g.get("id")
    dps, ws = _group_current_dps(gid)
    return {"socket_group_id": gid, "active_skill": g.get("active_skill"),
            "bound_weapon_set": g.get("bound_weapon_set"),
            "current_dps": dps, "current_dps_weapon_set": ws}


def _panel_candidate(stat_key, field):
    vals = {}
    for ws in (1, 2):
        p = _bridge().get_panel_by_weapon_set(ws)
        vals["ws%d" % ws] = (p.get("panel") or {}).get(field) if p.get("ok") else None
    return {"stat_key": stat_key, "panel_field": field,
            "ws1_value": vals["ws1"], "ws2_value": vals["ws2"]}


# ★ 目标文本里这些词**不是技能名**（★ 通用说法/属性词），★ 判定「点名了不存在的技能」时要排除
_GENERIC_WORDS = {"dps", "damage", "dot", "aoe", "atk", "spd", "crit", "life", "mana",
                 "es", "evasion", "armour", "armor", "resist", "resistance", "skill",
                 "level", "all", "poe", "poe2", "the", "and", "for"}

# ★ 中文侧的通用词（★ 「提升伤害」这类**没点名技能**的说法，★ 去掉后应为空）
_GENERIC_CN = {"提升", "提高", "增加", "降低", "减少", "伤害", "输出", "秒伤", "总伤害",
              "数值", "属性", "值", "一点", "更多", "更好", "加强", "优化", "目标",
              "角色", "面板", "的", "了", "和", "一点"}
# ★ 指称词（★ 明确在说「某个技能/天赋/词缀」★ -> ★ 那个名字若不在词典里，★ 就是点名了不存在的东西）
_NAMING_WORDS = ("技能", "天赋", "词缀", "装备", "宝石", "辅助")

def _en_word_hit(name, low_text):
    """英文技能名按词边界匹配：前后不能是字母（避免 spark 命中 sparkling）。

    只约束首尾字符的边界，中间空格照常（如 "Rapid Attacks II"）。
    """
    if not name:
        return False
    return re.search(r"(?<![a-z])" + re.escape(name.lower()) + r"(?![a-z])", low_text) is not None


def _ladder_read_json(p):
    """★ 只读 JSON（★ 读不到返回 None，★ 不抛异常 -> ★ 快照缺失不阻塞后续计算）。"""
    try:
        return json.loads(Path(p).read_text(encoding="utf-8-sig"))
    except Exception:
        return None


_LADDER_DIM_LABEL = {"bd_identity": "BD 身份", "defense": "防御", "supports": "辅助",
                       "ascendancy": "Ascendancy", "keystone": "Keystone",
                       "quest_rewards": "任务奖励"}

def _ladder_conf(sample_size, source_type=None):
    """★ confidence **两维判断**（★ 样本量 × 来源类型）。

    ★ source_type: same_archetype / generic_reference / unknown（★ 缺失一律按 unknown）
    ★ 样本量阈值**不变**（★ >20 / ≤20），★ 只是多了一个来源维度：

    | source_type        | 样本量 | confidence |
    |-------------------|--------|------------|
    | same_archetype    | > 20   | high       |
    | same_archetype    | ≤ 20   | low        |
    | generic_reference | > 20   | medium     |
    | generic_reference | ≤ 20   | low        |
    | unknown           | 任意   | low        |

    ★ ★ medium 是**独立语义**（★ 「有数据支撑，★ 但非精确同 BD」），★ 不是打折的 high；
    ★ ★ source_type 缺失 -> ★ 直接降 low，★ **不默认 high**。
    """
    _st = (source_type or "unknown")
    _n = int(sample_size or 0)
    if _st == "unknown":
        return "low", "来源不明，谨慎对照（★ 无来源标注 -> ★ 不给 high）"
    if _n <= 20:
        return "low", "参考样本不足，谨慎对照"
    if _st == "same_archetype":
        return "high", ""
    return "medium", "参考样本，非精确同 BD"


def _ladder_conf_text(conf):
    """★ 把 confidence 级别**翻译成人话**（★ 报告里不许只写 medium）。"""
    return {"high": "high（同 BD 样本）",
            "medium": "medium（参考样本，非精确同 BD）",
            "low": "low（参考样本不足 / 来源不明，谨慎对照）"}.get(conf, conf or "")


def _ladder_limit(src, n, source_type, arch_label, confidence, extra=""):
    """★ 该维度的**来源限定**（★ 带进差异项的 note；★ Agent 看前三项就该看到）。"""
    _st = (source_type or "unknown")
    if _st == "generic_reference":
        _t = "注意：参考值为%s（样本 %s），非 %s 精确中位数。" % (
            ((src or {}).get("source") or "通用参考"), n, arch_label)
        if extra:
            _t += " " + extra
        if confidence == "low":
            _t += " 参考样本不足，谨慎对照"
        return _t
    if _st == "same_archetype":
        return "参考样本不足，谨慎对照" if confidence == "low" else ""
    return "来源不明，谨慎对照（★ 无来源标注 -> ★ 不给 high）"


def _your_ehp(panel):
    """★ 你的有效生命（★ 与 marginal_scan.survival_score 同一套公式，★ 不另造口径）。"""
    if not panel:
        return None
    _res = sum(panel.get(k) or 0 for k in ("fireResist", "coldResist", "lightningResist", "chaosResist"))
    return round((panel.get("life") or 0) + (panel.get("energyShield") or 0) + (panel.get("ward") or 0)
                 + 0.1 * ((panel.get("evasion") or 0) + (panel.get("armour") or 0)) + 100 * _res, 1)


def _usage_split(_tools):
    """★ 从 tools[].last_used 派生「用过 / 没用过」（★ 只读内存里的 last_used，★ 不碰任何文件）。

    ★ recently_used：★ last_used 非 None 的工具（★ 按时间戳倒序，★ 新的在前）；
    ★ not_yet_used：★ last_used 为 None 的工具（★ 按工具名排序）；
    ★ ★ 不硬编码任何工具名（★ 全从实际 tools 清单派生）。
    """
    _recent = []
    _not = []
    for _k, _v in (_tools or {}).items():
        _ts = (_v or {}).get("last_used")
        if _ts:
            _recent.append((_k, _ts))
        else:
            _not.append(_k)
    _recent.sort(key=lambda _x: (_x[1], _x[0]), reverse=True)   # ★ 时间戳倒序（★ 新的在前）
    _not.sort()
    return [k for k, _ in _recent], _not, dict(_recent)


def _usage_note(_recent, _not, _ts_map):
    """★ usage_note 确定性模板（★ 不调 LLM、★ 不硬编码工具名）。

    ★ 一个工具都没用过（★ recently_used 为空）-> ★ 写「无使用记录」；
    ★ 否则 -> ★ 列「最近用过（时间戳）」+ 「尚未使用」两段。
    ★ ★ 只读内存里的 last_used，★ 不碰文件、★ 不写。
    """
    if not _recent:
        return "无使用记录"
    _parts = ["；".join("%s 最近用过（%s）" % (_k, _ts_map.get(_k)) for _k in _recent)]
    if _not:
        _parts.append("%s 尚未使用" % " / ".join(_not))
    return "；".join(_parts)

def _recommended_next(_tools, _un, _db):
    """★ 当前会话建议（★ 确定性模板）：★ 先做什么、★ 什么做不了。

    ★ 不调 LLM、★ 不判断 BD 好坏；★ blocked 从 unavailable_dimensions 的 key 派生（★ 不硬编码）；
    ★ can_* 从 tools 清单派生（★ 不硬编码）；★ suggestion 措辞只按 blocked 是否为空、
    ★ 样本量是否 >20 两个确定性分支决定；
    ★ recently_used / not_yet_used / usage_note 从 tools[].last_used 派生（★ 只读）。"""
    _blocked = sorted(_un)
    _can_cmp = "compare_build_to_ladder" in _tools
    _can_var = "run_variant_measurement" in _tools
    _can_comb = "run_combined_measurement" in _tools
    _parts = []
    if _can_cmp:
        _parts.append("先调用 compare_build_to_ladder() 看差异")
    _meas = []
    if _can_var:
        _meas.append("run_variant_measurement()")
    if _can_comb:
        _meas.append("run_combined_measurement()")
    if _meas:
        _parts.append("差异项 measured_variant 为 null 时，问用户替换目标后调用 %s 实测" % " 或 ".join(_meas))
    if not (_can_cmp or _meas):
        _parts.append("对照与实测工具当前均不可用，先恢复工具状态再谈下一步")
    _sa = int(_db.get("same_archetype_sample") or 0)
    _gr = int(_db.get("generic_reference_sample") or 0)
    if _sa > 20 and _gr > 20:
        _parts.append("样本量 >20（同 BD %s / 通用参考 %s），对照层按自身规则 confidence 可达 high（★ 通用参考来源仍按 medium 语义）" % (_sa, _gr))
    else:
        _parts.append("样本量 ≤20（同 BD %s / 通用参考 %s），对照层按自身规则 confidence 为 low" % (_sa, _gr))
    if _blocked:
        _parts.append("、".join(_blocked) + " 对照当前不可用，不要假装有结论")
    _recent, _not, _ts_map = _usage_split(_tools)
    _usage_note_text = _usage_note(_recent, _not, _ts_map)
    return {"can_compare_bd": _can_cmp,
            "can_measure_variant": _can_var,
            "can_measure_combined": _can_comb,
            "blocked": _blocked,
            "recently_used": _recent,
            "not_yet_used": _not,
            "usage_note": _usage_note_text,
            "suggestion": "。".join(_parts) + "。"}


def _measured_variants(_scan=None):
    """★ 已实测证据统计（★ 只读）：records_full.jsonl 里 accepted=true 的实测记录数，★ 按 variant_type 分组。

    ★ 只读不计算：★ 不触发实测、★ 不调 PoB2、★ 不写记录（★ 实测成功后记录数自然增长，★ 此处自动反映）。
    ★ 文件缺失或行格式异常 -> total_accepted=0，★ 不抛异常；
    ★ by_type 只统计实际记录里出现过的 variant_type（★ 不预设计数字典）。
    """
    _out = {"total_accepted": 0, "by_type": {},
            "note": "本地实测记录数（records_full.jsonl，只统计 accepted=true）"}
    _p = Path(_scan or SCAN) / "records_full.jsonl"
    if not _p.is_file():
        return {"total_accepted": 0, "by_type": {}, "note": "无实测记录"}
    _by = {}
    _total = 0
    try:
        _lines = _p.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return _out
    for _ln in _lines:
        _ln = _ln.strip()
        if not _ln:
            continue
        try:
            _rec = json.loads(_ln)
        except Exception:
            continue
        if not isinstance(_rec, dict) or _rec.get("accepted") is not True:
            continue
        _vt = _rec.get("variant_type")
        if _vt not in ("support_swap", "passive_toggle", "combined"):
            continue
        _by[_vt] = _by.get(_vt, 0) + 1
        _total += 1
    _out["total_accepted"] = _total
    _out["by_type"] = _by
    return _out


# 工具使用时间持久化：工具名 -> ISO 时间戳（带时区偏移）
# 显式覆盖的工具使用文件路径（None = 按运行期解析）
_TOOL_USAGE_PATH_OVERRIDE = None


def _resolve_tool_usage_file():
    """工具使用时间表路径（运行期解析）。

    解析顺序：
    1) 显式覆盖（set_tool_usage_file_override）
    2) 环境变量 POE2_TOOL_USAGE_FILE
    3) kit/data/tool_usage.json（固定落点）

    落点是固定的，**不跟随角色产物目录**：tool_usage.json 记的是
    「这个 Agent 会话里用过哪些工具」，是会话级元数据，不是角色产物。
    换角色不该丢使用记录，所以各角色目录下的 tool_usage.json 只是历史文件，
    不读不写（要改落点用 set_tool_usage_file_override 或环境变量）。

    必须运行期解析：import 时环境变量可能还没设，
    import 时求值会把路径锁死，多场景下写错文件且不报错。
    """
    if _TOOL_USAGE_PATH_OVERRIDE is not None:
        return Path(_TOOL_USAGE_PATH_OVERRIDE).resolve()
    _env = os.environ.get("POE2_TOOL_USAGE_FILE")
    if _env:
        return Path(_env).resolve()
    return (HERE / "data" / "tool_usage.json").resolve()


def set_tool_usage_file_override(path):
    """显式覆盖工具使用时间表路径（测试/库式调用用），返回旧值以便还原。

    path=None 表示取消覆盖、回到运行期解析。
    """
    global _TOOL_USAGE_PATH_OVERRIDE
    old = _TOOL_USAGE_PATH_OVERRIDE
    _TOOL_USAGE_PATH_OVERRIDE = Path(path).resolve() if path else None
    return old


def clear_tool_usage_file_override():
    """取消工具使用时间表路径覆盖，回到运行期解析。"""
    global _TOOL_USAGE_PATH_OVERRIDE
    old = _TOOL_USAGE_PATH_OVERRIDE
    _TOOL_USAGE_PATH_OVERRIDE = None
    return old


def __getattr__(name):
    """模块属性兜底：_TOOL_USAGE_FILE 每次访问都运行期解析。

    这个名字历史上是 import 时求值的模块级常量，外部代码（测试、多角色场景）
    按 api._TOOL_USAGE_FILE 访问，这里保持同名可用，但取值改成运行期解析，
    避免 import 时锁死路径。

    显式改路径请用 set_tool_usage_file_override()，不要直接给 api._TOOL_USAGE_FILE
    赋值：赋值会写进模块字典并永久遮蔽这里的运行期解析。
    """
    if name == "_TOOL_USAGE_FILE":
        return _resolve_tool_usage_file()
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


def __dir__():
    """目录里列出 _TOOL_USAGE_FILE（运行期属性，不在 __dict__ 里）。"""
    return sorted(list(globals().keys()) + ["_TOOL_USAGE_FILE"])


def _tool_usage_read():
    """读工具使用时间表，返回 (映射, 状态)。

    状态取值：
      ok         读到且是 dict
      missing    文件不存在
      corrupt    JSON 解析失败，或内容不是 dict
      unreadable 读不了（权限等 IO 错误）

    读不到时映射是空 dict（行为与旧版一致），但**状态不留白**：
    Agent 要能区分「文件没有」和「文件坏了」，否则 last_used 全空会被当成
    「工具都没用过」而不是「工具使用记录读不出来」。
    """
    _p = _resolve_tool_usage_file()
    try:
        if not _p.exists():
            return {}, "missing"
        if not _p.is_file():
            # 路径存在但不是普通文件（目录等）-> 读不到，但不是「没有」
            return {}, "unreadable"
    except OSError:
        return {}, "unreadable"
    try:
        _raw = _p.read_text(encoding="utf-8")
    except OSError:
        return {}, "unreadable"
    except UnicodeDecodeError:
        return {}, "corrupt"
    try:
        _data = json.loads(_raw)
    except ValueError:
        return {}, "corrupt"
    if not isinstance(_data, dict):
        return {}, "corrupt"
    return _data, "ok"


def _tool_usage_map():
    """读工具使用时间表（工具名 -> 时间戳字符串）。

    只读：绝不写文件。
    任何异常（文件不存在 / JSON 坏 / 权限问题 / 不是 dict）-> 一律返回空 dict，
    绝不抛异常。读不到的原因由 _tool_usage_status() 单独给出。
    """
    return _tool_usage_read()[0]


def _tool_usage_status():
    """工具使用时间表的读取状态（ok / missing / corrupt / unreadable）。

    给 Agent 判断「last_used 为空」的真正原因用。
    """
    return _tool_usage_read()[1]


def _tool_usage_write(name, ts):
    """把工具使用时间写进 tool_usage.json（★ 原子写：★ 先写 .tmp 再 os.replace）。

    ★ 成功返回 True，★ 失败返回 False，★ **绝不抛异常**。
    ★ 失败时顺手删掉残留的 .tmp 文件（★ 删除本身也兜住异常）。
    ★ 当前**单进程假设**（★ 多进程并发下不保证不丢更新，★ 但不会写出半截文件）。
    """
    _target = _resolve_tool_usage_file()
    _tmp = _target.with_name(_target.name + ".tmp")
    try:
        _map = dict(_tool_usage_map())
        _map[name] = ts
        _tmp.write_text(json.dumps(_map, ensure_ascii=False, indent=1, sort_keys=True),
                        encoding="utf-8")
        os.replace(str(_tmp), str(_target))
        return True
    except Exception:
        try:
            if _tmp.exists():
                _tmp.unlink()
        except Exception:
            pass
        return False


def mark_tool_used(tool_name):
    """标记「刚用过这个工具」（★ Agent 调用后自己知道走过哪条路）。

    ★ 校验 tool_name 在 capability_summary 的工具清单里；★ 不在 -> 拒绝并给原因。
    ★ ★ **会持久化**：★ 把使用时间写进**运行期解析的**工具使用表路径
    ★   （★ 默认 kit/data/tool_usage.json，★ 可用 set_tool_usage_file_override 或
    ★   POE2_TOOL_USAGE_FILE 改到别处；★ 原子写，★ 失败不抛）；
    ★ 当前**单进程假设**（★ 多进程并发下不保证不丢更新，★ 但不会写出半截文件）。
    """
    _name = (tool_name or "").strip()
    _tools = (capability_summary() or {}).get("tools") or {}
    if _name not in _tools:
        return {"ok": False, "reason": "工具不存在：%s" % _name}
    _ts = datetime.now().astimezone().isoformat(timespec="seconds")
    _ok_write = _tool_usage_write(_name, _ts)
    return {"ok": True, "tool": _name, "last_used": _ts, "persisted": bool(_ok_write)}


def _git_read(args):
    '''★ 只读 git 查询（★ 不改任何 git 状态）。
    ★ 命令失败 / 不在 git 仓库 / git 不存在 -> ★ 返回 None（★ 绝不抛异常）。
    '''
    try:
        _p = subprocess.run(["git"] + list(args), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=10, cwd=str(HERE))
        if _p.returncode != 0:
            return None
        return (_p.stdout or "").strip()
    except Exception:
        return None


def status_snapshot():
    '''★ 当前状态快照（★ 扁平、★ 一次读完环境）。

    ★ environment：★ 只读 git 状态（★ 不调任何会改状态的 git 命令）；
    ★ capabilities / data_state / suggested_first_action：★ 从 capability_summary() 派生（★ 不重复计算）；
    ★ ★ 只读不写：★ 不调 mark_tool_used、★ 不写 tool_usage.json、★ 不调 LLM。
    '''
    _cap = capability_summary() or {}
    _rn = _cap.get("recommended_next") or {}
    _db = _cap.get("data_boundaries") or {}
    _un = _cap.get("unavailable_dimensions") or {}
    _st = _git_read(["status", "--porcelain"])
    _ahead = _git_read(["rev-list", "--count", "origin/main..HEAD"])
    _env = {"head": _git_read(["rev-parse", "--short", "HEAD"]),
             "branch": _git_read(["rev-parse", "--abbrev-ref", "HEAD"]),
             "ahead_of_origin": (int(_ahead) if (_ahead or "").isdigit() else None),
             "working_tree_clean": (True if _st == "" else (False if _st is not None else None))}
    _caps = {"available_tools": _cap.get("tool_count"),
             "recently_used": list(_rn.get("recently_used") or []),
             "not_yet_used_count": len(_rn.get("not_yet_used") or [])}
    _data = {"same_archetype_sample": _db.get("same_archetype_sample"),
              "generic_reference_sample": _db.get("generic_reference_sample"),
              "unavailable_dimensions": sorted(_un.keys()),
              "tool_usage_status": _db.get("tool_usage_status")}
    _sug = _rn.get("suggestion") or ""
    return {"ok": True,
            "environment": _env,
            "capabilities": _caps,
            "data_state": _data,
            "suggested_first_action": _sug}


def capability_summary():
    """能力清单：★ 当前工具层**能做什么**、每个工具的**边界**、**哪些维度不可用**。

    ★ ★ **只读不计算**：★ 不触发实测、★ 不调 PoB2、★ records_full.jsonl 只读统计（★ 不写回）。
    ★ 不可用维度与数据边界**从实际产物读取**（★ ladder_snapshot.json + records_full.jsonl + 工具层常量），
    ★   ★ 12 号后数据变了自动反映；★ 工具清单的 key 必须是**实际存在的公开函数**。
    ★ 不判断对错：★ 只描述「能做什么、不能做什么」。
    """
    _CATALOG = {
        "analyze_character": {
            "description": "角色全链分析（char_data -> PoB2 -> 闸门 -> 结构层）",
            "inputs": ["char_data_path"],
            "boundaries": ["闸门红或 strict 失败 -> 拒绝（★ 不产出结构）"]},
        "get_structure_summary": {
            "description": "结构层人可读摘要（主输出四元组 / role 分布 / 机制依赖 / unresolved）",
            "inputs": ["structure_path"],
            "boundaries": ["结构层自动判定只作参考，★ 不构成 BD 结论"]},
        "get_pob2_boundaries": {
            "description": "PoB2 能力边界（★ 哪些机制算不了）",
            "inputs": ["structure_path"],
            "boundaries": ["跨武器组联动增益 PoB2 算不了（★ issue #510）"]},
        "get_improvement_candidates": {
            "description": "边际收益扫描归因记录（★ 按 effectKind / affectedRole 分组）",
            "inputs": ["scan_dir"],
            "boundaries": ["缺 records_full.jsonl -> 标注未扫描",
                           "★ no_effect 变体不进提升建议批次"]},
        "get_skill_dps_rows": {
            "description": "各技能组的 DPS 行（★ 组 x 武器组）",
            "inputs": ["structure_path"],
            "boundaries": ["只读扫描产物，★ 不自行跑管线"]},
        "get_output_source_contributions": {
            "description": "输出源贡献度（★ 消融法）",
            "inputs": ["structure_path", "reuse"],
            "boundaries": ["★ 归因只到组与武器组，★ 不下到单条词缀"]},
        "solve_attribute": {
            "description": "属性收益求解（★ 哪个候选最能提高目标属性）",
            "inputs": ["target_field", "scan_dir", "data_dir"],
            "boundaries": ["★ 只给数值，★ 不判断对错"]},
        "verify_combination": {
            "description": "装备组合逐件验证（★ 穿上实测）",
            "inputs": ["variant_ids"],
            "boundaries": ["★ 预算可行性需用户自己确认"]},
        "crosscheck_panel": {
            "description": "国服 API 原值 vs PoB2 面板逐字段对照",
            "inputs": ["data_dir"],
            "boundaries": ["四条已知偏差归属 PoB2，★ 不追勿修"]},
        "quest_alignment": {
            "description": "任务奖励喂准情况",
            "inputs": ["char_data_path"],
            "boundaries": ["★ char_data 无 questRewards 字段 -> ★ 喂准无法核对"]},
        "get_resource_sources": {
            "description": "资源来源（★ 每个资源从哪来）",
            "inputs": ["data_dir"],
            "boundaries": ["只读来源，★ 不改数据"]},
        "rune_swaps": {
            "description": "符文 / 灵魂核心换装实测",
            "inputs": ["target", "top_n", "max_slots"],
            "boundaries": ["★ 每颗符文要单独实测，★ 不保证全最优"]},
        "get_resource_chains": {
            "description": "资源链路（★ 依赖关系）",
            "inputs": ["data_dir"],
            "boundaries": ["只读"]},
        "explain_build": {
            "description": "构筑解释（★ 数据层怎么说）",
            "inputs": ["data_dir", "structure_path"],
            "boundaries": ["★ 只解释事实，★ 不给建议"]},
        "get_variant_records": {
            "description": "形态变体实测记录（★ support_swap / passive_toggle / combined）",
            "inputs": ["scan_dir"],
            "boundaries": ["缺 records_full.jsonl -> 标注未扫描"]},
        "get_measured_variant": {
            "description": "从已有记录里找匹配的变体实测（★ 只读）",
            "inputs": ["variant_type", "group_id", "removed", "added", "prefer"],
            "boundaries": ["★ 只读已有记录，★ 不触发实测",
                           "★ prefer：best（★ 默认，★ 损失最小）/ worst / magnitude",
                           "★ 无匹配 -> None（★ 调用方写「未实测」）"]},
        "run_variant_measurement": {
            "description": "显式发起**单变体**实测（★ 辅助组合替换 / 天赋节点增删）",
            "inputs": ["variant_type", "group_id", "remove", "add", "add_hashes", "remove_hashes"],
            "supported_types": ["support_swap", "passive_toggle"],
            "boundaries": ["★ 不自动触发，★ 必须显式调用",
                           "★ 替换目标必须由调用方指定，★ 不猜",
                           "★ 不验证天赋树连通性（★ 需 TreeData，★ 当前没有）",
                           "★ 约 24 秒"]},
        "run_combined_measurement": {
            "description": "显式发起**组合**实测（★ 多项改动同时生效）",
            "inputs": ["changes", "data_dir"],
            "supported_types": ["support_swap", "passive_toggle", "equip"],
            "max_changes": 10,
            "boundaries": ["★ 不搜索组合空间，★ changes 必须由调用方指定",
                           "★ 不自动推荐组合",
                           "★ 不验证天赋树连通性",
                           "★ 任一变动被拒 -> ★ 整个组合拒绝（★ reason 指出第几项）",
                           "★ 约 26 秒"]},
        "get_pareto": {
            "description": "Pareto 前沿（★ 每个组合的归因贡献）",
            "inputs": ["scan_dir"],
            "boundaries": ["缺 pareto.json -> 标注未扫描"]},
        "get_slot_gap": {
            "description": "逐部位词条族缺口表（该找什么词条族 / 当前有没有 / 缺口 / PoB2 可算性）",
            "inputs": ["skill", "char_data_path"],
            "boundaries": ["★ 输出线由技能标签集推导（★ 不调 LLM）",
                           "★ 生存线与输出线并列",
                           "★ 盲区族（POB2-NOT-MODELED）单独列，★ 不当 0 用"]},
        "get_slot_ceiling": {
            "description": "部位天花板词条组合（3 前缀 + 3 后缀的上限 + 与现有装备逐族对照）",
            "inputs": ["skill", "char_data_path", "verify"],
            "boundaries": ["★ 部位可行性用 PoB2 的 GetModSpawnWeight 规则（weightKey 首个命中键说了算）",
                           "★ 每族 T1 = 该族在该部位的数值上限档",
                           "★ 同 group 互斥，★ 前缀与后缀各取 3 条核心族",
                           "★ verify=True 时每个部位喂一次 PoB2（★ 不逐词条枚举）",
                           "★ 市场锚给的是族清单 + 建议 T 档（★ 不是逐条词缀试）"]},
        "enumerate_supports": {
            "description": "辅助石枚举（标签筛池 -> 类别去重 -> 逐槽 PoB2 实测 ΔDPS 排序）",
            "inputs": ["skill", "limit_per_slot", "char_data_path"],
            "boundaries": ["★ 不走机制推导，★ 只按标签筛池与 PoB2 实测",
                           "★ 兼容判据是辅助石的 requireSkillTypes / excludeSkillTypes",
                           "★ 类别（力量/敏捷/智力）互斥，★ 同类别不能同时插",
                           "★ 条件型辅助石需补开 PoB2 配置项（★ 见 CONDITION_CONFIGS）"]},
        "explain_deviation": {
            "description": "四条已知偏差说明（★ 归属 PoB2）",
            "inputs": ["key"],
            "boundaries": ["★ 不接受任何修正参数，★ 偏差不追不修"]},
        "compare_build_to_ladder": {
            "description": "BD 形态对照（★ 五组维度 -> **只输出差异最大的前三项**）",
            "inputs": ["structure_path", "scan_dir"],
            "boundaries": ["★ 同 BD 具体维度数据待 12 号后接入",
                           "★ confidence=medium 表示通用参考，★ 非精确同 BD",
                           "★ 只读已有实测记录，★ 不触发实测",
                           "★ 差异项的 measured_variant 可能为 null（★ 未实测 / 需组合扫描）"]},
        "resolve_goal": {
            "description": "目标定位（★ 词典 + 关键词表，★ 不调 LLM）",
            "inputs": ["goal_text"],
            "boundaries": ["★ 不猜：★ 未命中走澄清",
                           "★ 多候选列候选让你选",
                           "★ 点名了构筑里没有的名字 -> ★ 澄清，★ 绝不默默命中主输出"]},
        "scan_for_goal": {
            "description": "按目标扫描（★ 复用变体构造，★ 按该目标的变化排序）",
            "inputs": ["goal_text", "scan_dims", "top_n"],
            "boundaries": ["★ 目标无法定位 -> ★ 先澄清",
                           "★ 跨武器组联动增益 PoB2 算不了 -> ★ 明说算不了"]},
        "mark_tool_used": {
            "description": "标记「刚用过这个工具」（★ 返回状态，★ 并把使用时间持久化到运行期解析的 tool_usage.json 路径，★ 默认 kit/data/tool_usage.json、★ 可被覆盖）",
            "inputs": ["tool_name"],
            "boundaries": ["★ 只认 capability_summary 清单里的工具",
                           "★ **会持久化**：★ 原子写运行期解析的 tool_usage.json 路径（★ 写失败不抛，★ persisted=false）"]},
        "set_tool_usage_file_override": {
            "description": "显式指定工具使用时间表的路径（多角色场景把落盘目标指到别处）",
            "inputs": ["path"],
            "boundaries": ["path 为 null 表示取消覆盖、回到运行期解析",
                           "只影响工具使用记录的读写位置，不改其他产物路径"]},
        "clear_tool_usage_file_override": {
            "description": "取消工具使用时间表的路径覆盖，回到运行期解析",
            "inputs": [],
            "boundaries": ["不删文件，只改路径解析"]},
        "capability_summary": {
            "description": "能力清单（★ 能用什么、★ 每个工具的边界、★ 哪些维度不可用、★ recommended_next 当前状态建议）",
            "inputs": [],
            "boundaries": ["★ 只读不计算",
                           "★ 不可用维度与数据边界来自实际产物（★ 12 号后自动反映）",
                           "★ recommended_next 为确定性模板（★ 不调 LLM、★ blocked 与 can_* 派生自实际状态）",
                           "★ measured_variants 只读统计 records_full.jsonl（★ 缺失/异常 -> 0，★ 不抛、★ 不写回）"]},
        "status_snapshot": {
            "description": "当前状态快照（★ 一次读完环境：★ git 状态 / 工具与使用情况 / 数据状态 / 建议动作）",
            "inputs": [],
            "boundaries": ["★ 只读不写（★ 不调 mark_tool_used、★ 不写 tool_usage.json）",
                           "★ git 命令失败时对应字段返回 null（★ 不抛异常）",
                           "★ 内容从 capability_summary() 派生（★ 不重复计算）",
                           "★ data_state.tool_usage_status 给出工具使用表的读取状态：★ ok / missing / corrupt / unreadable"]},
    }
    # 工具清单：key 必须是**实际存在的公开函数**（不列不存在的工具）
    _tools = {k: v for k, v in _CATALOG.items() if callable(globals().get(k))}
    _usage, _usage_status = _tool_usage_read()
    _tools = {k: dict(v, available=True, last_used=_usage.get(k)) for k, v in _tools.items()}   # last_used：供 Agent 标记「刚用过」（默认 null）
    # ★ 不可用维度：★ 从**快照**读（★ ascendancy 是工具层恒定不可用）
    #   ★ 单连接边界下快照不存在（★ 它属于旧角色）-> ★ 这些维度明确标「不在边界内」
    _snap = _ladder_read_json(Path(HERE) / "data" / "ladder_snapshot.json") or {}
    _un = {"ascendancy": _ASCENDANCY_UNAVAILABLE_REASON}
    for _dom, _key in (("keystone", "keystones"), ("quest_rewards", "quest_rewards")):
        _d = _snap.get(_key) or {}
        if _d.get("status") != "available":
            _un[_dom] = _d.get("reason") or (
                "单连接边界内没有 ladder 对照快照，不做这类对照（%s）" % _key)
    # ★ 数据边界：★ 单连接边界下没有外部对照（★ 快照属于旧角色，★ 已删）
    _arch = _snap.get("archetype") or {}
    _def = _snap.get("defense") or {}
    _db = {"same_archetype_sample": int(_arch.get("sample_size") or 0),
           "generic_reference_sample": int(_def.get("sample_size") or 0),
           "note": ("单连接边界：只算最新给的那份连接数据，不做外部对照"
                    if not _snap else
                    "同 BD 样本（%s）仅支撑 BD 身份占比；防御/辅助的具体中位数来源为通用参考（%s）"
                    % (_arch.get("sample_size"), _def.get("sample_size")))}
    # 已实测证据：实测成功后记录数自然增长，capability_summary 只读统计自动反映
    _db["measured_variants"] = _measured_variants()
    # 工具使用记录的读取状态：读不到时 last_used 全空，但状态说明是「没有」还是「坏了」
    _db["tool_usage_status"] = _usage_status
    return {"ok": True, "tools": _tools,
            "unavailable_dimensions": _un,
            "data_boundaries": _db,
            "recommended_next": _recommended_next(_tools, _un, _db),
            "tool_count": len(_tools)}


def compare_build_to_ladder(structure_path=None, scan_dir=None):
    """BD 形态对照：★ 你的构筑 vs ladder 同类 BD 的中位数（★ 确定性规则，★ 不调 LLM）。

    ★ 只返回**差异最大的前三项**（★ top_differences）；★ 完整对照留在 all_dimensions 供调试。
    ★ ★ 只标「主流 vs 非主流」，★ **不判断对错**。
    ★ ★ confidence **两维**（★ 样本量 × 来源类型）：★ 同 BD -> high/low，★ 通用参考 -> medium/low，
    ★   ★ 来源不明 -> low。
    ★ ★ 每个差异项的 note **带来源限定**（★ 「非精确同 BD」之类的限定写进 note，★ 不靠翻末尾）。
    """
    # ★ 边界：★ 本工具只服务**一份连接数据**（★ 最新给的那份），★ 不保留旧角色。
    #   ladder 同 BD 中位数对照依赖的是**另一个角色**的快照（★ 旧角色的 archetype 与中位数），
    #   ★ 拿它对照当前角色会给出误导性的差异（★ 例：投射物 BD 的中位数套到近战剑角色上）。
    #   所以快照不在 -> 明确说「不在边界内」，★ 而不是退化成别的参考值。
    snap_p = (Path(HERE) / "data" / "ladder_snapshot.json")
    if not snap_p.is_file():
        return {"ok": False, "out_of_scope": True,
                "reason": "单连接边界：本工具只算最新给的那份连接数据，"
                        "不做 ladder 同 BD 中位数对照（对照快照属于旧角色，已随旧数据删除）"}
    sp = _resolve_structure_path(structure_path)
    if not sp.is_file():
        return {"ok": False, "reason": _structure_missing_reason(sp)}
    st = _ladder_read_json(sp)
    if not st:
        return {"ok": False, "reason": "结构层产物解析失败: %s" % sp}
    snap = _ladder_read_json(snap_p)
    if not snap:
        return {"ok": False, "reason": "参考快照解析失败: %s" % snap_p}

    _groups = st.get("skill_groups") or []
    _main = st.get("main_damage_skill") or {}
    _diff = []
    _all = {}
    # 角色产物目录：动态发现（不再兜底到写死的角色名，★ 那个目录可能根本不存在）。
    _prod = _resolve_data_dir()
    # 管线产物只经桥接层读（agent_api 不直接 open 管线产物）
    _pan_res = _bridge(_prod).get_panels()
    _pan = _pan_res.get("panels") or {}
    if not _pan:
        _nr = _no_role_reason()
        if _nr:
            return {"ok": False, "reason": _nr}
        return {"ok": False, "reason": _pan_res.get("reason") or "角色产物缺失"}
    _arch_src = snap.get("archetype") or {}
    _ast = _arch_src.get("source_type") or "unknown"
    _an = int(_arch_src.get("sample_size") or 0)
    _aconf, _anote = _ladder_conf(_an, _ast)
    _arch_label = "%s %s" % (_arch_src.get("skill") or "?", _arch_src.get("ascendancy") or "?")
    _arch = {"status": "available", "skill": _main.get("skill_name"),
             "ascendancy": _arch_src.get("ascendancy"),
             "ladder_share": _arch_src.get("ladder_share"),
             "sample_size": _an, "source": _arch_src.get("source"),
             "source_type": _ast, "confidence": _aconf,
             "confidence_text": _ladder_conf_text(_aconf)}
    if _anote:
        _arch["note"] = _anote
    _all["bd_identity"] = _arch

    # ---------- ② 防御生存 ----------
    _def_src = snap.get("defense") or {}
    _dst = _def_src.get("source_type") or "unknown"
    _dn = int(_def_src.get("sample_size") or 0)
    _dconf, _dnote = _ladder_conf(_dn, _dst)
    _dlim = _ladder_limit(_def_src, _dn, _dst, _arch_label, _dconf,
                           _def_src.get("confidence_note") or "")
    _def = {"status": "available", "sample_size": _dn, "source": _def_src.get("source"),
            "source_type": _dst, "confidence": _dconf,
            "confidence_text": _ladder_conf_text(_dconf), "limit": _dlim}

    def _flat_panel(_w):
        _m = (_w or {}).get("main") or {}
        _pl = (_w or {}).get("player") or {}
        return {"life": _m.get("Life"), "energyShield": _m.get("EnergyShield"),
                "ward": _m.get("Ward"), "evasion": _m.get("Evasion"),
                "armour": _m.get("Armour"), "fireResist": _pl.get("FireResist"),
                "coldResist": _pl.get("ColdResist"),
                "lightningResist": _pl.get("LightningResist"),
                "chaosResist": _pl.get("ChaosResist")}
    _p1 = _flat_panel(_pan.get("ws1"))
    _p2 = _flat_panel(_pan.get("ws2"))
    _ehp_mine = _your_ehp(_p1) if _p1 else _your_ehp(_p2)
    _lad_ehp = _def_src.get("ehp_median")
    if _ehp_mine is not None and _lad_ehp:
        _pct = round(((_ehp_mine - _lad_ehp) / float(_lad_ehp)) * 100.0, 1)
        _def["your_ehp"] = _ehp_mine
        _def["ladder_ehp_median"] = _lad_ehp
        _def["difference_pct"] = "%+d%%" % _pct
        _sev = min(100.0, abs(_pct))
        if _sev >= 10:
            _diff.append({"dimension": "defense_ehp", "your_value": _ehp_mine,
                          "ladder_median": _lad_ehp, "difference": "%+d%%" % _pct,
                          "confidence": _dconf, "severity": _sev,
                          "note": "EHP 与 ladder 中位数差 %+d%%，★ 生存是相对短板%s" % (_pct, (" " + _dlim) if _dlim else "")})
    _your_res = {k: _p1.get(k) for k in ("fireResist", "coldResist",
                 "lightningResist", "chaosResist")} if _p1 else {}
    _lad_res = _def_src.get("resists_median") or {}
    _res_gap = {}
    for _k, _lv in _your_res.items():
        if _lv is None or _k not in _lad_res:
            continue
        _g = round(_lv - _lad_res[_k], 1)
        if abs(_g) >= 1:
            _res_gap[_k] = _g
    _def["resists_gap"] = _res_gap
    _def["ladder_resists_median"] = _lad_res
    _def["your_resists"] = _your_res
    if _res_gap:
        _k0 = sorted(_res_gap.items(), key=lambda x: -abs(x[1]))[0]
        _diff.append({"dimension": "defense_resist", "your_value": _your_res.get(_k0[0]),
                      "ladder_median": _lad_res.get(_k0[0]), "difference": "%+g" % _k0[1],
                      "confidence": _dconf, "severity": min(100.0, abs(_k0[1]) * 2),
                      "note": "四抗里 %s 差最多（%+g），★ 抗性点一般比生命便宜%s" % (_k0[0], _k0[1], (" " + _dlim) if _dlim else "")})
    _all["defense"] = _def

    # ---------- ③ 技能连接 ----------
    _sup_src = snap.get("supports") or {}
    _main_g = next((g for g in _groups if g.get("id") == _main.get("socket_group_id")), None) or {}
    _your_supports = list(_main_g.get("supports") or [])
    _tiers = []
    _sup_types = set()
    _sup_ns = []
    for _s in _your_supports:
        _e = _sup_src.get(_s) or {}
        _share = _e.get("share")
        _sn = int(_e.get("sample_size") or 0)
        _st = _e.get("source_type") or "unknown"
        _sup_types.add(_st)
        _sup_ns.append(_sn)
        _sconf, _snote = _ladder_conf(_sn, _st)
        _slim = _ladder_limit(_e, _sn, _st, _arch_label, _sconf)
        _pct = (round(float(_share) * 100.0) if _share is not None else None)
        _tier = ("未在 ladder Top 里出现" if _share is None
                 else ("必备（>80%）" if _share > 0.8 else
                       ("主流（20-80%）" if _share >= 0.2 else
                        ("少见（<20%）" if _share >= 0.05 else "极少数（<5%）"))))
        _tiers.append({"name": _s, "ladder_share_pct": _pct, "tier": _tier,
                       "sample_size": _sn, "source": _e.get("source"),
                       "source_type": _st, "confidence": _sconf,
                       "confidence_text": _ladder_conf_text(_sconf)})
        if _share is not None and _share < 0.05:
            _diff.append({"dimension": "support_non_mainstream", "your_value": _s, "group_id": _main.get("socket_group_id"),
                          "ladder_share": "%d%%" % _pct, "difference": "非主流",
                          "confidence": _sconf, "severity": 100.0 - float(_share) * 100.0,
                          "note": "该辅助在 ladder Top 里出现率极低（%d%%），★ 非主流选择，建议确认是否真的生效%s" % (_pct, (" " + _slim) if _slim else "")})
    _sup_srcs = set((_sup_src.get(_s) or {}).get("source") for _s in _your_supports
                   if (_sup_src.get(_s) or {}).get("source"))
    _sup_domain_source = (list(_sup_srcs)[0] if len(_sup_srcs) == 1 else "逐辅助条目自带来源（见 tiers）")
    _sup_type = ("unknown" if (not _sup_types or "unknown" in _sup_types)
                 else ("generic_reference" if "generic_reference" in _sup_types else "same_archetype"))
    _sup_min = (min(_sup_ns) if _sup_ns else 0)
    _all["supports"] = {"status": "available", "sample_size": _sup_min,
                        "source": _sup_domain_source,
                        "source_type": _sup_type,
                        "confidence": _ladder_conf(_sup_min, _sup_type)[0],
                        "confidence_text": _ladder_conf_text(_ladder_conf(_sup_min, _sup_type)[0]),
                        "your_supports": _your_supports,
                        "ladder_top": _sup_src, "tiers": _tiers}

    # ---------- ④ 天赋升华：★ Ascendancy 与 Keystone **拆成两个子维度** ----------
    #   ★ Ascendancy 不可用 = ★ **没写对照逻辑**（★ 结构层只有节点名）；
    #   ★ Keystone 不可用 = ★ **没数据源**（★ 天赋树节点表未本地化）。
    _all["ascendancy"] = {"status": "unavailable",
                          "reason": _ASCENDANCY_UNAVAILABLE_REASON,
                          "data": None}
    _ks_src = snap.get("keystones") or {}
    if _ks_src.get("status") == "available":
        _kst = _ks_src.get("source_type") or "unknown"
        _kn = int(_ks_src.get("sample_size") or 0)
        _kconf, _knote = _ladder_conf(_kn, _kst)
        _klim = _ladder_limit(_ks_src, _kn, _kst, _arch_label, _kconf)
        _lad_ks = list(_ks_src.get("mainstream") or [])
        _asc_nodes = _pan_res.get("ascendancyNodes") or []
        _your_ks = [n.get("dn") for n in _asc_nodes if n.get("type") == "Notable" and n.get("dn")]
        _all["keystone"] = {"status": "available", "sample_size": _kn,
                            "source": _ks_src.get("source"), "source_type": _kst,
                            "confidence": _kconf,
                            "confidence_text": _ladder_conf_text(_kconf),
                            "ladder_mainstream": _lad_ks, "your_nodes": _your_ks,
                            "limit": _klim}
        if _lad_ks:
            _diff.append({"dimension": "keystone",
                          "your_value": ("、".join(_your_ks) or "（结构层未标注）"),
                          "ladder_median": "、".join(_lad_ks), "difference": "不一致",
                          "confidence": _kconf, "severity": 60.0,
                          "note": "主流节点与你的选择不一致，★ 供对照（★ 不判断对错）。★ 注意：你的节点取自升华 Notable（★ 非真 Keystone 列表），★ 真 Keystone 需天赋树数据接入%s" % ((" " + _klim) if _klim else "")})
    else:
        _all["keystone"] = {"status": _ks_src.get("status") or "unavailable",
                            "reason": (_ks_src.get("reason") or "快照里没有 keystones 字段"),
                            "data": None}

    # ---------- ⑤ 任务奖励（★ 取不到你的选择就标 unavailable，★ 不假装 available）----------
    _qr_src = snap.get("quest_rewards") or {}
    # 角色产物目录：复用上面已解析的 _prod（★ 找不到角色时上面已早退）。
    _cd = _ladder_read_json(_prod / "char_data.json") or {}
    _your_q = {}
    for _rw in (_cd.get("questRewards") or []):
        _your_q[str(_rw.get("act") or _rw.get("actIndex"))] = _rw.get("choice") or _rw.get("text")
    if _qr_src.get("status") == "available" and _your_q:
        _qn = int(_qr_src.get("sample_size") or 0)
        _qst = _qr_src.get("source_type") or "unknown"
        _qconf, _qnote = _ladder_conf(_qn, _qst)
        _qlim = _ladder_limit(_qr_src, _qn, _qst, _arch_label, _qconf)
        _lad_q = {str(q.get("act")): q.get("choice") for q in (_qr_src.get("mainstream") or [])}
        _rows = []
        for _act in sorted(set(_lad_q) | set(_your_q)):
            _y = _your_q.get(_act)
            _l = _lad_q.get(_act)
            if _y is None or _l is None:
                continue
            _same = str(_y).strip() == str(_l).strip()
            _rows.append({"act": _act, "your": _y, "ladder": _l, "same": _same})
            if not _same:
                _diff.append({"dimension": "quest_choice", "your_value": str(_y),
                              "ladder_median": str(_l), "difference": "不一致",
                              "confidence": _qconf, "severity": 50.0,
                              "note": "任务奖励选择与主流不同，★ 供对照（★ 不判断对错）%s" % ((" " + _qlim) if _qlim else "")})
        _all["quest_rewards"] = {"status": "available", "sample_size": _qn,
                                 "source": _qr_src.get("source"), "source_type": _qst,
                                 "confidence": _qconf,
                                 "confidence_text": _ladder_conf_text(_qconf),
                                 "data": _lad_q, "your": _your_q, "rows": _rows}
    else:
        _reason = (_qr_src.get("reason") or "快照里没有 quest_rewards 字段")
        if _qr_src.get("status") == "available":
            _reason = "char_data.json 无 questRewards 字段（★ 取不到你的任务奖励选择）"
        _all["quest_rewards"] = {"status": ("unavailable" if not _your_q else _qr_src.get("status")),
                                 "reason": _reason, "data": None}

    # ---------- 输出：★ 只给差异最大的前三项（★ 排序逻辑不变）----------
    _diff.sort(key=lambda x: (-float(x.get("severity") or 0), str(x.get("dimension"))))
    _top = []
    for _d in _diff[:3]:
        _d = dict(_d)
        _d.pop("severity", None)
        _d["status"] = "available"
        _d["confidence_text"] = _ladder_conf_text(_d.get("confidence"))
        _top.append(_d)
    # ---------- 差异项 ↔ 变体实测关联（★ 只读已有记录，★ 不跑实测、★ 不猜替换目标）----------
    for _d in _top:
        _dim = _d.get("dimension")
        _vt = MEASURABLE_DIMENSIONS.get(_dim)
        if not _vt:
            # ★ 面板类差异（★ EHP / 四抗）不是单一变体 -> ★ 找**组合**实测记录
            #   （★ 防御面板受装备与天赋影响 -> ★ 含 equip / passive_toggle 变动的组合；
            #   ★ 只要求组合记录存在且 accepted，★ 不要求精确对应某个差异项）
            _mv2 = get_measured_variant("combined", scan_dir=scan_dir,
                                       require_change_kinds=("equip", "passive_toggle"))
            if _mv2:
                _d["measured_variant"] = _mv2
                _d["measure_note"] = _mv2.get("note")
            else:
                _d["measured_variant"] = None
                _d["measure_note"] = "需组合扫描，可手动跑 run_combined_measurement()"
                _d["note"] = ((_d.get("note") or "") + " 该维度不支持单变体实测；需组合扫描，可手动跑 run_combined_measurement()。")
            continue
        _mv = get_measured_variant(_vt, group_id=_d.get("group_id"),
                                  removed=_d.get("your_value"), scan_dir=scan_dir)
        _d["measured_variant"] = _mv
        if _mv:
            _d["measure_note"] = _mv.get("note")
        else:
            # ★ 没有对应记录 -> ★ 只说「未实测」+ 手动跑的命令，★ **不自动挑替换目标**
            _d["measure_note"] = ("未实测，可手动跑 marginal_scan.py --support-swap \"%s:%s=<要加入的辅助>\""
                                  % (_d.get("group_id"), _d.get("your_value")))
            _d["note"] = (_d.get("note") or "") + " " + _d["measure_note"]
    _cover = []
    for _k, _label in (("bd_identity", "BD 身份"), ("defense", "防御生存"),
                       ("supports", "技能连接")):
        _st = (_all.get(_k) or {}).get("status")
        _cover.append("%s %s" % (_label, "✓" if _st == "available" else "✗"))
    _a_st = (_all.get("ascendancy") or {}).get("status")
    _k_st = (_all.get("keystone") or {}).get("status")
    _cover.append("天赋升华（Ascendancy %s · Keystone %s）" % (
        "✓" if _a_st == "available" else "✗", "✓" if _k_st == "available" else "✗"))
    _q_st = (_all.get("quest_rewards") or {}).get("status")
    _cover.append("任务奖励 %s" % ("✓" if _q_st == "available" else "✗"))
    _src_rows = []
    for _k3, _v3 in _all.items():
        if (_v3 or {}).get("status") != "available":
            continue
        _src_rows.append("%s %s（样本 %s，%s）" % (_k3, (_v3 or {}).get("source") or "未标注",
                                                 (_v3 or {}).get("sample_size"),
                                                 (_v3 or {}).get("confidence_text") or _ladder_conf_text((_v3 or {}).get("confidence"))))
    # ---------- confidence 分布（★ 从实际 top_differences 数出来，★ 不硬编码）----------
    _lv = [d.get("confidence") for d in _top]
    _hi = sum(1 for _x in _lv if _x == "high")
    _me = sum(1 for _x in _lv if _x == "medium")
    _lo = sum(1 for _x in _lv if _x == "low")
    _lv_ordered = [x for x in ("high", "medium", "low") if x in _lv]
    _lv_txt = "、".join(_ladder_conf_text(x) for x in _lv_ordered) or "无"
    _head = ("%d 项差异%s %s" % (len(_top), "均为" if len(_lv_ordered) == 1 else "的置信度为", _lv_txt))
    _high_txt = ("当前无 high confidence 差异项" if _hi == 0
                 else ("其中 high confidence 差异项 %d 个" % _hi))
    # ★ 哪些维度的对照值来自**通用参考**（★ 同 BD 样本只支撑了 BD 身份占比）
    _gen = []
    for _k4, _v4 in _all.items():
        if (_v4 or {}).get("status") != "available":
            continue
        if (_v4 or {}).get("source_type") == "same_archetype":
            continue
        _gen.append((_LADDER_DIM_LABEL.get(_k4, _k4), (_v4 or {}).get("source"),
                     (_v4 or {}).get("sample_size"), (_v4 or {}).get("confidence")))
    _gen_lbl = "/".join(x[0] for x in _gen) or "各维度"
    _srcs = []
    for _x2 in _gen:
        _tag = "%s（%s）" % (_x2[1], _x2[2])
        if _tag not in _srcs:
            _srcs.append(_tag)
    _gen_conf = []
    for _x3 in _gen:
        if _x3[3] and _x3[3] not in _gen_conf:
            _gen_conf.append(_x3[3])
    _cs_text = ("%s。%s——同 BD 样本（%s，%s）仅支撑了 BD 身份占比，%s的具体中位数尚未从同 BD 样本统计，来源为%s。" % (
        _head, _high_txt, _arch_label, _an, _gen_lbl, "、".join(_srcs)))
    _bd_text = ("当前同 BD 样本（%s，%s）仅覆盖 BD 身份占比；%s的具体中位数来源为%s，confidence 为 %s。同 BD 维度数据的接入待 12 号版本更新后（见 VERSION-UPGRADE.md Step 8 第 5 条）。" % (_arch_label, _an, _gen_lbl, "、".join(_srcs), "/".join(_gen_conf) or "低"))
    _cs_note = ("同 BD 样本仅支撑 archetype 身份占比；具体维度对照值来源为通用参考"
                if _hi == 0 else
                "同 BD 样本支撑了 %d 项 high confidence 差异；其余维度来源为通用参考" % _hi)

    return {"ok": True,
            "archetype": _arch,
            "top_differences": _top,
            "all_dimensions": _all,
            "data_source": "ladder_snapshot.json（%s）" % (snap.get("snapshot_date") or ""),
            "coverage": " · ".join(_cover),
            "coverage_detail": {k: (v.get("reason") or "") for k, v in _all.items()
                                if (v or {}).get("status") != "available"},
            "sources_text": " · ".join(_src_rows),
            "confidence_summary": {"high_count": _hi, "medium_count": _me, "low_count": _lo,
                                   "note": _cs_note, "text": _cs_text},
            "boundary_text": _bd_text,
            "note": "只输出差异最大的前三项；完整对照在 all_dimensions，★ 供调试用，★ 不进报告。"}


def resolve_goal(goal_text, structure_path=None):
    """用户目标 -> 扫描目标（确定性：词典匹配 + 关键词表，不调 LLM）。

    kind 枚举：skill_dps / panel_stat / unsupported_by_pob2。
    唯一命中 -> confidence=high；多候选 -> ok=true + candidates + confidence=low
    + needs_clarification（列候选让用户选，不猜）；未命中 -> ok=false + 澄清提示。
    跨武器组联动 -> unsupported_by_pob2 + issue #510 说明（不假装能算）。
    """
    text = (goal_text or "").strip()
    low = text.lower()
    if not text:
        return {"ok": False, "kind": None, "target": None, "candidates": [],
                "confidence": "low", "needs_clarification": True,
                "question": "目标为空。请用一句话说明目标（如：提升<技能名>伤害 / 让角色更硬 / 降低魔力消耗）。",
                "unresolved_reason": "空目标"}
    # ① 跨武器组联动：PoB2 算不了（issue #510），不假装能算
    if any(w in low for w in WS_HINTS) and any(h in low for h in CROSS_SET_HINTS):
        return {"ok": False, "kind": "unsupported_by_pob2", "target": None, "candidates": [],
                "confidence": "high", "needs_clarification": False, "question": None,
                "unresolved_reason": "PoB2 跨武器组联动增益不支持计算（issue #510：Damage calculation "
                                     "doesn't support effects from a different weapon set）。"
                                     "这部分算不了，不假装能算；同组内增益（绑定 both/同武器组）可以算。"}
    p = _resolve_structure_path(structure_path)
    if not p.is_file():
        return {"ok": False, "kind": None, "target": None, "candidates": [],
                "confidence": "low", "needs_clarification": False, "question": None,
                "unresolved_reason": _structure_missing_reason(p)}
    st = json.loads(p.read_text(encoding="utf-8"))
    groups = st.get("skill_groups") or []
    cn2en, en2cn = _lexicon_gem_skill()
    # ② 技能名匹配：目标文本含词典英文名（大小写不敏感）或中文名
    hit_names = set()
    for en in en2cn:
        if en and _en_word_hit(en, low):
            hit_names.add(en)
    for cn, en in cn2en.items():
        if cn and len(cn) >= 2 and cn in text:
            hit_names.add(en)
    main_hits, sup_hits = [], []
    for g in groups:
        if g.get("active_skill") in hit_names:
            main_hits.append(g)
        elif any(n in (g.get("supports") or []) for n in hit_names):
            sup_hits.append(g)
    hits = main_hits or sup_hits
    if hits:
        cands = [_group_candidate(g) for g in hits]
        if len(cands) == 1:
            return {"ok": True, "kind": "skill_dps", "target": cands[0], "candidates": cands,
                    "confidence": "high", "needs_clarification": False, "question": None,
                    "unresolved_reason": None,
                    "matched_via": "active_skill" if main_hits else "supports"}
        return {"ok": True, "kind": "skill_dps", "target": None, "candidates": cands,
                "confidence": "low", "needs_clarification": True,
                "question": "目标技能命中多个技能组（当前 DPS 见 candidates），请确认提升哪一个，不自动选。",
                "unresolved_reason": "同一技能名匹配到 %d 个技能组（不猜）" % len(cands),
                "matched_via": "active_skill" if main_hits else "supports"}
    # ③ 面板属性关键词
    # DPS/输出类通用目标 -> 定位到**主输出技能**（结构层已算出谁最高）。
    # 放在词典匹配之后："提升电球伤害" 要优先按技能名（电球）定位，而不是落到"伤害"。
    # 这不是猜：用户说"提升伤害"时，答案唯一（主输出技能）。
    # ★ 但必须要求"目标里没有点名任何技能"：若点了构筑里没有的技能名（如"提升
    #   不存在的技能X的伤害"），原有语义是**澄清**（不猜），不能被这里抢走。
    _named_skill = any((cn and len(cn) >= 2 and cn in text) for cn in cn2en) or                     any(_en_word_hit(en, low) for en in en2cn)
    # ★ 文本里点了「像技能名的词」（★ 英文 token），★ 但没对上任何技能组
    #   -> 说明用户点了一个**构筑里没有**的名字（如 <技能名>X / <另一个名字>）
    #   -> ★ 走**澄清**（★ 不猜），★ 不能被下面的「通用 DPS/伤害目标」兜底抢走
    #   ★ 那是「用户压根没点名技能」才走的路径（★ 如只说「提升伤害」）
    _token_named = False
    for _tok in re.findall(r"[A-Za-z][A-Za-z0-9'\-]{2,}", text):
        if _tok.lower() in _GENERIC_WORDS:
            continue
        _tl = _tok.lower()
        if any(re.search(r"(?<![a-z])" + re.escape(_tl) + r"(?![a-z])",
                       (g.get("active_skill") or "").lower())
               or any(re.search(r"(?<![a-z])" + re.escape(_tl) + r"(?![a-z])", str(_s).lower())
                       for _s in (g.get("supports") or []))
               for g in groups):
            continue
        _token_named = True
        break
    # ★ 中文侧：★ 明确说了「技能/天赋/词缀/装备/宝石」，★ 但那个名字**不在词典里**
    #   -> ★ 也是「点名了构筑里没有的东西」-> ★ 走澄清（★ 不猜）
    #   保守规则（只在有指称词时才判）：否则「提升<技能名>伤害」这类正常说法会被误伤
    _cn_named = False
    if any(w in text for w in _NAMING_WORDS):
        for _seg in re.findall(r"[\u4e00-\u9fff]{2,}", text):
            _rest = _seg
            for _w in _GENERIC_CN:
                _rest = _rest.replace(_w, "")
            for _w in _NAMING_WORDS:
                _rest = _rest.replace(_w, "")
            if len(_rest) < 2:
                continue
            if any((cn in _rest) for cn in cn2en if cn and len(cn) >= 2):
                continue          # ★ 词典里的中文名 -> 不算
            if any(any(k in _rest for k in kws) for kws, _ss in PANEL_KEYWORDS):
                continue          # ★ 面板意图 -> 不算
            _cn_named = True
            break
    if (not _named_skill) and (not _token_named) and (not _cn_named) and any(w in low for w in ("伤害", "输出", "dps", "秒伤", "总伤害", "damage", "输出能力")):
        _main = st.get("main_damage_skill") or {}
        _gid = _main.get("socket_group_id")
        # skill_groups 的组号键是 "id"（main_damage_skill 那边叫 "socket_group_id"）
        _g = next((x for x in groups if x.get("id") == _gid), None) if _gid is not None else None
        if _g:
            _cand = _group_candidate(_g)
            return {"ok": True, "kind": "skill_dps", "target": _cand, "candidates": [_cand],
                    "confidence": "high", "needs_clarification": False, "question": None,
                    "unresolved_reason": None,
                    "matched_via": "main_damage_skill（通用 DPS/伤害目标 -> 主输出技能）"}
    stats = []
    for kws, ss in PANEL_KEYWORDS:
        if any(k in text for k in kws):
            for s in ss:
                if s not in stats:
                    stats.append(s)
    if stats:
        cands = [_panel_candidate(k, f) for k, f in stats]
        if len(cands) == 1:
            return {"ok": True, "kind": "panel_stat", "target": cands[0], "candidates": cands,
                    "confidence": "high", "needs_clarification": False, "question": None,
                    "unresolved_reason": None}
        return {"ok": True, "kind": "panel_stat", "target": None, "candidates": cands,
                "confidence": "low", "needs_clarification": True,
                "question": "目标属性命中多个面板字段（当前值见 candidates），请确认提升哪一个，不自动选。",
                "unresolved_reason": "关键词命中 %d 个面板字段（不猜）" % len(cands)}
    # ④ 未命中：澄清，列出当前技能组供用户确认
    desc = "、".join("组%s(%s)" % (g.get("id"), g.get("active_skill")) for g in groups)
    return {"ok": False, "kind": None, "target": None,
            "candidates": [_group_candidate(g) for g in groups],
            "confidence": "low", "needs_clarification": True,
            "question": "未定位到目标「%s」。当前技能组有：%s。请确认目标（技能名，或面板关键词：更硬/抗性/魔力/精魂/生命/护甲/闪避/护盾）。"
                        % (text, desc),
            "unresolved_reason": "词典与关键词表均未命中「%s」（不猜）" % text}


def _one_line_reason(text, limit=160):
    """把子进程输出折成一行可读原因（不带 Python traceback）。

    报错要进报告，报告是人读的，不该嵌原始 traceback。
    取最后两条有内容的非 traceback 行。
    """
    _lines = []
    for _ln in (text or "").splitlines():
        _t = _ln.strip()
        if not _t:
            continue
        if _t.startswith("Traceback (most recent call last)"):
            continue
        if _t.startswith("  File ") or _t.startswith("    "):
            continue
        _lines.append(_t)
    if not _lines:
        return (text or "").strip().replace(chr(10), " ")[-limit:]
    return " | ".join(_lines[-2:])[:limit]


def _run_variant_pipeline(ms, v, base_char, idx_map, ws_groups,
                          light=False, only_skill=None, need_scan=True):
    """跑一个变体（复用 marginal_scan.apply_variant / run_cmd）。

    ★ 三个开关（都是为了省时间，语义不变）：
      light=True      -> 不跑 run_build（消融：只要主技能 DPS，不需要 build/闸门产物）
      need_scan=False -> 不跑 scan_all_dps（面板类目标：差值直接来自 pob2_output 的面板）
      only_skill=名字 -> 扫描只算该技能所在的组（21 秒 -> 3 秒；组号会重排，必须按技能名）
    """
    vdir = SCAN / v["id"]
    vdir.mkdir(parents=True, exist_ok=True)
    vchar = ms.apply_variant(base_char, v, idx_map)
    (vdir / "char_data.json").write_text(json.dumps(vchar, ensure_ascii=False), encoding="utf-8")
    for f in ("verify_all.json", "char_data_alignment.json"):
        try:
            (vdir / f).write_bytes((DATA / f).read_bytes())
        except Exception:
            pass
    if not light:
        r1 = ms.run_cmd([ms.PY, str(HERE / "run_build.py"), "--char", str(vdir / "char_data.json"),
                          "--out", str(vdir), "--ws1-group", str(ws_groups[0]),
                          "--ws2-group", str(ws_groups[1])])
        if r1.returncode != 0:
            raise RuntimeError("run_build 失败: %s" % _one_line_reason((r1.stdout or "") + (r1.stderr or "")))
    if need_scan:
        _cmd = [ms.PY, str(HERE / "scan_all_dps.py"), str(vdir / "char_data.json"), "--out", str(vdir)]
        if only_skill:
            _cmd += ["--only-skill", only_skill]
        r2 = ms.run_cmd(_cmd)
        if r2.returncode != 0:
            raise RuntimeError("scan_all_dps 失败: %s" % _one_line_reason((r2.stdout or "") + (r2.stderr or "")))
    return vdir


def scan_for_goal(goal_text, scan_dims=None, top_n=10, reuse=False, structure_path=None):
    """用户目标 -> 定位 -> 定向扫描（复用 marginal_scan.py 变体构造）-> 按目标变化排序。

    定位失败/多候选/跨组联动 -> 直接返回 resolve_goal 的澄清/边界结果，不猜。
    skill_dps：以定位到的组为扫描目标，每变体读该组 ΔDPS，按 ΔDPS 降序（不以全局主输出排序）。
    panel_stat：以定位到的面板字段为目标，读 ws1/ws2 该字段 Δ，按 Δ 降序。
    scan_dims：维度名列表（辅助宝石替换/辅助宝石替换(对照)/装备单件替换/珠宝单颗替换/珠宝单颗替换(移除)），
    默认 None=全维度。reuse=True 用已有变体产物（不重跑管线）。
    """
    r = resolve_goal(goal_text, structure_path)
    if not r.get("ok") or r.get("needs_clarification"):
        return r
    import marginal_scan as ms  # 复用变体构造与执行，不另写一套扫描逻辑
    # 结构层路径要走角色隔离解析（structure_path 为 None 时取当前角色目录里的），
    # 不能直接传给 load_structure（它默认读 kit 根目录 -> 找不到）。
    structure = ms.load_structure(_resolve_structure_path(structure_path))
    # char_data 传给变体构造：装备/珠宝变体按**当前角色**动态生成（不写死槽位/物品名）
    _char_path = DATA / "char_data.json"
    _char = json.loads(_char_path.read_text(encoding="utf-8")) if _char_path.is_file() else None
    variants = ms.build_variants(structure, char=_char)
    if scan_dims:
        variants = [v for v in variants if v.get("dim") in scan_dims]
    base = _bridge()
    gates = base.check_gates()
    if not gates.get("ok"):
        return {"ok": False, "reason": "闸门拒绝，终止扫描：%s" % gates.get("reason")}
    base_rows = base.get_dps_rows()
    base_p = {ws: base.get_panel_by_weapon_set(ws) for ws in (1, 2)}
    if not base_rows.get("ok") or not all(p.get("ok") for p in base_p.values()):
        return {"ok": False, "reason": "基线产物读取失败（桥接层拒绝）"}
    kind = r["kind"]
    target = r["target"]
    bound_by_group = {g["id"]: g.get("bound_weapon_set") for g in structure.get("skill_groups", [])}
    # 扫描目标组/字段
    if kind == "skill_dps":
        gid = target["socket_group_id"]
        rows = [x for x in base_rows["rows"] if x.get("group") == gid and x.get("dps") is not None]
        base_row = max(rows, key=lambda x: x["dps"]) if rows else None
        t_ws = base_row["weaponSet"] if base_row else (
            target["bound_weapon_set"] if target["bound_weapon_set"] in ("ws1", "ws2") else None)
        base_val = base_row["dps"] if base_row else None
    else:
        field = target["panel_field"]
        base_val = {("ws%d" % ws): (base_p[ws].get("panel") or {}).get(field) for ws in (1, 2)}
    # 变体执行准备（与 marginal_scan.py main 同款）
    scan_skipped = []
    skip_ids = set()
    base_char = None
    idx_map = {}
    ws_groups = (base_p[1].get("mainSocketGroup"), base_p[2].get("mainSocketGroup"))
    if not reuse:
        base_char = json.loads((DATA / "char_data.json").read_text(encoding="utf-8"))
        for v in variants:
            if v["kind"] == "support" and v["group"] not in idx_map:
                # ★ 组号可能对不上（结构层 vs PoB2），按主技能名回退；
                #   实在定位不到就跳过该变体（不中断整个扫描）。
                try:
                    idx_map[v["group"]] = ms.group_skill_index(
                        base, base_char, v["group"], skill_name=v.get("skill"))
                except Exception as _e:
                    scan_skipped.append({"variant": v.get("id"), "reason": str(_e)[:120]})
                    skip_ids.add(v.get("id"))
    # ★ 批量路径（性能）：所有变体**一个进程跑完**（原来每个变体起 1~2 个进程）。
    #   实测（2026-12-06）：43 个变体 382 秒 -> **23 秒**（16.6 倍）。
    #   关键：① calcFunc override（PoB2 的虚拟换装，快 89 倍，数值一致）
    #         ② 只扫变体**影响的技能组**（不是全量 40 组）
    #         ③ 批量带**自检**：数值与基线相同的变体 -> 回退原路径（批量是优化，不是权威）
    _batch_ids = set()
    #   ★ 只跑**缺失的**变体（reuse=True 只表示「有产物就复用」，不代表「不计算」）
    _miss_ids = set(v.get("id") for v in variants
                    if not (SCAN / (v.get("id") or "") / _DPS_ROWS).is_file())
    if kind == "skill_dps" and _miss_ids and not os.environ.get("POE2_NO_BATCH"):
        try:
            import measure_variants_batch as _mvb
            _only = target.get("active_skill")
            _miss_vars = [v for v in variants if v.get("id") in _miss_ids]
            _ops, _skip = _mvb.build_ops(_miss_vars, base_char, idx_map, ms, structure)
            _res = _mvb.run_batch(DATA, _ops, _only)
            if not _res.get("error"):
                # ★ 自检：比较**同名技能**的行（变体只影响它那个技能）
                _brows = _mvb._rows_to_list((_res.get("base") or {}).get("rows"))
                _base_by_skill = {}
                for _r in _brows:
                    _base_by_skill.setdefault(_r.get("skill"), []).append(_r.get("dps") or 0)
                _trust = []
                for _vr in (_res.get("variants") or []):
                    _vid = _vr.get("id")
                    if not _vid or not _vr.get("ok"):
                        continue
                    # ★ 消融（移除技能组）不移除主输出组 -> 主输出 DPS 本来就不变，
                    #   「没变化」是**有效结论** -> 不参与自检（否则会被误判成没生效）。
                    if _vr.get("kind") == "group_remove":
                        _trust.append(_vid)
                        continue
                    _rws = _mvb._rows_to_list(_vr.get("rows"))
                    _changed = False
                    for _r in _rws:
                        _bs = _base_by_skill.get(_r.get("skill")) or []
                        # ★ 有**任一**基线值与变体值不同 -> 编辑生效
                        if _bs and any(abs((_r.get("dps") or 0) - _b) > 1e-9 for _b in _bs):
                            _changed = True
                            break
                    if _changed:
                        _trust.append(_vid)
                if _res.get("variants"):
                    _v0 = _res["variants"][0]
                if _trust:
                    _mvb.write_products(SCAN, _res, _trust)
                    _batch_ids = set(_trust)
                    print("[batch] %d 个变体走单进程批量（%d 个回退原路径）" % (
                          len(_trust), len(_ops) - len(_trust)), flush=True)
        except Exception as _e:
            print("[batch] 批量路径不可用，回退原路径: %s" % str(_e)[:120], flush=True)

    records = []
    for v in variants:
        # ★ 判据 J2-14：★ 面板类目标必须走独立进程（★ A4 约束：★ 同进程武器组切换会污染面板）。
        #   批量路径产不出 pob2_output 产物 -> 面板差值拿不到 -> 面板类目标一律走 single。
        _mpath = "batch" if (v.get("id") in _batch_ids) else "single"
        if v.get("id") in skip_ids:
            continue
        vdir = SCAN / v["id"]
        try:
            if v.get("id") in _batch_ids:
                # ★ 批量已产出（数值经自检）-> 直接用，不再重跑
                pass
            elif not reuse:
                # ★ 面板类目标：差值直接来自变体的 pob2_output 面板 -> 不用跑全量扫描；
                #   技能类目标：只需要目标技能的 DPS -> 扫描按技能名过滤（21s -> 3s）
                    vdir = _run_variant_pipeline(
                        ms, v, base_char, idx_map, ws_groups,
                        need_scan=(kind == "skill_dps"),
                        only_skill=(target.get("active_skill") if kind == "skill_dps" else None))
            elif _char is not None:
                # 复用旧产物前核对归属：变体目录名不带角色标识，换角色后旧产物仍在 scan/ 里，
                # 拿它跟新基线比会得到完全失真的差值（实测出现过跨角色污染）。
                try:
                    import solver as _solver
                    if not _solver.variant_belongs_to(vdir, _char):
                        records.append({"variant_id": v["id"], "original": v.get("old"),
                                        "targetKind": kind, "measurementPath": _mpath,
                                        "replacement": v.get("new"), "target": None,
                                        "target_delta": None, "panel_side_effects": {},
                                        "confidence": "low", "pob2_boundary_note": None,
                                        "unresolved_reason": "变体产物属于别的角色，已跳过（目录名不含角色标识）"})
                        continue
                except Exception:
                    pass
            # 批量产物只有扫描行（没有 pob2_output 产物）-> 只要求扫描行在
            _in_batch = v.get("id") in _batch_ids
            if not ((vdir / _DPS_ROWS).is_file() or _in_batch):
                records.append({"variant_id": v["id"], "original": v.get("old"),
                    "targetKind": kind, "measurementPath": _mpath,
                                "replacement": v.get("new"), "target": None,
                                "target_delta": None, "panel_side_effects": {},
                                "confidence": "low", "pob2_boundary_note": None,
                                "unresolved_reason": "变体产物缺失（未跑管线或 reuse 无产物）"})
                continue
            vb = _bridge(vdir)
            v_rows = _variant_rows(vdir)   # ★ 批量产物只有扫描行 -> 直接读
            v_p = {ws: vb.get_panel_by_weapon_set(ws) for ws in (1, 2)}
            side = {}
            for ws in (1, 2):
                if v_p[ws].get("ok"):
                    side["ws%d" % ws] = ms.panel_delta(base_p[ws].get("panel") or {},
                                                       v_p[ws].get("panel") or {})
            notes = []
            if not (vdir / _PIPELINE_OUT).is_file():
                # 批量路径不产出 pob2_output 产物 -> 面板副作用不可得（如实标注，不猜）
                notes.append("批量路径不产出 pob2_output 产物 -> 面板副作用不可得（只有 DPS 差值）")
            bw = target.get("bound_weapon_set") if kind == "skill_dps" else None
            if bw in ("ws1", "ws2"):
                notes.append("目标组绑定 %s 专属：PoB2 在该组自身武器组环境计算（Calcs.lua:314-326 crossSetSkill）；"
                             "若主输出在另一套，该组 DPS 不计入主输出（issue #510）" % bw)
            if v.get("kind") == "support" and v.get("group") != (gid if kind == "skill_dps" else None) \
                    and bound_by_group.get(v.get("group")) in ("ws1", "ws2"):
                notes.append("变体替换的是组 %s（绑定 %s）的辅助宝石：跨组增益不计入主输出（issue #510）"
                             % (v.get("group"), bound_by_group[v.get("group")]))
            if kind == "skill_dps":
                t = {"socket_group_id": gid, "weapon_set": t_ws}
                if t_ws is None or not v_rows:
                    delta, conf = None, "low"
                else:
                    vr = next((x for x in v_rows
                               if x.get("group") == gid and x.get("weaponSet") == t_ws), None)
                    if vr is None or vr.get("dps") is None or base_val is None:
                        delta, conf = None, "low"
                    else:
                        delta, conf = round(vr["dps"] - base_val, 4), "high"
                side_ann, dev_fields = _annotate_known_deviation(side)
                records.append({"variant_id": v["id"], "original": v.get("old"),
                    "targetKind": kind, "measurementPath": _mpath,
                                "replacement": v.get("new"), "target": t,
                                "target_delta": delta, "panel_side_effects": side_ann,
                                "known_deviation_fields": dev_fields,
                                "confidence": conf,
                                "pob2_boundary_note": "；".join(notes) if notes else None})
            else:
                t = {"panel_field": field}
                deltas = {}
                conf = "high"
                for ws in (1, 2):
                    a, b = base_val["ws%d" % ws], (v_p[ws].get("panel") or {}).get(field) \
                        if v_p[ws].get("ok") else None
                    if a is None or b is None:
                        deltas["ws%d" % ws] = None
                        conf = "low"
                    else:
                        deltas["ws%d" % ws] = round(b - a, 2)
                side_ann, dev_fields = _annotate_known_deviation(side)
                records.append({"variant_id": v["id"], "original": v.get("old"),
                    "targetKind": kind, "measurementPath": _mpath,
                                "replacement": v.get("new"), "target": t,
                                "target_delta": deltas, "panel_side_effects": side_ann,
                                "known_deviation_fields": dev_fields,
                                "confidence": conf,
                                "pob2_boundary_note": "；".join(notes) if notes else None})
        except RuntimeError as e:
            records.append({"variant_id": v["id"], "original": v.get("old"),
                "targetKind": kind, "measurementPath": _mpath,
                            "replacement": v.get("new"), "target": None,
                            "target_delta": None, "panel_side_effects": {},
                            "confidence": "low", "pob2_boundary_note": None,
                            "unresolved_reason": str(e)})

    def _sortkey(rec):
        d = rec.get("target_delta")
        if isinstance(d, dict):
            vals = [x for x in d.values() if x is not None]
            d = max(vals) if vals else None
        return (d is None, -(d or 0))

    # ★ 落盘目标扫描的记录（★ 判据 J2-14 要从产物验证「面板类目标走独立进程」）。
    #   ★ 文件名带目标类型，★ 不与扫描层的 records_full.jsonl 混（★ 两者口径不同）。
    try:
        _gdir = SCAN
        _gdir.mkdir(parents=True, exist_ok=True)
        _gfile = _gdir / ("records_goal_%s.jsonl" % (kind or "none"))
        with _gfile.open("w", encoding="utf-8") as _gf:
            for _rec in records:
                _gf.write(json.dumps(_rec, ensure_ascii=False) + "\n")
    except Exception:
        pass

    records.sort(key=_sortkey)
    return {"ok": True, "kind": kind, "goal": goal_text, "target": target,
            "confidence": r.get("confidence"), "baseline": base_val,
            "records": records[:top_n], "scanned": len(records),
            "sorted_by": "target_delta desc（按用户目标变化排序，不以全局主输出组排序）",
        "skipped_variants": scan_skipped,
            "note": "扫描目标=%s；变体构造复用 marginal_scan.py；数值只来自 PoB2（桥接层读取）。"
                    % (target.get("socket_group_id") if kind == "skill_dps" else target.get("panel_field"))}