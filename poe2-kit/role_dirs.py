#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""角色目录的动态发现（★ 不硬编码角色名）。

★ 为什么需要：★ 之前多个脚本把角色名写死（★ poe2-cn-wegame），★ 导致
  换机器 / 角色目录被删 / 换角色时，★ 脚本直接找不到目录 -> 跑不了。
  现在改成**扫描目录找第一个存在的角色**：★ 有就用，★ 没有就明确跳过。

★ 两个目录各有各的用途（★ 两者都扫，★ 但判据不同）：
  - samples/<role>/：★ 国服**原始样本**（★ GetRoleInfo.json 等），★ 转换器/回归的输入
  - poe2-kit/data/roles/<role>/：★ 转换后的**产物**（★ char_data.json / pob2_output.json）

★ 判定角色目录的标志文件（★ 确定性，★ 不猜）：
  - 样本目录：GetPanelAttr.json（★ 国服面板，★ 每个角色必有）
  - 产物目录：char_data.json 或 pob2_output.json
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

# ★ 样本目录的标志文件（★ 国服 API 原始响应）
SAMPLE_MARKERS = ("GetPanelAttr.json",)
# ★ 产物目录的标志文件（★ 转换后的角色产物）
PRODUCT_MARKERS = ("char_data.json", "pob2_output.json")


def sample_dirs(base=None):
    """★ 列出 samples/ 下像角色样本的目录（★ 按名字排序，★ 确定性）。"""
    b = Path(base) if base else (REPO / "samples")
    if not b.is_dir():
        return []
    out = []
    for d in sorted(b.iterdir()):
        if not d.is_dir():
            continue
        if any((d / m).is_file() for m in SAMPLE_MARKERS):
            out.append(d)
    return out


def product_dirs(base=None):
    """★ 列出 data/roles/ 下有角色产物的目录（★ 按名字排序，★ 确定性）。"""
    b = Path(base) if base else (HERE / "data" / "roles")
    if not b.is_dir():
        return []
    out = []
    for d in sorted(b.iterdir()):
        if not d.is_dir():
            continue
        if any((d / m).is_file() for m in PRODUCT_MARKERS):
            out.append(d)
    return out


def first_sample(base=None):
    """★ 第一个角色样本目录；★ 没有就返回 None（★ 调用方据此跳过，★ 不红）。"""
    ds = sample_dirs(base)
    return ds[0] if ds else None


def first_product(base=None):
    """★ 第一个角色产物目录；★ 没有就返回 None（★ 调用方据此跳过，★ 不红）。"""
    ds = product_dirs(base)
    return ds[0] if ds else None
