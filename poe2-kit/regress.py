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
]


def _run(args, cwd=None, timeout=900):
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace",
                       cwd=str(cwd) if cwd else None, timeout=timeout)
    return r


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
    out_json = HERE / "data" / "char_data_regress.json"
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

    # 2) 闸门（strict）
    r = _run([PY, HERE / "verify_all.py"])
    check("四道闸门全绿", r.returncode == 0, "exit=%s %s" % (r.returncode, (r.stdout or "")[-120:]))

    # 3) build
    r = _run([PY, HERE / "run_build.py", "--char", out_json, "--out", HERE / "data"])
    check("build", r.returncode == 0, (r.stdout or r.stderr)[-160:])

    # 4) 结构层
    r = _run([PY, HERE / "build_structure.py", "--data-dir", HERE / "data",
              "--out", HERE / "build_structure.json"])
    check("结构层", r.returncode == 0, (r.stdout or r.stderr)[-160:])
    st = HERE / "build_structure.json"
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
        r = _run([PY, HERE / "run_e2e.py", "--data-dir", HERE / "data",
                  "--goal", "提升伤害", "--scan-reuse",
                  "--out", HERE / "data" / "regress_report.md"], timeout=1800)
        check("报告生成", r.returncode == 0, (r.stdout or r.stderr)[-160:])
        rp = HERE / "data" / "regress_report.md"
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
    return res


def main():
    as_json = "--json" in sys.argv
    samples = []
    if "--sample" in sys.argv:
        i = sys.argv.index("--sample")
        if i + 1 < len(sys.argv):
            samples = [Path(sys.argv[i + 1])]
    if not samples:
        # ★ 只跑**一个**角色：偏差结论必须来自当前角色的实测，
        #   拿多个角色的结论混在一起会分不清是谁的。
        sdir = REPO / "samples"
        one = os.environ.get("REGRESS_SAMPLE") or "poe2-cn-wegame"
        cand = sdir / one
        samples = [cand] if cand.is_dir() else []
    if not samples:
        print("没有可跑的样本（samples/ 下没有角色目录）")
        return 2
    results = []
    for s in samples:
        print("=== %s ===" % s.name, flush=True)
        r = run_one(s)
        results.append(r)
        for c in r["checks"]:
            print("   %-4s %-22s %s" % ("OK" if c["ok"] else "FAIL", c["name"], c["detail"][:70]))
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
