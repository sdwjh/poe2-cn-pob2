#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""梯度表：测出每个维度的**单位收益**（ΔDPS / ΔEHP）。

★ 全部用 PoB2 原生机制，同进程毫秒级：
   calcs.getMiscCalculator + override.addNodes(假节点挂 ModList)
★ 维度定义见 gradient_dims.py —— **基于 PoE2 的 stat 体系**，
  不是上游 PoE1 的那 24 个（PoE2 没有 AttackDamage/SpellDamage）。

用法：
    python poe2-kit/measure_gradient.py --data-dir <角色产物目录> [--out <json>]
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
import gradient_dims as GD  # noqa: E402

STATS = ("CombinedDPS", "TotalDPS", "TotalEHP")


def measure(data_dir, dims=None, main_group=None):
    """跑一次梯度测量（一个进程内测完全部维度）。"""
    cd = Path(data_dir) / "char_data.json"
    if not cd.is_file():
        return {"ok": False, "reason": "找不到 char_data.json: %s" % cd}
    dims = dims or GD.all_dims()
    if main_group is None:
        st = Path(data_dir) / "build_structure.json"
        if st.is_file():
            try:
                _s = json.loads(st.read_text(encoding="utf-8"))
                main_group = ((_s.get("main_damage_skill") or {}).get("socket_group_id")) or 11
            except Exception:
                main_group = None
    plan_path = Path(os.environ.get("TEMP", ".")) / ("grad_plan_%d.json" % os.getpid())
    plan_path.write_text(json.dumps({"dims": GD.to_plan(dims)}, ensure_ascii=False), encoding="utf-8")
    cmd = [PY, str(HERE / "run_lua.py"), str(ROOT / "poe2-engine" / "PoE2Game"),
           str(HERE / "measure_gradient.lua"), str(cd.resolve()),
           str(main_group or 11), str(HERE / "pob2_adapter.lua"), str(plan_path)]
    pr = _proc.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = [l for l in (pr.stdout or "").splitlines() if l.strip().startswith("{")]
    if not lines:
        return {"ok": False, "reason": "PoB2 无输出: %s" % (pr.stderr or "")[-300:]}
    try:
        res = json.loads(lines[-1])
    except Exception as e:
        return {"ok": False, "reason": "解析失败: %s" % e}
    # 归一化成「每 1 单位」的收益（跨维度可比）
    for r in res.get("results") or []:
        u = r.get("unit") or 1
        for s in STATS:
            d = r.get(s + "Delta")
            if d is not None:
                r[s + "PerUnit"] = d / u
    res["dims"] = dims
    res["ok"] = bool(res.get("ok"))
    return res


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--top", type=int, default=0, help="按 ΔDPS 排前 N 个（0=全部）")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    r = measure(dd)
    if not r.get("ok"):
        print("测量失败: %s" % r.get("reason")); return 1
    base = r.get("base") or {}
    print("=" * 86)
    print("梯度表（PoE2 原生，同进程测量）  维度 %d 个 · 成功 %d · 耗时 %s ms"
          % (len(r.get("dims") or []), r.get("count", 0), r.get("elapsedMs")))
    print("  基线: CombinedDPS %s | TotalDPS %s | TotalEHP %s"
          % (base.get("CombinedDPS"), base.get("TotalDPS"), base.get("TotalEHP")))
    print("-" * 86)
    print("%-26s %-14s %14s %14s" % ("维度", "组", "ΔDPS/单位", "ΔEHP/单位"))
    rows = list(r.get("results") or [])
    dm = {d["id"]: d for d in (r.get("dims") or [])}
    rows.sort(key=lambda x: (x.get("CombinedDPSPerUnit") or 0), reverse=True)
    if a.top:
        rows = rows[:a.top]
    for x in rows:
        print("%-26s %-14s %14.4f %14.4f" % (
            str(x.get("id"))[:26], str((dm.get(x.get("id")) or {}).get("group"))[:14],
            x.get("CombinedDPSPerUnit") or 0, x.get("TotalEHPPerUnit") or 0))
    if r.get("errors"):
        print("-" * 86)
        print("失败 %d 个:" % len(r["errors"]))
        for e in r["errors"][:10]:
            print("  - " + e)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    if a.out:
        Path(a.out).write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        print("\n已写 " + a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())