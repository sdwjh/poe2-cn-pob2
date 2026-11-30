#!/usr/bin/env python3
"""PoB2 引擎快速安装器：单个 codeload tarball + manifest SHA1 校验。

组装成 pob4agents 风格的 game_dir：
    <out>/PoE2/            <- game_dir（lua51.dll + PoB 的 lua 模块同目录）
        Launch.lua, _SimpleGraphic.def.lua, HeadlessWrapper.lua, Modules/, Classes/, Data/, TreeData/, Export/
        lua51.dll, zlib1.dll, lua-utf8.dll, lzip.dll, zstd.dll, socket.dll, lcurl.dll, libcurl.dll, SimpleGraphic.dll
        lua/  (xml.lua, dkjson.lua, base64.lua, sha1/, socket.lua ...)
"""
from __future__ import annotations

import argparse
import hashlib
import io
import shutil
import sys
import tarfile
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote

BRANCH = "dev"
REPO = "PathOfBuildingCommunity/PathOfBuilding-PoE2"
MANIFEST_URL = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/manifest.xml"
TARBALL_URL = f"https://codeload.github.com/{REPO}/tar.gz/refs/heads/{BRANCH}"
UA = "pob4agents-poe2-installer/0.2 (+https://github.com/exilemoulei/pob4agents)"

RUNTIME_FILES = ["lua51.dll", "zlib1.dll", "lua-utf8.dll", "lzip.dll", "zstd.dll",
                 "socket.dll", "lcurl.dll", "libcurl.dll", "SimpleGraphic.dll",
                 "abseil_dll.dll", "concrt140.dll", "d3dcompiler_47.dll", "fmt.dll",
                 "glfw3.dll", "libEGL.dll", "libGLESv2.dll", "libwebpdecoder.dll",
                 "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll",
                 "msvcp140_atomic_wait.dll", "msvcp140_codecvt_ids.dll", "msvcr100.dll",
                 "re2.dll", "vcruntime140.dll", "vcruntime140_1.dll", "z.dll"]
VENDOR = ["src/HeadlessWrapper.lua", "src/_SimpleGraphic.def.lua"]


def get(url: str, timeout: int = 120) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def manifest_sha1_map() -> dict[str, str]:
    root = ET.fromstring(get(MANIFEST_URL).decode("utf-8"))
    out = {}
    for f in root.findall("File"):
        if f.get("name") and f.get("sha1"):
            out[f.get("name")] = f.get("sha1")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = Path(args.out).resolve()
    game = out / "PoE2"
    if game.exists():
        shutil.rmtree(game)
    game.mkdir(parents=True, exist_ok=True)

    print("[1/5] 下载 tarball ...", flush=True)
    blob = get(TARBALL_URL, timeout=300)
    print(f"      {len(blob)/1048576:.1f} MiB", flush=True)

    print("[2/5] 解压 src/ ...", flush=True)
    n = 0
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tf:
        for m in tf.getmembers():
            if not m.isfile():
                continue
            parts = m.name.split("/", 1)
            if len(parts) < 2:
                continue
            rel = parts[1]
            if not (rel.startswith("src/") or rel.startswith("runtime/")):
                continue
            dest = game / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            src = tf.extractfile(m)
            if src:
                dest.write_bytes(src.read())
                n += 1
    print(f"      解压 {n} 个文件", flush=True)

    print("[3/5] 补 vendor 文件 (manifest 未收录但无头必需) ...", flush=True)
    raw = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/"
    for rel in VENDOR:
        try:
            (game / rel).write_bytes(get(raw + quote(rel)))
            print(f"      + {rel}", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"      ! {rel}: {exc}", flush=True)

    print("[4/5] SHA1 校验（对照 manifest）...", flush=True)
    try:
        smap = manifest_sha1_map()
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
        got = hashlib.sha1(p.read_bytes()).hexdigest()
        if got == sha1:
            ok += 1
        else:
            bad += 1
            if len(bad_list) < 8:
                bad_list.append(name)
    print(f"      匹配 {ok} / 不符 {bad} / manifest 有但本地缺 {miss}", flush=True)
    for b in bad_list:
        print("      ! " + b)

    print("[5/5] 校验关键文件 ...", flush=True)
    for k in ["lua51.dll", "zlib1.dll", "Launch.lua", "_SimpleGraphic.def.lua",
              "HeadlessWrapper.lua", "Modules", "Classes", "Data", "TreeData",
              "lua/xml.lua", "lua/dkjson.lua"]:
        p = game / k
        print(f"      {'OK ' if p.exists() else '!! '} {k}", flush=True)

    files = [f for f in game.rglob("*") if f.is_file()]
    print(f"      共 {len(files)} 文件, {sum(f.stat().st_size for f in files)/1048576:.1f} MiB -> {game}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
