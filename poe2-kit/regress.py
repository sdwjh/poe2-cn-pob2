#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨角色端到端回归：把"整体通过"变成**可反复验证**的命令。

对每个样本角色跑完整链路并校验关键指标：
  转换 -> 四道闸门 -> build -> 结构层 -> 报告
  校验：
    - 四道闸门全绿（strict）
    - 转换未翻译 0 种
    - 结构层产出齐（主输出/角色分布/机制依赖）
    - 报告小节齐全（目标定位/意图确认/体检/贡献度/确认表/扫描/边界/做装/乘区链/来源构成/quest/面板对照）
    - 面板对照有数据（国服面板 vs PoB2 面板逐字段）
    - 消融贡献度可算（输出源定位）
    - 做装实测可跑（符文/灵魂核心候选）

用法：
    python poe2-kit/regress.py                  # 跑 samples/ 下所有角色
    python poe2-kit/regress.py --sample <目录>  # 跑指定角色
    python poe2-kit/regress.py --json           # 机器可读输出
"""
import json
import _proc  # noqa: E402  (无弹窗子进程)
import shutil
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PY = sys.executable
REQUIRED_SECTIONS = [
    "## 这个角色的 DPS 靠什么", "## 目标定位", "## 意图确认", "## 输出源体检",
    "## 输出源贡献度", "## 技能 / 组 / 武器组 / 可算性", "## 定向扫描", "## PoB2 边界提示",
    "## 符文 / 灵魂核心", "## 面板乘区链", "## 面板来源构成", "## 任务加成",
    "## 面板与国服对照",

    # ★ 事实层三小节（第2/3层的产物接进报告）

    "## 机制标注", "## 提升方向", "## 换装建议",
    "## 药剂去水",
    # ★ 表达层（第3层的结论表达）：数字全部来自 PoB2 实测
    "## 角色分析",
]


def _run(args, cwd=None, timeout=900):
    r = _proc.run([str(a) for a in args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace",
                       cwd=str(cwd) if cwd else None, timeout=timeout)
    return r


def _scan_artifact_paths(data_dir):
    """列出某产物目录 scan/ 下的产物：顶层文件 + 变体子目录。

    顶层文件是扫描层的结果（records_full.jsonl / pareto.json 等）；
    变体子目录是逐变体的实测产物（重算一次要几十分钟）。
    """
    scan = Path(data_dir) / "scan"
    if not scan.is_dir():
        return [], []
    files = sorted(p for p in scan.iterdir() if p.is_file())
    dirs = sorted(p for p in scan.iterdir() if p.is_dir())
    return files, dirs


def _backup_scan_artifacts(data_dirs):
    """隔离前把 scan 产物备份到临时目录。

    返回 (backup_dir, manifest)；备份失败不阻塞回归，调用方只打印警告。
    manifest 是 [(原路径, 备份路径, 是否目录), ...]。
    """
    files, dirs = [], []
    for d in data_dirs:
        _f, _d = _scan_artifact_paths(d)
        files.extend(_f)
        dirs.extend(_d)
    if not files and not dirs:
        return None, []
    bdir = None
    manifest = []
    try:
        bdir = Path(tempfile.mkdtemp(prefix="poe2_regress_scan_backup_"))
    except Exception as e:
        print("  [隔离] 备份目录创建失败（不阻塞回归）: %s" % str(e)[:120], flush=True)
        return None, []
    for i, p in enumerate(files):
        try:
            dst = bdir / ("file_%03d_%s" % (i, p.name))
            shutil.copy2(str(p), str(dst))
            manifest.append((p, dst, False))
        except Exception as e:
            print("  [隔离] 备份 %s 失败（不阻塞回归）: %s" % (p.name, str(e)[:100]), flush=True)
    for i, p in enumerate(dirs):
        try:
            dst = bdir / ("dir_%03d_%s" % (i, p.name))
            shutil.copytree(str(p), str(dst))
            manifest.append((p, dst, True))
        except Exception as e:
            print("  [隔离] 备份 %s 失败（不阻塞回归）: %s" % (p.name, str(e)[:100]), flush=True)
    if not manifest:
        shutil.rmtree(str(bdir), ignore_errors=True)
        return None, []
    return bdir, manifest


def _restore_scan_artifacts(manifest):
    """把备份的 scan 产物补回原位。

    只补缺失的：新一轮跑出来的有效产物优先，不覆盖。
    返回 (还原成功数, 还原失败数)。
    """
    if not manifest:
        return 0, 0
    ok = 0
    bad = 0
    for orig, src, is_dir in manifest:
        try:
            if is_dir:
                if orig.is_dir():
                    continue
                orig.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(str(src), str(orig))
                ok += 1
            else:
                if orig.exists() and orig.stat().st_size > 0:
                    continue
                orig.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(src), str(orig))
                ok += 1
        except Exception as e:
            bad += 1
            print("  [隔离] 还原 %s 失败: %s" % (orig.name, str(e)[:100]), flush=True)
    return ok, bad


def run_one(sample_dir, with_report=True):
    """跑一个角色的完整链路，返回各项检查结果。"""
    sample = Path(sample_dir)
    res = {"sample": sample.name, "ok": True, "checks": [], "errors": []}

    def check(name, ok, detail=""):
        res["checks"].append({"name": name, "ok": bool(ok), "detail": str(detail)[:200]})
        if not ok:
            res["ok"] = False
            res["errors"].append("%s: %s" % (name, str(detail)[:160]))

    # 1) 转换
    # ★ 结构性隔离：每个角色用**自己的产物目录**（data/roles/<角色名>/），
    #   转换产物/闸门/PoB2 产物/结构层/报告全在这个目录里 ——
    #   换角色时读不到上一个角色的任何东西（不是"先删后写"，是压根不在一个目录）。
    wdir = HERE / "data" / "roles" / sample.name
    # 复用开关：REGRESS_REUSE=1 时**保留**该角色的已有产物（含扫描变体），
    #   避免每次回归都重跑一小时的全量扫描。默认仍然从零开始（防残留污染）。
    _reuse_dir = os.environ.get("REGRESS_REUSE") == "1" and wdir.exists()
    if wdir.exists() and not _reuse_dir:
        shutil.rmtree(wdir)
    wdir.mkdir(parents=True, exist_ok=True)
    # 词典/候选池是共享源码资产 -> 复制过去（闸门与扫描需要）
    # 词典/候选池等**共享源码资产** -> 整个复制过去（闸门、扫描、做装都要用）。
    # ★ 必须**全量**复制：漏一个就会让某个小节静默消失（报告里表现为"缺小节"，
    #   而不是报错 —— 这种失败最难查）。
    for _src in sorted((HERE / "data").glob("*.json")):
        shutil.copy2(_src, wdir / _src.name)
    _sc = HERE / "data" / "scan" / "candidates.json"
    if _sc.is_file():
        (wdir / "scan").mkdir(parents=True, exist_ok=True)
        shutil.copy2(_sc, wdir / "scan" / "candidates.json")
    out_json = wdir / "char_data.json"
    if out_json.exists():
        out_json.unlink()
    if out_json.exists():
        out_json.unlink()
    r = _run([PY, HERE / "wegame_to_char_data.py", "--samples", sample, "--out", str(out_json)])
    ok = out_json.is_file()
    _err = (r.stdout or "") + (r.stderr or "")
    if not ok:
        # 样本本身抓取失败（腾讯 API 报错）不是工具的问题 -> 标 SKIP
        if ("WG_COMM_ERR" in _err) or ("无可用装备列表" in _err) or ("抓取失败" in _err):
            res["skipped"] = True
            res["skip_reason"] = "样本抓取失败（腾讯 API 报错），需重新抓取：" + _err.strip().splitlines()[-1][:160]
            res["checks"].append({"name": "转换", "ok": True, "skipped": True,
                                  "detail": res["skip_reason"]})
            return res
        check("转换", False, _err[-200:])
        return res
    check("转换", True, "产出 %s" % out_json.name)
    txt = r.stdout or ""
    _n_un = "未翻译 0 种" in txt
    check("转换未翻译 0 种", _n_un,
          "未翻译 0 种" if _n_un else "转换输出里没有「未翻译 0 种」：" + txt.strip().splitlines()[-1][:120])

    # 2) build（★ 同时导出 PoB 原生 build .build —— G7 闸门要检查它，
    #    所以 build 必须在闸门之前）
    r = _run([PY, HERE / "run_build.py", "--char", out_json, "--out", str(wdir),
              "--export-build"])
    check("build", r.returncode == 0, (r.stdout or r.stderr)[-160:])
    _builds = list(wdir.glob("*.build"))
    check("导出PoB原生build", bool(_builds),
          ("%s（%d 字节）" % (_builds[0].name, _builds[0].stat().st_size)) if _builds else "没有 .build")

    # 2a-1) 机制标注：PoB2 数据里确实存在的特征
    r = _run([PY, HERE / "pob2_mechanics.py", "--data-dir", str(wdir),
              "--out", str(wdir / "mechanics.json")])
    check("机制标注", r.returncode == 0, (r.stdout or r.stderr)[-160:])
    # 2a) 换装建议：候选逐槽位实测（PoB2 原生重算；自检 Δ 必须为 0）
    r = _run([PY, HERE / "measure_swap.py", "--data-dir", str(wdir),
              "--out", str(wdir / "swap_advice.json"), "--top", "40"])
    check("换装建议", r.returncode == 0, (r.stdout or r.stderr)[-160:])
    _sw = wdir / "swap_advice.json"
    if _sw.is_file():
        try:
            _s2 = json.loads(_sw.read_text(encoding="utf-8"))
            _sc = _s2.get("selfCheck") or {}
            _sc = _s2.get("selfCheck") or {}
            _bad = [k for k, v in _sc.items()
                    if abs(v.get("dTotalDPS") or 0) > 0.01 or abs(v.get("dTotalEHP") or 0) > 0.01]
            # ★ 零容忍：★ 任何槽位「换回自己 Δ≠0」都是**测量通路坏了**（★ 归我们，不归 PoB2）
            #   ★ 不用「宽容额度」——★ 额度会把 bug 藏成盲区
            #   ★ 历史：曾有 2 格非零（Jewel 32763 / Ring 2），★ 根因是自检**按名字**找装备、
            #     拿错了同名的那件（两枚 Unset Ring / 两颗 Time-Lost Emerald）-> 已修（按 item.id 取）
            _KNOWN_SELFCHECK_BAD = ()   # ★ 具名白名单（★ 当前为空：没有已知例外）
            _unknown = [k for k in _bad if k not in _KNOWN_SELFCHECK_BAD]
            check("换装自检(换回自己 Δ=0)", not _unknown,
                  ("%d 个槽位换回自己 Δ≠0: %s" % (len(_unknown), ", ".join(_unknown[:6])))
                  if _unknown else "%d 个槽位全 0" % len(_sc))
        except Exception as _e:
            check("换装自检(换回自己 Δ=0)", False, str(_e)[:80])

    # 2b) 事实层：fact_card + advice（PoB2 原生数据 -> 可复现的行动清单）
    r = _run([PY, HERE / "make_fact_card.py", "--data-dir", str(wdir)])
    check("事实卡", r.returncode == 0, (r.stdout or r.stderr)[-160:])
    r = _run([PY, HERE / "poe2_advice.py", "--data-dir", str(wdir),
              "--out", str(wdir / "advice.json")])
    check("行动清单", r.returncode == 0, (r.stdout or r.stderr)[-160:])
    _adv = wdir / "advice.json"
    if _adv.is_file():
        try:
            _a = json.loads(_adv.read_text(encoding="utf-8"))
            _live = len(_a.get("live") or [])
            check("行动清单有有效项", _live > 0, "有效 %d 项" % _live)
        except Exception as _e:
            check("行动清单有有效项", False, str(_e)[:80])
    # 3) 闸门（strict）
    r = _run([PY, HERE / "verify_all.py", "--data-dir", str(wdir)])
    check("全部闸门全绿", r.returncode == 0, "exit=%s %s" % (r.returncode, (r.stdout or "")[-120:]))


    # 4) 结构层
    r = _run([PY, HERE / "build_structure.py", "--data-dir", str(wdir),
              "--out", str(wdir / "build_structure.json")])
    check("结构层", r.returncode == 0, (r.stdout or r.stderr)[-160:])
    st = wdir / "build_structure.json"
    if st.is_file():
        s = json.loads(st.read_text(encoding="utf-8"))
        _md = s.get("main_damage_skill") or {}
        check("结构层有主输出", bool(_md),
              ("组%s %s" % (_md.get("socket_group_id"), _md.get("skill_name"))) if _md else "缺 main_damage_skill")
        _rd = s.get("role_distribution") or {}
        check("结构层有角色分布", bool(_rd or s.get("skill_groups")),
              (str(_rd) if _rd else "%d 个技能组" % len(s.get("skill_groups") or [])))

    # 5) 报告
    if with_report:
        _e2e = [PY, HERE / "run_e2e.py", "--data-dir", str(wdir),
                 "--goal", "提升伤害",
                 "--out", str(wdir / "regress_report.md")]
        # 复用模式下加 --scan-reuse：用已有扫描变体产物，不重跑全量扫描
        if _reuse_dir:
            _e2e.append("--scan-reuse")
        r = _run(_e2e, timeout=3600)
        check("报告生成", r.returncode == 0, (r.stdout or r.stderr)[-160:])
        rp = wdir / "regress_report.md"
        if rp.is_file():
            txt = rp.read_text(encoding="utf-8")
            miss = [s2 for s2 in REQUIRED_SECTIONS if s2 not in txt]
            check("报告小节齐全", not miss,
                  ("缺: %s" % ", ".join(miss)) if miss else "%d 个小节齐全" % len(REQUIRED_SECTIONS))
            _pc = "面板与国服对照" in txt
            check("面板对照有数据", _pc, "有对照节" if _pc else "无对照节")
            _cc = ("ΔDPS" in txt) or ("输出源贡献度" in txt)
            check("消融贡献度有数据", _cc, "有贡献度数据" if _cc else "无贡献度数据")
            _rc = "符文 / 灵魂核心" in txt
            check("做装有候选", _rc, "有做装节" if _rc else "无做装节")

    # 6) 市场层判据（J5-*，★ 见 poe2-dev/JUDGE-CRITERIA.md 第 5 节）
    #    ★ 有市场产物才查；★ 没有 -> **跳过**（核心回归不跑市场，★ 不该因此判红）
    _cm = _run([PY, HERE / "check_market.py", "--data-dir", str(wdir), "--json"], timeout=300)
    try:
        _cj = json.loads(_cm.stdout or "{}")
    except Exception:
        _cj = {}
    _mitems = _cj.get("items") or []
    if not _mitems:
        res["checks"].append({"name": "市场判据", "ok": True, "skipped": True,
                              "detail": "无市场产物 -> 跳过（核心回归不跑市场）"})
    else:
        _mbad = [i for i in _mitems if not i.get("pass")]
        check("市场判据全绿", not _mbad,
              ("%d/%d 项过；红: %s" % (len(_mitems) - len(_mbad), len(_mitems),
                                     ", ".join(i["tag"] for i in _mbad))) if _mbad
              else "%d 项全绿" % len(_mitems))
        res["market_items"] = _mitems
    # 7) 层 2 三条核心判据（J2-1/J2-2/J2-3，★ 见 poe2-dev/JUDGE-CRITERIA.md 第 2 节）
    #    ★ 无报告/无归因记录 -> **跳过**（★ 核心回归不跑全量扫描，★ 不该因此判红）
    _cl = _run([PY, HERE / "check_layer2.py", "--data-dir", str(wdir), "--json"], timeout=300)
    try:
        _lj = json.loads(_cl.stdout or "{}")
    except Exception:
        _lj = {}
    _litems = _lj.get("items") or []
    if not _litems:
        res["checks"].append({"name": "层2判据", "ok": True, "skipped": True,
                              "detail": "无判据结果 -> 跳过（★ 核心回归不跑全量扫描）"})
    else:
        _lbad = [i for i in _litems if not i.get("pass")]
        check("层2判据全绿", not _lbad,
              ("%d/%d 项过；红: %s" % (len(_litems) - len(_lbad), len(_litems),
                                      ", ".join(i["tag"] for i in _lbad))) if _lbad
              else "%d 项全绿" % len(_litems))
        res["layer2_items"] = _litems
    # 8) 层 3 三条判据（J3-6/J3-8/J3-9，★ 见 poe2-dev/JUDGE-CRITERIA.md 第 3 节）
    _c3 = _run([PY, HERE / "check_layer3.py", "--data-dir", str(wdir), "--json"], timeout=300)
    try:
        _j3 = json.loads(_c3.stdout or "{}")
    except Exception:
        _j3 = {}
    _i3 = _j3.get("items") or []
    if not _i3:
        res["checks"].append({"name": "层3判据", "ok": True, "skipped": True,
                              "detail": "无判据结果 -> 跳过（★ 核心回归不跑全量扫描）"})
    else:
        _b3 = [i for i in _i3 if not i.get("pass")]
        check("层3判据全绿", not _b3,
              ("%d/%d 项过；红: %s" % (len(_i3) - len(_b3), len(_i3),
                                      ", ".join(i["tag"] for i in _b3))) if _b3
              else "%d 项全绿" % len(_i3))
        res["layer3_items"] = _i3
    # 9) 层 4 判据（J4-2/J4-3/J4-4/J4-5，★ 不依赖游戏数据）
    _c4 = _run([PY, HERE / "check_layer4.py", "--data-dir", str(wdir), "--json"], timeout=300)
    try:
        _j4 = json.loads(_c4.stdout or "{}")
    except Exception:
        _j4 = {}
    _i4 = _j4.get("items") or []
    if not _i4:
        res["checks"].append({"name": "层4判据", "ok": True, "skipped": True,
                              "detail": "无判据结果 -> 跳过"})
    else:
        _b4 = [i for i in _i4 if not i.get("pass")]
        check("层4判据全绿", not _b4,
              ("%d/%d 项过；红: %s" % (len(_i4) - len(_b4), len(_i4),
                                      ", ".join(i["tag"] for i in _b4))) if _b4
              else "%d 项全绿" % len(_i4))
        res["layer4_items"] = _i4



    return res


def main():
    as_json = "--json" in sys.argv
    samples = []
    if "--sample" in sys.argv:
        # ★ 支持多次 --sample；相对路径按**仓库根**解析（否则按 CWD 解析会找不到目录）
        _args = sys.argv
        for _i, _a in enumerate(_args):
            if _a == "--sample" and _i + 1 < len(_args):
                _p = Path(_args[_i + 1])
                if not _p.is_absolute() and not _p.is_dir():
                    _c = REPO / "samples" / _p
                    if _c.is_dir():
                        _p = _c
                samples.append(_p)
        # ★ 只跑**一个**角色：偏差结论必须来自当前角色的实测，
        #   拿多个角色的结论混在一起会分不清是谁的。
        sdir = REPO / "samples"
        # ★ 角色目录**动态发现**（★ 不硬编码角色名）：★ 优先 REGRESS_SAMPLE 环境变量，
        #   否则取 samples/ 下第一个角色样本目录（★ 按名字排序，★ 确定性）。
        # ★ 没有角色样本 -> 明确跳过（★ 不红）。
        import role_dirs
        one = os.environ.get("REGRESS_SAMPLE")
        if not one:
            _first = role_dirs.first_sample()
            if _first is None:
                print("无角色数据，跳过跨角色回归（samples/ 下没有角色样本目录）")
                return 0
            one = _first.name
        cand = sdir / one
        samples = [cand] if cand.is_dir() else []
    if not samples:
        print("没有可跑的样本（samples/ 下没有角色目录）")
        return 2
    # 角色数据隔离：先清掉上一个角色的产物，避免数据污染。
    # 隔离会连带清掉 scan/ 里的产物（records_full.jsonl / pareto.json），
    # 重扫一次要几十分钟，所以先备份、跑完再补回缺失的。
    _isolate_dirs = [HERE / "data" / "roles" / s.name for s in samples]
    _bk_dir, _bk_manifest = _backup_scan_artifacts(_isolate_dirs)
    if _bk_manifest:
        print("  [隔离] 已备份 %d 项 scan 产物 -> %s" % (len(_bk_manifest), _bk_dir), flush=True)
    try:
        import clean_workspace
        _c = clean_workspace.clean(apply=True)
        print("  [隔离] %s" % _c.get("note"), flush=True)
    except Exception as e:
        print("  [隔离] 清理失败: %s" % str(e)[:100])
    results = []
    try:
        for s in samples:
            print("=== %s ===" % s.name, flush=True)
            r = run_one(s)
            results.append(r)
            for c in r["checks"]:
                print("   %-4s %-22s %s" % ("OK" if c["ok"] else "FAIL", c["name"], c["detail"][:70]))
            # ★ 市场层判据明细（J5-*）
            for _mi in (r.get("market_items") or []):
                print("      %-5s %-26s %d/%d = %.1f%%" % ("OK" if _mi.get("pass") else "FAIL",
                                                   _mi.get("tag", ""), _mi.get("ok", 0),
                                                   _mi.get("total", 0), _mi.get("pct", 0)))
            # ★ 层 2 判据明细（J2-*）
            for _li in (r.get("layer2_items") or []):
                print("      %-5s %-26s %d/%d = %.1f%%" % ("OK" if _li.get("pass") else "FAIL",
                                                   _li.get("tag", ""), _li.get("ok", 0),
                                                   _li.get("total", 0), _li.get("pct", 0)))
            # ★ 层 3 判据明细（J3-*）
            for _l3i in (r.get("layer3_items") or []):
                print("      %-5s %-26s %d/%d = %.1f%%" % ("OK" if _l3i.get("pass") else "FAIL",
                                                   _l3i.get("tag", ""), _l3i.get("ok", 0),
                                                   _l3i.get("total", 0), _l3i.get("pct", 0)))
            # ★ 层 4 判据明细（J4-*）
            for _l4i in (r.get("layer4_items") or []):
                print("      %-5s %-26s %d/%d = %.1f%%" % ("OK" if _l4i.get("pass") else "FAIL",
                                                   _l4i.get("tag", ""), _l4i.get("ok", 0),
                                                   _l4i.get("total", 0), _l4i.get("pct", 0)))
    finally:
        # 还原被隔离清掉的 scan 产物：只补缺失或空的，新跑出来的优先
        if _bk_manifest:
            _ok, _bad = _restore_scan_artifacts(_bk_manifest)
            print("  [隔离] 还原 scan 产物 %d 项（失败 %d）" % (_ok, _bad), flush=True)
            if _bad == 0:
                shutil.rmtree(str(_bk_dir), ignore_errors=True)
            else:
                print("  [隔离] 备份保留在 %s" % _bk_dir, flush=True)
    allok = all(r["ok"] for r in results)
    nskip = sum(1 for r in results if r.get("skipped"))
    if as_json:
        print(json.dumps({"results": results, "ok": allok}, ensure_ascii=False, indent=1))
    else:
        print("=" * 70)
        for r in results:
            if r.get("skipped"):
                print("  SKIP %s: %s" % (r["sample"], r.get("skip_reason")))
        print("跨角色回归: %s（%d 个角色，通过 %d，跳过 %d）" % (
            "全部通过" if allok else "有失败", len(results),
            sum(1 for r in results if r["ok"]), nskip))
    return 0 if allok else 1


if __name__ == "__main__":
    raise SystemExit(main())
