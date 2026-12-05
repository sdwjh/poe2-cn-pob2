#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""清理残留的 PoB2 扫描进程（防止后台任务不退出一直烧 CPU）。

★ 背景：批量扫描是长任务（每个变体一次 BuildOutput）。
   如果调用方超时/中断没杀掉子进程，它会一直占着 CPU（实测残留进程烧了 600+ 秒 CPU）。

★ 用法：
    python poe2-kit/cleanup_scan.py          # 列出并杀掉残留
    python poe2-kit/cleanup_scan.py --list   # 只列不杀
"""
import argparse
import subprocess
import sys

PATTERNS = ["measure_variants_batch", "diag_variant_batch", "diag_wsscan",
            "scan_all_dps.py", "run_lua.py", "measure_swap.py", "measure_greedy.py"]


def _list():
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "
                            "|".join(PATTERNS).replace("\\", "\\\\") +
                            " } | Select-Object ProcessId,ParentProcessId,Name | Format-Table -AutoSize | Out-String"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=60)
        return r.stdout or ""
    except Exception as e:
        return "(查询失败: %s)" % str(e)[:80]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="只列不杀")
    a = ap.parse_args()
    out = _list()
    print(out.strip() or "（无残留）")
    if a.list:
        return 0
    import re
    pids = []
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\s+(\d+)\s+(\S+)", line)
        if m and m.group(3).lower() in ("python.exe", "cmd.exe", "powershell.exe"):
            pids.append(int(m.group(1)))
    killed = []
    for pid in pids:
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Stop-Process -Id %d -Force -ErrorAction SilentlyContinue" % pid],
                           capture_output=True, timeout=30)
            killed.append(pid)
        except Exception:
            pass
    print("已清理进程: %s" % (killed or "无"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
