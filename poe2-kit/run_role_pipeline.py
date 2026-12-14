#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""角色全链编排：一个角色从原始数据跑到判据报告。

解决的问题：接一个角色要手动跑好几步，marginal_scan（变体实测）不在任何编排里，
谁接角色谁就得记得跑，结果 char2 / char3 就是半成品（缺 scan/records_full.jsonl）。

步骤（按依赖顺序）：
  1 convert       转换原始数据 -> char_data.json
                  离线用 samples/<目录名>（wegame_to_char_data.py）；
                  联网用 pipeline_formal.py <share_code>（必须显式给 --share）。
  2 build         run_build.py -> pob2_output.json（PoB2 计算，两进程分算 ws1/ws2）
  3 scan_dps      scan_all_dps.py -> all_skill_dps.json（全组 DPS）
  4 candidates    build_role_candidates.py -> scan/candidates.json（按当前角色的基底生成）
  5 scan_variants marginal_scan.py --ids '*' --batch --tag full -> scan/ + records_full.jsonl
  5 structure     build_structure.py -> build_structure.json
  6 gates         verify_all.py -> verify_all.json（九道闸门）
  7 facts         make_fact_card / poe2_advice / measure_flask_water -> fact_card / advice / flask_water
  8 report        run_e2e.py -> bd_report.md
  9 criteria      check_layer1/2/3/4 + check_market + check_crosslayer -> criteria_report.md

角色隔离：所有子进程都带 POE2_DATA_DIR=<角色目录>，模块按运行期解析取目录
（marginal_scan._resolve_data_dir / agent_api._resolve_data_dir 同一套），
本脚本自己也走 marginal_scan.set_data_dir_override，不硬编码路径。

scan 产物保护：变体扫描会覆盖角色目录里的 scan/，跑之前用 regress._backup_scan_artifacts
备份，跑完用 regress._restore_scan_artifacts 补回缺失项（新一轮跑出来的优先，不覆盖）。

用法:
  python poe2-kit/run_role_pipeline.py --role poe2-cn-wegame --samples poe2-cn-wegame
  python poe2-kit/run_role_pipeline.py --role poe2-cn-wegame --samples poe2-cn-wegame --skip-scan
  python poe2-kit/run_role_pipeline.py --role poe2-cn-wegame --dry-run
  python poe2-kit/run_role_pipeline.py --help
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PY = sys.executable

# 判据脚本（全跑，报告给完整画面）
CRITERIA_SCRIPTS = ("check_layer1.py", "check_layer2.py", "check_layer3.py",
                    "check_layer4.py", "check_market.py", "check_crosslayer.py")


def build_parser():
    p = argparse.ArgumentParser(
        prog="run_role_pipeline.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--role", help="角色目录名（相对 poe2-kit/data/roles/）")
    p.add_argument("--samples", default=None,
                   help="samples/ 下的原始样本目录名（离线转换，不联网）")
    p.add_argument("--share", default=None,
                   help="国服 share_code（走 pipeline_formal.py 联网抓取，必须显式给出）")
    p.add_argument("--skip-convert", action="store_true",
                   help="跳过转换（用角色目录里已有的 char_data.json）")
    p.add_argument("--skip-scan", action="store_true",
                   help="跳过变体扫描（最慢的一步，20-40 分钟）")
    p.add_argument("--skip-facts", action="store_true", help="跳过事实层三件套")
    p.add_argument("--allow-partial", action="store_true",
                   help="允许扫描步骤部分完成（有些变体构造不出来，例如本地化技能名解析不到，扫描会提前退出但已测出的记录仍在）。默认关：失败即停")
    p.add_argument("--reuse-scan", action="store_true",
                   help="复用变体目录里已有的实测产物（不重测），幂等重跑快很多")
    p.add_argument("--shard-size", type=int, default=20,
                   help="scan_slow 每片的变体数（默认 20，单变体慢路径约 24 秒，一片约 8 分钟）")
    p.add_argument("--only-batch", action="store_true", help="只跑 scan_batch 这一步")
    p.add_argument("--only-slow", action="store_true", help="只跑 scan_slow 分片这一步")
    p.add_argument("--dry-run", action="store_true", help="只打印步骤，不执行")
    p.add_argument("--json", action="store_true", help="输出 JSON 摘要")
    return p


def role_dir(name):
    """角色产物目录（默认 poe2-kit/data/roles/<name>）。"""
    return (HERE / "data" / "roles" / name).resolve()


def variant_ids(dd, structure_path, char_path):
    """变体清单 -> (全部, 可 --ids 的, 只能批量的)。

    marginal_scan 的 --ids 只能引用 by_id 里的变体，
    而 by_id = build_variants(structure)（不带 char、不带消融）。
    物品替换变体（eq_*/jrm_*/jsw_*，来自 build_item_variants(char)）
    和消融变体（abl_*）都不在 by_id 里，传 --ids 会 exit 2，
    只能由 --batch 自动补充覆盖。
    """
    import marginal_scan as ms
    _st = json.loads(Path(structure_path).read_text(encoding="utf-8"))
    _ch = json.loads(Path(char_path).read_text(encoding="utf-8"))
    # 必须与 marginal_scan.main() 同一口径（它用 build_variants(structure, char=base_char)）：
    #   辅助替换候选按角色生成 -> 不带 char 的旧口径会算出完全不同的 id 集合。
    _core = [v.get("id") for v in ms.build_variants(_st, char=_ch) if v.get("id")]
    _all = [v.get("id") for v in ms.build_variants(_st, char=_ch, include_ablation=True) if v.get("id")]
    # by_id = 核心变体（扫描的 --ids 能引用的）+ 批量路径自动补的那些
    _seen = set(_core)
    _by_id = list(_core)
    for _i in _all:
        if _i not in _seen:
            _by_id.append(_i)
            _seen.add(_i)
    _batch_only = [i for i in _all if i not in set(_core)]
    return _all, _by_id, _batch_only


def has_products(dd, vid):
    """该变体是否已有实测产物（两个文件都在才算齐）。"""
    _d = Path(dd) / "scan" / vid
    return (_d / "pob2_output.json").is_file() and (_d / "all_skill_dps.json").is_file()


def partition_variants(dd, ids):
    """按产物齐全度分两半：已有产物的 / 还缺产物的。"""
    _have, _miss = [], []
    for _v in ids:
        (_have if has_products(dd, _v) else _miss).append(_v)
    return _have, _miss


def chunks(seq, size):
    """按 size 切片（每片独立可跑，中途被杀不丢已完成的）。"""
    _n = max(1, size)
    return [seq[_i:_i + _n] for _i in range(0, len(seq), _n)]

def run_step(name, argv, env, dry, results):
    """跑一步。失败即停（不静默继续）。返回 (ok, 耗时秒)。"""
    _disp = " ".join([Path(str(a)).name if str(a).endswith(".py") else str(a) for a in argv])
    if dry:
        print("  [dry] %-13s %s" % (name, _disp), flush=True)
        results.append({"step": name, "ok": True, "skipped": "dry-run", "seconds": 0.0})
        return True, 0.0
    print("--- 步骤 %s ---" % name, flush=True)
    print("    $ %s" % _disp, flush=True)
    _t0 = time.time()
    rr = subprocess.run([str(a) for a in argv], capture_output=True, text=True,
                        encoding="utf-8", errors="replace", cwd=str(REPO), env=env)
    _sec = round(time.time() - _t0, 1)
    _out = (rr.stdout or "") + (rr.stderr or "")
    if rr.returncode != 0:
        print("    步骤 %s 失败（exit=%d，耗时 %.1f 秒）" % (name, rr.returncode, _sec), flush=True)
        _tail = [x for x in _out.splitlines() if x.strip()][-8:]
        for _l in _tail:
            print("      " + _l[:160], flush=True)
        results.append({"step": name, "ok": False, "exit": rr.returncode,
                        "seconds": _sec, "tail": _tail[-4:]})
        return False, _sec
    print("    步骤 %s 完成（%.1f 秒）" % (name, _sec), flush=True)
    results.append({"step": name, "ok": True, "seconds": _sec})
    return True, _sec


def run_criteria(dd, env, dry, results):
    """跑判据脚本，出判据报告。"""
    _items = {}
    for _s in CRITERIA_SCRIPTS:
        _argv = [PY, str(HERE / _s), "--data-dir", str(dd), "--json"]
        if dry:
            print("  [dry] criteria    %s" % _s, flush=True)
            continue
        rr = subprocess.run([str(a) for a in _argv], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", cwd=str(REPO), env=env)
        try:
            _j = json.loads(rr.stdout or "{}")
        except Exception:
            _j = {}
        for _it in _j.get("items") or []:
            _items.setdefault(_it.get("tag"), []).append(_it)
    if dry:
        return _items
    # 写判据报告
    _lines = ["# 判据报告（角色：%s）" % dd.name, "",
              "生成时间：%s" % time.strftime("%Y-%m-%d %H:%M:%S"), "",
              "| 判据 | 结果 | 计数 | 说明 |", "|---|---|---|---|"]
    _npass = _nfail = 0
    for _tag in sorted(_items, key=lambda x: (x.split("-")[0], x)):
        for _it in _items[_tag]:
            _npass += 1 if _it.get("pass") else 0
            _nfail += 0 if _it.get("pass") else 1
            _lines.append("| %s | %s | %s/%s | %s |" % (
                _tag, "过" if _it.get("pass") else "红",
                _it.get("ok"), _it.get("total"), _it.get("label") or ""))
    _lines += ["", "合计：%d 条判据，%d 过，%d 红" % (_npass + _nfail, _npass, _nfail), ""]
    _rp = dd / "criteria_report.md"
    try:
        _rp.write_text("\n".join(_lines), encoding="utf-8")
        print("    判据报告 -> %s（%d 过 / %d 红）" % (_rp, _npass, _nfail), flush=True)
    except Exception as _e:
        print("    判据报告写失败：%s" % str(_e)[:120], flush=True)
    results.append({"step": "criteria", "ok": True, "pass": _npass, "fail": _nfail})
    return _items


def main():
    args = build_parser().parse_args()
    if not args.role:
        print(__doc__)
        return 1
    if args.share and args.samples:
        print("--share 与 --samples 只能给一个（--share 会联网抓取）")
        return 2
    dd = role_dir(args.role)
    if not args.dry_run and not dd.is_dir():
        print("角色目录不存在：%s" % dd)
        return 2
    dd.mkdir(parents=True, exist_ok=True)

    # 角色隔离：全部子进程带 POE2_DATA_DIR（模块按运行期解析取目录）
    env = dict(os.environ)
    env["POE2_DATA_DIR"] = str(dd)
    env["PYTHONIOENCODING"] = "utf-8"
    # 本脚本自己也走同一套解析（不硬编码路径）
    try:
        import marginal_scan as ms
        ms.set_data_dir_override(dd)
        dd = Path(ms._resolve_data_dir())
    except Exception as _e:
        print("角色目录解析失败：%s" % str(_e)[:120])
        return 2

    # 边界：拿到新连接 -> 旧数据一律丢弃（角色产物、角色样本都清），
    #   再重新抓取、重新算。这条规则长期有效，不是只清一次。
    if args.share and not args.dry_run:
        import role_boundary as rb
        _sw = rb.switch_to(args.share, args.role)
        print("边界：换连接 -> 角色 %s" % _sw["role"])
        if _sw["discarded_roles"]:
            print("  丢弃旧角色产物目录: %s" % "、".join(_sw["discarded_roles"]))
        if _sw["discarded_samples"]:
            print("  丢弃旧角色样本目录: %s" % "、".join(_sw["discarded_samples"]))
        rb.wipe_role_artifacts(args.role)
        print("  已清空该角色目录里的旧产物（换连接后重新算）")

    print("=== 角色全链编排 ===")
    print("角色目录：%s" % dd)
    print("dry-run：%s" % ("是" if args.dry_run else "否"), flush=True)

    results = []
    # 1) 转换
    if args.skip_convert:
        print("--- 步骤 convert --- 跳过（用已有 char_data.json）", flush=True)
        results.append({"step": "convert", "ok": True, "skipped": "--skip-convert", "seconds": 0.0})
    elif args.share:
        # 联网路径：pipeline_formal 自己会抓 12 个端点并覆盖 samples 目录
        ok, _ = run_step("convert",
                         [PY, str(HERE / "pipeline_formal.py"), args.share,
                          "--samples", args.role],
                         env, args.dry_run, results)
        if not ok:
            return 2
    elif args.samples:
        _sd = REPO / "samples" / args.samples
        if not _sd.is_dir():
            print("样本目录不存在：%s" % _sd)
            return 2
        ok, _ = run_step("convert",
                         [PY, str(HERE / "wegame_to_char_data.py"),
                          "--samples", str(_sd),
                          "--out", str(dd / "char_data.json")],
                         env, args.dry_run, results)
        if not ok:
            return 2
    else:
        print("--- 步骤 convert --- 跳过（没给 --samples / --share，用已有 char_data.json）",
              flush=True)
        results.append({"step": "convert", "ok": True, "skipped": "no source", "seconds": 0.0})

    _cd = dd / "char_data.json"
    if not args.dry_run and not _cd.is_file():
        print("char_data.json 不存在：%s（转换步骤没产出）" % _cd)
        return 2

    # 2) PoB2 计算
    ok, _ = run_step("build",
                     [PY, str(HERE / "run_build.py"),
                      "--char", str(_cd), "--out", str(dd), "--export-build"],
                     env, args.dry_run, results)
    if not ok:
        return 2

    # 3) 全组 DPS
    ok, _ = run_step("scan_dps",
                     [PY, str(HERE / "scan_all_dps.py"), str(_cd), "--out", str(dd)],
                     env, args.dry_run, results)
    if not ok:
        return 2

    # 4) 九道闸门（**必须在结构层之前**：结构层是「闸门通过才产出」的，
    #    顺序反了会在全新角色目录上直接失败 —— 旧目录里残留的 verify_all.json 会把它掩盖）
    ok, _ = run_step("gates",
                     [PY, str(HERE / "verify_all.py"), "--data-dir", str(dd)],
                     env, args.dry_run, results)
    if not ok:
        return 2

    # 5) 结构层
    ok, _ = run_step("structure",
                     [PY, str(HERE / "build_structure.py"),
                      "--data-dir", str(dd),
                      "--out", str(dd / "build_structure.json")],
                     env, args.dry_run, results)
    if not ok:
        return 2
    # 4) 变体扫描：拆成 scan_batch（快路径）+ scan_slow（慢路径分片）
    #
    #   为什么拆：marginal_scan 的 --batch 阶段**必重测**所有批量变体（--reuse 管不到它），
    #     而主记录循环里「产物缺失」的变体会走慢路径（每个约 24 秒）-> 一次跑完可能几十分钟。
    #   所以：scan_batch 只把「已有产物」的变体交给它（主循环走复用分支，不重测），
    #     缺产物的变体交给 scan_slow 按片跑（每片有界，中途被杀不丢已完成的部分）。
    #   消融变体（abl_*）不能走 --ids（不在 by_id 里，传了会 exit 2），
    #     只能由 --batch 自动补充 -> 它们留在 scan_batch 里。
    # 4a) 按当前角色生成候选池（扫描的装备/珠宝替换变体从它取候选）
    ok, _ = run_step("candidates",
                     [PY, str(HERE / "build_role_candidates.py"),
                      "--data-dir", str(dd)],
                     env, args.dry_run, results)
    if not ok:
        return 2
    if args.skip_scan:
        print("--- 步骤 scan_variants --- 跳过（--skip-scan）", flush=True)
        results.append({"step": "scan_variants", "ok": True, "skipped": "--skip-scan", "seconds": 0.0})
    else:
        _ids_all, _ids_pass, _ids_batch_only = variant_ids(dd, dd / "build_structure.json", dd / "char_data.json")
        _have, _miss = partition_variants(dd, _ids_all)
        print("    变体 %d 个：已有产物 %d 个 / 缺产物 %d 个" % (len(_ids_all), len(_have), len(_miss)), flush=True)
        # ---------- scan_batch：快路径 ----------
        if not args.only_slow:
            # 只把「可分片且已有产物」的变体交给 --ids：主循环走复用分支（不重测），
            # 批量可覆盖的其余变体由 --batch 自动补充覆盖。
            # 只传「可 --ids 且已有产物」的变体：★ 主循环走复用分支（★ 不重测）；
            #   ★ 只能批量覆盖的变体（★ 物品替换 / 消融）不在 by_id 里，★ --ids 传了会 exit 2，
            #   ★ 它们由 --batch 自动补充。
            _bids = ",".join([v for v in _have if v in set(_ids_pass) and v not in set(_ids_batch_only)])
            if not _bids:
                print("--- 步骤 scan_batch --- 没有可复用的变体（全部缺产物，交给 scan_slow）", flush=True)
                results.append({"step": "scan_batch", "ok": True, "skipped": "no reusable variant", "seconds": 0.0})
            else:
                _manifest = []
                if not args.dry_run:
                    try:
                        import regress as _rg
                        _bdir, _manifest = _rg._backup_scan_artifacts([str(dd)])
                        if _manifest:
                            print("    已备份 scan 产物 %d 项（跑完补回缺失项）" % len(_manifest), flush=True)
                    except Exception as _e:
                        print("    scan 产物备份失败（不阻塞）：%s" % str(_e)[:120], flush=True)
                _bargv = [PY, str(HERE / "marginal_scan.py"),
                         "--ids", _bids, "--batch", "--tag", "full",
                         "--data-dir", str(dd),
                         # 结构层必须指角色目录（默认读 kit 级那份，多角色会串）
                         "--structure", str(dd / "build_structure.json")]
                if args.reuse_scan:
                    _bargv.append("--reuse")
                ok, _ = run_step("scan_batch", _bargv, env, args.dry_run, results)
                if _manifest:
                    try:
                        import regress as _rg
                        _ok, _bad = _rg._restore_scan_artifacts(_manifest)
                        print("    scan 产物补回：成功 %d 项 / 失败 %d 项" % (_ok, _bad), flush=True)
                    except Exception as _e:
                        print("    scan 产物补回失败：%s" % str(_e)[:120], flush=True)
                if not ok and not args.allow_partial:
                    return 2
        # ---------- scan_slow：慢路径分片 ----------
        if not args.only_batch:
            # 批量阶段可能已经补上部分产物（批量可覆盖的变体），所以这里重新算一次缺哪些
            _ids_all2, _ids_pass2, _ids_batch_only2 = variant_ids(dd, dd / "build_structure.json", dd / "char_data.json")
            _have2, _miss2 = partition_variants(dd, _ids_all2)
            # 消融变体不能走 --ids（传了 marginal_scan 会 exit 2），只能由 scan_batch 的 --batch 覆盖
            _miss_slow = [v for v in _miss2 if v in set(_ids_pass2) and v not in set(_ids_batch_only2)]
            _shards = chunks(_miss_slow, args.shard_size)
            print("    慢路径：还缺产物 %d 个（其中 %d 个只能由 --batch 覆盖），可分片 %d 个，分 %d 片（每片 %d 个）"
                  % (len(_miss2), len([v for v in _miss2 if v not in set(_ids_pass2)]), len(_miss_slow), len(_shards), args.shard_size), flush=True)
            for _si, _sh in enumerate(_shards):
                _sargv = [PY, str(HERE / "marginal_scan.py"),
                          "--ids", ",".join(_sh), "--tag", "full",
                          "--data-dir", str(dd),
                          "--structure", str(dd / "build_structure.json")]
                if args.reuse_scan:
                    _sargv.append("--reuse")
                ok, _ = run_step("scan_slow[%d/%d]" % (_si + 1, len(_shards)), _sargv,
                                 env, args.dry_run, results)
                if not ok and not args.allow_partial:
                    return 2

    # 5) 结构层


    # 6) Pareto 前沿（扫描后处理：读 records_full.jsonl，出 pareto.json）
    #    放在扫描之后：它要拿实测记录才能算前沿与组合。
    _pareto = REPO / "poe2-dev" / "pareto_scan.py"
    if not _pareto.is_file():
        print("--- 步骤 pareto --- 跳过（找不到 poe2-dev/pareto_scan.py）", flush=True)
        results.append({"step": "pareto", "ok": True, "skipped": "pareto_scan.py 不存在", "seconds": 0.0})
    else:
        ok, _ = run_step("pareto", [PY, str(_pareto)], env, args.dry_run, results)
        if not ok and not args.allow_partial:
            return 2

    # 7) 事实层
    if args.skip_facts:
        print("--- 步骤 facts --- 跳过（--skip-facts）", flush=True)
        results.append({"step": "facts", "ok": True, "skipped": "--skip-facts", "seconds": 0.0})
    else:
        for _nm, _argv in (("fact_card", [PY, str(HERE / "make_fact_card.py"), "--data-dir", str(dd)]),
                           ("advice", [PY, str(HERE / "poe2_advice.py"), "--data-dir", str(dd),
                                       "--out", str(dd / "advice.json")]),
                           ("flask", [PY, str(HERE / "measure_flask_water.py"), "--data-dir", str(dd)])):
            ok, _ = run_step(_nm, _argv, env, args.dry_run, results)
            if not ok:
                return 2

    # 8) 报告
    ok, _ = run_step("report",
                     [PY, str(HERE / "run_e2e.py"),
                      "--data-dir", str(dd),
                      "--out", str(dd / "bd_report.md")],
                     env, args.dry_run, results)
    if not ok:
        return 2

    # 9) 判据
    print("--- 步骤 criteria ---", flush=True)
    run_criteria(dd, env, args.dry_run, results)

    print("", flush=True)
    print("=== 全链完成 ===", flush=True)
    for _r in results:
        _sk = _r.get("skipped")
        print("  %-14s %s%s" % (_r["step"],
                                 "OK" if _r.get("ok") else "FAIL",
                                 ("（%s）" % _sk) if _sk else ("（%.1f 秒）" % _r.get("seconds", 0.0))))
    if args.json:
        print(json.dumps({"role": args.role, "data_dir": str(dd),
                          "steps": results}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
