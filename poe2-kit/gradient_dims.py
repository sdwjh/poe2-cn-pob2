#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""梯度表维度定义 —— **基于 PoE2 自己的 stat 体系**（不是 PoE1 的）。

★ 为什么不能照搬上游那 24 个：
  上游的 compute_grad_build 在 pob_cli/src/pob_cli/lua/agent_probes.lua，
  那是**注入 PoE1 引擎**的补丁，维度按 PoE1 的 stat 体系设计。
  PoE2 的 ModParser 实测：
    AttackDamage : ★ 不存在
    SpellDamage  : ★ 不存在
  PoE2 取消了近战/法术二分，改用 flag：
    ["melee damage"]      = { "Damage", flags = ModFlag.Melee }
    ["projectile damage"] = { "Damage", flags = ModFlag.Projectile }

★ 本表的维度全部来自 PoE2 的实际 stat（ModParser 映射到的 466 个 stat 名）
  + Data/Global.lua 的 ModFlag / KeywordFlag 表。

字段：
  id      维度 id（报告里用）
  stat    PoB2 的 stat 名
  tag     ModDB 的类型：BASE / INC / MORE
  value   注入的数值（单位收益按它算）
  flag    ModFlag 名（可空）
  kwflag  KeywordFlag 名（可空）
  group   分组（报告里按组呈现）
  note    说明

单位：每 10% 增伤 / 每 100 点生命 / 每 500 点护甲闪避 …
      为了跨维度可比，Python 层统一换算成「每 1 单位」的收益。
"""
import os

# ============================================================
# 伤害乘区（PoE2：Damage + flag 区分 melee/projectile/attack/spell）
# ============================================================
DAMAGE_DIMS = [
    ("inc_damage", "Damage", "INC", 10, None, None, "通用增伤 10%"),
    ("inc_melee_damage", "Damage", "INC", 10, "Melee", None, "近战增伤 10%"),
    ("inc_projectile_damage", "Damage", "INC", 10, "Projectile", None, "投射物增伤 10%"),
    ("inc_attack_damage", "Damage", "INC", 10, "Attack", None, "攻击增伤 10%"),
    ("inc_spell_damage", "Damage", "INC", 10, "Spell", None, "法术增伤 10%"),
    ("inc_hit_damage", "Damage", "INC", 10, "Hit", None, "命中伤害增伤 10%"),
    ("inc_dot_damage", "Damage", "INC", 10, "Dot", None, "持续伤害增伤 10%"),
    ("inc_ailment_damage", "Damage", "INC", 10, "Ailment", None, "异常伤害增伤 10%"),
    ("inc_physical_damage", "PhysicalDamage", "INC", 10, None, None, "物理增伤 10%"),
    ("inc_fire_damage", "FireDamage", "INC", 10, None, None, "火焰增伤 10%"),
    ("inc_cold_damage", "ColdDamage", "INC", 10, None, None, "冰霜增伤 10%"),
    ("inc_lightning_damage", "LightningDamage", "INC", 10, None, None, "闪电增伤 10%"),
    ("inc_chaos_damage", "ChaosDamage", "INC", 10, None, None, "混沌增伤 10%"),
    ("inc_elemental_damage", "ElementalDamage", "INC", 10, None, None, "元素增伤 10%"),
    ("more_damage", "Damage", "MORE", 10, None, None, "独立增伤(more) 10%"),
    ("inc_crit_chance", "CritChance", "INC", 10, None, None, "暴击率 10%"),
    ("inc_crit_multi", "CritMultiplier", "INC", 10, None, None, "暴击伤害 10%"),
    ("inc_speed", "Speed", "INC", 10, None, None, "攻击/施法速度 10%"),
    ("inc_hit_chance", "HitChance", "INC", 10, None, None, "命中 10%"),
]

# ============================================================
# 资源 / 生存
# ============================================================
RESOURCE_DIMS = [
    ("flat_life", "Life", "BASE", 100, None, None, "生命 +100"),
    ("inc_life", "Life", "INC", 10, None, None, "生命 +10%"),
    ("flat_es", "EnergyShield", "BASE", 100, None, None, "护盾 +100"),
    ("inc_es", "EnergyShield", "INC", 10, None, None, "护盾 +10%"),
    ("flat_armour", "Armour", "BASE", 500, None, None, "护甲 +500"),
    ("flat_evasion", "Evasion", "BASE", 500, None, None, "闪避 +500"),
    ("flat_ward", "Ward", "BASE", 100, None, None, "符文结界 +100（PoE2 独有）"),
    ("flat_spirit", "Spirit", "BASE", 10, None, None, "精魂 +10（PoE2 独有）"),
    ("flat_mana", "Mana", "BASE", 50, None, None, "魔力 +50"),
    ("inc_mana", "Mana", "INC", 10, None, None, "魔力 +10%"),
    ("life_regen", "LifeRegen", "INC", 10, None, None, "生命回复 +10%"),
    ("es_regen", "EnergyShieldRegen", "INC", 10, None, None, "护盾回复 +10%"),
    ("life_leech", "LifeLeechRate", "INC", 10, None, None, "生命偷取 10%"),
    ("life_recoup", "LifeRecoup", "INC", 10, None, None, "生命回报 10%（PoE2 独有）"),
    ("es_recoup", "EnergyShieldRecoup", "INC", 10, None, None, "护盾回报 10%（PoE2 独有）"),
]

# ============================================================
# PoE2 独有的「消耗效率 / 保留效率」
#   （PoE1 没有这些 stat；PoE2 的生命消耗/保留是核心机制）
# ============================================================
EFFICIENCY_DIMS = [
    ("life_cost_efficiency", "LifeCostEfficiency", "INC", 10, None, None, "生命消耗降低 10%"),
    ("mana_cost_efficiency", "ManaCostEfficiency", "INC", 10, None, None, "魔力消耗降低 10%"),
    ("spirit_cost_efficiency", "SpiritCostEfficiency", "INC", 10, None, None, "精魂消耗降低 10%"),
    ("ward_cost_efficiency", "WardCostEfficiency", "INC", 10, None, None, "结界消耗降低 10%"),
    ("mana_reservation_efficiency", "ManaReservationEfficiency", "INC", 10, None, None, "魔力保留降低 10%"),
]

# ============================================================
# 抗性
# ============================================================
RESIST_DIMS = [
    ("fire_res", "FireResist", "INC", 10, None, None, "火焰抗性 +10%"),
    ("cold_res", "ColdResist", "INC", 10, None, None, "冰霜抗性 +10%"),
    ("lightning_res", "LightningResist", "INC", 10, None, None, "闪电抗性 +10%"),
    ("chaos_res", "ChaosResist", "INC", 10, None, None, "混沌抗性 +10%"),
    ("elemental_res", "ElementalResist", "INC", 10, None, None, "全元素抗性 +10%"),
    ("max_fire_res", "FireResistMax", "INC", 10, None, None, "火焰抗性上限 +10%（PoE2 独有 ResistMax）"),
    ("max_cold_res", "ColdResistMax", "INC", 10, None, None, "冰霜抗性上限 +10%"),
    ("max_lightning_res", "LightningResistMax", "INC", 10, None, None, "闪电抗性上限 +10%"),
    ("max_chaos_res", "ChaosResistMax", "INC", 10, None, None, "混沌抗性上限 +10%"),
]

# ============================================================
# 技能等级（LIST 形态的特殊维度）
# ============================================================
GEM_LEVEL_DIM = ("gem_level", "GemProperty", "LIST", 1, None, None, "技能等级 +1")


GROUPS = [
    ("伤害乘区", DAMAGE_DIMS),
    ("资源生存", RESOURCE_DIMS),
    ("消耗效率", EFFICIENCY_DIMS),
    ("抗性", RESIST_DIMS),
    ("技能等级", [GEM_LEVEL_DIM]),
]


def all_dims(extra=None):
    """全部维度 -> [{id, stat, tag, value, flag, kwflag, group, note}]。

    extra: 额外维度（角色机制附加维），形如上面同样的元组。
    """
    out = []
    for group, dims in GROUPS:
        for d in dims:
            out.append({"id": d[0], "stat": d[1], "tag": d[2], "value": d[3],
                         "flag": d[4], "kwflag": d[5], "group": group, "note": d[6]})
    for d in (extra or []):
        out.append({"id": d[0], "stat": d[1], "tag": d[2], "value": d[3],
                     "flag": d[4], "kwflag": d[5], "group": "角色机制", "note": d[6]})
    return out


def to_plan(dims):
    """转成 Lua 侧的执行计划。"""
    return [{"id": d["id"], "stat": d["stat"], "tag": d["tag"], "value": d["value"],
             "flag": d["flag"], "kwflag": d["kwflag"], "unit": d["value"]} for d in dims]