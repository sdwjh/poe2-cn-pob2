#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""辅助石加权排序：按当前技能的伤害构成给 statMap 的乘区加权。

★ 替代静态标签启发式：★ 标签只回答「能不能用」，★ 加权回答「在这套构筑下贡献大不大」。

三个数据来源（全部是 PoB2 / 国服原始数据，★ 不做数值推算）：

1. 乘区归类：★ 辅助石 statMap 的 mod 声明（Data/Skills/sup_*.lua）
   —— mod 的类型（Damage / PhysicalDamage / Speed / CritChance ...）、
   —— 乘区种类（MORE / INC / ADD / BASE）、
   —— 适用标记（第 4 参数的 ModFlag：Melee / Attack / Hit）、
   —— 条件（Condition / MultiplierThreshold / ActorCondition 的 var 名）。

2. 伤害构成：★ 该技能组自己的 skillTypes（pob2_output.json 的
   groupFacts[].activeSkill.skillTypes）——
   元素类型（Physical / Fire / Cold / Lightning / Chaos）、
   直接或持续（Hit / Dot）、近战投射法术（Melee / Projectile / Spell）。

3. 元素转换：★ 当前装备的「物理转元素」词缀（affix_index 的 phys_to_elem 族）
   —— 有转换时物理权重下调、对应元素上调。

排序分 = Σ(乘区基础权重 × 元素权重 × ModFlag 适用性)。
"""
import json
import os
import re
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


# ---------------------------------------------------------------- 乘区分类
# ★ 乘区基础权重：★ more 伤害与 added 点伤最直接，★ 暴击与攻速次之，
# ★ 异常（点燃/冰冻/感电）与范围再次，★ 其余（资源/防御类）最低。
ZONE_BASE = {
    "more_damage": 1.0,
    "added_damage": 0.85,
    "inc_damage": 0.6,
    "crit": 0.8,
    "speed": 0.6,
    "ailment": 0.45,
    "area": 0.5,
    "conversion": 0.7,
    "other": 0.15,
}

ELEMENTS = ("physical", "fire", "cold", "lightning", "chaos")

# ★ mod 类型 -> 乘区类别
_DMG_TOKENS = ("damage",)
_CRIT_TOKENS = ("crit",)
_AILMENT_TOKENS = ("ailment", "ignite", "freeze", "shock", "bleed", "chill")
_CONV_TOKENS = ("convert", "transmute", "gainas")


def mod_zone(mod):
    """一个 mod 声明 -> 乘区类别。

    ★ 判据全部来自 mod 自己的类型名与乘区种类。
    """
    _t = str(mod.get("type") or "")
    _k = str(mod.get("kind") or "").upper()
    _tl = _t.lower()
    if any(_x in _tl for _x in _CONV_TOKENS):
        return "conversion"
    if any(_x in _tl for _x in _CRIT_TOKENS):
        return "crit"
    if _t == "Speed":
        return "speed"
    if _t == "AreaOfEffect":
        return "area"
    if any(_x in _tl for _x in _AILMENT_TOKENS):
        return "ailment"
    if any(_x in _tl for _x in _DMG_TOKENS):
        if _k == "MORE":
            return "more_damage"
        if _k in ("ADD", "ADDBASE"):
            return "added_damage"
        if _k == "INC":
            return "inc_damage"
        return "other"
    return "other"


def mod_element(mod):
    """mod 的元素类型（★ 无元素则 None）。"""
    _t = str(mod.get("type") or "").lower()
    for _e in ELEMENTS:
        if _e in _t:
            return _e
    return None


def flag_applicability(mod, skill_types):
    """ModFlag 对当前技能的适用性（★ 0-1）。"""
    _f = mod.get("flag")
    if not _f:
        return 1.0
    _st = set(str(t).lower() for t in (skill_types or []))
    _fl = str(_f).lower()
    if _fl in ("melee", "attack", "hit", "spell", "projectile"):
        return 1.0 if _fl in _st else 0.1
    return 1.0


# ---------------------------------------------------------------- 伤害构成
def _group_facts(data_dir):
    try:
        j = json.loads((Path(data_dir) / "pob2_output.json").read_text(encoding="utf-8"))
    except Exception:
        return []
    return j.get("groupFacts") or []


def damage_profile(char, group_index, data_dir=None, pob2_group=None, skill_ref=None):
    """某个技能组的伤害构成（★ 全部来自 PoB2 输出与当前装备）。

    返回 {
      "skillTypes": [...], "elements": {物理: 权重...},
      "hitWeight": float, "dotWeight": float,
      "melee"/"projectile"/"spell"/"attack": 0/1,
      "conversion": {"physicalTo": "fire"|None},
      "source": "说明权重从哪来"
    }
    """
    _st = []
    _facts = _group_facts(data_dir) if data_dir else []
    if _facts:
        for _g in _facts:
            if _g.get("group") == pob2_group:
                _st = list(((_g.get("activeSkill") or {}).get("skillTypes")) or [])
                break
    if not _st:
        if skill_ref:
            _st = list(skill_tags(skill_ref).get("raw_tags") or [])
        else:
            _st = list(_skill_types_from_index(char, group_index))
    _stl = set(str(t).lower() for t in _st)

    # 元素：★ 技能标签里出现的元素类型
    _els = {}
    for _e in ELEMENTS:
        if _e in _stl:
            _els[_e] = 1.0
    # 元素转换：★ 当前装备的「物理转元素」词缀（★ 按原文读比例）
    _conv = _physical_conversion(char)
    if _conv and "physical" in _els:
        _p = float(_conv.get("pct") or 0.0)
        _els["physical"] = max(0.0, 1.0 - _p)
        if _conv.get("to"):
            _els.setdefault(_conv["to"], 0.0)
            _els[_conv["to"]] = _els.get(_conv["to"], 0.0) + _p
    if not _els:
        _els = {"physical": 1.0}
    _tot = sum(_els.values()) or 1.0
    for _k in list(_els):
        _els[_k] = round(_els[_k] / _tot, 4)

    return {
        "skillTypes": _st,
        "elements": _els,
        "hitWeight": 1.0 if ("hit" in _stl) else 0.0,
        "dotWeight": 1.0 if ("dot" in _stl or "damageover time" in _stl) else 0.0,
        "melee": "melee" in _stl,
        "projectile": "projectile" in _stl,
        "spell": "spell" in _stl,
        "attack": "attack" in _stl,
        "conversion": (_conv or {}),
        "source": ("元素来自该组 activeSkill.skillTypes；"
                   "转换来自当前装备的物理转元素词缀；"
                   "直接/持续来自 skillTypes 的 Hit/Dot"),
    }


from affix_families import skill_tags

def _skill_types_from_index(char, group_index):
    try:
        j = json.loads((DATA / "skill_index.json").read_text(encoding="utf-8"))
    except Exception:
        return []
    _skills = (char or {}).get("skills") or []
    if not (0 <= int(group_index) < len(_skills)):
        return []
    _nm = _skills[int(group_index)].get("typeLine")
    for _s in (j.get("skills") or {}).values():
        if _s.get("name") == _nm:
            return list(_s.get("types") or [])
    return []


def _physical_conversion(char):
    """当前装备的「物理转元素」词缀 -> {"to": 元素名, "pct": 比例}。

    ★ 词缀原文带比例（例："Gain 10% of Physical Damage as Fire"），
    ★ 所以按原文读比例，★ 不做「有转换就全转」的假设。
    ★ 没有转换则返回 None。
    """
    try:
        import affix_index as ai
    except Exception:
        return None
    _best = None
    for _e in (char or {}).get("equipment") or []:
        for _k in ("explicitMods", "implicitMods"):
            for _m in (_e.get(_k) or []):
                _d = _m.get("description") if isinstance(_m, dict) else None
                if not _d:
                    continue
                if "phys_to_elem" not in ai.classify_text(_d):
                    continue
                _t = str(_d).lower()
                _pct = None
                _mm = re.search(r"(\d+)\s*%", _t)
                if _mm:
                    _pct = int(_mm.group(1)) / 100.0
                _to = None
                for _el in ELEMENTS[1:]:
                    if _el in _t:
                        _to = _el
                        break
                if _to and (_best is None or (_pct or 0) > (_best.get("pct") or 0)):
                    _best = {"to": _to, "pct": _pct if _pct is not None else 0.0,
                             "text": str(_d)}
    return _best


def weighted_score(candidate, profile):
    """候选辅助石的加权排序分。

    返回 {"score": float, "zones": {乘区: 得分}, "detail": [...]}
    """
    _zones = {}
    _detail = []
    for _md in (candidate.get("modDetails") or []):
        _z = mod_zone(_md)
        _el = mod_element(_md)
        _app = flag_applicability(_md, (profile or {}).get("skillTypes"))
        _base = ZONE_BASE.get(_z, 0.15)
        if _el:
            _ew = (profile or {}).get("elements", {}).get(_el, 0.0)
        else:
            _ew = 1.0
        _c = _base * _ew * _app
        _zones[_z] = round(_zones.get(_z, 0.0) + _c, 4)
        _detail.append({"type": _md.get("type"), "kind": _md.get("kind"),
                        "flag": _md.get("flag"), "zone": _z, "element": _el,
                        "base": _base, "elementWeight": _ew,
                        "applicability": _app, "contribution": round(_c, 4),
                        "conditions": _md.get("conditions") or []})
    _score = round(sum(_zones.values()), 4)
    return {"score": _score, "zones": _zones, "detail": _detail}


def rank_by_weight(candidates, profile):
    """按加权分排序（★ 同分时按名称，★ 保证顺序稳定）。"""
    _scored = []
    for _c in candidates:
        _w = weighted_score(_c, profile)
        _row = dict(_c)
        _row["weightScore"] = _w["score"]
        _row["weightZones"] = _w["zones"]
        _row["weightDetail"] = _w["detail"]
        _scored.append(_row)
    _scored.sort(key=lambda r: (-(r.get("weightScore") or 0.0), r.get("name") or ""))
    return _scored


# ---------------------------------------------------------------- 同族预筛
def family_max_prescreen(candidates):
    """同族只留最高等级（★ 可选的激进预筛）。

    等级取名字末尾的罗马数字（I / II / III / IV / V），
    辅助石自身的等级字段由 support_enum 提供（level）。
    """
    _best = {}
    for _c in candidates:
        _fk = tuple(sorted(_c.get("gemFamily") or [])) or ("__solo__" + str(_c.get("name")),)
        _cur = _best.get(_fk)
        if _cur is None or (_c.get("level") or 0) > (_cur.get("level") or 0):
            _best[_fk] = _c
    _out = list(_best.values())
    _out.sort(key=lambda r: (-(r.get("weightScore") or 0.0), r.get("name") or ""))
    return _out


# ---------------------------------------------------------------- 条件映射
def config_condition_map(game_dir=None):
    """条件名 -> PoB2 配置项 var（★ 从 Modules/ConfigOptions.lua 解析）。

    ★ 配置项的形态是 { var = "momentumDamage", type = "check", ... }，
    ★ 它的 apply 里注入 modList:NewMod("Condition:Moved2m", ...)，
    ★ 所以条件名与配置项的对应关系可以**解析**出来，★ 不必手工维护。

    ★ 切分规则：★ 从一行 var = "X" 起，★ 到下一行 var = "Y" 之前，
    ★ 里面的所有 NewMod 都属于配置项 X。
    ★ （★ 不用 end 配对，★ 因为 apply 内部有嵌套的 end。）
    """
    _gd = Path(game_dir) if game_dir else (HERE.parent / "poe2-engine" / "PoE2Game")
    _p = Path(_gd) / "Modules" / "ConfigOptions.lua"
    try:
        _lines = _p.read_text(encoding="utf-8", errors="replace").replace(chr(13), "").split(chr(10))
    except Exception:
        return {}
    _out = {}
    _cur = None
    for _line in _lines:
        _vm = re.search(r'\bvar\s*=\s*"([A-Za-z0-9_]+)"', _line)
        if _vm:
            _cur = _vm.group(1)
            continue
        if _cur is None:
            continue
        for _kind, _cname in re.findall(r'NewMod\("(Condition|Multiplier|ActorCondition):([A-Za-z0-9_]+)"', _line):
            _out.setdefault(_kind + ":" + _cname, _cur)
    return _out


def condition_configs(candidate, cond_map=None):
    """候选的条件 -> 需要打开的 PoB2 配置项列表。

    返回 [{"condition": "Condition:Moved2m", "var": "momentumDamage", "type": "Condition"}]
    """
    _cm = cond_map if cond_map is not None else config_condition_map()
    _out = []
    for _md in (candidate.get("modDetails") or []):
        for _c in (_md.get("conditions") or []):
            _key = _c.get("type") + ":" + _c.get("var")
            _v = _cm.get(_key)
            if _v:
                _out.append({"condition": _key, "var": _v, "type": _c.get("type"),
                             "varName": _c.get("var")})
            else:
                _out.append({"condition": _key, "var": None, "type": _c.get("type"),
                             "varName": _c.get("var")})
    return _out
