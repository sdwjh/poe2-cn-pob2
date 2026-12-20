#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_slot_ceiling.py —— 部位天花板词条组合与辅助石枚举的测试。

覆盖：
  K1 映射表扩展（伤害类型口径、前缀/后缀族分组）
  K2 槽位候选池（部位可行性用 PoB2 的 weightKey 规则）
  K3 T 等排序与 T1 上限
  K4 互斥检查（同组不同时取）
  K5 天花板组合（3 前缀 + 3 后缀的容量约束）
  K6 当前装备对照（命中族、档差、缺族、无关占位）
  K7 市场锚（族清单 + 建议 T 档）
  K8 辅助石兼容池（标签筛池、类别去重、条件型配置项）
  K9 辅助石枚举接口齐备

输出格式与 run_all_tests.py 一致（PASS / FAIL / SKIP 行 + JSON 汇总）。
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import affix_families as af
import affix_index as ai
import slot_ceiling as sc
import support_enum as se

PASS = 0
FAIL = 0
SKIP = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s  %s" % (name, detail))


def skip(name, why):
    global SKIP
    SKIP += 1
    print("SKIP %s  %s" % (name, why))


def _role_dir():
    for _c in (Path(os.environ.get("POE2_DATA_DIR") or ""),
                HERE / "data" / "roles" / "poe2-cn-wegame-1.0"):
        if not _c:
            continue
        if (_c / "char_data.json").is_file():
            return _c
    return None


ROLE = _role_dir()
CHAR = None
if ROLE is not None:
    try:
        CHAR = json.loads((ROLE / "char_data.json").read_text(encoding="utf-8"))
    except Exception:
        CHAR = None


def test_mapping():
    print("T-K1 映射表扩展")
    _t = af._table()
    _fams = _t.get("families") or {}
    check("K1.1 有物理增伤族", "phys_inc" in _fams, "没有 phys_inc")
    check("K1.2 有攻击元素增伤族", "attack_elem" in _fams, "没有 attack_elem")
    check("K1.3 有法术增伤族", "spell_inc" in _fams, "没有 spell_inc")
    check("K1.4 族带前缀/后缀分组信息",
          all("line" in _v for _v in _fams.values()), "有族缺 line")
    check("K1.5 每个输出族都有匹配式",
          all(_v.get("match") for _k, _v in _fams.items() if _v.get("line") == "output"),
          "有输出族缺匹配式")
    check("K1.6 伤害类型标签齐（物理/火/冰/电/混沌）",
          all(_x in (_t.get("tags") or {}) for _x in ("physical", "fire", "cold", "lightning", "chaos")),
          "标签不全")
    check("K1.7 攻击/法术/近战/投射标签齐",
          all(_x in (_t.get("tags") or {}) for _x in ("attack", "spell", "melee", "projectile")),
          "标签不全")


def test_slot_pool():
    print("T-K2 槽位候选池")
    _tags = sc._base_tags()
    check("K2.1 基底标签表非空", bool(_tags), "空表")
    _mods = sc._mods()
    check("K2.2 词缀条目非空", bool(_mods), "空表")
    _typed = [m for m in _mods if m.get("type") in ("Prefix", "Suffix")]
    check("K2.3 词缀带前缀/后缀标记", len(_typed) > 100, "只有 %d 条" % len(_typed))
    _lv = [m for m in _mods if m.get("level") is not None]
    check("K2.4 词缀带档位 level", len(_lv) > 100, "只有 %d 条" % len(_lv))
    _grp = [m for m in _mods if m.get("group")]
    check("K2.5 词缀带互斥组 group", len(_grp) > 100, "只有 %d 条" % len(_grp))
    # 部位可行性：双手剑能出双手剑专属词缀
    _two = [m for m in _mods if m.get("type") == "Prefix"
            and "two_hand_weapon" in (m.get("keys") or [])
            and (m.get("vals") or [0])[1 if "two_hand_weapon" in (m.get("keys") or []) else 0] > 0]
    _ok = [m for m in _two if sc.mod_allowed_on_base(m, "Twilight Longsword", _tags)]
    check("K2.6 双手剑专属前缀在双手剑上可用", bool(_ok), "一个都不可用")
    _one = [m for m in _two if sc.mod_allowed_on_base(m, "Sanctuary Sword", _tags)]
    check("K2.7 双手剑专属前缀在单手剑上不可用", not _one, "误判可用")


def test_tier():
    print("T-K3 T 等排序")
    _fams = [{"family": "attack_elem", "name_cn": "攻击元素增伤", "weight": "core", "pob2": "computable"}]
    _pool = sc.slot_pool("Twilight Longsword", _fams)
    _pre = (_pool.get("attack_elem") or {}).get("prefix") or []
    check("K3.1 池非空", bool(_pre), "空")
    if _pre:
        _lv = [m.get("level") or 0 for m in _pre]
        check("K3.2 按 level 降序", _lv == sorted(_lv, reverse=True), str(_lv))
        _t1 = sc._t1_of(_pre)
        check("K3.3 T1 是最高档", (_t1 or {}).get("level") == max(_lv), str(_t1))


def test_mutex():
    print("T-K4 互斥检查")
    _fams = [{"family": "attack_elem", "name_cn": "攻击元素增伤", "weight": "core", "pob2": "computable"},
             {"family": "elem_inc", "name_cn": "元素增伤", "weight": "core", "pob2": "computable"}]
    _c = sc.build_ceiling("Twilight Longsword", _fams)
    _groups = [x.get("group") for x in (_c.get("prefix") or [])]
    check("K4.1 天花板有前缀", bool(_c.get("prefix")), "没有前缀")
    check("K4.2 同组不重复", len(_groups) == len(set(_groups)), str(_groups))
    check("K4.3 互斥有记录说明",
          isinstance(_c.get("notes"), list), "notes 不是列表")


def test_ceiling():
    print("T-K5 天花板组合")
    _fams = [{"family": "attack_elem", "name_cn": "攻击元素增伤", "weight": "core", "pob2": "computable"},
             {"family": "phys_added", "name_cn": "附加物理", "weight": "core", "pob2": "computable"},
             {"family": "phys_inc", "name_cn": "物理增伤", "weight": "core", "pob2": "computable"},
             {"family": "crit_chance", "name_cn": "暴击率", "weight": "core", "pob2": "computable"},
             {"family": "crit_damage", "name_cn": "暴击伤害", "weight": "core", "pob2": "computable"},
             {"family": "attack_speed", "name_cn": "攻击速度", "weight": "core", "pob2": "computable"}]
    _c = sc.build_ceiling("Twilight Longsword", _fams)
    check("K5.1 前缀不超过 3 条", len(_c.get("prefix") or []) <= sc.MAX_PREFIX,
          str(len(_c.get("prefix") or [])))
    check("K5.2 后缀不超过 3 条", len(_c.get("suffix") or []) <= sc.MAX_SUFFIX,
          str(len(_c.get("suffix") or [])))
    check("K5.3 每条带族与 T 档",
          all(x.get("family") and x.get("tier") for x in (_c.get("prefix") or []) + (_c.get("suffix") or [])),
          "有缺字段")
    check("K5.4 每条带 PoB2 可算性",
          all(x.get("pob2") for x in (_c.get("prefix") or []) + (_c.get("suffix") or [])),
          "有缺 pob2")
    check("K5.5 有次要族备选档", isinstance(_c.get("alternates"), list), "不是列表")


def test_compare():
    print("T-K6 当前装备对照")
    _fams = [{"family": "crit_chance", "name_cn": "暴击率", "weight": "core", "pob2": "computable"},
             {"family": "attack_speed", "name_cn": "攻击速度", "weight": "core", "pob2": "computable"}]
    _c = sc.build_ceiling("Twilight Longsword", _fams)
    _hits = [{"family": "crit_chance", "text": "15% increased Critical Hit Chance", "level": 30},
             {"family": "life", "text": "+100 to maximum Life", "level": 10}]
    _cmp = sc.compare(_c, _hits)
    check("K6.1 命中族被识别",
          any(x["family"] == "crit_chance" for x in _cmp["covered"]), str(_cmp)[:150])
    check("K6.2 缺族被列出",
          any(x["family"] == "attack_speed" for x in _cmp["missing"]), str(_cmp)[:150])
    check("K6.3 无关词缀算占位",
          any(x["family"] == "life" for x in _cmp["unrelated"]), str(_cmp)[:150])
    check("K6.4 档差被算出",
          isinstance(_cmp.get("tierGap"), list), "tierGap 不是列表")


def test_market_anchors():
    print("T-K7 市场锚")
    _fams = [{"family": "crit_chance", "name_cn": "暴击率", "weight": "core", "pob2": "computable"}]
    _c = sc.build_ceiling("Stellar Amulet", _fams)
    _a = sc.market_anchors({}, _c)
    check("K7.1 生成了市场锚", bool(_a), "空")
    if _a:
        check("K7.2 带族与档位",
              _a[0].get("family") and _a[0].get("ceilingLevel") is not None, str(_a[0])[:120])
        check("K7.3 带建议档位",
              _a[0].get("suggestedLevel") is not None, str(_a[0])[:120])
        check("K7.4 建议档位低于上限",
              (_a[0].get("suggestedLevel") or 0) <= (_a[0].get("ceilingLevel") or 0),
              str(_a[0])[:120])


def test_support_pool():
    print("T-K8 辅助石兼容池")
    _t = af.skill_tags("Eviscerate")
    if not _t.get("ok"):
        skip("辅助石兼容池", "技能定位失败")
        return
    _pool = se.compatible_pool(_t.get("raw_tags") or [])
    check("K8.1 池非空", bool(_pool), "空")
    _cats = set(c.get("category") for c in _pool)
    check("K8.2 有类别（力量/敏捷/智力）",
          bool(_cats & set(["力量", "敏捷", "智力"])), str(_cats))
    check("K8.3 每条带兼容判据",
          all("requireSkillTypes" in c and "excludeSkillTypes" in c for c in _pool),
          "有候选缺判据")
    # 兼容判定：要求一个标签都不命中的辅助石应被排除
    _d = {"requireSkillTypes": ["Minion"], "excludeSkillTypes": []}
    check("K8.4 标签不匹配则不兼容",
          not se.compatible(_d, ["Attack", "Melee"]), "判成兼容")
    check("K8.5 排除标签命中则不兼容",
          not se.compatible({"requireSkillTypes": [], "excludeSkillTypes": ["Attack"]}, ["Attack"]),
          "判成兼容")
    check("K8.6 空判据则兼容",
          se.compatible({"requireSkillTypes": [], "excludeSkillTypes": []}, ["Attack"]),
          "判成不兼容")
    # 条件型配置项
    _cfg = se.condition_config_for({"conditions": ["Moved2m"]})
    check("K8.7 条件型映射到 PoB2 配置项", _cfg == ["momentumDamage"], str(_cfg))


def test_support_enum():
    print("T-K9 辅助石枚举接口")
    for _fn in ("compatible_pool", "build_candidates", "enumerate_slots", "measure_candidate",
                "condition_config_for", "dedupe_by_category", "slot_support_slots"):
        check("K9.%s 有 %s" % ("", _fn), hasattr(se, _fn), "缺 %s" % _fn)
    _check = se.compatible({"requireSkillTypes": [], "excludeSkillTypes": []}, [])
    check("K9.8 兼容函数可调用", isinstance(_check, bool), str(_check))
    _by = se.dedupe_by_category([{"category": "力量", "name": "A"}, {"category": "力量", "name": "B"},
                                  {"category": "敏捷", "name": "C"}])
    check("K9.9 类别去重分组",
          set(_by) == set(["力量", "敏捷"]) and len(_by["力量"]) == 2, str(_by))


def test_damage_profiles():
    print("T-K10 伤害类型口径")
    _r = af.damage_profiles_for("Eviscerate")
    check("K10.1 技能定位成功", bool(_r.get("ok")), str(_r.get("reason")))
    _profs = _r.get("profiles") or []
    check("K10.2 有命中的口径", bool(_profs), "空")
    check("K10.3 口径带前缀族与后缀族",
          all(("prefix" in p and "suffix" in p) for p in _profs), "有口径缺字段")
    check("K10.4 口径带要求标签",
          all(p.get("tags") for p in _profs), "有口径缺 tags")
    _fams = _r.get("families") or []
    check("K10.5 族带前后缀倾向",
          all(f.get("kind") for f in _fams), "有族缺 kind")
    for _p in _profs:
        _both = set(_p.get("prefix") or []) & set(_p.get("suffix") or [])
        check("K10.6 口径 %s 前后缀族不重叠" % _p.get("id"), not _both, str(_both))


def test_apply_recommended():
    print("T-K11 辅助石乘区先固定")
    check("K11.1 有 apply_recommended", hasattr(se, "apply_recommended"), "缺函数")
    if CHAR is None:
        skip("apply_recommended", "没有角色数据")
        return
    _fake = [{"groupIndex": 8, "recommended": {"name": "Faster Cast", "deltaDps": 120.5}}]
    _c2, _ap = se.apply_recommended(CHAR, _fake)
    check("K11.2 返回应用清单", isinstance(_ap, list) and len(_ap) == 1, str(_ap))
    if _ap:
        check("K11.3 记录了换下的辅助", bool(_ap[0].get("removed")), str(_ap[0]))
        check("K11.4 记录了换上的辅助", _ap[0].get("added") == "Faster Cast", str(_ap[0]))
        _found = False
        for _s in _c2.get("skills") or []:
            if str(_s.get("typeLine")) == "Eviscerate":
                _names = [x.get("typeLine") for x in (_s.get("socketedItems") or []) if x.get("support")]
                _found = "Faster Cast" in _names
                break
        check("K11.5 推荐辅助已进构筑", _found, "没找到 Faster Cast")


def test_market_input():
    print("T-K12 市场输入改为天花板口径")
    import gap_market as gm
    _t = {"lines": {"output": {"families": [], "slots": []}, "survival": {"families": [], "slots": []}},
          "ceilings": {}}
    _q = gm.queries(_t, limit_per_family=1)
    check("K12.1 无天花板时回退不报错", isinstance(_q, list), str(_q)[:80])
    check("K12.2 空表不产计划", not _q, str(_q)[:80])


def test_attribute_filter():
    print("T-K13 属性需求过滤")
    check("K13.1 有 attribute_ok", hasattr(se, "attribute_ok"), "缺函数")
    check("K13.2 有 character_attributes", hasattr(se, "character_attributes"), "缺函数")
    _attrs = {"Str": 170, "Dex": 75, "Int": 136}
    check("K13.3 需求满足则可用",
          se.attribute_ok({"reqStr": 100, "reqDex": 0, "reqInt": 0}, _attrs), "判成不可用")
    check("K13.4 力量不足则不可用",
          not se.attribute_ok({"reqStr": 200}, _attrs), "判成可用")
    check("K13.5 敏捷不足则不可用",
          not se.attribute_ok({"reqDex": 100}, _attrs), "判成可用")
    check("K13.6 无需求则可用",
          se.attribute_ok({"reqStr": 0, "reqDex": 0, "reqInt": 0}, _attrs), "判成不可用")
    # 数据源带属性需求
    _gems = se._gems()
    _with = [g for g in (_gems or {}).values() if g.get("reqStr") or g.get("reqDex") or g.get("reqInt")]
    check("K13.7 辅助石数据带属性需求", len(_with) > 100, "只有 %d 条" % len(_with))


def test_group_baseline():
    print("T-K14 组基准")
    check("K14.1 有 group_dps_baseline", hasattr(se, "group_dps_baseline"), "缺函数")
    check("K14.2 有 measure_group_dps", hasattr(se, "measure_group_dps"), "缺函数")
    if CHAR is None:
        skip("组基准", "没有角色数据")
        return
    _b = se.group_dps_baseline(ROLE, 8)
    check("K14.3 主输出组有 DPS 基准",
          _b is not None and (_b.get("dps") or 0) > 0, str(_b)[:120])
    _b0 = se.group_dps_baseline(ROLE, 1)
    check("K14.4 召唤组无 DPS 基准（标无基准）",
          _b0 is None or (_b0.get("dps") or 0) == 0, str(_b0)[:120])


def test_tag_filtering():
    print("T-K15 标签驱动的候选筛选")
    check("K15.1 有 tag_relevant", hasattr(se, "tag_relevant"), "缺函数")
    check("K15.2 有 skill_types_for", hasattr(se, "skill_types_for"), "缺函数")
    check("K15.3 有 rank_candidates", hasattr(se, "rank_candidates"), "缺函数")
    check("K15.4 有 output_affecting", hasattr(se, "output_affecting"), "缺函数")
    _st = {"attack", "melee", "strike"}
    check("K15.5 标签命中则相关",
          se.tag_relevant({"tags": ["attack", "melee"]}, _st), "判成不相关")
    check("K15.6 标签不命中则不相关",
          not se.tag_relevant({"tags": ["spell", "minion"]}, _st), "判成相关")
    check("K15.7 无细粒度 tags 的通用型保留",
          se.tag_relevant({"tags": ["support"]}, _st), "通用型被滤掉")
    check("K15.8 非语义标签被忽略",
          set(se.semantic_tags(["support", "lineage", "attack"])) == set(["attack"]),
          str(se.semantic_tags(["support", "lineage", "attack"])))
    # 输出类判定
    check("K15.9 Damage mod 算输出类",
          se.output_affecting({"mods": ["Damage"], "stats": []}), "判成非输出类")
    check("K15.10 无 mod 无输出 stat 的不算",
          not se.output_affecting({"mods": [], "stats": ["support_foo_life_+"]}),
          "判成输出类")
    # 排序确定性
    _cands = [{"name": "B", "tags": ["attack"], "mods": ["Damage"], "level": 1, "gemFamily": ["B"]},
              {"name": "A", "tags": ["attack", "melee"], "mods": ["Damage"], "level": 1, "gemFamily": ["A"]}]
    _ranked = se.rank_candidates(_cands, {"attack", "melee"})
    check("K15.11 标签更贴合的排前面",
          _ranked and _ranked[0].get("name") == "A", str(_ranked)[:120])
    check("K15.12 排序稳定可重复",
          se.rank_candidates(_cands, {"attack", "melee"})[0].get("name") == "A", "结果不一致")


def test_weighted_ranking():
    print("T-K16 加权排序")
    import support_weight as sw
    check("K16.1 有 mod_zone", hasattr(sw, "mod_zone"), "缺函数")
    check("K16.2 有 weighted_score", hasattr(sw, "weighted_score"), "缺函数")
    check("K16.3 有 rank_by_weight", hasattr(sw, "rank_by_weight"), "缺函数")
    check("K16.4 有 damage_profile", hasattr(sw, "damage_profile"), "缺函数")
    # 乘区归类
    check("K16.5 Damage+MORE 归 more_damage",
          sw.mod_zone({"type": "Damage", "kind": "MORE"}) == "more_damage",
          sw.mod_zone({"type": "Damage", "kind": "MORE"}))
    check("K16.6 Speed 归 speed",
          sw.mod_zone({"type": "Speed", "kind": "MORE"}) == "speed",
          sw.mod_zone({"type": "Speed", "kind": "MORE"}))
    check("K16.7 CritChance 归 crit",
          sw.mod_zone({"type": "CritChance", "kind": "INC"}) == "crit",
          sw.mod_zone({"type": "CritChance", "kind": "INC"}))
    check("K16.8 AilmentMagnitude 归 ailment",
          sw.mod_zone({"type": "AilmentMagnitude", "kind": "MORE"}) == "ailment",
          sw.mod_zone({"type": "AilmentMagnitude", "kind": "MORE"}))
    # ModFlag 适用性
    _st = ["Attack", "Hit", "Melee", "Physical"]
    check("K16.9 Melee flag 命中近战技能时适用",
          sw.flag_applicability({"flag": "Melee"}, _st) == 1.0, "判成不适用")
    check("K16.10 Melee flag 在法术技能上不适用",
          sw.flag_applicability({"flag": "Melee"}, ["Spell"]) < 0.5, "判成适用")
    # 加权：★ 元素权重影响得分
    _cand = {"name": "X", "modDetails": [{"type": "PhysicalDamage", "kind": "MORE",
                                         "flag": "Melee", "conditions": []}]}
    _p_phys = {"skillTypes": _st, "elements": {"physical": 1.0}}
    _p_fire = {"skillTypes": _st, "elements": {"fire": 1.0}}
    _w1 = sw.weighted_score(_cand, _p_phys)["score"]
    _w2 = sw.weighted_score(_cand, _p_fire)["score"]
    check("K16.11 物理伤害 mod 在物理构筑上得分更高",
          _w1 > _w2, "%s vs %s" % (_w1, _w2))
    # 排序：★ 分数高的排前面
    _cands = [{"name": "A", "modDetails": [{"type": "Damage", "kind": "MORE", "flag": None, "conditions": []}],
               "gemFamily": ["A"], "level": 1},
              {"name": "B", "modDetails": [{"type": "LifeRegenPercent", "kind": "BASE", "flag": None, "conditions": []}],
               "gemFamily": ["B"], "level": 1}]
    _ranked = sw.rank_by_weight(_cands, _p_phys)
    check("K16.12 输出类 mod 排前面",
          _ranked and _ranked[0].get("name") == "A", str(_ranked)[:120])
    check("K16.13 每条带乘区归类",
          all("weightZones" in r for r in _ranked), "有候选缺乘区归类")


def test_condition_map():
    print("T-K17 条件映射")
    import support_weight as sw
    _cm = sw.config_condition_map()
    check("K17.1 条件映射表非空", len(_cm) > 50, "只有 %d 条" % len(_cm))
    # ★ 已知三类条件
    check("K17.2 Moved2m（Momentum）有映射",
          _cm.get("Condition:Moved2m") == "momentumDamage", str(_cm.get("Condition:Moved2m")))
    check("K17.3 EnemyHigherLifePercent（Clash）有映射",
          _cm.get("Condition:EnemyHigherLifePercent") is not None,
          str(_cm.get("Condition:EnemyHigherLifePercent")))
    check("K17.4 LowLife（Execute）有映射",
          _cm.get("Condition:LowLife") is not None, str(_cm.get("Condition:LowLife")))
    # 条件型的配置项解析
    _cand = {"modDetails": [{"type": "Damage", "kind": "MORE", "flag": None,
                             "conditions": [{"type": "Condition", "var": "Moved2m"}]}]}
    _cfgs = sw.condition_configs(_cand, _cm)
    check("K17.5 条件型候选能解析出配置项",
          _cfgs and _cfgs[0].get("var") == "momentumDamage", str(_cfgs))
    # 状态类条件没有配置项（★ 要能标出来）
    _cand2 = {"modDetails": [{"type": "Damage", "kind": "MORE", "flag": None,
                              "conditions": [{"type": "ActorCondition", "var": "Bleeding"}]}]}
    _cfgs2 = sw.condition_configs(_cand2, _cm)
    check("K17.6 状态类条件标为无配置项",
          _cfgs2 and _cfgs2[0].get("var") is None, str(_cfgs2))


def test_family_prescreen():
    print("T-K18 同族最高等级预筛")
    import support_weight as sw
    _cands = [{"name": "Brink I", "gemFamily": ["Brink"], "level": 1, "weightScore": 1.0},
              {"name": "Brink II", "gemFamily": ["Brink"], "level": 2, "weightScore": 0.9},
              {"name": "Clash", "gemFamily": ["Clash"], "level": 1, "weightScore": 2.0}]
    _out = sw.family_max_prescreen(_cands)
    _names = [c.get("name") for c in _out]
    check("K18.1 同族只留最高等级",
          "Brink II" in _names and "Brink I" not in _names, str(_names))
    check("K18.2 不同族都保留",
          "Clash" in _names and "Brink II" in _names, str(_names))
    check("K18.3 结果按分数排序",
          _out and _out[0].get("name") == "Clash", str(_names))


def test_incremental():
    print("T-K19 增量计算")
    check("K19.1 有 IncrementalMeasurer", hasattr(se, "IncrementalMeasurer"), "缺类")
    for _m in ("baseline", "swap", "set_conditions", "stop"):
        check("K19.2 有方法 %s" % _m,
              hasattr(se.IncrementalMeasurer, _m), "缺 %s" % _m)
    check("K19.3 有 pob2_group_map", hasattr(se, "pob2_group_map"), "缺函数")
    check("K19.4 有 score_threshold", hasattr(se, "score_threshold"), "缺函数")
    # 阈值：★ 把候选压到 10-15 颗
    _cands = [{"name": "n%d" % i, "weightScore": 2.0 - i * 0.1} for i in range(30)]
    _keep = se.score_threshold(_cands, 0.5)
    check("K19.5 阈值把候选压到 10-15 颗",
          10 <= len(_keep) <= 15, "剩 %d 颗" % len(_keep))
    check("K19.6 留下的都是高分候选",
          all(c["weightScore"] >= 1.0 for c in _keep), str(_keep[:3]))


def test_group_map():
    print("T-K20 组号映射")
    if CHAR is None:
        skip("组号映射", "没有角色数据")
        return
    _gm = se.pob2_group_map(CHAR, ROLE)
    check("K20.1 组号映射非空", bool(_gm), "空")
    check("K20.2 映射到正整数组号",
          all(isinstance(v, int) and v > 0 for v in _gm.values()), str(_gm))
    # ★ PoB2 会跳过它不认识的技能（★ 本角色 skills[3] Raise Shield 被跳过），
    # ★ 所以 skills 下标与组号不一定相同，★ 映射必须区分它们。
    check("K20.3 下标与组号不是恒等（★ PoB2 会跳过技能）",
          any(k != v for k, v in _gm.items()), str(_gm))


def test_generality():
    print("T-K21 通用性回归")
    import affix_families as af
    import re as _re
    # ★ 入口只有技能 ID / 名称，★ 三种写法都能解析
    _cases = [
        ("Eviscerate", "当前角色的主输出技能"),
        ("Eye of Winter", "第二用例：冰霜法术 + 投射物"),
    ]
    for _nm, _desc in _cases:
        _st = af.skill_tags(_nm)
        check("K21.1 %s 能定位" % _desc, bool(_st.get("ok")), str(_st.get("reason")))
        check("K21.2 %s 有标签集" % _desc, bool(_st.get("tags")), str(_st.get("tags")))
        check("K21.3 %s 有原始标签" % _desc, bool(_st.get("raw_tags")), "-")
        _fam = af.families_for_skill(_nm)
        check("K21.4 %s 有词条族" % _desc, bool(_fam.get("families")), str(_fam.get("reason")))
        _dp = af.damage_profiles_for(_nm)
        check("K21.5 %s 有伤害口径" % _desc, bool(_dp.get("profiles")), "-")
        # ★ 前缀族与后缀族分开
        for _p in _dp.get("profiles") or []:
            check("K21.6 %s 的口径 %s 带前缀族与后缀族" % (_desc, _p.get("id")),
                  "prefix" in _p and "suffix" in _p, str(_p))
    # ★ 两个技能的输出结构一致（★ 键集合相同）
    _keys = []
    for _nm, _desc in _cases:
        _fam = af.families_for_skill(_nm)
        _keys.append(sorted((_fam.get("families") or [{}])[0].keys()))
    check("K21.7 两用例的族字段结构一致",
          _keys[0] == _keys[1], "%s vs %s" % (_keys[0], _keys[1]))
    # ★ 伤害类型不同 -> 词条族不同
    _f1 = set(x["id"] for x in (af.families_for_skill(_cases[0][0]).get("families") or []))
    _f2 = set(x["id"] for x in (af.families_for_skill(_cases[1][0]).get("families") or []))
    check("K21.8 不同伤害类型的词条族不同", bool(_f1 - _f2), "两者的族完全相同")
    # ★ 代码里不得有技能名硬编码
    _hard = []
    for _f in ("affix_families.py", "affix_index.py", "slot_gap.py", "slot_ceiling.py",
               "support_enum.py", "support_weight.py", "gap_market.py", "gap_closure.py"):
        _txt = (HERE / _f).read_text(encoding="utf-8")
        for _nm in ("Eviscerate", "Sandblast", "Momentum", "Close Combat", "Amanamu"):
            if _re.search(r"[\"'\s]" + _re.escape(_nm), _txt):
                _hard.append("%s:%s" % (_f, _nm))
    check("K21.9 代码里没有技能名硬编码", not _hard, str(_hard))


def test_ceiling_general():
    print("T-K22 天花板组合通用性")
    import slot_ceiling as sc
    check("K22.1 有 slot_pool", hasattr(sc, "slot_pool"), "缺函数")
    check("K22.2 有 build_ceiling", hasattr(sc, "build_ceiling"), "缺函数")
    check("K22.3 有 compare", hasattr(sc, "compare"), "缺函数")
    check("K22.4 有 market_anchors", hasattr(sc, "market_anchors"), "缺函数")
    if CHAR is None:
        skip("天花板通用性", "没有角色数据")
        return
    import affix_families as af
    # ★ 任意技能都能算出天花板组合（★ 输入只有技能）
    for _nm in ("Eviscerate", "Eye of Winter"):
        _fam = af.families_for_skill(_nm).get("families") or []
        _c = sc.build_ceiling("Twilight Longsword", _fam)
        check("K22.5 %s 能算出手套的天花板" % _nm,
              isinstance(_c.get("prefix"), list) and isinstance(_c.get("suffix"), list),
              str(_c)[:120])
        check("K22.6 %s 的前缀不超过 3 条" % _nm,
              len(_c.get("prefix") or []) <= sc.MAX_PREFIX, str(len(_c.get("prefix") or [])))
        check("K22.7 %s 的后缀不超过 3 条" % _nm,
              len(_c.get("suffix") or []) <= sc.MAX_SUFFIX, str(len(_c.get("suffix") or [])))
        # ★ 每条带 T 等 / 权重 / 覆盖率 / 互斥组 / 可算性
        for _x in (_c.get("prefix") or []) + (_c.get("suffix") or []):
            check("K22.8 %s 的条目带 T 等" % _nm, bool(_x.get("tier")), str(_x)[:120])
            check("K22.9 %s 的条目带互斥组" % _nm, "group" in _x, str(_x)[:120])
            check("K22.10 %s 的条目带 PoB2 可算性" % _nm, bool(_x.get("pob2")), str(_x)[:120])
            check("K22.11 %s 的条目带覆盖率" % _nm, _x.get("coverage") is not None, str(_x)[:120])
            break


def test_current_role_fixture():
    print("T-K23 当前角色样例回归")
    if CHAR is None:
        skip("当前角色样例", "没有角色数据")
        return
    import slot_gap as sg
    # ★ 目标技能从结构层取（不写死技能名，★ 换个角色也能跑）
    try:
        _st = json.loads((ROLE / "build_structure.json").read_text(encoding="utf-8"))
        _ref = (_st.get("main_damage_skill") or {}).get("skill_name")
    except Exception:
        _ref = None
    check("K23.1 结构层有主输出技能", bool(_ref), "没有")
    _t = sg.build_gap_table(CHAR, _ref)
    check("K23.2 缺口表建得起来", bool(_t.get("ok")), str(_t.get("reason")))
    _cv = _t.get("ceilings") or {}
    check("K23.3 有天花板对照", bool(_cv), "空")
    # ★ 结构固定：★ 每个部位都有天花板组合 + 对照 + 市场锚
    _bad = []
    for _k, _v in _cv.items():
        _c = _v.get("ceiling") or {}
        if not isinstance(_c.get("prefix"), list) or not isinstance(_c.get("suffix"), list):
            _bad.append(_k + ":结构")
            continue
        if "current" not in _v or "marketAnchors" not in _v:
            _bad.append(_k + ":字段")
    check("K23.4 每个部位的结构一致", not _bad, str(_bad[:4]))
    # ★ 生存线也要有天花板对照
    _surv = [k for k in _cv if k.startswith("survival|")]
    check("K23.5 生存线也有天花板对照", bool(_surv), "没有")
    # ★ 天花板条目带 T 等 / 覆盖率 / 稀有权重
    _noTier = []
    for _k, _v in _cv.items():
        for _x in ((_v.get("ceiling") or {}).get("prefix") or []) + ((_v.get("ceiling") or {}).get("suffix") or []):
            if not _x.get("tier") or _x.get("coverage") is None:
                _noTier.append(_k)
    check("K23.6 天花板条目带 T 等与覆盖率", not _noTier, str(_noTier[:4]))
    # ★ 市场锚带建议 T 档
    _noAnchor = []
    for _k, _v in _cv.items():
        for _a in (_v.get("marketAnchors") or []):
            if not _a.get("suggestedTier"):
                _noAnchor.append(_k)
    check("K23.7 市场锚带建议 T 档", not _noAnchor, str(_noAnchor[:4]))


def test_end_to_end():
    print("T-K24 端到端命令")
    import pob2
    check("K24.1 有 build_improve_report", hasattr(pob2, "build_improve_report"), "缺函数")
    check("K24.2 有 render_report_md", hasattr(pob2, "render_report_md"), "缺函数")
    check("K24.3 有 main", hasattr(pob2, "main"), "缺函数")
    check("K24.4 有 pob2_imported_slots", hasattr(pob2, "pob2_imported_slots"), "缺函数")
    # ★ 目标未定位 -> 澄清，★ 退出码 0，★ 不猜
    _rep = pob2.build_improve_report("不存在的技能xyz", verify=False)
    check("K24.5 目标未定位走澄清",
          _rep.get("ok") is False and _rep.get("clarification") is True, str(_rep)[:120])
    # ★ 任意技能 ID / 名称都能解析（★ 不硬编码）
    for _sid in ("EvisceratePlayer", "EyeOfWinterPlayer", "FireballPlayer"):
        _st, _err = pob2._resolve_skill(_sid, ROLE)
        check("K24.6 %s 能定位" % _sid, _err is None and _st.get("ok"), str(_err))
    # ★ 不给技能时用结构层主输出（★ 不是猜）
    _st2, _err2 = pob2._resolve_skill(None, ROLE)
    check("K24.7 不给技能时用结构层主输出",
          _err2 is None and _st2.get("resolvedFrom") == "structure.main_damage_skill",
          str(_err2))
    # ★ 元素口径来源要标出来
    import affix_families as af
    _fb = af.skill_tags("FireballPlayer")
    check("K24.8 元素法术口径标了来源",
          _fb.get("tagSource") in ("native", "inferred"), str(_fb.get("tagSource")))
    check("K24.9 元素法术确实带 fire 标签",
          "fire" in (_fb.get("tags") or []), str(_fb.get("tags")))


def test_semantics():
    print("T-K25 换装 / 补词条语义")
    import pob2
    _sd = {"line": "output", "base": "Unset Ring",
           "current": {"missing": [{"family": "crit_chance", "name_cn": "暴击率", "slot": "suffix"}]},
           "ceiling": {"prefix": [], "suffix": [{"name_cn": "暴击率"}]},
           "marketAnchors": [{"family": "crit_chance", "name_cn": "暴击率",
                              "suggestedTier": "T2", "ceilingTier": "T1",
                              "tierHint": "T2 左右（上限 T1）"}]}
    _recs = pob2.build_recommendations("output|Ring", _sd, CHAR,
                                      {"deltaDps": 100.0, "deltaSurvival": 5.0}, 23315.8)
    _add = [r for r in _recs if r.get("mode") == "add"]
    _rep = [r for r in _recs if r.get("mode") == "replace"]
    check("K25.1 有 add 语义建议", bool(_add), str(_recs)[:120])
    check("K25.2 有 replace 语义建议", bool(_rep), str(_recs)[:120])
    if _add:
        check("K25.3 add 带建议档位", bool(_add[0].get("suggestedTier")), str(_add[0])[:120])
    if _rep:
        check("K25.4 replace 带预期 ΔDPS",
              _rep[0].get("expectedDeltaDps") == 100.0, str(_rep[0])[:120])
        check("K25.5 replace 带预期 Δ生存",
              _rep[0].get("expectedDeltaSurvival") == 5.0, str(_rep[0])[:120])
    # ★ Unset Ring 类隐性损失要提示
    _note = pob2._hidden_loss_note(CHAR, "Ring", "Unset Ring")
    check("K25.6 隐性损失有提示", bool(_note), repr(_note))
    check("K25.7 提示内容是基底隐含",
          "隐含" in _note or "隐含" in _note, repr(_note))


def test_imported_slots():
    print("T-K26 PoB2 导入部位标注")
    import pob2
    _r = pob2.pob2_imported_slots(ROLE)
    check("K26.1 能判出已导入部位", isinstance(_r.get("imported"), list), str(_r)[:120])
    check("K26.2 能判出未导入部位", isinstance(_r.get("missing"), list), str(_r)[:120])
    # ★ 未导入的部位必须带原因
    for _m in _r.get("missing") or []:
        check("K26.3 %s 的缺口有原因" % _m.get("slot"),
              bool(_m.get("reason")), str(_m)[:120])


def test_combo_enumeration():
    print("T-K27 部位最优词条组合")
    import slot_combo as sco
    import slot_gap as sg
    import support_weight as sw
    _t = sg.build_gap_table(CHAR, "EvisceratePlayer")
    _fams = ((_t.get("lines") or {}).get("output") or {}).get("families") or []
    _prof = sw.damage_profile(CHAR, None, ROLE, skill_ref="EvisceratePlayer")
    _pre = sco.prescreen("Twilight Longsword", _fams, _prof)
    check("K27.2 预筛出前缀池", isinstance(_pre.get("prefix"), list), str(_pre)[:100])
    check("K27.3 前缀池不超过 10 条", len(_pre["prefix"]) <= 10, str(len(_pre["prefix"])))
    check("K27.4 后缀池不超过 10 条", len(_pre["suffix"]) <= 10, str(len(_pre["suffix"])))
    for _r in _pre["prefix"] + _pre["suffix"]:
        check("K27.5 池内条目带 T 等", bool(_r.get("tier")), str(_r)[:100])
        check("K27.6 池内条目带覆盖率", _r.get("coverage") is not None, str(_r)[:100])
        check("K27.7 池内条目命中目标族",
              _r.get("family") in set(f.get("family") for f in _fams), str(_r.get("family")))
    _c, _n1, _n2 = sco.enumerate_combos(_pre["prefix"], _pre["suffix"])
    check("K27.8 枚举出组合", len(_c) > 0, str(len(_c)))
    _bad = [x for x in _c if len(x["prefix"]) > 3 or len(x["suffix"]) > 3]
    check("K27.9 组合不超过 3+3", not _bad, str(len(_bad)))
    _conf = [x for x in _c
             if sco._groups_conflict(list(x["prefix"]) + list(x["suffix"]))]
    check("K27.10 组合内无互斥冲突", not _conf, str(len(_conf)))
    _two = sco.pick_two_tiers(_c)
    check("K27.11 有理论天花板组合", bool(_two.get("theoretical")), str(_two)[:100])
    check("K27.12 有性价比组合", bool(_two.get("value")), str(_two)[:100])
    if _two.get("value"):
        _th = _two["theoretical"]
        _va = _two["value"]
        check("K27.13 性价比覆盖率不低于天花板",
              (_va.get("avgCoverage") or 0) >= (_th.get("avgCoverage") or 0) - 1e-6,
              str((_va.get("avgCoverage"), _th.get("avgCoverage"))))
    _anc = sco.combo_anchor(_two.get("theoretical") or {})
    check("K27.14 组合有市场锚", bool(_anc), str(_anc)[:100])
    for _a in _anc:
        check("K27.15 市场锚带族与 T 等",
              bool(_a.get("family")) and bool(_a.get("tier")), str(_a)[:100])


def test_combo_current_compare():
    print("T-K28 当前装备逐条对照")
    import slot_combo as sco
    import slot_gap as sg
    _t = sg.build_gap_table(CHAR, "EvisceratePlayer")
    _fams = ((_t.get("lines") or {}).get("output") or {}).get("families") or []
    _item = None
    for _e in CHAR.get("equipment") or []:
        if _e.get("inventoryId") == "Amulet":
            _item = _e
            break
    check("K28.1 找到 Amulet", _item is not None, "没找到")
    if _item:
        _rows = sco.split_current(_item, _fams)
        check("K28.2 逐条对照出结果", bool(_rows), str(_rows)[:100])
        _roles = set(r.get("role") for r in _rows)
        check("K28.3 有该留可换废词缀分类",
              bool(_roles & {"该留", "可换", "废词缀"}), str(_roles))
        _none = [r for r in _rows if not r.get("why")]
        check("K28.4 每条都有理由", not _none, str(len(_none)))
        _imp = [r for r in _rows if r.get("role") == "基底隐含"]
        check("K28.5 隐含词缀单列", isinstance(_imp, list), str(len(_imp)))
    _t2 = sg.build_gap_table(CHAR, "EyeOfWinterPlayer")
    _fams2 = ((_t2.get("lines") or {}).get("output") or {}).get("families") or []
    _pre2 = sco.prescreen("Twilight Longsword", _fams2, {})
    _c2, _n1, _n2 = sco.enumerate_combos(_pre2["prefix"], _pre2["suffix"])
    check("K28.6 第二技能也能出组合", len(_c2) > 0, str(len(_c2)))
    _f1 = set(f.get("family") for f in _fams)
    _f2 = set(f.get("family") for f in _fams2)
    check("K28.7 两技能词条族不同", bool(_f1 - _f2) or bool(_f2 - _f1), str((len(_f1), len(_f2))))


def test_market_narrowing():
    print("T-K29 市场计划收窄")
    import pob2
    _rep = pob2.build_improve_report("EvisceratePlayer", verify=False,
                                      combo_measure=1, combo_slots=3)
    check("K29.1 报告成功", _rep.get("ok") is True, str(_rep.get("reason")))
    _qs = _rep.get("marketQueries") or []
    check("K29.2 市场计划有内容", bool(_qs), "空")
    check("K29.3 市场计划已收窄", len(_qs) < 200, str(len(_qs)))
    _cb = _rep.get("combos") or {}
    _slots = _cb.get("slots") or {}
    check("K29.4 有组合级建议", bool(_slots), str(len(_slots)))
    _with = [k for k, v in _slots.items() if v.get("marketAnchors")]
    check("K29.5 组合带市场锚", bool(_with), str(len(_with)))
    check("K29.6 组合实测次数有记录",
          "comboCalls" in (_rep.get("cost") or {}), str(_rep.get("cost")))





def main():
    for fn in (test_mapping, test_slot_pool, test_tier, test_mutex, test_ceiling,
               test_compare, test_market_anchors, test_support_pool, test_support_enum,
               test_damage_profiles, test_apply_recommended, test_market_input,
               test_attribute_filter, test_group_baseline, test_tag_filtering,
               test_weighted_ranking, test_condition_map, test_family_prescreen,
               test_incremental, test_group_map, test_generality, test_ceiling_general,
               test_current_role_fixture, test_end_to_end, test_semantics,
               test_imported_slots, test_combo_enumeration,
               test_combo_current_compare, test_market_narrowing):
        fn()
    print()
    print("=== 测试汇总: PASS %d / FAIL %d / SKIP %d ===" % (PASS, FAIL, SKIP))
    summary = {"layers": {"slot_ceiling": {"pass": PASS, "fail": FAIL, "skipped": SKIP}},
               "total": {"pass": PASS, "fail": FAIL, "skipped": SKIP},
               "exit_code": 1 if FAIL else 0}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
