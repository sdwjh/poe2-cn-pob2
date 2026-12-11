#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把本项目对 PoB2 引擎的本地补丁重新应用到引擎目录。

为什么需要这个脚本：
  引擎目录 poe2-engine/ 不在 git 里（本地产物），升级 PoB2 时会被整目录覆盖，
  本地补丁就会丢。本脚本把补丁做成可重复执行的，升级后跑一遍即可恢复。

当前维护的本地补丁：
  1) Data/Uniques/jewel.lua —— 补 PoB2 原库没有的传奇珠宝
     （Ritual Jewel / Delirium Jewel / Apostates Heart / Special Emerald Jewel）。
     PoB2 原库只收录 9 条；国服角色的珠宝要用到这 4 条，缺了引擎就认不出。
     内容来源：data/pob2_uniques_db.json（用 dump_unique_db.lua 从引擎转储）。
  2) Data/TradeSiteStats_CN.lua —— 国服交易站展示数据（引擎原库没有）。
     内容来源：data/cn_stats.json（GGG 官方 CN trade2 stats 快照）。

用法：
  python poe2-kit/apply_engine_patches.py          # 应用补丁（幂等）
  python poe2-kit/apply_engine_patches.py --check  # 只检查，不改
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent / "poe2-engine" / "PoE2Game"

# 国服专属的传奇珠宝（PoB2 原库没有，我们补进引擎）
LOCAL_JEWEL_UNIQUES = (
    "Ritual Jewel",
    "Delirium Jewel",
    "Apostates Heart",
    "Special Emerald Jewel",
)


def _lua_unique_names(text):
    """Data/Uniques/*.lua 里字面 [[...]] 块的 unique 名。"""
    out = set()
    for part in text.split("[[")[1:]:
        head = part.split("]]")[0].strip().split(chr(10))[0].strip()
        if head and not head.startswith("--"):
            out.add(head.split(",")[0].strip())
    return out


def patch_jewel_uniques(db_path, check_only=False):
    """把本地补的传奇珠宝写回引擎的 Data/Uniques/jewel.lua。"""
    jl = ENGINE / "Data" / "Uniques" / "jewel.lua"
    if not jl.is_file():
        print("[跳过] 引擎里没有 Data/Uniques/jewel.lua")
        return []
    text = jl.read_text(encoding="utf-8", errors="replace")
    have = _lua_unique_names(text)
    try:
        db = json.loads(Path(db_path).read_text(encoding="utf-8"))
    except Exception as e:
        print("[跳过] 读不到转储（%s）" % str(e)[:60])
        return []
    entries = {}
    for u in (db.get("uniques") or []):
        entries[u.get("name")] = u.get("raw")
    missing = []
    for _n in LOCAL_JEWEL_UNIQUES:
        if _n in have:
            continue
        _raw = entries.get(_n)
        if not _raw:
            print("[缺源] %s 不在转储里，跳过" % _n)
            continue
        missing.append((_n, _raw))
    if not missing:
        print("[OK ] 传奇珠宝本地补丁已在（%d 条）" % len(LOCAL_JEWEL_UNIQUES))
        return []
    if check_only:
        print("[需补] %s" % ", ".join(n for n, _r in missing))
        return [n for n, _r in missing]
    add = []
    for _n, _raw in missing:
        _body = _raw
        if _body.startswith("Rarity: UNIQUE"):
            _body = _body.split(chr(10), 1)[1] if chr(10) in _body else ""
        add.append("[[" + chr(10) + _body + chr(10) + "]],")
    text = text.rstrip()
    if not text.endswith("}"):
        return []
    text = text[:-1].rstrip() + chr(10) + chr(10) + chr(10).join(add) + chr(10) + "}" + chr(10)
    jl.write_text(text, encoding="utf-8")
    print("[已补] %s -> jewel.lua" % ", ".join(n for n, _r in missing))
    return [n for n, _r in missing]


def patch_tree_version(engine_dir=None, check_only=False):
    """让引擎的「最新树版本」可由环境变量 POB2_TREE_VERSION 指定。

    为什么需要：
      PoB2 默认用 latestTreeVersion（1.0 起是 1_0），但 1.0 之前采集的角色数据
      落在旧树上（我们的是 0_5）。不钉住版本，扫描与面板会各用各的树，
      数值对不上（实测：扫描用 1_0 树、面板用 0_5 树，DPS 差 6 倍）。

    放在 GameVersions.lua 是因为**所有** Lua 入口都从这里取版本
      （扫描、测量、守护进程…，共 15 个入口各自实现 LoadModule，逐个挂钩太脆）。
    之前 load_probe.lua / pob2_server.lua 里也有同样的钩子，留着当兜底。
    """
    eng = Path(engine_dir) if engine_dir else (HERE.parent / "poe2-engine" / "PoE2Game")
    _f = eng / "GameVersions.lua"
    if not _f.is_file():
        print("[跳过] 引擎里没有 GameVersions.lua")
        return False
    _t = _f.read_text(encoding="utf-8", errors="replace")
    _old = "latestTreeVersion = treeVersionList[#treeVersionList]"
    _new = 'latestTreeVersion = os.getenv("POB2_TREE_VERSION") or treeVersionList[#treeVersionList]'
    if _new in _t:
        print("[OK ] GameVersions.lua 的树版本补丁已在")
        return False
    if _old not in _t:
        print("[跳过] GameVersions.lua 里找不到 latestTreeVersion 赋值（版本变了？）")
        return False
    if check_only:
        print("[需补] GameVersions.lua 的树版本补丁")
        return True
    _f.write_text(_t.replace(_old, _new), encoding="utf-8")
    print("[已补] GameVersions.lua 的树版本补丁（POB2_TREE_VERSION 可覆盖）")
    return True


def patch_trade_site_cn(stats_path, check_only=False):
    """国服交易站展示数据（引擎原库没有，我们补一份 CN 版）。"""
    dst = ENGINE / "Data" / "TradeSiteStats_CN.lua"
    if dst.is_file():
        print("[OK ] Data/TradeSiteStats_CN.lua 已存在")
        return False
    try:
        j = json.loads(Path(stats_path).read_text(encoding="utf-8"))
    except Exception as e:
        print("[跳过] 读不到快照（%s）" % str(e)[:60])
        return False
    segs = j.get("result") or []
    if not segs:
        print("[跳过] 快照里没有段")
        return False
    if check_only:
        print("[需补] Data/TradeSiteStats_CN.lua")
        return True
    D = chr(34)
    TAB = chr(9)

    def q(s):
        return D + str(s).replace(chr(92), chr(92) * 2).replace(D, chr(92) + D) + D

    L = []
    L.append("-- This file is automatically generated, do not edit!")
    L.append("-- Game data (c) Grinding Gear Games")
    L.append("")
    L.append("-- This file contains the trade site data from the CN server")
    L.append("-- (same GGG data as Data/TradeSiteStats.lua, translated to CN).")
    L.append("")
    L.append("-- spell-checker: disable")
    L.append("return {")
    for seg in segs:
        L.append(TAB + "{")
        L.append(TAB * 2 + "[" + D + "entries" + D + "] = {")
        for e in seg.get("entries") or []:
            L.append(TAB * 3 + "{")
            L.append(TAB * 4 + "[" + D + "id" + D + "] = " + q(e.get("id")) + ",")
            L.append(TAB * 4 + "[" + D + "text" + D + "] = " + q(e.get("text")) + ",")
            L.append(TAB * 4 + "[" + D + "type" + D + "] = " + q(e.get("type")) + ",")
            L.append(TAB * 3 + "},")
        L.append(TAB * 2 + "},")
        L.append(TAB * 2 + "[" + D + "id" + D + "] = " + q(seg.get("id")) + ",")
        L.append(TAB * 2 + "[" + D + "label" + D + "] = " + q(seg.get("label")) + ",")
        L.append(TAB + "},")
    L.append("}")
    dst.write_text(chr(10).join(L) + chr(10), encoding="utf-8")
    print("[已补] Data/TradeSiteStats_CN.lua")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只检查，不改")
    a = ap.parse_args()
    if not ENGINE.is_dir():
        print("找不到引擎目录: %s" % ENGINE)
        return 1
    print("引擎: %s" % ENGINE)
    patch_tree_version(None, a.check)
    patch_jewel_uniques(HERE / "data" / "pob2_uniques_db.json", a.check)
    patch_trade_site_cn(HERE / "data" / "cn_stats.json", a.check)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
