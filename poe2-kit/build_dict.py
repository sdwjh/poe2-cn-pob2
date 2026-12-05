#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""词典重建编排器 —— 一条命令重建全部 CN<->EN 映射表。

顺序（每步的输入来自上一步的产物 + GGG/PoB2 自己的数据）：
  1) build_maps.py --target quest   国服 quest 行 -> PoB2 标准措辞      [离线]
  2) fill_lexicon.py --target unique,rune,skill,support
                                    PoB2 资产名 -> poe2db 中文名      [bulk 即缓存]
  3) build_unique_map.py --write     清洗 + 合并 unique 映射表          [离线]
  4) build_maps.py --target skill,base
                                    poe2db 页面 -> 技能/基底映射       [需网络]
  5) build_lexicon.py                组装 lexicon.json                  [离线]

用法:
    python build_dict.py            # 离线重建（不联网）
    python build_dict.py --refresh  # 联网重抓缺失项
"""
import os
import _proc  # noqa: E402  (无弹窗子进程)
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable

STEPS_OFFLINE = [
    ["build_maps.py", ["--target", "quest"]],
    ["build_unique_map.py", ["--write"]],
    ["build_lexicon.py", []],
]

STEPS_NET = [
    ["fill_lexicon.py", ["--target", "unique,rune,skill,support"]],
    ["build_maps.py", ["--target", "skill,base"]],
    ["build_unique_map.py", ["--write"]],
    ["build_lexicon.py", []],
]


def run(script, args):
    print("\n>>> %s %s" % (script, " ".join(args)), flush=True)
    r = _proc.run([PY, str(HERE / script)] + args, cwd=str(HERE))
    if r.returncode != 0:
        print("!! %s 失败(exit=%s)" % (script, r.returncode))
    return r.returncode


def main() -> int:
    refresh = "--refresh" in sys.argv[1:]
    steps = STEPS_NET if refresh else STEPS_OFFLINE
    print("词典重建：%s（%d 步）" % ("联网刷新" if refresh else "离线", len(steps)))
    bad = 0
    for script, args in steps:
        if run(script, args) != 0:
            bad += 1
    print("\n完成。失败步骤: %d" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())