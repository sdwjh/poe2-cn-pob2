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


def main():
    for fn in (test_mapping, test_slot_pool, test_tier, test_mutex, test_ceiling,
               test_compare, test_market_anchors, test_support_pool, test_support_enum):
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
