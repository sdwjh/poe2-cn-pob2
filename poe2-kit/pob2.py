#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""端到端改进清单：一句话输入技能，输出「该买什么 / 该换什么 / 预期涨多少」。

★ 入口只有技能 ID / 名称（★ 中文名与技能 ID 都可解析），★ 不认具体技能。

管线：

  技能 -> 标签集 -> 伤害口径 -> 词条族 -> 部位天花板对照 -> 建议清单（★ 按离天花板的
  ΔDPS 上界排序）-> 生存线缺口 -> 市场搜索锚 -> 机读 json + 可读 md

★ 换装语义（replace）与补词条语义（add）分开给：
  ★ replace：★ 整件换成带目标族的天花板组合（★ 会丢掉现役装备的其他词缀），
  ★ add：★ 在现有基底上补一条目标族的词缀（★ 保留现有词缀价值）。

用法：
  python poe2-kit/pob2.py improve --skill "<技能名或技能 ID>"

其它子命令：
  python poe2-kit/pob2.py gap      --skill <技能>      缺口表
  python poe2-kit/pob2.py ceiling  --skill <技能>      天花板对照
  python poe2-kit/pob2.py market   --skill <技能>      市场搜索计划
  python poe2-kit/pob2.py supports --skill <技能>      辅助石枚举
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

DEFAULT_ROLE = "poe2-cn-wegame-1.0"


def _role_dir(data_dir=None):
    """角色产物目录（★ 没给就用默认角色的，★ 换角色只要换这个参数）。"""
    if data_dir:
        return Path(data_dir).resolve()
    _env = os.environ.get("POE2_ROLE_DIR")
    if _env:
        return Path(_env).resolve()
    return (HERE / "data" / "roles" / DEFAULT_ROLE).resolve()


def _resolve_skill(ref, role_dir):
    """目标技能定位：★ 只用技能 ID / 名称，★ 定位不到就走澄清（★ 不猜 BD）。"""
    import affix_families as af
    _st = af.skill_tags(ref)
    if _st.get("ok"):
        return _st, None
    if ref:
        # 显式给了但定位不到 -> 走澄清（★ 不猜 BD）
        return _st, ("目标技能没定位到：%s。★ 目标未定位，★ 请给一个技能 ID 或名称。" % ref)
    # ★ 没给技能时用结构层的主输出技能（★ 这是「当前角色的主输出」，★ 不是猜意图）
    try:
        _s = json.loads((role_dir / "build_structure.json").read_text(encoding="utf-8"))
        _main = (_s.get("main_damage_skill") or {}).get("skill_name")
        if _main:
            _st2 = af.skill_tags(_main)
            if _st2.get("ok"):
                _st2["resolvedFrom"] = "structure.main_damage_skill"
                return _st2, None
    except Exception:
        pass
    return _st, ("目标技能没定位到：%s。★ 目标未定位，★ 请给一个技能 ID 或名称。" % (ref or "（未给）"))


def _add_mode_value(slots):
    """★ 补词条语义：★ 在现有装备上补一条目标族词缀，★ 预期 ΔDPS 由实测给出。"""
    return None


def _base_implicit_hints(char, slot):
    """现有装备基底隐含的价值（★ 换装会丢，★ 所以要提示）。

    例：Unset Ring 的隐含是「多一个技能槽」，★ 整件换掉等于把这个槽也换没了。
    """
    for _e in (char or {}).get("equipment") or []:
        if str(_e.get("inventoryId")) != str(slot):
            continue
        _out = []
        for _m in (_e.get("implicitMods") or []):
            _d = _m.get("description") if isinstance(_m, dict) else None
            if _d:
                _out.append(str(_d))
        return _out
    return []


def _hidden_loss_note(char, slot, base):
    """整件换装的隐性损失提示。"""
    _imps = _base_implicit_hints(char, slot)
    if not _imps:
        return ""
    return ("整件换会丢掉基底隐含：%s" % "、".join(_imps))


def _build_add_variant(char, slot, extra_affix):
    """★ add 语义变体：★ 复制现有装备，★ 保留原有词缀，★ 再补一条目标族词缀。

    ★ 与 replace 的区别就在这里：★ replace 换整件（★ 丢现役词缀），
    ★ add 只加一条（★ 保留现役词缀价值）。
    """
    _chars = json.loads(json.dumps(char))
    for _e in _chars.get("equipment") or []:
        if str(_e.get("inventoryId")) != str(slot):
            continue
        _mods = list(_e.get("explicitMods") or [])
        _mods.append({"description": extra_affix, "flags": {}})
        _e["explicitMods"] = _mods
        break
    return _chars


def measure_add_semantics(dd, char, slots, top_n=3):
    """★ add 语义实测：★ 在现有装备上补一条目标族的词缀，★ 测 ΔDPS 与 Δ生存。

    ★ 与 replace 语义的区别：★ add 保留现役装备的其它词缀，★ 所以通常比整件换好。
    ★ 每个部位只测前 top_n 条建议（★ 枚举阶段不逐条跑 PoB2）。
    """
    import gap_closure as gc
    import affix_index as ai
    _base_dps = None
    _base_surv = None
    _done = 0
    for _s in slots:
        _slot = _s.get("slot")
        _base = _s.get("base")
        _miss = [r for r in (_s.get("recommendations") or []) if r.get("mode") == "add"][:top_n]
        if not _miss or not _base:
            continue
        if _base_dps is None:
            try:
                _b = gc.baseline(Path(dd).resolve())
                _base_dps = _b.get("dps")
                _base_surv = (((_b.get("survival") or {}).get("ws1") or {}).get("score"))
            except Exception:
                _base_dps = None
        for _r in _miss:
            _fid = _r.get("family")
            _aff = ai.family_affix(_base, _fid, set())
            if not _aff:
                continue
            _vc = _build_add_variant(char, _slot, _aff)
            _res = gc.measure(dd, _vc, "addsem_%s_%s" % (_slot, _fid))
            if not _res.get("ok"):
                _r["addReason"] = str(_res.get("reason"))[:140]
                continue
            _dps = _res.get("dps")
            _sv = (((_res.get("survival") or {}).get("ws1") or {}).get("score"))
            _r["addAffix"] = _aff
            _r["addDps"] = _dps
            _r["addSurvival"] = _sv
            _r["expectedDeltaDps"] = (round(_dps - _base_dps, 1)
                                      if (_dps is not None and _base_dps is not None) else None)
            _r["expectedDeltaSurvival"] = (round(_sv - _base_surv, 1)
                                        if (_sv is not None and _base_surv is not None) else None)
            _r["addMeasured"] = True
            _done += 1
    return _done


def pob2_imported_slots(role_dir):
    """PoB2 实际导入了哪些装备槽（用来标注「该部位 PoB2 未导入」）。

    判据：PoB2 导入的物品 name 形如「基底名, 基底名」，
    所以拿它跟 char_data 的 baseType 比，★ 能判断这个部位到底进没进 PoB2。
    """
    _out = {"imported": [], "missing": [], "note": ""}
    try:
        _po = json.loads((Path(role_dir) / "pob2_output.json").read_text(encoding="utf-8"))
    except Exception:
        return _out
    _bases = set()
    for _it in (_po.get("items") or []):
        if not isinstance(_it, dict):
            continue
        _nm = str(_it.get("name") or "")
        if _nm:
            # PoB2 的 title 形态是「名字, 基底名」，★ 所以每一段都可能是基底名
            for _part in _nm.split(","):
                if _part.strip():
                    _bases.add(_part.strip())
        _bt = _it.get("baseType")
        if _bt:
            _bases.add(str(_bt).strip())
    _char = json.loads((Path(role_dir) / "char_data.json").read_text(encoding="utf-8"))
    for _e in _char.get("equipment") or []:
        _slot = str(_e.get("inventoryId") or "")
        if not _slot or _slot == "PassiveJewels":
            continue
        _base = str(_e.get("baseType") or "")
        _name = str(_e.get("name") or "")
        if _base and _base in _bases:
            _out["imported"].append(_slot)
            continue
        if _name and _base and _base not in _name:
            _why = "char_data 的 name 与基底不一致，PoB2 按 name 匹配基底，所以这个部位导不进去"
        else:
            _why = "PoB2 的 items 里没有这个基底"
        _out["missing"].append({"slot": _slot, "base": _base, "name": _name, "reason": _why})
    if _out["missing"]:
        _out["note"] = ("有 %d 个部位 PoB2 没导入：%s（天花板与对照对这些部位不可用）"
                        % (len(_out["missing"]),
                           "、".join(m["slot"] for m in _out["missing"])))
    return _out


def build_recommendations(slot_key, slot_data, char, verify_row, base_dps, top_add=5):
    """一个部位的建议清单（★ 按离天花板的 ΔDPS 上界排序）。

    每条建议区分两种语义：
      add：★ 在现有基底上补这条族的词缀（★ 保留现有词缀价值），
      replace：★ 整件换成带这条族的天花板组合（★ 会丢现役的其他词缀）。
    """
    _line = slot_data.get("line") or "output"
    _slot = slot_key.split("|", 1)[-1]
    _cur = slot_data.get("current") or {}
    _ceil = slot_data.get("ceiling") or {}
    _anchors = slot_data.get("marketAnchors") or []
    _recs = []
    _gapdps = (verify_row or {}).get("deltaDps")
    # ★ 缺的核心族：★ 这是最该补的
    for _m in (_cur.get("missing") or []):
        _fid = _m.get("family")
        _anc = next((a for a in _anchors if a.get("family") == _fid), None)
        _recs.append({
            "line": _line, "slot": _slot, "base": slot_data.get("base"),
            "family": _fid, "familyName": _m.get("name_cn"),
            "slotKind": _m.get("slot"),
            "mode": "add",
            "action": "在现有 %s 上补一条 %s" % (slot_data.get("base"), _m.get("name_cn")),
            "suggestedTier": (_anc or {}).get("suggestedTier"),
            "tierHint": (_anc or {}).get("tierHint"),
            "ceilingTier": (_anc or {}).get("ceilingTier"),
            "rare": (_anc or {}).get("rare"),
            "expectedDeltaDps": None,
            "note": "add 语义：保留现役词缀价值",
        })
    # ★ 整件换（天花板组合）：★ 预期 ΔDPS 就是实测的天花板差值
    # ★ 整件换（天花板组合）：★ 预期 ΔDPS 就是实测的天花板差值
    if _gapdps is not None:
        _ceil_names = "、".join(x.get("name_cn") or ""
                                for x in ((_ceil.get("prefix") or []) + (_ceil.get("suffix") or [])))
        _recs.append({
            "line": _line, "slot": _slot, "base": slot_data.get("base"),
            "family": None, "familyName": "整件换上天花板组合",
            "mode": "replace",
            "action": "把 %s 换成带 %s 的天花板组合" % (slot_data.get("base"), _ceil_names),
            "expectedDeltaDps": _gapdps,
            "expectedDeltaSurvival": (verify_row or {}).get("deltaSurvival"),
            "note": "replace 语义：整件换，%s" % (_hidden_loss_note(char, _slot, slot_data.get("base"))
                                          or "会丢掉现役装备的其他词缀"),
        })
    # ★ 排序：★ 先按天花板 ΔDPS 上界，★ 再按是否缺核心族
    _recs.sort(key=lambda r: (-(r.get("expectedDeltaDps") if r.get("expectedDeltaDps") is not None else -1e9),
                            0 if r.get("mode") == "replace" else 1))
    return _recs




def _skill_index_of(char, slot):
    """slot -> char_data skills index"""
    for _i, _sk in enumerate(char.get("skills") or []):
        if slot and str(slot) in str(_sk.get("typeLine") or ""):
            return _i
    return None


def build_combo_recommendations(dd, char, table, top_slots=5, top_combos=3, base_dps=None, only_output=True, skill_ref=None):
    """组合级建议：★ 每个部位的最优词缀组合 + 当前装备逐条对照。

    ★ 成本控制：★ 只对「天花板 ΔDPS 上界」最高的 top_slots 个部位做组合实测，
    ★ 其余部位只给组合与对照（★ 不喂 PoB2）。

    返回 {
      "slots": {部位: {combos, currentRows, recommendation, marketAnchors}},
      "measured": N, "elapsedSeconds": X
    }
    """
    import time as _t
    import slot_combo as sco
    import support_weight as sw
    import gap_closure as gc
    import marginal_scan as ms
    _t0 = _t.time()
    _ceilings = table.get("ceilings") or {}
    _vslots = (table.get("ceilingVerify") or {}).get("slots") or {}
    # ★ 先算所有部位的组合（★ 纯静态，★ 不喂 PoB2）
    _per_slot = {}
    for _key, _sd in sorted(_ceilings.items()):
        _line = _sd.get("line") or _key.split("|", 1)[0]
        if only_output and _line != "output":
            continue
        _slot = _key.split("|", 1)[-1]
        _base = _sd.get("base")
        if not _base:
            continue
        _fams = ((table.get("lines") or {}).get(_line) or {}).get("families") or []
        _prof = sw.damage_profile(char, None, dd, pob2_group=_sd.get("pob2Group"), skill_ref=skill_ref)
        _pre = sco.prescreen(_base, _fams, _prof)
        _combos, _n1, _n2 = sco.enumerate_combos(_pre["prefix"], _pre["suffix"])
        _two = sco.pick_two_tiers(_combos)
        _item = None
        for _e in (char.get("equipment") or []):
            if str(_e.get("inventoryId")) == str(_slot):
                _item = _e
                break
        _rows = sco.split_current(_item, _fams, pool=_pre)
        _per_slot[_key] = {
            "line": _line, "slot": _slot, "base": _base,
            "kind": _sd.get("kind"),
            "prescreen": {"prefix": _pre["prefix"], "suffix": _pre["suffix"],
                          "blind": _pre["blind"]},
            "comboCounts": {"prefix": _n1, "suffix": _n2, "feasible": len(_combos)},
            "combos": _two,
            "currentRows": _rows,
            "gapDpsUpperBound": (_vslots.get(_key) or {}).get("deltaDps"),
        }
    # ★ 选 top_slots 个部位做组合实测（★ 按天花板 ΔDPS 上界排序）
    _ranked = sorted(_per_slot.items(),
                     key=lambda kv: (-(kv[1].get("gapDpsUpperBound")
                                      if kv[1].get("gapDpsUpperBound") is not None else -1e9),
                                     kv[0]))
    _measured = 0
    for _key, _d in _ranked[:top_slots]:
        _base = _d.get("base")
        _slot = _d.get("slot")
        _item = None
        for _e in (char.get("equipment") or []):
            if str(_e.get("inventoryId")) == str(_slot):
                _item = _e
                break
        if not _item:
            continue
        _cur_texts = []
        for _k in ("explicitMods", "implicitMods"):
            for _m in (_item.get(_k) or []):
                _dd = _m.get("description") if isinstance(_m, dict) else None
                if _dd:
                    _cur_texts.append(str(_dd))
        _results = []
        for _ci, _combo in enumerate((_d.get("combos") or {}).get("theoretical") and
                                   _all_combos(_d)[:top_combos] or []):
            _vc = _combo_variant(char, _slot, _cur_texts, _combo)
            if _vc is None:
                continue
            _res = gc.measure(dd, _vc, "combo_%s_%d" % (_slot, _ci))
            _measured += 1
            if not _res.get("ok"):
                _results.append({"combo": _combo, "error": str(_res.get("reason"))[:120]})
                continue
            _dps = _res.get("dps")
            _sv = (((_res.get("survival") or {}).get("ws1") or {}).get("score"))
            _results.append({
                "combo": _combo, "dps": _dps, "survival": _sv,
                "deltaDps": (round(_dps - base_dps, 1)
                             if (_dps is not None and base_dps is not None) else None),
                "deltaSurvival": _sv,
            })
        _d["comboMeasured"] = _results
    # ★ 组装每部位的结论
    _out = {}
    for _key, _d in _per_slot.items():
        _best = None
        for _r in _d.get("comboMeasured") or []:
            if _r.get("deltaDps") is None:
                continue
            if _best is None or _r["deltaDps"] > (_best.get("deltaDps") or -1e9):
                _best = _r
        _keep = [r for r in _d.get("currentRows") or [] if r.get("role") in ("该留", "基底隐含")]
        _swap = [r for r in _d.get("currentRows") or [] if r.get("role") in ("可换", "废词缀")]
        _d["keep"] = _keep
        _d["swapOut"] = _swap
        _d["bestMeasured"] = _best
        _d["marketAnchors"] = (sco.combo_anchor((_best or {}).get("combo")
                                                  or (_d.get("combos") or {}).get("theoretical")
                                                  or {"prefix": [], "suffix": []}))
        _out[_key] = _d
    return {"slots": _out, "measured": _measured,
            "elapsedSeconds": round(_t.time() - _t0, 2),
            "topSlotsMeasured": [k for k, _ in _ranked[:top_slots]],
            "baseDps": base_dps}


def _all_combos(slot_data):
    """该部位的可行组合（★ 重新枚举，★ 供实测用）。"""
    import slot_combo as sco
    _pre = slot_data.get("prescreen") or {}
    _combos, _n1, _n2 = sco.enumerate_combos(_pre.get("prefix") or [], _pre.get("suffix") or [])
    return _combos


def _combo_variant(char, slot, current_texts, combo):
    """造一个「换成该组合」的构筑变体。"""
    _chars = json.loads(json.dumps(char))
    for _e in _chars.get("equipment") or []:
        if str(_e.get("inventoryId")) != str(slot):
            continue
        _mods = []
        for _t in current_texts:
            _mods.append({"description": _t, "flags": {}})
        for _it in list(combo.get("prefix") or []) + list(combo.get("suffix") or []):
            _mods.append({"description": sc_concrete(_it.get("text")), "flags": {}})
        _e["explicitMods"] = _mods
        break
    return _chars


def sc_concrete(text):
    """词缀模板的区间落成具体值（★ PoB2 的物品文本要具体数字）。"""
    import re as _re
    return _re.sub(r"\((\d+)-(\d+)\)", lambda m: m.group(2), str(text or ""))

def build_improve_report(ref, role_dir=None, verify=True, top_add=5, only_slots=None, add_measure=0, combo_measure=0, combo_slots=5):
    """端到端改进清单（★ 核心）。

    返回 {
      skill, damageProfiles, families, slots（每部位当前 vs 天花板 + 建议）,
      survivalGaps, marketQueries, cost, notes
    }
    """
    import affix_families as af
    import slot_gap as sg
    import slot_ceiling as sc
    import gap_market as gm
    _t0 = time.time()
    _dd = _role_dir(role_dir)
    _char = json.loads((_dd / "char_data.json").read_text(encoding="utf-8"))
    _st, _err = _resolve_skill(ref, _dd)
    if _err:
        return {"ok": False, "reason": _err, "clarification": True}
    _ref = _st.get("id") or _st.get("name")
    _table = sg.build_gap_table(_char, _ref)
    if not _table.get("ok"):
        return {"ok": False, "reason": _table.get("reason"), "clarification": True}
    _verify = {}
    _cost = {"pob2Calls": 0, "elapsedSeconds": 0,
             "path": "none（未验证）"}
    if verify:
        _verify = sc.verify_all(_dd, _char, _table, only_slots=only_slots)
        _cost = {"pob2Calls": _verify.get("pob2Calls") or 0,
                 "elapsedSeconds": _verify.get("elapsedSeconds") or 0,
                 "path": _verify.get("path") or ""}
    _ceilings = _table.get("ceilings") or {}
    _vslots = _verify.get("slots") or {}
    _slots = []
    for _key in sorted(_ceilings):
        _sd = _ceilings[_key]
        _line = _sd.get("line") or _key.split("|", 1)[0]
        if _line not in ("output", "survival"):
            continue
        _recs = build_recommendations(_key, _sd, _char, _vslots.get(_key),
                                      _verify.get("baseDps"), top_add)
        _slots.append({
            "key": _key, "line": _line, "slot": _key.split("|", 1)[-1],
            "kind": _sd.get("kind"), "base": _sd.get("base"), "item": _sd.get("item"),
            "current": _sd.get("current") or {},
            "ceiling": _sd.get("ceiling") or {},
            "marketAnchors": _sd.get("marketAnchors") or [],
            "gapDpsUpperBound": (_vslots.get(_key) or {}).get("deltaDps"),
            "gapSurvivalUpperBound": (_vslots.get(_key) or {}).get("deltaSurvival"),
            "recommendations": _recs,
        })
    # ★ 生存线缺口：★ 抗性 / 生命 / 回复
    _combos = {}
    if combo_measure:
        _combos = build_combo_recommendations(_dd, _char, _table,
                                         top_slots=combo_slots, top_combos=3,
                                         base_dps=_verify.get("baseDps"), skill_ref=_ref)
        _cost["comboCalls"] = _combos.get("measured")
        _cost["comboSeconds"] = _combos.get("elapsedSeconds")
    if add_measure:
        _add_n = measure_add_semantics(_dd, _char, _slots, top_n=add_measure)
        _cost["addSemanticCalls"] = _add_n
    _surv = []
    for _s in _slots:
        if _s["line"] != "survival":
            continue
        _cur = _s.get("current") or {}
        for _m in (_cur.get("missing") or []):
            _surv.append({"slot": _s["slot"], "base": _s.get("base"),
                          "family": _m.get("family"), "familyName": _m.get("name_cn"),
                          "slotKind": _m.get("slot"),
                          "gapSurvivalUpperBound": _s.get("gapSurvivalUpperBound")})
    # 市场锚升级为组合级：用组合建议的核心族去搜，并按 DPS 上界收窄计划
    _queries = gm.queries(_table, limit_per_family=1)
    if _combos:
        _qslots = _combos.get("slots") or {}
        _srt = sorted(_qslots.items(),
                      key=lambda kv: (-(kv[1].get("gapDpsUpperBound")
                                       if kv[1].get("gapDpsUpperBound") is not None else -1e9), kv[0]))
        _top = _srt[:max(3, len(_srt) // 3)]
        _want = set(str(kv[0]).split("|", 1)[-1] for kv in _top)
        _keep = set()
        for _k, _cd in _top:
            for _a in (_cd.get("marketAnchors") or []):
                if _a.get("family"):
                    _keep.add(_a.get("family"))
        _queries = [q for q in _queries
                    if q.get("family") in _keep and str(q.get("slot")) in _want]
    _profiles = af.damage_profiles_for(_ref)
    _out = {
        "schema_version": "1.0",
        "ok": True,
        "skill": {
            "ref": ref, "id": _st.get("id"), "name": _st.get("name"),
            "tags": _st.get("tags"), "rawTags": _st.get("raw_tags"),
            "tagSource": _st.get("tagSource") or "native",
            "resolvedFrom": _st.get("resolvedFrom"),
        },
        "damageProfiles": _profiles.get("profiles") or [],
        "families": {
            "output": (_table.get("lines") or {}).get("output", {}).get("families") or [],
            "survival": (_table.get("lines") or {}).get("survival", {}).get("families") or [],
        },
        "slots": _slots,
        "survivalGaps": _surv,
        "combos": _combos,
        "pob2Imported": pob2_imported_slots(_dd),
        "marketQueries": _queries,
        "baseDps": _verify.get("baseDps"),
        "baseSurvival": _verify.get("baseSurvival"),
        "cost": _cost,
        "totalSeconds": round(time.time() - _t0, 2),
    }
    return _out


def render_report_md(rep):
    """可读渲染：★ 人类能直接看懂的「该换什么、涨多少」。"""
    if not rep.get("ok"):
        return "目标未定位：%s" % rep.get("reason")
    L = []
    A = L.append
    _sk = rep.get("skill") or {}
    A("# 改进清单：%s" % (_sk.get("name") or _sk.get("id") or _sk.get("ref")))
    A("")
    A("| 项 | 值 |")
    A("|---|---|")
    A("| 技能 ID | %s |" % (_sk.get("id") or "-"))
    A("| 标签集 | %s |" % ("、".join(_sk.get("tags") or [])))
    A("| 口径来源 | %s |" % ("原生标签" if _sk.get("tagSource") == "native" else "推断口径（非 PoB2 原生标签）"))
    A("| 主输出 DPS | %s |" % rep.get("baseDps"))
    A("| 生存评分(ws1) | %s |" % rep.get("baseSurvival"))
    A("| PoB2 调用 | %s 次 / %s 秒 |" % ((rep.get("cost") or {}).get("pob2Calls"),
                                       (rep.get("cost") or {}).get("elapsedSeconds")))
    A("| 总耗时 | %s 秒 |" % rep.get("totalSeconds"))
    A("")
    A("## 一、这个技能该吃的词条族")
    A("")
    for _p in rep.get("damageProfiles") or []:
        A("### %s（要求标签：%s）" % (_p.get("name_cn"), " + ".join(_p.get("tags") or [])))
        A("")
        A("| 前缀族 | 后缀族 |")
        A("|---|---|")
        A("| %s | %s |" % ("、".join(_p.get("prefix") or []) or "-",
                           "、".join(_p.get("suffix") or []) or "-"))
    A("")
    _imp = rep.get("pob2Imported") or {}
    if _imp.get("missing"):
        A("")
        A("### PoB2 未导入的部位")
        A("")
        for _m in _imp.get("missing") or []:
            A("- %s（基底 %s）：%s" % (_m.get("slot"), _m.get("base") or "-", _m.get("reason") or ""))
        A("")
        A("这些部位的天花板与对照不可用（不是算法缺口，是 PoB2 侧没导进去）")
        A("")
    A("## 二、建议清单（按离天花板的 ΔDPS 上界排序）")
    A("")
    _rows = []
    for _s in rep.get("slots") or []:
        for _r in _s.get("recommendations") or []:
            _rows.append((_s, _r))
    _rows.sort(key=lambda x: (-(x[1].get("expectedDeltaDps")
                               if x[1].get("expectedDeltaDps") is not None else -1e9),
                              x[0]["line"], x[0]["slot"]))
    A("| 线 | 部位 | 语义 | 该做什么 | 族 | 建议档位 | 预期 ΔDPS | 预期 Δ生存 | 说明 |")
    A("|---|---|---|---|---|---|---|---|---|")
    for _s, _r in _rows:
        A("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            "输出" if _s["line"] == "output" else "生存",
            _s["slot"],
            "整件换" if _r.get("mode") == "replace" else "补词条",
            _r.get("action") or "",
            _r.get("familyName") or "-",
            _r.get("suggestedTier") or _r.get("ceilingTier") or "-",
            _r.get("expectedDeltaDps") if _r.get("expectedDeltaDps") is not None else "-",
            _r.get("expectedDeltaSurvival") if _r.get("expectedDeltaSurvival") is not None else "-",
            _r.get("note") or ""))
    A("")
    A("## 三、每个部位的当前 vs 天花板")
    A("")
    for _line in ("output", "survival"):
        _ls = [s for s in (rep.get("slots") or []) if s["line"] == _line]
        if not _ls:
            continue
        A("### %s" % ("输出线" if _line == "output" else "生存线"))
        A("")
        A("| 部位 | 基底 | 天花板前缀 | 天花板后缀 | 已覆盖 | 缺核心族 | 档差 | 无关占位 | ΔDPS 上界 | Δ生存上界 |")
        A("|---|---|---|---|---|---|---|---|---|---|")
        for _s in _ls:
            _c = _s.get("current") or {}
            _ce = _s.get("ceiling") or {}
            _pre = "、".join("%s %s%s" % (x.get("name_cn"), x.get("tier"),
                             "（稀）" if x.get("rare") else "")
                             for x in (_ce.get("prefix") or [])) or "-"
            _suf = "、".join("%s %s%s" % (x.get("name_cn"), x.get("tier"),
                             "（稀）" if x.get("rare") else "")
                             for x in (_ce.get("suffix") or [])) or "-"
            _cov = "、".join("%s(%s→%s)" % (x.get("name_cn"), x.get("currentTier") or "-",
                                           x.get("ceilingTier") or "-")
                             for x in (_c.get("covered") or [])) or "-"
            _mis = "、".join("%s(%s)" % (x.get("name_cn"), x.get("slot"))
                             for x in (_c.get("missing") or [])) or "-"
            _gap = "、".join("%s 差 %s 档" % (x.get("name_cn"), x.get("tierGap"))
                             for x in (_c.get("tierGap") or [])) or "-"
            _un = "、".join(x.get("family") for x in (_c.get("unrelated") or [])) or "-"
            A("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                _s["slot"], _s.get("base") or "-", _pre, _suf, _cov, _mis, _gap, _un,
                _s.get("gapDpsUpperBound") if _s.get("gapDpsUpperBound") is not None else "-",
                _s.get("gapSurvivalUpperBound") if _s.get("gapSurvivalUpperBound") is not None else "-"))
        A("")
    A("## 四、生存线缺口")
    A("")
    _sg = rep.get("survivalGaps") or []
    if _sg:
        A("| 部位 | 基底 | 缺 | 族 | 部位类型 | 该部位的 Δ生存上界 |")
        A("|---|---|---|---|---|---|")
        for _g in _sg:
            A("| %s | %s | %s | %s | %s | %s |" % (
                _g.get("slot"), _g.get("base") or "-", _g.get("familyName"),
                _g.get("family"), _g.get("slotKind") or "-",
                _g.get("gapSurvivalUpperBound") if _g.get("gapSurvivalUpperBound") is not None else "-"))
    else:
        A("（没有生存线缺口）")
    A("")
    A("## 五、市场搜索锚")
    A("")
    A("| 部位 | 词条族 | 建议档位 | 市场 stat 过滤 | 类目 | 来源 |")
    A("|---|---|---|---|---|---|")
    for _q in (rep.get("marketQueries") or [])[:18]:
        A("| %s | %s | %s | %s | %s | %s |" % (
            _q.get("slot"), _q.get("family_name"), _q.get("tierHint") or "-",
            _q.get("stat_cn"), _q.get("category"), _q.get("source") or "-"))
    A("")
    return "\n".join(L)


def _write(rep, out_json=None, out_md=None):
    if out_json:
        Path(out_json).write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
        print("已写 " + str(out_json))
    if out_md:
        Path(out_md).write_text(render_report_md(rep), encoding="utf-8")
        print("已写 " + str(out_md))


def cmd_improve(a):
    rep = build_improve_report(a.skill, a.data_dir, verify=not a.no_verify,
                               only_slots=(set(a.only_slot.split(",")) if a.only_slot else None),
                               add_measure=a.add_measure, combo_measure=a.combo_measure, combo_slots=a.combo_slots)
    if not rep.get("ok"):
        print("目标未定位：%s" % rep.get("reason"))
        _write(rep, a.out_json, a.out_md)
        return 0
    print("技能：%s（%s）" % ((rep["skill"].get("name") or "-"), rep["skill"].get("id")))
    print("标签：%s" % "、".join(rep["skill"].get("tags") or []))
    print("部位 %d 个，建议 %d 条" % (len(rep.get("slots") or []),
          sum(len(s.get("recommendations") or []) for s in rep.get("slots") or [])))
    print("PoB2 调用 %s 次，总耗时 %s 秒" % ((rep.get("cost") or {}).get("pob2Calls"),
                                          rep.get("totalSeconds")))
    _write(rep, a.out_json, a.out_md)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pob2.py", description="PoB2 计算与改进工具")
    sub = ap.add_subparsers(dest="cmd")

    _p = sub.add_parser("improve", help="端到端改进清单")
    _p.add_argument("--skill", default=None, help="技能 ID 或名称（★ 不给就用结构层主输出）")
    _p.add_argument("--data-dir", default=None)
    _p.add_argument("--out-json", default=None)
    _p.add_argument("--out-md", default=None)
    _p.add_argument("--no-verify", action="store_true", help="★ 跳过 PoB2 验证（★ 就不给 ΔDPS 上界）")
    _p.add_argument("--combo-measure", type=int, default=0)
    _p.add_argument("--combo-slots", type=int, default=5)
    _p.add_argument("--only-slot", default=None, help="只验这些部位（★ 逗号分隔）")
    _p.add_argument("--add-measure", type=int, default=0,
                    help="★ add 语义实测：★ 每个部位实测前 N 条补词条建议（★ 默认关，★ 因为走全量路径）")
    _p.set_defaults(func=cmd_improve)

    for _name, _fn in (("gap", "build_gap_table"), ("ceiling", None), ("market", None), ("supports", None)):
        _sp = sub.add_parser(_name)
        _sp.add_argument("--skill", default=None)
        _sp.add_argument("--data-dir", default=None)
        _sp.add_argument("--out-json", default=None)
        _sp.add_argument("--out-md", default=None)

    _a = ap.parse_args(argv)
    if not getattr(_a, "cmd", None):
        ap.print_help()
        return 0
    if _a.cmd == "improve":
        return _a.func(_a)
    return _cmd_other(_a)


def _cmd_other(a):
    """gap / ceiling / market / supports 四个子命令（★ 薄封装，★ 输出格式一致）。"""
    _dd = _role_dir(a.data_dir)
    _char = json.loads((_dd / "char_data.json").read_text(encoding="utf-8"))
    _st, _err = _resolve_skill(a.skill, _dd)
    if _err:
        print("目标未定位：%s" % _err)
        return 0
    _ref = _st.get("id") or _st.get("name")
    _t0 = time.time()
    if a.cmd == "gap":
        import slot_gap as sg
        _out = sg.build_gap_table(_char, _ref)
        _txt = sg.render_text(_out)
    elif a.cmd == "ceiling":
        import slot_gap as sg
        import slot_ceiling as sc
        _t = sg.build_gap_table(_char, _ref)
        _out = {"gapTable": _t, "ceilingVerify": sc.verify_all(_dd, _char, _t)}
        _txt = sg.render_text(_t)
    elif a.cmd == "market":
        import slot_gap as sg
        import gap_market as gm
        _t = sg.build_gap_table(_char, _ref)
        _out = {"gapTable": _t, "marketQueries": gm.queries(_t, limit_per_family=2)}
        _txt = "\n".join("| %s | %s | %s | %s |" % (q.get("slot"), q.get("family_name"),
                         q.get("tierHint") or "-", q.get("stat_cn"))
                         for q in _out["marketQueries"][:20])
    else:
        import support_enum as se
        import affix_families as af
        _tags = af.skill_tags(_ref)
        _plan = se.build_candidates(_char, list(_tags.get("raw_tags") or []), data_dir=_dd)
        _out = {"skill": _ref, "poolSize": len(_plan.get("pool") or []),
                "slots": [{"groupIndex": s.get("groupIndex"), "skill": s.get("skill"),
                           "candidates": len(s.get("candidates") or []),
                           "byCategory": s.get("byCategory")} for s in _plan.get("slots") or []]}
        _txt = "\n".join("组%s %s：候选 %d 颗" % (s.get("groupIndex"), s.get("skill"),
                         len(s.get("candidates") or []))
                         for s in _plan.get("slots") or [])
    _out["elapsedSeconds"] = round(time.time() - _t0, 2)
    if a.out_json:
        Path(a.out_json).write_text(json.dumps(_out, ensure_ascii=False, indent=1), encoding="utf-8")
        print("已写 " + str(a.out_json))
    if a.out_md:
        Path(a.out_md).write_text(_txt + "\n", encoding="utf-8")
        print("已写 " + str(a.out_md))
    else:
        print(_txt)
    print("耗时 %s 秒" % _out["elapsedSeconds"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

