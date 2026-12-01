#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""升级检查清单：PoB2 升级（0.5.x -> 1.0）后，一条命令列出"哪些结论需要复查"。

为什么需要它：本项目的可信度建立在"结论都能指到引擎出处"上 ——
  规则文档带行号、护栏校验措辞存在性、grounding 查机制建模状态。
引擎一升级，这些出处就可能漂移。这份清单把"该复查什么、怎么查"变成机器可跑的，
而不是靠人记得。

用法：
    python poe2-kit/upgrade_check.py            # 打印复查清单 + 各项当前状态
    python poe2-kit/upgrade_check.py --json     # 机器可读输出（给 CI/脚本用）

退出码：全部通过 0；有任何项失败 1（CI 可用）。
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
import engine_path
ENGINE = engine_path.find_engine()


def check_rules_refs():
    """规则文档里的行号引用是否仍有效。"""
    import check_rules_refs as cr
    doc = ROOT / "poe2-dev" / "POE2-RULES.md"
    if not doc.is_file():
        return {"name": "规则文档行号", "ok": False, "detail": "缺少 poe2-dev/POE2-RULES.md"}
    if ENGINE is None or not ENGINE.is_dir():
        return {"name": "规则文档行号", "ok": True, "skipped": True,
                "detail": "无 PoB2 引擎目录，跳过（CI 环境）"}
    txt = doc.read_text(encoding="utf-8")
    refs = re.findall(r"([A-Za-z]+\.lua):(\d+)", txt)
    cache = {}
    bad = []
    for fname, lineno in refs:
        lines = None
        for rel in ("Modules" + __import__("os").sep + fname, "Data" + __import__("os").sep + fname):
            if rel not in cache:
                p = ENGINE / rel
                try:
                    cache[rel] = p.read_text(encoding="utf-8", errors="replace").split("\n")
                except Exception:
                    cache[rel] = None
            if cache[rel]:
                lines = cache[rel]
                break
        if not lines:
            bad.append("%s（文件缺失）" % fname)
        elif not (lines[int(lineno) - 1] or "").strip():
            bad.append("%s:%s（该行为空）" % (fname, lineno))
    return {"name": "规则文档行号", "ok": not bad,
            "detail": ("%d 处引用全部有效" % len(refs)) if not bad else ("失效: " + "; ".join(bad[:6]))}


def check_guardrails():
    """手写映射的英文目标是否仍在 GGG 数据里、且无 PoE1 术语混入。"""
    try:
        import guardrails
    except Exception as e:
        return {"name": "护栏（措辞/术语）", "ok": False, "detail": "guardrails 不可用: %s" % e}
    r = guardrails.check()
    v = r.get("violations") or []
    return {"name": "护栏（措辞/术语）", "ok": r.get("ok"),
            "detail": ("%d 条手写映射均合规" % r.get("checked", 0)) if r.get("ok")
                     else ("; ".join(x.get("detail", "") for x in v[:4]))}


def check_lexicon():
    """词典对 GGG 的覆盖率（G1 闸门）。无引擎数据时跳过（GGG 清单在引擎里）。"""
    p = HERE / "verify_lexicon.py"
    if not p.is_file():
        return {"name": "词典完整性", "ok": False, "detail": "缺少 verify_lexicon.py"}
    if ENGINE is None or not ENGINE.is_dir():
        return {"name": "词典完整性", "ok": True, "skipped": True,
                "detail": "无 PoB2 引擎数据（GGG 清单在引擎里），跳过"}
    try:
        import io
        import contextlib
        import verify_lexicon
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = verify_lexicon.main()
        return {"name": "词典完整性", "ok": rc == 0, "detail": "verify_lexicon exit=%s" % rc}
    except SystemExit as e:
        return {"name": "词典完整性", "ok": (e.code == 0), "detail": "verify_lexicon exit=%s" % e.code}
    except Exception as e:
        return {"name": "词典完整性", "ok": False, "detail": str(e)[:160]}


def check_not_modeled():
    """PoB2 未建模清单：能否加载 + 是否记录了引擎版本（版本变了才需要复查）。

    这里只做"清单本身是否可用"的检查（可加载、声明了 pob2_version）；
    逐条机制是否仍成立要用 ground.py 人工/脚本复查 —— 那是引擎相关的人工判断，
    本工具不假装能自动判定。
    """
    try:
        import pob2_not_modeled
    except Exception as e:
        return {"name": "未建模清单", "ok": False, "detail": "pob2_not_modeled 不可用: %s" % str(e)[:120]}
    try:
        d = pob2_not_modeled.load_declarations(HERE)
    except Exception as e:
        return {"name": "未建模清单", "ok": False, "detail": "加载声明失败: %s" % str(e)[:120]}
    entries = d.get("entries") or []
    ver = d.get("pob2_version")
    if not entries:
        return {"name": "未建模清单", "ok": True, "detail": "清单为空（无需复查）"}
    if not ver:
        return {"name": "未建模清单", "ok": False,
                "detail": "%d 条声明但未记录 pob2_version —— 升级后无法判断清单是否过期" % len(entries)}
    return {"name": "未建模清单", "ok": True,
            "detail": "%d 条声明，pob2_version=%s（升级后需逐条用 ground.py 复查）"
                      % (len(entries), ver)}


def check_engine_files():
    """引擎数据文件是否还在（升级改名/移动的情况）。"""
    want = ["Data/Misc.lua", "Data/ModCache.lua", "Modules/CalcDefence.lua",
            "Modules/CalcSetup.lua", "Modules/Calcs.lua", "Modules/ModParser.lua"]
    if ENGINE is None or not ENGINE.is_dir():
        return {"name": "引擎文件位置", "ok": True, "skipped": True, "detail": "无引擎目录，跳过"}
    missing = [w for w in want if not (ENGINE / w).is_file()]
    return {"name": "引擎文件位置", "ok": not missing,
            "detail": "全部在位" if not missing else ("缺失: " + ", ".join(missing))}


CHECKS = [check_engine_files, check_rules_refs, check_guardrails, check_lexicon, check_not_modeled]


def main():
    results = []
    for fn in CHECKS:
        try:
            results.append(fn())
        except Exception as e:
            results.append({"name": fn.__name__, "ok": False, "detail": "检查器异常: %s" % str(e)[:140]})
    as_json = "--json" in sys.argv
    if as_json:
        print(json.dumps({"results": results,
                          "ok": all(r.get("ok") for r in results)},
                         ensure_ascii=False, indent=1))
    else:
        print("=" * 74)
        print("升级检查清单（PoB2 版本升级后跑这个）")
        print("=" * 74)
        for r in results:
            tag = "OK  " if r.get("ok") else ("SKIP" if r.get("skipped") else "FAIL")
            print("[%s] %-18s %s" % (tag, r.get("name"), r.get("detail")))
        print("-" * 74)
        print("结论: %s" % ("全部通过" if all(r.get("ok") for r in results) else "有项需要处理（见上）"))
        print()
        print("升级后还要人工确认的（本工具查不了的）：")
        print("  1) 关键机制的建模状态: python poe2-kit/ground.py \"<机制英文名>\"")
        print("  2) 新增/删除的 GGG 词缀是否需要补词典（用开发工作树的 build_lexicon.py）")
        print("  3) 报告里的口径提示是否仍成立（尤其跨武器组 / 预留优先占灵力）")
    return 0 if all(r.get("ok") for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
