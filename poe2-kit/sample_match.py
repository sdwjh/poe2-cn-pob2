#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""样本目录解析：把"当前角色"和"配套的国服原始样本"对上（确定性，不猜）。

背景：闸门以前把 char1/char2 两个固定角色写死，查别的角色时就会拿错样本去比 ——
要么直接崩（找不到目录），要么比出一堆误导性的 XX。

匹配规则（全部确定，无模糊匹配）：
  1. 角色身份：样本 GetRoleInfo.json 的 role.name + role.level 与 char_data.character 一致；
  2. 装备件数：样本 GetEquipments.json 的装备数与 char_data.equipment 条数一致
     （同一角色可能有多个抓取版本，靠件数把它们分开）。
两条都满足才算配套；不满足就明说，不猜。
"""
import json
from pathlib import Path


def jload(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def role_of_sample(d):
    """样本目录的角色身份 (name, level)；读不到返回 None。"""
    ri = Path(d) / "GetRoleInfo.json"
    if not ri.is_file():
        return None
    role = (jload(ri) or {}).get("role") or {}
    if not role.get("name"):
        return None
    return (role.get("name"), role.get("level"))


def equip_count(d):
    """样本里的装备件数；读不到返回 None。"""
    eq = jload(Path(d) / "GetEquipments.json") or {}
    return len(eq.get("equipments") or [])


def match_sample(cd_path, samples_root=None):
    """按当前角色找配套样本目录。返回 (目录|None, 错误说明|None)。

    samples_root 缺省 = 本模块所在 kit 的同级 samples/（闸门脚本都在 kit 内）。
    """
    if samples_root is None:
        samples_root = Path(__file__).resolve().parent.parent / "samples"
    cd = jload(cd_path) or {}
    ch = cd.get("character") or {}
    want_name, want_lvl = ch.get("name"), ch.get("level")
    want_n = len(cd.get("equipment") or [])
    cands = []
    root = Path(samples_root)
    if root.is_dir():
        for d in sorted(root.iterdir()):
            if not d.is_dir():
                continue
            ident = role_of_sample(d)
            if ident and want_name and ident[0] == want_name and str(ident[1]) == str(want_lvl):
                cands.append((d, equip_count(d)))
    if not cands:
        return None, ("samples/ 下没有与当前角色匹配的样本目录（name=%s level=%s）；"
                      "请用 --samples 指定样本目录" % (want_name, want_lvl))
    exact = [d for d, n in cands if n == want_n]
    if len(exact) == 1:
        return exact[0], None
    if not exact:
        return None, ("找到 %d 个同角色样本目录，但装备件数与当前数据不符（当前 %d 件，样本 %s）；"
                      "请用 --samples 指定" % (len(cands), want_n,
                                             ", ".join("%s=%s" % (d.name, n) for d, n in cands)))
    print("[提示] %d 个样本目录与当前角色完全一致，按第一个继续: %s"
          % (len(exact), ", ".join(d.name for d in exact)))
    return exact[0], None


def resolve_samples(cd_path, samples_root=None, argv=()):
    """闸门脚本统一入口：位置参数/--samples 优先，否则按当前角色自动匹配。

    返回 (样本目录|None, 错误说明|None)。
    """
    sdir = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--samples" and i + 1 < len(argv):
            sdir = Path(argv[i + 1]); i += 2; continue
        # ★ --data-dir / --char 是"产物目录"参数，不是样本目录 —— 必须跳过它们及其值，
        #   否则会把 data/roles/<角色> 当样本目录去 samples/ 下找（找不到 -> 闸门误红）。
        if a in ("--data-dir", "--char", "--out"):
            i += 2; continue
        if not a.startswith("-") and sdir is None:
            sdir = Path(a); i += 1; continue
        i += 1
    if sdir is not None:
        sdir = Path(sdir)
        if not sdir.is_absolute():
            sdir = Path(samples_root) / sdir
        if not (sdir / "GetEquipments.json").is_file():
            return None, ("样本目录不可用（缺 GetEquipments.json）：%s" % sdir)
        return sdir, None
    return match_sample(cd_path, samples_root)
