#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""实测驱动的贪心帕累托：每一件都实测决定要不要加。

★ 为什么必须实测（实测结论，20 个组合）：
    组合实测 - 理论加总 的差值在 -147400 ~ +146188 之间（基线 DPS 227890）；
    20% 的组合实测**低于**加总 —— 互相抵消。
    所以「加多少」不能靠加总，只能靠 PoB2 实测。

★ 机制：PoB2 自己的 itemSet（整套装备）——
    CalcOverride 只有一个 repSlotName，撑不起多部位同时生效；
    CopyItemSet + SetActiveItemSet 一次换一整套，BuildOutput 由 PoB2 重算。

用法：
    python poe2-kit/measure_greedy.py --data-dir <角色产物目录> [--cand-limit 12]
"""
import json
import _proc  # noqa: E402  (无弹窗子进程)
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable
sys.path.insert(0, str(HERE))
import measure_swap as MS  # noqa: E402


def run_greedy(data_dir, cand_limit=12, slots=None, goal="dps"):
    cands = MS.load_candidates()
    if not cands:
        return {"ok": False, "reason": "候选池为空（先跑 build_candidates.py）"}
    dd = Path(data_dir)
    slot_names = slots if slots is not None else MS.all_slot_names(dd)
    plan = {
        "cands": [{"cn": c.get("cn"), "en": c.get("en"), "base": c.get("base"),
                   "raw": c.get("raw"), "rarity": "UNIQUE"} for c in cands],
        "slots": slot_names,
        "candLimit": cand_limit,
        "goal": goal,
    }
    plan_path = Path(os.environ.get("TEMP", ".")) / ("greedy_plan_%d.json" % os.getpid())
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    cd = dd / "char_data.json"
    main_group = 11
    st = dd / "build_structure.json"
    if st.is_file():
        try:
            _s = json.loads(st.read_text(encoding="utf-8"))
            main_group = ((_s.get("main_damage_skill") or {}).get("socket_group_id")) or 11
        except Exception:
            pass
    cmd = [PY, str(HERE / "run_lua.py"), str(ROOT / "poe2-engine" / "PoE2Game"),
           str(HERE / "measure_greedy.lua"), str(cd.resolve()), str(main_group),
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
    ap.add_argument("--cand-limit", type=int, default=12, help="参与贪心的候选上限")
    ap.add_argument("--goal", default="dps", choices=["dps", "ehp", "balanced"],
                    help="目标：dps=最大伤害 / ehp=不掉伤害前提下最大生存 / balanced=两者归一和")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    res = run_greedy(dd, a.cand_limit, goal=a.goal)
    if not res.get("ok"):
        print("失败: %s" % res.get("reason"))
        return 1
    base = res.get("base") or {}
    print("=" * 96)
    print("实测贪心帕累托[%s]（每一步都由 PoB2 实测）  单件候选 %d · 选中 %d 步 · 耗时 %s ms"
          % (res.get("goal", "dps"), res.get("singleCount", 0), res.get("steps", 0), res.get("elapsedMs")))
    print("  基线: TotalDPS %s | TotalEHP %s" % (base.get("TotalDPS"), base.get("TotalEHP")))
    print("-" * 96)
    if not (res.get("chain") or []) or (res.get("steps") or 0) == 0:
        if res.get("goal") == "ehp":
            print("（没有可行解：候选里没有任何一件能在**不掉伤害**的前提下提升生存）")
        else:
            print("（没有可加入的候选：实测都没有正收益）")
    print("%-5s %-34s %14s %12s %10s" % ("步骤", "加入", "累计ΔDPS", "Δ合并DPS", "ΔEHP"))
    for st in res.get("chain") or []:
        print("%-5s %-34s %14.1f %12.1f %10.1f"
              % (st.get("step"), str(st.get("added") or "（起点）")[:34],
                 st.get("dTotalDPS") or 0, st.get("dCombinedDPS") or 0, st.get("dTotalEHP") or 0))
    print()
    print("=== 恢复复核 ===")
    for k, v in (res.get("restored") or {}).items():
        print("  %-14s 测前 %14.4f  测后 %14.4f  Δ %s"
              % (k, v.get("before") or 0, v.get("after") or 0,
                 ("%.6f" % v["delta"]) if v.get("delta") is not None else "?"))
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print("\n已写 " + a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
