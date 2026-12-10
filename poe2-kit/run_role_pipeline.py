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
  4 scan_variants marginal_scan.py --ids '*' --batch --tag full -> scan/ + records_full.jsonl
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

# 判据脚本（★ 全跑，★ 报告给完整画面）
CRITERIA_SCRIPTS = ("check_layer1.py", "check_layer2.py", "check_layer3.py",
                    "check_layer4.py", "check_market.py", "check_crosslayer.py")


def build_parser():
    p = argparse.ArgumentParser(
        prog="run_role_pipeline.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--role", help="角色目录名（相对 poe2-kit/data/roles/）")
    p.add_argument("--samples", default=None,
                   help="samples/ 下的原始样本目录名（★ 离线转换，★ 不联网）")
    p.add_argument("--share", default=None,
                   help="国服 share_code（★ 走 pipeline_formal.py 联网抓取，★ 必须显式给出）")
    p.add_argument("--skip-convert", action="store_true",
                   help="跳过转换（用角色目录里已有的 char_data.json）")
    p.add_argument("--skip-scan", action="store_true",
                   help="跳过变体扫描（★ 最慢的一步，★ 20-40 分钟）")
    p.add_argument("--skip-facts", action="store_true", help="跳过事实层三件套")
    p.add_argument("--dry-run", action="store_true", help="只打印步骤，★ 不执行")
    p.add_argument("--json", action="store_true", help="输出 JSON 摘要")
    return p


def role_dir(name):
    """角色产物目录（★ 默认 poe2-kit/data/roles/<name>）。"""
    return (HERE / "data" / "roles" / name).resolve()


def run_step(name, argv, env, dry, results):
    """跑一步。失败即停（★ 不静默继续）。返回 (ok, 耗时秒)。"""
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
        print("--share 与 --samples 只能给一个（★ --share 会联网抓取）")
        return 2
    dd = role_dir(args.role)
    if not args.dry_run and not dd.is_dir():
        print("角色目录不存在：%s" % dd)
        return 2
    dd.mkdir(parents=True, exist_ok=True)

    # 角色隔离：★ 全部子进程带 POE2_DATA_DIR（★ 模块按运行期解析取目录）
    env = dict(os.environ)
    env["POE2_DATA_DIR"] = str(dd)
    env["PYTHONIOENCODING"] = "utf-8"
    # 本脚本自己也走同一套解析（★ 不硬编码路径）
    try:
        import marginal_scan as ms
        ms.set_data_dir_override(dd)
        dd = Path(ms._resolve_data_dir())
    except Exception as _e:
        print("角色目录解析失败：%s" % str(_e)[:120])
        return 2

    print("=== 角色全链编排 ===")
    print("角色目录：%s" % dd)
    print("dry-run：%s" % ("是" if args.dry_run else "否"), flush=True)

    results = []
    # 1) 转换
    if args.skip_convert:
        print("--- 步骤 convert --- 跳过（用已有 char_data.json）", flush=True)
        results.append({"step": "convert", "ok": True, "skipped": "--skip-convert", "seconds": 0.0})
    elif args.share:
        # 联网路径：★ pipeline_formal 自己会抓 12 个端点并覆盖 samples 目录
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
        print("--- 步骤 convert --- 跳过（没给 --samples / --share，★ 用已有 char_data.json）",
              flush=True)
        results.append({"step": "convert", "ok": True, "skipped": "no source", "seconds": 0.0})

    _cd = dd / "char_data.json"
    if not args.dry_run and not _cd.is_file():
        print("char_data.json 不存在：%s（★ 转换步骤没产出）" % _cd)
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

    # 4) 变体扫描（★ 最慢；★ 跑之前备份 scan 产物）
    if args.skip_scan:
        print("--- 步骤 scan_variants --- 跳过（--skip-scan）", flush=True)
        results.append({"step": "scan_variants", "ok": True, "skipped": "--skip-scan", "seconds": 0.0})
    else:
        _manifest = []
        if not args.dry_run:
            try:
                import regress as _rg
                _bdir, _manifest = _rg._backup_scan_artifacts([str(dd)])
                if _manifest:
                    print("    已备份 scan 产物 %d 项（★ 跑完补回缺失项）" % len(_manifest), flush=True)
            except Exception as _e:
                print("    scan 产物备份失败（不阻塞）：%s" % str(_e)[:120], flush=True)
        ok, _ = run_step("scan_variants",
                         [PY, str(HERE / "marginal_scan.py"),
                          "--ids", "*", "--batch", "--tag", "full",
                          "--data-dir", str(dd)],
                         env, args.dry_run, results)
        if _manifest:
            try:
                import regress as _rg
                _ok, _bad = _rg._restore_scan_artifacts(_manifest)
                print("    scan 产物补回：成功 %d 项 / 失败 %d 项" % (_ok, _bad), flush=True)
            except Exception as _e:
                print("    scan 产物补回失败：%s" % str(_e)[:120], flush=True)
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

    # 6) 九道闸门
    ok, _ = run_step("gates",
                     [PY, str(HERE / "verify_all.py"), "--data-dir", str(dd)],
                     env, args.dry_run, results)
    if not ok:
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
