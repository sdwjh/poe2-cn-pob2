#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build 槽管理（对齐上游的状态层语义：槽位 / revision / undo-redo / 来源标签）。

★ 上游的对应物：
   - `pob load/save/export-code --target <slug>` -> 多个具名 build 槽
   - `BuildTransaction`：改动在事务里做，默认**回滚**（零残留），`--apply` 才落盘
   - `SlotHistory`：committed build / undo-redo 栈 / revision / 来源标签，是 slot 文件的唯一写入者
   - `[Env: ... (rev=N)]` 回执：每次读回执里带版本号

★ 我们的对应实现（**不造新语义**，全部落在 PoB2 自己的 undo 机制上）：
   - 槽位 = `data/slots/<slug>/` 下的角色产物目录（每个槽位一份 char_data + 产物）
   - revision = 每次提交 +1（存在 slots.json 里）
   - undo/redo = PoB2 的 ItemsTab/SkillsTab/PassiveSpec 自带 undo 栈（编辑内核的 undo/redo op）
   - 来源标签 = 提交时记的 note（例如 "换了灵魂甲胄"）

★ 铁律：
   1. **槽位之间数据隔离**：每个槽位一个目录，互不污染。
   2. **提交才落盘**：what-if 的编辑默认零残留；只有 `commit` 才写 char_data + 产物。
   3. **不做角色之间的对比**：槽位是「同一个角色的不同版本」，不是「不同角色」。

★ 用法：
    python poe2-kit/slots.py --data-dir <角色产物目录> list
    python poe2-kit/slots.py --data-dir <目录> new <slug> --note "初版"
    python poe2-kit/slots.py --data-dir <目录> switch <slug>
    python poe2-kit/slots.py --data-dir <目录> commit <slug> --note "换了灵魂甲胄" --revision N
    python poe2-kit/slots.py --data-dir <目录> current
"""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _slots_file(data_dir):
    return Path(data_dir) / "slots.json"


def _load(data_dir):
    f = _slots_file(data_dir)
    if not f.is_file():
        return {"slots": {}, "current": None, "nextRevision": 1}
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return {"slots": {}, "current": None, "nextRevision": 1}


def _save(data_dir, st):
    f = _slots_file(data_dir)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def slot_dir(data_dir, slug):
    return Path(data_dir) / "slots" / slug


def cmd_list(data_dir):
    st = _load(data_dir)
    if not st["slots"]:
        print("（还没有槽位）")
        return 0
    print("当前槽位: %s" % (st.get("current") or "-"))
    for slug, m in st["slots"].items():
        mark = "*" if slug == st.get("current") else " "
        print("  %s %-16s rev=%-3s %s" % (mark, slug, m.get("revision"), m.get("note") or ""))
    return 0


def cmd_new(data_dir, slug, note="", copy_from=None):
    st = _load(data_dir)
    if slug in st["slots"]:
        print("槽位已存在: %s" % slug)
        return 1
    d = slot_dir(data_dir, slug)
    d.mkdir(parents=True, exist_ok=True)
    src = Path(data_dir)
    if copy_from:
        src = slot_dir(data_dir, copy_from)
    for f in ("char_data.json",):
        if (src / f).is_file():
            shutil.copy2(src / f, d / f)
    st["slots"][slug] = {"slug": slug, "revision": st.get("nextRevision", 1),
                         "note": note or "新建", "createdAt": time.strftime("%Y-%m-%d %H:%M:%S"),
                         "dir": str(d)}
    st["nextRevision"] = st.get("nextRevision", 1) + 1
    st["current"] = slug
    _save(data_dir, st)
    print("已建槽位 %s（rev=%s）" % (slug, st["slots"][slug]["revision"]))
    return 0


def cmd_switch(data_dir, slug):
    st = _load(data_dir)
    if slug not in st["slots"]:
        print("没有这个槽位: %s（现有：%s）" % (slug, ", ".join(st["slots"]) or "无"))
        return 1
    st["current"] = slug
    _save(data_dir, st)
    m = st["slots"][slug]
    print("当前槽位 -> %s（rev=%s）" % (slug, m.get("revision")))
    return 0


def cmd_commit(data_dir, slug, note="", revision=None, char_data=None):
    """提交：把当前角色数据写进槽位（revision +1）。

    ★ 只有这里会落盘；what-if 编辑默认零残留。
    """
    st = _load(data_dir)
    if slug not in st["slots"]:
        print("没有这个槽位: %s" % slug)
        return 1
    d = slot_dir(data_dir, slug)
    d.mkdir(parents=True, exist_ok=True)
    src = Path(char_data) if char_data else (Path(data_dir) / "char_data.json")
    if not src.is_file():
        print("找不到 char_data: %s" % src)
        return 1
    shutil.copy2(src, d / "char_data.json")
    m = st["slots"][slug]
    if revision is not None:
        m["revision"] = int(revision)
    else:
        m["revision"] = int(m.get("revision", 0)) + 1
    m["note"] = note or m.get("note")
    m["updatedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    st["nextRevision"] = max(st.get("nextRevision", 1), int(m["revision"]) + 1)
    _save(data_dir, st)
    print("已提交 %s（rev=%s）%s" % (slug, m["revision"], ("｜" + note) if note else ""))
    return 0


def cmd_current(data_dir):
    st = _load(data_dir)
    c = st.get("current")
    if not c:
        print("（没有当前槽位）")
        return 1
    m = st["slots"].get(c) or {}
    print("当前槽位 %s｜rev=%s｜%s" % (c, m.get("revision"), m.get("note") or ""))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("cmd", nargs="?", default="list",
                    choices=["list", "new", "switch", "commit", "current"])
    ap.add_argument("slug", nargs="?", default=None)
    ap.add_argument("--note", default="", help="来源标签")
    ap.add_argument("--revision", type=int, default=None)
    ap.add_argument("--copy-from", default=None, help="从哪个槽位复制初版")
    ap.add_argument("--char-data", default=None, help="提交时用哪个 char_data（默认 <data-dir>/char_data.json）")
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    if a.cmd == "list":
        return cmd_list(dd)
    if a.cmd == "current":
        return cmd_current(dd)
    if not a.slug:
        print("需要槽位名")
        return 1
    if a.cmd == "new":
        return cmd_new(dd, a.slug, a.note, a.copy_from)
    if a.cmd == "switch":
        return cmd_switch(dd, a.slug)
    if a.cmd == "commit":
        return cmd_commit(dd, a.slug, a.note, a.revision, a.char_data)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
