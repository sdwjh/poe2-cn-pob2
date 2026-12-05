#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""收益测量器：候选（装备/珠宝）换上后到底值多少 —— 同一进程内测量，毫秒级。

★ 原理（全部用 PoB2 原生机制，见 measure_value.lua 头注）：
    calcs.getMiscCalculator(build) -> calcFunc(override), calcBase
    override.repSlotName / repItem -> 换槽位重算（PoB2 自己的 ItemDB 同款）
    data.powerStatList.GetFromOutput -> 读 87 个官方指标
    ItemsTab:IsItemValidForSlot -> 槽位合法性（不猜）

用法：
    python poe2-kit/measure_value.py --data-dir <角色产物目录> [--top 20]
"""
import json
import _proc  # noqa: E402  (无弹窗子进程)
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable
DATA = Path(os.environ.get("POE2_DATA_DIR") or (HERE / "data")).resolve()

# 候选池在共享 data/scan/ 下（源码资产，不属于某个角色）
CAND_DIR = Path(os.environ.get("POE2_CAND_DIR") or (HERE / "data" / "scan")).resolve()

# 测哪些槽位：普通装备槽 + 珠宝槽（PoB2 的槽名规则）
EQUIP_SLOTS = ["Weapon 1", "Weapon 2", "Body Armour", "Gloves", "Boots",
               "Helmet", "Amulet", "Belt", "Ring 1", "Ring 2", "Ring 3"]
CHARM_SLOTS = ["Charm 1", "Charm 2", "Charm 3"]
FLASK_SLOTS = ["Flask 1", "Flask 2"]


def _slots_from_output(out_json):
    """从 PoB2 产物里取槽位清单（真实槽位名，避免写死）。"""
    slots = []
    seen = set()
    for s in out_json.get("slots") or []:
        n = s.get("name")
        if n and n not in seen:
            seen.add(n)
            slots.append(n)
    return slots


def _jewel_raw(c):
    """按 PoB2 的原生物品文本格式构造珠宝（候选池里的珠宝没有 raw）。

    格式（取自我们自己导出的 .build 里的真实物品）：
        Rarity: UNIQUE / <名称> / <基底> / Radius: Small / Implicits: 0 / <词缀行...>
    """
    name = str(c.get("name") or "")
    base = str(c.get("baseName") or "")
    # ★ PoB 的物品名约定是 "名称, 基底"（如 "Grand Spectrum, Emerald"）
    #   -> 造 raw 时第二行给名称、第三行给基底，必须拆开。
    if "," in name:
        _n, _b = [x.strip() for x in name.split(",", 1)]
        name = _n
        if not base:
            base = _b
    lines = ["Rarity: UNIQUE", name, base, "Radius: Small", "Implicits: 0"]
    for _l in (c.get("explicitLines") or []):
        lines.append(str(_l))
    return "\n".join(lines)



def build_plan(cands, slots):
    plan = {"cands": [], "slots": slots}
    for c in cands:
        plan["cands"].append({"id": c["id"], "raw": c.get("raw"),
                              "kind": c.get("kind"), "rarity": c.get("rarity", "UNIQUE")})
    return plan


def measure(data_dir, cands, slots, main_group=None):
    """跑一次测量（一个进程内测完所有候选）。"""
    cd = Path(data_dir) / "char_data.json"
    if not cd.is_file():
        return {"ok": False, "reason": "找不到 char_data.json: %s" % cd}
    struct = Path(data_dir) / "build_structure.json"
    if main_group is None and struct.is_file():
        try:
            _s = json.loads(struct.read_text(encoding="utf-8"))
            main_group = ((_s.get("main_damage_skill") or {}).get("socket_group_id")) or 11
        except Exception:
            main_group = None
    plan_path = Path(os.environ.get("TEMP", ".")) / ("measure_plan_%d.json" % os.getpid())
    plan_path.write_text(json.dumps(build_plan(cands, slots), ensure_ascii=False), encoding="utf-8")
    cmd = [PY, str(HERE / "run_lua.py"), str(ROOT / "poe2-engine" / "PoE2Game"),
           str(HERE / "measure_value.lua"), str(cd.resolve()),
           str(main_group or 11), str(HERE / "pob2_adapter.lua"), str(plan_path)]
    pr = _proc.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = [l for l in (pr.stdout or "").splitlines() if l.strip().startswith("{")]
    if not lines:
        return {"ok": False, "reason": "PoB2 无输出: %s" % (pr.stderr or "")[-300:]}
    try:
        res = json.loads(lines[-1])
    except Exception as e:
        return {"ok": False, "reason": "解析失败: %s" % e}
    res["ok"] = bool(res.get("ok")) and not res.get("errors")
    return res


def rank(results, key="TotalDPSDelta"):
    """按指定指标排序（默认 DPS 增量）。"""
    rs = [r for r in results if r.get(key) is not None]
    rs.sort(key=lambda r: r.get(key) or 0, reverse=True)
    return rs


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("--candidates", default=None, help="候选池 JSON（默认 data/scan/candidates.json）")
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else DATA
    cp = Path(a.candidates) if a.candidates else (CAND_DIR / "candidates.json")
    if not cp.is_file():
        print("找不到候选池: %s" % cp); return 1
    cj = json.loads(cp.read_text(encoding="utf-8"))
    cands = []
    for e in (cj.get("equip") or []):
        cands.append({"id": "equip:" + str(e.get("name")), "raw": e.get("raw"),
                     "kind": "equip", "rarity": "UNIQUE"})
    for e in (cj.get("jewels") or []):
        cands.append({"id": "jewel:" + str(e.get("name")), "raw": e.get("raw") or _jewel_raw(e),
                      "kind": "jewel", "rarity": "RARE" if e.get("rare") else "UNIQUE"})
    if not cands:
        print("候选池为空"); return 1
    # 槽位：普通装备槽 + 护符 + 药水 + 珠宝（珠宝槽名 = Jewel <节点ID>，从 PoB2 产物取）
    out_json = dd / "pob2_output.json"
    jewel_slots = []
    if out_json.is_file():
        try:
            _po = json.loads(out_json.read_text(encoding="utf-8"))
            # 珠宝槽位名在 jewelFacts[].slot 里（形如 "Jewel 61834"）
            for _jf in _po.get("jewelFacts") or []:
                _n = _jf.get("slot") or ""
                if _n.startswith("Jewel ") and _n not in jewel_slots:
                    jewel_slots.append(_n)
        except Exception:
            pass
    # 护符/药水槽（护符数由角色决定，PoB2 的槽名是 Charm 1..3 / Flask 1..2）
    slots = EQUIP_SLOTS + CHARM_SLOTS + FLASK_SLOTS + jewel_slots
    r = measure(dd, cands, slots)
    if not r.get("ok"):
        print("测量失败: %s" % r.get("reason")); return 1
    base = r.get("base") or {}
    print("=" * 78)
    print("收益测量（PoB2 原生重算，同进程）  候选 %d 个 · 测量 %d 次 · 耗时 %s ms"
          % (len(cands), r.get("measured", 0), r.get("elapsedMs")))
    print("  基线: DPS %s | EHP %s | 生命 %s | 护盾 %s" % (
        base.get("TotalDPS"), base.get("TotalEHP"), base.get("Life"), base.get("EnergyShield")))
    print("-" * 78)
    print("%-44s %-26s %12s %12s" % ("候选", "槽位", "ΔDPS", "ΔEHP"))
    for r2 in rank(r.get("results") or [])[:a.top]:
        print("%-44s %-26s %12.1f %12.1f" % (
            str(r2.get("id"))[:44], str(r2.get("slot"))[:26],
            r2.get("TotalDPSDelta") or 0, r2.get("TotalEHPDelta") or 0))
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    if a.out:
        Path(a.out).write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())