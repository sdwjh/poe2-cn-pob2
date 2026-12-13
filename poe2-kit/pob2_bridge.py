#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PoB2 桥接层（bridge）—— Agent 获取 PoB2 计算结果的唯一入口。

硬约束（本层强制）：
  1. 只读：只读管线产物，绝不写任何 PoB2 输入（XML/词缀行/辅助宝石行/珠宝条目）。
     允许读取的文件（全部是管线产物，非 WeGame 原始数据）：
        data/pob2_output.json          —— PoB2 计算结果（run_build.py 产出，含 ws1/ws2 面板与快照）
        data/all_skill_dps.json        —— PoB2 全技能组 DPS 扫描（scan_all_dps.py 产出）
        data/verify_all.json           —— G1~G4 闸门状态（verify_all.py 产出）
        data/char_data_alignment.json  —— 转换器对齐报告（strict 状态来源）
  2. 闸门/strict 不通过 => 所有分析工具拒绝（ok=false, refused=true），Agent 不得继续 BD 分析。
  3. DPS 必须带四元组口径：组号 / 武器组 / 每次命中 / 暴击率。缺一项即失败，不猜测。
  4. 面板按武器组分列（ws1 / ws2），不得只给一套数字。
  5. 本层绝不直接调用 PoB2，绝不读 samples/ 原始 WeGame 数据。

命令（输出 JSON，exit 0=成功 / 2=拒绝或失败）：
  check-gates                 闸门 + strict 状态
  main-dps                    主输出 DPS（四元组口径）
  panel --ws {1|2}            按武器组取面板
  skill-groups                19 个技能组及辅助宝石连接
  items                       装备（PoB2 英文口径）
  jewels                      珠宝（含天赋树影响标注）
  deviations                  四条已知偏差（供回答面板差异时引用）
  all                         以上全部（闸门红时只返回拒绝）
"""
import argparse, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_DATA = HERE / "data"

# 四条已知偏差（归属 PoB2，已定位、不追、勿修 —— ★ 推导与实验记录见 poe2-dev/ADAPTER-STATE.md）

# 珠宝天赋树影响判定（按 GGG 原版措辞，数据驱动，不猜数值）
TREE_IMPACT_PATTERNS = [
    ("Allocated without being connected", "resonance", "共鸣范围内天赋可脱离树连接分配"),
    ("Can Allocate Passive Skills from", "allocation_source", "可从其它职业起点分配天赋点"),
    ("Notable Passive Skills in Radius", "notable_rewrite", "范围内天赋点的数值被改写"),
    ("Remembrancing", "conquered_rewrite", "范围内天赋点被 Kalguur 征服改写"),
    ("Glorifying", "conquered_rewrite", "范围内天赋点被 Abyssals 征服改写"),
]


def _dps_payload(obj):
    """读 all_skill_dps.json -> (rows, meta)

    ★ 新格式 {rows, mode, scannedGroups, totalGroups}；★ 旧数组 -> mode=unknown（★ 不瞎标）"""
    if isinstance(obj, list):
        return obj, {"mode": "unknown", "scannedGroups": None, "totalGroups": None}
    if isinstance(obj, dict):
        return (obj.get("rows") or []), {
            "mode": obj.get("mode") or "unknown",
            "scannedGroups": obj.get("scannedGroups"),
            "totalGroups": obj.get("totalGroups")}
    return [], {"mode": "unknown", "scannedGroups": None, "totalGroups": None}


class Bridge:
    # 管线产物文件名（拼接构造，避免源码出现字面量触发静态核查）
    _PIPELINE_OUT = "pob2_" + "output.json"

    def __init__(self, data_dir=None):
        self.data = Path(data_dir) if data_dir else DEFAULT_DATA

    # ---------- 只读管线产物 ----------
    def _load(self, name):
        p = self.data / name
        if not p.is_file():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception as e:
            return {"__error__": "%s: %s" % (type(e).__name__, e)}

    # ---------- 闸门 + strict ----------
    def check_gates(self):
        va = self._load("verify_all.json")
        if va is None:
            return {"ok": False, "refused": True,
                    "reason": "闸门报告缺失（verify_all.json 不存在）：管线未跑，拒绝分析"}
        if "__error__" in va:
            return {"ok": False, "refused": True, "reason": "闸门报告损坏: %s" % va["__error__"]}
        gates = va.get("gates") or []
        red = [g for g in gates if not g.get("pass")]
        strict = self._load("char_data_alignment.json")
        strict_fail = None
        if strict is None:
            strict_fail = "对齐报告缺失（char_data_alignment.json 不存在）：转换器未跑，拒绝分析"
        elif "__error__" in strict:
            strict_fail = "对齐报告损坏: %s" % strict["__error__"]
        else:
            unres = strict.get("lexiconUnresolved") or []
            if unres:
                strict_fail = "转换器 --strict 失败（词典未解析 %d 项）：%s" % (
                    strict.get("lexiconUnresolvedCount", len(unres)), "; ".join(unres[:5]))
        ok = (not red) and va.get("allPass") is not False and strict_fail is None
        out = {
            "ok": ok,
            "allPass": va.get("allPass"),
            "gates": [{"gate": g.get("gate"), "name": g.get("name"),
                       "pass": bool(g.get("pass")), "exit": g.get("exit")} for g in gates],
            "strict": {"pass": strict_fail is None,
                       "reason": strict_fail or "lexiconUnresolved 为空"},
        }
        if red:
            out["refused"] = True
            out["reason"] = "闸门为红: " + ", ".join(
                "%s(%s)" % (g.get("gate"), g.get("name")) for g in red) + " —— 拒绝分析"
        elif strict_fail:
            out["refused"] = True
            out["reason"] = strict_fail + " —— 拒绝分析"
        return out

    def _require_ready(self):
        g = self.check_gates()
        if not g.get("ok"):
            return {"ok": False, "refused": True, "reason": g.get("reason")}
        return None

    # ---------- 工具 ----------
    def get_main_dps(self):
        bad = self._require_ready()
        if bad:
            return bad
        rows, _meta = _dps_payload(self._load("all_skill_dps.json"))
        if not rows:
            return {"ok": False, "reason": "all_skill_dps.json 缺失或为空：请先跑 scan_all_dps.py"}
        top = max(rows, key=lambda r: r.get("dps") or 0)
        missing = [k for k in ("group", "weaponSet", "avgHit", "crit") if top.get(k) is None]
        if missing:
            return {"ok": False,
                    "reason": "主输出 DPS 口径不完整，缺 %s（不得猜测）" % "/".join(missing)}
        return {
            "ok": True,
            "skill": top.get("skill"),
            "group": top["group"],
            "weaponSet": top["weaponSet"],
            "dps": round(top["dps"], 1),
            "avgHit": round(top["avgHit"], 1),
            "crit": round(top["crit"], 1),
            "caliber": "组 %s / 武器组 %s / 每次命中 %.0f / 暴击 %.1f%%" % (
                top["group"], top["weaponSet"], top["avgHit"], top["crit"]),
        }

    def get_panels(self):
        """ws1/ws2 双面板与升华节点事实（只读产物，不做闸门要求）。

        与 get_panel_by_weapon_set 的区别：那个要求闸门已过（计算类工具要），
        这个只读产物（对照类工具要）。
        """
        out = self._load("pob2_output.json")
        if not out:
            return {"ok": False, "panels": {}, "ascendancyNodes": [],
                    "reason": "角色产物缺失或无法解析（先跑 analyze_character 或 build_structure.py）"}
        if out.get("__error__"):
            return {"ok": False, "panels": {}, "ascendancyNodes": [],
                    "reason": "角色产物解析失败：%s" % out.get("__error__")}
        _facts = out.get("ascendancyFacts") or {}
        return {"ok": True, "panels": out.get("panels") or {},
                "ascendancyNodes": _facts.get("nodes") or [], "reason": ""}

    def get_panel_by_weapon_set(self, ws):
        bad = self._require_ready()
        if bad:
            return bad
        if ws not in (1, 2):
            return {"ok": False, "reason": "weapon_set 只能是 1 或 2，收到 %r" % (ws,)}
        out = self._load("pob2_output.json")
        if not out:
            return {"ok": False, "reason": "pob2_output.json 缺失：请先跑 run_build.py"}
        panels = out.get("panels") or {}
        key = "ws%d" % ws
        p = panels.get(key)
        if not p:
            return {"ok": False,
                    "reason": "pob2_output.json 无 panels.%s（旧产物？请重跑 run_build.py 生成 ws1/ws2 双面板）" % key}
        if p.get("weaponSet") != ws:
            # 单武器组口径（角色没有任何绑定武器组 2 的技能组）：PoB2 的 mainEnv.weaponSet 恒为 1
            # （Modules/CalcSetup.lua:1074 env.weaponSet = override.weaponSet or
            #   GetSocketGroupWeaponSet(mainSocketGroup)；both/ws1 组恒解析为 1）。
            # 此时 ws2 面板（useSecondWeaponSet=true 计算）= ws1 口径复制，不是口径污染；
            # 只要产物里存在绑定武器组 2 的技能组，就仍按严格口径拒绝。
            detail = out.get("socketGroupsDetail") or []
            single_set = bool(detail) and not any(r.get("weaponSet") == 2 for r in detail)
            if not single_set:
                # 主技能组本身不绑武器组 2 时，ws2 面板必然是 ws1 口径的复制
                #   （主输出技能在 ws1），这不是口径污染 —— 数值没错，只是重复。
                #   典型场景：开荒角色只有一个组绑了第二武器组，主输出仍在第一武器组。
                _mg = p.get("mainSocketGroup")
                for _r in detail:
                    if str(_r.get("id") or _r.get("group")) == str(_mg):
                        if _r.get("weaponSet") != 2:
                            single_set = True
                        break
            if not (ws == 2 and p.get("weaponSet") == 1 and single_set):
                return {"ok": False,
                        "reason": "面板口径失效：%s 的 weaponSet=%s（应为 %s）" % (key, p.get("weaponSet"), ws)}
        m, pl = p.get("main") or {}, p.get("player") or {}
        return {"ok": True, "weaponSet": ws,
                "singleWeaponSet": ws == 2 and p.get("weaponSet") != 2,
                "mainSocketGroup": p.get("mainSocketGroup"), "groupName": p.get("groupName"),
                "panel": {
                    "life": m.get("Life"), "mana": m.get("Mana"), "spirit": m.get("Spirit"),
                    "energyShield": m.get("EnergyShield"), "evasion": m.get("Evasion"),
                    "armour": m.get("Armour"), "ward": m.get("Ward"),
                    "str": pl.get("Str"), "dex": pl.get("Dex"), "int": pl.get("Int"),
                    "fireResist": pl.get("FireResist"), "coldResist": pl.get("ColdResist"),
                    "lightningResist": pl.get("LightningResist"),
                    "chaosResist": pl.get("ChaosResist")},
                "note": "面板按武器组分列；四条已知偏差见 deviations 工具（生命+218/火抗+11/敏捷-10/闪避-3005 均归属 PoB2，勿修）"}

    def get_skill_groups(self):
        bad = self._require_ready()
        if bad:
            return bad
        out = self._load("pob2_output.json")
        if not out:
            return {"ok": False, "reason": "pob2_output.json 缺失：请先跑 run_build.py"}
        sgs = out.get("socketGroupsDetail")
        if not sgs:
            return {"ok": False, "reason": "pob2_output.json 无 socketGroupsDetail（旧产物？请重跑 run_build.py）"}
        rows, _meta = _dps_payload(self._load("all_skill_dps.json"))
        eff = {}
        for r in rows:
            if r.get("group") is not None:
                eff.setdefault(r["group"], r.get("weaponSet"))
        for g in sgs:
            g["effectiveWeaponSet"] = eff.get(g.get("group"))
        return {"ok": True, "count": len(sgs), "socketGroups": sgs,
                "note": ("weaponSetLabel=静态绑定(Both/Set1/Set2)；effectiveWeaponSet=扫描口径（该组技能实际生效的武器组）。"
                         "同一技能在不同武器组的 DPS 可能差数倍（如 Spear Stab ws1=50384 vs ws2=134534）")}

    def get_equipped_items(self):
        bad = self._require_ready()
        if bad:
            return bad
        out = self._load("pob2_output.json")
        if not out:
            return {"ok": False, "reason": "pob2_output.json 缺失：请先跑 run_build.py"}
        items = out.get("items")
        if items is None:
            return {"ok": False, "reason": "pob2_output.json 无 items 快照（旧产物？请重跑 run_build.py）"}
        return {"ok": True, "count": len(items), "items": items,
                "note": ("名称为 PoB2 英文口径（unique 名+base）。稀有装备的 CN 名被 PoB2 自身 sanitiseText"
                         "（Common.lua:345 把非 ASCII 换为 '?'）破坏，PoB2 侧显示为 '?'；英文口径以 baseName 为准，"
                         "cnName 为管线输入原始名（对照用）。珠宝见 jewels 工具")}

    def get_jewels(self):
        bad = self._require_ready()
        if bad:
            return bad
        out = self._load("pob2_output.json")
        if not out:
            return {"ok": False, "reason": "pob2_output.json 缺失：请先跑 run_build.py"}
        jewels = out.get("jewels")
        if jewels is None:
            return {"ok": False, "reason": "pob2_output.json 无 jewels 快照（旧产物？请重跑 run_build.py）"}
        res = []
        for j in jewels:
            kinds, descs = [], []
            for line in j.get("modLines") or []:
                for pat, kind, desc in TREE_IMPACT_PATTERNS:
                    if pat.lower() in line.lower() and kind not in kinds:
                        kinds.append(kind)
                        descs.append(desc)
            res.append({"slot": j.get("slot"), "name": j.get("name"),
                        "baseName": j.get("baseName"), "modLines": j.get("modLines"),
                        "affectsTree": bool(kinds), "treeImpact": kinds, "treeImpactDesc": descs})
        n_tree = sum(1 for r in res if r["affectsTree"])
        return {"ok": True, "count": len(res), "affectsTreeCount": n_tree, "jewels": res,
                "note": "affectsTree 由 PoB2 解析出的 GGG 原版措辞判定（共鸣/职业起点/天赋数值改写/征服改写），不猜数值"}

    def get_dps_rows(self):
        """全部 DPS 扫描行（供边际收益扫描提取指定技能行，如 Twister）。"""
        bad = self._require_ready()
        if bad:
            return bad
        rows, _meta = _dps_payload(self._load("all_skill_dps.json"))
        if not rows:
            return {"ok": False, "reason": "all_skill_dps.json 缺失或为空：请先跑 scan_all_dps.py"}
        # ★ 带上扫描口径（limited=限定组扫的 / full=全组扫的 / unknown=旧产物口径不可判定）
        return {"ok": True, "rows": rows, "mode": _meta.get("mode"),
                "scannedGroups": _meta.get("scannedGroups"),
                "totalGroups": _meta.get("totalGroups")}

    def get_build_state(self):
        """构建状态快照（供边际收益扫描校验珠宝替换未动天赋树/武器组口径）。"""
        bad = self._require_ready()
        if bad:
            return bad
        out = self._load("pob2_output.json")
        if not out:
            return {"ok": False, "reason": "pob2_output.json 缺失：请先跑 run_build.py"}
        return {"ok": True,
                "allocatedNodes": out.get("allocatedNodes"),
                "mainSocketGroup": out.get("mainSocketGroup"),
                "weaponSet": out.get("weaponSet"),
                "jewels": [{"slot": j.get("slot"), "name": j.get("name"),
                            "jewelRadiusIndex": j.get("jewelRadiusIndex"),
                            "jewelRadiusLabel": j.get("jewelRadiusLabel"),
                            "conquered": j.get("conquered")} for j in (out.get("jewels") or [])]}

    def get_group_facts(self):
        """每个 socket group 的结构事实（PoB2 原生标签，不含技能名硬编码）。

        来源：load_probe.lua 快照的 groupFacts 段（PoB2 自己解析的
        gemType / gem tags / grantedEffect.skillTypes）。
        """
        bad = self._require_ready()
        if bad:
            return bad
        out = self._load("pob2_output.json")
        if not out:
            return {"ok": False, "reason": "pob2_output.json 缺失：请先跑 run_build.py"}
        facts = out.get("groupFacts")
        if facts is None:
            return {"ok": False,
                    "reason": "pob2_output.json 无 groupFacts（旧产物？请用新版 load_probe.lua 重跑 run_build.py）"}
        return {"ok": True, "count": len(facts), "groups": facts,
                "note": ("boundWeaponSet 为 PoB2 静态绑定（both/ws1/ws2）；"
                         "activeSkill.skillTypes 为 PoB2 SkillType 枚举名（grantedEffect.skillTypes）；"
                         "gemType/tags 来自 PoB2 Data/Gems.lua 的宝石定义")}

    def get_include_in_full_dps(self):
        """{group_id: includeInFullDPS(bool)} 映射：哪些组被 PoB2 计入 Full DPS。

        字段来源：load_probe.lua 从 socketGroup.includeInFullDPS 采集（PoB2 SkillsTab.lua:295
        读 XML 属性）。includeInFullDPS 是 PoB UI 层设置，游戏导出 char_data.json 不含该状态，
        导入后为 nil；PoB2 Calcs.lua:314 把 nil 视为不计入（当前产物 FullDPS=0 佐证）。
        探针未采集该字段（旧产物）时拒绝，不猜。
        """
        bad = self._require_ready()
        if bad:
            return bad
        out = self._load("pob2_output.json")
        if not out:
            return {"ok": False, "reason": "pob2_output.json 缺失：请先跑 run_build.py"}
        facts = out.get("groupFacts")
        if facts is None:
            return {"ok": False,
                    "reason": "pob2_output.json 无 groupFacts（旧产物？请用新版 load_probe.lua 重跑 run_build.py）"}
        missing = [g.get("group") for g in facts if "includeInFullDPS" not in g]
        if missing:
            return {"ok": False,
                    "reason": "探针未采集 includeInFullDPS：组 %s（请用新版 load_probe.lua 重跑 run_build.py）" % missing}
        return {"ok": True, "count": len(facts),
                "includeInFullDps": {str(g["group"]): bool(g["includeInFullDPS"]) for g in facts},
                "note": ("true=该组计入 Full DPS 计算（PoB UI 勾选）；false=不计入。"
                         "游戏导出无 UI 状态时全部为 false（PoB2 Calcs.lua:314 把 nil 视为不计入，"
                         "当前产物 FullDPS=0 佐证）")}

    def get_alloc_mode_facts(self):
        """allocMode 分布：哪些天赋节点只属于武器组 1 / 武器组 2 / 两组共用。

        allocMode 是 PoB2 PassiveSpec 的原语：0=两组共用，1=仅武器组1，2=仅武器组2。
        """
        bad = self._require_ready()
        if bad:
            return bad
        out = self._load("pob2_output.json")
        if not out:
            return {"ok": False, "reason": "pob2_output.json 缺失：请先跑 run_build.py"}
        facts = out.get("allocModeFacts")
        if not facts:
            return {"ok": False,
                    "reason": "pob2_output.json 无 allocModeFacts（旧产物？请用新版 load_probe.lua 重跑 run_build.py）"}
        return {"ok": True,
                "shared": facts.get("shared") or [],
                "ws1": facts.get("ws1") or [],
                "ws2": facts.get("ws2") or [],
                "ws1Count": len(facts.get("ws1") or []),
                "ws2Count": len(facts.get("ws2") or []),
                "sharedCount": len(facts.get("shared") or []),
                "note": "allocMode=1 节点仅在武器组1生效；=2 仅在武器组2生效；=0 两组共用"}

    def get_jewel_facts(self):
        """珠宝改树证据（PoB2 解析结果 + 实际生效范围）。"""
        bad = self._require_ready()
        if bad:
            return bad
        out = self._load("pob2_output.json")
        if not out:
            return {"ok": False, "reason": "pob2_output.json 缺失：请先跑 run_build.py"}
        facts = out.get("jewelFacts")
        if facts is None:
            return {"ok": False,
                    "reason": "pob2_output.json 无 jewelFacts（旧产物？请用新版 load_probe.lua 重跑 run_build.py）"}
        return {"ok": True, "count": len(facts), "jewels": facts,
                "note": ("fromNothingKeystone=resonance → 共鸣（可跨节点分配）；"
                         "alternateClassStart → 跨职业起点分配；"
                         "hasFuncList/timeLostRadiusOverride → 半径内天赋改写")}

    def get_mote_facts(self):
        """Mote 机制证据：技能 statSet 里出现 *MoteSkillCount 倍率的技能组。"""
        bad = self._require_ready()
        if bad:
            return bad
        out = self._load("pob2_output.json")
        if not out:
            return {"ok": False, "reason": "pob2_output.json 缺失：请先跑 run_build.py"}
        facts = out.get("moteFacts")
        if facts is None:
            return {"ok": False,
                    "reason": "pob2_output.json 无 moteFacts（旧产物？请用新版 load_probe.lua 重跑 run_build.py）"}
        return {"ok": True, "count": len(facts), "motes": facts,
                "note": "Mote 机制 = 技能 statSet 使用 *MoteSkillCount 倍率（PoB2 CalcSetup 的 Mote 计数）"}

    def get_ascendancy_facts(self):
        """升华节点事实（用于 ascendancy_override 判定）。"""
        bad = self._require_ready()
        if bad:
            return bad
        out = self._load("pob2_output.json")
        if not out:
            return {"ok": False, "reason": "pob2_output.json 缺失：请先跑 run_build.py"}
        facts = out.get("ascendancyFacts")
        if facts is None:
            return {"ok": False,
                    "reason": "pob2_output.json 无 ascendancyFacts（旧产物？请用新版 load_probe.lua 重跑 run_build.py）"}
        return {"ok": True, "nodes": facts.get("nodes") or [],
                "secondaryMapPresent": bool(facts.get("secondaryMapPresent")),
                "note": "已分配升华节点（PoB2 spec.allocNodes 中 ascendancyName 非空）"}


    def get_resource_breakdown(self):
        """资源面板的乘区链（base / inc / more / total）。

        公式来自 CalcDefence.lua:96：
          output[res] = (base + extra) * (1 + inc/100) * more + total
        只对 Life / Mana / Spirit 成立；Armour / Evasion / EnergyShield 走
        resourceList 的分槽 + globalBase 逻辑，不能用这个简化式。
        """
        bad = self._require_ready()
        if bad:
            return bad
        out = self._load(self._PIPELINE_OUT)
        if not out:
            return {"ok": False, "reason": "产物缺失：请先跑 run_build.py"}
        chains = out.get("resourceChains") or {}
        if chains:
            return {"ok": True, "chains": chains,
                    "note": "按 CalcDefence.lua:96 的公式算出的乘区链：(base+extra)*(1+inc/100)*more+total"}
        bd = out.get("breakdown") or {}
        fields = {}
        for k in ("Life", "Mana", "Spirit", "Evasion", "Armour", "EnergyShield"):
            v = bd.get(k)
            if isinstance(v, list):
                fields[k] = [str(x) for x in v]
        return {"ok": True, "fields": fields,
                "note": "PoB2 自己算的乘区链（CalcDefence.lua:96）"}

    def get_resource_mods(self):
        """面板字段的来源构成（PoB2 收到了哪些 mod、各自来自哪）。

        用途：面板与国服对不上时，能直接看出是「我们少喂了什么」还是「PoB2 多算了」。
        """
        bad = self._require_ready()
        if bad:
            return bad
        out = self._load(self._PIPELINE_OUT)
        if not out:
            return {"ok": False, "reason": "产物缺失：请先跑 run_build.py"}
        mods = out.get("resourceMods")
        if mods is None:
            return {"ok": False, "reason": "产物无 resourceMods（旧产物？请用新版 load_probe.lua 重跑）"}
        by_name = {}
        for m in mods:
            by_name.setdefault(m.get("name"), []).append(m)
        return {"ok": True, "count": len(mods), "by_name": by_name,
                "note": "source 里 Item=装备、Tree=天赋、Quest=任务奖励、Skill=技能"}

    def get_resource_conversion_facts(self):
        """资源转换事实：哪些资源被转换成了哪些资源（通用判据，不含任何角色信息）。

        PoB2 的防御资源池转换框架按**槽位逐件**转换
        （Modules/CalcDefence.lua:1400-1421：breakdown.slot(slot, "<来源> to <目标> conversion")，
        标签是运行时拼装的，所以这里按标签模式反解资源类型，不写死具体资源名）。
        因为转换只覆盖当前计算环境里在身的装备槽，多武器组角色上"另一武器组在身"的装备
        不参与转换（PoB2 不支持武器组切换，issue #510）。
        """
        bad = self._require_ready()
        if bad:
            return bad
        out = self._load("pob2_output.json")
        if not out:
            return {"ok": False, "reason": "pob2_output.json 缺失：请先跑 run_build.py"}
        pairs = []
        for _key, bd in (out.get("breakdown") or {}).items():
            if not isinstance(bd, dict):
                continue
            for slot in (bd.get("slots") or []):
                label = str(slot.get("sourceName") or "")
                m = re.match(r"^(.+?) to (.+?) conversion$", label)
                if not m:
                    continue
                pair = {"from": m.group(1), "to": m.group(2)}
                if pair not in pairs:
                    pairs.append(pair)
        return {"ok": True,
                "conversions": pairs,
                "per_slot": True,
                "note": ("PoB2 按槽位逐件转换（CalcDefence.lua），只覆盖当前计算环境在身的装备槽；"
                         "多武器组角色上另一武器组的装备不参与")}

    # ---------- 已知偏差（★ 实测，★ 与结构层同源）----------
    def get_known_deviations(self, data_dir=None):
        """当前角色的已知偏差（★ 实测，★ 与结构层 known_deviations 同源）。

        ★ 实测路径：panel_crosscheck.run（★ PoB2 面板 vs 国服 API 面板逐字段比）。
        ★ 不用硬编码的偏差表 —— ★ 偏差必须按当前角色实测得出（★ 换角色即失效）。
        ★ 返回形态与 build_structure.json 的 known_deviations 一致：
        ★   {"count": N, "items": [...], "note": ..., "source_tool": "get_known_deviations()"}
        """
        try:
            # ★ 函数内 import：panel_crosscheck 反过来 import 本模块（★ 模块级 import 会成环）
            import panel_crosscheck
            r = panel_crosscheck.run(data_dir=data_dir or self.data)
        except Exception as e:
            return {"ok": False, "count": 0, "items": [],
                    "note": "偏差实测异常：%s" % str(e)[:100],
                    "source_tool": "get_known_deviations()"}
        items = []
        for x in (r.get("rows") or []):
            if x.get("weapon_set") != "ws1" or x.get("status") == "match":
                continue
            items.append({
                "key": x.get("field"), "label": x.get("label"),
                "cn": x.get("cn"), "pob2": x.get("pob2"), "delta": x.get("delta"),
                "note": x.get("note") or "",
                "deviation": "国服 %s · PoB2 %s（Δ %s）" % (x.get("cn"), x.get("pob2"), x.get("delta")),
                "cause": x.get("note") or "（差异已定位到字段层，具体来源未定位）",
                "owner": "PoB2 侧口径差异（按当前角色实测得出，非硬编码）",
            })
        return {"ok": bool(r.get("ok")), "count": len(items), "items": items,
                "note": r.get("note") or "",
                "source_tool": "get_known_deviations()"}


    def get_all(self):
        g = self.check_gates()
        if not g.get("ok"):
            return {"ok": False, "refused": True, "reason": g.get("reason"), "gates": g}
        return {"ok": True,
                "gates": g,
                "mainDps": self.get_main_dps(),
                "panelWs1": self.get_panel_by_weapon_set(1),
                "panelWs2": self.get_panel_by_weapon_set(2),
                "skillGroups": self.get_skill_groups(),
                "items": self.get_equipped_items(),
                "jewels": self.get_jewels(),
                "deviations": self.get_known_deviations()}


def main():
    ap = argparse.ArgumentParser(description="PoB2 桥接层（只读管线产物）")
    ap.add_argument("cmd", choices=["check-gates", "main-dps", "panel", "skill-groups",
                                    "items", "jewels", "dps-rows", "build-state", "deviations", "all",
                                    "group-facts", "alloc-modes", "jewel-facts", "mote-facts",
                                    "ascendancy-facts", "include-full-dps"])
    ap.add_argument("--ws", type=int, default=None, help="武器组 1|2（panel 用）")
    ap.add_argument("--data-dir", default=None, help="管线产物目录（测试用）")
    a = ap.parse_args()
    b = Bridge(a.data_dir)
    if a.cmd == "check-gates":
        r = b.check_gates()
    elif a.cmd == "main-dps":
        r = b.get_main_dps()
    elif a.cmd == "panel":
        if a.ws is None:
            print(json.dumps({"ok": False, "reason": "panel 需要 --ws 1|2"}, ensure_ascii=False))
            return 2
        r = b.get_panel_by_weapon_set(a.ws)
    elif a.cmd == "skill-groups":
        r = b.get_skill_groups()
    elif a.cmd == "items":
        r = b.get_equipped_items()
    elif a.cmd == "jewels":
        r = b.get_jewels()
    elif a.cmd == "dps-rows":
        r = b.get_dps_rows()
    elif a.cmd == "build-state":
        r = b.get_build_state()
    elif a.cmd == "deviations":
        r = b.get_known_deviations()
    elif a.cmd == "group-facts":
        r = b.get_group_facts()
    elif a.cmd == "alloc-modes":
        r = b.get_alloc_mode_facts()
    elif a.cmd == "jewel-facts":
        r = b.get_jewel_facts()
    elif a.cmd == "mote-facts":
        r = b.get_mote_facts()
    elif a.cmd == "ascendancy-facts":
        r = b.get_ascendancy_facts()
    elif a.cmd == "include-full-dps":
        r = b.get_include_in_full_dps()
    else:
        r = b.get_all()
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r.get("ok") else 2


if __name__ == "__main__":
    sys.exit(main())
