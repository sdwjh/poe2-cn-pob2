#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""组合实测：同时换多个部位，实测组合收益（PoB2 原生）。

★ 目的（一次性小规模实验，回答三个问题）：
    1. 组合收益 vs 单件加总，差多少
    2. 有没有互相抵消（A+B 的收益 < A 单独）
    3. 一次组合实测的耗时
   依据这三个数字再决定要不要做完整的帕累托。

★ 机制：PoB2 自己的 itemSet（整套装备）机制 ——
   CopyItemSet + SetActiveItemSet -> 组合 = 一套新装备 -> BuildOutput -> 读 -> 切回。
   CalcOverride 只有单个 repSlotName，撑不起多部位同时生效。

用法：
    python poe2-kit/measure_combo.py --data-dir <角色产物目录> --slots 5 --cands 3 --pick 3
"""
import itertools
import _proc  # noqa: E402  (无弹窗子进程)
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable
sys.path.insert(0, str(HERE))
import measure_swap as MS  # noqa: E402


def build_combos(rows, pick):
    """从单替换结果里挑出候选组合。

    rows: [{"cn","en","base","slot","TotalDPSDelta",...}]
    贪心：按单件 ΔDPS 降序取前若干件（不同槽位优先），再枚举组合。
    """
    rows = sorted([r for r in rows if (r.get("TotalDPSDelta") or 0) > 0],
                  key=lambda r: -(r.get("TotalDPSDelta") or 0))
    picked = []
    used_slots = set()
    for r in rows:
        if r["slot"] in used_slots:
            continue
        picked.append(r)
        used_slots.add(r["slot"])
        if len(picked) >= pick:
            break
    combos = []
    for k in (2, 3):
        if len(picked) < k:
            continue
        for c in itertools.combinations(picked, k):
            _items = [{"cn": x["cn"], "en": x["en"], "base": x["base"], "slot": x["slot"]} for x in c]
            combos.append({"items": _items,
                           "sumSingle": sum(x.get("TotalDPSDelta") or 0 for x in c),
                           "sumSingleEHP": sum(x.get("TotalEHPDelta") or 0 for x in c)})
    return picked, combos


def run_combo_lua(data_dir, combos):
    plan_path = Path(os.environ.get("TEMP", ".")) / ("combo_plan_%d.json" % os.getpid())
    plan_path.write_text(json.dumps({"combos": combos}, ensure_ascii=False), encoding="utf-8")
    cd = Path(data_dir) / "char_data.json"
    main_group = 11
    st = Path(data_dir) / "build_structure.json"
    if st.is_file():
        try:
            _s = json.loads(st.read_text(encoding="utf-8"))
            main_group = ((_s.get("main_damage_skill") or {}).get("socket_group_id")) or 11
        except Exception:
            pass
    cmd = [PY, str(HERE / "run_lua.py"), str(ROOT / "poe2-engine" / "PoE2Game"),
           str(HERE / "measure_combo.lua"), str(cd.resolve()), str(main_group),
           str(HERE / "pob2_adapter.lua"), str(plan_path)]
    pr = _proc.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = [l for l in (pr.stdout or "").splitlines() if l.strip().startswith("{")]
    if not lines:
        return {"ok": False, "reason": "PoB2 无输出: %s" % (pr.stderr or "")[-300:]}
    return json.loads(lines[-1])


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--pick", type=int, default=3, help="贪心取前几件参与组合")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")

    # 1) 单替换（快，override）
    single = MS.build_advice(dd, top=0)
    if not single.get("ok"):
        print("单替换测量失败: %s" % single.get("reason"))
        return 1
    rows = single.get("rows") or []
    print("单替换实测 %d 次（%.1f ms）" % (single.get("measured", 0), single.get("elapsedMs", 0)))
    picked, combos = build_combos(rows, a.pick)
    print("贪心选中 %d 件：%s" % (len(picked),
          ", ".join("%s->%s(%+.0f)" % (x["cn"][:10], x["slot"], x.get("TotalDPSDelta") or 0) for x in picked)))
    print("枚举组合 %d 个（2 件 + 3 件）" % len(combos))
    if not combos:
        print("没有可测的组合")
        return 1

    # 2) 组合实测（慢，整套装备切换 + BuildOutput）
    res = run_combo_lua(dd, combos)
    if not res.get("ok") and not res.get("combos"):
        print("组合测量失败: %s" % res.get("reason"))
        return 1
    print("组合实测 %d 个，耗时 %s ms（平均 %.0f ms/组合）"
          % (res.get("comboCount", 0), res.get("elapsedMs"),
             (res.get("elapsedMs") or 0) / max(1, res.get("comboCount") or 1)))
    print()
    print("=" * 100)
    print("%-46s %12s %12s %10s %8s" % ("组合", "理论加总", "实测ΔDPS", "差值", "主技能"))
    for c in res.get("combos") or []:
        nm = " + ".join("%s(%s)" % (str(i["cn"])[:12], i["slot"]) for i in c["items"])
        theory = c.get("sumSingle") or 0
        actual = c.get("dTotalDPS") or 0
        print("%-46s %12.1f %12.1f %10.1f %8s"
              % (nm[:46], theory, actual, actual - theory,
                 "变了!" if c.get("mainSkillChanged") else "同"))
    print()
    print("=== 恢复复核（测完必须回到基线）===")
    for k, v in (res.get("restored") or {}).items():
        d = v.get("delta")
        print("  %-14s 测前 %14.4f  测后 %14.4f  Δ %s"
              % (k, v.get("before") or 0, v.get("after") or 0, ("%.6f" % d) if d is not None else "?"))
    if a.out:
        Path(a.out).write_text(json.dumps({"single": single.get("rows"), "combos": res},
                                         ensure_ascii=False, indent=1), encoding="utf-8")
        print("\n已写 " + a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
