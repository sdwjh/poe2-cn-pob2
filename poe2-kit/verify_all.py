#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""汇总验收：跑 G1~G4 四道闸门，输出 UTF-8 JSON 摘要 + 退出码

用法: python poe2/verify_all.py            # 跑全部闸门
      python poe2/verify_all.py --json     # 只输出 JSON
"""
import json, re, subprocess, sys
import _proc  # noqa: E402  (无弹窗子进程)
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable

GATES = [
    ("G1", "词典完整", "verify_lexicon.py", False),
    ("G2", "数据完整", "verify_data_complete.py", True),
    ("G3", "数值一致", "verify_mod_values.py", True),
    ("G4", "物品原值", "verify_items.py", True),
    # G5：输出无中文（PoB2 的计算引擎零中文支持）：
    #   ModParser.lua 里 0 个汉字、0 条 CJK 规则；唯一含中文的数据文件
    #   Data/TradeSiteStats_CN.lua 只用于交易站展示，不进计算。
    ("G5", "输出无中文", "check_no_cjk.py", True),
    # G6: 标识符落位（装备基底/技能宝石/辅助宝石/天赋节点/插槽物必须落在 PoB2 对应表里）
    ("G6", "标识符落位", "check_id_space.py", True),
    # G7: PoB 原生 build（.build XML）完整性 —— 以【产物】验收转换层。
    #   国际服角色在 poe.ninja 上就是这种文件；我们用 headless PoB2 导出同一形态，
    #   于是它是最贴近「PoB 原生」的验收物（面板数值会混入 PoB2 自身的模型问题，
    #   追那些是偏离核心）。
    ("G7", "PoB原生build", "check_build_xml.py", True),
    # G8: 国服 <-> 原版 对齐验收（三重硬条件 + 双路交叉验证）
    #   A 完备 —— GGG 清单里每个真实基础类型/传奇都有 CN<->EN 对照
    #            （GGG 已上线但 PoB2 未收录的 -> 仅警告，不算我们的缺口）
    #   B 唯一 —— 任一 CN 只对应一个 EN，反之亦然
    #   C 互证 —— 【顺序 join 路径】与【poe2db 爬取路径】两条独立路径一致率 >= 99%
    #            （这是正确性的真正证明：两条路都不依赖对方的结论）
    ("G8", "原版对齐互证", "verify_alignment.py", True),
    # G9: 市场权威 —— 用【国服 GGG 官方 trade2 数据（realm=poe2）】校验词典。
    #   官方 items 是 PoE2 基底权威（可揪出 1 代遗留）；官方 stats 是 stat id 权威
    #   （可发现版本更新后的新词缀）。无快照时降级跳过，不阻塞离线验收。
    ("G9", "市场权威", "verify_market.py", True),
]


def parse(txt):
    """从闸门输出里抽出 (标签, 数字, 百分比) 与通过标志；
    并收集机器可读清单行（##EXCLUDES## / ##DECLARED## -> intentionally_excluded / declared_not_modeled）。
    清单不参与 allPass 判定：清单里的项不计入失败，但清单本身输出供核对。"""
    out = {"items": [], "pass": None, "lists": {}}
    for l in txt.splitlines():
        m = re.match(r"##(EXCLUDES|DECLARED)## (.+)", l)
        if m:
            try:
                out["lists"][m.group(1).lower()] = json.loads(m.group(2))
            except Exception:
                pass
            continue
        m = re.search(r"\[([A-Z0-9]+)\]\s+(.+?):\s*(\d+)/(\d+)\s*=\s*([\d.]+)%", l)
        if m:
            out["items"].append({"tag": m.group(1), "label": m.group(2).strip(),
                                 "ok": int(m.group(3)), "total": int(m.group(4)),
                                 "pct": float(m.group(5)),
                                 "pass": int(m.group(3)) == int(m.group(4))})
            continue
        m = re.search(r"(\d+)\s*/\s*(\d+)\s*=\s*([\d.]+)%", l)
        if m:
            out["items"].append({"tag": "", "label": l.strip()[:60],
                                 "ok": int(m.group(1)), "total": int(m.group(2)),
                                 "pct": float(m.group(3)),
                                 "pass": int(m.group(1)) == int(m.group(2))})
            continue
        if "\u9a8c\u6536\u901a\u8fc7" in l or "\u4e00\u81f4 " in l:
            out["pass"] = True
    if out["pass"] is None:
        out["pass"] = ("\u9a8c\u6536\u901a\u8fc7" in txt) or ("\u4e00\u81f4" in txt)
    return out


def main():
    # 支持 --data-dir <dir>：让四道闸门能验证**任意角色**的产物目录（不只当前角色）。
    # 多角色场景（对比 / 批量分析）需要每个角色都有自己完整的闸门产物。
    argv = sys.argv[1:]
    data_dir = HERE / "data"
    extra = []
    if "--data-dir" in argv:
        i = argv.index("--data-dir")
        if i + 1 < len(argv):
            data_dir = Path(argv[i + 1]).resolve()
            extra = ["--data-dir", str(data_dir)]
    results = []
    allpass = True
    for gid, name, script, must in GATES:
        r = _proc.run([PY, str(HERE / script)] + extra, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", cwd=str(ROOT))
        p = parse(r.stdout or "")
        ok = (r.returncode == 0)
        allpass = allpass and (ok or not must)
        entry = {"gate": gid, "name": name, "script": script,
                 "exit": r.returncode, "pass": ok, "items": p["items"]}
        if "excludes" in p["lists"]:
            entry["intentionally_excluded"] = p["lists"]["excludes"]
        if "declared" in p["lists"]:
            entry["declared_not_modeled"] = p["lists"]["declared"]
        results.append(entry)
        print("%-3s %-10s exit=%d  %s" % (gid, name, r.returncode,
                                         "OK" if ok else "X"), flush=True)
        for it in p["items"]:
            print("      %-4s %-26s %d/%d = %.1f%%" % (it["tag"], it["label"][:26],
                                                    it["ok"], it["total"], it["pct"]))
        if "intentionally_excluded" in entry:
            print("      intentionally_excluded: %d 项（不计入失败，供核对）" % len(entry["intentionally_excluded"]))
        if "declared_not_modeled" in entry:
            print("      declared_not_modeled: %d 项（不计入失败，供核对）" % len(entry["declared_not_modeled"]))
    summary = {"gates": results, "allPass": allpass, "data_dir": str(data_dir)}
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "verify_all.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print("")
    print("汇总 -> %s" % (data_dir / "verify_all.json"))
    return 0 if allpass else 1


if __name__ == "__main__":
    sys.exit(main())
