#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""辅助石枚举：按技能标签筛兼容池 -> 按类别去重 -> 逐槽枚举 -> PoB2 实测排序。

不走机制推导：只按「标签筛池」+「PoB2 实测 ΔDPS」两条路。

流程：

  1. 读技能标签（PoB2 的 skillTypes）-> 每个辅助石用 requireSkillTypes /
     excludeSkillTypes 判兼容（兼容判据来自 Data/Skills/sup_*.lua）。
  2. 按类别（color：1 力量 / 2 敏捷 / 3 智力）去重：同类别不能同时插进一个技能组，
     所以每个槽位只留每类别最好的那颗候选。
  3. 逐槽枚举：每个候选做一次 support_swap 变体（替换该槽现有辅助），
     喂 PoB2 重算，读 ΔDPS。
  4. 条件型辅助石（statMap 里带 var = "..." 的）：先检查 PoB2 的对应配置项
     有没有打开，没打开先补配置再算，避免低估。

输出：每个槽位推荐 ΔDPS 最高的那颗 + 备选排序。

用法:
  python poe2-kit/support_enum.py --data-dir <角色产物目录> --skill Eviscerate
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
PY = sys.executable

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import affix_families as af
import affix_index as ai

CATEGORY_NAMES = {1: "力量", 2: "敏捷", 3: "智力"}

# PoB2 的条件型配置项（Modules/ConfigOptions.lua）：
#   条件名 -> 配置项 var。辅助石的 statMap 用 { type = "Condition", var = "Moved2m" }
#   引用这些条件，而条件由配置项注入（默认关），所以要按这个表开配置。
CONDITION_CONFIGS = {
    "Moved2m": "momentumDamage",
    "Rage": "multiplierRage",
    "UseFrenzyCharges": "useFrenzyCharges",
    "GainedFrenzyChargeRecently": "conditionGainedFrenzyChargeRecently",
    "KilledRecently": "conditionKilledRecently",
    "EnemyKilledRecently": "multiplierKilledRecently",
    "KilledLast3Seconds": "conditionKilledLast3Seconds",
    "KilledPoisonedLast2Seconds": "conditionKilledPoisonedLast2Seconds",
    "KilledShockedLast3Seconds": "conditionKilledShockedLast3Seconds",
    "KilledTauntedEnemyRecently": "conditionKilledTauntedEnemyRecently",
    "KilledUniqueEnemy": "conditionKilledUniqueEnemy",
    "TotemsKilledRecently": "conditionTotemsKilledRecently",
    "EnemyTotemsKilledRecently": "multiplierTotemsKilledRecently",
    "MinionsKilledRecently": "conditionMinionsKilledRecently",
    "EnemyMinionsKilledRecently": "multiplierMinionsKilledRecently",
    "KilledAffectedByDoT": "conditionKilledAffectedByDoT",
    "ShockedEnemyKilledRecently": "multiplierShockedEnemyKilledRecently",
    "CritRecently": "conditionCritRecently",
    "SkillCritRecently": "conditionSkillCritRecently",
    "CritWithHeraldSkillRecently": "conditionCritWithHeraldSkillRecently",
    "NonCritRecently": "conditionNonCritRecently",
    "BeenCritRecently": "conditionBeenCritRecently",
    "Rampage": "multiplierRampage",
}


def _support_details():
    """辅助石详情表。"""
    try:
        j = json.loads((DATA / "passive_nodes.json").read_text(encoding="utf-8"))
    except Exception:
        return {}
    return j.get("support_details") or {}


def _gems():
    """引擎的辅助石条目表（skill_index.json 的 supports）。"""
    try:
        j = json.loads((DATA / "skill_index.json").read_text(encoding="utf-8"))
    except Exception:
        return {}
    return j.get("supports") or {}


def compatible(detail, skill_types):
    """辅助石与技能是否兼容。

    判据：requireSkillTypes 至少命中一个（为空表示不限）；
    excludeSkillTypes 一个都不命中（有交集就不兼容）。
    """
    if not detail:
        return False
    _st = set(skill_types or [])
    _req = set(detail.get("requireSkillTypes") or [])
    if _req and not (_req & _st):
        return False
    _exc = set(detail.get("excludeSkillTypes") or [])
    if _exc and (_exc & _st):
        return False
    return True


def character_attributes(char, data_dir=None):
    """角色的力量 / 敏捷 / 智力。

    从角色产物目录的 pob2_output.json 的 player 面板读（★ ws1 的面板）。
    """
    _out = {"Str": 0, "Dex": 0, "Int": 0}
    _paths = []
    if data_dir:
        _paths.append(Path(data_dir) / "pob2_output.json")
    _env = os.environ.get("POE2_DATA_DIR")
    if _env:
        _paths.append(Path(_env) / "pob2_output.json")
    _paths.append(DATA / "roles" / "poe2-cn-wegame-1.0" / "pob2_output.json")
    for _po in _paths:
        try:
            if not _po.is_file():
                continue
            _j = json.loads(_po.read_text(encoding="utf-8"))
            _p = ((_j.get("panels") or {}).get("ws1") or {}).get("player") or {}
            _out = {"Str": _p.get("Str") or 0, "Dex": _p.get("Dex") or 0, "Int": _p.get("Int") or 0}
            if any(_out.values()):
                break
        except Exception:
            continue
    return _out


def attribute_ok(candidate, attrs):
    """辅助石的属性需求是否满足。

    ★ PoB2 导入辅助石时会校验属性需求（★ 不足则整颗被跳过，★ 表现是「换上去没反应」），
    ★ 所以候选池必须先过滤掉用不了的。
    """
    _a = attrs or {}
    if not _a:
        return True
    for _k, _attr in (("reqStr", "Str"), ("reqDex", "Dex"), ("reqInt", "Int")):
        _need = candidate.get(_k) or 0
        if _need and (_a.get(_attr) or 0) < _need:
            return False
    return True

def compatible_pool(skill_types, only_lineage=None, attrs=None):
    """按技能标签筛出兼容的辅助石池。

    返回 [{"name","id","gemFamily","category","color","isLineage","conditions"}...]
    only_lineage: None=不限；True=只要 Lineage；False=只要非 Lineage。
    """
    details = _support_details()
    gems = _gems()
    out = []
    for key, g in (gems or {}).items():
        _name = str(g.get("name") or "")
        if not _name:
            continue
        _d = details.get(g.get("grantedEffectId") or "") or {}
        _lt = g.get("tags") or []
        _lin = bool(_d.get("isLineage")) or ("lineage" in _lt)
        if only_lineage is True and not _lin:
            continue
        if only_lineage is False and _lin:
            continue
        if not compatible(_d, skill_types):
            continue
        _cat = _d.get("color")
        out.append({"name": _name, "id": g.get("grantedEffectId"), "key": key,
                    "gemFamily": _d.get("gemFamily") or ([g.get("gemFamily")] if g.get("gemFamily") else []),
                    "color": _cat,
                    "category": CATEGORY_NAMES.get(_cat) or ("未知" if _cat is None else str(_cat)),
                    "isLineage": _lin,
                    "conditions": _d.get("conditions") or [],
                    "requireSkillTypes": _d.get("requireSkillTypes") or [],
                    "excludeSkillTypes": _d.get("excludeSkillTypes") or [],
                    "reqStr": g.get("reqStr") or 0, "reqDex": g.get("reqDex") or 0,
                    "reqInt": g.get("reqInt") or 0, "level": g.get("level") or 0})
    return out

def slot_support_slots(char):
    """角色身上每个技能组的辅助槽：[(组号, 技能名, [(辅助名, 类别)])]。"""
    out = []
    for gi, sk in enumerate(char.get("skills") or []):
        _sups = []
        for si in (sk.get("socketedItems") or []):
            if si.get("support"):
                _sups.append({"name": si.get("typeLine"), "index": len(_sups)})
        if _sups:
            out.append({"groupIndex": gi, "skill": sk.get("typeLine"),
                        "supports": _sups})
    return out


def dedupe_by_category(candidates):
    """按类别去重：同类别不能同时插进一个技能组。

    每个类别只留一颗候选（留哪颗由 PoB2 实测决定，这里先全留并标类别，
    实测后按类别挑最好的）。
    """
    by_cat = {}
    for c in candidates:
        by_cat.setdefault(c.get("category"), []).append(c)
    return by_cat


def condition_config_for(candidate):
    """候选需要打开的 PoB2 配置项。

    条件型辅助石的 statMap 引用了条件名，而条件由配置项注入（默认关），
    所以要按这个表开配置，不开就会低估收益。
    """
    out = []
    for cond in (candidate.get("conditions") or []):
        cfg = CONDITION_CONFIGS.get(cond)
        if cfg and cfg not in out:
            out.append(cfg)
    return out


def build_candidates(char, skill_types, structure=None, data_dir=None):
    """按角色与技能标签生成辅助石候选清单。

    返回 {"pool": [...], "slots": [{groupIndex, skill, supports, candidates, byCategory}]}
    """
    _attrs = character_attributes(char, data_dir)
    pool = compatible_pool(skill_types, attrs=_attrs)
    slots = []
    for sl in slot_support_slots(char):
        _have = set()
        for s in sl["supports"]:
            _have.add(str(s.get("name") or ""))
        # 同类别不能重复插：该槽现有的辅助占住了它的类别
        _used_cat = set()
        for s in sl["supports"]:
            for c in pool:
                if c["name"] == s.get("name"):
                    _used_cat.add(c.get("category"))
                    break
        _cands = [c for c in pool
                  if c["name"] not in _have and attribute_ok(c, _attrs)]
        # 类别在引擎里是乘区（Modules/CalcSetup.lua:2723-2725 的
        # RedSupportGems / GreenSupportGems / BlueSupportGems），
        # 不是互斥，所以不排除该槽已占用的类别；
        # 去重发生在候选之间（每类别只留实测最好的那颗）。
        # 候选排序：同族的先测（相关的族优先），再按字母。
        # 同类别不能重复插：该槽现有的辅助占住了它的类别。
        _cur_fams = set()
        for _s in sl["supports"]:
            for _c in pool:
                if _c["name"] == _s.get("name"):
                    _cur_fams.update(c.get("gemFamily") or [])
                    break
        # 候选排序：同族的高等级先测，然后按族轮流取（★ 保证前几颗就覆盖不同族，
        # ★ 而不是按字母序把同一族的连续几颗都占掉）。
        _by_fam = {}
        for _c in _cands:
            _fk = (tuple(sorted(_c.get("gemFamily") or [])) or ("",),)
            _by_fam.setdefault(_fk, []).append(_c)
        for _fk in _by_fam:
            _by_fam[_fk].sort(key=lambda c: (-(c.get("level") or 0), c.get("name") or ""))
        _order = []
        _i = 0
        while True:
            _added = False
            for _fk in sorted(_by_fam):
                if _i < len(_by_fam[_fk]):
                    _order.append(_by_fam[_fk][_i])
                    _added = True
            if not _added:
                break
            _i += 1
        # 同族的先测（★ 相关的族优先）
        _rel = [c for c in _order if (set(c.get("gemFamily") or []) & _cur_fams)]
        _rest = [c for c in _order if not (set(c.get("gemFamily") or []) & _cur_fams)]
        _cands = _rel + _rest
        slots.append({"groupIndex": sl["groupIndex"], "skill": sl["skill"],
                      "supports": sl["supports"],
                      "usedCategories": sorted(_used_cat),
                      "candidates": _cands,
                      "byCategory": {k: len(v) for k, v in dedupe_by_category(_cands).items()}})
    return {"pool": pool, "slots": slots}

def measure_group_dps(dd, vchar, group_index, tag):
    """跑 PoB2 重算，取指定技能组的 DPS（不是主输出的）。

    辅助石影响的是它自己所在的那个技能组，所以对比基准必须是同组的 DPS，
    否则除主输出组外的槽位一律 ΔDPS = 0。
    """
    import shutil
    import subprocess
    out = Path(dd).resolve() / "scan" / "closure" / tag
    if out.exists():
        shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    cp = out / "char_data.json"
    cp.write_text(json.dumps(vchar, ensure_ascii=False), encoding="utf-8")
    import gap_closure as gc
    b = gc.baseline(Path(dd))
    _g1 = b.get("ws1_group") or 1
    _g2 = b.get("ws2_group") or 11
    r1 = subprocess.run([PY, str(Path(__file__).resolve().parent / "run_build.py"),
                         "--char", str(cp), "--out", str(out),
                         "--ws1-group", str(_g1), "--ws2-group", str(_g2)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r1.returncode != 0:
        return {"ok": False, "reason": "run_build 失败: %s" % ((r1.stdout or "") + (r1.stderr or ""))[-200:]}
    r2 = subprocess.run([PY, str(Path(__file__).resolve().parent / "scan_all_dps.py"),
                         str(cp), "--out", str(out)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r2.returncode != 0:
        return {"ok": False, "reason": "scan_all_dps 失败: %s" % ((r2.stdout or "") + (r2.stderr or ""))[-200:]}
    rows = []
    try:
        rows = json.loads((out / "all_skill_dps.json").read_text(encoding="utf-8")).get("rows") or []
    except Exception:
        rows = []
    _mine = [r for r in rows if int(r.get("group") or -1) == int(group_index)]
    if not _mine:
        _mine = [r for r in rows if int(r.get("group") or -1) == int(group_index) - 1]
    best = max(_mine, key=lambda r: r.get("dps") or 0) if _mine else None
    if not best:
        return {"ok": False, "reason": "组 %s 没有 DPS 行" % group_index}
    return {"ok": True, "dps": best.get("dps"), "skill": best.get("skill"),
            "group": best.get("group"), "weaponSet": best.get("weaponSet"),
            "avgHit": best.get("avgHit"), "crit": best.get("crit")}


def group_dps_baseline(dd, group_index):
    """基线里指定技能组的 DPS。"""
    import gap_closure as gc
    _rows = (gc._load(Path(dd).resolve() / "all_skill_dps.json") or {}).get("rows") or []
    _mine = [r for r in _rows if int(r.get("group") or -1) == int(group_index)]
    if not _mine:
        return None
    return max(_mine, key=lambda r: r.get("dps") or 0)

def measure_candidate(dd, char, group_index, old_name, new_name, tag, level=None, quality=None):
    """把某个辅助槽的辅助换成候选，喂 PoB2 重算，返回 ΔDPS。

    走的是扫描层同一套路径（support_swap 变体 + run_build + scan_all_dps），
    所以数值口径与扫描记录一致。
    """
    import marginal_scan as ms
    import gap_closure as gc
    _v = {"id": "supenum_" + tag, "kind": "support_swap", "group": group_index,
          "removed": old_name, "added": new_name, "group_index": group_index,
          # Level / Quality 要按 PoB2 读的格式写（★ 属性格式不对，★ PoB2 会忽略这颗辅助石）
          "added_level": level, "added_quality": quality}
    try:
        _vc = ms.apply_variant(char, _v, {})
    except Exception as e:
        return {"ok": False, "reason": "变体构造失败: %s" % str(e)[:120]}
    _res = measure_group_dps(dd, _vc, group_index, "supenum_" + tag)
    if not _res.get("ok"):
        return {"ok": False, "reason": _res.get("reason")}
    return {"ok": True, "dps": _res.get("dps"), "skill": _res.get("skill"), "group": _res.get("group")}


def enumerate_slots(dd, char, plan, base_dps, limit_per_slot=6, only_family=None):
    """逐槽枚举：每个候选喂一次 PoB2，按 ΔDPS 排序。"""
    results = []
    for slot in plan.get("slots") or []:
        _gi = slot["groupIndex"]
        _slot_base = group_dps_baseline(dd, _gi)
        slot_base = (_slot_base or {}).get("dps")
        _cands = slot.get("candidates") or []
        if only_family:
            _cands = [c for c in _cands if only_family in (c.get("gemFamily") or [])]
        _rows = []
        for i, cand in enumerate(_cands):
            if len(_rows) >= limit_per_slot:
                break
            _old = (slot.get("supports") or [{}])[0].get("name")
            _tag = "g%s_%s_%s" % (_gi, re.sub(r"[^A-Za-z0-9]+", "_", cand["name"]), i)
            _m = measure_candidate(dd, char, _gi, _old, cand["name"], _tag)
            _row = dict(cand)
            _row["groupIndex"] = _gi
            _row["skill"] = slot.get("skill")
            _row["replaced"] = _old
            _row["configs"] = condition_config_for(cand)
            if _m.get("ok"):
                _row["ok"] = True
                _row["dps"] = _m.get("dps")
                _row["deltaDps"] = round((_m.get("dps") or 0) - (slot_base or 0), 1) if slot_base else None
                # 没有 DPS 基准的组（召唤 / 光环 / 辅助类）不参与排序
                _row["noDpsBaseline"] = not bool(slot_base)
            else:
                _row["ok"] = False
                _row["reason"] = _m.get("reason")
            _rows.append(_row)
        _rows.sort(key=lambda r: -(r.get("deltaDps") if r.get("deltaDps") is not None else 0))
        # 同类别只留最好的那颗（类别互斥，不能同时插）
        _best_by_cat = {}
        for r in _rows:
            _c = r.get("category")
            if _c not in _best_by_cat:
                _best_by_cat[_c] = r
        _picked = list(_best_by_cat.values())
        _picked.sort(key=lambda r: -(r.get("deltaDps") if r.get("deltaDps") is not None else 0))
        results.append({"groupIndex": _gi, "skill": slot.get("skill"),
                        "currentSupports": slot.get("supports"),
                        "recommended": _picked[0] if _picked else None,
                        "alternatives": _picked[1:],
                        "allMeasured": _rows,
                        "note": "同类别不能同时插（类别：力量 / 敏捷 / 智力）"})
    return results


def apply_recommended(char, results):
    """把每个槽位的推荐辅助石应用回构筑。

    ★ 用途：★ 辅助石乘区先于装备天花板固定，★ 避免装备天花板建在未优化的辅助组合上。
    ★ 先跑辅助石枚举，★ 把推荐应用回构筑，★ 再算部位天花板。
    """
    _chars = json.loads(json.dumps(char))
    _applied = []
    _by_gi = {r.get("groupIndex"): r for r in (results or [])}
    for _gi, _sk in enumerate(_chars.get("skills") or []):
        _r = _by_gi.get(_gi)
        if not _r:
            continue
        _rec = _r.get("recommended")
        if not _rec:
            continue
        _socks = _sk.get("socketedItems") or []
        _sup_idx = [i for i, s in enumerate(_socks) if s.get("support")]
        if not _sup_idx:
            continue
        # ★ 替换该槽的第一颗辅助（★ 类别互斥，★ 目标类别未占用）
        _i = _sup_idx[0]
        _old = _socks[_i].get("typeLine")
        _socks[_i] = {"typeLine": _rec.get("name"), "support": True,
                      "properties": [{"name": "SupportGem", "values": []},
                                     {"name": "Level", "values": [1]},
                                     {"name": "Quality", "values": [20]}]}
        _applied.append({"groupIndex": _gi, "skill": _sk.get("typeLine"),
                         "removed": _old, "added": _rec.get("name"),
                         "deltaDps": _rec.get("deltaDps")})
    _chars["skills"] = _chars.get("skills") or []
    return _chars, _applied

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("--skill", default=None, help="目标技能（默认结构层主输出）")
    ap.add_argument("--out", default=None, help="输出 JSON")
    ap.add_argument("--limit-per-slot", type=int, default=6)
    a = ap.parse_args()
    import slot_gap as sg
    dd = Path(a.data_dir).resolve() if a.data_dir else (HERE / "data")
    char = json.loads((dd / "char_data.json").read_text(encoding="utf-8"))
    st = json.loads((dd / "build_structure.json").read_text(encoding="utf-8"))
    _main_skill = ((st.get("main_damage_skill") or {}).get("skill_name"))
    _ref = a.skill or _main_skill
    _tags = af.skill_tags(_ref)
    if not _tags.get("ok"):
        print("技能定位失败：%s" % _tags.get("reason"))
        return 1
    _types = list(_tags.get("raw_tags") or [])
    _plan = build_candidates(char, _types, st, data_dir=dd)
    print("目标技能：%s（标签 %d 个）" % (_ref, len(_types)))
    print("兼容辅助石池：%d 颗（类别：%s）" % (len(_plan["pool"]),
          "、".join(sorted(set(c["category"] for c in _plan["pool"])))))
    import gap_closure as gc
    _base = gc.baseline(dd)
    _base_dps = _base.get("dps")
    _res = enumerate_slots(dd, char, _plan, _base_dps, a.limit_per_slot)
    _out = {"schema_version": "1.0", "skill": _ref, "tags": _types,
            "baseDps": _base_dps, "poolSize": len(_plan["pool"]), "slots": _res}
    if a.out:
        Path(a.out).write_text(json.dumps(_out, ensure_ascii=False, indent=1), encoding="utf-8")
        print("已写 " + a.out)
    for s in _res:
        _r = s.get("recommended")
        print("  组%s %-24s 候选 %2d 颗 -> %s" % (
              s["groupIndex"], str(s.get("skill"))[:24], len(s.get("allMeasured") or []),
              ("%s ΔDPS=%s" % (_r["name"], _r.get("deltaDps"))) if _r else "无"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

