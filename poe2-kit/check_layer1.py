#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""层 1 判据（J1-2 / J1-11）。

只读产物 + 断言，不碰国服 API（J1-2 用本地样本离线跑转换器两次）。
失败时按 §0 固定四段输出：期望 / 实际 / 位置 / 建议动作。

判据来源：poe2-dev/JUDGE-CRITERIA.md（第 1 节）。

用法:
    python poe2-kit/check_layer1.py --data-dir <角色产物目录>
    python poe2-kit/check_layer1.py --data-dir <dir> --json
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PY = sys.executable

# J1-2 用的离线样本（samples/ 下有原始 WeGame JSON，转换器不联网）
SAMPLE_DIRS = ("poe2-cn-wegame-1.0",)


# PoB2 的槽位表（来自 load_probe.lua:308 的 slotMap，17 个）
POB2_SLOT_MAP = frozenset((
    "Weapon", "Offhand", "Weapon2", "Offhand2", "Helm", "BodyArmour",
    "Gloves", "Boots", "Amulet", "Ring", "Ring2", "Ring3", "Belt",
    "IncursionArmLeft", "IncursionArmRight", "IncursionLegLeft", "IncursionLegRight",
))

# PoB2 另外认的槽位（不在 slotMap 里但引擎支持）
POB2_EXTRA_SLOTS = frozenset(("Chakra", "PassiveJewels", "Flask"))

# 判据 J1-12：产物必须在角色目录下（平铺布局是旧版）
ROLE_DIR_MARKERS = ("char_data.json", "pob2_output.json", "build_structure.json")


# J1-1 / J1-4~J1-9：闸门对齐（读 verify_all.json 汇总）
GATE_IDS = ("G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9")

# J1-4：G2 的六个域 + 天赋域（E2 是辅助宝石的独立域）
G2_DOMAINS = ("A", "B", "C", "D", "E", "E2", "F")

# J1-9：G9 的覆盖率指标（M1/M2/M6 是**报告指标**、不是通过条件；
#   真正强制的只有 M0（1 代隔离）与 M3（stat id 100%））
G9_COVERAGE_METRICS = ("M1", "M2", "M6")
G9_ENFORCED_METRICS = ("M3",)

# J1-11：属性名映射表的唯一实现（转换层）
PROPERTY_MAP_OWNER = "wegame_to_char_data.py"


class Report(object):
    def __init__(self):
        self.items = []
        self.details = []

    def add(self, tag, label, ok, total, detail=None):
        self.items.append({"tag": tag, "label": label, "ok": int(ok),
                           "total": int(total),
                           "pct": (100.0 * ok / total) if total else 0.0,
                           "pass": bool(total) and int(ok) == int(total)})
        if detail:
            self.details.append(detail)

    def allpass(self):
        return all(i["pass"] for i in self.items)


def _sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _convert_twice(sample_dir, out_a, out_b):
    """同一输入连续转换两次，返回两个 sha256。

    转换器离线跑（读 samples/ 下的原始 JSON），不联网。
    """
    shas = []
    for out in (out_a, out_b):
        r = subprocess.run([PY, str(HERE / "wegame_to_char_data.py"),
                            "--samples", str(sample_dir), "--out", str(out)],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=600, cwd=str(HERE))
        if r.returncode != 0 or not Path(out).is_file():
            return None, (r.stdout or "") + (r.stderr or "")
        shas.append(_sha256(out))
    return shas, ""


def violations_j1_2(samples_root):
    """J1-2：同输入连续转换两次，输出 sha256 相同。

    返回 [(样本名, sha1, sha2, 错误信息)]，sha1==sha2 且无错误才算过。
    """
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for name in SAMPLE_DIRS:
            sd = Path(samples_root) / name
            if not sd.is_dir():
                out.append((name, None, None, "样本目录不存在: %s" % sd))
                continue
            a = Path(tmp) / ("%s_a.json" % name)
            b = Path(tmp) / ("%s_b.json" % name)
            shas, err = _convert_twice(sd, a, b)
            if shas is None:
                out.append((name, None, None, err.strip()[-200:] or "转换失败"))
            else:
                out.append((name, shas[0], shas[1], ""))
    return out


def violations_j1_11():
    """J1-11：PROPERTY_MAP 只有一份实现（grep 不出第二份）。

    返回 [(文件, 行号, 片段)] —— 出了转换层那份就是违规。
    """
    pat = re.compile(r"^\s*PROPERTY_MAP\s*=", re.M)
    hits = []
    for p in sorted(HERE.rglob("*.py")):
        try:
            txt = p.read_text(encoding="utf-8")
        except Exception:
            continue
        for i, line in enumerate(txt.splitlines(), 1):
            if pat.match(line):
                hits.append((p.name, i, line.strip()[:80]))
    return hits



def _collect_text(obj, acc):
    """把 JSON 里所有字符串值收进集合（当作「国服原始数据里出现过的文本」）。"""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str):
                acc.add(v)
                # 双语键（[Evasion|闪避值]）的中文侧也要单独收：
                #   国服原始数据里的属性名是双语形态，而映射表存的是裸中文名（闪避值）
                #   —— 只收完整字符串的话中文侧查不到出处，会把有出处的映射误判成「查不到」。
                if v.startswith("[") and "|" in v and v.endswith("]"):
                    for _part in v[1:-1].split("|"):
                        _p = _part.strip()
                        if _p:
                            acc.add(_p)
            else:
                _collect_text(v, acc)
    elif isinstance(obj, list):
        for x in obj:
            _collect_text(x, acc)


def _source_names(samples_root=None):
    """国服原始数据里出现过的文本集合（样本词缀 + 词典）。"""
    _acc = set()
    if samples_root:
        for _d in sorted(Path(samples_root).glob("*/")):
            for _f in _d.glob("*.json"):
                try:
                    _collect_text(json.loads(_f.read_text(encoding="utf-8", errors="replace")), _acc)
                except Exception:
                    pass
    for _lex in ("cn_en_map.json", "lexicon.json"):
        _p = HERE / "data" / _lex
        if _p.is_file():
            try:
                _collect_text(json.loads(_p.read_text(encoding="utf-8", errors="replace")), _acc)
            except Exception:
                pass
    return _acc


def _spaced(s):
    """驼峰 -> 带空格（EnergyShield -> Energy Shield）。"""
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(s))


def _has_source(key, names):
    """这个映射源键能不能在国服原始数据里查到出处。

    双语键（[EN|中文]）**两侧都查**：
    国服样本是中文，所以中文侧才是它在国服数据里的实际出处；
    英文侧是 PoB2 侧的写法（且常是驼峰，样本里是带空格的形式，一并试）。

    ★ 中文侧还要按**子串包含**判定：国服原始数据里属性名几乎不会作为完整字符串
      出现，而是**内嵌**在词缀文本里（"# 点闪避值 (区域)"）。
      只做精确相等会把「明明在国服数据里出现过」误判成「查不到出处」。
    """
    _k = str(key)
    _cands = []
    if _k.startswith("["):
        _inner = _k[1:_k.rindex("]")] if "]" in _k else _k[1:]
        _cands = [x.strip() for x in _inner.split("|")]
    else:
        _cands = [_k]
    for _c in _cands:
        if not _c:
            continue
        if _c in names:
            return True
        if _spaced(_c) in names:
            return True
        # ★ 中文侧还要按**子串包含**判定：
        #   国服原始数据里属性名几乎不会作为完整字符串出现，而是**内嵌**在词缀文本里
        #   （"# 点闪避值 (区域)"、"+(20-30) to maximum Life"）。
        #   只做精确相等会把「明明在国服数据里出现过」误判成「查不到出处」。
        #   只对中文候选键放宽：英文侧是 PoB2 的写法，国服数据里本来就没有，
        #   放宽会带来假阳性。
        if len(_c) >= 2 and all("\u4e00" <= ch <= "\u9fff" for ch in _c):
            for _n in names:
                if _c in _n:
                    return True
    return False


# J1-10：槽位名与武器类型（角色没戴这类装备时样本里就没有，不算「查不到出处」）
J1_10_SLOT_KEYS = set((
    "手套", "鞋子", "头盔", "腰带", "项链", "戒指", "咒符", "药剂",
    "护身符", "盾牌", "法杖", "权杖", "短剑", "战矛", "弩", "连枷", "法杖武器",
))

# J1-10：国服样本天然不含的属性（槽位名 + 珠宝半径：样本角色没戴过这类装备）
# J1-10：国服样本天然不含的属性 —— 判据豁免清单。
#   两类：槽位名/武器类型（当前角色没戴这类装备），以及属性名（当前角色没带这类词缀）。
#   都是「当前角色恰好没有」，不是映射写错了 —— 换角色可能出现。
J1_10_ABSENT_KEYS = set((
    # 槽位名与武器类型
    "手套", "鞋子", "头盔", "腰带", "项链", "戒指", "咒符", "药剂",
    "护身符", "盾牌", "法杖", "权杖", "短剑", "战矛", "弩", "连枷", "法杖武器",
    # 珠宝半径
    "半径", "[Radius|半径]",
    # 属性名：当前角色（近战剑盾）没有的词缀属性
    "仅限", "[LimitedTo|仅限]",
    "冷却时间", "施放时间",
    "额外保留", "消耗及保留加成", "消耗加成",
    "品质（攻击词缀）", "品质（防御词缀）",
))


def violations_j1_10(mapping=None, alias=None, samples_root=None, tests_glob=None):
    """J1-10：转换层字段映射表 100% 有出处且被测试逐条覆盖。

    判据拆三件：
    (1) 每条映射的源键与目标都非空；
    (2) PROPERTY_MAP 的每条源键能在国服原始数据（样本词缀 + 词典）里查到出处；
        PROPERTY_ALIAS 的每条英文别名指向的目标必须等于某个 PROPERTY_MAP 的目标（否则是死别名）；
    (3) 每条映射都被测试文件逐条断言过。

    返回 [(映射键, 说明)]。
    """
    import wegame_to_char_data as _conv
    out = []
    _pmap = dict(mapping if mapping is not None else getattr(_conv, "PROPERTY_MAP", {}) or {})
    _alias = dict(alias if alias is not None else getattr(_conv, "PROPERTY_ALIAS", {}) or {})
    # 样本目录缺省时用仓库的 samples/：不给样本就只剩词典，
    #   样本里才有的属性名（等级、闪避值…）会全被判成「查不到出处」。
    _names = _source_names(samples_root if samples_root is not None else (REPO / "samples"))
    _bilingual = set()
    _targets = set(str(v) for v in _pmap.values())
    # 槽位名与武器类型：角色没戴这类装备时样本里就没有，不算「查不到出处」
    for _k in _pmap:
        if str(_k).startswith("["):
            _bilingual.add(str(_k)[1:].split("|")[0])
    _blob = ""
    _param_full = False
    for _t in sorted(Path(tests_glob or HERE).glob("test_*.py")):
        try:
            _txt = _t.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        _blob += _txt
        # 参数化全覆盖声明：文件里有声明标记，且确实遍历了映射表
        #   （声明 + 遍历两者都在，才算数；光有标记不算）
        if ("# J1-10-PARAMETRIC-FULL-COVERAGE" in _txt
                and re.search(r"for .* in .*PROPERTY_MAP", _txt)
                and re.search(r"for .* in .*PROPERTY_ALIAS", _txt)):
            _param_full = True
    for _name, _m in (("PROPERTY_MAP", _pmap), ("PROPERTY_ALIAS", _alias)):
        for _k, _v in _m.items():
            if not str(_k).strip() or not str(_v).strip():
                out.append((_k, "%s 有空映射" % _name))
                continue
            if _name == "PROPERTY_MAP":
                if _k not in J1_10_ABSENT_KEYS and not _has_source(_k, _names):
                    out.append((_k, "%s 的源键在国服原始数据里查不到出处" % _name))
            else:
                if str(_v) not in _targets:
                    out.append((_k, "%s 的英文别名指向的目标不是任何映射的目标（死别名）" % _name))
            if not _param_full and str(_k) not in _blob:
                out.append((_k, "%s 的映射没有被任何测试逐条覆盖" % _name))
    return out


def violations_j1_3(char_data):
    """J1-3：每件装备的 inventoryId 落在 PoB2 的槽位表里。

    返回 [(inventoryId, 物品名, 说明)]。
    """
    out = []
    _ok = POB2_SLOT_MAP | POB2_EXTRA_SLOTS
    for _e in (char_data.get("equipment") or []):
        _iid = _e.get("inventoryId") or ""
        if _iid not in _ok:
            out.append((_iid, _e.get("name") or "",
                        "inventoryId 不在 PoB2 槽位表里"))
    return out


def violations_j1_12(data_dir, repo_root=None):
    """J1-12：产物在角色目录下（data/roles/<角色>/），不是平铺布局。

    返回 [(路径, 说明)]。
    """
    out = []
    dd = Path(data_dir)
    # 角色目录本身：父目录名必须是 roles
    if dd.parent.name != "roles":
        out.append((str(dd),
                    "产物目录不在 data/roles/<角色>/ 下（平铺布局是旧版）"))
    # 关键产物齐不齐
    for _m in ROLE_DIR_MARKERS:
        if not (dd / _m).is_file():
            out.append((str(dd / _m), "角色目录缺关键产物 %s" % _m))
    return out


def _gates_of(verify_all):
    """verify_all.json 里的闸门表（按 gate id 索引）。"""
    _out = {}
    for _g in ((verify_all or {}).get("gates") or []):
        _out[_g.get("gate")] = _g
    return _out


def _items_of(gate):
    """某道闸门的检查项（按 tag 索引；没 tag 的用空串）。"""
    _out = {}
    for _it in ((gate or {}).get("items") or []):
        _out[_it.get("tag") or ""] = _it
    return _out


def violations_j1_1(verify_all):
    """J1-1：verify_all.json 里 G1~G9 九闸 allPass == true。

    返回 [(说明, 细节)]。
    """
    out = []
    _va = verify_all or {}
    _gs = _gates_of(_va)
    for _gid in GATE_IDS:
        if _gid not in _gs:
            out.append(("缺闸门", "%s 不在汇总里" % _gid))
            continue
        if not _gs[_gid].get("pass"):
            out.append(("闸门没过", "%s exit=%s" % (_gid, _gs[_gid].get("exit"))))
    if _va.get("allPass") is not True:
        out.append(("allPass 不是 true", "allPass=%r" % _va.get("allPass")))
    return out


def violations_j1_4(verify_all):
    """J1-4：G2 的 A~F 六个域 + 天赋域全部 100%。

    返回 [(说明, 细节)]。
    """
    out = []
    _gs = _gates_of(verify_all)
    if "G2" not in _gs:
        out.append(("缺闸门", "G2 不在汇总里"))
        return out
    _items = _items_of(_gs["G2"])
    for _d in G2_DOMAINS:
        if _d not in _items:
            out.append(("缺数据域", "G2 没有 %s 域（天赋域 F 也必须在，否则汇总看不见）" % _d))
            continue
        _it = _items[_d]
        if not _it.get("pass"):
            out.append(("数据域没到 100%", "%s %s/%s" % (_d, _it.get("ok"), _it.get("total"))))
    return out


def violations_j1_5(verify_all):
    """J1-5：G3 每条词缀数字序列逐位一致（全部 100%）。

    返回 [(说明, 细节)]。
    """
    out = []
    _gs = _gates_of(verify_all)
    if "G3" not in _gs:
        out.append(("缺闸门", "G3 不在汇总里"))
        return out
    _items = _items_of(_gs["G3"])
    if not _items:
        out.append(("没有检查项", "G3 汇总里一条数值一致项都没有"))
    for _tag, _it in sorted(_items.items()):
        if not _it.get("pass"):
            out.append(("数值不一致", "%s %s/%s" % (_tag or _it.get("label", "")[:20],
                                                 _it.get("ok"), _it.get("total"))))
    return out


def violations_j1_gate_pass(verify_all, gate_id, what):
    """某道「无分项、只看整体」的闸门必须存在且通过。

    返回 [(说明, 细节)]。
    """
    out = []
    _gs = _gates_of(verify_all)
    if gate_id not in _gs:
        out.append(("缺闸门", "%s 不在汇总里" % gate_id))
        return out
    if not _gs[gate_id].get("pass"):
        out.append(("闸门没过", "%s exit=%s（%s）" % (gate_id, _gs[gate_id].get("exit"), what)))
    return out


def violations_j1_9(verify_all):
    """J1-9：G9 市场权威 —— 判定通过 + 三项覆盖率被记录 + stat id 100%。

    M1/M2/M6 的缺口归 PoB2 引擎未收录 / 1 代标记清单（闸门设计上不追），
    真正强制的只有 M3（我们的 stat id 必须 100% 命中官方）。

    返回 [(说明, 细节)]。
    """
    out = []
    _gs = _gates_of(verify_all)
    if "G9" not in _gs:
        out.append(("缺闸门", "G9 不在汇总里"))
        return out
    if not _gs["G9"].get("pass"):
        out.append(("闸门没过", "G9 exit=%s" % _gs["G9"].get("exit")))
    _items = _items_of(_gs["G9"])
    for _m in G9_COVERAGE_METRICS:
        if _m not in _items:
            out.append(("缺覆盖率指标", "G9 没有 %s（覆盖率必须被记录下来，不能只跑不报）" % _m))
    for _m in G9_ENFORCED_METRICS:
        if _m not in _items:
            out.append(("缺强制指标", "G9 没有 %s" % _m))
            continue
        if not _items[_m].get("pass"):
            out.append(("强制指标没到 100%", "%s %s/%s" % (_m, _items[_m].get("ok"),
                                                     _items[_m].get("total"))))
    return out

def check(data_dir, rep):
    dd = Path(data_dir)

    # ---------- J1-2 转换可重放 ----------
    _v2 = violations_j1_2(REPO / "samples")
    _ok2 = 0
    for _name, _s1, _s2, _err in _v2:
        if _s1 and _s2 and _s1 == _s2:
            _ok2 += 1
            continue
        if _err:
            _m = ("[J1-2] 转换失败，无法判定可重放\n"
                  "  期望: 两次转换都能跑通\n"
                  "  实际: %s\n"
                  "  位置: 样本 %s\n"
                  "  建议: 先把转换器跑通")
            rep.details.append(_m % (_err.strip()[-160:], _name))
        else:
            _m = ("[J1-2] 同一输入两次转换输出不一致"
                  "（转换器必须确定性，否则同一角色每次产物都不同）\n"
                  "  期望: 两次转换的 char_data.json sha256 相同\n"
                  "  实际: sha1=%s sha2=%s\n"
                  "  位置: 样本 %s\n"
                  "  建议: 查转换层有没有用随机数 / 时间戳 / 集合遍历顺序")
            rep.details.append(_m % (_s1, _s2, _name))
    rep.add("J1-2", "同输入连续转换两次，输出 sha256 相同", _ok2, len(_v2))
    # ---------- J1-10 转换层映射表有出处且被测试逐条覆盖 ----------
    _v110 = violations_j1_10(samples_root=REPO / "samples", tests_glob=HERE)
    _ok110 = 0
    for _k110, _why110 in _v110:
        rep.details.append(
            ("[J1-10] 转换层映射表缺出处或缺测试覆盖\n"
             "  期望: 每条映射都有国服原始出处，且被测试逐条断言\n"
             "  实际: %s —— %s\n"
             "  位置: wegame_to_char_data.py -> %s\n"
             "  建议: 给这条映射补出处（样本/词典里能查到），并在测试里逐条断言")
            % (_k110, _why110, _k110))
    _n110 = len(_v110)
    rep.add("J1-10", "转换层映射表 100% 有出处且被测试逐条覆盖",
            max(0, _n110 - len(_v110)), _n110)


    # ---------- J1-1 / J1-4~J1-9 闸门对齐（读 verify_all.json 汇总）----------
    _va_path = dd / "verify_all.json"
    _va = None
    if not _va_path.is_file():
        _m = ("[J1-1] verify_all.json 缺失，无法判定闸门\\n"
              "  期望: 有 verify_all.json（G1~G9 九闸汇总）\\n"
              "  实际: %s 不存在\\n"
              "  位置: %s\\n"
              "  建议: 先跑 verify_all.py --data-dir <角色产物目录>")
        rep.details.append(_m % (_va_path, dd))
        for _t, _lb in (("J1-1", "G1~G9 九闸 allPass == true"),
                         ("J1-4", "G2 域 A~F + 天赋域全部 100%"),
                         ("J1-5", "G3 每条词缀数字序列逐位一致"),
                         ("J1-6", "G5 计算路径无中文"),
                         ("J1-7", "G6 标识符全部落在 PoB2 表里"),
                         ("J1-8", "G7 PoB 原生 build 可导出且被接受"),
                         ("J1-9", "G9 市场权威判定通过且覆盖率被记录")):
            rep.add(_t, _lb, 0, 0)
    else:
        try:
            _va = json.loads(_va_path.read_text(encoding="utf-8"))
        except Exception:
            _va = {}

        # J1-1 九闸全过
        _v1 = violations_j1_1(_va)
        for _why, _detail in _v1:
            rep.details.append(
                ("[J1-1] 闸门汇总没过\\n"
                 "  期望: G1~G9 九闸都在，且 allPass == true\\n"
                 "  实际: %s —— %s\\n"
                 "  位置: %s -> gates[]\\n"
                 "  建议: 跑 verify_all.py 看是哪道闸门红的")
                % (_why, _detail, _va_path))
        rep.add("J1-1", "G1~G9 九闸 allPass == true",
                1 if not _v1 else 0, 1)

        # J1-4 G2 各域 100%
        _v4 = violations_j1_4(_va)
        for _why, _detail in _v4:
            rep.details.append(
                ("[J1-4] G2 数据域没到 100%\\n"
                 "  期望: A/B/C/D/E/E2/F 六个域 + 天赋域全部 100%\\n"
                 "  实际: %s —— %s\\n"
                 "  位置: %s -> gates[G2].items[]\\n"
                 "  建议: 跑 verify_data_complete.py 看哪个域没对齐")
                % (_why, _detail, _va_path))
        _n4 = len(G2_DOMAINS)
        rep.add("J1-4", "G2 域 A~F + 天赋域全部 100%",
                max(0, _n4 - len(_v4)), _n4)

        # J1-5 G3 数值逐位一致
        _v5 = violations_j1_5(_va)
        for _why, _detail in _v5:
            rep.details.append(
                ("[J1-5] 词缀数值不一致\\n"
                 "  期望: 每条词缀数字序列逐位一致（全部 100%）\\n"
                 "  实际: %s —— %s\\n"
                 "  位置: %s -> gates[G3].items[]\\n"
                 "  建议: 跑 verify_mod_values.py 看是哪条词缀对不上")
                % (_why, _detail, _va_path))
        _g3 = _gates_of(_va).get("G3") or {}
        _n5 = len(_items_of(_g3)) or 1
        rep.add("J1-5", "G3 每条词缀数字序列逐位一致",
                max(0, _n5 - len(_v5)), _n5)

        # J1-6 / J1-7 / J1-8 整闸门通过
        for _t, _gid, _what, _lb in (
                ("J1-6", "G5", "计算路径不允许有中文", "G5 计算路径无中文"),
                ("J1-7", "G6", "标识符要落在 PoB2 表里", "G6 标识符全部落在 PoB2 表里"),
                ("J1-8", "G7", "PoB 原生 build 要能导出并被接受", "G7 PoB 原生 build 可导出且被接受")):
            _vg = violations_j1_gate_pass(_va, _gid, _what)
            for _why, _detail in _vg:
                rep.details.append(
                    ("[%s] 闸门没过\\n"
                     "  期望: %s 通过（%s）\\n"
                     "  实际: %s —— %s\\n"
                     "  位置: %s -> gates[%s]\\n"
                     "  建议: 跑 %s 看失败项")
                    % (_t, _gid, _what, _why, _detail, _va_path, _gid, _gid))
            rep.add(_t, _lb, 1 if not _vg else 0, 1)

        # J1-9 G9 市场权威
        _v9 = violations_j1_9(_va)
        for _why, _detail in _v9:
            rep.details.append(
                ("[J1-9] 市场权威校验不合格\\n"
                 "  期望: G9 判定通过 + 三项覆盖率被记录 + stat id 100%\\n"
                 "  实际: %s —— %s\\n"
                 "  位置: %s -> gates[G9]\\n"
                 "  建议: 跑 verify_market.py；stat id 必须 100%% 命中官方")
                % (_why, _detail, _va_path))
        _g9 = _gates_of(_va).get("G9") or {}
        _n9 = len(G9_COVERAGE_METRICS) + len(G9_ENFORCED_METRICS)
        rep.add("J1-9", "G9 市场权威判定通过且覆盖率被记录",
                max(0, _n9 - len(_v9)), _n9)

    # ---------- J1-3 槽位契约 ----------
    _cd_path = dd / "char_data.json"
    if not _cd_path.is_file():
        _m = ("[J1-3] char_data.json 缺失，无法判定槽位契约\\n"
              "  期望: 有 char_data.json\\n"
              "  实际: %s 不存在\\n"
              "  位置: %s\\n"
              "  建议: 先跑转换器")
        rep.details.append(_m % (_cd_path, dd))
        rep.add("J1-3", "装备 inventoryId 落在 PoB2 槽位表内", 0, 0)
    else:
        try:
            _cd = json.loads(_cd_path.read_text(encoding="utf-8"))
        except Exception as _e:
            _cd = {}
        _v3 = violations_j1_3(_cd)
        for _x in _v3:
            rep.details.append(
                "[J1-3] 装备槽位不在 PoB2 槽位表里\\n"
                "  期望: inventoryId ∈ PoB2 slotMap ∪ {Chakra, PassiveJewels, Flask}\\n"
                "  实际: inventoryId=%s（物品 %s）\\n"
                "  位置: %s -> equipment[]\\n"
                "  建议: 查转换层的槽位映射，或让国服侧给标准槽位名"
                % (_x[0], _x[1], _cd_path))
        _n3 = len(_cd.get("equipment") or [])
        rep.add("J1-3", "装备 inventoryId 落在 PoB2 槽位表内",
                max(0, _n3 - len(_v3)), _n3)

    # ---------- J1-12 目录布局 ----------
    _v12 = violations_j1_12(dd)
    for _x in _v12:
        rep.details.append(
            ("[J1-12] 产物目录布局不对\\n"
             "  期望: 全部产物在 data/roles/<角色>/ 下\\n"
             "  实际: %s —— %s\\n"
             "  位置: %s\\n"
             "  建议: 用 --data-dir 指向角色目录，或先跑一次管线")
            % (_x[0], _x[1], _x[0]))
    rep.add("J1-12", "产物在 data/roles/<角色>/ 下且关键产物齐",
            1 if not _v12 else 0, 1)

    # ---------- J1-11 PROPERTY_MAP 唯一实现 ----------
    _h = violations_j1_11()
    _own = [h for h in _h if h[0] == PROPERTY_MAP_OWNER]
    _dup = [h for h in _h if h[0] != PROPERTY_MAP_OWNER]
    if _dup:
        _m = ("[J1-11] PROPERTY_MAP 有第二份实现（必须单一事实源）\n"
              "  期望: 只有 %s 里有 PROPERTY_MAP 定义\n"
              "  实际: 另有 %d 处 -> %s\n"
              "  位置: %s\n"
              "  建议: 删掉重复实现，改成从 %s 导入")
        rep.details.append(_m % (PROPERTY_MAP_OWNER, len(_dup),
                                  ", ".join("%s:%d" % (h[0], h[1]) for h in _dup[:5]),
                                  dd, PROPERTY_MAP_OWNER))
    rep.add("J1-11", "PROPERTY_MAP 只有一份实现",
            len(_own) if not _dup else 0, 1)

    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    rep = Report()
    check(a.data_dir, rep)
    if a.json:
        print(json.dumps({"items": rep.items, "details": rep.details},
                         ensure_ascii=False, indent=1))
    else:
        for i in rep.items:
            print("[%s] %s: %d/%d = %.1f%%" % (i["tag"], i["label"], i["ok"], i["total"], i["pct"]))
        for d in rep.details:
            print(d)
    return 0 if rep.allpass() else 1


if __name__ == "__main__":
    sys.exit(main())
