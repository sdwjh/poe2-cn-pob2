#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读 PoB2 引擎数据（Data/Bases/*.lua 等）的共用解析器。

为什么要这个：
PoB2 1.0 起把 Data/Bases/*.lua 里 itemBases 的**键**从显示名换成了 GGG 内部
元数据路径（Metadata/Items/...），显示名挪进了新增的 name 字段：

    1.0 之前:  itemBases["Crimson Amulet"] = { type = "Amulet", ... }
    1.0 之后:  itemBases["Metadata/Items/Amulets/FourAmulet1"] = {
                  name = "Crimson Amulet", type = "Amulet", ... }

**按键取名字的旧代码会拿到元数据路径而不是显示名**（ 表现为「基底覆盖 0%」）。
本模块两代格式都认：优先取 name 字段，没有就用键。

引擎里 PoB2 自己也是按 name 建索引（Data.lua: data.itemBasesByName[base.name]），
 所以 char_data 里继续用显示名是对的， 不需要改转换层。
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def engine_dir():
    """PoB2 引擎目录（PoE2Game）。"""
    import os
    return Path(os.environ.get("POE2_ENGINE_DIR")
                    or (HERE.parent / "poe2-engine" / "PoE2Game")).resolve()


def parse_bases(engine=None):
    """解析 Data/Bases/*.lua -> [(键, 显示名, type), ...]。

    键是 itemBases 的原始键（ 1.0 起是元数据路径）；
    显示名优先取 name 字段， 没有就退回键（ 兼容 1.0 之前）。
    """
    eng = Path(engine) if engine else engine_dir()
    d = eng / "Data" / "Bases"
    out = []
    if not d.is_dir():
        return out
    _key_re = re.compile(r'^itemBases\["(?:[^"\\]|\\.)+"\]\s*=\s*\{')
    for f in sorted(d.glob("*.lua")):
        lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        i = 0
        while i < len(lines):
            m = _key_re.match(lines[i])
            if not m:
                i += 1
                continue
            _km = re.search(r'itemBases\["((?:[^"\\]|\\.)+)"\]', lines[i])
            key = _km.group(1) if _km else ""
            name = ""
            ty = ""
            j = i + 1
            while j < len(lines):
                _l = lines[j].strip()
                if _l == "}" or _l == "},":
                    break
                if not name:
                    _nm = re.match(r'name\s*=\s*"((?:[^"\\]|\\.)*)"', _l)
                    if _nm:
                        name = _nm.group(1)
                if not ty:
                    _tm = re.match(r'type\s*=\s*"((?:[^"\\]|\\.)*)"', _l)
                    if _tm:
                        ty = _tm.group(1)
                j += 1
            if key:
                out.append((key, name or key, ty))
            i = j + 1
    return out


def pob2_base_names(engine=None):
    """PoB2 认识的基底显示名集合（ char_data 里用的就是这套名字）。"""
    return set(n for _k, n, _t in parse_bases(engine))


def pob2_base_types(engine=None):
    """基底显示名 -> type（槽位大类）。"""
    return dict((n, t) for _k, n, t in parse_bases(engine) if t)


def pob2_base_keys(engine=None):
    """基底键集合（ 1.0 起是 GGG 内部元数据路径）。"""
    return set(k for k, _n, _t in parse_bases(engine))



def engine_config():
    """产品级引擎设置（data/engine_config.json）。"""
    try:
        import json as _json
        return _json.loads((HERE / "data" / "engine_config.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def tree_version_for(char_data_path=None, engine=None):
    """角色数据所属的天赋树版本。

    优先级：char_data 里的 treeVersion > engine_config.json > 最新且带 tree.json 的版本
    """
    if char_data_path:
        try:
            import json as _json
            _p = Path(char_data_path)
            if _p.is_dir():
                _p = _p / "char_data.json"
            if _p.is_file():
                _tv = _json.loads(_p.read_text(encoding="utf-8")).get("treeVersion")
                if _tv:
                    return _tv
        except Exception:
            pass
    _tv = engine_config().get("treeVersion")
    if _tv:
        return _tv
    _vers = tree_versions(engine)
    for _v in reversed(_vers):
        if _tree_nodes(engine, _v):
            return _v
    return _vers[-1] if _vers else ""


def tree_versions(engine=None):
    """引擎里存在的天赋树版本目录（ 按版本号排序， 新的在后）。"""
    import re as _re
    eng = Path(engine) if engine else engine_dir()
    _td = eng / "TreeData"
    if not _td.is_dir():
        return []
    return sorted([d.name for d in _td.iterdir()
                    if d.is_dir() and _re.match(r"^[0-9]+_[0-9]+$", d.name)],
                   key=lambda s: [int(x) for x in s.split("_")])


def _tree_nodes(engine=None, version=None):
    """某个树版本的节点 id 集合。

    优先读 TreeData/<ver>/tree.json；1.0 的树只有 tree.lua，那时从 lua 里提取。
    """
    import json as _json
    eng = Path(engine) if engine else engine_dir()
    if not version:
        version = tree_version_for()
    _dir = eng / "TreeData" / str(version)
    try:
        return set(_json.loads((_dir / "tree.json").read_text(encoding="utf-8"))["nodes"].keys())
    except Exception:
        pass
    return _tree_nodes_from_lua(_dir / "tree.lua")


def tree_nodes(engine=None, version=None):
    """树节点 id 集合（tree.json 与 tree.lua 两种来源都认）。"""
    return _tree_nodes(engine, version)
def pob2_unique_names(engine=None):
    """PoB2 认识的传奇名集合。

    两个来源：
    1) Data/Uniques/*.lua 里字面的 [[...]] 块
    2) Data/Uniques/Special/Generated.lua 里**程序化生成**的（Prism of Belief 等，
       只看字面块会漏掉它们）
    """
    eng = Path(engine) if engine else engine_dir()
    out = set()
    for f in sorted((eng / "Data" / "Uniques").glob("*.lua")):
        _t = f.read_text(encoding="utf-8", errors="replace")
        for _part in _t.split("[[")[1:]:
            _head = _part.split("]]")[0].strip().split(chr(10))[0].strip()
            if _head and not _head.startswith("--"):
                out.add(_head.split(",")[0].strip())
    # 程序化生成的 unique：local xxx = { "名字", "基底", ... } 的形态
    _g = eng / "Data" / "Uniques" / "Special" / "Generated.lua"
    if _g.is_file():
        _lines = _g.read_text(encoding="utf-8", errors="replace").split(chr(10))
        for _i, _l in enumerate(_lines):
            if not re.match(r"^\s*local \w+ = \{\s*$", _l):
                continue
            if _i + 1 >= len(_lines):
                continue
            _nm = re.match(r'^\s*"([^"]+)",\s*$', _lines[_i + 1])
            if _nm:
                out.add(_nm.group(1))
    return out

def _tree_nodes_from_lua(path):
    """从 tree.lua 提取顶层节点 id 集合。

    PoB2 1.0 的树只有 tree.lua 没有 tree.json，所以要从 lua 里解析。
    提取方式：找缩进最小的 "nodes={"，收集它的下一层 "[<id>]={" 键。

    已交叉验证：0_1~0_5 五个版本，从 tree.lua 提取的集合与 tree.json **完全一致**
    （3149 / 3404 / 4118 / 4701 / 4914 个节点）。
    """
    try:
        _lines = Path(path).read_text(encoding="utf-8", errors="replace").split(chr(10))
    except Exception:
        return set()
    _depth = None
    for _l in _lines:
        _m = re.match(r"^(\t*)nodes=\{$", _l)
        if _m:
            _d = len(_m.group(1))
            if _depth is None or _d < _depth:
                _depth = _d
    if _depth is None:
        return set()
    _key_re = re.compile(r"^\t{" + str(_depth + 1) + r"}\[(\d+)\]=\{$")
    _open_re = re.compile(r"^\t{" + str(_depth) + r"}nodes=\{$")
    _out = set()
    _inside = False
    for _l in _lines:
        if not _inside:
            if _open_re.match(_l):
                _inside = True
            continue
        _m = _key_re.match(_l)
        if _m:
            _out.add(_m.group(1))
    return _out

def detect_tree_version(hashes, engine=None):
    """按天赋 hash 反查角色数据所属的树版本。

    口径：**命中节点最多的那棵**，且要领先第二名；装得下全部 hash 的版本优先
    （取最新的一棵，保持旧口径的确定性）。

    为什么不再要求「必须装下全部 hash」：1.0 上线后国服角色的部分节点比 PoB2 的
    树快照还新。实测 1.0 开荒角色 102 个 hash 里，1_0 树落位 91 个、0_5 落位 67 个，
    另有 11 个两边都没有：14354、17386、22820、34570、46213、49123、49308、52660、
    55625、61963、64768。严格口径会把这类角色判成空版本，引擎退回默认树，
    35 个节点直接落空。

    注意：多数口径**不代表树数据完整**——上面那 11 个节点 PoB2 的 1_0 树仍然没有，
    用 1_0 树算出来的天赋分配会比国服少这 11 个节点。

    返回 (版本, 落位数, 总数)；装不下又分不出领先者时返回 ("", 命中数, 总数)。
    """
    _hs = [str(h) for h in (hashes or [])]
    if not _hs:
        return ("", 0, 0)
    _scores = []
    for _v in tree_versions(engine):
        _nodes = tree_nodes(engine, _v)
        if not _nodes:
            continue
        _hit = sum(1 for h in _hs if h in _nodes)
        _scores.append((_v, _hit))
    if not _scores:
        return ("", 0, len(_hs))
    _best_hit = max(_h for _v, _h in _scores)
    # 装得下全部 hash：取最新的那棵（tree_versions 是从旧到新）
    _full = [_v for _v, _h in _scores if _best_hit == len(_hs) and _h == _best_hit]
    if _full:
        return (_full[-1], _best_hit, len(_hs))
    # 多数口径：命中最多且要领先第二名
    _sorted = sorted(_scores, key=lambda _x: -_x[1])
    _second = _sorted[1][1] if len(_sorted) > 1 else 0
    if _sorted[0][1] <= _second:
        return ("", _sorted[0][1], len(_hs))
    return (_sorted[0][0], _sorted[0][1], len(_hs))
