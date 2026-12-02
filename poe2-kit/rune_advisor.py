#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""符文 / 灵魂核心顾问（PoE2 0.5.5 的"做装"体系）。

PoE2 0.5.5 的制作不是 PoE1 那种"用宝珠给装备加词缀"，而是**往装备的插槽里插
符文(Rune) / 灵魂核心(Soul Core) / 神像(Idol)**。数据全在引擎的 Data/ModRunes.lua：
  ["<物品名>"] = { ["<槽位类型>"] = { type=..., localMod=..., "<效果文本>", ... } }

本模块做三件事（通用，不针对任何角色或 BD）：
  1) 列出当前角色每个插槽的**候选**（按 ModRunes 的槽位类型索引）
  2) 按目标（默认 DPS）给候选**排序**（用通用词缀打分：增伤/攻速/元素/等级…）
  3) 指出**当前插的是什么**、以及**空插槽**（可以插但没插）

只读数据 + 只做信息层；换装后的**精确数值**由扫描层的单件替换变体实测（不在这里猜）。
"""
import json
import re
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# ★ 产物目录：默认 here/data；可用环境变量 POE2_DATA_DIR 指向**别的角色目录**。
#   角色隔离（每个角色一个产物目录）靠它生效 —— 整条链的模块都得认同一个目录，
#   否则某个模块读了别的角色的产物，就是**数据污染**（症状常常是"缺小节"而不是报错）。
DATA = Path(os.environ.get("POE2_DATA_DIR") or (HERE / "data")).resolve()

# 槽位类型（PoB2 的 itemType）—— ModRunes 的二级键
SLOT_TYPES = ("helmet", "bodyarmour", "gloves", "boots", "belt", "amulet", "ring",
              "weapon", "quiver", "shield", "focus", "buckler", "wand", "staff",
              "bow", "claw", "dagger", "sword", "axe", "mace", "scept", "jewel",
              "charm", "flask", "socket")

# 打分词表（通用词缀 -> 权重；用于按目标排序，不是"这个物品有多强"的绝对评价）
# 打分词表（按 ModRunes 的实际措辞整理；只用于粗排，不是绝对评价）
# 精确数值请用 rune_swaps 的实测（换一颗真跑 PoB2）。
DPS_WEIGHTS = [
    (r"to Level of all .* Skill Gems", 14),
    (r"(?:increased|more|added) (?:\w+ )?Damage", 14),
    (r"deal .* Damage", 10),
    (r"as Extra Damage", 10),
    (r"increased Attack Speed", 12),
    (r"increased Cast Speed", 8),
    (r"increased Critical (Strike|Damage)", 8),
    (r"to (?:Dexterity|Intelligence|Strength)", 7),
    (r"per \d+ (?:maximum )?Mana", 8),
    (r"Chance to .* Damage", 6),
    (r"maximum added", 9),
    (r"to maximum (?:Life|Mana|Energy Shield)", 2),
    (r"to (?:Fire|Cold|Lightning|Chaos) Resistance", 1),
]
DEFENSE_WEIGHTS = [
    (r"to maximum Life", 8),
    (r"to maximum Energy Shield", 7),
    (r"to Evasion Rating", 7),
    (r"to Armour", 6),
    (r"to all Elemental Resistances", 6),
    (r"to (Fire|Cold|Lightning|Chaos) Resistance", 5),
    (r"to Stun Threshold", 4),
    (r"to (Dexterity|Intelligence|Strength)", 3),
]

# 传奇限定 / 条件型（这类候选只对特定装备生效，排序时排后并标注）
_LIMIT_PAT = re.compile(r"(when socketed into|on Equipped |per \d+ .* on Equipped|if you have |while you have |per Strength)", re.I)


def _engine():
    import engine_path
    return engine_path.find_engine()


def _mod_runes():
    """读引擎的 Data/ModRunes.lua -> {物品名: {槽位类型: {...}}}。"""
    eng = _engine()
    if eng is None:
        return None
    p = eng / "Data" / "ModRunes.lua"
    if not p.is_file():
        return None
    txt = p.read_text(encoding="utf-8", errors="replace")
    out = {}
    # 逐条解析。ModRunes 的层级：
    #   \t["物品名"] = {          ← 1 个 tab（物品名）
    #   \t\t["槽位类型"] = {      ← 2 个 tab（二级键）
    # 必须按**缩进层级**区分，否则会把二级键（bow/boots/...）当成物品名。
    for m in re.finditer(r'\n\t\["([^"]+)"\]\s*=\s*\{', txt):
        name = m.group(1)
        # 找到这一块的槽位类型
        block_start = m.end()
        nxt = txt.find("\n\t[", block_start)
        block = txt[block_start: nxt if nxt > 0 else block_start + 4000]
        slots = {}
        for sm in re.finditer(r'\n\t\t\["([a-z]+)"\]\s*=\s*\{', block):
            sname = sm.group(1)
            sblk = block[sm.end(): sm.end() + 1500]
            typ = re.search(r'type\s*=\s*"([^"]+)"', sblk)
            # ModRunes 的效果文本是**数组元素**（"文本",），不是 "key = value"：
            #   1) 去掉 tradeHashes 块（里面重复了同样的文本）
            #   2) 去掉 ["键名"] = 形式（键名不是效果）
            #   3) 再取剩下的独立引号字符串
            sblk_noth = re.sub(r'tradeHashes\s*=\s*\{[\s\S]*?\n\t*\}\s*,?', '', sblk)
            sblk_nokeys = re.sub(r'\[["\'][^"\']*["\']\]\s*=\s*', '', sblk_noth)
            mods = re.findall(r'"((?:[^"\\]|\\.){4,})"', sblk_nokeys)
            # 过滤掉字段值（type/limit/localMod 的取值）与非效果串
            mods = [m2 for m2 in mods
                    if re.search(r"(increased|reduced|more |added|%|to |chance|per |gain|socket|"
                                 r"while|when|if |cannot|also|applies|damage|attack|speed|resist|"
                                 r"life|mana|spirit|shield|armour|evasion|critical|level)", m2, re.I)]
            slots[sname] = {
                "type": typ.group(1) if typ else "",
                "mods": mods,
                "limit": (re.search(r'limit\s*=\s*(\d+)', sblk) or [None, "1"])[1],
                "levelReq": (re.search(r'levelReq\s*=\s*(\d+)', sblk) or [None, ""])[1],
            }
        if slots:
            out[name] = slots
    return out


# PoB2 的基底名 -> ModRunes 的槽位类型（二级键）
# ModRunes 实际用到的键：armour/boots/bow/buckler/caster/crossbow/focus/gloves/helmet/
#   quarterstaff/sceptre/shield/spear/staff/talisman/wand/weapon
_BASIS_SLOTS = (
    (("wraps", "gloves", "mitts"), "gloves"),
    (("ringmail", "armour", "plate", "garb", "vest"), "armour"),
    (("greaves", "boots", "shoes"), "boots"),
    (("helm", "crown", "tiara", "mask", "hood", "cowl"), "helmet"),
    (("spear",), "spear"),
    (("sceptre", "scepter"), "sceptre"),
    (("quarterstaff",), "quarterstaff"),
    (("staff",), "staff"),
    (("wand",), "wand"),
    (("bow",), "bow"),
    (("crossbow",), "crossbow"),
    (("buckler",), "buckler"),
    (("shield",), "shield"),
    (("focus",), "focus"),
    (("talisman",), "talisman"),
    (("caster",), "caster"),
    # 通用武器键（ModRunes 里 weapon 有 100+ 条，是武器符文的主类）
    (("dagger", "sword", "axe", "mace", "claw", "blade"), "weapon"),
)


def _slot_of_item(item):
    """从装备基底推断 ModRunes 的槽位类型。

    用 **baseType/typeLine**（转换层已翻成英文），不是中文 name。
    基底名变体很多（Secured Wraps / Ornate Ringmail / Runeforged Daggerfoo…），
    所以按关键词匹配；匹配不到则按 slot 类型兜底（equip 里的 inventoryId）。
    """
    t = str(item.get("baseType") or item.get("typeLine") or "").lower()
    for keys, slot in _BASIS_SLOTS:
        if any(k in t for k in keys):
            return slot
    inv = str(item.get("inventoryId") or "").lower()
    if inv in ("helmet", "helm"):
        return "helmet"
    if inv in ("bodyarmour", "bodyarmourloreweave"):
        return "armour"
    if inv == "gloves":
        return "gloves"
    if inv == "boots":
        return "boots"
    if inv in ("offhand", "offhand2"):
        return "shield"
    if inv in ("weapon", "weapon2"):
        return "weapon"
    return ""


def score_mods(mods, weights):
    """按词缀权重给一组效果文本打分（通用规则，不猜数值大小之外的东西）。"""
    s = 0
    for m in mods or []:
        low = str(m).lower()
        for pat, w in weights:
            if re.search(pat, low):
                s += w
    return s


def analyze(char_data_path=None, target="dps"):
    """分析当前角色的符文/灵魂核心插槽与候选。"""
    cp = Path(char_data_path) if char_data_path else (DATA / "char_data.json")
    if not cp.is_file():
        return {"ok": False, "reason": "找不到 char_data.json：%s" % cp}
    cd = json.loads(cp.read_text(encoding="utf-8"))
    runes = _mod_runes()
    if runes is None:
        return {"ok": False, "reason": "未找到 PoB2 的 Data/ModRunes.lua（无引擎数据）"}
    weights = DEFENSE_WEIGHTS if target == "defense" else DPS_WEIGHTS
    slots = []
    for e in (cd.get("equipment") or []):
        socks = e.get("sockets") or []
        if not socks:
            continue
        slot_type = _slot_of_item(e)
        current = []
        for si in (e.get("socketedItems") or []):
            nm = str(si.get("typeLine") or si.get("baseType") or "")
            if nm:
                current.append(nm)
        # 候选：ModRunes 里槽位类型匹配的条目
        cands = []
        for name, slots_by_type in runes.items():
            info = slots_by_type.get(slot_type)
            if not info:
                continue
            _mods = info.get("mods") or []
            _limited = bool(_LIMIT_PAT.search(" ".join(_mods)))
            cands.append({"name": name, "type": info.get("type"),
                          "mods": _mods,
                          "levelReq": info.get("levelReq"),
                          "limited": _limited,
                          "score": 0 if _limited else score_mods(_mods, weights)})
        # 排序：通用候选优先（限定项排后），再按分数
        cands.sort(key=lambda c: (c["limited"], -c["score"], c["name"]))
        slots.append({
            "slot": e.get("inventoryId"), "item": e.get("name"),
            "slot_type": slot_type,
            "socket_count": len(socks),
            "socketed": current,
            "empty": max(0, len(socks) - len(current)),
            "candidates": cands[:12],
            "candidate_total": len(cands),
        })
    slots.sort(key=lambda s: (-s["empty"], -(s["candidates"][0]["score"] if s["candidates"] else 0)))
    return {"ok": True, "target": target, "slots": slots,
            "counts": {"slots": len(slots),
                       "empty_sockets": sum(s["empty"] for s in slots),
                       "socketed": sum(len(s["socketed"]) for s in slots)},
            "note": "排序用通用词缀权重（增伤/攻速/等级/抗性…）；精确数值请用扫描层的单件替换实测"}


def build_swap_variants(char_data_path=None, target="dps", top_n=3, max_slots=8):
    """构造「换一颗符文/灵魂核心」的实测变体（每个插槽 top_n 个候选）。

    变体描述（供扫描层执行）：
      {id, dim, kind:"rune_swap", slot:inventoryId, index:第几个插槽,
       old:当前物品名, new:候选名, mods:候选效果文本}
    """
    a = analyze(char_data_path, target=target)
    if not a.get("ok"):
        return a
    cd = json.loads((Path(char_data_path) if char_data_path else (DATA / "char_data.json")).read_text(encoding="utf-8"))
    eq = {e.get("inventoryId"): e for e in (cd.get("equipment") or [])}
    out = []
    for s in a["slots"][:max_slots]:
        item = eq.get(s["slot"]) or {}
        cur = list(item.get("socketedItems") or [])
        for idx in range(len(cur)):
            old_name = str((cur[idx] or {}).get("typeLine") or (cur[idx] or {}).get("baseType") or "")
            for c in s["candidates"][:top_n]:
                if c["name"] == old_name:
                    continue
                out.append({
                    "id": "rsw_%s_%d_%s" % (s["slot"], idx, re.sub(r"[^a-z0-9]+", "_", c["name"].lower())[:24]),
                    "dim": "符文/灵魂核心替换", "kind": "rune_swap",
                    "slot": s["slot"], "index": idx,
                    "old": old_name, "new": c["name"], "mods": c["mods"],
                    "limited": c.get("limited", False),
                })
    return {"ok": True, "variants": out, "count": len(out),
            "note": "实测变体：换一颗真跑 PoB2，看 DPS/面板的真实变化"}


if __name__ == "__main__":
    _t = "defense" if "--defense" in sys.argv else "dps"
    print(json.dumps(analyze(target=_t), ensure_ascii=False, indent=1))
