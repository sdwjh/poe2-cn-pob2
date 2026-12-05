#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""国服本地化文本 -> GGG 原版英文（词缀行 / 属性行）。

★ 为什么需要：
   国服 GGG 官方返回的物品文本是**本地化中文**，而且词缀带 `[Stat|中文]` 标记：
     "[Evasion|闪避]与[EnergyShield|能量护盾]提高 101%"
     "[Resistances|火焰抗性] +31%"
   而 PoB2 的 ModParser **只吃英文** -> 直接喂会被解析掉（词缀整条失效）。

★ 转换（**不猜、不推算**）：
   1. 词缀行：剥掉 `[Stat|中文]` 标记 -> 得到纯中文模板 -> 把数值换成 # ->
      查我们的词典（mod_templates_cn_en.json，3749 条）-> 英文模板 -> 把数值填回去
   2. 属性行：`[Stat|中文]: 223` -> 取 **| 前的英文 stat 名** -> "Evasion: 223"
      （属性行本来就是 stat 名 + 数值，与词典无关）

★ 查不到词典时：**原样返回中文并标记 unresolved**（不猜、不静默丢词缀）。

★ 用法：
    python poe2-kit/cn_text.py --affix "[Evasion|闪避]与[EnergyShield|能量护盾]提高 101%"
    python poe2-kit/cn_text.py --prop "[Evasion|闪避值]: 223"
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()

# ★ GGG 的标记形式：[Stat英文名|中文名]
_TAG = re.compile(r"\[([A-Za-z][A-Za-z0-9 _:/()\-]*)\|([^\]]+)\]")
_NUM = re.compile(r"(\d+(?:\.\d+)?)\s*%")
# ★ 不带 % 的数值（例："+104 [StunThreshold|晕眩阈值]"）—— 提取数值时兜底用
_NUM_PLAIN = re.compile(r"([+\-]?\s*\d+(?:\.\d+)?)\s*(?![%\w])")


def _stat_i18n():
    """stat id -> {en, cn}（8213 条，来源：PoB2 引擎的 TradeSiteStats.lua / _CN.lua 同一 id 对照）。

    ★ 这是**最权威**的映射：GGG 的 stat id 在两个文件里同位置，id 相同 -> 文案对应。
      比我们自己拼的词典更准（无歧义）。
    """
    try:
        return json.loads((DATA / "stat_i18n.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def _dict():
    try:
        return json.loads((DATA / "mod_templates_cn_en.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def strip_tags(text):
    """剥掉 [Stat|中文] 标记，只留中文部分。"""
    return _TAG.sub(lambda m: m.group(2), text or "")


def en_stat_names(text):
    """抽出 [Stat|中文] 里的英文 stat 名（按出现顺序）。"""
    return [m.group(1) for m in _TAG.finditer(text or "")]


def normalize_numbers(text):
    """把数值换成 #（词缀模板的占位）。百分比要保留 % 号。"""
    return _NUM.sub(lambda m: ("#%" if m.group(1) else "#"), text or "")


def fill_numbers(template, value):
    """把英文模板里的 # 换成数值。

    ★ 先替 "#%"（带单位的占位）-> 否则会变成 "101%%"。
    """
    v = str(value)
    tmpl = str(template)
    if "#%" in tmpl:
        num = v.rstrip("%").strip()
        return tmpl.replace("#%", num + "%")
    if "%" in tmpl and not v.endswith("%"):
        v = v + "%"
    return tmpl.replace("#", v)


def _norm(s):
    """归一化空白与数值占位（"# " 与 "#" 视为同一）。"""
    t = re.sub(r"\s+", " ", str(s or "")).strip()
    t = re.sub(r"([+\-])?\s*#\s*%", r"\1#%", t)
    t = re.sub(r"([+\-])?\s*#", r"\1#", t)
    return t


def affix_to_en(text, value=None, stat_hash=None):
    """词缀行 -> 英文。返回 (英文 or None, 说明)。

    ★ 匹配顺序：精确 -> 归一化精确 -> 包含匹配（词典键更长时取最贴近的）。
    """
    # ★★ 优先用 **stat id**（最准，无歧义）：
    #   国服 GGG 的 explicitMods[].hash -> stat_i18n.json ->
    #     1) 中文文案 -> 查我们的词典（GGG 原版措辞）
    #     2) 查不到 -> 直接用引擎的英文文案（PoB2 措辞，PoB2 自己能解析）
    if stat_hash:
        i18n = _stat_i18n()
        # ★ 国服 GGG 的 hash 带 "stat." 前缀（stat.explicit.stat_xxx），
        #   而引擎的表键没有（explicit.stat_xxx）-> 两种形态都试
        row = i18n.get(stat_hash) or i18n.get(str(stat_hash).split(".")[-2] + "." + str(stat_hash).split(".")[-1])
        if row:
            _v = value
            if _v is None:
                _m = _NUM.search(text or "")
                if _m:
                    _v = _m.group(1) + ("%" if "%" in _m.group(0) else "")
                else:
                    _m2 = _NUM_PLAIN.search(text or "")
                    if _m2:
                        _v = _m2.group(1).strip()
            cn_t = strip_tags(row.get("cn") or "")
            tmpl_cn = normalize_numbers(cn_t)
            d = _dict()
            hit = d.get(tmpl_cn) or d.get(_norm(tmpl_cn))
            if not hit:
                cands = [(len(k), v) for k, v in d.items()
                          if _norm(k) and (_norm(k) in _norm(tmpl_cn) or _norm(tmpl_cn) in _norm(k))]
                if cands:
                    cands.sort()
                    hit = cands[0][1]
            if hit:
                if "#" in hit:
                    if _v is None:
                        return None, "模板含数值占位但原句没数值：%s" % tmpl_cn
                    return fill_numbers(hit, _v), None
                return hit, None
            # ★ 词典没有 -> 用引擎英文文案（PoB2 措辞，保证 PoB2 能解析）
            en_t = row.get("en") or ""
            if "#" in en_t:
                if _v is None:
                    return None, "stat %s 含数值占位但原句没数值" % stat_hash
                return fill_numbers(en_t, _v), "用了 PoB2 措辞（词典未命中）"
            return en_t, None

    t = str(text or "").strip()
    if not t:
        return None, "空词缀"
    cn = strip_tags(t).strip()
    _m = _NUM.search(t)
    _v = value
    if _v is None and _m:
        _v = _m.group(1) + ("%" if "%" in _m.group(0) else "")
    tmpl_cn = normalize_numbers(cn)
    d = _dict()
    hit = d.get(tmpl_cn) or d.get(_norm(tmpl_cn))
    if not hit:
        # 包含匹配：词典键包含查询，或查询包含词典键（取文本最短的 = 最贴近）
        cands = [(len(k), k, v) for k, v in d.items()
                  if _norm(k) and (_norm(k) in _norm(tmpl_cn) or _norm(tmpl_cn) in _norm(k))]
        if cands:
            cands.sort()
            hit = cands[0][2]
    if not hit:
        return None, "词典未命中：%s" % tmpl_cn
    if "#" in hit:
        if _v is None:
            return None, "模板含数值占位但原句没数值：%s" % tmpl_cn
        return fill_numbers(hit, _v), None
    return hit, None


def prop_to_en(text):
    """属性行 -> 英文（取 | 前的 stat 名）。返回 (英文 or None, 说明)。"""
    t = str(text or "").strip()
    if not t:
        return None, "空属性"
    m = re.match(r"^\[([^\]|]+)\|([^\]]+)\]\s*:\s*(.+)$", t)
    if m:
        return "%s: %s" % (m.group(1).strip(), m.group(3).strip()), None
    m2 = re.match(r"^([^:\[]+)\s*:\s*(.+)$", t)
    if m2:
        return "%s: %s" % (m2.group(1).strip(), m2.group(2).strip()), None
    return None, "无法解析属性行：%s" % t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--affix", action="append", default=[], help="词缀行（中文）")
    ap.add_argument("--prop", action="append", default=[], help="属性行（中文）")
    a = ap.parse_args()
    bad = 0
    for x in a.affix:
        en, err = affix_to_en(x)
        print("词缀: %s" % (en if en else ("★ " + err)))
        if not en:
            bad += 1
    for x in a.prop:
        en, err = prop_to_en(x)
        print("属性: %s" % (en if en else ("★ " + err)))
        if not en:
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
