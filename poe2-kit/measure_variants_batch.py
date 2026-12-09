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


# ★ 国服 inventoryId -> PoB2 槽位名（PoB2 ImportTab.lua:1334 的权威表）
_SLOT_ALIAS = {"BodyArmour": "Body Armour", "Weapon": "Weapon 1", "Weapon2": "Weapon 1 Swap",
               "Offhand": "Weapon 2", "Offhand2": "Weapon 2 Swap",
               "Ring": "Ring 1", "Ring2": "Ring 2", "Flask": "Flask 1"}


def _pob2_unique_names():
    """PoB2 的 unique 名单（离线可查）。

    ★ 用来**校验快路径的替换物一定在 PoB2 的 unique 库里**（不在 -> 走原路径，
      因为用 raw 重建会丢 unique 的「变体」状态，数值会偏）。
    """
    try:
        db = _load(HERE / "data" / "pob2_uniques_db.json", {}) or {}
    except Exception:
        db = {}
    return set((u.get("name") or "") for u in (db.get("uniques") or []))


def _unique_candidates():
    """unique 候选池：{完整名: {en, base, cn, raw}}（data/scan/candidates_unique.json）。

    ★ 与 measure_swap 用的是**同一个池子** -> 快路径用的 item 对象和换装实测完全一致。
    """
    try:
        arr = _load(HERE / "data" / "scan" / "candidates_unique.json", []) or []
    except Exception:
        arr = []
    if isinstance(arr, dict):
        arr = arr.get("items") or arr.get("equip") or []
    out = {}
    for c in arr:
        en = (c.get("en") or "")
        base = (c.get("base") or "")
        # ★ 键 = 完整名（"Unique, Base"）—— 变体的 new 就是这个形态
        full = (en + ", " + base) if base else en
        if full and full not in out:
            out[full] = c
    return out


def _jewel_slots(data_dir):
    """珠宝名 -> PoB2 槽位名（"Jewel <nodeId>"）。

    ★ 来源：基线产物的 pob2_output.json 里每个珠宝都带 slot（PoB2 自己的槽位名）。
      变体的 old 是短名（"Ritual Jewel"），PoB2 的 name 是完整名（"Ritual Jewel, Diamond"）
      -> 用「以 old 开头」匹配。
    """
    po = _load(Path(data_dir) / "pob2_output.json", {}) or {}
    out = []
    for j in (po.get("jewels") or []):
        nm = (j.get("name") or "").strip()
        sl = (j.get("slot") or "").strip()
        if nm and sl:
            out.append((nm, sl))
    return out


def _jewel_candidates():
    """珠宝候选池：{完整名: {raw, …}}（data/scan/candidates.json 的 jewels）。"""
    try:
        j = _load(HERE / "data" / "scan" / "candidates.json", {}) or {}
    except Exception:
        j = {}
    out = {}
    for c in (j.get("jewels") or []):
        nm = (c.get("name") or "").strip()
        if nm and nm not in out:
            out[nm] = c
    return out


def build_ops(variants, base_char, idx_map, ms, structure=None):
    """变体 -> 执行指令（快路径 / 慢路径分流）。

    ★ equip       -> **快路径**：PoB2 的 uniqueDB key（en + ", " + base）
                   -> Lua 侧用 PoB2 自己的 unique 对象做 calcFunc override
                   -> 数值与「真实换装 + BuildOutput」**完全一致**（实测 40/40 行 0 差异）
    ★ support     -> **快路径**：改 gemList + ProcessSocketGroup（PoB2 原生，0 ms）+ 算完恢复
    ★ group_remove-> **慢路径**（移除技能组要重建结构），但**只扫主输出组**
                   （消融看的正是「主输出 DPS 掉了多少」，其他组的结果用不上）
    ★ 其它        -> 走原路径（独立进程，数值权威）

    ★ 安全闸门：unique 不在 PoB2 的 unique 库里 -> 不走快路径（raw 重建会丢变体状态）。
    """
    structure = structure or {}
    out = []
    skipped = []
    _uniq = _pob2_unique_names()
    _main_grp = (structure.get("main_damage_skill") or {}).get("socket_group_id")
    for v in variants:
        _k = v.get("kind")
        if _k == "equip":
            _cand = _unique_candidates().get(v.get("new")) or {}
            _en = _cand.get("en") or ""
            _base = _cand.get("base") or ""
            if not _en:
                skipped.append({"id": v.get("id"), "reason": "候选池里没有 %s" % v.get("new")})
                continue
            if _uniq and _en not in _uniq:
                skipped.append({"id": v.get("id"),
                                "reason": "unique 不在 PoB2 库里（%s）-> 走原路径" % _en})
                continue
            out.append({"id": v.get("id"), "variant": v,
                        "ops": [{"op": "equip", "unique": _en, "base": _base,
                                 "slot": _SLOT_ALIAS.get(v.get("slot"), v.get("slot"))}],
                        "fast": True, "groups": [_main_grp], "needs_tree": False})
            continue
        if _k == "support":
            out.append({"id": v.get("id"), "variant": v,
                        "ops": [{"op": "setsupport", "group": v.get("group"),
                                 "index": v.get("index"), "old": v.get("old"),
                                 "new": v.get("new")}],
                        "fast": True, "groups": [v.get("group")], "needs_tree": False})
            continue
        if _k in ("jewel_swap", "jewel_remove"):
            # ★ 珠宝变体 -> 重新导入 char_data（按节点号 x 替换/移除，**不依赖槽位映射**）
            #   然后用 calcFunc 全组扫描（珠宝是全局的 -> 影响所有组；
            #   但 calcFunc 一次只要 8.7 毫秒 -> 80 次 = 0.7 秒/变体）
            try:
                vc = ms.apply_variant(base_char, v, idx_map)
            except Exception as e:
                skipped.append({"id": v.get("id"), "reason": str(e)[:100]})
                continue
            out.append({"id": v.get("id"), "variant": v, "char_data": vc,
                        "fast": False, "groups": None, "needs_tree": True})
            continue

        if _k in ("support_swap", "passive_toggle"):
            # ★ 形态级变体（★ 辅助组合替换 / 天赋节点增删）：★ **重新导入 char_data** 的原路径
            #   （★ 辅助增删与天赋增删都不是 PoB2 单个 op 能表达的；★ PoB2 接受与否由 ok 判定）
            try:
                vc = ms.apply_variant(base_char, v, idx_map)
            except Exception as e:
                skipped.append({"id": v.get("id"), "reason": str(e)[:100]})
                continue
            out.append({"id": v.get("id"), "variant": v, "char_data": vc,
                        "fast": False, "groups": None,
                        # ★ 天赋增删改树 -> ★ 要重导天赋（★ 辅助增删不改树）
                        "needs_tree": (_k == "passive_toggle")})
            continue
        if _k == "combined":
            # ★ 组合变更（★ 多项改动同时生效）：★ 重新导入 char_data 的原路径
            try:
                vc = ms.apply_variant(base_char, v, idx_map)
            except Exception as e:
                skipped.append({"id": v.get("id"), "reason": str(e)[:100]})
                continue
            _ch = v.get("changes") or []
            _needs_tree = any((c.get("kind") == "passive_toggle") for c in _ch)
            out.append({"id": v.get("id"), "variant": v, "char_data": vc,
                        "fast": False, "groups": None,
                        # ★ 组合里若有天赋增删 -> ★ 要重导天赋
                        "needs_tree": _needs_tree})
            continue
        if _k == "group_remove":
            # ★ 消融：整组移除。**自己构造** char_data（删掉对应技能组），
            #   不依赖 idx_map（那个要桥来解析组号，批量里没有）
            _si = None
            for _k2, _g2 in (structure.get("skill_groups") or []).items() if isinstance(structure.get("skill_groups"), dict) else []:
                if str(_k2) == str(v.get("group")):
                    _si = _g2.get("active_skill")
                    break
            if _si is None:
                for _g2 in (structure.get("skill_groups") or []):
                    if str(_g2.get("id")) == str(v.get("group")):
                        _si = _g2.get("active_skill")
                        break
            if _si is None:
                skipped.append({"id": v.get("id"), "reason": "结构层找不到组 %s" % v.get("group")})
                continue
            _vc = json.loads(json.dumps(base_char))
            _before = len(_vc.get("skills") or [])
            _vc["skills"] = [s for s in (_vc.get("skills") or [])
                             if str(s.get("typeLine") or "") != str(_si)]
            if len(_vc["skills"]) == _before:
                skipped.append({"id": v.get("id"), "reason": "char_data 里找不到技能组 %s" % _si})
                continue
            out.append({"id": v.get("id"), "variant": v, "char_data": _vc,
                        # ★ groups=None（不限定组）：**移除技能组会让后面的组号前移**
                        #   -> 按原组号限定会扫错组。全组扫描用 calcFunc 也很快（0.7 秒/变体）。
                        "fast": False, "groups": None, "needs_tree": False})
    return out, skipped


def run_batch_daemon(data_dir, variants, only_skill=None, timeout=600):
    """用**常驻 PoB2 服务**跑 equip / support 类变体。

    ★ 服务常驻 -> 每个变体只做「虚拟替换 + 局部重算」（41 毫秒 vs 450 毫秒，快 11 倍）。
    ★ **只处理 equip / support**（虚拟替换类）：数值与一次性批量路径**逐行一致**（已验证）。
    ★ jewel / 消融（要改 char_data 结构）**不走这里**：reload 路径数值不可信
    #   （实测消融差 94%、珠宝差 16%~94%）-> 交给一次性批量路径。
    """
    import os as _os
    if _os.environ.get("POE2_NO_DAEMON"):
        return None
    _daemon_vars = [v for v in variants if v.get("ops")]
    if not _daemon_vars:
        return None
    try:
        from pob2_daemon import PoB2Server
        srv = PoB2Server(data_dir)
        srv.start()
    except Exception as e:
        print("[daemon] 服务起不来，回退一次性批量: %s" % str(e)[:120], flush=True)
        return None
    try:
        base_rows = srv.scan(None, groups=None, timeout=timeout)
        out_variants = []
        for v in _daemon_vars:
            _op = (v.get("ops") or [])[0]
            try:
                _rows = srv.scan(_op, groups=v.get("groups"), timeout=timeout)
                out_variants.append({"id": v.get("id"), "ok": True, "rows": _rows,
                                    "kind": (v.get("variant") or {}).get("kind")})
            except Exception as e:
                out_variants.append({"id": v.get("id"), "ok": False,
                                    "message": str(e)[:120], "rows": []})
        return {"base": {"rows": base_rows}, "variants": out_variants}
    finally:
        srv.stop()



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
            _cd = v.get("char_data")
            if _cd is not None:
                _cf.write_text(json.dumps(_cd, ensure_ascii=False), encoding="utf-8")
            _spec.append({"id": v["id"], "ops": v.get("ops") or [],
                          "variant": {"kind": (v.get("variant") or {}).get("kind")},
                          "char": str(_cf) if v.get("char_data") is not None else ""})
        of = tdir / "ops.json"
        # ★ ws1/ws2 的主技能组（面板导出用；口径与基线 pob2_output 一致）
        _ws1g, _ws2g = 1, 11
        try:
            _po = _load(dd / "pob2_output.json", {}) or {}
            _ws1g = ((_po.get("panels") or {}).get("ws1") or {}).get("mainSocketGroup") or 1
            _ws2g = ((_po.get("panels") or {}).get("ws2") or {}).get("mainSocketGroup") or 11
        except Exception:
            pass
        of.write_text(json.dumps({"variants": _spec, "filter": filt,
                                  "ws1_group": _ws1g, "ws2_group": _ws2g}, ensure_ascii=False),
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
            out = json.loads(lines[-1])
        except Exception as e:
            return {"ok": False, "error": "输出不是合法 JSON: %s" % str(e)[:120]}
    # ★ 把各变体的 char_data 带回结果（write_products 要写 char_data.json -> 归属核对）
    #   快路径变体（equip/support）只改了一件东西 -> 仍属于**同一个角色** -> 用基线 char_data
    try:
        _base_char = json.loads(cd.read_text(encoding="utf-8"))
    except Exception:
        _base_char = {}
    _cdmap = {}
    for v in variants:
        _cdmap[v["id"]] = v.get("char_data") or _base_char
    for vr in (out.get("variants") or []):
        if vr.get("id") in _cdmap:
            vr["char_data"] = _cdmap[vr["id"]]
    return out

def _rows_to_list(rows):
    """按 (组, 武器组) 去重取最大 —— 与 scan_all_dps.py 同口径。"""
    best = {}
    for d in (rows or []):
        k = (d.get("gi"), d.get("ws"))
        v = d.get("dps") or 0
        if k not in best or v > best[k][0]:
            best[k] = (v, d.get("gi"), d.get("ws"), d.get("hit"), d.get("spd"),
                        d.get("crit"), d.get("skill"), d.get("ehp"),
                        d.get("armour"), d.get("es"))
    out = [{"skill": v[6], "dps": v[0], "group": v[1], "weaponSet": v[2],
            "avgHit": v[3], "speed": v[4], "crit": v[5],
            "ehp": v[7], "armour": v[8], "es": v[9]}
           for v in sorted(best.values(), key=lambda x: -x[0])]
    return out


def write_products(scan_dir, res, trust_ids):
    """把批量算出的变体产物写进扫描目录（每个变体一个目录 + all_skill_dps.json）。

    ★ trust_ids 里的变体才会落盘（自检没通过的走原路径重算）。
    """
    scdir = Path(scan_dir)
    scdir.mkdir(parents=True, exist_ok=True)
    base_rows = _rows_to_list((res.get("base") or {}).get("rows"))
    _bg = sorted(set(r.get("group") for r in base_rows if r.get("group") is not None))
    (scdir / "all_skill_dps.json").write_text(
        json.dumps({"rows": base_rows, "mode": "full",
                    "scannedGroups": _bg, "totalGroups": _bg},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    n = 0
    for vr in (res.get("variants") or []):
        vid = vr.get("id")
        if not vid or not vr.get("ok") or vid not in trust_ids:
            continue
        vd = scdir / vid
        vd.mkdir(parents=True, exist_ok=True)
        # ★ 写变体的 char_data.json（归属核对用：换角色后旧产物仍在 scan/ 里）
        _cd = vr.get("char_data")
        if _cd:
            (vd / "char_data.json").write_text(json.dumps(_cd, ensure_ascii=False),
                                              encoding="utf-8")
        # ★ 写 pob2_output.json（面板类目标要用；格式与 run_build.py 一致）
        _pan = vr.get("panels") or {}
        if _pan.get("ws1") and _pan.get("ws2"):
            _ws1 = _pan["ws1"]
            _ws2 = _pan["ws2"]
            _po = dict(_ws1)
            _po["panels"] = {"ws1": {"weaponSet": _ws1.get("weaponSet"),
                                    "mainSocketGroup": _ws1.get("mainSocketGroup"),
                                    "groupName": _ws1.get("groupName"),
                                    "main": _ws1.get("main"), "player": _ws1.get("player")},
                           "ws2": {"weaponSet": _ws2.get("weaponSet"),
                                    "mainSocketGroup": _ws2.get("mainSocketGroup"),
                                    "groupName": _ws2.get("groupName"),
                                    "main": _ws2.get("main"), "player": _ws2.get("player")}}
            (vd / "pob2_output.json").write_text(json.dumps(_po, ensure_ascii=False, indent=1),
                                                encoding="utf-8")
        rows = _rows_to_list(vr.get("rows"))
        _vg = sorted(set(r.get("group") for r in rows if r.get("group") is not None))
        (vd / "all_skill_dps.json").write_text(
            json.dumps({"rows": rows, "mode": "limited",
                        "scannedGroups": _vg, "totalGroups": None},
                       ensure_ascii=False, indent=1), encoding="utf-8")
        n += 1
    return n


def self_check(res):
    """★ 批量路径自检：★ 变体数值与基线相同 -> ★ 编辑未生效 -> ★ 该变体回退原路径。
    ★ 返回 (trust, distrust)；★ trust 的变体产物可直接采信，★ distrust 的走慢路径重算。
    """
    base_rows = _rows_to_list((res.get("base") or {}).get("rows"))
    base_by_skill = {}
    for r in base_rows:
        base_by_skill.setdefault(r.get("skill"), []).append(r.get("dps") or 0)
    trust = []
    distrust = []
    for vr in (res.get("variants") or []):
        vid = vr.get("id")
        if not vid or not vr.get("ok"):
            continue
        rows = _rows_to_list(vr.get("rows"))
        # ★ 消融（移除技能组）的语义就是「掉了多少」-> **没变化也是有效结论**，
        #   所以它**不参与自检**（自检是给「编辑应该改变数值」的变体用的）。
        if vr.get("kind") == "group_remove":
            trust.append(vid)
            continue
        changed = False
        for r in rows:
            _bs = base_by_skill.get(r.get("skill")) or []
            if not _bs:
                continue
            if any(abs((r.get("dps") or 0) - _b) > 1e-9 for _b in _bs):
                changed = True
                break
        if changed:
            trust.append(vid)
        else:
            distrust.append(vid)
    return trust, distrust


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
    # ★ include_ablation=True：把「消融」变体（移除技能组）也纳入批量
    #   —— 消融看的正是「主输出组掉了多少」-> 只扫那一组就够（见 groups）
    variants = ms.build_variants(structure, char=char, include_ablation=True)
    cands = _load(HERE / "data" / "scan" / "candidates.json", {}) or {}
    jwmap = jewel_slot_map(dd)
    # ★ 变体构造与 idx_map（辅助宝石替换要用组号映射）—— 与原路径同一套
    import marginal_scan as ms  # noqa: E402
    base_char = _load(dd / "char_data.json", {}) or {}
    base_char["_data_dir"] = str(dd)
    # support 变体不走批量（语义忠实优先），所以不需要 idx_map
    idx_map = {}
    ops, skipped = build_ops(variants, base_char, idx_map, ms, structure)
    print("变体 %d 个（可批量 %d 个，跳过 %d 个）" % (len(variants), len(ops), len(skipped)), flush=True)
    for _sk in skipped[:6]:
        print("  跳过 %s：%s" % (_sk.get("id"), _sk.get("reason")), flush=True)
    # ★ 常驻服务优先（快 7~11 倍）-> 失败自动回退一次性批量
    # ★ 两条路径分工（不重复跑）：
    #   1) 常驻服务跑 equip/support（虚拟替换，41 毫秒/变体）
    #   2) 一次性批量只跑**剩下的**（珠宝/消融，要改 char_data 结构）
    _dres = run_batch_daemon(dd, ops, a.only_skill)
    _done = set(v["id"] for v in ((_dres or {}).get("variants") or []) if v.get("ok"))
    _rest = [v for v in ops if v["id"] not in _done]
    res = run_batch(dd, _rest, a.only_skill, a.main_group) if _rest else {
        "base": (_dres or {}).get("base") or {"rows": []}, "variants": []}
    if _dres:
        res.setdefault("variants", []).extend(
            [v for v in (_dres.get("variants") or []) if v.get("ok")])
    if res.get("error"):
        print("失败: %s" % res.get("error"))
        return 1
    scdir.mkdir(parents=True, exist_ok=True)
    base_rows = _rows_to_list((res.get("base") or {}).get("rows"))
    _bg = sorted(set(r.get("group") for r in base_rows if r.get("group") is not None))
    (scdir / "all_skill_dps.json").write_text(
        json.dumps({"rows": base_rows, "mode": "full",
                    "scannedGroups": _bg, "totalGroups": _bg},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    # ★★ 自检：批量路径是**优化**，不是权威。
    #   某个变体算出来的数值与基线完全一样 -> 说明编辑没生效（槽位/物品不匹配）
    #   -> 这个变体回退到原路径（宁可慢，也不能给错数）。
    # ★★ 自检必须比较**同名技能**的行：
    #   变体只影响它作用的技能（如 support 只影响主输出组），
    #   而 rows 是按 DPS 排序的 —— 比「第一行」会误判成「没生效」。
    trust, distrust = self_check(res)
    if distrust:
        print("自检：%d 个变体数值与基线相同（编辑未生效）-> 回退原路径" % len(distrust), flush=True)
    # ★ 统一用 write_products 落盘（它会写 all_skill_dps.json + char_data.json + pob2_output.json）
    n = write_products(scdir, res, set(trust))
    print("已写 %d 个变体产物 -> %s" % (n, scdir), flush=True)
    if distrust:
        print("需回退原路径的变体: %s" % ", ".join(distrust[:10]), flush=True)
    if a.json:
        print(json.dumps({"ok": True, "variants": len(ops), "written": n,
                          "skipped": skipped}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())