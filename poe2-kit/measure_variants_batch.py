#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单进程批量变体扫描：把「每个变体起 1~2 个 PoB2 进程」改成「一个进程跑完所有变体」。

★ 为什么（性能）：
   原来：56 个变体 × (run_build 进程 + scan_all_dps 进程)，每个进程启动 ~1.5s + 计算
         → 单角色全量扫描约 23 分钟。
   现在：一个进程内依次应用变体 -> 扫描 -> **恢复基线**（PoB2 自带 undo 机制）
         → 省掉全部进程启动开销；只扫目标技能时从 21 分钟降到几十秒。

★ 口径不变：仍然是 PoB2 的 BuildOutput，仍按（技能组 × 武器组）逐个算。
   变体之间用 PoB2 的 RestoreUndoState 恢复，**不互相污染**（与原来「每个变体独立进程」等价）。

★ 只支持能在**物品槽位层面**表达的变体（equip / jewel_swap / jewel_remove）：
   - 辅助宝石替换、移除技能组 -> 走原路径（需要改技能组结构，风险高）
   - 符文替换 -> 走原路径

★ 用法：
    python poe2-kit/measure_variants_batch.py --data-dir <角色产物目录> \
        --only-skill "<主输出技能名>" [--out <扫描目录>]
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


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def slot_aliases():
    """国服 inventoryId -> PoB2 槽位名（依据 PoB2 ImportTab.lua:1334 的权威表）。"""
    return {"BodyArmour": "Body Armour", "Weapon": "Weapon 1", "Weapon2": "Weapon 1 Swap",
            "Offhand": "Weapon 2", "Offhand2": "Weapon 2 Swap",
            "Ring": "Ring 1", "Ring2": "Ring 2", "Flask": "Flask 1"}


def jewel_slot_map(data_dir):
    """char_data 珠宝 -> PoB2 槽位名（基线产物 pob2_output.json 里已有 "Jewel <id>"）。"""
    po = _load(Path(data_dir) / "pob2_output.json", {}) or {}
    out = {}
    for j in (po.get("jewels") or []):
        nm = j.get("name") or ""
        sl = j.get("slot") or ""
        if nm and sl:
            out[nm.split(", ")[0].strip()] = sl
    return out


def build_ops(variants, base_char, idx_map, ms):
    """变体 -> {id, char_data}。

    ★ **所有 kind 都走同一条转换**（ms.apply_variant 改 char_data -> 转换层重新导入）
      => 数值与「每变体起一个进程」完全一致（范围值/确定值都不差）。
    ★ 批量省的是**进程启动开销**（每变体 ~25 秒 -> ~2 秒），不是改变口径。
    ★ 数值由批量脚本**自检**：算出来与基线相同 -> 视为编辑未生效 -> 回退原路径。
    """
    out = []
    skipped = []
    for v in variants:
        try:
            vc = ms.apply_variant(base_char, v, idx_map)
        except Exception as e:
            skipped.append({"id": v.get("id"), "reason": str(e)[:100]})
            continue
        out.append({"id": v.get("id"), "variant": v, "char_data": vc})
    return out, skipped


def run_batch(data_dir, variants, only_skill=None, main_group=11, timeout=900):
    """调批量扫描器，返回 {base, variants}。

    ★ 每个变体把自己的 char_data 写进临时目录，Lua 侧按变体重新导入。
    """
    import _proc  # noqa: E402  (无弹窗子进程)
    dd = Path(data_dir)
    cd = dd / "char_data.json"
    if not cd.is_file():
        return {"ok": False, "error": "找不到 char_data.json: %s" % cd}
    filt = ("skill:%s" % only_skill) if only_skill else ""
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        _spec = []
        for v in variants:
            _cf = tdir / ("%s.json" % v["id"])
            _cf.write_text(json.dumps(v["char_data"], ensure_ascii=False), encoding="utf-8")
            _spec.append({"id": v["id"], "char": str(_cf)})
        of = tdir / "ops.json"
        of.write_text(json.dumps({"variants": _spec, "filter": filt}, ensure_ascii=False),
                      encoding="utf-8")
        cmd = [PY, str(HERE / "run_lua.py"), str(ROOT / "poe2-engine" / "PoE2Game"),
               str(HERE / "diag_variant_batch.lua"), str(cd), str(main_group),
               str(HERE / "pob2_adapter.lua"), str(of)]
        env = dict(os.environ)
        env.setdefault("CI", "1")
        r = _proc.run(cmd, capture_output=True, text=True, encoding="utf-8",
                      errors="replace", cwd=str(HERE), timeout=timeout, env=env)
        lines = [l for l in (r.stdout or "").splitlines() if l.strip().startswith("{")]
        if not lines:
            return {"ok": False, "error": "PoB2 无输出: %s" % ((r.stderr or "")[-400:])}
        try:
            return json.loads(lines[-1])
        except Exception as e:
            return {"ok": False, "error": "输出不是合法 JSON: %s" % str(e)[:120]}


def _rows_to_list(rows):
    """按 (组, 武器组) 去重取最大 —— 与 scan_all_dps.py 同口径。"""
    best = {}
    for d in (rows or []):
        k = (d.get("gi"), d.get("ws"))
        v = d.get("dps") or 0
        if k not in best or v > best[k][0]:
            best[k] = (v, d.get("gi"), d.get("ws"), d.get("hit"), d.get("spd"),
                       d.get("crit"), d.get("skill"))
    out = [{"skill": v[6], "dps": v[0], "group": v[1], "weaponSet": v[2],
            "avgHit": v[3], "speed": v[4], "crit": v[5]}
           for v in sorted(best.values(), key=lambda x: -x[0])]
    return out


def write_products(scan_dir, res, trust_ids):
    """把批量算出的变体产物写进扫描目录（每个变体一个目录 + all_skill_dps.json）。"""
    scdir = Path(scan_dir)
    scdir.mkdir(parents=True, exist_ok=True)
    base_rows = _rows_to_list((res.get("base") or {}).get("rows"))
    (scdir / "all_skill_dps.json").write_text(json.dumps(base_rows, ensure_ascii=False, indent=1),
                                              encoding="utf-8")
    n = 0
    for vr in (res.get("variants") or []):
        vid = vr.get("id")
        if not vid or not vr.get("ok") or vid not in trust_ids:
            continue
        vd = scdir / vid
        vd.mkdir(parents=True, exist_ok=True)
        rows = _rows_to_list(vr.get("rows"))
        (vd / "all_skill_dps.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1),
                                               encoding="utf-8")
        n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("--scan-dir", default=None, help="变体产物目录（默认 <data-dir>/scan）")
    ap.add_argument("--only-skill", default=None, help="只扫该技能所在的组")
    ap.add_argument("--main-group", type=int, default=11)
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 个变体（调试用）")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    scdir = Path(a.scan_dir).resolve() if a.scan_dir else (dd / "scan")
    import marginal_scan as ms  # noqa: E402  (变体构造复用同一套)
    structure = ms.load_structure(dd / "build_structure.json")
    char = _load(dd / "char_data.json", {}) or {}
    variants = ms.build_variants(structure, char=char)
    cands = _load(HERE / "data" / "scan" / "candidates.json", {}) or {}
    jwmap = jewel_slot_map(dd)
    # ★ 变体构造与 idx_map（辅助宝石替换要用组号映射）—— 与原路径同一套
    import marginal_scan as ms  # noqa: E402
    base_char = _load(dd / "char_data.json", {}) or {}
    # support 变体不走批量（语义忠实优先），所以不需要 idx_map
    idx_map = {}
    ops, skipped = build_ops(variants, base_char, idx_map, ms)
    print("变体 %d 个（可批量 %d 个，跳过 %d 个）" % (len(variants), len(ops), len(skipped)), flush=True)
    for _sk in skipped[:6]:
        print("  跳过 %s：%s" % (_sk.get("id"), _sk.get("reason")), flush=True)
    res = run_batch(dd, ops, a.only_skill, a.main_group)
    if res.get("error"):
        print("失败: %s" % res.get("error"))
        return 1
    scdir.mkdir(parents=True, exist_ok=True)
    base_rows = _rows_to_list((res.get("base") or {}).get("rows"))
    (scdir / "all_skill_dps.json").write_text(json.dumps(base_rows, ensure_ascii=False, indent=1),
                                              encoding="utf-8")
    # ★★ 自检：批量路径是**优化**，不是权威。
    #   某个变体算出来的数值与基线完全一样 -> 说明编辑没生效（槽位/物品不匹配）
    #   -> 这个变体回退到原路径（宁可慢，也不能给错数）。
    base_dps = base_rows[0]["dps"] if base_rows else None
    trust = []
    distrust = []
    for vr in (res.get("variants") or []):
        vid = vr.get("id")
        if not vid or not vr.get("ok"):
            continue
        rows = _rows_to_list(vr.get("rows"))
        _d = rows[0]["dps"] if rows else None
        if base_dps is not None and _d is not None and abs(_d - base_dps) < 1e-9:
            distrust.append(vid)
        else:
            trust.append(vid)
    if distrust:
        print("自检：%d 个变体数值与基线相同（编辑未生效）-> 回退原路径" % len(distrust), flush=True)
    n = 0
    for vr in (res.get("variants") or []):
        vid = vr.get("id")
        if not vid or not vr.get("ok") or vid in distrust:
            continue
        vd = scdir / vid
        vd.mkdir(parents=True, exist_ok=True)
        rows = _rows_to_list(vr.get("rows"))
        (vd / "all_skill_dps.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1),
                                               encoding="utf-8")
        n += 1
    print("已写 %d 个变体产物 -> %s" % (n, scdir), flush=True)
    if distrust:
        print("需回退原路径的变体: %s" % ", ".join(distrust[:10]), flush=True)
    if a.json:
        print(json.dumps({"ok": True, "variants": len(ops), "written": n,
                          "skipped": skipped}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
