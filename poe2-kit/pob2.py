#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一命令入口（对齐上游 `pob <verb>` 的交互习惯）。

★ 为什么做这个：上游的工具是**一个命令 + 动词**（pob summary / pob diagnose / pob load …），
   Agent 与玩家都只需要记一个入口。我们之前是一堆脚本（run_build.py / run_e2e.py / …），
   入口分散、参数各不相同。

★ 子命令（与上游动词同名或近名，语义对齐）：
   pob2 load <分享码>            取数 + 转换（国服只读分享码，免登录）
   pob2 build                   PoB2 计算 + 导出原生 .build
   pob2 summary                 面板摘要（ws1/ws2 分列）
   pob2 diagnose [目标]         按目标定位 + 定向扫描 + 排序（目标驱动）
   pob2 edit <动作>             改一下看差多少（零残留的 what-if）
   pob2 verify                  九道闸门
   pob2 panel                   生成单文件 HTML 面板
   pob2 slots <子命令>          build 槽（新建/切换/提交/列出）
   pob2 report                  端到端报告
   pob2 clean                   清理残留的扫描进程

★ 用法：
    python poe2-kit/pob2.py load <分享码> --data-dir <角色目录>
    python poe2-kit/pob2.py build --data-dir <角色目录>
    python poe2-kit/pob2.py diagnose "提升伤害" --data-dir <角色目录>
    python poe2-kit/pob2.py edit --equip "灵魂甲胄:Body Armour" --data-dir <角色目录>
    python poe2-kit/pob2.py --help
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable


def _run(argv, title=""):
    """跑一个现有脚本（无弹窗），并把它的输出转述出来。"""
    import _proc  # noqa: E402
    if title:
        print("== %s ==" % title, flush=True)
    r = _proc.run([PY] + [str(a) for a in argv], cwd=str(HERE),
                  capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "").strip()
    err = (r.stderr or "").strip()
    if out:
        print(out, flush=True)
    if err:
        print(err, file=sys.stderr, flush=True)
    return r.returncode


def _data_dir(a):
    """角色产物目录（子命令的 --data-dir 优先，位置随意）。"""
    d = getattr(a, "data_dir", None) or (a.__dict__.get("data_dir") if hasattr(a, "__dict__") else None)
    return str(Path(d).resolve()) if d else str(HERE / "data")


def cmd_load(a):
    """取数 + 转换（国服只读分享码）。"""
    if not a.share:
        print("需要分享码: pob2 load <分享码>")
        return 1
    env = dict(os.environ)
    env["POE2_DATA_DIR"] = _data_dir(a)
    env.setdefault("CI", "1")
    import _proc  # noqa: E402
    r = _proc.run([PY, str(HERE / "pipeline_formal.py"), a.share], cwd=str(HERE), env=env)
    return r.returncode


def cmd_build(a):
    """PoB2 计算 + 导出原生 .build。"""
    d = Path(_data_dir(a))
    cd = d / "char_data.json"
    if not cd.is_file():
        print("先跑 load（没有 char_data.json）")
        return 1
    return _run([HERE / "run_build.py", "--char", cd, "--out", d, "--export-build"], "build")


def cmd_verify(a):
    """九道闸门。"""
    return _run([HERE / "verify_all.py", "--data-dir", _data_dir(a)], "verify")


def cmd_summary(a):
    """面板摘要（ws1/ws2 分列）。"""
    d = Path(_data_dir(a))
    p = d / "pob2_output.json"
    if not p.is_file():
        print("先跑 build（没有 pob2_output.json）")
        return 1
    po = json.loads(p.read_text(encoding="utf-8"))
    panels = po.get("panels") or {}
    out = {}
    for ws in ("ws1", "ws2"):
        w = panels.get(ws) or {}
        main = w.get("main") or {}
        pl = w.get("player") or {}
        row = {}
        for k in ("TotalDPS", "AverageDamage", "CritChance", "Speed"):
            if k in main:
                row[k] = main[k]
        for k in ("Life", "Mana", "EnergyShield", "Evasion", "Armour", "Ward",
                  "FireResist", "ColdResist", "LightningResist", "ChaosResist"):
            if k in pl:
                row[k] = pl[k]
        if w.get("groupName"):
            row["mainSkill"] = w.get("groupName")
        if w.get("weaponSet") is not None:
            row["weaponSet"] = w.get("weaponSet")
        if row:
            out[ws] = row
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def cmd_diagnose(a):
    """按目标定位 + 定向扫描 + 排序。"""
    goal = a.target or "提升伤害"
    import _proc  # noqa: E402
    r = _proc.run([PY, str(HERE / "_diagnose_cli.py"), goal, _data_dir(a)], cwd=str(HERE))
    return r.returncode


def cmd_edit(a):
    """改一下看差多少（零残留的 what-if）。"""
    argv = [HERE / "edit.py", "--data-dir", _data_dir(a)]
    for x in (a.equip or []):
        argv += ["--equip", x]
    for x in (a.setmod or []):
        argv += ["--setmod", x]
    for x in (a.addmod or []):
        argv += ["--addmod", x]
    for x in (a.removemod or []):
        argv += ["--removemod", x]
    for x in (a.anoint or []):
        argv += ["--anoint", x]
    if not (a.equip or a.setmod or a.addmod or a.removemod or a.anoint):
        print("需要动作（--equip / --setmod / --addmod / --removemod / --anoint）")
        return 1
    return _run(argv, "edit")


def cmd_panel(a):
    """生成单文件 HTML 面板。"""
    d = Path(_data_dir(a))
    out = d / "panel.html"
    return _run([HERE / "build_panel.py", "--data-dir", d, "--out", out], "panel")


def cmd_report(a):
    """端到端报告。"""
    d = Path(_data_dir(a))
    return _run([HERE / "run_e2e.py", "--data-dir", d, "--out", d / "bd_report.md"], "report")


def cmd_slots(a):
    """build 槽（新建/切换/提交/列出）。"""
    argv = [HERE / "slots.py", "--data-dir", _data_dir(a)]
    argv += [a.slots_cmd or "list"]
    if a.slug:
        argv += [a.slug]
    if a.note:
        argv += ["--note", a.note]
    return _run(argv, "slots")


def cmd_market(a):
    """在售物品 -> 换装实测（带价格）。"""
    argv = [HERE / "market_swap.py", "--data-dir", _data_dir(a)]
    argv += ["--category", a.category]
    if a.rarity:
        argv += ["--rarity", a.rarity]
    if a.stat:
        argv += ["--stat", a.stat]
    argv += ["--limit", str(a.limit)]
    return _run(argv, "market")


def cmd_clean(a):
    """清理残留的扫描进程。"""
    return _run([HERE / "cleanup_scan.py"], "clean")


def main():
    ap = argparse.ArgumentParser(prog="pob2", description="PoE2 国服角色分析（统一入口）")
    ap.add_argument("--data-dir", default=None, help="角色产物目录（默认 poe2-kit/data）")
    sub = ap.add_subparsers(dest="cmd")

    def _add(sp):
        # ★ 每个子命令也带 --data-dir（位置随意）
        sp.add_argument("--data-dir", default=None, help="角色产物目录")
        return sp

    p = _add(sub.add_parser("load", help="取数 + 转换（国服分享码，免登录）"))
    p.add_argument("share", nargs="?", default=None)
    p.set_defaults(fn=cmd_load)

    _add(sub.add_parser("build", help="PoB2 计算 + 导出 .build")).set_defaults(fn=cmd_build)
    _add(sub.add_parser("verify", help="九道闸门")).set_defaults(fn=cmd_verify)
    _add(sub.add_parser("summary", help="面板摘要")).set_defaults(fn=cmd_summary)

    p = _add(sub.add_parser("diagnose", help="按目标定位 + 定向扫描"))
    p.add_argument("target", nargs="?", default=None)
    p.set_defaults(fn=cmd_diagnose)

    p = _add(sub.add_parser("edit", help="改一下看差多少"))
    p.add_argument("--equip", action="append", default=[])
    p.add_argument("--setmod", action="append", default=[])
    p.add_argument("--addmod", action="append", default=[])
    p.add_argument("--removemod", action="append", default=[])
    p.add_argument("--anoint", action="append", default=[])
    p.set_defaults(fn=cmd_edit)

    _add(sub.add_parser("panel", help="生成 HTML 面板")).set_defaults(fn=cmd_panel)
    _add(sub.add_parser("report", help="端到端报告")).set_defaults(fn=cmd_report)

    p = _add(sub.add_parser("slots", help="build 槽"))
    p.add_argument("slots_cmd", nargs="?", default="list",
                   choices=["list", "new", "switch", "commit", "current"])
    p.add_argument("slug", nargs="?", default=None)
    p.add_argument("--note", default="")
    p.set_defaults(fn=cmd_slots)

    p = _add(sub.add_parser("market", help="在售物品 -> 换装实测（带价格）"))
    p.add_argument("--category", default="armour", help="GGG 粗类目")
    p.add_argument("--rarity", default=None)
    p.add_argument("--stat", default=None, help="中文词缀过滤")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(fn=cmd_market)

    _add(sub.add_parser("clean", help="清理残留扫描进程")).set_defaults(fn=cmd_clean)

    a = ap.parse_args()
    if not getattr(a, "cmd", None):
        ap.print_help()
        return 0
    return a.fn(a) or 0


if __name__ == "__main__":
    raise SystemExit(main())
