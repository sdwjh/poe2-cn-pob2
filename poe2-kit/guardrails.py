#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""护栏：防止 PoE1 的东西混进这个 PoE2 专用工具（思路参考 pob4agents 的 guardrails/，方向相反）。

两个游戏机制高度相似，手写映射/词典/注释里很容易串进 PoE1 术语，或直接编造一条
GGG 没写过的措辞 —— 后者更危险：PoB2 解析不了就静默丢弃，表现为"数值莫名不对"。

规则：
  R1 GGG 措辞落地：mod_translator.FALLBACKS 里每条映射的**英文目标**必须在
     PoB2 的 GGG 数据（Data/ModCache.lua / ModItem.lua / ModRunes.lua / ModScalability.lua）
     或 ModParser 的规则里真实存在（取英文关键词骨架做子串匹配，忽略大小写）。
     找不到 = 措辞是编的，或是从 PoE1 抄来的 -> 违规。
  R2 PoE1 术语隔离：映射的英文目标（与词典表）不得含 PoE1 专属术语
     （Endurance Charge / Hatred / Divinity / Martial Tempo / Hit Rate / Awakened ... 等）。

无 PoB2 引擎数据时（CI 环境）：R2 照跑，R1 降级为"跳过"并明确标注，
不把"没引擎"当成违规（不误伤合法内容 —— 与 pob4agents 同一原则）。
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
import engine_path
ENGINE_DATA = engine_path.engine_data()
ENGINE_MODULES = engine_path.engine_modules()

# R2：PoE1 专属术语（保守清单：只列确定不在 PoE2 的；机制名/传奇名）
POE1_TERMS_EN = [
    "Endurance Charge", "Hatred", "Divinity", "Martial Tempo", "Hit Rate",
    "Defiant Exarch", "Eater of Worlds", "Queen of the Forest", "Headhunter",
    "Inquisitor", "Windripper", "Vaal Haste", "Vaal Storm", "Vaal Cyclone",
    "Awakened Support Gem", "Awakened Skill Gem", "Tincture", "Harvest",
    "Incursion", "Blight", "Essence of",
]
POE1_TERMS_ZH = ["耐力球", "憎恨", "神性"]

# R1：GGG 词缀数据与 ModParser 规则
_GGG_FILES = ["ModCache.lua", "ModItem.lua", "ModRunes.lua", "ModScalability.lua", "ModItemExclusive.lua"]
_PARSER_FILES = ["ModParser.lua"]


def _load_engine_text():
    """读 PoB2 的 GGG 词缀数据 + ModParser 规则文本（找不到就返回 None）。"""
    if ENGINE_DATA is None or not ENGINE_DATA.is_dir():
        return None
    chunks = []
    for f in _GGG_FILES:
        p = ENGINE_DATA / f
        if p.is_file():
            chunks.append(p.read_text(encoding="utf-8", errors="replace").lower())
    for f in _PARSER_FILES:
        if ENGINE_MODULES is None:
            break
        p = ENGINE_MODULES / f
        if p.is_file():
            chunks.append(p.read_text(encoding="utf-8", errors="replace").lower())
    return "\n".join(chunks) if chunks else None


def _keyword_skeleton(en):
    """从英文模板里取"关键词骨架"：去掉数字/占位/标点后最长的连续英文词组。"""
    t = re.sub(r"\{[Nn]\d*\}", " ", en)
    t = re.sub(r"%\d*|\d+", " ", t)
    words = re.findall(r"[A-Za-z][A-Za-z'\-]{2,}", t)
    if not words:
        return ""
    # 取最长连续词组（按空格切）
    groups = re.split(r"[^A-Za-z'\-]+", t)
    groups = [g.strip() for g in groups if g.strip()]
    return max(groups, key=len) if groups else ""


def _fallback_targets():
    """取 FALLBACKS 里所有英文目标（替换模板）。"""
    import mod_translator as mt
    out = []
    for _pat, _rep in mt.FALLBACKS:
        out.append((_pat, _rep))
    return out


def check(entries=None):
    """跑护栏检查。返回 {ok, violations:[{rule_id, where, detail, remediation}], skipped:[...]}"""
    violations = []
    skipped = []
    engine = _load_engine_text()
    if engine is None:
        skipped.append({"rule_id": "R1_GGG_WORDING",
                       "reason": "未找到 PoB2 引擎数据（poe2-engine/PoE2Game），跳过 GGG 措辞落地校验"})
    for pat, rep in (entries if entries is not None else _fallback_targets()):
        skeleton = _keyword_skeleton(rep)
        if engine is not None and skeleton:
            if skeleton.lower() not in engine:
                violations.append({
                    "rule_id": "R1_GGG_WORDING",
                    "where": "mod_translator.FALLBACKS",
                    "detail": "英文目标「%s」的关键词骨架「%s」在 PoB2 的 GGG 数据/ModParser 里找不到" % (rep, skeleton),
                    "remediation": "核对 PoB2 Data/ModCache.lua 等 GGG 数据里的原版措辞并写明行号；"
                                   "找不到原版措辞就不要加这条映射（宁可缺，不可错）"})
        low = rep.lower()
        for t in POE1_TERMS_EN:
            if t.lower() in low:
                violations.append({
                    "rule_id": "R2_POE1_TERMS",
                    "where": "mod_translator.FALLBACKS",
                    "detail": "英文目标含 PoE1 专属术语「%s」: %s" % (t, rep),
                    "remediation": "这是 PoE2 专用工具：改用 PoB2 数据里 PoE2 的原版措辞"})
        for t in POE1_TERMS_ZH:
            if t in pat:
                violations.append({
                    "rule_id": "R2_POE1_TERMS",
                    "where": "mod_translator.FALLBACKS",
                    "detail": "中文源含 PoE1 专属术语「%s」: %s" % (t, pat),
                    "remediation": "确认这条国服词缀不是 PoE1 机制的同名物；是则剔除"})
    return {"ok": not violations, "violations": violations, "skipped": skipped,
            "checked": len(_fallback_targets())}


def self_test():
    """自证：每条规则都必须仍会触发（否则护栏是空转）。

    - 造一条 GGG 数据里不存在的英文措辞 -> R1 应拦下（需要引擎数据）
    - 造一条含 PoE1 术语的英文目标 -> R2 应拦下
    - 造一条含 PoE1 术语的中文源 -> R2 应拦下

    无引擎数据时（CI 环境）：R1 依赖 GGG 数据，无法在本地触发 -> 记为 skipped，
    不判失败；R2 不依赖引擎，必须仍会触发。
    """
    import json
    cases = [
        ("R1", [(r"^随便什么$", "{N}% increased Nonexistent Nonsense Stat")]),
        ("R2", [(r"^x$", "{N}% increased Endurance Charge")]),
        ("R2", [(r"^耐力球加成$", "{N}% increased Mana")]),
    ]
    failed = []
    skipped = []
    for rule_id, entries in cases:
        r = check(entries=entries)
        triggered = any(v["rule_id"].startswith(rule_id) for v in r["violations"])
        if triggered:
            continue
        if rule_id == "R1" and any(s.get("rule_id") == "R1_GGG_WORDING" for s in (r.get("skipped") or [])):
            skipped.append(rule_id)
            continue
        failed.append(rule_id)
    return {"ok": not failed, "failed_rules": failed, "skipped_rules": skipped,
            "note": "全部可验证的规则都应仍会触发（空转的护栏等于没有护栏）；"
                    "R1 需要 PoB2 引擎数据，无引擎时记为 skipped"}


def main():
    import json
    if "--self-test" in sys.argv:
        r = self_test()
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if r["ok"] else 1
    r = check()
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
