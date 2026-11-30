#!/usr/bin/env python3
"""把 PoB2 原生布局 (src/ + runtime/) 合并成 pob4agents 的 game_dir 布局。

    <engine>/PoE2Game/
        Launch.lua, HeadlessWrapper.lua, _SimpleGraphic.def.lua, GameVersions.lua
        Modules/ Classes/ Data/ TreeData/ Export/ UpdateApply.lua UpdateCheck.lua
        lua51.dll zlib1.dll lua-utf8.dll lzip.dll zstd.dll socket.dll lcurl.dll libcurl.dll SimpleGraphic.dll ...
        lua/  (xml.lua dkjson.lua base64.lua sha2.lua socket.lua sha1/)
    Assets/ 不复制（headless 用 _SimpleGraphic.def.lua 的桩实现）。
"""
from __future__ import annotations

import hashlib
import shutil
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

BRANCH = "dev"
REPO = "PathOfBuildingCommunity/PathOfBuilding-PoE2"
MANIFEST_URL = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/manifest.xml"
UA = "pob4agents-poe2-merge/0.1"
RUNTIME_DLLS = ["lua51.dll", "zlib1.dll", "lua-utf8.dll", "lzip.dll", "zstd.dll",
                 "socket.dll", "lcurl.dll", "libcurl.dll", "SimpleGraphic.dll",
                 "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll",
                 "msvcp140_atomic_wait.dll", "msvcp140_codecvt_ids.dll",
                 "vcruntime140.dll", "vcruntime140_1.dll", "z.dll", "fmt.dll",
                 "concrt140.dll", "re2.dll", "msvcr100.dll"]


def main() -> int:
    engine = Path(sys.argv[1]).resolve()
    native = engine / "PoE2"
    game = engine / "PoE2Game"
    if game.exists():
        shutil.rmtree(game)
    game.mkdir(parents=True)

    print("[1/3] 复制 src/ (排除 Assets)", flush=True)
    src = native / "src"
    n = 0
    for item in src.iterdir():
        if item.name == "Assets":
            continue
        dst = game / item.name
        if item.is_dir():
            shutil.copytree(item, dst)
            n += sum(1 for _ in dst.rglob("*") if _.is_file())
        else:
            shutil.copy2(item, dst)
            n += 1
    print(f"      {n} 个文件", flush=True)

    print("[2/3] 复制 runtime/", flush=True)
    rt = native / "runtime"
    m = 0
    for name in RUNTIME_DLLS:
        p = rt / name
        if p.is_file():
            shutil.copy2(p, game / name)
            m += 1
    ldir = rt / "lua"
    if ldir.is_dir():
        shutil.copytree(ldir, game / "lua")
        m += sum(1 for _ in (game / "lua").rglob("*") if _.is_file())
    print(f"      {m} 个文件", flush=True)

    print("[3/3] SHA1 校验 (对照 manifest)", flush=True)
    try:
        req = urllib.request.Request(MANIFEST_URL, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            root = ET.fromstring(r.read().decode("utf-8"))
        smap = {f.get("name"): f.get("sha1") for f in root.findall("File") if f.get("name") and f.get("sha1")}
    except Exception as exc:  # noqa: BLE001
        print(f"      ! manifest 不可用: {exc}", flush=True)
        smap = {}
    ok = bad = miss = 0
    bad_list = []
    for name, sha1 in smap.items():
        p = game / name
        if not p.is_file():
            miss += 1
            continue
        if hashlib.sha1(p.read_bytes()).hexdigest() == sha1:
            ok += 1
        else:
            bad += 1
            if len(bad_list) < 10:
                bad_list.append(name)
    print(f"      匹配 {ok} / 不符 {bad} / 本地缺 {miss}", flush=True)
    for b in bad_list:
        print("      ! " + b)

    for k in ["lua51.dll", "zlib1.dll", "Launch.lua", "_SimpleGraphic.def.lua",
              "HeadlessWrapper.lua", "Modules", "Classes", "Data", "TreeData",
              "lua/xml.lua", "lua/dkjson.lua"]:
        print(f"      {'OK ' if (game/k).exists() else '!! '} {k}", flush=True)
    files = [f for f in game.rglob("*") if f.is_file()]
    print(f"      共 {len(files)} 文件, {sum(f.stat().st_size for f in files)/1048576:.1f} MiB -> {game}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
