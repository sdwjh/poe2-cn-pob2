#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""★ 测试用的**角色产物目录**解析（★ 多角色布局下测试不再失联）。

★ 背景：★ 产物现在在 data/roles/<角色>/ 下，★ 而旧测试硬编码 kit/data（平面布局）
  -> 单测跑起来全是 FileNotFoundError -> ★ 等于没有守门人。

★ 解析顺序（确定性，不猜）：
  1) 命令行 --data-dir
  2) 环境变量 POE2_DATA_DIR
  3) data/current_role.txt 指向的角色目录（边界的唯一真相来源）
  4) data/roles/ 下唯一一个有产物的角色目录（没指针时的兜底）
★ 多个角色且未指定 -> 报错并列出候选（不猜哪一个）

★ 边界：本工具只服务一份连接数据（最新给的那份），不保留旧角色。
  旧角色的产物留在目录里会被当成基线，所以：
  - data/current_role.txt 是唯一的角色指针；
  - 平面布局（kit/data 根下的 char_data.json 等）不再作为兜底，
    兜底它等于用旧数据算新角色。
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ★ 判定「这个目录有角色产物」的标志文件
MARKERS = ("pob2_output.json", "char_data.json", "build_structure.json")


def _has_artifacts(d):
    return any((d / m).is_file() for m in MARKERS)


def current_role_name(base=None):
    """边界指针：data/current_role.txt 里的角色目录名（归 role_boundary 管，这里只转出）。"""
    if base:
        try:
            return (Path(base) / "current_role.txt").read_text(encoding="utf-8").strip() or None
        except Exception:
            return None
    import role_boundary
    return role_boundary.current_role_name() or None


def current_role_dir(base=None):
    """边界指针指向的角色目录；不存在返回 None。"""
    n = current_role_name(base)
    if not n:
        return None
    b = Path(base) if base else (HERE / "data")
    d = b / "roles" / n
    return d if d.is_dir() else None


def role_candidates(base=None):
    """列出有产物的角色目录（★ 按名字排序，★ 确定性）。"""
    b = Path(base) if base else (HERE / "data")
    r = b / "roles"
    if not r.is_dir():
        return []
    return [d for d in sorted(r.iterdir()) if d.is_dir() and _has_artifacts(d)]


def resolve_role_data(argv=None, base=None):
    """★ 解析本次测试该用哪个产物目录。

    ★ 返回 Path；★ 多个候选且未指定时抛 SystemExit（★ 明确要求指定，★ 不猜）。
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--data-dir" in argv:
        i = argv.index("--data-dir")
        if i + 1 < len(argv):
            return Path(argv[i + 1]).resolve()
    _env = os.environ.get("POE2_DATA_DIR")
    if _env:
        return Path(_env).resolve()
    # 边界指针优先：只服务 current_role.txt 指向的那一份连接数据
    _cur = current_role_dir(base)
    if _cur is not None:
        return _cur.resolve()
    _cands = role_candidates(base)
    if len(_cands) == 1:
        return _cands[0]
    if len(_cands) > 1:
        # 多个角色：报错（不猜哪一个，也不拿排序第一个当答案）
        #   要指定：--data-dir / POE2_DATA_DIR；或在 data/current_role.txt 写上角色目录名
        raise SystemExit(
            "[test_paths] 有 %d 个角色产物目录，但没指定用哪个：%s\n"
            "  指定方式：--data-dir <目录> / POE2_DATA_DIR=<目录>，"
            "或在 data/current_role.txt 写上角色目录名"
            % (len(_cands), "、".join(c.name for c in _cands)))
    # 没有角色目录：不再兜底到平面布局（kit/data 根下的 char_data.json 是旧角色的残留）
    raise SystemExit(
        "[test_paths] 找不到角色产物目录（data/roles/ 下没有有产物的角色）\n"
        "  先跑 run_role_pipeline.py --role <角色> --samples <样本目录>")

def usable_baseline(base=None):
    """能当测试基线的角色目录：目录存在且九道闸门全过才算。

    背景：0.25.0 引擎之后，1.0 之前的旧角色基线天然是红的
    （词典与引擎的基底表对不上、几个旧辅助宝石名在 0.25.0 里已不存在），
    而闸门红时扫描层会拒绝执行，依赖扫描的测试就会一片红。
    所以这里只认闸门全过的角色；没有就返回 None，由调用方跳过。
    """
    for d in role_candidates(base):
        try:
            va = json.loads((d / "verify_all.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        if va.get("allPass") is True:
            return d
    return None

def add_data_dir_arg(ap):
    """给 argparse 加 --data-dir（★ 各测试统一用）。"""
    ap.add_argument("--data-dir", default=None,
                    help="character artifact dir (default: the only role under data/roles)")
    return ap

