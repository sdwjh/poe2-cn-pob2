#!/usr/bin/env python3
"""PoB2 无头启动自检驱动：用 win_lua_host 的 ctypes 宿主跑一个 Lua 脚本。"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_lua_host  # noqa: E402


def main() -> int:
    game_dir = Path(sys.argv[1]).resolve()
    script = Path(sys.argv[2]).resolve()
    args = list(sys.argv[3:])
    # ★ chdir 到引擎目录后，相对路径就失效了（实测：--char data/roles/x/char_data.json 读不到）。
    #   所以先把「看起来是文件」的参数转成绝对路径，再 chdir。
    _abs = []
    for _a in args:
        try:
            if _a and not _a.startswith("-") and Path(_a).exists():
                _abs.append(str(Path(_a).resolve()))
                continue
        except Exception:
            pass
        _abs.append(_a)
    args = _abs
    os.chdir(game_dir)
    print(f"[py] game_dir={game_dir}", file=sys.stderr)
    print(f"[py] script={script}", file=sys.stderr)
    rc = win_lua_host.run_lua_script(game_dir, script, [str(game_dir)] + args)
    print(f"[py] exit={rc}", file=sys.stderr)
    return rc


if __name__ == "__main__":
    sys.exit(main())
