#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单一连接边界：这个项目只对**最新给的那份连接数据**有效。

规则（长期有效，不是一次性的清理）：
  1. 工具只算一份连接数据 —— data/current_role.txt 指向的那份；
  2. 拿到新的连接（share_code）-> **旧角色数据一律丢弃**，重新抓取、重新算；
  3. 不保留旧角色的任何产物、样本与对照数据 —— 它们只会污染计算；
  4. 角色目录、样本目录、连接码都只有一个真相来源，指针文件写死。

本模块是边界的唯一所有者：
  - 指针读写（角色目录名、share_code）
  - 丢弃旧数据（角色产物目录、角色样本目录）
  - 换连接（丢弃 -> 记指针 -> 重新抓取）

用法:
  python poe2-kit/role_boundary.py --show           # 看当前边界
  python poe2-kit/role_boundary.py --discard-stale   # 删掉当前角色之外的数据
  python poe2-kit/role_boundary.py --switch <share_code> [--role <名字>]
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
ROLES_DIR = DATA / "roles"
SAMPLES_DIR = ROOT / "samples"

# 指针文件名（两个都放在 kit/data/ 下，它们能进 git，边界可复现）
ROLE_POINTER = "current_role.txt"
SHARE_POINTER = "current_share_code.txt"

# 分享码是「能拿到角色数据的凭据」，真实码不进仓库。
#   真实码从环境变量 POE2_SHARE_CODE 读；仓库里的指针文件只放占位。
SHARE_ENV = "POE2_SHARE_CODE"
SHARE_PLACEHOLDER = "在此填入你的分享码，或设环境变量 POE2_SHARE_CODE"

# 本地落盘用的文件（进 .gitignore，真实码只留在这台机器上，不进仓库）
SHARE_LOCAL_POINTER = "current_share_code.local.txt"

# 本进程记住的当前连接码（不落盘）
_CURRENT_SHARE = ""

# 样本目录里的这几个不是角色样本，不参与「丢弃旧角色」
SAMPLE_KEEP = ("minimal",)


def _read(path):
    try:
        return path.read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def current_role_name():
    """当前角色目录名（边界的唯一真相来源）。"""
    return _read(DATA / ROLE_POINTER)


def current_share_code():
    """当前连接的 share_code。

    优先读环境变量 POE2_SHARE_CODE；没有才回退到 data/current_share_code.txt。
    仓库里的那个文件**只是占位** —— 分享码是能拿到角色数据的凭据，不该进仓库。
    占位内容原样返回时按「没有码」处理（空串），免得把占位当成码去抓数据。
    """
    _env = os.environ.get(SHARE_ENV, "").strip()
    if _env:
        return _env
    if _CURRENT_SHARE:
        return _CURRENT_SHARE
    _local = _read(DATA / SHARE_LOCAL_POINTER)
    if _local:
        return _local
    _file = _read(DATA / SHARE_POINTER)
    if not _file or _file == SHARE_PLACEHOLDER:
        return ""
    return _file


def set_current_role(name):
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / ROLE_POINTER).write_text(str(name).strip() + "\n", encoding="utf-8")


def set_current_share_code(code):
    """记录当前连接的 share_code。

    真实码写进**本地文件**（current_share_code.local.txt，进 .gitignore），
    被跟踪的指针文件保持占位 —— 仓库里不留真实分享码。
    本地流程照旧：跑完 --share 之后，下次运行仍能从本地文件读到码。

    ★ 空码 = **没有分享码**（不是「有一个空分享码」）：此时把本地指针文件**删掉**，
      不留「存在但内容为空」的坏状态 —— 那会让「本地文件要么不存在、要么有内容」
      这条不变量失效（见 test_role_boundary.py 的那条断言）。
    """
    global _CURRENT_SHARE
    _code = str(code or "").strip()
    _CURRENT_SHARE = _code
    DATA.mkdir(parents=True, exist_ok=True)
    if _code:
        (DATA / SHARE_LOCAL_POINTER).write_text(_code + "\n", encoding="utf-8")
    else:
        try:
            (DATA / SHARE_LOCAL_POINTER).unlink()
        except FileNotFoundError:
            pass
    (DATA / SHARE_POINTER).write_text(SHARE_PLACEHOLDER + "\n", encoding="utf-8")
def role_dir(name=None):
    """角色产物目录。"""
    return ROLES_DIR / (name or current_role_name())


def sample_dir(name=None):
    """角色样本目录。"""
    return SAMPLES_DIR / (name or current_role_name())


def list_roles():
    """现有的角色产物目录名。"""
    if not ROLES_DIR.is_dir():
        return []
    return sorted(d.name for d in ROLES_DIR.iterdir() if d.is_dir())


def list_samples():
    """现有的角色样本目录名（不含 minimal 等非角色目录）。"""
    if not SAMPLES_DIR.is_dir():
        return []
    return sorted(d.name for d in SAMPLES_DIR.iterdir()
                  if d.is_dir() and d.name not in SAMPLE_KEEP)


def discard_stale_roles(keep=None):
    """删掉当前角色之外的角色产物目录。返回删掉的名字。"""
    _keep = keep or current_role_name()
    out = []
    if not ROLES_DIR.is_dir():
        return out
    for d in sorted(ROLES_DIR.iterdir()):
        if not d.is_dir() or d.name == _keep:
            continue
        shutil.rmtree(d, ignore_errors=True)
        out.append(d.name)
    return out


def discard_stale_samples(keep=None):
    """删掉当前角色之外的角色样本目录。返回删掉的名字。"""
    _keep = keep or current_role_name()
    out = []
    if not SAMPLES_DIR.is_dir():
        return out
    for d in sorted(SAMPLES_DIR.iterdir()):
        if not d.is_dir() or d.name in SAMPLE_KEEP or d.name == _keep:
            continue
        shutil.rmtree(d, ignore_errors=True)
        out.append(d.name)
    return out


def wipe_role_artifacts(name=None):
    """清空目标角色目录里的产物 —— 换连接时必须清，否则上一个角色的产物会留着。"""
    d = role_dir(name)
    if not d.is_dir():
        return d
    for _c in list(d.iterdir()):
        if _c.is_dir():
            shutil.rmtree(_c, ignore_errors=True)
        else:
            try:
                _c.unlink()
            except OSError:
                pass
    return d

def wipe_sample_dir(name=None):
    """清空目标样本目录 —— 抓取前必须清空，否则上一个角色的端点文件会残留。"""
    d = sample_dir(name)
    if d.is_dir():
        shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True, exist_ok=True)
    return d


def switch_to(share_code, role=None):
    """换连接：丢弃旧数据 -> 记下新的角色与连接码。

    返回 {"role": 角色名, "discarded_roles": [...], "discarded_samples": [...]}
    """
    _role = role or current_role_name() or "poe2-cn-wegame-1.0"
    _dr = discard_stale_roles(keep=_role)
    _ds = discard_stale_samples(keep=_role)
    set_current_role(_role)
    set_current_share_code(share_code)
    return {"role": _role, "discarded_roles": _dr, "discarded_samples": _ds}


def show():
    """当前边界的样子。"""
    return {
        "role": current_role_name(),
        "share_code": current_share_code(),
        "role_dir": str(role_dir()),
        "sample_dir": str(sample_dir()),
        "roles_on_disk": list_roles(),
        "samples_on_disk": list_samples(),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(prog="role_boundary.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--show", action="store_true", help="打印当前边界（默认动作）")
    ap.add_argument("--discard-stale", action="store_true", help="删掉当前角色之外的数据")
    ap.add_argument("--switch", default=None, metavar="SHARE_CODE", help="换连接：丢弃旧数据并记下新连接码")
    ap.add_argument("--role", default=None, help="角色目录名（--switch 用；默认沿用当前指针）")
    a = ap.parse_args(argv)
    if a.switch:
        r = switch_to(a.switch, a.role)
        print("已切换到角色 %s" % r["role"])
        print("  丢弃的角色产物目录: %s" % (r["discarded_roles"] or "无"))
        print("  丢弃的角色样本目录: %s" % (r["discarded_samples"] or "无"))
        return 0
    if a.discard_stale:
        print("丢弃的角色产物目录: %s" % (discard_stale_roles() or "无"))
        print("丢弃的角色样本目录: %s" % (discard_stale_samples() or "无"))
        return 0
    print(json.dumps(show(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
