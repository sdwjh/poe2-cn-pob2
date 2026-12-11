#!/usr/bin/env python3
"""PoB2 无头启动自检驱动：用 win_lua_host 的 ctypes 宿主跑一个 Lua 脚本。"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

sys.path.insert(0, str(HERE))
import win_lua_host  # noqa: E402


def resolve_tree_version(argv):
    """角色数据来自哪个天赋树版本就用哪个（PoB2 默认用最新树）。

    来源优先级：环境变量 > char_data 里的 treeVersion > data/engine_config.json
    """
    _tv = os.environ.get("POB2_TREE_VERSION")
    if _tv:
        return _tv
    for _a in argv:
        if _a.endswith("char_data.json"):
            try:
                _j = json.loads(Path(_a).read_text(encoding="utf-8"))
                _tv = _j.get("treeVersion")
                if _tv:
                    return _tv
            except Exception:
                pass
            break
    _cfg = HERE / "data" / "engine_config.json"
    try:
        _j = json.loads(_cfg.read_text(encoding="utf-8"))
        return _j.get("treeVersion") or ""
    except Exception:
        return ""


def main() -> int:
    game_dir = Path(sys.argv[1]).resolve()
    script = Path(sys.argv[2]).resolve()
    args = list(sys.argv[3:])
    # chdir 到引擎目录后，相对路径就失效了（实测：--char data/roles/x/char_data.json 读不到）。
    # 所以先把「看起来是文件」的参数转成绝对路径，再 chdir。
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

    _tv = resolve_tree_version(args)
    if _tv:
        os.environ["POB2_TREE_VERSION"] = _tv

    os.chdir(game_dir)
    print("[py] game_dir=" + str(game_dir), file=sys.stderr)
    print("[py] script=" + str(script), file=sys.stderr)
    print("[py] tree_version=" + (_tv or "(默认: 最新树)"), file=sys.stderr)
    rc = win_lua_host.run_lua_script(game_dir, script, [str(game_dir)] + args)
    print("[py] exit=" + str(rc), file=sys.stderr)
    return rc


if __name__ == "__main__":
    sys.exit(main())
