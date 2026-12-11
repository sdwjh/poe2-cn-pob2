#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BD 结构提取层（build_structure.py）—— 在桥接层之上的角色无关结构分析

硬约束：
- 只经桥接层读数据：本文件不 open() 任何 JSON，全部走 pob2_bridge.Bridge 的工具方法。
- 所有分类/判定/枚举值由本文件的确定性规则表产出；LLM 不参与任何 role/archetype 判定。
- 判定依据只用 PoB2 自身的原生标签（gemType / gem tags / grantedEffect.skillTypes），
  绝不用技能名硬编码。
- 四条已知偏差（生命+218 / 火抗+11 / 敏捷-10 / 闪避-3005）归属 PoB2，输出中只标注不修。

输出 build_structure.json：
  main_damage_skill   主输出技能（四元组 + 来自哪个桥接工具）
  skill_groups        每组角色（aura/herald/trigger/utility/movement/main_damage/secondary_damage）
  weapon_set_usage    每个武器组：绑定的技能组 / allocMode 节点 / 面板差异字段
  build_archetype     主标签（melee/projectile/spell/minion/totem/trigger/dot/hybrid）+ 副标签
  mechanic_dependencies 机制依赖（珠宝改树 / 武器组切换 / 升华覆盖 / 唯一装备机制 / Mote / 未知）
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pob2_bridge import Bridge  # noqa: E402  桥接层（唯一 PoB2 结果读取通道）
from pob2_not_modeled import load_declarations  # noqa: E402  pob2_not_modeled 声明清单

# ============================================================================
# 规则表（确定性；全部基于 PoB2 原生标签，不含技能名）
# ============================================================================

# 技能类型 -> 角色。判定顺序敏感：先排除功能性（光环/ Herald / 触发 / 移动），
# 再看是否造成伤害，最后落到工具类。
ROLE_BY_SKILL_TYPE = [
    ("aura", {"Aura"}),
    ("herald", {"Herald"}),
    ("trigger", {"Triggers", "Triggered", "InbuiltTrigger"}),
    ("movement", {"Movement", "Travel", "Blink"}),
]

# 造成伤害的技能类型（用于 main_damage / secondary_damage 判定）。
# 注意：元素类型（Fire/Cold/Lightning/Chaos/Physical）只表示伤害元素，纯 Buff 技能
# （元素三色光环等）同样带这些类型，故不能作为"造成伤害"的判据；"Spell" 亦不单独构成伤害
# （PoB2 里元技能/辅助类 Buff 同样是 Spell）。
DAMAGE_SKILL_TYPES = {
    "Attack", "Damage", "Projectile", "Melee", "MeleeSingleTarget",
    "RangedAttack", "AreaSpell", "DamageOverTime", "Minion",
}

# 纯工具/预留类技能类型（明确不是光环/ Herald / 触发 / 移动，且无伤害类型）
UTILITY_ONLY_SKILL_TYPES = {
    "Buff", "HasReservation", "OngoingSkill", "Persistent", "ReservationBecomesCost",
    "ReserveInAllSets", "AffectedByCooldownRate", "EmpowersOtherSkill",
    "ModifiesNextSkill", "ConsumesCharges", "Cooldown", "Duration",
}

# 主标签推导：宝石标签（PoB2 Data/Gems.lua 的 tags）优先，其次技能类型
ARCHETYPE_BY_GEM_TAG = [
    ("minion", {"minion"}),
    ("totem", {"totem"}),
    ("trigger", {"trigger"}),
    ("dot", {"dot"}),
    ("melee", {"melee"}),
    ("projectile", {"projectile"}),
    ("spell", {"spell"}),
]
ARCHETYPE_BY_SKILL_TYPE = [
    ("minion", {"Minion", "CreatesMinion", "Golem"}),
    ("totem", {"Totemable", "SummonsTotem", "TotemCastsAlone"}),
    ("trigger", {"Triggers", "Triggered", "InbuiltTrigger"}),
    ("dot", {"DamageOverTime"}),
    ("melee", {"Melee", "MeleeSingleTarget"}),
    ("projectile", {"Projectile", "RangedAttack"}),
    ("spell", {"Spell", "AreaSpell"}),
]

# 唯一装备机制：PoB2 解析出的 mod 名里出现的机制标记（mod 名是 PoB2 内部 mod 名，
# 非装备名；这是 PoB2 自己的判定依据）
UNIQUE_MECHANIC_MOD_MARKERS = {
    "MagebloodEquipped": "mageblood_legacy",
    "MagesLegacyEffect": "mageblood_legacy",
    "LegacyOfAmethyst": "mageblood_legacy",
    "LegacyOfBismuth": "mageblood_legacy",
    "LegacyOfJade": "mageblood_legacy",
    "LegacyOfSilver": "mageblood_legacy",
    "GrantedPassive": "grants_passive",
    "Keystone": "keystone",
    "ExtraJewelFunc": "extra_jewel_func",
}

# 珠宝改树机制（PoB2 解析出的 jewelData 字段）
JEWEL_TREE_MECHANICS = [
    ("fromNothingKeystone", "resonance_unconnected_alloc"),
    ("alternateClassStart", "alternate_class_start_alloc"),
    ("timeLostRadiusOverride", "radius_stat_rewrite"),
    ("hasFuncList", "radius_jewel_func"),
]


def classify_role_kind(gf):
    """第一阶段：按 PoB2 原生标签判定角色种类（尚不区分 main / secondary）。

    返回 (kind, rule_id, evidence)；kind ∈ {aura, herald, trigger, movement, utility, damage_candidate}。
    判据只用 PoB2 自己的 skillTypes / gem tags / gemType，绝不用技能名。
    """
    active = gf.get("activeSkill") or {}
    st = set(active.get("skillTypes") or [])
    tags = set(active.get("tags") or [])
    gem_type = active.get("gemType") or ""

    # 1) 功能性角色（光环 / Herald / 触发 / 移动）——最高优先级
    for role, types in ROLE_BY_SKILL_TYPE:
        hit = sorted(st & types)
        if hit:
            return role, "skill_type:%s" % role, {
                "matchedSkillTypes": hit, "gemType": gem_type, "gemTags": sorted(tags)}

    # 2) 伤害候选（仅凭"确实造成伤害"的技能类型）
    dmg_hits = sorted(st & DAMAGE_SKILL_TYPES)
    if dmg_hits:
        return "damage_candidate", "damage_skill_type", {
            "matchedSkillTypes": dmg_hits, "gemType": gem_type, "gemTags": sorted(tags)}

    # 3) 工具型（Buff / 预留 / 持续类）
    if st & UTILITY_ONLY_SKILL_TYPES or gem_type == "Buff":
        return "utility", "utility_skill_type", {
            "matchedSkillTypes": sorted(st & UTILITY_ONLY_SKILL_TYPES),
            "gemType": gem_type, "gemTags": sorted(tags)}

    # 4) 兜底：无法判定 → 显式标注 unknown_mechanic（不静默丢弃）
    return "utility", "fallback_unclassified", {
        "gemType": gem_type, "gemTags": sorted(tags), "skillTypes": sorted(st),
        "note": "PoB2 标签未命中任何已知规则；按 utility 兜底并在 mechanic_dependencies 记 unknown_mechanic"}

def classify_archetype(active, supports):
    """由主输出技能的标签 + 辅助宝石类型分布推导 archetype。"""
    tags = set(active.get("tags") or [])
    st = set(active.get("skillTypes") or [])
    primary, rule, evidence = None, None, {}

    for tag, keys in ARCHETYPE_BY_GEM_TAG:
        if tags & keys:
            primary, rule = tag, "gem_tag:%s" % tag
            evidence["matchedGemTags"] = sorted(tags & keys)
            break
    if primary is None:
        for tag, keys in ARCHETYPE_BY_SKILL_TYPE:
            if st & keys:
                primary, rule = tag, "skill_type:%s" % tag
                evidence["matchedSkillTypes"] = sorted(st & keys)
                break

    # 辅助宝石类型分布（PoB2 gem tags）：决定副标签
    sup_dist = {}
    for s in supports:
        for t in (s.get("tags") or []):
            if t in ("support",):
                continue
            sup_dist[t] = sup_dist.get(t, 0) + 1
    evidence["supportTagDistribution"] = dict(sorted(sup_dist.items()))

    secondary = []
    for tag, keys in ARCHETYPE_BY_GEM_TAG:
        if tag == primary:
            continue
        if sup_dist.get(tag):
            secondary.append(tag)
    # hybrid 只由技能自身标签决定：辅助宝石的 tags 反映的是链接元素/触发来源
    # （如近战武器带 Living Lightning 的 minion/trigger 标签），不代表技能伤害体系变了，
    # 故辅助分布只进 secondary_tags，不再把 primary 升为 hybrid。
    own_vectors = [tag for tag, keys in ARCHETYPE_BY_GEM_TAG
                   if tag in ("melee", "projectile", "spell") and tags & keys]
    if len(own_vectors) >= 2:
        primary, rule = "hybrid", rule + "+hybrid_own_vectors"
        evidence["hybridVectors"] = own_vectors
    return primary or "spell", rule, evidence



# ============================================================================
# schema 1.1 新增：weapon_set_role / skill_group_bindings / support_to_main
# 确定性规则；关键词表写入代码（BRIDGE.md 记录），不靠 LLM、不硬编码组号。
# ============================================================================

ALLOC_DAMAGE_KEYWORDS = [
    "Damage", "Critical", "Projectile", "Attack Speed", "Skill Speed",
    "Spear", "Javelin", "Throatseeker", "Instability",
]
ALLOC_DEFENSE_KEYWORDS = [
    "Deflection", "Evasion", "Armour", "Blind", "Flask", "Stimulants",
    "Bond of the Wolf", "Sand in the Eyes",
]


def classify_alloc_tendency(nodes):
    """allocMode 节点倾向分类（关键词表大小写不敏感子串匹配）。

    伤害向/防御向：节点名只匹配对应关键词表；mixed_node：同时含两类关键词；
    unrecognized：不在任一关键词表。倾向占比 = 伤害向/(伤害向+防御向)（识别单
    倾向节点为分母）；> 60% 判对应倾向，否则 mixed；分母为 0 → mixed。
    存在 mixed_node 或 unrecognized → confidence=low + unresolved_reason（不猜）。
    """
    d = f = m = u = 0
    unrecognized = []
    for n in nodes:
        dn = str(n.get("dn") or n.get("name") or "").lower()
        dh = any(k.lower() in dn for k in ALLOC_DAMAGE_KEYWORDS)
        fh = any(k.lower() in dn for k in ALLOC_DEFENSE_KEYWORDS)
        if dh and not fh:
            d += 1
        elif fh and not dh:
            f += 1
        elif dh and fh:
            m += 1
        else:
            u += 1
            unrecognized.append(str(n.get("dn") or n.get("name")))
    denom = d + f
    if denom and d / denom > 0.6:
        tendency = "damage_oriented"
    elif denom and f / denom > 0.6:
        tendency = "defense_oriented"
    else:
        tendency = "mixed"
    conf = "high" if (m == 0 and u == 0) else "low"
    reason = None
    if conf == "low":
        reason = ("部分 allocMode 节点同时含伤害与防御关键词(%d)或节点名不在关键词表(%d: %s)，"
                  "倾向仅按识别出的单倾向节点判定" % (m, u, ",".join(unrecognized[:5])))
    return {"tendency": tendency, "damage_count": d, "defense_count": f,
            "mixed_node_count": m, "unrecognized_count": u,
            "confidence": conf, "unresolved_reason": reason}


EMPOWER_SIGNALS = ("EmpowersOtherSkill", "ModifiesNextSkill")


def _enabler_signal(g):
    """联动供能信号（组级，仅当组绑定为 wsX 专属时才有供能意义）：
    ① active_skill_types 含 EmpowersOtherSkill/ModifiesNextSkill；
    ② supports[].tags 含 trigger 且该组 role ∈ {utility, trigger}（触发源）；
    ③ active_skill_types 含 Buff 且无 HasReservation（主动释放的增益，非常驻光环/捷）。
    """
    st = g.get("active_skill_types") or []
    if any(s in st for s in EMPOWER_SIGNALS):
        return "empower:" + "/".join(s for s in EMPOWER_SIGNALS if s in st)
    if g.get("role") in ("utility", "trigger") and any(
            "trigger" in (sd.get("tags") or []) for sd in (g.get("support_details") or [])):
        return "trigger_source"
    if "Buff" in st and "HasReservation" not in st:
        return "active_buff"
    return None


def build_weapon_set_role(main_skill, group_out, alloc, p1, p2, dps_rows):
    """武器组角色（schema 1.2 枚举，优先级从高到低，规则见 BRIDGE.md）：
    enabler > defensive_pivot > dual_core > core_damage / secondary_damage / support。

    面板主组 DPS = 桥接层面板 mainSocketGroup 对应组在该武器组的 DPS 行（经 get_dps_rows）。
    """
    quad = main_skill.get("dps_quadruple") or {}
    core_ws = quad.get("weaponSet")
    panels = {1: p1, 2: p2}

    def panel_main_dps(ws):
        p = panels.get(ws) or {}
        if not p.get("ok"):
            return None
        msg = p.get("mainSocketGroup")
        for row in (dps_rows.get("rows") or []):
            if row.get("group") == msg and row.get("weaponSet") == ws:
                return row.get("dps")
        return None

    def dps_scan_reason(ws):
        """这个组为什么没有行：★ 限定组没扫，还是真的没有"""
        _mode = dps_rows.get("mode") or "unknown"
        _msg = (panels.get(ws) or {}).get("mainSocketGroup")
        if _mode == "limited":
            _sg = dps_rows.get("scannedGroups") or []
            if _msg is not None and _msg in _sg:
                return None          # ★ 扫过了却没这行 -> 不是口径问题
            return ("limited scan: group %s not in scannedGroups %s (not scanned, not absent)"
                    % (_msg, _sg))
        if _mode == "unknown":
            # ★ 旧产物（数组）-> ★ 口径不可判定，★ 不猜是 limited 还是 full
            return "mode unknown, 口径不可判定"
        return None                # ★ full -> 值本身就是事实，无需 reason


    def def_sum(ws):
        p = panels.get(ws) or {}
        if not p.get("ok"):
            return None
        pl = p.get("panel") or {}
        return (pl.get("evasion") or 0) + (pl.get("armour") or 0) + (pl.get("energyShield") or 0)

    def bound_ids(ws, pred):
        return [g["id"] for g in group_out
                if pred(g) and g.get("bound_weapon_set") in ("both", "ws%d" % ws)]

    core_dps = panel_main_dps(core_ws)
    tends = {ws: classify_alloc_tendency(alloc.get("ws%d" % ws) or []) for ws in (1, 2)}

    # ---- 高优先级规则：enabler / defensive_pivot（dual_core 需两套都未命中才生效）----
    assigned = {}
    for ws in (1, 2):
        other = 3 - ws
        tgt_main = bound_ids(other, lambda g: g.get("role") == "main_damage")
        hits = [{"source_group_id": g["id"], "signal": _enabler_signal(g)}
                for g in group_out
                if g.get("bound_weapon_set") == "ws%d" % ws and _enabler_signal(g)]
        if hits and tgt_main:
            assigned[ws] = ("enabler",
                            "联动供能型：ws%d 专属组命中供能信号，另一套武器组含 main_damage 组 %s" % (ws, tgt_main),
                            {"enabler_source_groups": hits,
                             "enabler_target_main_damage_group_ids": tgt_main})
            continue
        d_self, d_other = def_sum(ws), def_sum(other)
        pdps = panel_main_dps(ws)
        if (bound_ids(ws, lambda g: g.get("role") == "secondary_damage")
                and bound_ids(other, lambda g: g.get("role") == "secondary_damage")
                and d_self and d_other and pdps is not None and core_dps
                and d_self >= d_other * 1.20 and pdps < core_dps * 0.50):
            assigned[ws] = ("defensive_pivot",
                            "防御切换型：两套均含 damage_candidate 组；ws%d 防御面板(evasion+armour+energyShield)"
                            "为另一套的 %.0f%%（>=120%%）且面板主组 DPS 占主输出 %.1f%%（<50%%）"
                            % (ws, d_self / d_other * 100, pdps / core_dps * 100),
                            {"defense_sum_ws%d" % ws: d_self, "defense_sum_ws%d" % other: d_other,
                             "defense_ratio": round(d_self / d_other, 4),
                             "dps_ratio_vs_core": round(pdps / core_dps, 4)})

    if not assigned:
        d1, d2 = panel_main_dps(1), panel_main_dps(2)
        t1, t2 = tends[1]["tendency"], tends[2]["tendency"]
        if d1 and d2 and 0.5 <= d1 / d2 <= 2.0 and t1 == "damage_oriented" and t2 == "damage_oriented":
            ev = {"panel_dps_ratio_ws1_over_ws2": round(d1 / d2, 4),
                  "ws1_tendency": t1, "ws2_tendency": t2}
            assigned[1] = assigned[2] = ("dual_core",
                                         "双核心型：两套面板主组 DPS 比值 %.2f 在 0.5~2.0 之间且两套倾向均 damage_oriented"
                                         % (d1 / d2), ev)

    out = {}
    for ws in (1, 2):
        key = "ws%d" % ws
        panel = panels.get(ws) or {}
        tend = tends[ws]
        main_bound = bound_ids(ws, lambda g: g.get("role") == "main_damage")
        sec_ids = bound_ids(ws, lambda g: g.get("role") == "secondary_damage")
        pdps = panel_main_dps(ws)
        ratio = (pdps / core_dps) if (pdps is not None and core_dps) else None
        _reason = dps_scan_reason(ws)
        ev = {"bound_main_damage_group_ids": main_bound,
              "secondary_damage_group_ids": sec_ids,
              "alloc_damage_count": tend["damage_count"],
              "alloc_defense_count": tend["defense_count"],
              "panel_main_group_dps": pdps,
              "ratio_vs_core": round(ratio, 4) if ratio is not None else None}
        if _reason:
            # ★ null 必带 reason（★ 不改成 0，也不猜）
            ev["panel_main_group_dps_reason"] = _reason
            ev["ratio_vs_core_reason"] = _reason
        if ws in assigned:
            role, rule, extra = assigned[ws]
            ev.update(extra)
            out[key] = {"role": role, "confidence": "high", "evidence": ev,
                        "alloc_mode_tendency": tend, "rule": rule}
            continue
        if ws == core_ws and main_bound:
            ev["ratio_vs_core"] = 1.0
            out[key] = {"role": "core_damage", "confidence": "high", "evidence": ev,
                        "alloc_mode_tendency": tend,
                        "rule": "主输出组所属武器组（dps_quadruple.weaponSet）且其绑定组含 main_damage"}
            continue
        if not panel.get("ok"):
            out[key] = {"role": "support", "confidence": "low", "evidence": ev,
                        "unresolved_reason": panel.get("reason") or "面板不可用（单武器组构筑）",
                        "alloc_mode_tendency": tend,
                        "rule": "面板不可用 → support + low（不猜）"}
            continue
        if (ratio is not None and ratio >= 0.10) or sec_ids:
            role = "secondary_damage"
            rule = ("面板主组 DPS 占主输出武器组面板主组 DPS %.1f%% >= 10%%" % (ratio * 100)
                    if (ratio is not None and ratio >= 0.10)
                    else "绑定的 secondary_damage 组数 > 0")
        else:
            role, rule = "support", "不含 main_damage、面板主组 DPS 占比 < 10% 且无绑定 secondary_damage 组"
        out[key] = {"role": role, "confidence": "high", "evidence": ev,
                    "alloc_mode_tendency": tend, "rule": rule}
    return out


def build_cross_weapon_set_links(group_out):
    """跨武器组联动：源组绑定为 wsX 专属（不含 both）且命中联动信号，目标组为另一套的伤害组。

    mechanism 枚举：empower（EmpowersOtherSkill/ModifiesNextSkill）、
    trigger（Triggers 且 supports 含 trigger tag）、buff_reservation（Buff 且 HasReservation）。
    both 绑定组在两套计算环境中都生效，不算跨组专属源。空是合法结果（note 显式说明）。
    """
    links = []
    for g in group_out:
        bw = g.get("bound_weapon_set")
        if bw not in ("ws1", "ws2"):
            continue
        src_ws = int(bw[-1])
        tgt_ws = 3 - src_ws
        st = g.get("active_skill_types") or []
        mech = None
        if any(s in st for s in EMPOWER_SIGNALS):
            mech = "empower"
        elif "Triggers" in st and any("trigger" in (sd.get("tags") or [])
                                      for sd in (g.get("support_details") or [])):
            mech = "trigger"
        elif "Buff" in st and "HasReservation" in st:
            mech = "buff_reservation"
        if not mech:
            continue
        in_tgt = lambda x: x.get("bound_weapon_set") in ("both", "ws%d" % tgt_ws)
        tgt_main = [x["id"] for x in group_out if x.get("role") == "main_damage" and in_tgt(x)]
        tgt_sec = [x["id"] for x in group_out if x.get("role") == "secondary_damage" and in_tgt(x)]
        ev = {"mechanism": mech, "source_group_id": g["id"],
              "source_active_skill": g.get("active_skill")}
        if tgt_main:
            links.append({"source_group_id": g["id"], "source_weapon_set": bw,
                          "target_group_id": tgt_main[0], "target_weapon_set": "ws%d" % tgt_ws,
                          "mechanism": mech, "confidence": "high",
                          "evidence": dict(ev, target_role="main_damage")})
        elif len(tgt_sec) == 1:
            links.append({"source_group_id": g["id"], "source_weapon_set": bw,
                          "target_group_id": tgt_sec[0], "target_weapon_set": "ws%d" % tgt_ws,
                          "mechanism": mech, "confidence": "high",
                          "evidence": dict(ev, target_role="secondary_damage")})
        else:
            reason = ("另一套武器组无伤害组（main_damage/secondary_damage 均无）" if not tgt_sec
                      else "另一套武器组有多个 secondary_damage 组 %s，无法确定目标组（不猜）" % tgt_sec)
            links.append({"source_group_id": g["id"], "source_weapon_set": bw,
                          "target_group_id": None, "target_weapon_set": "ws%d" % tgt_ws,
                          "mechanism": mech, "confidence": "low",
                          "unresolved_reason": reason, "evidence": ev})
    note = ("无跨组专属联动（辅助/供能组均绑定 both，两套武器组共用生效，不存在只绑一套的专属源组）"
            if not links else "%d 条跨组专属联动" % len(links))
    return {"links": links, "count": len(links), "note": note}


def build_panel_comparability(bridge, weapon_set_role):
    """面板可比性判定（通用规则，不含任何角色/装备/数量信息）。

    规则：当角色存在多武器组，且 PoB2 在资源计算里发生了"某资源 -> 目标资源"的转换时，
    目标资源类数值（Mana 及其派生，如 per-100-mana 增伤）按**当前武器组**口径计算；
    游戏端两套武器组同时在身，另一武器组的装备不参与 PoB2 的计算环境。
    -> 这类数值不可与游戏内直接比较（只同口径可比）。
    判据全部来自结构层/产物，不硬编码角色名、角色 ID、装备或数量。
    """
    multi_ws = ("ws1" in (weapon_set_role or {})) and ("ws2" in (weapon_set_role or {}))
    facts = bridge.get_resource_conversion_facts()
    convs = facts.get("conversions") or [] if facts.get("ok") else []
    targets = sorted({c.get("to") for c in convs if c.get("to")})
    affected = bool(convs) and multi_ws
    return {
        "multi_weapon_set": multi_ws,
        "resource_conversions": convs,
        "affected_resources": targets if affected else [],
        "not_directly_comparable": affected,
        "note": ("多武器组 + 资源转换：目标资源类数值按当前武器组口径计算，"
                 "游戏端两套武器组同时在身 -> 不可与游戏内直接比较（PoB2 不支持武器组切换，issue #510）"
                 if affected else "未检出影响面板可比性的条件"),
    }


def build_pob2_computation_boundaries(group_out, links):
    """PoB2 计算边界：每个联动/辅助组对主输出的效果 PoB2 是否计入主输出数字。

    computed 枚举 true/false/partial（+ null=无法确定，confidence=low，不猜）：
    - true：常驻光环/捷（HasReservation）与 both 绑定的常驻 Buff——PoB2 纳入计算环境；
    - false：跨武器组增益（issue #510: Damage calculation doesn't support effects from a
      different weapon set；Calcs.lua:314-326 crossSetSkill 在自身武器组 env 计算）；
    - partial：触发型——触发伤害计入，触发源增益不计入主输出环境。
    依据：PoB2 issue #510 + Calcs.lua:314-326（crossSetSkill 用 weaponSetEnvs[groupSet]）。
    """
    link_by_src = {l["source_group_id"]: l for l in links["links"]}
    entries = []
    for g in group_out:
        role = g.get("role")
        st = g.get("active_skill_types") or []
        bw = g.get("bound_weapon_set")
        lk = link_by_src.get(g["id"])
        if lk and lk["mechanism"] == "trigger":
            computed, mech = "partial", "trigger"
            reason = "触发伤害计入，触发源增益不计入主输出环境（跨组触发源，PoB2 issue #510）"
        elif lk:
            computed, mech = "false", lk["mechanism"]
            reason = "PoB2 跨武器组增益不支持（issue #510：Damage calculation doesn't support effects from a different weapon set）"
        elif role in ("aura", "herald"):
            computed, mech = "true", "aura_persistent" if role == "aura" else "herald_persistent"
            reason = "常驻光环/捷（HasReservation），PoB2 将其效果纳入计算环境"
        elif role == "trigger":
            computed, mech = "partial", "trigger_meta"
            reason = "触发伤害计入，触发源增益不计入主输出环境"
        elif role == "utility" and bw == "both" and "Buff" in st and "HasReservation" in st:
            computed, mech = "true", "buff_persistent"
            reason = "常驻 Buff（HasReservation）绑定 both，PoB2 在两套武器组计算环境中均纳入"
        elif role == "utility" and bw == "both":
            computed, mech = None, "unrecognized"
            reason = "非常驻 Buff 或机制未识别，PoB2 是否纳入计算环境未验证（不猜）"
        elif role in ("aura", "herald", "utility", "trigger"):
            computed, mech = "false", "cross_set_" + role
            reason = "PoB2 跨武器组增益不支持（issue #510）"
        else:
            continue
        entries.append({"group_id": g["id"], "active_skill": g.get("active_skill"),
                        "role": role, "mechanism": mech, "computed": computed,
                        "confidence": "high" if computed else "low", "reason": reason})
    counts = {"true": sum(1 for e in entries if e["computed"] == "true"),
              "false": sum(1 for e in entries if e["computed"] == "false"),
              "partial": sum(1 for e in entries if e["computed"] == "partial"),
              "unresolved": sum(1 for e in entries if e["computed"] is None)}
    decl = load_declarations(HERE)
    nm_entries = decl.get("entries") or []
    return {"entries": entries, "counts": counts,
            "pob2_not_modeled": {"entries": nm_entries, "count": len(nm_entries),
                                 "source": "POB2-NOT-MODELED.md",
                                 "note": "PoB2 不建模词缀声明（与 true/false/partial 并列）：闸门据此放行、不计入失败，清单供核对"},
            "note": ("computed=true：PoB2 纳入主输出计算环境；false：跨武器组增益不计入（issue #510）；"
                     "partial：触发伤害计入、触发源增益不计入；null：无法确定（confidence=low，不猜）。"
                     "false/partial 依据：PoB2 issue #510 + Calcs.lua:314-326；"
                     "pob2_not_modeled：见 POB2-NOT-MODELED.md（每条含追溯依据）")}


def build_skill_group_bindings(group_out, alloc):
    """每个技能组绑定的武器组与 allocMode 节点（both 组按两套武器组合并判倾向）。"""
    out = []
    for g in group_out:
        bw = g.get("bound_weapon_set")
        if bw == "ws1":
            src = [(1, alloc.get("ws1") or [])]
        elif bw == "ws2":
            src = [(2, alloc.get("ws2") or [])]
        else:
            src = [(1, alloc.get("ws1") or []), (2, alloc.get("ws2") or [])]
        names = [{"weapon_set": w, "name": str(n.get("dn") or n.get("name"))}
                 for w, lst in src for n in lst]
        tend = classify_alloc_tendency([n for _, lst in src for n in lst])
        out.append({"group_id": g["id"], "active_skill": g.get("active_skill"),
                    "role": g.get("role"), "bound_weapon_set": bw,
                    "alloc_mode_node_count": len(names),
                    "alloc_mode_node_names": names,
                    "alloc_mode_tendency": tend["tendency"],
                    "alloc_mode_tendency_confidence": tend["confidence"],
                    "alloc_mode_tendency_unresolved_reason": tend["unresolved_reason"]})
    return out


def build_support_to_main(group_out, weapon_set_role):
    """辅助组（aura/herald/utility/trigger）按绑定关系分三桶；只标记服务关系，
    DPS 贡献量化归边际扫描（marginal_scan/pareto），结构层不做。"""
    core_ws = next((ws for ws in (1, 2)
                    if (weapon_set_role.get("ws%d" % ws) or {}).get("role") == "core_damage"), None)
    support_ws = None if core_ws is None else (3 - core_ws)

    def entry(g):
        return {"group_id": g["id"], "active_skill": g.get("active_skill"),
                "role": g.get("role"), "bound_weapon_set": g.get("bound_weapon_set")}

    both, core_b, sup_b = [], [], []
    for g in group_out:
        if g.get("role") not in ("aura", "herald", "utility", "trigger"):
            continue
        bw = g.get("bound_weapon_set")
        if bw == "both":
            both.append(entry(g))
        elif core_ws and bw == "ws%d" % core_ws:
            core_b.append(entry(g))
        elif support_ws and bw == "ws%d" % support_ws:
            sup_b.append(entry(g))
    return {"bound_both": both, "bound_core_ws": core_b, "bound_support_ws": sup_b,
            "note": "只标记哪些辅助组在服务主输出；DPS 贡献量化归边际扫描（marginal_scan/pareto）"}


def build_skills_without_group(bridge, char):
    """国服数据里有、但 PoB2 未建为技能组的技能（结构化判定，不用技能名语言去猜）。

    判据：PoB2 每个技能组有"组签名" = 主技能名 + 辅助宝石序列；
    char_data 每个技能有同样结构。签名对不上（先精确匹配主技能+辅助序列，
    再退一步只比主技能名）的技能，就是 PoB2 未成组的技能 —— 例如 companion/召唤物
    在 PoE2 里不进 socket groups，其伤害也不进 build 主输出。
    """
    if not char:
        return []
    sg = bridge.get_skill_groups()
    if not sg.get("ok"):
        return []
    mains = set()
    sigs = set()
    for g in (sg.get("socketGroups") or []):
        gems = g.get("gems") or []
        main = next((gm.get("name") for gm in gems if not gm.get("support")), None)
        sups = tuple(gm.get("name") for gm in gems if gm.get("support"))
        if main:
            mains.add(main)
            sigs.add((main, sups))
    out = []
    seen = {}
    for sk in (char.get("skills") or []):
        main = sk.get("typeLine")
        if not main:
            continue
        sups = tuple(si.get("typeLine") for si in (sk.get("socketedItems") or []) if si.get("support"))
        if (main, sups) in sigs or main in mains:
            continue
        seen.setdefault(main, []).append(list(sups))
    for name, sups in seen.items():
        out.append({"skill": name, "support_sets": sups})
    return out


ZERO_OUTPUT_VERDICTS = {
    "support_only": "辅助/工具类组，0 属正常（不是输出源）",
    "mechanism_unmodeled": "PoB2 未识别该组机制，该组伤害不可算（不能作为输出源）",
    "unexplained_zero": "该组 DPS=0，原因未验证（不猜）",
    "role_unknown": "role 未知，DPS=0 原因未验证（不猜）",
}


def _ground_group(gid, group_facts):
    """对某个组做机制 grounding（查 PoB2 的 GGG 数据与 ModParser），给出出处。

    组 -> 英文技能名走 bridge 的 groupFacts（PoB2 自己解析的主技能名，不是我们编的）。
    查不到就返回 None（不猜、不下结论）。
    """
    try:
        import ground
    except Exception:
        return None
    name = None
    for g in (group_facts or []):
        if g.get("group") == gid:
            name = ((g.get("activeSkill") or {}).get("name"))
            break
    if not name:
        return None
    try:
        r = ground.ground(name)
    except Exception:
        return None
    if r.get("verdict") == "skipped":
        return None
    return {"skill": name, "verdict": r.get("verdict"), "note": r.get("note"),
            "ggg": (r.get("ggg") or [])[:2], "parser": (r.get("parser") or [])[:2]}


def build_output_source_audit(group_out, boundary_entries, group_facts=None):
    """输出源体检（通用检查，不针对任何具体角色或 BD）。

    判定每个技能组是"可算的输出源"还是"算不了的组"：
      - DPS > 0                      -> 可算的输出源
      - role 缺失                     -> role_unknown
      - 机制未被 PoB2 识别（不论 role）    -> mechanism_unmodeled（优先：PoB2 连机制都不认）
      - role 属于辅助/工具/光环/旗帜/位移/触发 -> support_only（这类组 0 属正常）
      - role 属于伤害类但机制已识别        -> unexplained_zero（原因未验证）
    """
    unrec = {e.get("group_id") for e in (boundary_entries or []) if e.get("computed") is None}
    computable = []
    zero = []
    for g in (group_out or []):
        gid = g.get("id")
        role = g.get("role")
        ev = g.get("evidence") or {}
        dps = ev.get("dps") or 0
        item = {"group_id": gid, "skill": g.get("active_skill"), "role": role,
                "dps": dps, "weapon_set": ev.get("dpsWeaponSet")}
        if dps > 0:
            computable.append(item)
            continue
        if role is None:
            verdict = "role_unknown"
        elif gid in unrec:
            # 机制未被 PoB2 识别 —— 比"辅助类天生 0 属正常"更强的事实，优先判定
            verdict = "mechanism_unmodeled"
        elif role in ("utility", "aura", "herald", "movement", "trigger"):
            verdict = "support_only"
        else:
            verdict = "unexplained_zero"
        item["verdict"] = verdict
        item["message"] = ZERO_OUTPUT_VERDICTS[verdict]
        if verdict == "mechanism_unmodeled":
            # 机制未识别 -> 查 PoB2 的 GGG 数据/ModParser，给出"到底缺在哪"的出处
            item["grounding"] = _ground_group(gid, group_facts)
        zero.append(item)
    return {
        "computable_output_sources": computable,
        "zero_output_groups": zero,
        "counts": {
            "computable": len(computable),
            "zero_total": len(zero),
            "mechanism_unmodeled": sum(1 for z in zero if z["verdict"] == "mechanism_unmodeled"),
            "support_only": sum(1 for z in zero if z["verdict"] == "support_only"),
            "unexplained_zero": sum(1 for z in zero if z["verdict"] == "unexplained_zero"),
            "role_unknown": sum(1 for z in zero if z["verdict"] == "role_unknown"),
        },
        "note": ("输出源体检：可算的输出源 = PoB2 给出了伤害的组；算不了的组按 role 与机制识别状态分类。"
                 "判定规则通用，不针对具体角色或 BD。"),
    }


def _current_deviations(data_dir=None):
    """当前角色的面板偏差（实测）：PoB2 面板 vs 国服 API 面板，逐字段。

    不再使用硬编码的偏差表 —— 偏差必须按当前角色实测得出（换角色即失效）。
    ★ data_dir：★ 当前角色的产物目录（★ 必须传对，★ 否则会跑到 kit 目录 -> ★ 偏差算不出来）
    """
    try:
        import panel_crosscheck
        r = panel_crosscheck.run(data_dir=data_dir)
    except Exception as e:
        return {"ok": False, "deviations": [], "note": "偏差实测异常：%s" % str(e)[:100]}
    out = {"ok": bool(r.get("ok")), "deviations": [], "note": r.get("note") or ""}
    for x in (r.get("rows") or []):
        if x.get("weapon_set") != "ws1" or x.get("status") == "match":
            continue
        out["deviations"].append({
            "key": x.get("field"), "label": x.get("label"),
            "cn": x.get("cn"), "pob2": x.get("pob2"), "delta": x.get("delta"),
            "note": x.get("note") or "",
            "deviation": "国服 %s · PoB2 %s（Δ %s）" % (x.get("cn"), x.get("pob2"), x.get("delta")),
            "cause": x.get("note") or "（差异已定位到字段层，具体来源未定位）",
            "owner": "PoB2 侧口径差异（按当前角色实测得出，非硬编码）",
        })
    return out


def main():
    ap = argparse.ArgumentParser(description="BD 结构提取层（只经桥接层读数据）")
    ap.add_argument("--data-dir", default=None, help="管线产物目录（默认 poe2/data）")
    ap.add_argument("--out", default=None, help="输出 build_structure.json 路径")
    a = ap.parse_args()

    data_dir = Path(a.data_dir) if a.data_dir else (HERE / "data")
    out_path = Path(a.out) if a.out else (HERE / "build_structure.json")
    b = Bridge(data_dir)

    # ---- 闸门/strict：红即拒绝（不产出结构）----
    gates = b.check_gates()
    if not gates.get("ok"):
        print("闸门拒绝，不产出结构: %s" % gates.get("reason"))
        return 2

    # ---- 只经桥接层取数据 ----
    main_dps = b.get_main_dps()
    groups = b.get_group_facts()
    dps_rows = b.get_dps_rows()
    alloc = b.get_alloc_mode_facts()
    jewels = b.get_jewel_facts()
    motes = b.get_mote_facts()
    ascs = b.get_ascendancy_facts()
    items = b.get_equipped_items()
    jewel_text = b.get_jewels()
    p1 = b.get_panel_by_weapon_set(1)
    p2 = b.get_panel_by_weapon_set(2)
    devs = _current_deviations(data_dir)
    # 转换层输入（char_data.json）：仅用于判定"PoB2 未成组的技能"（签名匹配），
    # 不参与任何数值/角色判定。
    _char_path = (data_dir / "char_data.json")
    _char = json.loads(_char_path.read_text(encoding="utf-8")) if _char_path.is_file() else {}
    skills_without_group = build_skills_without_group(b, _char)
    # 单武器组构筑：PoB2 可能只产出 ws1 面板。此时 ws2 面板不可用是正常情况，
    # 不应让整个结构提取失败（改记 unresolved）。
    has_ws2 = bool(p2.get("ok"))
    if not has_ws2:
        p2 = {"ok": False, "reason": "本构筑无武器组 2 面板（单武器组构筑）",
              "weaponSet": 2, "panel": {}}

    need = [("get_main_dps", main_dps), ("get_group_facts", groups), ("get_dps_rows", dps_rows),
            ("get_alloc_mode_facts", alloc), ("get_jewel_facts", jewels), ("get_mote_facts", motes),
            ("get_ascendancy_facts", ascs), ("get_equipped_items", items), ("get_jewels", jewel_text),
            ("get_panel_by_weapon_set(1)", p1)]
    bad = [(n, r.get("reason")) for n, r in need if not r.get("ok")]
    if bad:
        print("桥接层拒绝，不产出结构: %s" % bad)
        return 2

    # ---- DPS 行：按 (group, weaponSet) 归集，找最高 ----
    rows = dps_rows.get("rows") or []
    by_gws = {}
    for r in rows:
        key = (r.get("group"), r.get("weaponSet"))
        cur = by_gws.get(key)
        if cur is None or (r.get("dps") or 0) > (cur.get("dps") or 0):
            by_gws[key] = r
    max_dps = max((r.get("dps") or 0) for r in rows) if rows else 0
    max_row = next((r for r in rows if (r.get("dps") or 0) == max_dps), None) if rows else None

    # 每个 group 的最高 DPS（用于 main/secondary 判定）
    dps_by_group = {}
    for (g, ws), r in by_gws.items():
        cur = dps_by_group.get(g)
        if cur is None or (r.get("dps") or 0) > (cur.get("dps") or 0):
            dps_by_group[g] = {"dps": r.get("dps"), "weaponSet": ws, "skill": r.get("skill"),
                               "isMax": (r.get("dps") or 0) == max_dps}

    # ---- 角色判定（两阶段）----
    # 阶段一：按 PoB2 原生标签定角色种类（aura/herald/trigger/movement/utility/damage_candidate）
    kinds = []
    unknown_mechanics = []
    for gf in groups.get("groups") or []:
        kind, rule, evidence = classify_role_kind(gf)
        kinds.append({"gf": gf, "kind": kind, "rule": rule, "evidence": evidence})
        if rule == "fallback_unclassified":
            unknown_mechanics.append({
                "type": "unknown_mechanic",
                "source": "socket_group:%s" % gf.get("group"),
                "description": ("技能 %s 的 PoB2 标签未命中任何 role 规则（gemType=%s, tags=%s）"
                                 % (evidence.get("gemType"), evidence.get("gemTags"), evidence.get("skillTypes"))),
                "confidence": "low",
                "rawSource": {"group": gf.get("group"), "activeSkill": gf.get("activeSkill"),
                              "supports": gf.get("supports")},
            })
        kinds[-1]["gf"] = gf

    # 阶段二：可当选组里按（组 × 武器组）DPS 排名 → main_damage / secondary_damage
    # 可当选集合 = {damage_candidate, trigger}：trigger 组不再被排除——
    # DPS 为 0 或 null 时自然不会当选；若它是最高 DPS，它就是主输出。
    # 排除集合 = {aura, herald, utility, movement}（含 fallback 未分类的 utility）。
    eligible_kinds = {"damage_candidate", "trigger"}
    cand = []
    for k in kinds:
        if k["kind"] in eligible_kinds:
            g = k["gf"].get("group")
            dps = dps_by_group.get(g)
            if dps:
                cand.append((dps.get("dps") or 0, g))
    cand.sort(reverse=True)
    main_group_id = cand[0][1] if cand else None
    for k in kinds:
        gf = k["gf"]
        role = k["kind"]
        if role == "damage_candidate":
            role = "main_damage" if gf.get("group") == main_group_id else "secondary_damage"
        elif role == "trigger" and gf.get("group") == main_group_id:
            role = "main_damage"
        dps = dps_by_group.get(gf.get("group"))
        k["role"] = role
        k["evidence"] = dict(k["evidence"])
        k["evidence"]["dps"] = dps.get("dps") if dps else None
        k["evidence"]["dpsWeaponSet"] = dps.get("weaponSet") if dps else None

    group_out = []
    for k in kinds:
        gf = k["gf"]
        active = gf.get("activeSkill") or {}
        supports = gf.get("supports") or []
        rule = k["rule"]
        # 伤害组（main/secondary）的 DPS 完整性：evidence.dps 为 null 时降 confidence，
        # 并附 unresolved_reason，不得静默留空。
        dps_missing = (k["role"] in ("main_damage", "secondary_damage")
                       and k["evidence"].get("dps") is None)
        conf = "high" if rule != "fallback_unclassified" else "low"
        unresolved = None
        if rule == "fallback_unclassified":
            unresolved = "PoB2 标签未命中已知 role 规则"
        if dps_missing:
            conf = "low"
            unresolved = ((unresolved + "；") if unresolved else "") + \
                "all_skill_dps.json 无该组 DPS 行（扫描产物缺行），伤害量无法确证"
        group_out.append({
            "id": gf.get("group"),
            "label": gf.get("label") or "",
            "active_skill": active.get("name") or "",
            "active_skill_gem_type": active.get("gemType") or "",
            "active_skill_types": active.get("skillTypes") or [],
            "active_skill_tags": active.get("tags") or [],
            "supports": [s.get("name") for s in supports],
            "support_details": [{"name": s.get("name"), "gem_type": s.get("gemType"),
                                 "tags": s.get("tags") or [],
                                 "gem_family": s.get("gemFamily") or ""} for s in supports],
            "bound_weapon_set": gf.get("boundWeaponSet") or "",
            "role": k["role"],
            "confidence": conf,
            "source_tool": "get_group_facts() + get_dps_rows()",
            "unresolved_reason": unresolved,
            "rule": rule,
            "evidence": k["evidence"],
        })

    # ---- 主输出技能 ----
    # 规则：遍历所有 (组 × 武器组) 组合取 DPS 最高者，且该组 role 不得为 aura/herald/utility/movement。
    # trigger 不排除：DPS 为 0/null 自然不会当选；若它是最高 DPS，它就是主输出。
    excluded_roles = {"aura", "herald", "utility", "movement"}
    role_by_group = {g["id"]: g["role"] for g in group_out}
    eligible = []
    for (g, ws), r in by_gws.items():
        if role_by_group.get(g) in excluded_roles:
            continue
        eligible.append((r.get("dps") or 0, g, ws, r))
    if eligible:
        eligible.sort(reverse=True)
        top_dps, top_g, top_ws, top_row = eligible[0]
    else:
        top_dps, top_g, top_ws, top_row = max_dps, (max_row or {}).get("group"), (max_row or {}).get("weaponSet"), max_row

    # 四元组与桥接层 get_main_dps() 同口径（桥接层对 dps/avgHit/crit 四舍五入到 1 位）
    main_quad = {
        "group": top_row.get("group") if top_row else None,
        "weaponSet": top_row.get("weaponSet") if top_row else None,
        "avgHit": round(top_row.get("avgHit"), 1) if top_row and top_row.get("avgHit") is not None else None,
        "crit": round(top_row.get("crit"), 1) if top_row and top_row.get("crit") is not None else None,
    }
    # 四元组口径必须与桥接层 get_main_dps() 一致（组号/武器组/每次命中/暴击）
    quad_ok = (main_dps.get("group") == main_quad["group"]
               and main_dps.get("weaponSet") == main_quad["weaponSet"])
    main_skill = {
        "socket_group_id": main_quad["group"],
        "skill_name": (top_row or {}).get("skill") or "",
        "weapon_set": main_quad["weaponSet"],
        "dps_quadruple": main_quad,
        "dps": (top_row or {}).get("dps"),
        "caliber": main_dps.get("caliber"),
        "confidence": "high" if (quad_ok and top_row and (top_row.get("dps") or 0) > 0) else "low",
        "unresolved_reason": (None if (quad_ok and top_row and (top_row.get("dps") or 0) > 0)
                              else "与桥接层 get_main_dps() 口径不一致或主输出 DPS 为 0，未能确证主输出"),
        "source_tool": "get_main_dps() + get_dps_rows() + get_group_facts()",
        "rule": "max_dps_over(group x weapon_set) excluding roles{aura,herald,utility,movement}",
    }

    # ---- archetype ----
    main_group_fact = next((gf for gf in (groups.get("groups") or []) if gf.get("group") == main_quad["group"]), None)
    if main_group_fact:
        active = main_group_fact.get("activeSkill") or {}
        arch, arch_rule, arch_ev = classify_archetype(active, main_group_fact.get("supports") or [])
        arch_conf = "high" if arch_rule and not arch_rule.startswith("skill_type:unknown") else "medium"
    else:
        arch, arch_rule, arch_ev, arch_conf = None, None, {}, "low"
    archetype = {
        "primary_tag": arch,
        "secondary_tags": [],
        "confidence": arch_conf,
        "unresolved_reason": (None if arch else "未找到主输出组，archetype 无法判定"),
        "source_tool": "get_group_facts()",
        "rule": arch_rule,
        "evidence": arch_ev,
    }
    # 副标签：从主输出组辅助宝石标签分布里提取（已在 evidence 里），并显式列出
    sup_tags = set()
    for s in ((main_group_fact or {}).get("supports") or []):
        sup_tags.update(s.get("tags") or [])
    secondary = []
    for tag, keys in ARCHETYPE_BY_GEM_TAG:
        if tag != arch and sup_tags & keys:
            secondary.append(tag)
    archetype["secondary_tags"] = sorted(secondary)

    # ---- weapon_set_usage ----
    ws_usage = {}
    for ws in (1, 2):
        panel = p1 if ws == 1 else p2
        if not panel.get("ok"):
            ws_usage["ws%s" % ws] = {
                "weapon_set": ws, "available": False,
                "reason": panel.get("reason"),
                "bound_socket_groups": [g["id"] for g in group_out if g.get("bound_weapon_set") in ("both", "ws%s" % ws)],
                "alloc_mode_nodes": [], "alloc_mode_node_count": 0,
                "mainGroup": None, "mainGroupSkill": None,
                "confidence": "low",
                "unresolved_reason": panel.get("reason"),
                "source_tool": "get_alloc_mode_facts()（面板不可用）",
            }
            continue
        bound = [g["id"] for g in group_out if g.get("bound_weapon_set") in ("both", "ws%s" % ws)]
        alloc_nodes = alloc.get("ws%s" % ws) or []
        ws_usage["ws%s" % ws] = {
            "weapon_set": ws,
            "bound_socket_groups": bound,
            "alloc_mode_nodes": [{"id": n.get("id"), "name": n.get("name")} for n in alloc_nodes],
            "alloc_mode_node_count": len(alloc_nodes),
            "confidence": "high",
            "source_tool": "get_group_facts() + get_alloc_mode_facts() + get_panel_by_weapon_set(%s)" % ws,
        }
    # 每个武器组的主组：取 PoB2 自己算出的面板主组
    # （get_panel_by_weapon_set 的 mainSocketGroup）——这是面板口径的权威来源，
    # 不能用 DPS 行反推：DPS 扫描按技能名去重，ws1 的伤害组可能被同名 ws2 组挤掉。
    for ws, panel in ((1, p1), (2, p2)):
        if not panel.get("ok"):
            continue
        ws_usage["ws%s" % ws]["mainGroup"] = panel.get("mainSocketGroup")
        ws_usage["ws%s" % ws]["mainGroupSkill"] = panel.get("groupName")
        ws_usage["ws%s" % ws]["mainGroupSource"] = "get_panel_by_weapon_set(%s).mainSocketGroup" % ws

    # 面板差异字段（ws1 vs ws2）
    diff_fields = []
    if p1.get("ok") and p2.get("ok"):
        a1, a2 = p1.get("panel") or {}, p2.get("panel") or {}
        diff_fields = sorted(k for k in set(a1) | set(a2) if a1.get(k) != a2.get(k))
    elif not has_ws2:
        diff_fields = []
    ws_usage["panel_diff_fields"] = diff_fields
    ws_usage["panel_diff_note"] = ("ws1 与 ws2 面板不同的字段（桥接层 get_panel_by_weapon_set 双读）")
    # 已知偏差字段：从**实测**的 known_deviations 派生（与顶层同源，不再写死三条）。
    # 之前这里是常量 ["life", "fireResist", "dex"]，但 source_tool 标着
    # get_known_deviations() —— 常量冒充实测来源；实测里四条时它就少一条。
    _dev_fields = [d.get("key") for d in (devs.get("deviations") or []) if d.get("key")]
    ws_usage["known_deviations"] = {
        "fields": _dev_fields,
        "count": len(_dev_fields),
        "note": "当前角色实测到的 PoB2 已知偏差字段（与顶层 known_deviations 同源）；归属 PoB2，不修、不据此判定",
        "source_tool": "get_known_deviations()",
    }

    # ---- mechanic_dependencies ----
    deps = []
    # 珠宝改树机制的双证据：
    #   文本措辞（bridge get_jewels，按 GGG 原版措辞判定）与 PoB2 解析出的 jewelData 机制
    # 两者一致 → 机制"已声明"；再叠加 PoB2 侧实际生效计数 → 机制"已生效"。
    text_kinds = {}
    for jt in (jewel_text.get("jewels") or []):
        text_kinds[jt.get("slot")] = jt.get("treeImpact") or []
    # (1) 改树珠宝：PoB2 解析出的 jewelData 机制 + 实际生效证据
    for j in (jewels.get("jewels") or []):
        kinds = []
        for field, kind in JEWEL_TREE_MECHANICS:
            v = j.get(field)
            if field == "hasFuncList":
                if v:
                    kinds.append(kind)
            elif v:
                kinds.append(kind)
        if not kinds:
            continue
        leap_nodes = j.get("leapLikeAffectedNodes") or []
        # 实际生效证据（PoB2 侧计数）
        evidence = {
            "radiusAllocatedNodes": j.get("radiusAllocatedNodes"),
            "radiusNotableNodes": j.get("radiusNotableNodes"),
            "keystoneAllocatedNodes": j.get("keystoneAllocatedNodes"),
            "keystoneDisconnectedNodes": j.get("keystoneDisconnectedNodes"),
            "alternateStartAllocatedNodes": j.get("alternateStartAllocatedNodes"),
            "leapLikeAffectedNodes": leap_nodes,
        }
        # 每种机制各自对应的"实际生效"证据（机制不同，证据口径也不同，不能混用）。
        # resonance_unconnected_alloc → PoB2 原生标记 node.intuitiveLeapLikesAffecting
        #   （该标记由"可脱离连接分配"类珠宝填充，是最直接的生效证据）
        # alternate_class_start_alloc → 该职业起点的 path 链上存在已分配节点
        # radius_stat_rewrite / radius_jewel_func → 该珠宝半径内的已分配 notable 节点数
        eff_by_mech = {
            "resonance_unconnected_alloc": len(leap_nodes),
            "alternate_class_start_alloc": j.get("alternateStartAllocatedNodes") or 0,
            "radius_stat_rewrite": j.get("radiusNotableNodes") or 0,
            "radius_jewel_func": j.get("radiusNotableNodes") or 0,
        }
        active_mechs = [k for k in kinds if eff_by_mech.get(k, 0) > 0]
        declared_only = [k for k in kinds if eff_by_mech.get(k, 0) <= 0]
        evidence["effectByMechanic"] = eff_by_mech
        evidence["modTextKinds"] = text_kinds.get(j.get("slot")) or []
        evidence["mechanicSources"] = {
            "modText": "get_jewels() 按 GGG 原版措辞判定",
            "parsed": "get_jewel_facts() 按 PoB2 解析出的 jewelData 判定",
            "effect": "get_jewel_facts() 的实际生效节点计数",
        }
        deps.append({
            "type": "timeless_jewel_tree_override",
            "source": "jewel:%s (%s)" % (j.get("slot"), j.get("name")),
            "description": ("珠宝改树机制 %s；实际生效 %s；声明但未生效 %s"
                            % (",".join(kinds), ",".join(active_mechs) or "无",
                               ",".join(declared_only) or "无")),
            "confidence": "high" if active_mechs else "low",
            "unresolved_reason": (None if active_mechs else
                                  "PoB2 解析出改树机制，但当前天赋分配中没有该机制实际生效的节点"),
            "mechanisms": kinds,
            "activeMechanisms": active_mechs,
            "declaredOnlyMechanisms": declared_only,
            "evidence": evidence,
            "source_tool": "get_jewel_facts()",
        })
    # (2) 武器组切换：两组各有专属 allocMode 节点 或 技能组绑定差异
    ws1n = alloc.get("ws1Count") or 0
    ws2n = alloc.get("ws2Count") or 0
    bound1 = set(ws_usage["ws1"]["bound_socket_groups"])
    bound2 = set(ws_usage["ws2"]["bound_socket_groups"])
    if ws1n and ws2n:
        deps.append({
            "type": "weapon_set_swap",
            "source": "allocMode:ws1=%d,ws2=%d" % (ws1n, ws2n),
            "description": ("存在按武器组分离的天赋分配（allocMode=1 共 %d 个，allocMode=2 共 %d 个）"
                           % (ws1n, ws2n)),
            "confidence": "high",
            "mechanisms": ["alloc_mode_split"],
            "evidence": {"ws1OnlyGroups": sorted(bound1 - bound2), "ws2OnlyGroups": sorted(bound2 - bound1)},
            "source_tool": "get_alloc_mode_facts() + get_group_facts()",
        })
    # (3) 升华覆盖
    asc_nodes = ascs.get("nodes") or []
    if asc_nodes:
        deps.append({
            "type": "ascendancy_override",
            "source": "ascendancyNodes:%d" % len(asc_nodes),
            "description": "已分配升华节点 %d 个（PoB2 spec.allocNodes 中 ascendancyName 非空）" % len(asc_nodes),
            "confidence": "high",
            "mechanisms": [n.get("ascendancyName") for n in asc_nodes],
            "evidence": {"secondaryMapPresent": ascs.get("secondaryMapPresent"),
                         "nodes": [{"name": n.get("dn") or n.get("ascendancyName")} for n in asc_nodes]},
            "source_tool": "get_ascendancy_facts()",
        })
    # (4) 唯一装备机制（PoB2 解析出的 mod 名）
    for it in (items.get("items") or []):
        mods = it.get("modNames") or []
        hits = sorted({UNIQUE_MECHANIC_MOD_MARKERS[m] for m in mods if m in UNIQUE_MECHANIC_MOD_MARKERS})
        if hits:
            deps.append({
                "type": "unique_item_mechanic",
                "source": "item:%s (%s)" % (it.get("slot"), it.get("name")),
                "description": "唯一装备携带机制 %s（PoB2 mod 名判定）" % ", ".join(hits),
                "confidence": "high",
                "mechanisms": hits,
                "evidence": {"modNames": mods},
                "source_tool": "get_equipped_items()",
            })
    # (5) Mote 机制
    for m in (motes.get("motes") or []):
        deps.append({
            "type": "mote_stack",
            "source": "socket_group:%s (%s)" % (m.get("group"), m.get("skill")),
            "description": "技能使用 Mote 计数倍率 %s（Mote 叠加机制）" % ", ".join(sorted(set(m.get("vars") or []))),
            "confidence": "high",
            "mechanisms": ["mote_skill_count"],
            "evidence": {"vars": m.get("vars")},
            "source_tool": "get_mote_facts()",
        })
    # (6) 未知机制
    deps.extend(unknown_mechanics)

    # ---- schema 1.1 新增：武器组角色 / 技能组绑定 / 辅助服务关系 ----
    weapon_set_role = build_weapon_set_role(main_skill, group_out, alloc, p1, p2, dps_rows)
    skill_group_bindings = build_skill_group_bindings(group_out, alloc)
    support_to_main = build_support_to_main(group_out, weapon_set_role)
    cross_weapon_set_links = build_cross_weapon_set_links(group_out)
    pob2_computation_boundaries = build_pob2_computation_boundaries(group_out, cross_weapon_set_links)
    # 输出源体检：group_out 与边界清单都就绪后再算（通用检查，不针对具体角色）
    output_source_audit = build_output_source_audit(group_out, pob2_computation_boundaries.get("entries"),
                                                      group_facts=(groups.get("groups") or []))
    panel_comparability = build_panel_comparability(b, weapon_set_role)

    out = {
        "schema_version": "1.2",
        "generated_by": "build_structure.py",
        "source_tools": ["get_main_dps()", "get_dps_rows()", "get_group_facts()", "get_alloc_mode_facts()",
                         "get_jewel_facts()", "get_mote_facts()", "get_ascendancy_facts()",
                         "get_equipped_items()", "get_panel_by_weapon_set(1|2)", "get_known_deviations()"],
        "main_damage_skill": main_skill,
        "skill_groups": group_out,
        "output_source_audit": output_source_audit,
        "skills_without_group": {
            "count": len(skills_without_group),
            "items": skills_without_group,
            "note": ("国服数据里有、但 PoB2 未建为技能组的技能（companion/召唤物不进 socket groups，"
                     "其伤害也不进 build 主输出 -> 无法计算）；判定用组签名匹配，不用技能名语言推断"),
        },
        "weapon_set_usage": ws_usage,
        "weapon_set_role": weapon_set_role,
        "skill_group_bindings": skill_group_bindings,
        "support_to_main": support_to_main,
        "cross_weapon_set_links": cross_weapon_set_links,
        "pob2_computation_boundaries": pob2_computation_boundaries,
        "panel_comparability": panel_comparability,
        "build_archetype": archetype,
        "mechanic_dependencies": deps,
        "known_deviations": {
            "count": len(devs.get("deviations") or []),
            "items": devs.get("deviations") or [],
            "note": "四条偏差归属 PoB2（不追、勿修）：生命+218 / 火抗+11 / 敏捷-10 / 闪避-3005；结构层只标注，不据此做任何判定",
            "source_tool": "get_known_deviations()",
        },
        # unknown_mechanics 已随 deps.extend 进入 deps，这里只从 deps 派生，不重复拼接
        "unresolved": [x for x in deps
                       if x.get("confidence") == "low" or x.get("type") == "unknown_mechanic"],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("结构已写出: %s" % out_path)
    print("  主输出: 组 %s / 武器组 %s / %s | 四元组一致=%s" % (
        main_skill["socket_group_id"], main_skill["weapon_set"], main_skill["skill_name"], quad_ok))
    print("  archetype: %s (副标签 %s)" % (archetype["primary_tag"], archetype["secondary_tags"]))
    roles = {}
    for g in group_out:
        roles[g["role"]] = roles.get(g["role"], 0) + 1
    print("  role 分布: %s" % json.dumps(roles, ensure_ascii=False))
    print("  机制依赖: %d 条（%s）" % (len(deps), ", ".join(sorted({d["type"] for d in deps}))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
