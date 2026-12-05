#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""药剂去水审计（flasks 维度）：逐瓶卸下药剂，看 DPS/EHP 掉多少。

★ 为什么做这个（对齐上游的 de-watering）：
   上游的 4 个去水维度是 config / customMods / flasks / skills。
   在**国服角色**场景下：
     - config：国服 API 不给 ConfigTab 设置 -> 不适用
     - customMods：玩家没写自定义 mod -> 不适用
     - skills：我们已有（消融贡献度 = 移除技能组）
     - flasks：★ 适用且缺失 -> 本脚本补上

★ 铁律：
   1. **只做实测**：每瓶药剂单独跑一次 PoB2（卸下该瓶），数字全来自 PoB2 的 BuildOutput。
   2. **零污染**：每瓶都是独立进程，都从同一份基线 build 开始（不叠加上一次的结果）。
      （实测：用 uniqueDB 的物品装回去会有数值差 -> 所以不装回，改用独立进程。）
   3. **不做推算**：只报「卸下后 DPS/EHP 变化多少」，不下结论说该不该用。

★ 用法：
    python poe2-kit/measure_flask_water.py --data-dir <角色产物目录>
    python poe2-kit/measure_flask_water.py --data-dir <目录> --json
"""
import argparse
import json
import os
sys_path = os.environ.get("POE2_DATA_DIR")
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable


def flask_slots(char_data):
    """角色身上的药剂 -> PoB2 槽位名。

    ★ 映射依据 PoB2 自己的 ImportTab.lua:1350-1354：
      inventoryId == "Flask" 且是 Charm -> "Charm " .. (x-1)
      否则                            -> "Flask " .. (x+1)
    """
    out = []
    for e in (char_data.get("equipment") or []):
        if str(e.get("inventoryId") or "") != "Flask":
            continue
        x = int(e.get("x") or 0)
        is_charm = "charm" in str(e.get("typeLine") or "").lower()
        slot = ("Charm %d" % (x - 1)) if is_charm else ("Flask %d" % (x + 1))
        out.append({"slot": slot, "name": e.get("name") or "",
                    "typeLine": e.get("typeLine") or "",
                    "kind": "charm" if is_charm else "flask"})
    out.sort(key=lambda d: d["slot"])
    return out


def _run_ops(data_dir, ops):
    """在 PoB2 进程里跑一组编辑 op，返回 {base, steps}。"""
    import _proc  # noqa: E402  (无弹窗子进程)
    dd = Path(data_dir)
    cd = dd / "char_data.json"
    if not cd.is_file():
        return {"ok": False, "error": "找不到 char_data.json: %s" % cd}
    with tempfile.TemporaryDirectory() as td:
        of = Path(td) / "ops.json"
        of.write_text(json.dumps({"ops": ops}, ensure_ascii=False), encoding="utf-8")
        cmd = [PY, str(HERE / "run_lua.py"), str(ROOT / "poe2-engine" / "PoE2Game"),
               str(HERE / "edit_probe.lua"), str(cd), "11",
               str(HERE / "pob2_adapter.lua"), str(of)]
        env = dict(os.environ)
        env.setdefault("CI", "1")
        r = _proc.run(cmd, capture_output=True, text=True, encoding="utf-8",
                      errors="replace", cwd=str(HERE), timeout=600, env=env)
        lines = [l for l in (r.stdout or "").splitlines() if l.strip().startswith("{")]
        if not lines:
            return {"ok": False, "error": "PoB2 无输出: %s" % ((r.stderr or "")[-300:])}
        try:
            return json.loads(lines[-1])
        except Exception as e:
            return {"ok": False, "error": "输出不是合法 JSON: %s" % str(e)[:120]}


def measure(data_dir, main_group=11):
    dd = Path(data_dir)
    cd = dd / "char_data.json"
    if not cd.is_file():
        return {"ok": False, "error": "找不到 char_data.json: %s" % cd}
    char = json.loads(cd.read_text(encoding="utf-8"))
    slots = flask_slots(char)
    if not slots:
        return {"ok": True, "rows": [], "note": "该角色没有药剂（国服 inventoryId=Flask）"}
    base = _run_ops(dd, [])
    if not base.get("ok"):
        return base
    b = base.get("base") or {}
    bpanel = b.get("panel") or {}
    rows = []
    for s in slots:
        # ★ 每瓶独立进程：基线干净，不叠加上一次的结果
        res = _run_ops(dd, [{"op": "unequip", "slot": s["slot"]}])
        if not res.get("ok"):
            rows.append(dict(s, ok=False, error=res.get("error")))
            continue
        st = (res.get("steps") or [{}])[0]
        after = st.get("after") or {}
        ap = after.get("panel") or {}
        row = dict(s)
        row["ok"] = bool(st.get("ok"))
        row["message"] = st.get("message")
        row["dpsDelta"] = _num(after.get("mainDps")) - _num(b.get("mainDps"))
        pd = {}
        for k in set(list(bpanel.keys()) + list(ap.keys())):
            bv, av = bpanel.get(k), ap.get(k)
            if isinstance(bv, (int, float)) and isinstance(av, (int, float)):
                pd[k] = av - bv
            elif isinstance(bv, (int, float)) and av is None:
                # ★ PoB2 不输出某个 stat = 那个 stat 为 0（卸下药剂后 LifeFlaskRecovery 会消失）
                pd[k] = -bv
            elif isinstance(av, (int, float)) and bv is None:
                pd[k] = av
        row["panelDelta"] = pd
        row["baseDps"] = b.get("mainDps")
        row["afterDps"] = after.get("mainDps")
        rows.append(row)
    return {"ok": True, "rows": rows,
            "base": {"mainDps": b.get("mainDps"), "panel": bpanel},
            "note": "逐瓶卸下实测（每瓶独立进程，基线干净）"}


def _num(v):
    try:
        return float(v)
    except Exception:
        return 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("--out", default=None, help="输出 JSON 路径")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    res = measure(dd)
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        if not res.get("ok"):
            print("失败: %s" % res.get("error"))
            return 1
        print("基线 DPS %s" % _fmt(res["base"]["mainDps"]))
        for r in res.get("rows") or []:
            if not r.get("ok"):
                print("  %-9s %-22s 失败: %s" % (r["slot"], r["name"], r.get("error")))
                continue
            print("  %-9s %-22s ΔDPS %s | %s" % (
                r["slot"], r["name"], _fmt(r["dpsDelta"]),
                ", ".join("%s %s" % (k, _fmt(v)) for k, v in (r.get("panelDelta") or {}).items()
                          if abs(v) > 0.0001) or "面板无变化"))
    return 0 if res.get("ok") else 1


def _fmt(v):
    try:
        return "%+.0f" % float(v)
    except Exception:
        return str(v)


if __name__ == "__main__":
    raise SystemExit(main())
