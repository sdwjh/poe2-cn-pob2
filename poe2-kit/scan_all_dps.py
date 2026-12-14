#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全 socket group DPS 扫描 —— 找出真正的输出技能与辅助技能

PoB2 的 socket group 与武器组绑定（SkillsTab:1398 GetSocketGroupWeaponSet），
同一技能在不同武器组下 DPS 差别巨大（本例 14054 vs 102386）。
所以必须【逐组 × 逐武器组】扫描，取最大值作为该技能的真实 DPS。

用法: python poe2/scan_all_dps.py
"""
import json, os, subprocess, sys
import _proc  # noqa: E402  (无弹窗子进程)
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable


# ★ PoB2 无头模式要靠 CI=1 关掉交互等待（continuousIntegrationMode = os.getenv("CI")）；
#   没有它，PoB2 会停在交互等待上（表现为「进程还在、CPU 为 0、永远不返回」）。
#   在这里设一次 -> 本进程的所有子进程都继承。
os.environ.setdefault("CI", "1")


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("char", nargs="?", default="char_data.json")
    ap.add_argument("--out", default=None, help="输出目录（变体模式；默认 data/）")
    ap.add_argument("--only-skill", default=None, help="只算该技能所在的组（消融用：组号会重排，按技能名过滤）")
    ap.add_argument("--only-group", default=None, type=int, help="只算该组号")
    a = ap.parse_args()
    char = a.char
    # 产物目录：认 POE2_DATA_DIR（角色隔离），没有就用 kit/data
    #   以前写死 kit/data，抓取链路在临时目录跑时会把结果漏回 kit/data
    out_dir = Path(a.out) if a.out else Path(os.environ.get("POE2_DATA_DIR") or (HERE / "data"))
    out_dir.mkdir(parents=True, exist_ok=True)
    char_path = Path(char)
    if not char_path.is_absolute():
        char_path = HERE / "data" / char
    # 过滤参数（消融用）："skill:<名>" 或 "group:<号>"；空串 = 全扫
    _flt = ""
    if a.only_skill:
        _flt = "skill:" + a.only_skill
    elif a.only_group:
        _flt = "group:" + str(a.only_group)
    pr = _proc.run([PY, str(HERE / "run_lua.py"),
                         str(ROOT / "poe2-engine" / "PoE2Game"),
                         str(HERE / "diag_wsscan.lua"),
                         str(char_path), "1",
                         str(HERE / "pob2_adapter.lua"),
                         _flt],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = [l for l in pr.stdout.splitlines() if l.strip().startswith("{")]
    if not lines:
        print("PoB2 输出失败:", pr.stderr[-500:])
        return 1
    j = json.loads(lines[-1])
    # 去重键 = (socket 组, 武器组)，不再按技能名去重。
    # 旧版按技能名去重会丢行：同名技能出现在多个组（如 Spear Stab 在组 1 与组 19、
    # Spear Throw 在组 3 与组 4）时只保留一行，导致其余组在 dps_by_group 里没有 DPS。
    best = {}
    for d in j.get("rows", []):
        k = (d.get("gi"), d.get("ws"))
        v = d.get("dps") or 0
        if k not in best or v > best[k][0]:
            best[k] = (v, d.get("gi"), d.get("ws"), d.get("hit"), d.get("speed"),
                       d.get("crit"), d.get("skill"))
    rows = sorted(best.values(), key=lambda x: -x[0])
    print("=" * 84)
    print("全技能 DPS 扫描（PoB2 口径）  角色: %s" % char)
    print("=" * 84)
    print("%-26s %12s %8s %6s %10s %7s %7s" % ("技能", "DPS", "组", "武器组", "每次命中", "攻速", "暴击"))
    for v, gi, ws, hit, spd, crit, sk in rows:
        print("%-26s %12.0f %8s %6s %10.1f %7.2f %6.2f%%" % (sk, v, gi, ws, hit or 0, spd or 0, crit or 0))
    print("-" * 84)
    print("★ 最高 DPS 技能 = %s（%.0f）" % (rows[0][6], rows[0][0]))
    print("★ 其余为辅助/光环/升华技能（DPS 低或为 0）")
    _rows = [{"skill": v[6], "dps": v[0], "group": v[1], "weaponSet": v[2],
              "avgHit": v[3], "speed": v[4], "crit": v[5]} for v in rows]
    _sg = sorted(set(int(v[1]) for v in rows if v[1] is not None))
    # ★ mode=limited（消融过滤）vs full（全扫）；★ scannedGroups=实际扫到的组
    _mode = "limited" if _flt else "full"
    (out_dir / "all_skill_dps.json").write_text(
        json.dumps({"rows": _rows, "mode": _mode,
                    "scannedGroups": _sg, "totalGroups": _sg},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
