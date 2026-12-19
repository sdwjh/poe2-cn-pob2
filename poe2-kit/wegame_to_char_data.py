#!/usr/bin/env python3
"""WeGame(PoE2 国服助手) 数据 -> PoB2 可导入的 charData（英文）。

输入: samples/<当前角色>/*.json
输出: poe2/data/char_data.json  (PoB2 ImportTab 期望的 charData 结构)
"""
from __future__ import annotations

import difflib
import json
import re
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mod_translator import ModTranslator

HERE = Path(__file__).resolve().parent
# ★ 产物目录：默认 here/data；可用环境变量 POE2_DATA_DIR 指向**别的角色目录**。
#   角色隔离（每个角色一个产物目录）靠它生效 —— 整条链的模块都得认同一个目录，
#   否则某个模块读了别的角色的产物，就是**数据污染**（症状常常是"缺小节"而不是报错）。
DATA = Path(os.environ.get("POE2_DATA_DIR") or (HERE / "data")).resolve()
SAMPLES = HERE.parent / "samples" / "poe2-cn-wegame-1.0"
OUT_NAME = "char_data.json"

# 属性名 -> PoB2 需要的名字。
# PoB2 的 ImportItem 精确匹配这些字符串（带空格！）：
#   Quality / Radius / Limited to / Evasion Rating / Energy Shield / Runic Ward / Armour
# 腾讯的双语格式 "[Evasion|闪避值]" 取 "|" 左侧得到 "Evasion"，**PoB2 不认**（它要 "Evasion Rating"）。
# 所以双语形式也要走这张表，不能只取左侧。
PROPERTY_MAP = {
    # --- 双语关键词形式（腾讯的 [EN|中文]）---
    "[Quality|品质]": "Quality",
    "[Evasion|闪避值]": "Evasion Rating",
    "[EnergyShield|能量护盾]": "Energy Shield",
    "[Ward|符文结界]": "Runic Ward",
    "[Armour|护甲]": "Armour",
    "[Radius|半径]": "Radius",
    "[LimitedTo|仅限]": "Limited to",
    # --- 纯中文形式 ---
    "等级": "Level", "品质": "Quality", "品质（攻击词缀）": "Quality", "品质（防御词缀）": "Quality",
    "闪避值": "Evasion Rating", "能量护盾": "Energy Shield", "护甲": "Armour",
    "符文结界": "Runic Ward", "半径": "Radius", "仅限": "Limited to",
    "力量": "Str", "敏捷": "Dex", "智慧": "Int",
    "保留": "Reservation", "额外保留": "Spirit Reservation", "消耗及保留加成": "Reservation",
    "消耗": "Mana Cost", "消耗加成": "Reservation",
    "冷却时间": "Cooldown", "施放时间": "Cast Time", "每秒攻击次数": "Attacks per Second",
    "攻击速度": "Attack Speed", "攻击伤害": "Physical Damage", "堆叠数量": "Stack Size",
    # --- 槽位名（PoB2 用它判断装备类型；ImportItem 里 slotMap 已处理，这些只作 fallback）---
    "手套": "Gloves", "鞋子": "Boots", "头盔": "Helmet", "腰带": "Belt",
    "项链": "Amulet", "戒指": "Ring", "咒符": "Charm", "药剂": "Flask",
    "护身符": "Amulet", "盾牌": "Shield", "法杖": "Wand", "权杖": "Sceptre",
    "短剑": "Dagger", "战矛": "Spear", "弩": "Crossbow", "连枷": "Flail", "法杖武器": "Staff",
}

# 关键词的英文别名（不带方括号的中文形态）
PROPERTY_ALIAS = {
    "Evasion": "Evasion Rating",
    "EnergyShield": "Energy Shield",
    "Energy Shield": "Energy Shield",
    "Ward": "Runic Ward",
    "Runic Ward": "Runic Ward",
    "Armour": "Armour",
    "Quality": "Quality",
}

CJK = re.compile(r"[\u4e00-\u9fff]")
KW = re.compile(r"\[([^\]|]*)\|([^\]]*)\]")
NUM = re.compile(r"\d+(?:\.\d+)?")


def cjk_only(s: str) -> str:
    return "".join(CJK.findall(s or ""))


def norm(s: str) -> str:
    return re.sub(r"\s+", "", NUM.sub("#", s or ""))


def en_kw(s: str) -> str:
    return KW.sub(lambda m: m.group(1), s or "")


def _unique_enrich(e: dict, cn_map: dict, en_map: dict) -> dict:
    """unique 物品：还原英文名（PoB2 据此匹配 uniqueDB）+ 英文固有词缀。"""
    out = {}
    cn_name = str(e.get("name") or "")
    if not cn_name:
        return out
    u = cn_map.get(cn_name)
    if not u:
        return out
    en_name = u.get("en")
    if not en_name:
        return out
    out["name"] = en_name
    # base type：用 poe2db 英文页的 base（国服 baseType 可能是 unique 专名）
    en_info = en_map.get(en_name)
    if en_info and en_info.get("base"):
        out["typeLine"] = en_info["base"]
    # 英文固有词缀：仅当 PoB2 自己的 Uniques 表没有该物品时才补
    if en_info and en_info.get("mods"):
        out["enUniqueMods"] = [m for m in en_info["mods"] if m and not m.startswith("class=")]
    return out


def cn_armour(eq: dict) -> dict:
    """从腾讯物品的 properties 里取最终防御值。"""
    out: dict[str, int] = {}
    for p in (eq.get("properties") or []):
        nm = str(p.get("name", ""))
        vals = p.get("values") or []
        if not vals:
            continue
        v = vals[0][0] if isinstance(vals[0], (list, tuple)) else vals[0]
        try:
            num = int(float(str(v).replace("%", "").replace("+", "")))
        except (TypeError, ValueError):
            continue
        if "闪避" in nm:
            out["Evasion"] = num
        elif "能量护盾" in nm:
            out["EnergyShield"] = num
        elif "护甲" in nm:
            out["Armour"] = num
        elif "符文结界" in nm:
            out["Ward"] = num
    return out


def en_prop(name: str) -> str:
    """把腾讯的属性名转成 PoB2 期望的名字。"""
    if not name:
        return name
    raw = name.strip()
    if raw in PROPERTY_MAP:
        return PROPERTY_MAP[raw]
    if "|" in raw:
        en = en_kw(raw).strip()
        return PROPERTY_ALIAS.get(en, en)
    return PROPERTY_MAP.get(raw, raw)


# ★ 最后兜底：GGG 资产名桥（icon URL 末段 -> PoB2 英文名）
#   语言无关，任意角色可用；词典未覆盖时启用。
#   能力边界（实测）：icon 带变体后缀时命中率低 —— 例如 "BootsInt04" / "FlaskMana09"
#   / "Focus08" 都不在 GGG 的基底名集合里（真实角色装备 14 件命中 3 件）。
#   所以它是**兜底**（词典漏了还能捞回一部分），不是主力；
#   主力仍是 stat_templates.json + mod_* 词典（覆盖率 100%）。
#   命中不了的会进 UNRESOLVED —— strict 模式会如实失败，不猜。
try:
    from asset_bridge import asset_from_icon, resolve as asset_resolve
    _AB_IDX = None
except Exception:
    asset_from_icon = None
    asset_resolve = None

STRICT = False
UNRESOLVED = []


def _lex_tables():
    """统一词典（公式化：纯查表，无角色特例）。
    唯一数据源 = poe2/data/lexicon.json（由 build_lexicon.py 从 GGG 侧生成）。
    """
    try:
        _lex = json.loads((DATA / "lexicon.json").read_text(encoding="utf-8"))
    except Exception:
        _lex = {"domains": {}}
    return _lex.get("domains") or {}


_DOM = _lex_tables()


def _norm_key(s):
    return re.sub(r"[\s\u3000]+", "", str(s or ""))


def lex_resolve(domain, cn_name):
    """CN 名 -> EN 名（查表，查不到返回 None，绝不猜）。"""
    d = _DOM.get(domain) or {}
    m = d.get("cn") or {}
    hit = m.get(cn_name)
    if hit:
        return hit
    key = _norm_key(cn_name)
    if not key:
        return None
    cands = {v for k, v in m.items() if _norm_key(k) == key}
    return next(iter(cands)) if len(cands) == 1 else None


def RESOLVE(domain, cn_name, *fallbacks):
    """查词典 -> 回落表。查不到【不】立刻记 UNRESOLVED（由调用链最终决定）。"""
    v = lex_resolve(domain, cn_name)
    if v:
        return v
    for fb in fallbacks:
        if fb:
            return fb
    return None


def UNRESOLVED_ADD(domain, cn_name):
    """整条域链都失败后才记入 UNRESOLVED（strict 模式下据此失败）。"""
    UNRESOLVED.append("%s: %s" % (domain, cn_name))
    return None


def prop_value_form(text: str) -> str:
    """把国服属性**值**翻译成 PoB2 期望的形态（同一份数据，只换形态，不改数值）。

    PoB2 的 Classes/ImportTab.lua:1224-1239 按**下标**读技能等级：
        properties[i]   name == "Level"            -> 技能等级
        properties[i+1] "N Level from Gem"       -> 宝石提供的等级
        properties[i+2] "N Level from Corruption" -> 腐化提供的等级
    国服把同样的信息拆成中文条目（「技能石等级 N」「由腐化 +N 等级」），
    不翻译的话 PoB2 的 match 落空 -> 宝石等级/腐化等级丢失（技能等级算错）。
    """
    s = str(text or "")
    m = re.match(r"^技能石等级\s+(-?\d+)$", s)
    if m:
        return "%s Level from Gem" % m.group(1)
    # 「技能石等级（最大） N」是**上限**，不是当前等级 —— 不译成 Gem（否则会挤掉真正的
    # from Gem 位）。它由 PoB2 自己的宝石表提供 maxLevel，不需要我们喂。
    m = re.match(r"^由腐化\s+\+?(-?\d+)\s+等级$", s)
    if m:
        return "%s Level from Corruption" % m.group(1)
    return s


def conv_granted_skills(gs_list, translate_skill):
    """把国服的 grantedSkills 转成 PoB2 期望的形态。

    PoB2 侧（Classes/ImportTab.lua:1552-1562）：
        local grantedSkills = string.format("%s: %s", grantedSkillInfo.name, level)
        local modList = modLib.parseMod(grantedSkills)
    配合 ModParser:3599-3600 的规则：
        ["grants skill: %D+"]              -> grantedExtraSkill(skill, 1)
        ["grants skill: level (%d+) (.+)"]  -> grantedExtraSkill(skill, num)
    即最终文本要是 "grants skill: level 25 Eviscerate" ->
        name = "grants skill"，level 部分 = "level 25 Eviscerate"。

    国服给的是 {"name": "获得技能", "values": [["战矛飞掷", 25]]}：
    "获得技能" -> "grants skill"；技能名走词典转英文；等级用国服给的第二个值。
    """
    out = []
    for gs in (gs_list or []):
        name = str(gs.get("name") or "")
        vals = gs.get("values") or []
        if not vals or not isinstance(vals[0], list) or len(vals[0]) < 2:
            continue
        raw0 = str(vals[0][0])
        # 国服有两种写法（同一字段的两种形态）：
        #   "战矛飞掷" + 25          -> 技能名 + 等级（等级在第二个值）
        #   "等级 19 火焰净化" + 25  -> 技能名里带等级（第二个值另有含义）
        m = re.match(r"^等级\s+(\d+)\s+(.+)$", raw0)
        if m:
            level = int(m.group(1))
            cn_skill = m.group(2)
        else:
            cn_skill = raw0
            try:
                level = int(vals[0][1])
            except (TypeError, ValueError):
                level = None
        en_skill = translate_skill(cn_skill) or cn_skill
        # PoB2 取 values[1][1] 拼成 "<name>: <values[1][1]>"，所以第二个值要给
        # 它最终要匹配的文本：
        #   带等级 -> "level N <英文技能名>" 命中 ["grants skill: level (%d+) (.+)"]
        #   不带等级 -> "<英文技能名>"        命中 ["grants skill: %D+"]
        second = ("level %d %s" % (level, en_skill)) if level is not None else en_skill
        out.append({"name": "grants skill", "values": [[en_skill, second]]})
    return out


def _reorder_for_pob2(props):
    """按 PoB2 的**下标**读法重排技能属性（同一份数据，只换排列）。

    PoB2 的 Classes/ImportTab.lua:1224-1239 遍历属性时，遇到 name=="Level" 就去读
    properties[_ + 1] 与 properties[_ + 2]（_ 是下标）：
        [_ + 1] "N Level from Gem"        -> 宝石提供的等级
        [_ + 2] "N Level from Corruption"  -> 腐化提供的等级
    国服把这些信息拆散在多处（中间还夹着「技能石等级（最大）」「由辅助宝石增加 N 等级」），
    顺序对不上 -> PoB2 的 match 落空 -> 宝石/腐化等级丢失。

    重排为：Level, <from Gem>, <from Corruption>, 其余原样保留。
    """
    lv = None
    gem = None
    cor = None
    rest = []
    for pr in (props or []):
        txt = ""
        vals = pr.get("values") or []
        if vals and isinstance(vals[0], list) and vals[0]:
            txt = str(vals[0][0])
        if pr.get("name") == "Level":
            lv = pr
        elif "Level from Gem" in txt:
            gem = pr
        elif "Level from Corruption" in txt:
            cor = pr
        else:
            rest.append(pr)
    out = []
    if lv is not None:
        out.append(lv)
    if gem is not None:
        out.append(gem)
    if cor is not None:
        out.append(cor)
    out.extend(rest)
    return out


# CN markers (no numeric effect), not mods.
#   SocketBound = the socket is bound (GGG has no matching stat).
CN_MARKERS = {"[SocketBound|插槽绑定]"}

def _jewel_radius(jw, mt):
    """珠宝的半径（Radius 属性）。

    ★ 按【原数据】判定，不写死：
      - 国服词条里有「将范围升级为 X」（GGG: "Upgrades Radius to X"）-> "Variable"
        （PoB2 会 defer 到 mod 里读 timeLostJewelRadiusOverride，得到 2/3/4）
      - 没有升级词条 -> GGG 默认 "Small"
    """
    for _m in (jw.get("mod_descriptions") or []):
        _d = _m.get("values", [""])[0] if isinstance(_m.get("values"), list) else _m.get("description", "")
        if not isinstance(_d, str):
            continue
        if "升级为" in _d or "Upgrades Radius" in _d:
            return "Variable"
    return "Small"


def _jw_mods_en(jw, mt, st):
    """珠宝词缀：翻译成英文；翻译不了就跳过并记未翻译（绝不把中文喂给 PoB2）。"""
    out = []
    for _m in (jw.get("mod_descriptions") or []):
        _d = _m.get("values", [""])[0] if isinstance(_m.get("values"), list) else _m.get("description", "")
        if not isinstance(_d, str):
            continue
        _en = mt.translate(_d)
        if not _en or re.search(r"[\u4e00-\u9fff]", _en):
            st["untr"].append("jewel:" + _d[:40])
            continue
        out.append({"description": _en})
    return out


def _conv_prop_values(values):
    """把属性值列表里的文本按 PoB2 形态翻译（保留数字与 flag）。"""
    out = []
    for v in (values or []):
        if isinstance(v, list):
            out.append([prop_value_form(x) if isinstance(x, str) else x for x in v])
        else:
            out.append(prop_value_form(v) if isinstance(v, str) else v)
    return out


def main() -> int:
    base_map = json.loads((DATA / "base_types_cn_en.json").read_text(encoding="utf-8"))
    # ★ 传奇珠宝：CN 显示名 -> PoB2 unique 名（GGG 资产名派生的英文显示名）。
    #   PoB2 用 GetUniqueDBItem() 按【英文名】匹配 Data/Uniques/jewel.lua，
    #   所以必须给英文名；国服给的 mod_descriptions 提供该角色的实际数值。
    JEWEL_UNIQUE_CN_EN = {
        "浮华": "The Adorned", "可控变形": "Controlled Metamorphosis",
        "聚光之石": "Grand Spectrum", "人格分裂": "Split Personality",
        "英雄的悲歌": "Heroic Tragedy", "不朽之恨": "Undying Hate",
        "天神之音": "Voices", "信念的棱镜": "Prism of Belief",
        "血肉玄炉": "Flesh Crucible", "抗衡黑暗": "Against the Darkness",
        "无根之源": "Ritual Jewel", "妄想症": "Delirium Jewel",
        "泉井之心": "Apostates Heart",
        "灵魂光泽": "Special Emerald Jewel", "迷途流银": "Special Emerald Jewel",
        "荣耀 之眼": "Special Emerald Jewel",
    }
    # 国服珠宝 base 中文名 -> PoB2 base 名
    JEWEL_BASE_CN2 = {"宝钻": "Diamond", "红玉": "Ruby", "蓝玉": "Sapphire",
        "翡翠": "Emerald", "失落的翡翠": "Time-Lost Emerald",
        "失落的宝钻": "Time-Lost Diamond", "失落的蓝玉": "Time-Lost Sapphire",
        "失落的红玉": "Time-Lost Ruby", "永恒珠宝": "Timeless Jewel"}
    # ★ 辅助宝石（Support Gem）的中英对照（poe2db /cn/Support_Gems + /us/Support_Gems 按 slug join）。
    #   PoB2 的 ImportTab:1141 用 typeLine..lower() 查 data.gemForBaseName，
    #   而 gemForBaseName 的键是 gem.name（+ " Support"）—— 所以必须给【英文宝石名】且带后缀。
    #   之前给的是中文名 -> 19 个 socket group 全部识别失败 -> 辅助宝石/光环/升华全丢。
    _sup_map = {}
    try:
        _sup_map = json.loads((DATA / "support_gem_cn_en.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    RUNE_PREFIX = (("符文师匠", "Runemastered"), ("符文", "Runeforged"))

    # ★ 镶嵌物（雕纹/灵核/偶像）的 base 名必须转成【英文】——
    #   PoB2 的 Item.lua:2184 用 item.runes[i] 查 data.itemMods.Runes[名字]，
    #   找不到就整条雕纹效果失效（含 bonded 羁绊效果）。
    #   羁绊 mods 不应作为装备自身的普通 mod（那会变成"无条件生效"），
    #   而应由插槽里的偶像/雕纹通过 ModRunes 的 bonded 字段提供。
    _rune_map = {}
    for _p in (HERE / "data" / "rune_cn_en.json", HERE / "data" / "base_cn_en_full.json"):
        try:
            _d = json.loads(_p.read_text(encoding="utf-8"))
        except Exception:
            continue
        for _x in (_d if isinstance(_d, list) else []):
            if isinstance(_x, dict) and _x.get("cn") and _x.get('en'):
                _rune_map[_x["cn"]] = _x["en"]
    RUNE_MAP = _rune_map

    # ★ 羁绊行（"[ShamanOnlyMods|羁绊]：X"）不作为装备自身的普通 mod ——
    #   游戏里它来自插槽里偶像/雕纹的 bonded 效果，由 ModRunes 提供。
    SKIP_BONDED_LINES = True

    # 技能宝石（国服放在装备插槽里，PoB2 不当雕纹处理）
    SKILL_GEM_CN = {"战矛飞掷", "火焰净化", "战矛突刺", "回旋挥斩", "旋龙", "风舞者", "弹幕",
                    "三位一体", "美德壁垒", "元素汇流", "反制", "幽灵舞步", "元素异常状态时施放",
                    "寒冰之捷", "闪电之捷", "能量球调节", "风暴漩涡", "闪电战矛", "旋风投枪",
                    "火焰净化"}
    # 雕纹 / 灵魂核心 / 偶像 的中英对照（poe2db 爬取，PoB2 Data/ModRunes.lua 为准）
    _rune_map = {}
    _rp = DATA / "rune_cn_en.json"
    if _rp.is_file():
        for _r in json.loads(_rp.read_text(encoding="utf-8")):
            _rune_map[_r["cn"]] = _r["en"]
    # ★ unique 名中英映射（poe2db /cn/Unique_item）+ 英文固有词缀与需求（/us/Unique_item）
    _uniq_map = {}
    _uniq_p = DATA / "unique_cn_en.json"
    if _uniq_p.is_file():
        for _u in json.loads(_uniq_p.read_text(encoding="utf-8")):
            _uniq_map[_u["cn"]] = _u
    _uniq_en = {}
    _uniq_e = DATA / "poe2db_unique_en.json"
    if _uniq_e.is_file():
        for _u in json.loads(_uniq_e.read_text(encoding="utf-8")):
            _uniq_en[_u["en"]] = _u
    ent_map = json.loads((DATA / "cn_en_map.json").read_text(encoding="utf-8"))["byLabel"]
    skill_path = DATA / "skills_cn_en.json"
    if skill_path.is_file():
        ent_map = {**ent_map, **json.loads(skill_path.read_text(encoding="utf-8"))}
    mt = ModTranslator()
    st = {"items": 0, "base_ok": 0, "base_total": 0, "mods_ok": 0, "mods_total": 0, "untr": []}

    def en_entity(cn: str) -> str:
        m = ent_map.get(cn)
        if m is None:
            return cn
        if isinstance(m, str):
            return m
        return m.get("en") or cn

    def conv_item(e: dict, is_socketed: bool = False) -> dict:
        st["base_total"] += 1
        cn_base = e.get("baseType") or ""
        # ★ 域判定（公式化）：
        #   装备本体 -> base；插槽里的雕纹/灵核/魔偶 -> rune；插槽里的技能宝石 -> gem_skill
        _dom = "rune" if is_socketed else "base"
        _fb = _rune_map.get(cn_base) if is_socketed else base_map.get(cn_base)
        # ★ 域链（确定性）：依次尝试各域，全部失败才记 UNRESOLVED
        #   插槽域末尾补 "base"：插槽里的【宝石】（红玉/蓝玉/翡翠/宝钻）不是雕纹，
        #   PoB2 的 Classes/ImportTab.lua:1674 有专门分支把它们当【物品】导入宝石插槽位：
        #     if isValueInTable({ "Diamond", "Emerald", "Ruby", "Sapphire" }, socketedItem.baseType) then
        #       self:ImportItem(socketedItem, slotName .. " Jewel Socket "..jewelSocketIndex)
        _domains = (("rune", "gem_support", "gem_skill", "base") if is_socketed
                    else ("base", "rune"))
        en_base = None
        for _d in _domains:
            en_base = RESOLVE(_d, cn_base, (_fb if _d == _dom else None))
            if en_base:
                break
        # ★ 插槽宝石：域链兜底（红玉 -> Ruby 等，权威对照见 base_types_cn_en.json）
        if not en_base and is_socketed and cn_base in JEWEL_BASE_CN2:
            en_base = JEWEL_BASE_CN2[cn_base]
        if not en_base and not is_socketed:
            en_base = RESOLVE("gem_support", cn_base, None)
        if not en_base and asset_from_icon is not None:
            # ★ 兜底：icon 末段 = GGG 资产名（语言无关）-> PoB2 英文名
            global _AB_IDX
            if _AB_IDX is None:
                try:
                    from asset_bridge import build_index, ggg_sets
                    _AB_IDX = build_index(ggg_sets())
                except Exception:
                    _AB_IDX = {}
            _a = asset_from_icon(e.get("icon"))
            if _a and _AB_IDX:
                _r = asset_resolve(_a, _AB_IDX)
                if _r:
                    en_base = _r[1]
        if not en_base:
            en_base = UNRESOLVED_ADD("+".join(_domains), cn_base)
        if not en_base:
            # ★ 国服的符文版本：中文 "符文X" / "符文师匠X"
            #   对应 PoB2 的 "Runeforged X" / "Runemastered X"
            #   （见 Classes/Item.lua:823 的 baseName:match("^Runeforged (.+)")）
            for cn_pfx, en_pfx in RUNE_PREFIX:
                if cn_base.startswith(cn_pfx):
                    _rest = cn_base[len(cn_pfx):]
                    _en_rest = base_map.get(_rest)
                    if _en_rest:
                        en_base = en_pfx + " " + _en_rest
                        break
        if en_base:
            st["base_ok"] += 1
        else:
            st["untr"].append("base:" + cn_base)
        out = {
            "inventoryId": e.get("inventoryId", ""),
            "frameType": e.get("frameType", 0),
            # ★ 装备名必须是【英文】，且与 GGG 原版同形：
            #   - Unique：英文 unique 名（PoB2 据此匹配 uniqueDB 取固有词缀）；
            #   - 其它（Rare/Normal/Currency）：**name 留空** —— 这正是 GGG API 原版的形态
            #     （rare 的 name 字段为空字符串）；ImportTab.lua:1369-1384 会走 else 分支
            #     `item.name = itemData.typeLine` -> .build 里只显示一行英文基底。
            #   保留中文会让 .build 里出现「?????? ??????」，与 GGG 原版不一致。
            # ★ 装备名必须是【英文】，且与 GGG 原版**同形**：
            #   - Unique：英文 unique 名（PoB2 据此匹配 uniqueDB 取固有词缀）；
            #   - 其它（Rare/Normal/Currency）：**英文基底名**当 title。
            #     GGG 原版的 rare 是有 title 的（服务器生成的随机英文名），PoB2 的
            #     物品文本也是 title + base 两行（Item.lua:1863-1869）。
            #     国服只给中文随机名（「恶行 护手」），我们拿不到英文随机名，
            #     故用英文基底名代替 —— **title 不参与任何计算**。
            #   ★ 不能留空：留空会走 ImportTab.lua:1383 的 else 分支，那里用
            #     item.name:find(baseName, 1, true) 做**子串匹配**找基底，
            #     "Ornate Ringmail" 会错配成 "Ring"（type 错 -> 装不上槽位 -> 装备丢失）。
            #     实测：name 留空时 16 件装备只剩 8 件、生命 1944->1833、护盾 3639->689。
            "name": (en_entity(e.get("name") or "") if e.get("frameType") == 3
                     else (en_base or e.get("name") or "")),
            "typeLine": en_base or cn_base,
            # ★ 插槽雕纹的 baseType：国服导入走的是【重建路径】（Item.lua:1390 canRebuildRunes）。
            #   ImportSocketedItems 把 socketedItem.baseType 填进 item.runes，
            #   只要这些 baseType 都是 ModRunes.lua 里的合法雕纹名，canRebuildRunes=true，
            #   UpdateRunes 就会从 Data/ModRunes.lua 重建雕纹行（基础 +90），
            #   再由 ScaleAddMod（Item.lua:2831）按武器上的「镶嵌雕纹效果提高 200%」
            #   乘算成 +270/枚 -> 3 枚 = +810。这正是原版游戏的算法。
            #   所以 socketedItem 的 baseType 必须是【英文雕纹名】（与原版 ID 一致）。
            "baseType": en_base or cn_base,
            "ilvl": e.get("ilvl", 0), "id": e.get("id", ""),
            "x": e.get("x", 0), "y": e.get("y", 0),
            "corrupted": bool(e.get("corrupted")),
            "desecrated": bool(e.get("desecrated")),
            "fractured": bool(e.get("fractured")),
            # ★ sanctified（圣化）：PoB2 ImportTab:1465 "item.sanctified = itemData.sanctified"
            #   -> Item.lua:683 识别 "Sanctified" 行 -> 词缀强度按圣化档位缩放（0.78x~1.22x）。
            #   国服 API 是给这个布尔的（我们此前没传 -> 该装备的词缀强度算错）。
            "sanctified": bool(e.get("sanctified")),
            # ★ grantedSkills（获得技能）：PoB2 侧 ImportTab:1552-1562 + ModParser:3599-3600
            #   需要形态 {"name":"grants skill","values":[["level 25 Eviscerate", 25]]}；
            #   国服给的是 {"name":"获得技能","values":[["战矛飞掷",25]]} -> 这里换形态。
            "grantedSkills": conv_granted_skills(e.get("grantedSkills"), lambda cn: RESOLVE("gem_skill", cn, None) or en_entity(cn)),
            "properties": [{"name": en_prop(p.get("name", "")), "values": _conv_prop_values(p.get("values", [])), "displayMode": p.get("displayMode", 0), "type": p.get("type", 0)} for p in (e.get("properties") or [])],
        # ★ cnArmour：腾讯给的【最终】物品防御值（含词缀与品质加成）。
        #   PoB2 的 Item.lua:BuildModList 会重算 armourData，且 calcLocal 取不到
        #   flat 词缀（"+76 to Evasion"），导致算出的值偏小。
        #   用 ArmourData LIST mod 覆盖即可（Item.lua:2604 的官方机制）。
        "cnArmour": cn_armour(e),
        # ★ unique 物品：PoB2 靠【英文名】匹配 main.uniqueDB.list 取固有词缀；
        #   国服本地化名匹配不上 -> 固有词缀全丢。',
        #   这里用 poe2db 的对照表还原英文名与英文固有词缀。',
        #   （PoB2 的 ImportItem 对 unique 只取 requirements.level，词缀完全靠角色数据提供。）',
        **_unique_enrich(e, _uniq_map, _uniq_en),
            "requirements": [{"name": en_prop(p.get("name", "")), "values": p.get("values", []), "displayMode": p.get("displayMode", 0), "type": p.get("type", 0)} for p in (e.get("requirements") or [])],
            # ★ sockets：PoB2 的 ImportTab.lua:1470-1482 用 itemData.sockets 设 item.itemSocketCount。
            #   国服给的 sockets 形如 [{"group":0,"type":"rune"},...]，type 非 "jewel" 即计入
            #   itemSocketCount。之前转换器从不写 sockets -> itemSocketCount=0 ->
            #   GAME 模式雕纹组合匹配（Item.lua:1464 findRuneCombination maxRunes=0）直接返回，
            #   聚合值 +810 永远匹配不到符文组合 -> 符文魔力（含 200% 加成）全部丢失。
            #   原样透传国服 sockets 即可（与原版字段结构一致）。
            #   但 socketedItems 里的【技能宝石】（如 Summon Squire）不能进 item.runes：
            #     ImportSocketedItems 会把非珠宝的 socketedItem 一律 t_insert 进 item.runes，
            #     而技能宝石不在 ModRunes -> canRebuildRunes=false -> UpdateRunes 不重建 ->
            #     符文词缀丢失。所以技能宝石要从 socketedItems 里剔除（它由技能组另行提供）。
            "sockets": e.get("sockets") or [],
            "explicitMods": [], "implicitMods": [], "socketedItems": [], "runeMods": [],
        }
        # ★ socket（插槽序号，0 基）：PoB2 的 ImportSocketedItems:1675 用它算宝石插槽位号
        #   —— `local jewelSocketIndex = socketedItem.socket + 1`。
        #   国服 API 的插槽物带这个字段（雕纹与宝石都有），漏传 -> PoB2 读到 nil ->
        #   算术报错（ImportTab.lua:1675 attempt to perform arithmetic on field 'socket'），
        #   **整个角色算不出来**。原样透传，不推算。
        if e.get("socket") is not None:
            out["socket"] = e.get("socket")
        for m in (e.get("explicitMods") or []):
            d = m.get("description", "")
            st["mods_total"] += 1
            en = mt.translate(d)
            if en:
                st["mods_ok"] += 1
                # ★ 一条原文可能对应多个 stat（翻译器用 " ||| " 分隔，如
                #   「闪避与能量护盾提高 78%」-> 闪避 +78% 与 护盾 +78%）。
                #   必须**拆成独立的 description**：PoB2 的 ImportTab 按行解析词缀，
                #   收到带 " ||| " 的整条会 parseMod 失败 -> extra -> 整行被丢弃
                #   （Item.lua:2761/2785 的 "if not modLine.extra then"）。
                #   ★ 之前只有 implicitMods 那条路径拆了，explicitMods 没拆 ->
                #     Boots 的「闪避与能量护盾提高 78%」整条失效（实测去掉它闪避不变）。
                for _part in str(en).split(" ||| "):
                    out["explicitMods"].append({"description": _part, "flags": m.get("flags", {})})
            else:
                if mt.is_unsupported(d):
                    st.setdefault("unsup", []).append("mod:" + str(d)[:40])
                else:
                    st["untr"].append("mod:" + d)
        for m in (e.get("implicitMods") or []):
            en = mt.translate(m.get("description", ""))
            if en:
                for _part in str(en).split(" ||| "):
                    out["implicitMods"].append({"description": _part})
            else:
                _im = str(m.get("description", ""))
                if mt.is_unsupported(_im):
                    st.setdefault("unsup", []).append("imod:" + _im[:40])
                else:
                    st["untr"].append("imod:" + _im[:40])
        # ★ enchantMods（谵妄涂油）：PoB2 **有独立字段** ImportTab:1511
        #   "if itemData.enchantMods then ... item.enchantModLines"，
        #   而 Item.lua:292 会把 enchantModLines 合并进总 mod 列表。
        #   此前我们把它并入 explicitMods（注释误以为 PoB2 不读 enchantMods）——
        #   那样丢掉的是 enchant=true 标记（词缀等级/强度的缩放走不同路径）。
        #   现在按 PoB2 的形态独立传。
        for _m in (e.get("enchantMods") or []):
            _d = _m.get("description") if isinstance(_m, dict) else _m
            if not isinstance(_d, str): continue
            _en2 = mt.translate(_d)
            if _en2:
                for _p2 in str(_en2).split(" ||| "):
                    out.setdefault("enchantMods", []).append(_p2)
        # ★ utilityMods（功能说明，如"物品稀有度提高 15%"）：PoB2 没有对应字段，
        #   仍并入 explicitMods 让它生效。
        for _m in (e.get("utilityMods") or []):
            _d = _m.get("description") if isinstance(_m, dict) else _m
            if not isinstance(_d, str): continue
            _en2 = mt.translate(_d)
            if _en2:
                for _p2 in str(_en2).split(" ||| "):
                    out["explicitMods"].append({"description": _p2})
        # ★ 偶像(Idol)的 bonded 效果在游戏里【无条件生效】——只要偶像插在装备上，
        #   且装备带 "Idols socketed in this item gain the benefits of their Bonded
        #   modifiers"（Fox Idol 的主效果）。
        #   PoB2 的规则（Item.lua:2233）：
        #     bondedState = canUseBonded and "all"
        #                 or self.socketedIdolsUseBondedModifiers and "idol" or nil
        #   即【只有 augmentType=="Idol" 的 bonded 会在这种情况下生效】；
        #   而雕纹（Legacy/Rune/SoulCore）的 bonded 需要额外条件。
        #   但 PoB2 的 Data/ModRunes.lua 里没有对应 idol 的 bonded 条目时，
        #   保留 "Bonded: " 前缀会导致该效果【完全不生效】。
        #   ⇒ 判定：该装备的插槽里若有【偶像】，其羁绊行按普通 mod 输出（无条件生效）。
        _has_idol = False
        for _s in (e.get("socketedItems") or []):
            _sn = _s.get("baseType") or _s.get("typeLine") or ""
            _sn_en = RUNE_MAP.get(_sn, _sn)
            if _sn_en.endswith("Idol") or _sn_en.startswith("Idol of"):
                _has_idol = True
                break
        # ★ 雕纹行：若插槽里已有【英文 base 名】的 socketedItems，
        #   则不提供 runeMods —— PoB2 会自己从 Data/ModRunes.lua 重建雕纹行
        #   及其 bonded 效果（Item.lua:1619 "socketed augments, rebuild every line"）。
        #   这样才能拿到 ModRunes 里权威的 bonded 效果（如 Hawk Idol 的
        #   "+12% to Cold Resistance"）。
        _socketed_en = []
        for _s in (e.get("socketedItems") or []):
            _sb = _s.get("baseType") or ""
            if _sb in RUNE_MAP:
                _socketed_en.append(RUNE_MAP[_sb])
        SKIP_RUNE_MODS = bool(_socketed_en)
        for r in (e.get("runeMods") or []):
            # CN marker (no numeric effect), not a mod: e.g. "[SocketBound|插槽绑定]"
            #   means the socket is bound. GGG has no "Socket Bound" stat
            #   (0 hits in stat_descriptions.lua / ModCache.lua) -> skip it.
            if str(r) in CN_MARKERS:
                continue
            en = mt.translate(r) if isinstance(r, str) else None
            if not en and isinstance(r, str):
                if mt.is_unsupported(r):
                    st.setdefault("unsup", []).append("runemod:" + str(r)[:40])
                else:
                    st["untr"].append("runemod:" + str(r)[:40])
            if en:
                for _part in str(en).split(" ||| "):
                    if _has_idol and _part.startswith("Bonded: "):
                        # 偶像的 bonded 效果无条件生效 -> 去掉 Bonded: 前缀
                        _part = _part[len("Bonded: "):]
                    out["runeMods"].append(_part)
        for s in (e.get("socketedItems") or []):
            # ★ 技能宝石（frameType 4，如「群星召唤」）不是雕纹：
            #   它会被 ImportSocketedItems 塞进 item.runes，而宝石名不在 ModRunes.lua
            #   -> canRebuildRunes=false -> UpdateRunes 不重建 -> 雕纹词缀全丢。
            #   宝石的技能由【技能组】另行提供，故从 socketedItems 剔除，只保留雕纹。
            if s.get("frameType") == 4:
                continue
            out["socketedItems"].append(conv_item(s, True))
        st["items"] += 1
        return out

    # 样本可能是**抓取失败**的响应（腾讯 API 报错）：{"result": {"error_code": ..., "error_message": ...},
    # "equipments": {}}。这时要给出可读原因，而不是 TypeError: 'NoneType' object is not iterable。
    _eq_raw = json.loads((SAMPLES / "GetEquipments.json").read_text(encoding="utf-8"))
    eqs = _eq_raw.get("equipments")
    if not isinstance(eqs, list):
        _err = (_eq_raw.get("result") or {}).get("error_message") or "equipments 不是数组"
        _code = (_eq_raw.get("result") or {}).get("error_code")
        raise SystemExit(
            "样本 GetEquipments.json 无可用装备列表（很可能是抓取失败：%s / code=%s）。"
            "请用有效的 share_code 重新抓取后再转换（pipeline_formal.py <share_code>）。"
            % (_err, _code))
    equipment = [conv_item(e) for e in eqs]
    # ★ 装备原始数据里带**中文联赛名**（国服 API 的 league 是数字 id，league_id 不是市场用的 id）
    _league_name = ""
    for _e in eqs:
        if isinstance(_e, dict) and _e.get("league"):
            _league_name = str(_e.get("league"))
            break

    jewels = []
    jd = json.loads((SAMPLES / "GetJewels.json").read_text(encoding="utf-8"))["jewel_data"]
    jl = json.loads(jd) if isinstance(jd, str) else (jd or [])
    for j in jl:
        jw = j.get("jewel") or {}
        if not jw:
            continue
        # ★ PoB2 的珠宝导入要求：inventoryId == "PassiveJewels" + x(插槽索引, 0-based)
        #   Classes/ImportTab.lua:1348-1350
        #     slotName = "Jewel "..self.build.latestTree.jewelSlots[itemData.x + 1]
        #   之前用 socket_id 当 inventoryId 且没有 x => 珠宝被直接丢弃（slotName 为 nil）。
        #   ★ 实测：国服 socket_id 的数字本身就是 0-based 索引（与 GGG API 的 x 同义）：
        #     socket 11→jewelSlots[12]=7960, 13→[14]=55190, 14→[15]=61419,
        #     18→[19]=26196, 20→[21]=21984 —— 全部是 0_5 树中真实存在的珠宝节点；
        #     若用 N-1 则 socket 11/20 指向 34483/33631（任何版本树里都不存在的节点，
        #     而国服该两插槽明明有珠宝 => N-1 映射错误，会丢 2 颗珠宝）。
        _sid = str(j.get("socket_id") or "")
        _m = re.search(r"(\d+)$", _sid)
        _xidx = int(_m.group(1)) if _m else 0
        jewels.append({
            "inventoryId": "PassiveJewels", "x": _xidx,
            "frameType": 3 if jw.get("rarity") == 3 else 2,
            # ★ 只有【传奇】珠宝(rarity 3)才有固定的英文名；稀有珠宝(rarity 2)的
            #   名字是随机生成的（如「苍空 破碎之地」「荣耀 之眼」），没有英文对应，
            #   只能用 base 名 + 其词缀来表达。
            "name": (RESOLVE("jewel_unique", jw.get("display_name") or "", JEWEL_UNIQUE_CN_EN.get(jw.get("display_name") or "")) if (jw.get("rarity") or 0) == 3
                     else JEWEL_BASE_CN2.get(jw.get("name") or "", jw.get("name") or "")),
            "typeLine": RESOLVE("base", jw.get("name") or "", JEWEL_BASE_CN2.get(jw.get("name") or ""), en_entity(jw.get("name") or "")),
            "ilvl": jw.get("level", 0), "id": jw.get("id", ""), "y": 0,
            # ★ 珠宝必须带 Radius 属性：ImportTab:1437-1438 由 properties 设 jewelRadiusLabel
            #   -> BuildModList 生成 "Radius: Small" 行 -> jewelRadiusIndex=1。
            #   缺了它 => jewelRadiusIndex=nil => PassiveSpec:1389 pairs(nil) 崩溃
            #   （fromNothingKeystone 珠宝，如 socket13 的 元素之相 半径珠宝）。
            #   国服样本不含半径字段；引擎自身数据(Rares.lua/Generated.lua)全部用 Small。
            # ★ 珠宝的半径（Radius）：**必须按原数据给，不能写死**。
            #   PoB2 的 Classes/Item.lua:830-841 按 Radius 属性的值定 jewelRadiusIndex：
            #     Small=1 / Medium=2 / Large=3 / Very Large=4（Modules/Data.lua:668-684），
            #     而 **"Variable" 会让它 defer，改从 mod 里读** timeLostJewelRadiusOverride
            #     （Item.lua:1823-1825）；GGG 的 "Upgrades Radius to X" 正是设成 2/3/4
            #     （Data/ModCache.lua:9719-9721）。
            #   => 国服词条里有「将范围升级为 X」的，喂 "Variable"，PoB2 自己从 mod 读出正确半径；
            #      没有升级词条的，才是 GGG 默认的 "Small"。
            #   ★ 写死 Small 会让 Time-Lost Emerald（极大型）只覆盖 1 环而不是 4 环
            #     -> 「范围内的核心天赋」少算（属性/技能等级都少）。
            "properties": [{"name": "Radius", "values": [[_jewel_radius(jw, mt)]]}], "requirements": [],
            # ★ 翻译失败**不塞中文**（PoB2 零中文支持）：记入未翻译并跳过。
            #   注：PoB2 真正读的珠宝数据是 char_data.jewels（那边是英文的）；
            #   passives.jewel_data 只有 subgraph 会被 PoB2 读，所以这里漏译不会影响数值。
            "explicitMods": _jw_mods_en(jw, mt, st),
            "implicitMods": [], "socketedItems": [], "runeMods": [],
        })

    tt = json.loads((SAMPLES / "GetTalentTree.json").read_text(encoding="utf-8"))["talent_tree"]
    # ★ skill_overrides：国服用中文 name（"力量"/"敏捷"/"智慧"），
    #   而 PoB2 的 ImportPassiveTreeAndJewels 读的是 nodeInfo.name == "Strength"/"Dexterity"/"Intelligence"。
    #   不翻译 -> 属性节点不会被 SwitchAttributeNode -> 力量/敏捷/智慧全是基础值。
    ATTR_CN_TO_EN = {"力量": "Strength", "敏捷": "Dexterity", "智慧": "Intelligence",
                    "Strength": "Strength", "Dexterity": "Dexterity", "Intelligence": "Intelligence"}
    skill_overrides = {}
    for node_id, info in (tt.get("skill_overrides") or {}).items():
        if not isinstance(info, dict):
            continue
        name = str(info.get("name") or "").strip()
        en_name = ATTR_CN_TO_EN.get(name)
        if not en_name:
            # 非属性节点：保留原文（PoB2 会忽略未知 name）
            skill_overrides[str(node_id)] = dict(info)
            continue
        out_info = dict(info)
        out_info["name"] = en_name
        # stats 也要英文化：["+5 [Strength|力量]"] -> ["+5 to Strength"]
        stats = []
        for _raw in (info.get("stats") or []):
            line_str = str(_raw)
            # "[+5 [Strength|力量]]" -> "+5 to Strength"
            m = re.match(r"^\+(\d+)\s*\[(\w+)\|[^\]]*\]$", line_str)
            if m:
                line_str = f"+{m.group(1)} to {m.group(2)}"
            else:
                line_str = re.sub(r"\[(\w+)\|[^\]]*\]", r"\1", line_str)
            stats.append(line_str)
        out_info["stats"] = stats
        skill_overrides[str(node_id)] = out_info
    # ★ quest_stats：国服给中文具体值，PoB2 的 ImportQuestRewardConfig 需要
    #   与 Data/QuestRewards.lua 完全一致的措辞（"+"前缀、大小写）。
    #   映射表由 build_quest_map.py 生成（13/14 命中）。
    #   注：国服给的是"汇总值"（如 +100 精魂 = 3 个任务之和），PoB2 按单条匹配，
    #   因此精魂等聚合项仍会有偏差（见 PoE2-AUDIT）。
    quest_map = {}
    _qmap_path = DATA / "quest_stats_cn_en.json"
    if _qmap_path.is_file():
        for _o in json.loads(_qmap_path.read_text(encoding="utf-8")):
            if _o.get("en"):
                quest_map[str(_o["cn"])] = _o["en"]
    # ★ 国服 quest 奖励给【汇总值】，PoB2 的 QuestRewards 是【逐任务】。
    #   例："+100 精魂" = King In The Mists(+30) + Ignagduk(+30) + Lythara(+40)
    #       "+15% 火焰抗性" = Blackjaw(+10) + Ngamahu's Test(+5)
    #   若直接按汇总值输出，PoB2 的 matchQuest 匹配不到 statKey -> 这些任务的奖励全丢。
    #   这里按 PoB2 的实际措辞拆成逐任务条目（纯转换层，PoB2 逻辑不变）。
    # ★ PoB2 的 ModParser 把 "evasion and energy shield" 映射成【单一 stat】
    #   "EvasionAndEnergyShield"，而 CalcDefence 的 resourceList 只消费
    #   { "Evasion", "ArmourAndEvasion", "Defences" } / { "EnergyShield", "Defences" }
    #   —— 根本不消费它 => 这条词缀【整条失效】且无任何提示。
    #   "armour and energy shield" -> "ArmourAndEnergyShield" 同理。
    #   这里在转换层拆成【两条独立词缀】，让 PoB2 分别消费。
    COMPOSITE_SPLIT = {
        "#% increased Evasion and Energy Shield": [
            "#% increased Evasion Rating",
            "#% increased Energy Shield",
        ],
        "#% increased Armour and Energy Shield": [
            "#% increased Armour",
            "#% increased Energy Shield",
        ],
        "#% increased Armour and Evasion": [
            "#% increased Armour",
            "#% increased Evasion Rating",
        ],
    }
    QUEST_SPLIT = {
        "+100 [Spirit|精魂]": ["+30 to Spirit", "+30 to Spirit", "+40 to Spirit"],
        "+100 to Spirit": ["+30 to Spirit", "+30 to Spirit", "+40 to Spirit"],
        "[Resistances|火焰抗性] +15%": ["+10% to Fire Resistance", "+5% to Fire Resistance"],
        "[Resistances|冰霜抗性] +15%": ["+10% to Cold Resistance", "+5% to Cold Resistance"],
        "[Resistances|闪电抗性] +15%": ["+10% to Lightning Resistance", "+5% to Lightning Resistance"],
        "+15% to Fire Resistance": ["+10% to Fire Resistance", "+5% to Fire Resistance"],
        "+15% to Cold Resistance": ["+10% to Cold Resistance", "+5% to Cold Resistance"],
        "+15% to Lightning Resistance": ["+10% to Lightning Resistance", "+5% to Lightning Resistance"],
    }
    # ★ PoB2 的任务表里有一整类「武器组天赋点」奖励（+2 Weapon Set Passive Skill Points，
    #   13 个任务共 +26 点），国服 quest_stats 不提供这一项 -> 我们少喂。
    #   补上：PoB2 的 ImportQuestRewardConfig 按「总量够不够」匹配任务，给多少点由
    #   PoB2 的任务表决定，我们只需提供足够的总量（+2 x 13）。
    #   注意：天赋**分配**由 hashes 决定（我们喂的是节点 id 列表），这些点只影响
    #   PoB2 的可用点数校验，不改变已分配节点的计算结果 —— 补上是为了口径完整。
    WEAPON_SET_POINTS_TASKS = 13
    _re_cjk = re.compile(r"[\u4e00-\u9fff]")
    quest_stats = []
    for _q in (tt.get("quest_stats") or []):
        _qs = str(_q)
        if _qs in QUEST_SPLIT:
            quest_stats.extend(QUEST_SPLIT[_qs])
            continue
        _qs = str(_q)
        _en = quest_map.get(_qs)
        if not _en:
            # ★ 词典里的数值型键用 "#" 通配（国服是**逐任务**的实际数值，
            #   不同角色不同：「58 个[BrokenFace|毁面首领]」vs「57 个…」）。
            #   这里把原文数字归一后再查，并把查到的英文里的 "#" 用**原文的实际数字**回填。
            _norm_qs = re.sub(r"[0-9]+", "#", _qs)
            _tpl = quest_map.get(_norm_qs)
            if _tpl:
                _nums = re.findall(r"[0-9]+", _qs)
                _tnums = re.findall(r"[0-9]+", _tpl)
                _en = _tpl
                for _i, _n in enumerate(_tnums):
                    if _i < len(_nums):
                        _en = _en.replace(_n, _nums[_i], 1)
        if not _en:
            _en = mt.translate(_qs)
        # ★ 未翻译的 quest 条目**不能原样输出**（PoB2 零中文支持，读到中文等于没喂，
        #   而且会掩盖"这条没翻译"的事实）。这里跳过并计入未翻译清单，由闸门报出来。
        if not _en or _re_cjk.search(str(_en)):
            st["untr"].append("quest:" + _qs)
            continue
        quest_stats.append(_en)
    # 补武器组天赋点（PoB2 任务表需要；国服不提供）
    for _i in range(WEAPON_SET_POINTS_TASKS):
        quest_stats.append("+2 Weapon Set Passive Skill Points")
    # jewel_data: PoB2 only reads value.subgraph (ImportTab:930 -> PassiveSpec:2134-2145);
    #   the real jewel mods come from char_data.jewels (that one is English).
    #   We still translate slot_name / jewel.name / jewel.display_name (clean output + no leaks),
    #   and keep subgraph and the rest as-is (PoB2 wants its raw node data there).
    _jl_en = []
    for _j in jl:
        _j2 = dict(_j)
        _jw2 = dict(_j2.get("jewel") or {})
        _dn = _jw2.get("display_name") or ""
        _nm = _jw2.get("name") or ""
        if _dn:
            _jw2["display_name"] = (RESOLVE("jewel_unique", _dn, JEWEL_UNIQUE_CN_EN.get(_dn))
                                     or JEWEL_UNIQUE_CN_EN.get(_dn) or _dn)
        if _nm:
            _jw2["name"] = RESOLVE("base", _nm, JEWEL_BASE_CN2.get(_nm), en_entity(_nm)) or _nm
        _j2["jewel"] = _jw2
        _sn = str(_j2.get("socket_name") or "")
        _m2 = re.search(r"(\d+)$", _sn)
        if _m2:
            _j2["socket_name"] = "Jewel Socket %s" % _m2.group(1)
        _jl_en.append(_j2)
    # jewel_data 的词缀用 char_data.jewels 里**已翻译好的**同一批覆盖
    # （两份是同一份数据的两种形态：socket 4/5/12/15/16/17/20 <-> x 同值，词缀条数一致）。
    # 这样不用再翻译一遍，也不会把中文喂进产物。
    _jew_by_x = {}
    for _jj in jewels:
        _jew_by_x[str(_jj.get("x"))] = _jj
    for _j3 in _jl_en:
        _m3 = re.search(r"(\d+)$", str(_j3.get("socket_id") or ""))
        if not _m3:
            continue
        _src = _jew_by_x.get(_m3.group(1))
        if not _src:
            continue
        _en_mods = [str(_m.get("description")) for _m in (_src.get("explicitMods") or [])]
        if _en_mods:
            _jw3 = dict(_j3.get("jewel") or {})
            _jw3["mod_descriptions"] = [[_e, 0] for _e in _en_mods]
            _j3["jewel"] = _jw3
    passives = {"hashes": tt.get("hashes", []),
                "hashes_ex": tt.get("hashes_ex", []),
                "specialisations": tt.get("specialisations") or {}, "alternate_ascendancy": 0, "mastery_effects": {},
                "skill_overrides": skill_overrides, "jewel_data": _jl_en, "quest_stats": quest_stats}

    skj = json.loads((SAMPLES / "GetSkills.json").read_text(encoding="utf-8"))["skills"]
    skills = []
    for s in skj:
        props = [{"name": en_prop(p.get("name", "")), "values": _conv_prop_values(p.get("values", []))} for p in (s.get("properties") or [])]
        entry = {"typeLine": en_entity(s.get("baseType") or ""), "support": False, "properties": props, "socketedItems": []}
        for si in (s.get("socketedItems") or []):
            sp = [{"name": en_prop(p.get("name", "")), "values": _conv_prop_values(p.get("values", []))} for p in (si.get("properties") or [])]
            _sib = si.get("baseType") or ""
            # ★ 辅助宝石：英文名 + " Support"（PoB2 的 gemForBaseName 键格式）
            # ★ PoB2 的 ImportTab:1141 会自己加 " Support" 后缀：
            #     local typeLine = sanitiseText(skillData.typeLine) .. (skillData.support and " Support" or "")
            #   所以这里必须给【裸英文名】（不带后缀），否则会变成
            #   "Elemental Armament II Support Support" -> 查不到 -> 辅助宝石全部丢失
            #   -> 主技能只剩裸伤害（实测 DPS 只剩 1/11）。
            _sie = RESOLVE("gem_support", _sib, _sup_map.get(_sib), en_entity(_sib))
            if _sie.endswith(" Support"):
                _sie = _sie[:-len(" Support")]
            # support 用【国服原始字段】（si.support），不是无条件 True：
            #   1.0 的机制允许把**主动技能**插进另一个技能的插槽（国服样本里「裂地斩」就是，
            #   它的 support 是 false），PoB2 的 ImportTab:1140 按 typeLine + " Support" 查，
            #   标错会让 PoB2 查不到这个宝石（#2769 会报 unrecognised）。
            _si_sup = bool(si.get("support"))
            entry["socketedItems"].append({"typeLine": _sie, "support": _si_sup, "properties": sp, "socketedItems": []})
        skills.append(entry)

    role = json.loads((SAMPLES / "GetRoleInfo.json").read_text(encoding="utf-8"))["role"]
    # ★ class 必须传【升华名】：PoB2 的 ImportFromNodeList 用 ascendNameMap[className] 同时解析
    #   classId 和 ascendClassId；传基础职业名会让 ascendClassId=0，升华专属天赋节点全被跳过。
    #   国服的 role.class_name 本来就是英文升华名（例 "Knight"），直接用。
    raw_class = role.get("class_name", "")
    asc_map = json.loads((DATA / "ascendancy_to_class.json").read_text(encoding="utf-8"))["ascendancyToClass"]
    base_class = asc_map.get(raw_class, raw_class)
    print(f"  职业: 升华={raw_class} (基础={base_class})")
    # ★ 主技能提示：腾讯 GetRoleKeyData 的 skills 给出每个技能的【英文 ID】和 DPS
    #   （player_melee_spear_no_offhand / player_ranged_spear / whirling_slash / whirlwind_lance），
    #   可与国服技能组的 baseType 对上，再映射到 PoB2 的技能名，精确定位主技能组。
    TENCENT_SKILL_BASE = {
        "player_melee_spear_no_offhand": "战矛突刺",
        "player_ranged_spear": "战矛飞掷",
        "whirling_slash": "回旋挥斩",
        "whirlwind_lance": "旋龙",
    }
    main_skills = []
    _kd_p = SAMPLES / "GetRoleKeyData.json"
    if _kd_p.is_file():
        try:
            _kd = json.loads(_kd_p.read_text(encoding="utf-8")).get("data") or {}
            for _s in (_kd.get("skills") or []):
                _id = str(_s.get("name") or "")
                _dps = int(_s.get("total_dps") or 0)
                _base = TENCENT_SKILL_BASE.get(_id)
                if _base:
                    main_skills.append({"id": _id, "dps": _dps,
                                        "baseCn": _base, "baseEn": en_entity(_base)})
        except Exception:
            pass
    # 天赋树版本：按 hash 反查（角色数据来自哪个版本，那个版本的树就装得下）
    _tv = ""
    try:
        from engine_data import detect_tree_version
        _tv, _hit, _tot = detect_tree_version(passives.get("hashes") or [])
        if _tv:
            print("  天赋树版本: " + str(_tv) + "（hash 落位 " + str(_hit) + "/" + str(_tot) + "）")
        else:
            print("  天赋树版本: 未识别（hash 落位 " + str(_hit) + "/" + str(_tot) + "）")
    except Exception as e:
        print("  天赋树版本: 识别失败（" + str(e)[:60] + "）")
    chardata = {
        "treeVersion": _tv,
        "character": {"name": en_entity(role.get("name") or ""), "class": raw_class, "baseClass": base_class, "level": role.get("level", 1), "league": role.get("league_id", ""), "leagueName": _league_name, "accountName": role.get("account_name", "")},
        "class": role.get("class_name", ""), "level": role.get("level", 1),
        "equipment": equipment, "jewels": jewels, "passives": passives, "skills": skills,
        "mainSkills": main_skills,
    }
    # ★ --out 允许是完整路径（相对路径按**当前工作目录**解析，不是按 DATA）——
    #   否则 "data/roles/<角色>/char_data.json" 会被拼成 data/data/roles/... 。
    _outp = Path(OUT_NAME)
    if not _outp.is_absolute():
        _outp = (Path.cwd() / _outp)
    out = _outp
    out.write_text(json.dumps(chardata, ensure_ascii=False, indent=1), encoding="utf-8")

    # ★ 对齐验收报告：转换层必须 100% 对齐到 GGG 原版 ID/名称，
    #   任何未对齐项都要显式列出（不做猜测、不做数值补偿）。
    uniq_untranslated = sorted(set(st["untr"]))
    report = {
        "character": role.get("name"),
        "level": role.get("level"),
        "class": raw_class,
        "items": st["items"],
        "baseMapped": st["base_ok"],
        "baseTotal": st["base_total"],
        "modTotal": st.get("mods_total", 0),
        "modTranslated": st.get("mods_ok", 0),
        "slotBaseAligned": st.get("base_ok", 0),
        "slotBaseTotal": st.get("base_total", 0),
        "socketBaseAligned": st.get("sock_ok", 0),
        "socketBaseTotal": st.get("sock_total", 0),
        "modAligned": st.get("mods_ok", 0),
        "modTotal": st.get("mods_total", 0),
        "unaligned": uniq_untranslated,
        "unalignedCount": len(uniq_untranslated),
        "lexiconUnresolved": sorted(set(UNRESOLVED)),
        "lexiconUnresolvedCount": len(set(UNRESOLVED)),
        "baseAlignedRate": round(100.0 * st["base_ok"] / max(1, st["base_total"]), 1),
        "modAlignedRate": round(100.0 * st.get("mods_ok", 0) / max(1, st.get("mods_total", 1)), 1),
    }
    # ★ 对齐报告跟着【输出文件】走（与 char_data 同目录）——
    #   否则角色的 alignment 落在默认 data/，而桥接层在该角色的产物目录里找它 -> 误判"转换器未跑"。
    _align_path = out.parent / (out.stem + "_alignment.json")
    _align_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  对齐报告: base %d/%d (%.1f%%)，未对齐 %d 项 -> %s" % (
        st["base_ok"], st["base_total"],
        100.0 * st["base_ok"] / max(1, st["base_total"]),
        len(uniq_untranslated),
        _align_path))
    print(f"输出 {out} ({out.stat().st_size/1024:.0f} KB)")
    # ★ 严格模式闸门：任何 CN 名没在词典里查到，都不允许带病进入 PoB2 计算
    if UNRESOLVED:
        _uniq = sorted(set(UNRESOLVED))
        print("  X 词典未覆盖 %d 项:" % len(_uniq))
        for _u in _uniq[:20]:
            print("      " + _u)
        if STRICT:
            print("  X 转换失败（--strict）：请先补词典（poe2/fill_lexicon.py）")
            return 1
        print("  ! 非严格模式：已写入对齐报告的 lexiconUnresolved")
    else:
        print("  OK 词典 100%% 覆盖（无未解析 CN 名）")
    print(f"  装备 {st['items']} | 基础类型映射 {st['base_ok']}/{st['base_total']}")
    print(f"  词缀翻译 {st['mods_ok']}/{st['mods_total']}")
    print(f"  珠宝 {len(jewels)} | 天赋节点 {len(passives['hashes'])} | 技能 {len(skills)}")
    uniq = sorted(set(st["untr"]))
    print(f"  未翻译 {len(uniq)} 种，样本:")
    for u in uniq[:15]:
        print("    " + u[:76])
    return 0


def _cli() -> None:
    """支持 --samples <样本目录> --out <输出文件名> --strict（词典不完整即失败）"""
    global SAMPLES, OUT_NAME, STRICT
    argv = sys.argv[1:]
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--samples" and i + 1 < len(argv):
            SAMPLES = Path(argv[i + 1]).resolve()
            i += 2
        elif a == "--out" and i + 1 < len(argv):
            OUT_NAME = argv[i + 1]
            i += 2
        elif a == "--strict":
            STRICT = True
            i += 1
        else:
            i += 1


if __name__ == "__main__":
    _cli()
    sys.exit(main())
