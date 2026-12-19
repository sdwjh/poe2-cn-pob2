#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""边际收益扫描驱动（单变量替换扫描）

硬约束：
- 所有 PoB2 结果只经桥接层读取（import pob2_bridge.Bridge），不直接 open pob2_output.json
- 变体 = 程序化修改 char_data.json（管线产物），再走 run_build.py / scan_all_dps.py 生成结果
- 闸门/strict 失败即停：check_gates() 拒绝 → 立即终止并报告原因，exit 2
- 每条记录带主 DPS 四元组 + ws1/ws2 面板分列；四条已知偏差标注"已知偏差，不计入替换失败"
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
STRUCTURE_FILE = HERE / "build_structure.json"

# 显式覆盖的产物目录（None = 按运行期解析）
_DATA_DIR_OVERRIDE = None

# 候选池缓存（按扫描目录）
_CAND_CACHE = {}

# PoB2 辅助宝石家族缓存（按引擎目录）
_FAM_CACHE = {}


def _resolve_data_dir():
    """当前角色产物目录（运行期解析）。

    解析顺序与 agent_api._resolve_data_dir() 一致：
    1) 环境变量 POE2_DATA_DIR
    2) test_paths.resolve_role_data()（与所有测试同一套角色目录解析）
    3) kit/data 兜底

    角色隔离（每个角色一个产物目录）靠它生效 —— 整条链的模块都得认同一个目录，
    否则某个模块读了别的角色的产物，就是数据污染（症状常常是「缺小节」而不是报错）。

    必须运行期解析：import 时环境变量可能还没设、角色目录也可能后来才创建，
    import 时求值会把产物目录锁死成 kit/data（结果可能不对但不报错）。
    """
    if _DATA_DIR_OVERRIDE is not None:
        return _DATA_DIR_OVERRIDE[0]
    _env = os.environ.get("POE2_DATA_DIR")
    if _env:
        return Path(_env).resolve()
    try:
        import test_paths
        return Path(test_paths.resolve_role_data()).resolve()
    except Exception:
        return (HERE / "data").resolve()


def _resolve_scan_dir(data_dir=None):
    """扫描产物目录（运行期解析）：<产物目录>/scan。

    data_dir 为 None 时按 _resolve_data_dir() 解析。
    """
    if _DATA_DIR_OVERRIDE is not None:
        # 显式覆盖优先：覆盖时 scan 目录由调用方单独指定（可能不是 <data_dir>/scan）
        return _DATA_DIR_OVERRIDE[1]
    if data_dir is not None:
        return Path(data_dir).resolve() / "scan"
    return _resolve_data_dir() / "scan"


def __getattr__(name):
    """模块属性兜底：DATA / SCAN 每次访问都运行期解析。

    这两个名字历史上是 import 时求值的模块级常量，外部代码（solver.py、
    pareto_scan.py）按 ms.DATA / ms.SCAN 访问，这里保持同名可用，
    但取值改成运行期解析，避免 import 时锁死。

    注意：模块内代码不要直接用全局 DATA/SCAN，要用 _resolve_data_dir() /
    _resolve_scan_dir()（本模块 __getattr__ 对模块内全局名查找不生效）。

    显式改产物目录请用 set_data_dir_override()，不要直接给 ms.DATA 赋值：
    赋值会写进模块字典并永久遮蔽这里的运行期解析。
    """
    if name == "DATA":
        return _resolve_data_dir()
    if name == "SCAN":
        return _resolve_scan_dir()
    if name == "CAND_EQ":
        # 候选池也按运行期解析（原来 import 时读一次就锁死）
        return _candidates()[0]
    if name == "CAND_JW":
        return _candidates()[1]
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


def set_data_dir_override(data_dir, scan_dir=None):
    """显式覆盖产物目录（测试/库式调用用），返回旧值以便还原。

    data_dir=None 表示取消覆盖、回到运行期解析。
    scan_dir 单独指定扫描目录（默认 <data_dir>/scan）。
    """
    global _DATA_DIR_OVERRIDE
    old = _DATA_DIR_OVERRIDE
    if data_dir is None:
        _DATA_DIR_OVERRIDE = None
    else:
        _d = Path(data_dir).resolve()
        _s = Path(scan_dir).resolve() if scan_dir else (_d / "scan")
        _DATA_DIR_OVERRIDE = (_d, _s)
    return old


def clear_data_dir_override():
    """取消产物目录覆盖，回到运行期解析。"""
    global _DATA_DIR_OVERRIDE
    old = _DATA_DIR_OVERRIDE
    _DATA_DIR_OVERRIDE = None
    return old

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


def build_item_variants(char, equip_candidates=None, jewel_candidates=None, max_per_slot=3,
                       families=None):
    """按**当前角色**的装备与珠宝动态生成单件替换/移除变体（不写死槽位与物品名）。

    以前的 EQUIP_VARIANTS/JEWEL_VARIANTS 把槽位与物品名写死在代码里（x=4/12/5、
    old="Ritual Jewel"），只有某一个历史角色能对上；换角色就删错/换错，扫描结果
    静默失真。现在按当前 char_data 的实际装备槽与珠宝槽生成 —— 任何角色都适用。

    候选替换物来自扫描层候选池（scan/candidates.json：装备与珠宝的候选集）。
    """
    out = []
    _cand_eq, _cand_jw = _candidates()
    eq_cands = equip_candidates if equip_candidates is not None else list((_cand_eq or {}).values())
    jw_cands = jewel_candidates if jewel_candidates is not None else list((_cand_jw or {}).values())
    # ★ 词条族筛选（★ 进 PoB2 实测前必须过这一关）：
    #   ★ 候选必须自带命中目标词条族的词缀；★ 无关暗金与不相关底材一律不进实测。
    #   ★ families 为 None 时不过滤（★ 旧调用方保持原行为）。
    if families:
        _want = set(families)

        def _hits(c):
            _f = c.get("families")
            if _f is None:
                # ★ 候选没有族标注时按词缀文本现算（★ 不猜，★ 算不出就不算命中）
                _f = set()
                try:
                    import affix_index as _ai
                    for _t in (list(c.get("explicitLines") or []) + list(c.get("implicitLines") or [])):
                        _f.update(_ai.classify_text(_t))
                except Exception:
                    _f = set()
            return bool(_f & _want)

        eq_cands = [c for c in eq_cands if _hits(c)]
        jw_cands = [c for c in jw_cands if _hits(c)]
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


# ★ PoB2 单个技能组最多挂 5 个辅助（★ PoE2 规则；★ 超出即拒绝构造）
MAX_SUPPORTS_PER_GROUP = 5
# ★ 辅助宝石词典（★ 共享 lexicon 目录，★ 不随角色目录变）
SUPPORT_DICT_FILES = ("support_gem_bulk.json", "support_gem_cn_en.json")


def support_gem_names():
    """辅助宝石词典（★ 英文名集合）。

    ★ 变体构造**只认词典里的名字**：★ 不猜、★ 不模糊匹配、★ 不自动映射。
    """
    _names = set()
    for _fn in SUPPORT_DICT_FILES:
        _p = HERE / "data" / _fn
        try:
            _raw = json.loads(_p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(_raw, list):
            for _r in _raw:
                if isinstance(_r, dict) and _r.get("en"):
                    _names.add(str(_r["en"]).strip())
        elif isinstance(_raw, dict):
            for _v in _raw.values():
                if isinstance(_v, str) and _v.strip():
                    _names.add(_v.strip())
    return _names


def _group_supports(char, group_id, idx_map=None):
    """某技能组的辅助列表 -> (skills 下标, 辅助名列表)；找不到 -> (None, None)。

    ★ group_id 优先按 idx_map（★ 结构层组号 -> char_data skills 下标）解析；
    ★ 没有 idx_map 时按 char_data 的 skills 下标解释（★ 独立调用/单测用）。
    """
    _skills = (char or {}).get("skills") or []
    _i = None
    if idx_map:
        _i = idx_map.get(group_id)
        if _i is None:
            for _k, _v in idx_map.items():
                if str(_k) == str(group_id):
                    _i = _v
                    break
    if _i is None and isinstance(group_id, int) and 0 <= group_id < len(_skills):
        _i = group_id
    if _i is None or not (0 <= _i < len(_skills)):
        return None, None
    # 只取辅助：1.0 允许把**主动技能**插进另一个技能的插槽（国服样本里「裂地斩」就是），
    # 所以插槽里的条目不全是辅助，必须按 support 标志过滤。
    return _i, [si.get("typeLine") for si in (_skills[_i].get("socketedItems") or [])
               if si.get("support")]


def build_support_swap_variant(char, group_id, remove_support=None, add_support=None,
                               level=None, quality=None, idx_map=None):
    """构造「辅助组合替换」变体（★ 返回 dict；★ 不合格时 accepted=False + reason）。

    ★ 规则：★ 辅助名必须在**词典**里（★ 不猜不映射）；★ 重复拒绝；★ 超过 PoB2 上限拒绝；
    ★ 其余字段（★ 主技能 / 其他辅助 / 武器组）保持不变。
    """
    _i, _sups = _group_supports(char, group_id, idx_map)
    _base = {"id": "supswap_g%s" % group_id, "kind": "support_swap",
             "variant_type": "support_swap", "dim": "辅助组合替换",
             "group": group_id, "group_index": _i,
             "removed": remove_support, "added": add_support,
             "added_level": level, "added_quality": quality,
             "old": remove_support, "new": add_support}
    if _i is None:
        _base.update({"accepted": False, "reason": "结构层找不到组 %s" % group_id})
        return _base
    _sups = list(_sups or [])
    if remove_support and remove_support not in _sups:
        _base.update({"accepted": False,
                     "reason": "组 %s 未找到辅助 %s" % (group_id, remove_support)})
        return _base
    _after = [s for s in _sups if s != remove_support] if remove_support else list(_sups)
    if add_support:
        if not str(add_support).strip():
            _base.update({"accepted": False, "reason": "没给要加入的辅助"})
            return _base
        if str(add_support).strip() not in support_gem_names():
            _base.update({"accepted": False, "reason": "辅助不在词典：%s" % add_support})
            return _base
        if str(add_support).strip() in _after:
            _base.update({"accepted": False, "reason": "辅助重复：%s" % add_support})
            return _base
    _n = len(_after) + (1 if add_support else 0)
    if _n > MAX_SUPPORTS_PER_GROUP:
        _base.update({"accepted": False,
                     "reason": "辅助数量 %d 超过 PoB2 上限 %d" % (_n, MAX_SUPPORTS_PER_GROUP)})
        return _base
    _base.update({"accepted": True, "reason": "",
                  "id": "supswap_g%s_%s_%s" % (group_id, _slug(remove_support or "-"),
                                              _slug(add_support or "-"))})
    return _base


def build_passive_toggle_variant(char, add_hashes=None, remove_hashes=None):
    """构造「天赋节点增删」变体（★ 只接受 hash；★ 节点名一律拒绝）。

    ★ 当前 char_data.passives 只有 hash 集合，★ 没有 id->名字/类型映射 -> ★ 不反查、不猜。
    ★ **不验证天赋树连通性**（★ 需要 TreeData，★ 当前没有）-> ★ PoB2 是否接受由 accepted 判定。
    """
    _cur = list((((char or {}).get("passives") or {}).get("hashes")) or [])
    _add = list(add_hashes or [])
    _rm = list(remove_hashes or [])
    _base = {"id": "passtoggle", "kind": "passive_toggle",
             "variant_type": "passive_toggle", "dim": "天赋节点增删",
             "added": _add, "removed": _rm, "group": None}
    for _x in _add + _rm:
        if isinstance(_x, bool) or not isinstance(_x, int):
            _base.update({"accepted": False,
                         "reason": "当前只支持 hash 输入，节点名映射待数据层补齐（收到 %r）" % (_x,)})
            return _base
    _dup = [h for h in _add if h in _cur]
    if _dup:
        _base.update({"accepted": False, "reason": "节点已存在：%s" % _dup})
        return _base
    _miss = [h for h in _rm if h not in _cur]
    if _miss:
        _base.update({"accepted": False, "reason": "节点不存在：%s" % _miss})
        return _base
    _base.update({"accepted": True, "reason": "",
                  "id": "passtoggle_a%s_r%s" % ("_".join(str(x) for x in _add) or "none",
                                               "_".join(str(x) for x in _rm) or "none")})
    return _base


def variant_record_fields(v, delta_dps=None, delta_ehp=None):
    """形态变体的记录字段（★ 只记「改了什么 + 实测结果」，★ 不写「应该换」）。"""
    if v.get("variant_type") not in ("support_swap", "passive_toggle", "combined"):
        return {}
    _out = {"variant_type": v.get("variant_type"),
            "group_id": v.get("group"),
            "removed": v.get("removed"),
            "added": v.get("added"),
            "added_level": v.get("added_level"),
            "added_quality": v.get("added_quality"),
            "accepted": True,
            "delta_dps": delta_dps,
            "delta_ehp": delta_ehp}
    if v.get("variant_type") == "combined":
        # ★ 组合：★ 记下改了哪几项（★ 只记录，★ 不评价）
        _out["changes"] = v.get("changes")
    return _out


# ★ 单次组合的变动数上限（★ 防止意外跑太久）
MAX_COMBINED_CHANGES = 10


def _combined_to_subvariant(ch):
    """组合里的一项 change -> 单变体规格（★ 复用各单变体的 apply 逻辑）。"""
    _k = ch.get("kind")
    if _k == "support_swap":
        return {"kind": "support_swap", "group": ch.get("group_id"),
                "group_index": ch.get("group_index"),
                "removed": ch.get("remove"), "added": ch.get("add"),
                "added_level": ch.get("level"), "added_quality": ch.get("quality")}
    if _k == "passive_toggle":
        return {"kind": "passive_toggle",
                "added": list(ch.get("add_hashes") or []),
                "removed": list(ch.get("remove_hashes") or [])}
    if _k == "equip":
        return {"kind": "equip", "slot": ch.get("slot"), "new": ch.get("item_name")}
    return None


def _build_equip_change(ch):
    """组合里的装备替换（★ 必须在候选池里，★ 不猜）。"""
    if not ch.get("slot"):
        return {"accepted": False, "reason": "装备替换缺槽位"}
    if not ch.get("item_name"):
        return {"accepted": False, "reason": "装备替换缺物品名"}
    if _candidates()[0].get(ch.get("item_name")) is None:
        return {"accepted": False, "reason": "候选池里没有 %s" % ch.get("item_name")}
    return {"accepted": True, "reason": ""}


def build_combined_variant(char, changes, idx_map=None):
    """构造「组合变更」变体（★ changes **由调用方显式给出**，★ 不搜索组合空间）。

    ★ 返回 (variant, accepted, reason)。
    ★ 每项 change 的拒绝条件**复用单变体逻辑**（★ 辅助不在词典 / 重复 / 超上限 / 节点已存在 …）；
    ★ 任一 change 被拒 -> ★ **整个组合拒绝**，★ reason 指出**第几项**、为什么；
    ★ 全部通过 -> ★ 生成组合变体（★ variant_type="combined"）。
    ★ ★ 不验证天赋树连通性（★ 需要 TreeData，★ 当前没有）-> ★ PoB2 是否接受由 accepted 判定。
    """
    _changes = list(changes or [])
    if not _changes:
        return None, False, "必须指定至少一个变动"
    if len(_changes) > MAX_COMBINED_CHANGES:
        return None, False, "组合变动 %d 项超过上限 %d" % (len(_changes), MAX_COMBINED_CHANGES)
    _cur = copy.deepcopy(char)
    _out = []
    for _i, _ch in enumerate(_changes, 1):
        _k = _ch.get("kind")
        if _k == "support_swap":
            _v = build_support_swap_variant(_cur, _ch.get("group_id"),
                                           remove_support=_ch.get("remove"),
                                           add_support=_ch.get("add"),
                                           level=_ch.get("level"), quality=_ch.get("quality"),
                                           idx_map=idx_map)
        elif _k == "passive_toggle":
            _v = build_passive_toggle_variant(_cur, add_hashes=_ch.get("add_hashes"),
                                              remove_hashes=_ch.get("remove_hashes"))
        elif _k == "equip":
            _v = _build_equip_change(_ch)
        else:
            return None, False, ("第 %d 项 change 的 kind 不支持：%s（★ 只支持 support_swap / passive_toggle / equip）"
                                 % (_i, _k))
        if not _v.get("accepted"):
            return None, False, "第 %d 项 change 被拒：%s" % (_i, _v.get("reason"))
        _sub = _combined_to_subvariant(_ch)
        if _sub and _sub.get("kind") == "support_swap":
            # ★ 解析该组在 char_data 的 skills 下标（★ idx_map 优先，★ 否则按 char 下标）
            _gi = _sub.get("group_index")
            if _gi is None and idx_map:
                _gi = (idx_map or {}).get(_sub.get("group"))
            if _gi is None:
                _skills = (_cur.get("skills") or [])
                _g = _sub.get("group")
                if isinstance(_g, int) and 0 <= _g < len(_skills):
                    _gi = _g
            _sub["group_index"] = _gi
        _out.append(dict(_ch, **(_sub or {})))
        # ★ 真应用到副本上（★ 下一项要在**改后**的状态上校验）
        _cur = apply_variant(_cur, _sub, idx_map or {})
    _var = {"id": "combined_%d" % len(_out), "kind": "combined", "variant_type": "combined",
            "dim": "组合变更", "changes": _out, "accepted": True, "reason": ""}
    return _var, True, ""


def _parse_combined_spec(spec):
    """解析 --combined（★ 内联 JSON 字符串或 @文件路径；★ 返回 (参数, 错误)）。"""
    _s = (spec or "").strip()
    if not _s:
        return None, "组合变体规格为空"
    if _s.startswith("@"):
        _p = Path(_s[1:])
        try:
            _s = _p.read_text(encoding="utf-8")
        except Exception as _e:
            return None, "读不到组合规格文件 %s（%s）" % (_p, str(_e)[:80])
    try:
        _obj = json.loads(_s)
    except Exception as _e:
        return None, "组合规格不是合法 JSON（%s）" % str(_e)[:80]
    _changes = _obj.get("changes") if isinstance(_obj, dict) else _obj
    if not isinstance(_changes, list):
        return None, "组合规格要是 changes 列表"
    return {"changes": _changes}, None


def _parse_support_swap_spec(spec):
    """解析 --support-swap 规格：GROUP:REMOVE=ADD[:LV[:Q]]（★ 返回 (参数, 错误)）。"""
    _g, _, _rest = spec.partition(":")
    try:
        _gid = int(_g.strip())
    except ValueError:
        return None, "组号不是整数：%s" % _g
    _rm, _, _add = _rest.partition("=")
    _parts = _add.split(":")
    _lv = _parts[1].strip() if len(_parts) > 1 else ""
    _q = _parts[2].strip() if len(_parts) > 2 else ""
    return {"group_id": _gid, "remove_support": (_rm.strip() or None),
            "add_support": (_parts[0].strip() or None),
            "level": (int(_lv) if _lv.isdigit() else None),
            "quality": (int(_q) if _q.isdigit() else None)}, None


def _parse_passive_toggle_spec(spec):
    """解析 --passive-toggle 规格：ADD,REMOVE（★ hash 逗号分隔；★ 空段表示不改）。"""
    _a, _, _r = spec.partition(",")

    def _ints(_s):
        _out = []
        for _x in (_s or "").split(","):
            _x = _x.strip()
            if not _x:
                continue
            _out.append(int(_x) if _x.isdigit() else _x)   # ★ 节点名原样传下去 -> ★ 构造器拒绝
        return _out

    return {"add_hashes": _ints(_a), "remove_hashes": _ints(_r)}, None


def pob2_support_families(engine=None):
    """PoB2 的 Gems.lua -> {辅助名: gemFamily}（只取辅助宝石）。

    同族（gemFamily）的辅助才是可互相替换的候选，所以这个表就是「能不能换」的判据。
    """
    from engine_data import engine_dir
    _eng = Path(engine) if engine else engine_dir()
    _key = str(_eng)
    if _key in _FAM_CACHE:
        return _FAM_CACHE[_key]
    _p = _eng / "Data" / "Gems.lua"
    try:
        _t = _p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        _FAM_CACHE[_key] = {}
        return {}
    out = {}
    for _m in re.finditer(r'\["(Metadata/Items/Gems/[^"]+)"\]\s*=\s*\{([\s\S]*?)\n\t\},', _t):
        _blk = _m.group(2)
        if "support = true" not in _blk:
            continue
        _nm = re.search(r'name = "([^"]+)"', _blk)
        if not _nm:
            continue
        _fam = re.search(r'gemFamily = "([^"]*)"', _blk)
        out[_nm.group(1)] = _fam.group(1) if _fam else ""
    _FAM_CACHE[_key] = out
    return out
def support_swap_candidates(char, engine=None):
    """按当前角色生成辅助替换候选 -> (映射表, 跳过记录)。

    口径：
      - 候选 = PoB2 里存在的辅助宝石，且与被替换的辅助同 gemFamily（同族可替换）
      - 角色用到的辅助在 PoB2 里不存在 -> 跳过并记录，不猜
    为什么要生成：旧的 SUPPORT_SWAPS / CONTROL_SWAPS 写死的是历史角色的辅助名，
    换角色后一个都对不上 -> 辅助组合替换变体 0 个 -> 报告的「形态变更实测」是空的。
    """
    _fams = pob2_support_families(engine)
    _by_fam = {}
    for _n, _f in _fams.items():
        _by_fam.setdefault(_f, []).append(_n)
    _used = []
    for _sk in (char.get("skills") or []):
        for _si in (_sk.get("socketedItems") or []):
            if _si.get("support") and _si.get("typeLine"):
                _used.append(_si["typeLine"])
    _map = {}
    _skipped = []
    for _sup in sorted(set(_used)):
        _f = _fams.get(_sup)
        if _f is None:
            _skipped.append({"support": _sup,
                             "reason": "PoB2 的 Gems.lua 里没有这个辅助宝石"})
            continue
        _cands = [x for x in sorted(_by_fam.get(_f, [])) if x != _sup]
        if _cands:
            _map[_sup] = _cands
        else:
            _skipped.append({"support": _sup,
                             "reason": "PoB2 里没有同族（%s）的其它辅助" % (_f or "-")})
    return _map, _skipped
def _char_group_index(char, active_skill):
    """按主技能名找该组在 char_data skills 里的下标（找不到 -> None）。"""
    for _i, _sk in enumerate(char.get("skills") or []):
        if str(_sk.get("typeLine") or "") == str(active_skill or ""):
            return _i
    return None


def build_form_variants(char, structure, swaps):
    """按当前角色生成形态变更变体（辅助组合替换 / 天赋节点增删 / 组合变更）。

    口径：
      - 辅助组合替换 = 把组里的某个辅助换成**同族**（PoB2 的 gemFamily）的另一个
      - 天赋节点增删 = 摘掉一个**已分配且 PoB2 树里有**的节点
        （确定性抽样：hash 升序取前两个；不代表推荐，只给实测事实）
      - 组合变更 = 上面两种各取一项合在一起
    为什么要有：报告的「形态变更实测」小节按 variant_type 取这三类，
    扫描不产出它们 -> 该小节永远是空的。
    """
    out = []
    groups = {g["id"]: g for g in (structure.get("skill_groups") or [])}
    main_id = structure["main_damage_skill"]["socket_group_id"]
    main_group = groups.get(main_id) or {}
    gi = _char_group_index(char, main_group.get("active_skill") or "")
    # ① 辅助组合替换（主输出组）：同族替换
    _swaps = []
    if gi is not None:
        for sup in (main_group.get("supports") or []):
            cands = swaps.get(sup) or []
            if not cands:
                continue
            v = build_support_swap_variant(char, gi, remove_support=sup, add_support=cands[0])
            v["id"] = "supswap_g%s_%s" % (main_id, _slug(sup))
            v["group"] = main_id
            v["group_index"] = gi
            v["role"] = "main_damage"
            out.append(v)
            _swaps.append(v)
    # ② 天赋节点增删：摘掉一个已分配且 PoB2 树里有的节点
    _tv = char.get("treeVersion") or ""
    _nodes = set()
    if _tv:
        try:
            from engine_data import tree_nodes
            _nodes = set(tree_nodes(version=_tv))
        except Exception:
            _nodes = set()
    _hashes = [h for h in ((char.get("passives") or {}).get("hashes") or [])
               if (not _nodes) or str(h) in _nodes]
    _hashes.sort()
    _toggles = []
    for h in _hashes[:2]:
        v = build_passive_toggle_variant(char, remove_hashes=[h])
        v["id"] = "passtoggle_r%s" % h
        out.append(v)
        _toggles.append(v)
    # ③ 组合变更：辅助组合替换 + 天赋节点增删
    if _swaps and _toggles:
        _sv = _swaps[0]
        _tv2 = _toggles[0]
        _changes = [
            {"kind": "support_swap", "group_id": _sv.get("group_index"),
             "remove": _sv.get("removed"), "add": _sv.get("added")},
            {"kind": "passive_toggle", "add_hashes": [],
             "remove_hashes": list(_tv2.get("removed") or [])},
        ]
        _var, _ok, _why = build_combined_variant(char, _changes)
        if _ok:
            out.append(_var)
        else:
            out.append({"id": "combined_0", "kind": "combined", "variant_type": "combined",
                        "dim": "组合变更", "changes": _changes, "accepted": False, "reason": _why})
    return out
# 消融跳过的组（PoB2 引擎侧合成的组不在 char_data 里）
_ABLATION_SKIPPED = []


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
    # 辅助替换候选：按当前角色生成（PoB2 同族 gemFamily）；没有 char 时退回旧静态表。
    #   旧表 SUPPORT_SWAPS / CONTROL_SWAPS 写死的是历史角色的辅助名，换角色后一个都对不上。
    if char:
        _swaps, _swap_skipped = support_swap_candidates(char)
        _main_swaps = _ctrl_swaps = _swaps
    else:
        _main_swaps, _ctrl_swaps = SUPPORT_SWAPS, CONTROL_SWAPS
        _swap_skipped = []
    # ① 主输出组的辅助宝石替换（组号来自结构层）
    main_supports = groups.get(main_id, {}).get("supports", [])
    for sup in main_supports:
        for i, cand in enumerate(_main_swaps.get(sup, [])):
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
            for i, cand in enumerate(_ctrl_swaps.get(sup, [])):
                out.append(dict(id="ctrl_g%s_%s_%d" % (gid, _slug(sup), i + 1),
                                dim="辅助宝石替换(对照)", kind="support", group=gid,
                                old=sup, new=cand, role=g.get("role")))
    # 形态变更（辅助组合替换 / 天赋节点增删 / 组合变更）：按当前角色生成，
    # 报告的「形态变更实测」小节按 variant_type 取这三类。
    if char:
        out.extend(build_form_variants(char, structure, _main_swaps))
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
        # 只消融**char_data 里真的存在**的组：PoB2 0.26.0 起，导入 1.0 角色会
        # 由引擎侧合成一些组（默认武器攻击技能、升华授予的 Standard 技能），
        # 它们不在 char_data 里 —— 消融无从下手（找不到要删的技能），如实跳过。
        _skill_names = None
        if char is not None:
            _skill_names = set(str(sk.get("typeLine") or "") for sk in (char.get("skills") or []))
        for gid, g in sorted(groups.items()):
            if gid == main_id:
                continue
            _nm = str(g.get("active_skill") or "")
            if _skill_names is not None and _nm not in _skill_names:
                _ABLATION_SKIPPED.append({"group": gid, "active_skill": _nm,
                                          "reason": "该组是 PoB2 引擎侧合成的，char_data 里没有对应的技能"})
                continue
            out.append(dict(id="abl_g%s" % gid, dim="技能组消融", kind="group_remove",
                            group=gid, old=_nm, new=None,
                            role=g.get("role")))
    return out


PANEL_KEYS = ["life", "mana", "spirit", "energyShield", "evasion", "armour", "ward",
              "str", "dex", "int", "fireResist", "coldResist", "lightningResist", "chaosResist"]
# ★ 已知偏差按当前角色实测得出（★ 见结构层 known_deviations）；★ 归属 PoB2、★ 禁止修正；★ 出现即标注、★ 不判失败


def load_candidates(data_dir=None):
    """读候选池 scan/candidates.json。

    data_dir 为 None 时按运行期解析的产物目录取；不再用 import 时求值的全局 SCAN。
    """
    _scan = _resolve_scan_dir(data_dir)
    # 候选池是**可选输入**：没有它就只是没有装备/珠宝替换变体，
    # 不该让整轮扫描崩掉（缺文件 -> 空池）。
    try:
        j = json.loads((_scan / "candidates.json").read_text(encoding="utf-8"))
    except Exception:
        return ({}, {})
    return ({e["name"]: e for e in (j.get("equip") or [])},
            {e["name"]: e for e in (j.get("jewels") or [])})


def _candidates(data_dir=None):
    """候选池（运行期解析 + 按目录缓存）。

    原来在 import 时读一次并锁成 CAND_EQ/CAND_JW：换角色目录后仍用旧候选池。
    这里改成每次按当前产物目录取，并按目录缓存（同一目录内不重复读盘）。
    """
    _scan = _resolve_scan_dir(data_dir)
    _key = str(_scan)
    _cached = _CAND_CACHE.get(_key)
    if _cached is None:
        _cached = load_candidates(data_dir)
        _CAND_CACHE[_key] = _cached
    return _cached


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


# ★ 本轮各变体走的测量路径（★ 判据 J2-12 / J2-14 用）。
#   ★ daemon：★ PoB2 常驻进程 + 虚拟替换（★ pob2_daemon.py 的 reload 路径）
#   ★ batch：★ 一次性批量进程（★ measure_variants_batch.run_batch）
#   ★ single：★ 单变体独立进程（★ run_build + scan_all_dps，★ 面板类目标走这条）
_MEASURE_PATHS = {}


def _path_of(vid):
    """某个变体这次走的测量路径。"""
    return _MEASURE_PATHS.get(vid, "single")


def char_data_diff(base, var, max_paths=12):
    """变体 char_data 与基线 char_data 的差异（★ 字段路径 + 计数）。

    判据 J2-4：★ accepted=true 的变体，★ 其 char_data 与基线的差异必须 >= 1 个字段
    ★ （★ 排除「什么都没换」——★ 换了等于没换的变体，★ 实测结果没有意义）。

    返回 {"changed": bool, "count": int, "fields": [路径...]}。
    """
    _paths = []

    def _walk(a, b, prefix):
        if type(a) is not type(b):
            _paths.append(prefix)
            return
        if isinstance(a, dict):
            for _k in sorted(set(a) | set(b)):
                if _k not in a or _k not in b:
                    _paths.append(prefix + "." + str(_k))
                    continue
                _walk(a[_k], b[_k], prefix + "." + str(_k))
            return
        if isinstance(a, list):
            if len(a) != len(b):
                _paths.append(prefix + "[len %d->%d]" % (len(a), len(b)))
            for _i in range(min(len(a), len(b))):
                _walk(a[_i], b[_i], "%s[%d]" % (prefix, _i))
            return
        if a != b:
            _paths.append(prefix)

    _walk(base or {}, var or {}, "char_data")
    return {"changed": bool(_paths), "count": len(_paths),
            "fields": _paths[:max_paths],
            "truncated": len(_paths) > max_paths}


def apply_variant(base, v, idx_map):
    c = copy.deepcopy(base)
    if v["kind"] == "support":
        sk = c["skills"][idx_map[v["group"]]]
        for si in sk.get("socketedItems", []):
            if si.get("support") and si.get("typeLine") == v["old"]:
                si["typeLine"] = v["new"]
                break
        else:
            raise RuntimeError("组 %s 未找到辅助 %s" % (v["group"], v["old"]))
    elif v["kind"] == "support_swap":
        # ★ 辅助组合替换：★ 移除一个辅助 + 加入一个辅助（★ 等级/品质按 PoB2 读的 Level/Quality 属性写）
        _i = v.get("group_index")
        if _i is None:
            _i = (idx_map or {}).get(v.get("group"))
        if _i is None:
            raise RuntimeError("未找到组 %s" % v.get("group"))
        _sk = c["skills"][_i]
        _items = list(_sk.get("socketedItems") or [])
        _rm = v.get("removed")
        _add = v.get("added")
        _pos = None
        for _k2, _si in enumerate(_items):
            if _rm and _si.get("support") and _si.get("typeLine") == _rm:
                _pos = _k2
                break
        if _rm and _pos is None:
            raise RuntimeError("组 %s 未找到辅助 %s" % (v.get("group"), _rm))
        if _add:
            _props = [{"name": "SupportGem", "values": []}]
            if v.get("added_level") is not None:
                _props.append({"name": "Level", "values": [[str(v.get("added_level")), 0]]})
            if v.get("added_quality") is not None:
                _props.append({"name": "Quality", "values": [["%d%%" % v.get("added_quality"), 0]]})
            _new = {"typeLine": _add, "support": True, "properties": _props, "socketedItems": []}
            if _pos is None:
                _items.append(_new)
            else:
                _items[_pos] = _new
        elif _pos is not None:
            _items.pop(_pos)
        _sk["socketedItems"] = _items
    elif v["kind"] == "passive_toggle":
        # ★ 天赋节点增删：★ 只做 hash 集合的增删（★ 不验证连通性，★ PoB2 是否接受由 accepted 判定）
        _cur = list(((c.get("passives") or {}).get("hashes")) or [])
        _rmh = set(v.get("removed") or [])
        _addh = list(v.get("added") or [])
        c.setdefault("passives", {})["hashes"] = [h for h in _cur if h not in _rmh] + _addh
    elif v["kind"] == "combined":
        # ★ 组合变更：★ 按顺序把每项 change 应用到副本上（★ 复用各单变体的 apply 逻辑）
        for _ch in (v.get("changes") or []):
            _sub = _combined_to_subvariant(_ch)
            if _sub is None:
                raise RuntimeError("组合里不支持的 change：%s" % (_ch.get("kind"),))
            if _sub.get("kind") == "support_swap" and _sub.get("group_index") is None:
                # ★ 解析该组在 char_data 的 skills 下标（★ idx_map 优先，★ 否则按 char 下标）
                _gi = (idx_map or {}).get(_sub.get("group"))
                if _gi is None:
                    _skills = (c.get("skills") or [])
                    _g = _sub.get("group")
                    if isinstance(_g, int) and 0 <= _g < len(_skills):
                        _gi = _g
                _sub["group_index"] = _gi
            c = apply_variant(c, _sub, idx_map)
    elif v["kind"] == "equip":
        for it in c["equipment"]:
            if it.get("inventoryId") == v["slot"]:
                parts = v["new"].split(", ", 1)
                base_ = parts[1] if len(parts) > 1 else parts[0]
                cand = _candidates()[0].get(v["new"])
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
                cand = _candidates()[1].get(v["new"])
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


# ★ 已知偏差的字段签名（★ 四条：生命 / 火抗 / 敏捷 / 闪避）。
#   ★ ★ **判定不以这里为准**：★ 实际判定源是**结构层的 known_deviations.items[].key**
#   （★ 桥接层/结构层的唯一口径）；★ 这里只作为「已知偏差长什么样」的公开签名，
#   ★ 供测试与文档引用（★ agent_api 的目标模式标注也引用它）。
#   ★ 闪避（第 4 条）：★ **根因待定案** —— ★ 只测到「国服闪避 = PoB2 闪避 × 1.30」
#     在 poe2-cn-wegame 一个角色上成立（★ 13021/10016 = 1.29998）；★ 两个候选机制
#     （★ 未上限抗性转闪避 / 敏捷转闪避）已被受控实验排除（★ 见 ADAPTER-STATE.md 的 A7 行）。
#     ★ ★ char2 是**不同 BD**、★ 不可比，★ 不能拿它当「两个角色都成立」的论据
#     （★ 见 HARD-CONSTRAINTS.md §6.1/§6.3）；★ 推导见 poe2-dev/DEVIATIONS.md §4。
DEVIATION_SIGNATURE = ("life", "fireResist", "dex", "evasion")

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
    if v["kind"] in ("jewel_remove", "jewel_swap", "passive_toggle"):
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
        gid = v.get("group") if v["kind"] in ("support", "support_swap") else None
        role = role_by_group.get(gid) if gid is not None else None
        attrs.append({
            "affectedRole": role, "affectedGroupId": gid,
            "affectedWeaponSet": bound_by_group.get(gid) if gid is not None else None,
            "effectKind": "panel_only", "confidence": "high", "unresolvedReason": None,
            "attributionSource": ("build_structure.weapon_set_usage (ws1/ws2 面板字段比对)"
                                  + ("" if gid is not None else "；面板变化不绑定单一技能组")),
            "affectedDeltaDps": None})
    if not attrs:
        gid = v.get("group") if v["kind"] in ("support", "support_swap") else None
        role = role_by_group.get(gid) if gid is not None else None
        attrs.append({
            "affectedRole": role, "affectedGroupId": gid,
            "affectedWeaponSet": bound_by_group.get(gid) if gid is not None else None,
            "effectKind": "no_effect", "confidence": "high", "unresolvedReason": None,
            "attributionSource": "get_dps_rows() 行比对 + 面板比对（均无变化）",
            "affectedDeltaDps": None})
    return attrs


def _zero_delta_reason(rec):
    """Δ=0 的变体记录给原因说明：区分「真 0」与「没生效」。

    真 0 = 替换确实写进了变体，只是主输出 DPS 没有变化；
    没生效 = 替换根本没写进变体，PoB2 侧量到的还是原配置。
    """
    _kind = rec.get("effectKind") or "未标"
    _dim = rec.get("dimension") or "未标维度"
    _role = rec.get("affectedRole") or "未标角色"
    _path = rec.get("measurementPath") or "未标"
    _cdiff = rec.get("charDataDiff") or {}
    _tail = "维度 %s，角色 %s" % (_dim, _role)
    if _path == "daemon":
        _tail += "，daemon 路径面板未验证"
    if not _cdiff.get("changed"):
        return "没生效：替换没有写进变体 char_data，PoB2 侧量到的还是原配置（%s）" % _tail
    if _kind == "panel_only":
        _why = "真 0：主输出 DPS 未变，只有面板字段变化"
    elif _kind == "no_effect":
        _why = "真 0：替换已生效，DPS 行逐行比对无变化"
    else:
        _why = "真 0：替换已生效，归因到的 DPS 变化汇总为 0"
    return "%s（%s）" % (_why, _tail)
def survival_score(panel):
    """生存面板评分（文档化公式）：生命+护盾+威术 + 0.1*(闪避+护甲) + 100*四抗总和"""
    if not panel:
        return None
    res = sum(panel.get(k) or 0 for k in ("fireResist", "coldResist", "lightningResist", "chaosResist"))
    return round((panel.get("life") or 0) + (panel.get("energyShield") or 0) + (panel.get("ward") or 0)
                 + 0.1 * ((panel.get("evasion") or 0) + (panel.get("armour") or 0)) + 100 * res, 1)


def load_structure(path=None):
    """读取 build_structure.json（build_structure.py 的输出）。

    不给路径时按**当前角色目录**找（与 main() 同一规则），角色目录没有才退回
    kit 根目录的旧版布局 —— 结构层跟着角色走，才不会被别的角色的结构污染。
    """
    if path:
        p = Path(path)
    else:
        _role_st = _resolve_data_dir() / "build_structure.json"
        p = _role_st if _role_st.is_file() else STRUCTURE_FILE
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
    ap.add_argument("--batch", action="store_true",
                    help="批量优先：先用批量路径产出变体产物，再由同一段记录逻辑建记录；自检不过的变体回退慢路径")
    ap.add_argument("--reuse", action="store_true",
                    help="变体目录已有产物时跳过管线（测试用）")
    ap.add_argument("--data-dir", default=None,
                    help="产物目录（角色隔离用）：闸门/基线/候选池都从这里读")
    ap.add_argument("--support-swap", action="append", default=[],
                    help="辅助组合替换：GROUP:REMOVE=ADD[:LV[:Q]]（★ 可重复；★ 词典外名字直接拒绝）")
    ap.add_argument("--passive-toggle", action="append", default=[],
                    help="天赋节点增删：ADD,REMOVE（★ hash 逗号分隔；★ 节点名直接拒绝）")
    ap.add_argument("--combined", action="append", default=[],
                    help="组合变更：内联 JSON（★ {\"changes\":[...]}）或 @文件路径；★ 变动项上限 10")
    a = ap.parse_args()
    # 角色隔离：产物目录必须跟着 --data-dir 走，否则会读到别的角色的
    #   闸门报告/基线产物（数据污染，且症状是「缺小节」而不是报错，极难查）。
    # 全部走运行期解析：--data-dir 优先，其次环境变量 / 角色目录解析，最后 kit/data 兜底。
    data_dir = Path(a.data_dir).resolve() if a.data_dir else _resolve_data_dir()
    scan_dir = _resolve_scan_dir(data_dir)

    # 结构层：主输出组 / 扫描目标组全部来自 build_structure.json（不硬编码组号）
    # 结构文件跟着角色目录走（--data-dir 隔离）：
    # 角色目录没有才退回 kit 根目录的旧版布局。
    # 不跟着走会读到别的角色（或过期）的结构层 -> 扫描口径与角色对不上。
    _st_path = a.structure
    if not _st_path:
        _role_st = data_dir / "build_structure.json"
        _st_path = _role_st if _role_st.is_file() else STRUCTURE_FILE
    try:
        structure = load_structure(_st_path)
    except RuntimeError as e:
        print("%s" % e)
        return 2
    main_id = structure["main_damage_skill"]["socket_group_id"]
    main_skill = structure["main_damage_skill"].get("skill_name") or ""
    main_ws = structure["main_damage_skill"].get("weapon_set")
    # 变体按【当前角色】生成（装备/珠宝的槽位与物品名）：
    # 静态表 EQUIP_VARIANTS/JEWEL_VARIANTS 写死的是旧角色的槽位，
    # 换角色就会对不存在的槽位报错并中止整个扫描。
    base_char = json.loads((data_dir / "char_data.json").read_text(encoding="utf-8"))
    all_variants = build_variants(structure, char=base_char)
    by_id = {v["id"]: v for v in all_variants}
    if a.ids.strip() == "*":
        ids = [v["id"] for v in all_variants]
    elif not a.ids.strip():
        ids = []   # ★ 空 = 只跑 CLI 指定的形态变体（★ --support-swap / --passive-toggle）
    else:
        ids = [s.strip() for s in a.ids.split(",") if s.strip()]
    variants = [by_id[i] for i in ids if i in by_id]
    missing = [i for i in ids if i not in by_id]
    if missing:
        print("未知变体 id: %s" % missing)
        return 2
    print("结构: 主输出组 %s（%s / 武器组 %s）| 变体 %d 个"
          % (main_id, main_skill, main_ws, len(variants)))
    # 辅助替换候选：按当前角色生成；跳过项如实打印（不猜）
    _sw_map, _sw_skip = support_swap_candidates(base_char)
    if _sw_skip:
        print("辅助替换跳过 %d 条：" % len(_sw_skip))
        for _s in _sw_skip:
            print("    %s —— %s" % (_s["support"], _s["reason"]))

    # 闸门/strict：失败即停
    base_bridge = Bridge(data_dir)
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

    # 组号 -> skills 下标映射（仅 support 变体需要；经桥接层签名匹配）
    idx_map = {}
    for v in variants:
        if v["kind"] == "support" and v["group"] not in idx_map:
            idx_map[v["group"]] = group_skill_index(base_bridge, base_char, v["group"])
    rec_file = scan_dir / ("records_%s.jsonl" % a.tag)
    # ★ 批量优先（★ --batch）：★ 先用批量路径算出变体产物，★ 再由**同一段**记录逻辑建记录
    #   （★ 记录格式天然一致，★ 因为建记录用的就是同一套 attribute_records + 桥接层读产物）
    #   自检不过（★ 数值与基线相同 -> ★ 编辑未生效）的变体**回退慢路径**单独重算。
    _batch_ids = set()
    if a.batch:
        import measure_variants_batch as _mvb
        _bchar = json.loads(json.dumps(base_char))
        _bchar["_data_dir"] = str(data_dir)
        # ★ 变体集合 = 静态表 + 按当前角色动态生成（★ 与批量路径同一套构造器，★ 不新增变体类型）
        _orig_ids = set(x["id"] for x in variants)
        _bvars = list(variants)
        _have = set(x["id"] for x in _bvars)
        for _v in build_variants(structure, char=base_char, include_ablation=True):
            if _v["id"] not in _have:
                _bvars.append(_v)
                _have.add(_v["id"])        # 消融跳过的组：如实打印（PoB2 引擎侧合成的组不在 char_data 里，消融无从下手）
        if _ABLATION_SKIPPED:
            print("消融跳过 %d 组（PoB2 引擎侧合成，char_data 里没有对应技能）：" % len(_ABLATION_SKIPPED))
            for _s in _ABLATION_SKIPPED:
                print("    组 %s %s —— %s" % (_s["group"], _s["active_skill"], _s["reason"]))
        # ★ support 变体需要「组号 -> char_data skills 下标」映射（★ 与慢路径同一套，★ 用桥接层签名匹配）
        for _v in _bvars:
            if _v["kind"] in ("support", "group_remove") and _v["group"] not in idx_map:
                try:
                    idx_map[_v["group"]] = group_skill_index(base_bridge, base_char, _v["group"])
                except RuntimeError:
                    pass
        _ops, _skipped = _mvb.build_ops(_bvars, _bchar, idx_map, sys.modules[__name__], structure)
        print("批量：变体 %d 个（可批量 %d 个，跳过 %d 个）" % (len(_bvars), len(_ops), len(_skipped)), flush=True)
        _dres = _mvb.run_batch_daemon(data_dir, _ops, None)
        _done = set(v["id"] for v in ((_dres or {}).get("variants") or []) if v.get("ok"))
        # ★ 判据 J2-12：★ 记住哪些变体是走 daemon/reload 路径测的（★ 那条路径数值可信维度有限）
        _daemon_ids = set(_done)
        _rest = [v for v in _ops if v["id"] not in _done]
        _bres = _mvb.run_batch(data_dir, _rest, None, main_id) if _rest else {
            "base": (_dres or {}).get("base") or {"rows": []}, "variants": []}
        if _dres:
            _bres.setdefault("variants", []).extend(
                [v for v in (_dres.get("variants") or []) if v.get("ok")])
        if _bres.get("error"):
            print("批量失败：%s" % _bres.get("error"))
            return 2
        _trust, _distrust = _mvb.self_check(_bres)
        _mvb.write_products(scan_dir, _bres, set(_trust))
        _batch_ids = set(_trust)
        # ★ 判据 J2-12：★ 逐变体标路径（★ daemon 的单独标，★ 其余批量路径的是 batch）
        for _vid in _daemon_ids:
            _MEASURE_PATHS[_vid] = "daemon"
        for _vid in _batch_ids:
            if _vid not in _MEASURE_PATHS:
                _MEASURE_PATHS[_vid] = "batch"

        # ★ --batch 模式**接管**记录文件（★ 幂等）：★ 先清空，★ 本轮记录全部来自本次扫描
        #   （★ 否则重复跑会把同一变体写两遍 -> ★ 归因断言按 id 计数就会翻倍）
        rec_file.write_text("", encoding="utf-8")
        print("批量：产物 %d 个；★ 自检不过 %d 个 -> 回退慢路径（%s）"
              % (len(_trust), len(_distrust), ", ".join(_distrust[:6])), flush=True)
        # ★ 批量产出的变体也要进记录循环（★ 走复用分支，★ 不重跑 33 秒管线）
        # ★ 批量产出的变体都要进记录循环（★ 走复用分支，★ 不重跑 33 秒管线）
        for _v in _bvars:
            if _v["id"] not in _orig_ids:
                variants.append(_v)
    rec_file.parent.mkdir(parents=True, exist_ok=True)
    # ★ 形态级变体（★ 辅助组合替换 / 天赋节点增删）：★ 由 CLI 指定，★ 逐条校验后入列
    _new_variants = []
    _rejected = []
    for _spec in (getattr(a, "support_swap", None) or []):
        _p, _err = _parse_support_swap_spec(_spec)
        if _err:
            print("★ --support-swap 规格错误：%s" % _err)
            return 2
        _gid = _p["group_id"]
        if _gid not in idx_map:
            try:
                idx_map[_gid] = group_skill_index(base_bridge, base_char, _gid)
            except RuntimeError:
                _rejected.append({"id": "supswap_g%s" % _gid, "kind": "support_swap",
                                  "variant_type": "support_swap", "dim": "辅助组合替换",
                                  "group": _gid, "removed": _p["remove_support"],
                                  "added": _p["add_support"], "added_level": _p["level"],
                                  "added_quality": _p["quality"],
                                  "accepted": False, "reason": "结构层找不到组 %s" % _gid})
                continue
        _v = build_support_swap_variant(base_char, _gid,
                                        remove_support=_p["remove_support"],
                                        add_support=_p["add_support"],
                                        level=_p["level"], quality=_p["quality"], idx_map=idx_map)
        (_new_variants if _v.get("accepted") else _rejected).append(_v)
    for _spec in (getattr(a, "passive_toggle", None) or []):
        _p, _err = _parse_passive_toggle_spec(_spec)
        if _err:
            print("★ --passive-toggle 规格错误：%s" % _err)
            return 2
        _v = build_passive_toggle_variant(base_char, add_hashes=_p["add_hashes"],
                                          remove_hashes=_p["remove_hashes"])
        (_new_variants if _v.get("accepted") else _rejected).append(_v)
    for _spec in (getattr(a, "combined", None) or []):   # ★ getattr 兜底（★ 旧调用方手搓 Namespace）
        _p, _err = _parse_combined_spec(_spec)
        if _err:
            print("★ --combined 规格错误：%s" % _err)
            return 2
        # ★ 组合里的 support_swap 也要解析组号（★ 结构层组号 -> char_data skills 下标）
        for _ch in _p["changes"]:
            if _ch.get("kind") == "support_swap":
                _gid = _ch.get("group_id")
                if _gid is not None and _gid not in idx_map:
                    try:
                        idx_map[_gid] = group_skill_index(base_bridge, base_char, _gid)
                    except RuntimeError:
                        pass
        _v, _ok, _why = build_combined_variant(base_char, _p["changes"], idx_map=idx_map)
        if not _ok:
            _rejected.append({"id": "combined_%d" % len(_p["changes"]), "kind": "combined",
                              "variant_type": "combined", "dim": "组合变更",
                              "changes": _p["changes"], "accepted": False, "reason": _why})
            continue
        _new_variants.append(_v)
    variants.extend(_new_variants)   # ★ CLI 指定的形态变体一律入列
    # ★ 被拒的变体也入记录（★ accepted=false + reason，★ 不静默消失）
    for _v in _rejected:
        _rec = {"id": _v.get("id"), "dimension": _v.get("dim"),
                "variant_type": _v.get("variant_type"), "group_id": _v.get("group"),
                "removed": _v.get("removed"), "added": _v.get("added"),
                "added_level": _v.get("added_level"), "added_quality": _v.get("added_quality"),
                "accepted": False, "reason": _v.get("reason"),
                "deltaDps": None, "delta_ehp": None,
                "effectKind": "no_effect", "affectedRole": None,
                "affectedGroupId": _v.get("group"), "affectedWeaponSet": None,
                "attributionSource": "变体构造校验（★ 未进入 PoB2 实测）",
                "confidence": "high", "unresolvedReason": _v.get("reason"),
                "socketGroupId": main_id, "weaponSet": main_ws,
                "scannedGroupId": _v.get("group"), "scannedGroupRole": None,
                "mainDps": {}, "mainRow": {}, "ws1Delta": {}, "ws2Delta": {},
                "ws1Panel": {}, "ws2Panel": {}, "ws1Survival": None, "ws2Survival": None,
                "knownDeviations": [], "knownDeviationNote": "", "allocatedNodes": None,
                "jewelCheck": None, "sourceTools": ["变体构造校验"], "seconds": 0.0,
                # ★ 被拒的变体没进 PoB2 实测 -> char_data 没被改（★ 差异为 0）
                "charDataDiff": {"changed": False, "count": 0, "fields": [], "truncated": False}}
        with rec_file.open("a", encoding="utf-8") as _fh:
            _fh.write(json.dumps(_rec, ensure_ascii=False) + "\n")
        print("[%s] 变体构造被拒：%s" % (_v.get("id"), _v.get("reason")))

    for v in variants:
        t0 = time.time()
        vdir = scan_dir / v["id"]
        vdir.mkdir(parents=True, exist_ok=True)
        try:
            vchar = apply_variant(base_char, v, idx_map)
            # ★ 判据 J2-4：★ 先算 char_data 差异（★ 换了等于没换 -> 后面就知道这变体没意义）
            _cdiff = char_data_diff(base_char, vchar)
        except RuntimeError as e:
            print("[%s] 变体构造失败: %s" % (v["id"], e))
            return 2
        (vdir / "char_data.json").write_text(json.dumps(vchar, ensure_ascii=False), encoding="utf-8")
        # 闸门产物随目录复制（桥接层 _require_ready 依赖）
        for f in ("verify_all.json", "char_data_alignment.json"):
            (vdir / f).write_bytes((data_dir / f).read_bytes())
        # 管线产物生成路径：run_build（面板）→ scan_all_dps（DPS 行）
        reuse = (a.reuse or v["id"] in _batch_ids) and (vdir / "pob2_output.json").is_file() and (vdir / "all_skill_dps.json").is_file()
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
            # ★ 判据 J2-3：★ 变体构造成功 -> accepted=true（★ 走到这里说明已进 PoB2 实测）
            "accepted": True,
            # ★ 判据 J2-12 / J2-14：★ 这次测量走的是哪条路径。
            #   daemon  = PoB2 常驻进程 + 虚拟替换（★ 快 11 倍，★ 但 reload 路径面板不可信）
            #   batch   = 一次性批量进程（★ 一个进程跑完所有变体，★ 自检不过会回退）
            #   single  = 单变体独立进程（★ 最保守，★ 面板类目标走这条）
            "measurementPath": _path_of(v["id"]),
            # ★ 可信维度：★ daemon 路径只验证过 DPS 行逐行一致（★ 实测 14/14），
            #   ★ 面板受 A4 约束（同进程武器组切换会污染面板）-> ★ 不标 panels。
            "trustedDimensions": (["dpsRows"] if _path_of(v["id"]) == "daemon"
                                  else ["dpsRows", "panels"]),
            "reason": "",
            # ★ 判据 J2-4：★ 变体 char_data 与基线的差异（★ 排除「什么都没换」）
            "charDataDiff": _cdiff,
            "seconds": round(time.time() - t0, 1),
        }
        _vd = round(survival_score(v_p1["panel"]) - survival_score(baseline["ws1"]), 1)
        base_rec.update(variant_record_fields(v, main_delta, _vd))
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
            if rec.get("accepted") and not rec.get("deltaDps"):
                rec["reason"] = _zero_delta_reason(rec)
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