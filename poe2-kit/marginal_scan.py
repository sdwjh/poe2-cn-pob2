#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""边际收益扫描驱动（单变量替换扫描）

硬约束：
- 所有 PoB2 结果只经桥接层读取（import pob2_bridge.Bridge），不直接 open pob2_output.json
- 变体 = 程序化修改 char_data.json（管线产物），再走 run_build.py / scan_all_dps.py 生成结果
- 闸门/strict 失败即停：check_gates() 拒绝 → 立即终止并报告原因，exit 2
- 每条记录带主 DPS 四元组 + ws1/ws2 面板分列；三条已知偏差标注"已知偏差，不计入替换失败"
- 珠宝替换后校验 conqueredBy / radiusIndex / allocatedNodes 未变
- ★ 不硬编码任何组号：主输出组、扫描目标组、面板口径主组全部来自
  build_structure.json（build_structure.py 的输出，只经桥接层取数）
"""
import argparse, copy, json, re, subprocess, sys, time
import _proc  # noqa: E402  (无弹窗子进程)
from pathlib import Path
import os

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pob2_bridge import Bridge  # noqa: E402  桥接层（唯一 PoB2 结果读取通道）

PY = sys.executable
# ★ 产物目录：默认 here/data；可用环境变量 POE2_DATA_DIR 指向**别的角色目录**。
#   角色隔离（每个角色一个产物目录）靠它生效 —— 整条链的模块都得认同一个目录，
#   否则某个模块读了别的角色的产物，就是**数据污染**（症状常常是"缺小节"而不是报错）。
DATA = Path(os.environ.get("POE2_DATA_DIR") or (HERE / "data")).resolve()
SCAN = DATA / "scan"
STRUCTURE_FILE = HERE / "build_structure.json"

# ---------- 变体配置（由 build_structure.json 驱动，不硬编码组号） ----------
# kind: support / equip / jewel_remove / jewel_swap
#
# 变体的"扫描目标"从 build_structure.json 读取：
#   - 主输出组（role == main_damage）→ 辅助宝石替换扫描目标
#   - 对照组（role == secondary_damage / trigger / utility 等非主输出组）→ 对照扫描
# 具体替换候选（哪些辅助换成哪个）仍是本构筑的实验设计，写在 SUPPORT_SWAPS 里，
# 但"换成哪个组里的那个辅助"由结构层决定，不写死组号。
#
# SUPPORT_SWAPS: (主输出组里的辅助名) -> [候选辅助名...]
# 候选均为同色可替换宝石（颜色已在 CANDIDATES 中校验）。
SUPPORT_SWAPS = {
    "Execute III": ["Brutality I", "Ruthless"],
    "Elemental Armament II": ["Elemental Armament III", "Elemental Armament I"],
    "Verglas": ["Physical Mastery", "Cold Attunement"],
    "Projectile Acceleration III": ["Pierce I", "Punch Through"],
    "Garukhan's Resolve": ["Perfection", "Ferocity"],
}
# 对照组：每组取其第一个辅助，换成同色候选（对照组应不影响主 DPS）
CONTROL_SWAPS = {
    "Embitter": ["Supercritical"],
    "Salvo": ["Fork"],
    "Cooldown Recovery II": ["Alignment I"],
    "Gambleshot": ["Cold Attunement"],
}
# 装备 / 珠宝替换：仍按槽位与名称指定（与组号无关）
EQUIP_VARIANTS = [
    dict(id="wswap_daevata", dim="装备单件替换", kind="equip", slot="Weapon2", old="Akoyan Spear", new="Daevata's Wind, War Spear"),
    dict(id="wswap_skysliver", dim="装备单件替换", kind="equip", slot="Weapon2", old="Akoyan Spear", new="Skysliver, Winged Spear"),
    dict(id="w1_daevata", dim="装备单件替换", kind="equip", slot="Weapon", old="Soaring Spear", new="Daevata's Wind, War Spear"),
    dict(id="w1_skysliver", dim="装备单件替换", kind="equip", slot="Weapon", old="Soaring Spear", new="Skysliver, Winged Spear"),
    dict(id="amulet_beacon", dim="装备单件替换", kind="equip", slot="Amulet", old="Solar Amulet", new="Beacon of Azis, Solar Amulet"),
    dict(id="amulet_fireflower", dim="装备单件替换", kind="equip", slot="Amulet", old="Solar Amulet", new="Fireflower, Solar Amulet"),
    dict(id="ring1_taming", dim="装备单件替换", kind="equip", slot="Ring", old="Unset Ring", new="The Taming, Prismatic Ring"),
    dict(id="ring1_deathrush", dim="装备单件替换", kind="equip", slot="Ring", old="Unset Ring", new="Death Rush, Emerald Ring"),
    dict(id="ring2_gifts", dim="装备单件替换", kind="equip", slot="Ring2", old="Unset Ring", new="Gifts from Above, Prismatic Ring"),
    dict(id="ring2_polcirkeln", dim="装备单件替换", kind="equip", slot="Ring2", old="Unset Ring", new="Polcirkeln, Sapphire Ring"),
    dict(id="belt_ingenuity", dim="装备单件替换", kind="equip", slot="Belt", old="Mageblood", new="Ingenuity, Utility Belt"),
    dict(id="belt_cat9", dim="装备单件替换", kind="equip", slot="Belt", old="Mageblood", new="Cat O' Nine Tails, Utility Belt"),
]
JEWEL_VARIANTS = [
    dict(id="j_rm_ritual", dim="珠宝单颗替换(移除)", kind="jewel_remove", x=4, old="Ritual Jewel"),
    dict(id="j_rm_split", dim="珠宝单颗替换(移除)", kind="jewel_remove", x=12, old="Split Personality"),
    dict(id="j_rm_tle5", dim="珠宝单颗替换(移除)", kind="jewel_remove", x=5, old="Time-Lost Emerald"),
    dict(id="j_swap_ritual", dim="珠宝单颗替换", kind="jewel_swap", x=4, old="Ritual Jewel", new="From Nothing, Diamond"),
    dict(id="j_swap_split", dim="珠宝单颗替换", kind="jewel_swap", x=12, old="Split Personality", new="The Adorned, Diamond"),
    dict(id="j_swap_tle5", dim="珠宝单颗替换", kind="jewel_swap", x=5, old="Time-Lost Emerald", new="Special Emerald Jewel, Time-Lost Emerald"),
]


def build_item_variants(char, equip_candidates=None, jewel_candidates=None, max_per_slot=3):
    """按**当前角色**的装备与珠宝动态生成单件替换/移除变体（不写死槽位与物品名）。

    以前的 EQUIP_VARIANTS/JEWEL_VARIANTS 把槽位与物品名写死在代码里（x=4/12/5、
    old="Ritual Jewel"），只有某一个历史角色能对上；换角色就删错/换错，扫描结果
    静默失真。现在按当前 char_data 的实际装备槽与珠宝槽生成 —— 任何角色都适用。

    候选替换物来自扫描层候选池（scan/candidates.json：装备与珠宝的候选集）。
    """
    out = []
    eq_cands = equip_candidates if equip_candidates is not None else list((CAND_EQ or {}).values())
    jw_cands = jewel_candidates if jewel_candidates is not None else list((CAND_JW or {}).values())
    have = {str(e.get("name") or "") for e in (char.get("equipment") or [])}
    # 装备：每个在身的槽位，换成候选池里同槽位基底的候选
    by_slot = {}
    for c in eq_cands:
        # 候选池的装备条目基底在 name 里（"Beacon of Azis, Solar Amulet" -> Solar Amulet）
        _nm = str(c.get("name") or "")
        _base = (_nm.split(", ", 1)[1] if ", " in _nm else (c.get("baseName") or "")).strip()
        if _base:
            by_slot.setdefault(_base, []).append(c)
    for e in (char.get("equipment") or []):
        slot = e.get("inventoryId")
        base = (e.get("baseType") or "").strip()
        name = str(e.get("name") or "")
        cands = [c for c in by_slot.get(base, []) if str(c.get("name") or "") != name]
        for i, c in enumerate(cands[:max_per_slot]):
            out.append(dict(id="eq_%s_%s_%d" % (slot, _slug(c.get("name")), i + 1),
                            dim="装备单件替换", kind="equip", slot=slot,
                            old=name, new=c.get("name"), role="equip"))
    # 珠宝：按实际槽位移除；以及用候选池里的同类替换
    jw_by_base = {}
    for c in jw_cands:
        jw_by_base.setdefault((c.get("baseName") or "").strip(), []).append(c)
    for j in (char.get("jewels") or []):
        x = j.get("x")
        name = str(j.get("name") or "")
        out.append(dict(id="jrm_x%s" % x, dim="珠宝单颗替换(移除)", kind="jewel_remove",
                        x=x, old=name, role="jewel"))
        base = (j.get("typeLine") or "").strip()
        cands = [c for c in jw_by_base.get(base, []) if str(c.get("name") or "") != name]
        for i, c in enumerate(cands[:max_per_slot]):
            out.append(dict(id="jsw_x%s_%s_%d" % (x, _slug(c.get("name")), i + 1),
                            dim="珠宝单颗替换", kind="jewel_swap", x=x,
                            old=name, new=c.get("name"), role="jewel"))
    return out


def _slug(name):
    """变体 id 用的小写短标识（去标点，保证 id 唯一可读）。"""
    s = re.sub(r"[^a-z0-9]+", "_", (name or "").lower()).strip("_")
    return s or "x"


def build_variants(structure, include_ablation=False, char=None):
    """由 build_structure.json 推导扫描变体（不硬编码组号）。

    structure 来自 build_structure.py（只经桥接层取数），提供：
      main_damage_skill.socket_group_id / skill_name / weapon_set
      skill_groups[].id / role / supports

    include_ablation=True 时额外产出"技能组消融"变体（逐组移除，看主输出 DPS 掉多少），
    用于定位输出源；默认不产出，避免污染常规 what-if 扫描。
    """
    main_id = structure["main_damage_skill"]["socket_group_id"]
    groups = {g["id"]: g for g in structure.get("skill_groups", [])}
    out = []
    # ① 主输出组的辅助宝石替换（组号来自结构层）
    main_supports = groups.get(main_id, {}).get("supports", [])
    for sup in main_supports:
        for i, cand in enumerate(SUPPORT_SWAPS.get(sup, [])):
            out.append(dict(id="sup_g%s_%s_%d" % (main_id, _slug(sup), i + 1),
                            dim="辅助宝石替换", kind="support", group=main_id,
                            old=sup, new=cand, role="main_damage"))
    # ② 对照组：非主输出组里的辅助替换（组号来自结构层）
    for gid, g in sorted(groups.items()):
        if gid == main_id:
            continue
        if g.get("role") in ("main_damage",):
            continue
        for sup in g.get("supports", []):
            for i, cand in enumerate(CONTROL_SWAPS.get(sup, [])):
                out.append(dict(id="ctrl_g%s_%s_%d" % (gid, _slug(sup), i + 1),
                                dim="辅助宝石替换(对照)", kind="support", group=gid,
                                old=sup, new=cand, role=g.get("role")))
    # 装备/珠宝变体：按当前角色动态生成（不写死槽位/物品名）——
    # char 缺失时退回静态表（旧角色），保证无 char_data 时仍能跑。
    if char:
        out.extend(build_item_variants(char))
    else:
        out.extend(EQUIP_VARIANTS)
        out.extend(JEWEL_VARIANTS)
    # ③ 技能组消融（输出源定位）：逐个移除非主输出组，看主输出组 DPS 掉多少。
    #    组号来自结构层，不硬编码；主输出组不消融（它是基线本身）。
    if include_ablation:
        for gid, g in sorted(groups.items()):
            if gid == main_id:
                continue
            out.append(dict(id="abl_g%s" % gid, dim="技能组消融", kind="group_remove",
                            group=gid, old=g.get("active_skill"), new=None,
                            role=g.get("role")))
    return out


PANEL_KEYS = ["life", "mana", "spirit", "energyShield", "evasion", "armour", "ward",
              "str", "dex", "int", "fireResist", "coldResist", "lightningResist", "chaosResist"]
# 三条已知偏差的 PoB2 侧特征值（偏差归属 PoB2，禁止修正；出现即标注，不判失败）


def load_candidates():
    j = json.loads((SCAN / "candidates.json").read_text(encoding="utf-8"))
    return ({e["name"]: e for e in j["equip"]}, {e["name"]: e for e in j["jewels"]})


CAND_EQ, CAND_JW = load_candidates()


def group_skill_index(base_bridge, char, group, skill_name=None):
    """组号 -> char_data skills 下标：按**签名**（主技能 + 辅助序列）匹配。

    ★ **不假设「结构层组号 == PoB2 组号」**：两套编号来源不同，在某些角色上会错位
      （实测 char3：结构层 9 组，而变体引用到 PoB2 的组 11 -> 未找到组 -> 崩）。
      组号找不到时按**主技能名**回退（结构层的 active_skill）。
    """
    sg = base_bridge.get_skill_groups()
    if not sg.get("ok"):
        raise RuntimeError("桥接层拒绝（skill-groups）: %s" % sg.get("reason"))
    g = next((x for x in sg["socketGroups"] if x["group"] == group), None)
    if not g and skill_name:
        for x in sg["socketGroups"]:
            if any((not gm.get("support")) and gm.get("name") == skill_name
                   for gm in (x.get("gems") or [])):
                g = x
                break
    if g:
        main = next(gm["name"] for gm in g["gems"] if not gm["support"])
        sups = [gm["name"] for gm in g["gems"] if gm["support"]]
        for i, sk in enumerate(char["skills"]):
            if sk.get("typeLine") == main:
                csups = [si.get("typeLine") for si in sk.get("socketedItems", []) if si.get("support")]
                if csups == sups:
                    return i
    # 回退 2：直接按主技能名在 char_data 里找（同名可能有多个，取第一个）
    if skill_name:
        for i, sk in enumerate(char["skills"]):
            if sk.get("typeLine") == skill_name:
                return i
    raise RuntimeError("未找到组 %s（技能名 %s）" % (group, skill_name))


def apply_variants(base, variants, idx_map):
    """把多个变体同时应用到一个角色上（组合验证用）。

    依次 apply_variant：每个变体都在上一个的结果上叠加。
    注意同槽位的多个变体没有意义（后者覆盖前者）——调用方应先排除。
    """
    c = base
    for v in variants:
        c = apply_variant(c, v, idx_map)
    return c


def apply_variant(base, v, idx_map):
    c = copy.deepcopy(base)
    if v["kind"] == "support":
        sk = c["skills"][idx_map[v["group"]]]
        for si in sk.get("socketedItems", []):
            if si.get("typeLine") == v["old"]:
                si["typeLine"] = v["new"]
                break
        else:
            raise RuntimeError("组 %s 未找到辅助 %s" % (v["group"], v["old"]))
    elif v["kind"] == "equip":
        for it in c["equipment"]:
            if it.get("inventoryId") == v["slot"]:
                parts = v["new"].split(", ", 1)
                base_ = parts[1] if len(parts) > 1 else parts[0]
                cand = CAND_EQ.get(v["new"])
                if cand is None:
                    raise RuntimeError("候选池里没有装备 %s" % v["new"])
                # 名字保留完整 "Beacon of Azis, Solar Amulet"（PoB2 的 item title 形态）
                it["name"] = v["new"]
                it["typeLine"] = base_
                it["baseType"] = base_
                it["frameType"] = 3
                it["explicitMods"] = [{"description": l} for l in cand["explicitLines"]]
                it["implicitMods"] = [{"description": l} for l in cand["implicitLines"]]
                it["socketedItems"] = []
                it["runeMods"] = []
                it["requirements"] = []
                break
        else:
            raise RuntimeError("未找到装备槽 %s" % v["slot"])
    elif v["kind"] == "rune_swap":
        # 换一颗符文/灵魂核心：替换 equipment[slot].socketedItems[index]
        for it in c["equipment"]:
            if it.get("inventoryId") == v["slot"]:
                si = it.get("socketedItems") or []
                idx = int(v["index"])
                if idx >= len(si):
                    raise RuntimeError("槽位 %s 没有第 %d 个插槽" % (v["slot"], idx))
                old = si[idx] or {}
                new_item = {
                    "inventoryId": "", "frameType": 5,
                    "name": v["new"], "typeLine": v["new"], "baseType": v["new"],
                    "ilvl": 0, "id": "", "x": 0, "y": 0,
                    "corrupted": False, "desecrated": False, "fractured": False,
                    "properties": old.get("properties") or [],
                    "explicitMods": [{"description": m} for m in (v.get("mods") or [])],
                    "implicitMods": [], "runeMods": list(v.get("mods") or []),
                    "socketedItems": [],
                }
                si[idx] = new_item
                it["socketedItems"] = si
                break
        else:
            raise RuntimeError("未找到装备槽 %s" % v["slot"])
    elif v["kind"] == "group_remove":
        # 整组移除：下标由调用方用组签名解析（group_skill_index）后放进 idx_map
        _i = idx_map.get(v["group"])
        if _i is None:
            raise RuntimeError("组 %s 未解析到 char_data 技能下标" % v["group"])
        c["skills"].pop(_i)
    elif v["kind"] == "jewel_remove":
        c["jewels"] = [j for j in c["jewels"] if j.get("x") != v["x"]]
    elif v["kind"] == "jewel_swap":
        for j in c["jewels"]:
            if j.get("x") == v["x"]:
                cand = CAND_JW.get(v["new"])
                if cand is None:
                    raise RuntimeError("候选池里没有珠宝 %s" % v["new"])
                # 名字保留完整 "Voices, Sapphire"（PoB2 的 item title 形态），基底单列
                parts = v["new"].split(", ", 1)
                title = v["new"]
                base_ = parts[1] if len(parts) > 1 else parts[0]
                radius = cand.get("jewelRadiusLabel") or "Small"
                j["name"] = title
                j["typeLine"] = base_
                j["frameType"] = 3
                j["properties"] = [{"name": "Radius", "values": [[radius]]}]
                # 词缀也要换成候选池里那颗的（否则换上去的还是旧词缀 -> 数值不变）
                j["explicitMods"] = [{"description": l} for l in (cand.get("explicitLines") or [])]
                j["implicitMods"] = []
                j["runeMods"] = []
                j["socketedItems"] = []
                j["requirements"] = []
                break
        else:
            raise RuntimeError("未找到珠宝槽 x=%s" % v["x"])
    return c


def run_cmd(args):
    r = _proc.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r


def panel_delta(base_panel, var_panel):
    d = {}
    for k in PANEL_KEYS:
        a, b = base_panel.get(k), var_panel.get(k)
        if a is not None and b is not None and a != b:
            d[k] = round(b - a, 2)
    return d


# ---------- 结构归因（确定性规则，无 LLM；全部字段来自 build_structure.json） ----------
DPS_ROLES = ("main_damage", "secondary_damage", "trigger")


# ★ 已知偏差的字段签名（★ 三条：生命 / 火抗 / 敏捷）。
#   ★ ★ **判定不以这里为准**：★ 实际判定源是**结构层的 known_deviations.items[].key**
#   ★ （★ 桥接层/结构层的唯一口径）；★ 这里只作为「已知偏差长什么样」的公开签名，
#   ★ 供测试与文档引用（★ agent_api 的目标模式标注也引用它）。
DEVIATION_SIGNATURE = ("life", "fireResist", "dex")

def deviation_flags(panel, structure=None):
    """面板里命中了哪几个【已知偏差】字段（★ 归属 PoB2，★ 不追、勿修）。

    ★ 判定源 = **结构层的 known_deviations.items[].key**（★ 由 get_known_deviations() 产出，
      ★ 桥接层/结构层的唯一口径）；★ 这里只做「命中了哪些字段」的判定，
    ★ ★ **不重新定义偏差、不给修正值、不改任何数字**。
    ★ 当前角色若无实测偏差（count=0）-> 返回空列表。
    """
    _p = panel or {}
    _st = structure or {}
    _items = ((_st.get("known_deviations") or {}).get("items") or [])
    _keys = [x.get("key") for x in _items if x.get("key")]
    return [k for k in _keys if k in _p]


def attribute_records(structure, v, base_rows, var_rows, base_panels, var_panels, main_delta):
    """一条变体记录的结构归因（可能拆成多条，每个受影响组一条）。

    规则（写死在代码，不靠技能名/组号硬编码）：
      - 珠宝替换（改树）→ 单条 tree_effect：affectedGroupId=null、confidence=low + unresolved_reason。
      - DPS 行按 (组, 武器组) 逐行比对：dps 变化的组 → 每组一条 dps_change 记录；
        role ∈ {main_damage, secondary_damage, trigger} → confidence=high；
        否则 confidence=low + unresolved_reason（变化但角色非伤害/触发，归因存疑）。
      - 无 DPS 变化但 ws1/ws2 面板有字段变化 → 一条 panel_only。
      - 两者皆无 → 一条 no_effect。
    affectedRole / affectedWeaponSet 一律从 structure.skill_groups 读取。
    """
    role_by_group = {g["id"]: g.get("role") for g in structure.get("skill_groups", [])}
    bound_by_group = {g["id"]: g.get("bound_weapon_set") for g in structure.get("skill_groups", [])}
    # DPS 行比对（只比较两组都存在的 (组, 武器组) 行）
    bmap = {(r.get("group"), r.get("weaponSet")): r.get("dps") for r in base_rows}
    vmap = {(r.get("group"), r.get("weaponSet")): r.get("dps") for r in var_rows}
    changed = []
    for k, bd in bmap.items():
        vd = vmap.get(k)
        if vd is not None and bd is not None and abs((vd or 0) - (bd or 0)) > 1e-6:
            changed.append((k[0], k[1], round((vd or 0) - (bd or 0), 1)))
    panel_changed = bool(panel_delta(base_panels[0], var_panels[0])
                         or panel_delta(base_panels[1], var_panels[1]))
    attrs = []
    if v["kind"] in ("jewel_remove", "jewel_swap"):
        # 珠宝改树：影响天赋树，不直接对应某个 socket group → tree_effect 降级
        ek = ("dps_change" if (main_delta or 0) != 0
              else ("panel_only" if panel_changed else "no_effect"))
        attrs.append({
            "affectedRole": "tree_effect", "affectedGroupId": None, "affectedWeaponSet": None,
            "effectKind": ek, "confidence": "low",
            "unresolvedReason": "珠宝改树，不绑定单一技能组（影响天赋树，无法归因到具体 socket group）",
            "attributionSource": "build_structure.mechanic_dependencies[timeless_jewel_tree_override] + get_dps_rows() 行比对",
            "affectedDeltaDps": main_delta if ek == "dps_change" else None})
        return attrs
    # 按组聚合：同组在 ws1/ws2 各有一行 DPS，合并为一条记录（affectedWeaponSet 取结构层 bound）
    agg = {}
    for g, ws, d in changed:
        e = agg.setdefault(g, {"delta": 0.0, "by_ws": {}})
        e["delta"] = round(e["delta"] + d, 1)
        e["by_ws"][str(ws)] = d
    for g, e in agg.items():
        role = role_by_group.get(g)
        if role in DPS_ROLES:
            conf, ur = "high", None
        else:
            conf, ur = "low", ("DPS 变化但角色 %s 不在伤害/触发集合，归因存疑" % role)
        attrs.append({
            "affectedRole": role, "affectedGroupId": g,
            "affectedWeaponSet": bound_by_group.get(g),
            "effectKind": "dps_change", "confidence": conf, "unresolvedReason": ur,
            "attributionSource": "build_structure.skill_groups[%s].role + bound_weapon_set + get_dps_rows() 行比对" % g,
            "affectedDeltaDps": e["delta"], "deltaByWeaponSet": e["by_ws"]})
    # panel_only：变体主 ΔDPS 为零但 ws1/ws2 面板有字段变化（与组记录并存：
    # 组记录描述各组 DPS 变化，panel_only 描述"主输出 DPS 未变、面板变了"这一事实）
    if panel_changed and (main_delta or 0) == 0:
        gid = v.get("group") if v["kind"] == "support" else None
        role = role_by_group.get(gid) if gid is not None else None
        attrs.append({
            "affectedRole": role, "affectedGroupId": gid,
            "affectedWeaponSet": bound_by_group.get(gid) if gid is not None else None,
            "effectKind": "panel_only", "confidence": "high", "unresolvedReason": None,
            "attributionSource": ("build_structure.weapon_set_usage (ws1/ws2 面板字段比对)"
                                  + ("" if gid is not None else "；面板变化不绑定单一技能组")),
            "affectedDeltaDps": None})
    if not attrs:
        gid = v.get("group") if v["kind"] == "support" else None
        role = role_by_group.get(gid) if gid is not None else None
        attrs.append({
            "affectedRole": role, "affectedGroupId": gid,
            "affectedWeaponSet": bound_by_group.get(gid) if gid is not None else None,
            "effectKind": "no_effect", "confidence": "high", "unresolvedReason": None,
            "attributionSource": "get_dps_rows() 行比对 + 面板比对（均无变化）",
            "affectedDeltaDps": None})
    return attrs


def survival_score(panel):
    """生存面板评分（文档化公式）：生命+护盾+威术 + 0.1*(闪避+护甲) + 100*四抗总和"""
    if not panel:
        return None
    res = sum(panel.get(k) or 0 for k in ("fireResist", "coldResist", "lightningResist", "chaosResist"))
    return round((panel.get("life") or 0) + (panel.get("energyShield") or 0) + (panel.get("ward") or 0)
                 + 0.1 * ((panel.get("evasion") or 0) + (panel.get("armour") or 0)) + 100 * res, 1)


def load_structure(path=None):
    """读取 build_structure.json（build_structure.py 的输出）。"""
    p = Path(path) if path else STRUCTURE_FILE
    if not p.is_file():
        raise RuntimeError("结构文件不存在：%s（先跑 build_structure.py）" % p)
    st = json.loads(p.read_text(encoding="utf-8"))
    for key in ("main_damage_skill", "skill_groups"):
        if key not in st:
            raise RuntimeError("结构文件缺字段 %s：%s" % (key, p))
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", required=True, help="变体 id 列表（逗号分隔；'*' = 全部）")
    ap.add_argument("--tag", default="a", help="记录文件标签")
    ap.add_argument("--structure", default=None, help="build_structure.json 路径")
    ap.add_argument("--reuse", action="store_true",
                    help="变体目录已有产物时跳过管线（测试用）")
    ap.add_argument("--data-dir", default=None,
                    help="产物目录（角色隔离用）：闸门/基线/候选池都从这里读")
    a = ap.parse_args()
    # ★ 角色隔离：产物目录必须跟着 --data-dir 走，否则会读到**别的角色**的
    #   闸门报告/基线产物（数据污染，且症状是"缺小节"而不是报错，极难查）。
    global DATA, SCAN
    if a.data_dir:
        DATA = Path(a.data_dir).resolve()
        SCAN = DATA / "scan"

    # 结构层：主输出组 / 扫描目标组全部来自 build_structure.json（不硬编码组号）
    try:
        structure = load_structure(a.structure)
    except RuntimeError as e:
        print("%s" % e)
        return 2
    main_id = structure["main_damage_skill"]["socket_group_id"]
    main_skill = structure["main_damage_skill"].get("skill_name") or ""
    main_ws = structure["main_damage_skill"].get("weapon_set")
    all_variants = build_variants(structure)
    by_id = {v["id"]: v for v in all_variants}
    if a.ids.strip() == "*":
        ids = [v["id"] for v in all_variants]
    else:
        ids = [s.strip() for s in a.ids.split(",") if s.strip()]
    variants = [by_id[i] for i in ids if i in by_id]
    missing = [i for i in ids if i not in by_id]
    if missing:
        print("未知变体 id: %s" % missing)
        return 2
    print("结构: 主输出组 %s（%s / 武器组 %s）| 变体 %d 个"
          % (main_id, main_skill, main_ws, len(variants)))

    # 闸门/strict：失败即停
    base_bridge = Bridge(DATA)
    gates = base_bridge.check_gates()
    if not gates.get("ok"):
        print("闸门拒绝，终止扫描：%s" % gates.get("reason"))
        return 2
    b_main = base_bridge.get_main_dps()
    if not b_main.get("ok"):
        print("基线主 DPS 读取失败，终止：%s" % b_main.get("reason"))
        return 2
    # 主 DPS 四元组必须与结构层一致（否则结构与口径不同步，终止）
    if (b_main.get("group") != main_id) or (main_ws is not None and b_main.get("weaponSet") != main_ws):
        print("主输出口径不一致，终止扫描：桥接层 组%s/武器组%s vs 结构层 组%s/武器组%s"
              % (b_main.get("group"), b_main.get("weaponSet"), main_id, main_ws))
        return 2
    b_p1 = base_bridge.get_panel_by_weapon_set(1)
    b_p2 = base_bridge.get_panel_by_weapon_set(2)
    b_state = base_bridge.get_build_state()
    b_rows = base_bridge.get_dps_rows()
    if not (b_p1.get("ok") and b_p2.get("ok") and b_state.get("ok") and b_rows.get("ok")):
        print("基线读取失败，终止：%s" % [r.get("reason") for r in (b_p1, b_p2, b_state, b_rows)])
        return 2
    # 基线主输出行：按结构层给的 (组, 武器组) 定位，不写死技能名/组号
    b_tw = next((r for r in b_rows["rows"]
                  if r.get("group") == main_id and (main_ws is None or r.get("weaponSet") == main_ws)),
                 None)
    if not b_tw:
        print("基线无 组%s/武器组%s 的 DPS 行，终止" % (main_id, main_ws))
        return 2
    baseline = {"main": b_main, "ws1": b_p1["panel"], "ws2": b_p2["panel"],
                "state": b_state, "tw": b_tw}
    print("基线: %s | 主输出 组%s/%s dps=%.1f | allocatedNodes=%s" % (
        b_main["caliber"], main_id, main_ws, b_tw["dps"], b_state.get("allocatedNodes")))

    # 面板口径主组：来自结构层 weapon_set_usage（不硬编码）
    wsu = structure.get("weapon_set_usage") or {}
    ws1_group = (wsu.get("ws1") or {}).get("mainGroup")
    ws2_group = (wsu.get("ws2") or {}).get("mainGroup")
    if ws1_group is None or ws2_group is None:
        print("结构层缺 weapon_set_usage 主组，终止")
        return 2

    base_char = json.loads((DATA / "char_data.json").read_text(encoding="utf-8"))
    # 组号 -> skills 下标映射（仅 support 变体需要；经桥接层签名匹配）
    idx_map = {}
    for v in variants:
        if v["kind"] == "support" and v["group"] not in idx_map:
            idx_map[v["group"]] = group_skill_index(base_bridge, base_char, v["group"])
    rec_file = SCAN / ("records_%s.jsonl" % a.tag)
    rec_file.parent.mkdir(parents=True, exist_ok=True)

    for v in variants:
        t0 = time.time()
        vdir = SCAN / v["id"]
        vdir.mkdir(parents=True, exist_ok=True)
        try:
            vchar = apply_variant(base_char, v, idx_map)
        except RuntimeError as e:
            print("[%s] 变体构造失败: %s" % (v["id"], e))
            return 2
        (vdir / "char_data.json").write_text(json.dumps(vchar, ensure_ascii=False), encoding="utf-8")
        # 闸门产物随目录复制（桥接层 _require_ready 依赖）
        for f in ("verify_all.json", "char_data_alignment.json"):
            (vdir / f).write_bytes((DATA / f).read_bytes())
        # 管线产物生成路径：run_build（面板）→ scan_all_dps（DPS 行）
        reuse = a.reuse and (vdir / "pob2_output.json").is_file() and (vdir / "all_skill_dps.json").is_file()
        if not reuse:
            r1 = run_cmd([PY, str(HERE / "run_build.py"), "--char", str(vdir / "char_data.json"),
                             "--out", str(vdir), "--ws1-group", str(ws1_group),
                             "--ws2-group", str(ws2_group)])
        if not reuse:
            if r1.returncode != 0:
                print("[%s] run_build 失败，终止扫描: %s" % (v["id"], (r1.stdout or "")[-300:] + (r1.stderr or "")[-200:]))
                return 2
            r2 = run_cmd([PY, str(HERE / "scan_all_dps.py"), str(vdir / "char_data.json"), "--out", str(vdir)])
            if r2.returncode != 0:
                print("[%s] scan_all_dps 失败，终止扫描: %s" % (v["id"], (r2.stdout or "")[-300:] + (r2.stderr or "")[-200:]))
                return 2
        # 结果只经桥接层读取
        vb = Bridge(vdir)
        v_main = vb.get_main_dps()
        v_p1 = vb.get_panel_by_weapon_set(1)
        v_p2 = vb.get_panel_by_weapon_set(2)
        v_state = vb.get_build_state()
        v_rows = vb.get_dps_rows()
        if not (v_main.get("ok") and v_p1.get("ok") and v_p2.get("ok") and v_state.get("ok") and v_rows.get("ok")):
            print("[%s] 桥接层拒绝，终止扫描: %s" % (v["id"],
                  [r.get("reason") for r in (v_main, v_p1, v_p2, v_state, v_rows) if not r.get("ok")]))
            return 2
        v_tw = next((r for r in v_rows["rows"]
                      if r.get("group") == main_id and (main_ws is None or r.get("weaponSet") == main_ws)),
                     None)
        # 珠宝替换校验：其他珠宝 radius/conquered 不变 + allocatedNodes 不变
        jewel_check = None
        if v["kind"] in ("jewel_swap", "jewel_remove"):
            notes = []
            ok = True
            b_jw = {j["slot"]: j for j in b_state.get("jewels") or []}
            v_jw = {j["slot"]: j for j in v_state.get("jewels") or []}
            # PoB2 珠宝槽名 = "Jewel <节点哈希>"：被换/被移除槽按名称变化/消失识别
            if v["kind"] == "jewel_remove":
                gone = [s for s in b_jw if s not in v_jw]
                skip = set(gone)
                if len(gone) != 1:
                    ok = False
                    notes.append("移除校验异常: 消失槽数=%s" % len(gone))
            else:
                changed = [s for s in b_jw if s in v_jw and v_jw[s].get("name") != b_jw[s].get("name")]
                skip = set(changed)
                if len(changed) != 1:
                    ok = False
                    notes.append("替换校验异常: 改名槽数=%s" % len(changed))
                else:
                    bj, vj = b_jw[changed[0]], v_jw[changed[0]]
                    notes.append("替换珠宝自身 radius %s->%s conquered %s->%s（候选自身属性，非误改）" % (
                        bj.get("jewelRadiusIndex"), vj.get("jewelRadiusIndex"),
                        bj.get("conquered"), vj.get("conquered")))
            for slot, bj in b_jw.items():
                if slot in skip:
                    continue
                vj = v_jw.get(slot)
                if vj is None:
                    ok = False
                    notes.append("珠宝槽 %s 意外消失" % slot)
                elif (vj.get("jewelRadiusIndex") != bj.get("jewelRadiusIndex")
                      or vj.get("conquered") != bj.get("conquered")):
                    ok = False
                    notes.append("珠宝槽 %s radius/conquered 变化: %s -> %s" % (
                        slot, (bj.get("jewelRadiusIndex"), bj.get("conquered")),
                        (vj.get("jewelRadiusIndex"), vj.get("conquered"))))
            if v["kind"] == "jewel_swap" and v_state.get("allocatedNodes") != b_state.get("allocatedNodes"):
                ok = False
                notes.append("allocatedNodes 变化: %s -> %s" % (
                    b_state.get("allocatedNodes"), v_state.get("allocatedNodes")))
            jewel_check = {"ok": ok, "notes": notes}
        dev = sorted(set(deviation_flags(v_p1["panel"], structure) + deviation_flags(v_p2["panel"], structure)))
        main_delta = round((v_tw["dps"] - b_tw["dps"]), 1) if v_tw else None
        # 结构归因：一条变体可能拆成多条记录（每个受影响组一条；珠宝改树一条 tree_effect）
        attrs = attribute_records(structure, v, b_rows["rows"], v_rows["rows"],
                                  (baseline["ws1"], baseline["ws2"]),
                                  (v_p1["panel"], v_p2["panel"]), main_delta)
        base_rec = {
            "id": v["id"], "dimension": v["dim"],
            "original": v.get("old"), "replacement": v.get("new", "(移除)"),
            # 来源：本次记录取自哪个 socket group / 武器组（主输出口径）
            "socketGroupId": main_id,
            "weaponSet": main_ws,
            "scannedGroupId": v.get("group"),
            "scannedGroupRole": v.get("role"),
            "mainDps": {k: v_main.get(k) for k in ("skill", "group", "weaponSet", "dps", "avgHit", "crit", "caliber")},
            "mainRow": {k: v_tw.get(k) for k in ("group", "weaponSet", "dps", "avgHit", "crit")} if v_tw else None,
            "deltaDps": main_delta,
            "ws1Delta": panel_delta(baseline["ws1"], v_p1["panel"]),
            "ws2Delta": panel_delta(baseline["ws2"], v_p2["panel"]),
            "ws1Panel": v_p1["panel"], "ws2Panel": v_p2["panel"],
            "ws1Survival": survival_score(v_p1["panel"]), "ws2Survival": survival_score(v_p2["panel"]),
            "knownDeviations": dev,
            "knownDeviationNote": ("已知偏差，不计入替换失败: " + "/".join(dev)) if dev else "",
            "allocatedNodes": v_state.get("allocatedNodes"),
            "jewelCheck": jewel_check,
            "sourceTools": ["check_gates", "get_main_dps", "get_panel_by_weapon_set(ws1)",
                            "get_panel_by_weapon_set(ws2)", "get_build_state", "get_dps_rows",
                            "build_structure.json(归因)"],
            "repro": {"char": str(vdir / "char_data.json"),
                      "structure": str(STRUCTURE_FILE),
                      "cmds": ["run_build.py --char <变体> --out <目录> --ws1-group %s --ws2-group %s"
                                % (ws1_group, ws2_group),
                               "scan_all_dps.py <变体> --out <目录>"],
                      "note": "主输出口径：组 %s / 武器组 %s（来自 build_structure.json）" % (main_id, main_ws)},
            "seconds": round(time.time() - t0, 1),
        }
        for ai, at in enumerate(attrs):
            rec = dict(base_rec)
            rec["attributionIndex"] = ai
            rec["affectedRole"] = at["affectedRole"]
            rec["affectedGroupId"] = at["affectedGroupId"]
            rec["affectedWeaponSet"] = at["affectedWeaponSet"]
            rec["effectKind"] = at["effectKind"]
            rec["attributionSource"] = at["attributionSource"]
            rec["confidence"] = at["confidence"]
            rec["unresolvedReason"] = at["unresolvedReason"]
            rec["affectedDeltaDps"] = at.get("affectedDeltaDps")
            if at.get("deltaByWeaponSet") is not None:
                rec["deltaByWeaponSet"] = at["deltaByWeaponSet"]
            with rec_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print("[%s] ΔDPS=%s 归因=%s ws1Δ=%s ws2Δ=%s dev=%s %s (%.0fs)" % (
            v["id"], main_delta,
            "+".join("%s/%s" % (a["affectedRole"], a["effectKind"]) for a in attrs),
            panel_delta(baseline["ws1"], v_p1["panel"]), panel_delta(baseline["ws2"], v_p2["panel"]), dev,
            ("jc=" + str(jewel_check["ok"])) if jewel_check else "", time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
