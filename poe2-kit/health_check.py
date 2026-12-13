#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""完整体检：把所有检查入口跑一遍，产出一份可读的体检报告。

为什么需要这个入口：
  检查脚本有 20 多个（各层判据 + 九道闸门 + 接口/输入/规则/静态核查），
  散着跑，没人知道整体绿不绿、哪条红了、红在哪个角色上。

本脚本做三件事：
  1) 跑全部检查（角色相关的对每个角色各跑一次，全局性的只跑一次）
  2) 把每条判据的通过率解析出来，汇总成一张表
  3) 写 poe2-dev/HEALTH-REPORT.md 与 kit/data/health_check.json

判据行的格式约定（各 check_* 脚本都遵守）：
  判定行   "  [J1-10] <名字>: <通过>/<总数> = <百分比>%"
  失败明细 "  [J1-10] <标题>" 后跟 期望/实际/位置/建议 四段

用法：
  python poe2-kit/health_check.py                 # 完整体检（含测试套件）
  python poe2-kit/health_check.py --fast          # 跳过测试套件（快约 70 秒）
  python poe2-kit/health_check.py --roles a,b     # 只查指定角色
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
PY = sys.executable

# 角色产物目录（存在才查）
ALL_ROLES = ["poe2-cn-wegame", "poe2-cn-wegame-char2", "poe2-cn-wegame-char3"]

# 角色相关的检查（每个角色跑一次）
ROLE_CHECKS = [
    ("verify_all.py", "九道闸门"),
    ("check_layer1.py", "层 1 判据（转换层）"),
    ("check_layer2.py", "层 2 判据（数据层）"),
    ("check_layer3.py", "层 3 判据（结构层）"),
    ("check_layer4.py", "层 4 判据（结果层）"),
    ("check_crosslayer.py", "跨层判据"),
    ("check_market.py", "层 5 判据（市场层）"),
    ("check_build_xml.py", "PoB 原生 build 验收"),
    ("check_id_space.py", "标识符落位"),
]

# 全局检查（只跑一次）
GLOBAL_CHECKS = [
    ("upgrade_check.py", "引擎升级自检"),
    ("check_format_args.py", "静态：格式化占位符"),
    ("check_rules_refs.py", "静态：规则文档行号"),
    ("check_iface.py", "静态：接口对照"),
    ("check_inputs.py", "静态：输入字段"),
    ("check_no_cjk.py", "静态：中文残留"),
]

_SUM = re.compile(r"^\s*\[(?P<id>[A-Z]+[0-9]*(?:-[0-9]+)?)\]\s*(?P<name>.+?):\s*(?P<ok>\d+)/(?P<tot>\d+)\s*=\s*(?P<pct>[\d.]+)%\s*$")
_BLOCK = re.compile(r"^\s*\[(?P<id>[A-Z]+[0-9]*(?:-[0-9]+)?)\]\s*(?P<title>.+?)\s*$")
_FIELDS = ("期望", "实际", "位置", "建议")


def _run(script, data_dir=None):
    cmd = [PY, "-u", str(HERE / script)]
    if data_dir:
        cmd += ["--data-dir", str(data_dir)]
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(HERE)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(HERE), env=env, timeout=900)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "超时（900 秒）"


def _parse(text):
    """把一个检查脚本的输出解析成 (判据列表, 失败明细列表)。"""
    criteria = []
    failures = []
    cur = None
    for line in (text or "").split(chr(10)):
        m = _SUM.match(line)
        if m:
            criteria.append({
                "id": m.group("id"),
                "name": m.group("name").strip(),
                "ok": int(m.group("ok")),
                "total": int(m.group("tot")),
                "pct": float(m.group("pct")),
            })
            cur = None
            continue
        m = _BLOCK.match(line)
        if m and not _SUM.match(line):
            cur = {"id": m.group("id"), "title": m.group("title").strip(), "fields": {}}
            failures.append(cur)
            continue
        if cur is not None and cur["fields"] and len(cur["fields"]) < 4:
            for f in _FIELDS:
                if line.strip().startswith(f + ":"):
                    cur["fields"][f] = line.strip()[len(f) + 1:].strip()
                    break
    return criteria, failures


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true", help="跳过测试套件")
    ap.add_argument("--roles", default=None, help="只查指定角色（逗号分隔）")
    ap.add_argument("--out", default=None, help="报告输出路径")
    a = ap.parse_args()

    roles = ALL_ROLES
    if a.roles:
        roles = [x.strip() for x in a.roles.split(",") if x.strip()]
    else:
        # 角色目录发现：旧的 1.0 之前角色已退役到 data/roles/_legacy/，
        # 这里按现存的角色目录走（_ 开头的目录不算角色）。
        _rd = DATA / "roles"
        if _rd.is_dir():
            _found = [q.name for q in sorted(_rd.iterdir())
                      if q.is_dir() and not q.name.startswith("_")
                      and (q / "char_data.json").is_file()]
            if _found:
                roles = _found
    roles = [r for r in roles if (DATA / "roles" / r).is_dir()]

    t0 = time.time()
    runs = []
    all_criteria = []
    all_failures = []

    for role in roles:
        rd = DATA / "roles" / role
        for script, label in ROLE_CHECKS:
            rc, out = _run(script, rd)
            crit, fails = _parse(out)
            runs.append({"scope": role, "script": script, "label": label,
                         "exit": rc, "criteria": len(crit), "failed": len(fails)})
            for c in crit:
                c["scope"] = role
                c["script"] = script
                all_criteria.append(c)
            for f in fails:
                f["scope"] = role
                f["script"] = script
                all_failures.append(f)

    for script, label in GLOBAL_CHECKS:
        rc, out = _run(script)
        crit, fails = _parse(out)
        runs.append({"scope": "global", "script": script, "label": label,
                     "exit": rc, "criteria": len(crit), "failed": len(fails)})
        for c in crit:
            c["scope"] = "global"
            c["script"] = script
            all_criteria.append(c)
        for f in fails:
            f["scope"] = "global"
            f["script"] = script
            all_failures.append(f)

    # 测试套件
    test_res = None
    if not a.fast:
        rc, out = _run("run_all_tests.py")
        # 输出的 JSON 是嵌套的（★ 每个分组一个块），★ 要取最后的 "total" 块
        m = re.search(r'"total":\s*\{[^}]*"pass":\s*(\d+)[^}]*"fail":\s*(\d+)[^}]*"skipped":\s*(\d+)', out, re.S)
        if m:
            test_res = {"exit": rc, "pass": int(m.group(1)),
                        "fail": int(m.group(2)), "skipped": int(m.group(3))}
        else:
            test_res = {"exit": rc, "pass": 0, "fail": 0, "skipped": 0}

    bad = [c for c in all_criteria if c["pct"] < 100.0]
    summary = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "roles": roles,
        "runs": runs,
        "criteria_total": len(all_criteria),
        "criteria_passed": len([c for c in all_criteria if c["pct"] >= 100.0]),
        "criteria_failed": len(bad),
        "failures": all_failures,
        "test_suite": test_res,
        "seconds": round(time.time() - t0, 1),
    }

    # JSON 产物
    (DATA / "health_check.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")

    # Markdown 报告
    L = []
    L.append("# 体检报告")
    L.append("")
    L.append("> 由 " + chr(96) + "poe2-kit/health_check.py" + chr(96) + " 生成于 "
             + summary["generated_at"] + "（耗时 " + str(summary["seconds"]) + " 秒）")
    L.append("")
    L.append("## 总览")
    L.append("")
    L.append("| 项 | 数 |")
    L.append("|---|---|")
    L.append("| 角色 | " + str(len(roles)) + "（" + "、".join(roles) + "）|")
    L.append("| 检查脚本 | " + str(len(runs)) + " |")
    L.append("| 判据条数 | " + str(summary["criteria_total"]) + " |")
    L.append("| 全过的判据 | " + str(summary["criteria_passed"]) + " |")
    L.append("| 有问题的判据 | " + str(summary["criteria_failed"]) + " |")
    if test_res:
        L.append("| 测试套件 | " + str(test_res["pass"]) + " pass / " + str(test_res["fail"])
                 + " fail / " + str(test_res["skipped"]) + " skipped |")
    L.append("")
    L.append("## 判据总表")
    L.append("")
    L.append("| 角色 | 判据 | 内容 | 通过 |")
    L.append("|---|---|---|---|")
    seen = set()
    for c in all_criteria:
        _k = (c["scope"], c["id"], c["name"])
        if _k in seen:
            continue
        seen.add(_k)
        _st = "全过" if c["pct"] >= 100.0 else ("**" + str(c["ok"]) + "/" + str(c["total"]) + "**")
        L.append("| " + c["scope"] + " | " + c["id"] + " | " + c["name"] + " | " + _st + " |")
    L.append("")
    if all_failures:
        L.append("## 问题明细")
        L.append("")
        for f in all_failures[:60]:
            L.append("### " + f["scope"] + " / " + f["id"] + " " + f["title"])
            L.append("")
            for _f in _FIELDS:
                if _f in f["fields"]:
                    L.append("- " + _f + "：" + f["fields"][_f])
            L.append("")
        if len(all_failures) > 60:
            L.append("（其余 " + str(len(all_failures) - 60) + " 条见 kit/data/health_check.json）")
            L.append("")
    else:
        L.append("## 问题明细")
        L.append("")
        L.append("无。全绿。")
        L.append("")
    L.append("## 各脚本执行情况")
    L.append("")
    L.append("| 范围 | 脚本 | 含义 | 退出码 | 判据数 | 失败数 |")
    L.append("|---|---|---|---|---|---|")
    for r in runs:
        L.append("| " + r["scope"] + " | " + chr(96) + r["script"] + chr(96) + " | " + r["label"]
                 + " | " + str(r["exit"]) + " | " + str(r["criteria"]) + " | " + str(r["failed"]) + " |")
    L.append("")

    _out = Path(a.out) if a.out else (ROOT / "poe2-dev" / "HEALTH-REPORT.md")
    _out.write_text(chr(10).join(L), encoding="utf-8")

    print("体检完成：判据 %d 条，全过 %d，有问题 %d，失败明细 %d 条"
          % (summary["criteria_total"], summary["criteria_passed"],
             summary["criteria_failed"], len(all_failures)))
    if test_res:
        print("测试套件：%d pass / %d fail / %d skipped"
              % (test_res["pass"], test_res["fail"], test_res["skipped"]))
    print("报告：%s" % _out)
    print("JSON：%s" % (DATA / "health_check.json"))
    for f in all_failures[:12]:
        print("  X " + f["scope"] + " " + f["id"] + " " + f["title"][:60])
    if len(all_failures) > 12:
        print("  ... 其余 " + str(len(all_failures) - 12) + " 条见报告")
    return 0 if (not bad and not all_failures and (not test_res or test_res["fail"] == 0)) else 1


if __name__ == "__main__":
    sys.exit(main())
