#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""编辑内核的 Python 侧：把「编辑意图」变成 PoB2 进程内的改动，并给出前后差异。

★ 为什么需要它（对齐上游的 what-if 语义）：
   上游 `item try` / `skill set` / `tree change` = 在内存里改 build -> 重算 -> 对比，
   默认回滚（零残留），--apply 才落盘。
   我们之前只能「改 char_data 再整条重跑」（秒级/变体级），表达不了「连续改多件」。

★ 铁律：
   1. **只调用 PoB2 自己的 API**（ItemsTab:EquipItemInSet / PassiveSpec:AllocNode …），
      不自己实现装备/天赋的语义。
   2. **不推算**：所有差异数字都来自 PoB2 的 BuildOutput。
   3. **零残留**：编辑只发生在 PoB2 进程内存里，不写回 char_data / build；
      要落盘必须显式 --apply（走 run_build 重算，不是编辑副作用）。

★ 用法：
    python poe2-kit/edit.py --data-dir <角色产物目录> --equip "灵魂甲胄:Body Armour"
    python poe2-kit/edit.py --data-dir <目录> --equip "The Coming Calamity:Body Armour" \
                              --equip "法师之血:Belt" --json
    python poe2-kit/edit.py --data-dir <目录> --list-roles
"""
import argparse
import _proc  # noqa: E402  (无弹窗子进程)
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()


def _load(name, default=None):
    p = DATA / name
    if not p.is_file():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def cn_to_en():
    """国服中文名 -> PoB2 英文名（词典）。"""
    out = {}
    for m in (_load("unique_cn_en.json", []) or []):
        if m.get("cn") and m.get("en"):
            out[m["cn"]] = m["en"]
    return out


def resolve_item(name):
    """把玩家给的名字（中文或英文）解析成 uniqueDB 里的 key。"""
    name = (name or "").strip()
    if not name:
        return None
    c2e = cn_to_en()
    if name in c2e:
        return c2e[name]
    return name


def _slot_cn(slot):
    """槽位中文名（只用 PoB2 的槽位名；玩家可用英文或中文）。"""
    return slot


def run_edits(data_dir, ops, main_group=None, timeout=600):
    """在 PoB2 进程里依次应用 ops，返回 base + 每步快照。"""
    dd = Path(data_dir)
    cd = dd / "char_data.json"
    if not cd.is_file():
        return {"ok": False, "error": "找不到 char_data.json（先跑转换）: %s" % cd}
    if main_group is None:
        main_group = 11
        st = _load(dd / "build_structure.json", {})
        try:
            main_group = ((st.get("main_damage_skill") or {}).get("socket_group_id")) or 11
        except Exception:
            pass
    # 物品名解析（CN -> EN）
    _ops = []
    for op in ops:
        o = dict(op)
        if o.get("op") == "equip":
            _nm = resolve_item(o.get("item") or o.get("unique"))
            if not _nm:
                return {"ok": False, "error": "空物品名"}
            o["unique"] = _nm
            o.pop("item", None)
        _ops.append(o)
    with tempfile.TemporaryDirectory() as td:
        ops_file = Path(td) / "ops.json"
        ops_file.write_text(json.dumps({"ops": _ops}, ensure_ascii=False), encoding="utf-8")
        cmd = [PY, str(HERE / "run_lua.py"), str(ROOT / "poe2-engine" / "PoE2Game"),
               str(HERE / "edit_probe.lua"), str(cd), str(main_group),
               str(HERE / "pob2_adapter.lua"), str(ops_file)]
        env = dict(os.environ)
        env.setdefault("CI", "1")
        t0 = time.time()
        r = _proc.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(HERE), timeout=timeout, env=env)
        lines = [l for l in (r.stdout or "").splitlines() if l.strip().startswith("{")]
        if not lines:
            return {"ok": False, "error": "PoB2 无输出: %s" % ((r.stderr or "")[-300:])}
        raw = json.loads(lines[-1])
    return _diff(raw, _ops)


def _diff(raw, ops):
    """把前后快照变成差异（**只做减法，不做推算**）。"""
    base = raw.get("base") or {}
    steps = []
    for i, st in enumerate(raw.get("steps") or []):
        after = st.get("after") or {}
        bp = base.get("panel") or {}
        ap_ = after.get("panel") or {}
        d = {"index": i, "op": ops[i] if i < len(ops) else st.get("op"),
             "ok": st.get("ok"), "message": st.get("message")}
        d["dpsDelta"] = _num(after.get("mainDps")) - _num(base.get("mainDps"))
        d["before"] = {"mainDps": base.get("mainDps"), "panel": bp}
        d["after"] = {"mainDps": after.get("mainDps"), "panel": ap_}
        d["panelDelta"] = {}
        for k in bp:
            if k in ap_ and isinstance(bp[k], (int, float)) and isinstance(ap_[k], (int, float)):
                d["panelDelta"][k] = ap_[k] - bp[k]
        steps.append(d)
    return {"ok": raw.get("ok"), "mainSocketGroup": raw.get("mainSocketGroup"),
            "weaponSet": raw.get("weaponSet"),
            "base": {"mainDps": base.get("mainDps"), "panel": base.get("panel")},
            "steps": steps}


def _num(v):
    try:
        return float(v)
    except Exception:
        return 0.0


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("--equip", action="append", default=[],
                    help="装备 <物品>:<槽位>（可多次；物品名可中文）")
    ap.add_argument("--unequip", action="append", default=[], help="卸下 <槽位>")
    ap.add_argument("--main-group", type=int, default=None)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--list-roles", action="store_true")
    a = ap.parse_args()
    roles = HERE / "data" / "roles"
    if a.list_roles:
        for d in sorted(roles.iterdir()) if roles.is_dir() else []:
            if (d / "char_data.json").is_file():
                print("  %s" % d.name)
        return 0
    dd = Path(a.data_dir).resolve() if a.data_dir else None
    if not dd:
        print("需要 --data-dir")
        return 1
    ops = []
    for spec in a.equip:
        item, _, slot = spec.rpartition(":")
        if not item or not slot:
            print("装备格式应为 <物品>:<槽位>，收到 %s" % spec)
            return 1
        ops.append({"op": "equip", "item": item.strip(), "slot": slot.strip()})
    for slot in a.unequip:
        ops.append({"op": "unequip", "slot": slot.strip()})
    if not ops:
        print("没有要做的编辑（--equip / --unequip）")
        return 1
    res = run_edits(dd, ops, a.main_group)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if res.get("ok") else 1
    if not res.get("ok"):
        print("失败: %s" % res.get("error"))
        return 1
    print("基线: DPS %s" % _fmt(res["base"]["mainDps"]))
    for s in res["steps"]:
        op = s.get("op") or {}
        print("  %d. %s %s -> DPS %s（Δ %s）" % (
            s["index"] + 1, op.get("op"), op.get("item") or op.get("slot") or "",
            _fmt(s["after"]["mainDps"]), _fmt(s["dpsDelta"])))
        for k, v in (s.get("panelDelta") or {}).items():
            if abs(v) > 0.0001:
                print("       %s %s" % (k, _fmt(v)))
    return 0


def _fmt(v):
    try:
        return "%.0f" % float(v)
    except Exception:
        return str(v)


if __name__ == "__main__":
    raise SystemExit(main())
