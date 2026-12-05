#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一跑子进程：**Windows 下不弹控制台窗口**。

★ 为什么需要：
   跑一次完整链会起十几次子进程（转换器 / PoB2 / 扫描 / 闸门）。
   默认的 subprocess 在某些启动方式下（从 GUI、Agent、被 detach 的宿主）会**每弹一个新 cmd 窗口**。
   CREATE_NO_WINDOW 让子进程不创建控制台窗口，输出照旧走管道。

★ 用法：把 `subprocess.run(...)` 换成 `_proc.run(...)`（参数完全兼容）。
"""
import os
import subprocess

# Windows：CREATE_NO_WINDOW = 不新建控制台窗口
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def run(cmd, **kw):
    """subprocess.run 的薄封装：自动加 CREATE_NO_WINDOW（Windows）。"""
    if NO_WINDOW and os.name == "nt":
        kw.setdefault("creationflags", NO_WINDOW)
    return subprocess.run(cmd, **kw)


def popen(cmd, **kw):
    """subprocess.Popen 的薄封装：自动加 CREATE_NO_WINDOW（Windows）。"""
    if NO_WINDOW and os.name == "nt":
        kw.setdefault("creationflags", NO_WINDOW)
    return subprocess.Popen(cmd, **kw)


def call(cmd, **kw):
    """subprocess.check_call 的薄封装。"""
    if NO_WINDOW and os.name == "nt":
        kw.setdefault("creationflags", NO_WINDOW)
    return subprocess.check_call(cmd, **kw)


def check_output(cmd, **kw):
    """subprocess.check_output 的薄封装。"""
    if NO_WINDOW and os.name == "nt":
        kw.setdefault("creationflags", NO_WINDOW)
    return subprocess.check_output(cmd, **kw)

