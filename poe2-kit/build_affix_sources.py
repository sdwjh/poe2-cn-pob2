#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重建枚举层数据源（版本绑定）。

产出两个数据文件：

  data/skill_index.json    技能/宝石的标签与类型（给词条族映射层用）
  data/passive_nodes.json  天赋节点与升华节点的词缀文本（给缺口表用）

数据来源（全部取自 PoB2 自己的文件，★ 不做任何推算）：

  - Data/Gems.lua              宝石与辅助宝石的标签（Tags/Gems.lua dump_affix_sources.lua）
  - Data/Skills/*.lua          技能的 skillTypes（★ 本文件按行解析，★ 口径与引擎一致）
  - TreeData/<ver>/tree.lua    天赋树与升华节点（dump_affix_sources.lua 导出）
  - Data/ModScalability.lua    涂油可缩放性（dump_affix_sources.lua 导出）

用法:
  python poe2-kit/build_affix_sources.py                 # 重建并落盘
  python poe2-kit/build_affix_sources.py --check         # 只报告差异
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ENGINE = HERE.parent / "poe2-engine" / "PoE2Game"

SKILL_FILES = ("act_int", "act_str", "act_dex", "sup_int", "sup_str", "sup_dex",
                "other", "minion", "spectre")

_SKILL_HEAD = re.compile(r'^skills\["([^"]+)"\]\s*=\s*\{')
_SKILL_NAME = re.compile(r'^\tname\s*=\s*"([^"]*)"')
_SKILL_TYPES = re.compile(r'\[SkillType\.([A-Za-z0-9_]+)\]\s*=\s*true')


def _engine_dir():
    for _c in (ENGINE, HERE.parent / "poe2-engine" / "PoE2Game",
                HERE.parent.parent / "poe2-engine" / "PoE2Game"):
        if (_c / "Data" / "Gems.lua").is_file():
            return _c
    return None


def parse_skill_types(game_dir):
    """Data/Skills/*.lua -> {skill_id: {name, types[]}}。

    ★ 这些文件是 `return function(skills, mod, flag, skill)`，★ 注册过程依赖宿主全局
    （SkillType / ModFlag / bit），★ 整个加载会在宿主里失败；
    ★ 但 skillTypes 恒在单行（实测 1837 条全部单行），★ 按行解析口径一致。
    """
    out = {}
    for fn in SKILL_FILES:
        p = Path(game_dir) / "Data" / "Skills" / (fn + ".lua")
        if not p.is_file():
            continue
        cur_id = None
        for line in p.read_text(encoding="utf-8").replace(chr(13), "").split(chr(10)):
            m = _SKILL_HEAD.match(line)
            if m:
                cur_id = m.group(1)
                out[cur_id] = {"name": "", "types": []}
                continue
            if cur_id is None:
                continue
            mn = _SKILL_NAME.match(line)
            if mn:
                out[cur_id]["name"] = mn.group(1)
                continue
            if "skillTypes" in line:
                seen = []
                for t in _SKILL_TYPES.findall(line):
                    if t not in seen:
                        seen.append(t)
                out[cur_id]["types"] = seen
                cur_id = None
    return out


def parse_base_types(game_dir):
    """Data/Bases/*.lua -> {基底名: 物品类型}。

    PoB2 的基底文件是规整的 Lua 表字面量：每个条目先 name = "X" 再 type = "Y"，
    两者相邻，按行解析即可，★ 不需要加载引擎。
    """
    out = {}
    base_dir = Path(game_dir) / "Data" / "Bases"
    if not base_dir.is_dir():
        return out
    _name = re.compile(r'^\tname\s*=\s*"([^"]*)"')
    _type = re.compile(r'^\ttype\s*=\s*"([^"]*)"')
    for f in sorted(base_dir.glob("*.lua")):
        cur = None
        for line in f.read_text(encoding="utf-8", errors="replace").replace(chr(13), "").split(chr(10)):
            mn = _name.match(line)
            if mn:
                cur = mn.group(1)
                continue
            mt = _type.match(line)
            if mt and cur:
                out[cur] = mt.group(1)
                cur = None
    return out



def parse_base_tags(game_dir):
    """Data/Bases/*.lua -> {基底名: {"type": 类型, "tags": [基底标签...]}}。

    基底标签就是 PoB2 判定「这个词缀能不能出现在这个基底上」的依据：
    Classes/Item.lua:1991-2008 的 GetModSpawnWeight 用 mod.weightKey 去撞 base.tags。
    """
    out = {}
    base_dir = Path(game_dir) / "Data" / "Bases"
    if not base_dir.is_dir():
        return out
    _name = re.compile(r'^\tname\s*=\s*"([^"]*)"')
    _type = re.compile(r'^\ttype\s*=\s*"([^"]*)"')
    for f in sorted(base_dir.glob("*.lua")):
        lines_ = f.read_text(encoding="utf-8", errors="replace").replace(chr(13), "").split(chr(10))
        cur = None
        i = 0
        while i < len(lines_):
            line = lines_[i]
            mn = _name.match(line)
            if mn:
                cur = mn.group(1)
                out.setdefault(cur, {"type": "", "tags": []})
                i += 1
                continue
            mt = _type.match(line)
            if mt and cur:
                out[cur]["type"] = mt.group(1)
                i += 1
                continue
            if cur and re.match(r'^\ttags\s*=\s*\{', line):
                blob = line
                while blob.count("{") > blob.count("}") and i + 1 < len(lines_):
                    i += 1
                    blob += " " + lines_[i]
                tags = re.findall(r'(\w+)\s*=\s*true', blob)
                out[cur]["tags"] = tags
            i += 1
    return out


_MOD_ENTRY = re.compile(r'^\t\["([^"]+)"\]\s*=\s*\{')
_MOD_WEIGHTKEY = re.compile(r'weightKey\s*=\s*\{([^}]*)\}')
_MOD_WEIGHTVAL = re.compile(r'weightVal\s*=\s*\{([^}]*)\}')
# 天花板组合要用的三个字段：前缀/后缀、T 等（数值档位）、互斥组
_MOD_TYPE = re.compile(r'\btype\s*=\s*"([^"]*)"')
_MOD_LEVEL = re.compile(r'\blevel\s*=\s*(\d+)')
_MOD_GROUP = re.compile(r'\bgroup\s*=\s*"([^"]*)"')
_MOD_BARE = re.compile(r'(?<![\w=])(?<!\s=)\s"((?:[^"\\]|\\.)*)"')


def parse_base_implicits(game_dir):
    """Data/Bases/*.lua -> {基底名: 隐含词缀原文}。

    基底的隐含词缀是物品的一部分（例：Unset Ring 的 Grants 1 additional Skill Slot）。
    合成稀有必须带上它，否则换装会凭空丢掉隐含词缀，数值必然偏低。
    """
    out = {}
    base_dir = Path(game_dir) / "Data" / "Bases"
    if not base_dir.is_dir():
        return out
    _name = re.compile(r'^\tname\s*=\s*"([^"]*)"')
    _impl = re.compile(r'^\timplicit\s*=\s*"([^"]*)"')
    for f in sorted(base_dir.glob("*.lua")):
        cur = None
        for line in f.read_text(encoding="utf-8", errors="replace").replace(chr(13), "").split(chr(10)):
            mn = _name.match(line)
            if mn:
                cur = mn.group(1)
                out.setdefault(cur, "")
                continue
            mi = _impl.match(line)
            if mi and cur:
                out[cur] = mi.group(1)
    return out

def parse_support_gems(game_dir):
    """Data/Skills/sup_*.lua -> 辅助石详情。

    每条带：name / gemFamily / color（类别：1 力量 2 敏捷 3 智力）、
    requireSkillTypes / excludeSkillTypes（兼容判据）、isLineage、
    以及 statMap 里引用的条件名（条件型辅助石要开配置才生效）。

    这些文件是 return function(skills, mod, flag, skill) 注册函数，
    整段加载依赖宿主全局；但字段全是单行，按行解析口径一致。
    """
    out = {}
    for _fn in ("sup_str", "sup_dex", "sup_int"):
        _p = Path(game_dir) / "Data" / "Skills" / (_fn + ".lua")
        if not _p.is_file():
            continue
        _lines = _p.read_text(encoding="utf-8", errors="replace").replace(chr(13), "").split(chr(10))
        _cur = None
        for _line in _lines:
            _m = re.match(r'^skills\["([^"]+)"\]\s*=\s*\{', _line)
            if _m:
                _cur = {"id": _m.group(1), "name": None, "gemFamily": [], "color": None,
                        "requireSkillTypes": [], "excludeSkillTypes": [], "addSkillTypes": [],
                        "isLineage": False, "conditions": [], "mods": [], "stats": [], "modDetails": []}
                continue
            if _cur is None:
                continue
            _sm = re.match(r'^\s*name\s*=\s*"([^"]*)",', _line)
            if _sm:
                _cur["name"] = _sm.group(1)
                continue
            _cm = re.match(r'^\s*color\s*=\s*(\d+)', _line)
            if _cm:
                _cur["color"] = int(_cm.group(1))
                continue
            _gm = re.match(r'^\s*gemFamily\s*=\s*\{([^}]*)\}', _line)
            if _gm:
                _cur["gemFamily"] = re.findall(r'"([^"]+)"', _gm.group(1))
                continue
            _hit = False
            for _key in ("requireSkillTypes", "excludeSkillTypes", "addSkillTypes"):
                _km = re.match(r'^\s*' + _key + r'\s*=\s*\{([^}]*)\}', _line)
                if _km:
                    _cur[_key] = re.findall(r'SkillType\.([A-Za-z0-9_]+)', _km.group(1))
                    _hit = True
                    break
            if _hit:
                continue
            if re.match(r'^\s*isLineage\s*=\s*true', _line):
                _cur["isLineage"] = True
                continue
            _cs = re.match(r'^\s*\{ "([a-z0-9_+%]+)",\s*-?[\d.]+\s*\},', _line)
            if _cs:
                _cur["stats"].append(_cs.group(1))
                continue
            _mm = re.match(r'^\s*mod\("([A-Za-z]+)",\s*"([A-Za-z]+)",\s*nil,\s*(?:ModFlag\.([A-Za-z]+))?', _line)
            if _mm:
                _md = {"type": _mm.group(1), "kind": _mm.group(2),
                       "flag": _mm.group(3), "conditions": []}
                for _ct, _cv in re.findall(r'type\s*=\s*"([A-Za-z]+)"[^}]*?var\s*=\s*"([A-Za-z0-9_]+)"', _line):
                    _md["conditions"].append({"type": _ct, "var": _cv})
                _th = re.search(r'threshold\s*=\s*([0-9.]+)', _line)
                if _th:
                    _md["threshold"] = float(_th.group(1))
                _cur["mods"].append(_mm.group(1))
                _cur["modDetails"].append(_md)
                continue
            _cm2 = re.search(r'var\s*=\s*"([A-Za-z0-9_]+)', _line)
            if _cm2:
                _cur["conditions"].append(_cm2.group(1))
                continue
            if _line.startswith("}"):
                if _cur.get("name"):
                    out[_cur["id"]] = _cur
                _cur = None
    return out

def parse_item_mods(game_dir):
    """Data/ModItem.lua -> [{id, text, keys[], vals[]}]。

    词缀文本是条目里的裸字符串（type / affix 之外的那一个）。
    weightKey / weightVal 是成对的：★ 词缀能出现在哪些基底上，
    ★ 判据见 Classes/Item.lua:1991-2008（weightKey 撞 base.tags，权重大于 0）。
    """
    out = []
    # ★ 装备 / 珠宝 / 护符的词缀分三张表，★ 结构一致，★ 一起解析
    srcs = ["ModItem.lua", "ModJewel.lua", "ModCharm.lua"]
    lines_all = []
    for _s in srcs:
        p = Path(game_dir) / "Data" / _s
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8", errors="replace").replace(chr(13), "").split(chr(10)):
            lines_all.append(line)
    for line in lines_all:
        m = _MOD_ENTRY.match(line)
        if not m:
            continue
        body = line[m.end():]
        mk = _MOD_WEIGHTKEY.search(body)
        mv = _MOD_WEIGHTVAL.search(body)
        keys = re.findall(r'"([^"]+)"', mk.group(1)) if mk else []
        vals = []
        if mv:
            for v in re.findall(r'-?[\d.]+', mv.group(1)):
                try:
                    vals.append(float(v))
                except ValueError:
                    vals.append(0.0)
        # 词缀文本：★ 它是 affix = "..." 之后的第一个裸字符串（★ statOrder 之前），
        # ★ 不是 weightKey 里的那些字符串
        head = body.split("statOrder")[0]
        head = re.sub(r'\btype\s*=\s*"[^"]*"', "", head)
        head = re.sub(r'\baffix\s*=\s*"[^"]*"', "", head)
        _bare = re.findall(r'"((?:[^"\\]|\\.)*)"', head)
        if not _bare:
            continue
        _mt = _MOD_TYPE.search(body)
        _ml = _MOD_LEVEL.search(body)
        _mg = _MOD_GROUP.search(body)
        out.append({"id": m.group(1), "text": _bare[0], "texts": _bare,
                    "type": (_mt.group(1) if _mt else None),
                    "level": (int(_ml.group(1)) if _ml else None),
                    "group": (_mg.group(1) if _mg else None),
                    "keys": keys, "vals": vals})
    return out

def run_dump(game_dir, tree_version):
    """跑引擎侧 dump_affix_sources.lua -> dict。"""
    lua = HERE / "dump_affix_sources.lua"
    if not lua.is_file():
        raise RuntimeError("dump_affix_sources.lua 不存在")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "affix_sources.json"
        env = dict(os.environ)
        if tree_version:
            env["POB2_TREE_VERSION"] = tree_version
        r = subprocess.run([sys.executable, str(HERE / "run_lua.py"), str(game_dir),
                            str(lua), str(tmp)],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=env, timeout=900)
        if r.returncode != 0:
            raise RuntimeError("dump_affix_sources.lua 失败(exit=%s): %s"
                               % (r.returncode, (r.stderr or "")[-400:]))
        return json.loads(tmp.read_text(encoding="utf-8"))


def build(tree_version=None):
    """-> (skill_index, passive_nodes)。"""
    gd = _engine_dir()
    if gd is None:
        raise RuntimeError("找不到 PoB2 引擎目录（poe2-engine/PoE2Game）")
    if not tree_version:
        tree_version = os.environ.get("POB2_TREE_VERSION") or "1_0"
    dumped = run_dump(gd, tree_version)
    skill_types = parse_skill_types(gd)
    # 技能类型编号 -> 名称：★ Python 侧不需要，★ 因为按行解析直接拿到名称
    skill_index = {"version": "1.0", "tree_version": tree_version,
                   "skills": skill_types, "gems": dumped.get("gems") or {},
                   "supports": dumped.get("supports") or {}}
    # 宝石挂上它授予技能的标签
    for _key, _g in skill_index["gems"].items():
        _sk = skill_types.get(_g.get("grantedEffectId") or "")
        if _sk:
            _g["skillTypes"] = _sk["types"]
    passive = {"version": "1.0", "tree_version": dumped.get("tree_version") or tree_version,
               "base_types": parse_base_types(gd),
               "base_tags": parse_base_tags(gd),
               "base_implicits": parse_base_implicits(gd),
               "support_details": parse_support_gems(gd),
               "item_mods": parse_item_mods(gd),
               "nodes": dumped.get("nodes") or {},
               "scalable": dumped.get("scalable") or {}}
    return skill_index, passive


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只报告差异，不落盘")
    ap.add_argument("--tree-version", default=None)
    a = ap.parse_args()
    try:
        skill_index, passive = build(a.tree_version)
    except Exception as e:
        print("构建失败: %s" % e)
        return 1
    for fname, payload in (("skill_index.json", skill_index),
                            ("passive_nodes.json", passive)):
        p = DATA / fname
        new = json.dumps(payload, ensure_ascii=False, indent=1)
        old = p.read_text(encoding="utf-8") if p.is_file() else ""
        if a.check:
            same = (old == new)
            print("%-22s %s（现有 %d 字符 / 新 %d 字符）"
                  % (fname, "一致" if same else "有差异", len(old), len(new)))
            continue
        p.write_text(new, encoding="utf-8")
        print("已写 %s（%d 字符）" % (fname, len(new)))
    print("技能 %d 条，宝石 %d 条，辅助 %d 条，天赋节点 %d 条，涂油可缩放词缀 %d 条"
          % (len(skill_index["skills"]), len(skill_index["gems"]),
             len(skill_index["supports"]), len(passive["nodes"]),
             len(passive["scalable"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
