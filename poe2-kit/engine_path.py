#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PoB2 引擎目录的统一解析（所有需要读引擎的模块都用这个）。

之前各模块各写各的路径，结果**两套并存**：
  - verify_lexicon 用仓库级（poe2-kit/../poe2-engine，即本地 junction）
  - ground / guardrails 用工作区级（poe2-kit/../../poe2-engine）
两者只在某些布局下恰好同时存在；删掉 junction 后词典检查就崩，而机制查询照常工作 ——
"引擎在不在"这件事取决于你碰的是哪个模块，这很糟。

统一后按顺序找：
  1) 仓库级 junction（正式安装方式：仓库内 mklink /J poe2-engine <引擎目录>）
  2) 工作区级（开发布局：引擎与仓库同级）
  3) 都找不到 -> None（调用方必须优雅降级，不当成"没有建模"）
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

# 候选顺序：仓库级优先（junction 是官方推荐做法），再工作区级
_CANDIDATES = [
    ROOT / "poe2-engine" / "PoE2Game",                       # 仓库内 junction
    ROOT.parent / "poe2-engine" / "PoE2Game",                # 与仓库同级（开发布局）
]


def find_engine():
    """返回 PoB2 引擎目录（PoE2Game），找不到返回 None。"""
    for c in _CANDIDATES:
        if c.is_dir() and (c / "Data").is_dir():
            return c
    return None


def engine_data():
    """引擎的 Data 目录，找不到返回 None。"""
    e = find_engine()
    return (e / "Data") if e else None


def engine_modules():
    """引擎的 Modules 目录，找不到返回 None。"""
    e = find_engine()
    return (e / "Modules") if e else None


def engine_description():
    """人类可读的当前引擎位置说明（给报告/错误信息用）。"""
    e = find_engine()
    if e:
        return str(e)
    return "未找到（尝试过: %s）" % ", ".join(str(c) for c in _CANDIDATES)
