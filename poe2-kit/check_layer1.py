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
SAMPLE_DIRS = ("poe2-cn-wegame", "poe2-cn-wegame-char2")


# PoB2 的槽位表（★ 来自 load_probe.lua:308 的 slotMap，★ 17 个）
POB2_SLOT_MAP = frozenset((
    "Weapon", "Offhand", "Weapon2", "Offhand2", "Helm", "BodyArmour",
    "Gloves", "Boots", "Amulet", "Ring", "Ring2", "Ring3", "Belt",
    "IncursionArmLeft", "IncursionArmRight", "IncursionLegLeft", "IncursionLegRight",
))

# PoB2 另外认的槽位（★ 不在 slotMap 里但引擎支持）
POB2_EXTRA_SLOTS = frozenset(("Chakra", "PassiveJewels", "Flask"))

# 判据 J1-12：产物必须在角色目录下（★ 平铺布局是旧版）
ROLE_DIR_MARKERS = ("char_data.json", "pob2_output.json", "build_structure.json")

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
                    "产物目录不在 data/roles/<角色>/ 下（★ 平铺布局是旧版）"))
    # 关键产物齐不齐
    for _m in ROLE_DIR_MARKERS:
        if not (dd / _m).is_file():
            out.append((str(dd / _m), "角色目录缺关键产物 %s" % _m))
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
                "  建议: 查转换层的槽位映射，★ 或让国服侧给标准槽位名"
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
             "  建议: 用 --data-dir 指向角色目录，★ 或先跑一次管线")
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
