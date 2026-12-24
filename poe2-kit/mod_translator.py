#!/usr/bin/env python3
"""词缀行翻译：国服中文物品文本 -> PoB2 可解析的英文行。

核心思路（不是"翻译"，是"对齐"）：
  国服 trade2/data/stats 的中文文本 与 PoB2 Data/TradeSiteStats.lua 的英文文本
  由同一批 GGG stat id 关联 -> 得到 (CN 模板, EN 模板) 对。
  物品上的具体行 -> 归一化(去数字/展开关键词/规整语序) -> 精确查表 -> 回填数值。

绝不使用模糊匹配：一旦误配（如 "速度提高 16%" 配到 "Cast Speed"）会静默算错。
"""
from __future__ import annotations

import json
import re
import os
import sys
from pathlib import Path

    # ★ 补充映射：GGG 的 CN stat 清单里没有这几条的 stat id（或措辞不同），
    #   但国服装备上确实存在。这些英文措辞取自 PoB2 的 ModParser 词表，
    #   也就是 GGG 的原版措辞 —— 不是猜测。
FALLBACKS = [
    # ★ 护符槽位数：ModParser:5589  ["h?a?s? ?+?(%d+) charm slots?"]
    #   少了这条 -> PoB2 的 CharmLimit=0 -> 护符装不上 -> 护符的 buff 全丢。
    (r"^具有 (\d+) 个\[Charm\|咒符\]位$", "has +{N} charm slots"),
    # ModParser:5262  ["immun[ei]t?y? to freeze"]
    (r"^可以免疫\[Freeze\|冻结\]$", "immunity to freeze"),
    # ModParser:5276  ["cannot be stunned"] = { flag("StunImmune"), }
    #   国服这条是药剂的 utility 词缀（无 GGG stat id，tradeable stat 清单里没有），
    #   所以只能走 FALLBACKS 补充映射。
    (r"^免疫\[Stun\|晕眩\]$", "cannot be stunned"),
    # ModParser 慢速强度
    (r"^你受到的\[Debuff\|异常状态\]的\[Slow\|减速\]强度降低 (\d+)%$",
     "{N}% reduced Slowing Potency of Debuffs on You"),
    # 药剂持续时间
    (r"^持续时间提高 (\d+)%$", "{N}% increased Duration (Flask)"),
    # 生命回复
    (r"^生命回复总降 (\d+)%$", "{N}% reduced Life Recovery Rate"),
    # ★ GGG 原版措辞，但 GGG 的 CN stat 清单未收录（_variants 查不到）
    #   药剂充能消耗：国服措辞"每次使用消耗的充能次数降低 X%"，
    #   GGG 的 CN 清单用的是"使用的药剂充能降低 X%"，二者同指 stat_644456512。
    (r"^每次使用消耗的充能次数降低 (\d+)%$", "{N}% reduced Flask Charges used"),
    (r"^回复量降低 (\d+)%$", "{N}% reduced Amount Recovered"),
    (r"^效果期间获得\[Onslaught\|猛攻\]状态$", "Grants Onslaught during effect"),
    # ★ GGG 原版措辞；PoB2 的 ModParser 缺这条规则，由适配层 A11 补上
    #   ★ 捕获 GGG 的**标签 ID 词干**（"ShockedGround|感电地面" -> "Shocked"），
    #     英文名由模板补回 " Ground" —— 之前直接捕获整段 "ShockedGround|感电地面"
    #     塞进英文模板 -> 中文泄漏进输出（PoB2 零中文支持 -> 整条词缀失效）。
    #     英文名已对着 GGG 自己的数据核对：Data/StatDescriptions/stat_descriptions.lua
    #     里 "Shocked Ground"(22 处) / "Chelled Ground"(24) / "Burning Ground"(18)。
    (r"^可被\[ElementalGround\|元素地面效果\]加持的\[Wind\|风系技能\]视作\n?被\[([A-Za-z]+?)Ground(?:\|[^\]]*)?\]加持$",
     "Wind Skills which can be boosted by Elemental Ground Surfaces count as being boosted by {N} Ground"),
    # ★ GGG 原版措辞，但 GGG 的 CN stat 清单（Data/TradeSiteStats.lua）未收录，
    #   装备上确实存在 —— 补充映射（来源为 PoB2 侧 GGG 数据行号）。
    #   [Attack|攻击]速度降低 N% -> "N% reduced Attack Speed"
    #   GGG: Data/ModCache.lua:4453（"5% reduced Attack Speed"；同族 10/13/15/18/20/35%
    #        见 1740/2135/2476/2653/3050/3984）。PoB2 可解析：
    #        ModParser:65 通用 "%d%% reduced" -> RED，:770 "attack speed" -> Speed(Attack)。
    (r"^\[Attack\|攻击\]速度降低 (\d+)%$", "{N}% reduced Attack Speed"),
    #   [Presence|在场]范围降低 N% -> "N% reduced Presence Area of Effect"
    #   GGG: Data/ModCache.lua:2490（"15% reduced Presence Area of Effect"；同族 20/25/30/35/40/50%
    #        见 3067/3461/3846/3988/4263/4686）。PoB2 可解析：ModParser:660
    #        "presence area of effect" -> PresenceArea。
    (r"^\[Presence\|在场\]范围降低 (\d+)%$", "{N}% reduced Presence Area of Effect"),
    #   你[Critical|暴击][Hit|击中]的敌人生命回复速度降低 N%，持续 M 秒
    #   -> "Enemies you Critically Hit get N% reduced Life Regeneration Rate for M seconds"
    #   GGG: Data/ModRunes.lua:10208、Data/ModScalability.lua:8958、
    #        Data/StatDescriptions/stat_descriptions.lua:127270。
    #   注：该 stat 在 PoB2 的 ModParser 无对应规则 -> 文本对齐但数值不生效
    #        （只影响"敌人生命回复"，不影响玩家自身面板）。
    (r"^(?:手套:\s*)?你\[Critical\|暴击\]\[Hit\|击中\]的敌人生命回复速度降低 (\d+)%，持续 (\d+) 秒$",
     "Enemies you Critically Hit get {N1}% reduced Life Regeneration Rate for {N2} seconds"),
    # ★ 1.0 新传奇「欧罗的贡品 / Oro's Sacrifice」的固有词缀：**没有物理伤害**。
    #   GGG 原版措辞见 Data/ModCache.lua `c["Deal no Physical Damage"]`
    #   -> DealNoPhysical FLAG；PoB2 可解析（Modules/ModParser.lua:5742）。
    #   国服 CN stat 清单（trade2/data/stats）没有这条（unique 专属词缀不在 trade 通道），
    #   所以按 stat id 配对查不到 -> 走补充映射。
    (r"^没有(?:\[Physical\|物理\]|物理)?伤害$", "Deal no Physical Damage"),
    # ★ 国服 1.0 改了措辞，GGG 的 CN stat 清单还没跟上 -> 这几条 stat id 配对查不到。
    #   引擎侧规则都存在，所以走补充映射（括号里是 PoB2 的行号）：
    #   「持续时间延长 N%」-> ModParser:651 ["duration"] = "Duration"（沿用既有的
    #     "increased Duration (Flask)" 形态；那是本表已在用、且过 G2/G3 的写法）。
    (r"^持续时间延长 (\d+)%$", "{N}% increased Duration (Flask)"),
    #   「回复速度降低 N%」-> ModParser:938 ["flask recovery rate"] = "FlaskRecoveryRate"
    (r"^回复速度降低 (\d+)%$", "{N}% reduced Flask Recovery Rate"),
    #   「充能上限降低 N%」-> ModParser:944 ["maximum charges"] = "FlaskCharges"
    #     （正向的「充能上限提高 N%」已在本表，见下）
    (r"^充能上限降低 (\d+)%$", "{N}% reduced maximum Charges"),
    #   「移动时使用技能的移动速度惩罚降低 N%」-> ModParser:6245
    #     ["(%d+)%% reduced movement speed penalty from using skills while moving"]
    (r"^移动时使用技能的移动速度惩罚降低 (\d+)%$",
     "{N}% reduced Movement Speed Penalty from using Skills while moving"),
    # ★ 药剂词缀：国服用「充能上限提高 N%」，GGG 的 CN stat 清单用「能量球上限提高 N%」
    #   （explicit.stat_1366840608 / EN "#% increased maximum Charges"）—— 措辞不同 -> 查不到。
    #   英文按 GGG 原版取（PoB2 Modules/ModParser.lua:944 ["maximum charges"] = "FlaskCharges"）。
    (r"^充能上限提高 (\d+)%$", "{N}% increased maximum Charges"),
    # ★ 雕纹词缀「属性需求降低 N%」：GGG 原版 "N% reduced Attribute Requirements"
    #   （Data/ModCache.lua 有 "15% reduced Attribute Requirements" -> Str/Dex/Int Requirement INC -15）；
    #   PoB2 Modules/ModParser.lua:894 ["attribute requirements"] = { "StrRequirement", "DexRequirement", "IntRequirement" }。
    (r"^(?:\[Attributes\|属性\])?需求降低 (\d+)%$", "{N}% reduced Attribute Requirements"),
]

    # 无法用 PoB2 表达的（进 unaligned，不猜）
UNSUPPORTED = [
    r"^每级 \+1 生命上限$",
    r"^可被\[ElementalGround",
    r"^回复量降低 \d+%$",
    # ★ 国服 1.0 的「每点燃 N 个敌人，受到 M 火焰伤害」：
    #   原文带**两个**数字 —— N 是「按点燃的敌人数叠乘」的计数，M 才是伤害值。
    #   PoB2 有伤害那条规则（Modules/ModParser.lua:3663
    #   ["take (%d+) (.+) damage when you ignite an enemy"] -> EyeOfInnocenceSelfDamage，
    #   只有 baseDamage，**没有按敌人数计数的字段**），GGG 原版措辞里也没有这个计数
    #   （Data/ModCache.lua:10130 "Take 100 Fire Damage when you Ignite an Enemy"）。
    #   翻过去要么丢掉伤害值，要么造一个 PoB2 读不懂的计数 -> 明确不猜，走声明清单。
    r"^每\[Ignite\|点燃\] \d+ 个敌人，则受到 \d+ \[Fire\|火焰\]伤害$",
]


HERE = Path(__file__).resolve().parent
# ★ 产物目录：默认 here/data；可用环境变量 POE2_DATA_DIR 指向**别的角色目录**。
#   角色隔离（每个角色一个产物目录）靠它生效 —— 整条链的模块都得认同一个目录，
#   否则某个模块读了别的角色的产物，就是**数据污染**（症状常常是"缺小节"而不是报错）。
DATA = Path(os.environ.get("POE2_DATA_DIR") or (HERE / "data")).resolve()

NUM = re.compile(r"-?\d+(?:\.\d+)?")
KW = re.compile(r"\[([^\]|]*)\|([^\]]*)\]")

# 国服物品文本的 [英文关键词|中文] -> 展开成 stats 模板里的中文短语
KW_EXPAND = {
  "Attack": "攻击", "Physical": "物理", "Fire": "火焰", "Lightning": "闪电", "Cold": "冰霜",
  "Chaos": "混沌", "Projectile": "投射物", "Melee": "近战", "Strike": "打击",
  "AoESkill": "范围技能", "Spell": "法术", "ElementalDamage": "元素", "Resistances": "抗性",
  "Accuracy": "命中", "Dexterity": "敏捷", "Strength": "力量", "Intelligence": "智慧",
  "Spirit": "精魂", "CriticalDamageBonus": "暴击伤害加成", "Critical": "暴击",
  "EnergyShield": "能量护盾", "ESRecharge": "能量护盾充能", "Onslaught": "猛攻",
  "Charges": "能量球", "Debuff": "异常状态", "Slow": "减速", "Hit": "击中",
  "Chill": "冰缓", "Frozen": "冻结", "Shatter": "击碎", "Buff": "增益",
  "Persistent": "永久", "Aura": "光环", "Minion": "召唤生物", "Flask": "药剂",
  "Charm": "咒符", "SoulCore": "灵核", "Rune": "符文", "Idol": "雕像",
  "Ward": "符文结界", "Quality": "品质", "SupportGem": "辅助", "Level": "等级",
  "Gain": "获得", "Presence": "在场", "Wind": "风系", "ShamanOnlyMods": "羁绊",
  "PlayerPossessed": "附身", "SpiritOfTheWolfPossessedPlayer": "头狼之灵",
  "LegacyOfBismuth": "灰岩", "LegacyOfAmethyst": "紫晶", "LegacyOfJade": "青玉",
  "LegacyOfSilver": "白银", "ElementalGround": "元素地面效果", "ShockedGround": "感电地面",
  "Stun": "晕眩", "Augment": "增幅器", "ItemRarity": "物品稀有度", "MagesLegacy": "法师遗产",
  "Life": "生命", "Mana": "魔力", "Evasion": "闪避", "Armour": "护甲",
  "Bonus": "加成", "Total": "总计", "Maximum": "上限",
}


def _apply_groups(rep: str, groups) -> str:
    """把 FALLBACKS 替换模板里的 {N1}/{N2}/... 按捕获组序号回填；{N} 等价于第一个捕获组。

    一条国服词缀可能带多个数字（如"降低 100%，持续 4 秒"），需要逐个回填。
    """
    out = rep
    for i, g in enumerate(groups or [], 1):
        out = out.replace("{N%d}" % i, g)
    if groups:
        out = out.replace("{N}", groups[0])
    return out


def _sk(s: str) -> str:
    return re.sub(r"\s+", "", NUM.sub("#", s))


def _variants(line: str) -> list[str]:
    """生成一条物品文本的候选中文骨架。"""
    out: list[str] = []
    def add(s: str) -> None:
        if s and s not in out:
            out.append(s)
    # 基础形式：关键词 -> 中文 / 英文 / 去掉
    add(KW.sub(lambda m: KW_EXPAND.get(m.group(1), m.group(2)), line))
    add(KW.sub(lambda m: m.group(2), line))
    add(KW.sub("", line))
    # ★ 国服用 "[ShamanOnlyMods|羁绊]：" 前缀标注"羁绊"，而 GGG 的 stat 表用
    #   "羁绊： " 前缀（例：rune.stat_1611856026
    #   cn="羁绊： 召唤生物的命令技能的冷却回复速度提高 #%"）。
    #   补这个变体，否则这类词缀查不到 stat 表 -> 漏译。
    _bonded_cn = re.sub(r"^\[[^\]]*\]\s*[:：]\s*", "", line)
    if _bonded_cn != line:
        for _pre in ("羁绊： ", "羁绊:"):
            add(_pre + _bonded_cn)
            add(KW.sub(lambda m: KW_EXPAND.get(m.group(1), m.group(2)), _pre + _bonded_cn))
            add(KW.sub(lambda m: m.group(2), _pre + _bonded_cn))
    add(KW.sub(lambda m: m.group(1), line))
    # 规整：去"值"/"总计"、total to -> to、maximum X -> X
    for s in list(out):
        add(re.sub(r"值|总计", "", s))
        add(re.sub(r"\btotal\s+to\b", "to", s))
        add(re.sub(r"\bmaximum\s+", "", s))
    # 语序：数值移到末尾 / 数值前移到末尾（国服用"+2"，stats 用"#"）
    for s in list(out):
        nums = NUM.findall(s)
        if not nums:
            continue
        nos = NUM.sub("", s)
        add(nos.rstrip() + " #")
        add(nos.rstrip() + " " + " ".join(nums) + "%")
        add(nos.rstrip() + " #%")
        # "所有X +N" -> "所有X #"
        add(re.sub(r"\+\s*\d+(?:\.\d+)?%?$", "#", s))
        # "X +N%" -> "X #%"
        add(re.sub(r"\s*\+\s*\d+(?:\.\d+)?%", " #%", s))
        # "命中值" -> "命中"
        add(s.replace("命中值", "命中").replace("点闪避值", "闪避值"))
        # ★ 数值在中间的国服写法 -> 数值移到末尾 或 移到开头
        #   "+389 命中值" -> "命中值 #"（数值在后）或 "# 命中值"（数值在前）
        m = re.match(r"^\+?(\d+(?:\.\d+)?)\s*(.+)$", s)
        if m:
            add(m.group(2).rstrip() + " #")
            add(m.group(2).rstrip() + " #%")
            add("# " + m.group(2).rstrip())
            add("#" + m.group(2).rstrip())
            add("# " + m.group(2).rstrip() + "%")
        # "回复量降低 70%" -> "回复量降低 #%"
        add(re.sub(r"(\d+(?:\.\d+)?)%$", " #%", s))
        add(re.sub(r"(\d+(?:\.\d+)?)%$", "#%", s))
        # 去掉开头的 "+"（stats 模板没有加号）
        add(s.lstrip("+"))
        # 国服"羁绊："前缀 -> PoB2 的 "Bonded: " 前缀
        if "羁绊：" in s or "羁绊:" in s:
            t2 = s.replace("羁绊：", "羁绊").replace("羁绊:", "羁绊")
            add(t2)
            add(t2.replace("羁绊", "羁绊").lstrip("+"))
            add(re.sub(r"^羁绊", "", t2).lstrip("+"))
        # "回复量降低 N%" -> "回复量降低 #%" / "生命回复总降 N%"
        add(re.sub(r"(\d+(?:\.\d+)?)%", " #%", s))
        # 数值前移的通用形式："X N%" -> "N% X"
        m3 = re.match(r"^(.+?)\s+(\d+(?:\.\d+)?)%$", s)
        if m3:
            add(m3.group(2) + "% " + m3.group(1))
            add(m3.group(1) + " " + m3.group(2) + "%")
    return out



class ModTranslator:
    """国服物品词缀行 -> PoB2 可解析的英文行。

    对齐原理（不是"翻译"，是"对齐"）：
      国服 trade2/data/stats 的中文文本 与 PoB2 Data/TradeSiteStats.lua 的英文文本
      由同一批 GGG stat id 关联 -> 得到 (CN 模板, EN 模板) 对。
      物品上的具体行 -> 归一化(去数字/展开关键词/规整语序) -> 精确查表 -> 回填数值。

    绝不使用模糊匹配：一旦误配会静默算错。
    """

    def __init__(self) -> None:
        self.templates: dict[str, str] = {}
        self.cn_by_sk: dict[str, str] = {}
        self.stats_path = DATA / "stat_templates.json"
        self._load()

    def _load(self) -> None:
        try:
            rows = json.loads(self.stats_path.read_text(encoding="utf-8"))
        except Exception:
            return
        for r in rows:
            cn = r.get("cn")
            en = r.get("en")
            if not cn or not en:
                continue
            k = _sk(cn)
            self.templates.setdefault(k, en)
            self.cn_by_sk.setdefault(k, cn)

    def _translate_raw(self, line: str) -> str | None:
        """精确查表：候选中文骨架 -> EN 模板 -> 回填数值。"""
        nums = NUM.findall(line)
        for v in _variants(line):
            k = _sk(v)
            en = self.templates.get(k)
            if en is not None:
                return self._fill(en, nums)
        return None

    def is_unsupported(self, line: str) -> bool:
        """这条词缀是不是「PoB2 明确不支持」的（而非我们没翻译）。

        ★ 这两件事必须分开报：
          - 「未翻译」：词典缺变体 -> 应该补词典（闸门该红）
          - 「PoB2 不支持」：GGG/PoB2 根本没有这个 stat -> 跳过即可（不该红）
        判据：UNSUPPORTED 列表命中（**允许带 [Tag|中文]： 前缀**，
        因为国服常在词缀前加适用性标注）。
        """
        _core = str(line or "")
        _core = re.sub(r"^\[[^\]]*\]\s*[:：]\s*", "", _core)
        for _pat in UNSUPPORTED:
            if re.match(_pat, _core):
                return True
        return False

    def translate(self, line: str) -> str | None:
        """对外入口：翻译 + PoB2 措辞归一化。

        PoB2 的 ModParser 不认 "total to X"（只认 "to X"）。若保留 "total"，
        parseMod 会返回 extra="tal to "，而 Item.lua:2761/2785 的
        `if not modLine.extra then` 会丢弃整行 mod ——
        表现为装备的属性/抗性词缀完全不生效。
        """
        # ★ 补充映射优先（GGG 的 CN stat 清单未收录但装备上确实存在）
        for _pat, _rep in FALLBACKS:
            _m2 = re.match(_pat, line)
            if _m2:
                _g = [g for g in _m2.groups() if g is not None]
                return _apply_groups(_rep, _g)
        for _pat in UNSUPPORTED:
            if re.match(_pat, line):
                return None
        # ★ 国服"羁绊："前缀（[ShamanOnlyMods|羁绊]：X）-> "Bonded: " 前缀
        #   PoB2 用 "Bonded: " 标记羁绊 mods（Item.lua:1135 / ItemsTab.lua:2261），
        #   且只在 bonded 生效时才计入（GetActiveModListForSlotNum）。
        #   剥掉前缀 -> PoB2 当普通 mod 无条件应用 -> 生命/抗性偏高。
        # ★ 羁绊前缀剥离（PoB2 用 "Bonded: " 前缀标记羁绊 mods）
        _core = line
        _bonded = False
        # ★ 国服用 "[MartialWeapon|战斗武器]: " 标注「该词缀只对武武器生效」。
        #   PoB2 的 ModParser 没有 martial weapon 的通用限定规则（只有 2357 行特例），
        #   属于 PoB2 的 unsupported 词缀；
        #   而该词缀本身就出现在武武器上（战矛/战斧/剑/锤/法杖），适用性自动成立，
        #   ⇒ 转换层剥掉这个标注前缀，保留实际效果（数值相关：元素伤害/攻速/额外伤害）。
        if _core.startswith("[MartialWeapon|战斗武器]:"):
            _core = re.sub(r"^\[MartialWeapon\|战斗武器\]:\s*", "", _core)
        if _core.startswith("[ShamanOnlyMods|羁绊]") or _core.startswith("[ShamanOnlyMods|绑定]"):
            _bonded = True
            _core = re.sub(r"^\[[^\]]*\]\s*[:：]\s*", "", _core)
        # ★ 插槽雕纹/灵核的【裸中文槽位·武器适用性前缀】："头盔: …" / "手套: …" /
        #   "护甲: …" / "法杖或长杖: …" / "法杖: …"。与 MartialWeapon 同理：该行出现在
        #   该物品上，适用性自动成立，剥掉前缀后按普通词缀对齐（不猜数值）。
        #   长词在前保证 "法杖或长杖" 先于 "法杖"/"长杖" 被匹配。
        _core = re.sub(
            r"^(法杖或长杖|权杖|头盔|手套|护甲|鞋子|靴子|武器|法杖|长杖|弓|盾|戒指|项链|腰带|胸甲)"
            r"\s*[:：]\s*", "", _core)
        # ★ 补充映射优先（GGG 的 CN stat 清单未收录但装备上确实存在）
        #   原始行与剥离前缀的核心都试一次
        for _try in (line, _core):
            for _pat, _rep in FALLBACKS:
                _m2 = re.match(_pat, _try)
                if _m2:
                    _g = [g for g in _m2.groups() if g is not None]
                    _out = _apply_groups(_rep, _g)
                    if _bonded and _try == _core and not _out.startswith("Bonded:"):
                        _out = "Bonded: " + _out
                    return _out
        for _pat in UNSUPPORTED:
            if re.match(_pat, line) or re.match(_pat, _core):
                return None
        _l = _core
        out = self._translate_raw(_l)
        # ★ 羁绊词缀：GGG 的 stat 表用「羁绊： 」前缀（例：rune.stat_1611856026
        #   cn="羁绊： 召唤生物的命令技能的冷却回复速度提高 #%"），
        #   而我们已把国服的 "[ShamanOnlyMods|羁绊]：" 前缀剥掉了 -> 查不到。
        #   这里用「羁绊： 」前缀把核心文本再拼回去查一次（只对羁绊词缀做）。
        if not out and _bonded:
            for _pre in ("羁绊： ", "羁绊:"):
                out = self._translate_raw(_pre + _core)
                if out:
                    break
        if not out:
            # ★ 通用适用性前缀兜底：剥掉任意「槽位/武器名 + 冒号」前缀再试一次。
            #   仅当原行/显式剥离都失败时才剥，且只在剥完能命中模板时采用，
            #   因此不会误伤普通词缀（普通词缀不以中文+冒号开头）。
            _g = re.sub(r"^[\u4e00-\u9fa5]{1,6}\s*[:：]\s*", "", _core)
            if _g != _core:
                out = self._translate_raw(_g)
        if not out:
            return out
        # ★ 安全网：译文里还有中文 = 没翻译成功（词典缺变体/模板未覆盖）。
        #   返回 None 让调用方记为"未翻译"（闸门会报出来），
        #   **绝不能**把带中文的半成品当英文喂给 PoB2（PoB2 零中文支持 -> 整条词缀失效，
        #   而且失败是静默的：数值看起来正常，只是少了一条效果）。
        if out and re.search(r"[\u4e00-\u9fff]", out):
            return None
        out = re.sub(r"\btotal\s+to\b", "to", out)
        if _bonded and out and not out.startswith("Bonded:"):
            out = "Bonded: " + out
        # ★ PoB2 的 ModParser 把 "evasion and energy shield" 映射成【单一 stat】
        #   "EvasionAndEnergyShield"，而 CalcDefence 的 resourceList 不消费它
        #   -> 这条词缀整条失效且无任何提示。这里拆成两条独立词缀。
        m = re.match(r"^(\d+)% increased (Evasion and Energy Shield|Armour and Energy Shield|Armour and Evasion)$", out)
        if m:
            num = m.group(1)
            parts = []
            if "Evasion" in m.group(2):
                parts.append(num + "% increased Evasion Rating")
            if "Armour" in m.group(2):
                parts.append(num + "% increased Armour")
            if "Energy Shield" in m.group(2):
                parts.append(num + "% increased Energy Shield")
            out = " ||| ".join(parts)
        # ★ flat / "to" 类词缀必须带 "+" 前缀（与游戏物品文本一致）：
        #   PoB2 的 parseMod 对 "50 to Spirit" 会返回 extra=" to "，
        #   而 Item.lua:2761/2785 的 `if not modLine.extra then` 会丢弃整行 mod。
        # ★ flat / "to X" 类必须带 "+"（PoB2 的 parseMod 对 "50 to Spirit" 会返回 extra）；
        #   但 "23% Chance to ..." 这类百分比描述【不能】加 "+"（GGG 原版没有）。
        # ★ 只要 mod 行以数字开头就必须带 "+"：
        #     PoB2 的 parseMod 对 "16% to all Elemental Resistances" 会返回
        #     extra="% to  "，而 Item.lua:2761/2785 的 `if not modLine.extra then`
        #     会【丢弃整行 mod】=> 抗性/属性词缀完全不生效（实测回归：冰抗 53→5）。
        #     例外：GGG 原版就是 "16% increased Attack Speed"（不带 +）的形式。
        if (re.match(r"^\d", out)
                and not re.match(r"^\d+%?\s*(increased|reduced|decreased)", out)):
            out = "+" + out
        return out

    @staticmethod
    def _fill(en_t: str, nums: list[str]) -> str:
        if not nums:
            return en_t
        # ★ 关键修正：EN 模板里既有占位符 #（可变数值）又有字面量数字（固定除数，
        #   如 "per 100 maximum Mana" 里的 100）。国服 CN 模板把同一个固定除数也写成
        #   数字（"每 100 点魔力上限"），所以 NUM.findall 会把"除数 100"和"数值 6"
        #   一起抓出来 -> nums=["100","6"]。若按顺序回填，# 会取到 nums[0]="100"
        #   （把除数当数值），真正的数值 6 被丢掉 -> 词缀数值翻倍算错。
        #   正确做法：先把 EN 模板里【字面量数字】对应的 CN 数值"消费掉"（它们本就
        #   该留在模板里、不进 #），再把剩下的 CN 数值按顺序填进 #。
        #   仅当模板含 # 时才做消费，避免误伤"200% increased effect of Socketed Runes"
        #   这类纯字面量模板（无 #，行为不变）。
        remaining = list(nums)
        if "#" in en_t:
            for lit in re.findall(r"\d+(?:\.\d+)?", en_t):
                if lit in remaining:
                    remaining.remove(lit)
        idx = 0

        def repl(_m):
            nonlocal idx
            v = remaining[idx] if idx < len(remaining) else "#"
            idx += 1
            return v

        out = re.sub(r"#", repl, en_t)
        # 模板里的 # 可能对应带 % 的数值（"#% to X"），需要把 % 补回
        out = re.sub(r"(\d+(?:\.\d+)?) to (Lightning|Fire|Cold|Chaos|Elemental) Resistance", r"\1% to \2 Resistance", out)
        out = re.sub(r"(\d+(?:\.\d+)?) to (Accuracy Rating|Evasion Rating|maximum Energy Shield|maximum Mana|maximum Life|Spirit)", r"\1 to \2", out)
        return out
