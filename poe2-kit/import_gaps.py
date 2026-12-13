#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""列全 PoB2 导入时认不出的东西（用引擎自带的 #2769 上报机制）。

引擎侧的三处上报（PoB2 0.25.0 / dev 分支）：
  - Classes/ImportTab.lua:1244  unrecognisedGems -> :1273 OpenMessagePopup("Unrecognised Gems", ...)
  - Classes/ImportTab.lua:1388  ConPrintf("Unrecognised base in imported item: %s")
  - Classes/PassiveTree.lua:313 ConPrintf("missing node "..otherId)

外加一类工具自己算的：角色用到的天赋节点里 PoB2 树里没有的那些。
（PoB2 的 ImportPassiveTreeAndJewels 对未知 hash 是静默忽略的，不会报，
  所以这一类必须由工具自己比对树节点表。）

分类口径：
  - pob2_gap            纯 PoB2 缺口：PoB2 侧确实没有这个条目，等上游补数据
  - dictionary_fixable  我们词典可补：中文名没映射，或映射指到了 PoB2 不认的英文名

只读：不改 char_data、不写产物、不动闸门。

用法：
  python poe2-kit/import_gaps.py --data-dir <角色目录>
  python poe2-kit/import_gaps.py --char <char_data.json>
  python poe2-kit/import_gaps.py --data-dir <角色目录> --json
"""
import argparse
import json
import os
import re
import subprocess
import tempfile
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

MARKER = "@@@IMPORT_GAPS@@@"

CAT_GEM = "skill_or_support"
CAT_BASE = "item_base"
CAT_TREE = "tree_node"
CAT_PASSIVE = "passive_not_in_tree"

POB2_GAP = "pob2_gap"
DICT_FIXABLE = "dictionary_fixable"

# 探针脚本（跑一次导入，把引擎的三类上报收上来）。写成字符串内置，工具就是单文件。
# 引擎侧上报点：ImportTab.lua:1244/1273（认不出的技能与辅助宝石，走弹窗）、
#                ImportTab.lua:1388（认不出的基底，走 ConPrintf）、
#                PassiveTree.lua:313（天赋树连接指向的节点不存在，走 ConPrintf）。
_PROBE_LUA = r'''
-- 导入缺口探针：把 PoB2 自己认不出的东西收集成结构化清单。
-- 引擎侧的三处上报（PoB2 0.25.0 / dev 分支）：
--   Classes/ImportTab.lua:1244  unrecognisedGems  -> :1273 OpenMessagePopup('Unrecognised Gems', ...)
--   Classes/ImportTab.lua:1388  ConPrintf('Unrecognised base in imported item: %s')
--   Classes/PassiveTree.lua:313 ConPrintf('missing node '..otherId)
-- 本探针只读不改：不改 char_data、不写产物、不动引擎。
-- 用法: python run_lua.py <engine_dir> diag_import_gaps.lua <char_data.json> <main_group> <adapter.lua>

local GAME_DIR = (arg and arg[1]) or "."
package.path = table.concat({
	GAME_DIR .. "/?.lua", GAME_DIR .. "/?/init.lua",
	GAME_DIR .. "/lua/?.lua", GAME_DIR .. "/lua/?/init.lua",
	package.path or "",
}, ";")
package.cpath = table.concat({ GAME_DIR .. "/?.dll", package.cpath or "" }, ";")

local _RAW_STDOUT, _RAW_STDERR = io.stdout, io.stderr
function print(...)
	local t = {}
	for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end
	_RAW_STDERR:write(table.concat(t, "\t"), "\n")
	_RAW_STDERR:flush()
end

dofile("_SimpleGraphic.def.lua")

-- HeadlessWrapper 提供但 _SimpleGraphic.def.lua 没有的
function GetVirtualScreenSize() return 1920, 1080 end

local orig_require = require
function require(name)
	if name == "lcurl.safe" or name == "lcurl" then return nil end
	return orig_require(name)
end

-- _SimpleGraphic.def.lua 的 LoadModule/PLoadModule 是空桩，必须自己实现
local function _pob_loadfile(nm)
	local cands = { nm, nm .. ".lua" }
	for _, c in ipairs(cands) do
		local f = loadfile(c)
		if f then return f end
	end
	return nil, "cannot open " .. tostring(nm)
end
function LoadModule(nm, ...)
	local f, e = _pob_loadfile(nm)
	if not f then
		error("LoadModule() error loading '" .. tostring(nm) .. "': " .. tostring(e))
	end
	if nm == "GameVersions" then
		local _res = { f(...) }
		local _tv = os.getenv("POB2_TREE_VERSION")
		if _tv and _tv ~= "" and treeVersionList then
			for _i = 1, #treeVersionList do
				if treeVersionList[_i] == _tv then
					latestTreeVersion = _tv
					break
				end
			end
		end
		return unpack(_res)
	end
	return f(...)
end
function PLoadModule(nm, ...)
	local f, e = _pob_loadfile(nm)
	if f then return PCall(f, ...) end
	error("PLoadModule() error loading '" .. tostring(nm) .. "': " .. tostring(e))
end

__callbackTable__ = __callbackTable__ or {}
function runCallback(name, ...)
	if __callbackTable__[name] then return __callbackTable__[name](...)
	elseif __mainObject__ and __mainObject__[name] then return __mainObject__[name](__mainObject__, ...) end
end

-- ConPrintf 收集器：必须在引擎启动【之前】装好，
-- 因为 missing node 是天赋树加载时打印的（与角色无关，是树数据自身的连接器缺口）。
local _conLog = {}
local _origConPrintf = ConPrintf
function ConPrintf(fmt, ...)
	local ok, s = pcall(string.format, fmt, ...)
	if ok and type(s) == "string" then
		_conLog[#_conLog + 1] = s
	else
		_conLog[#_conLog + 1] = tostring(fmt)
	end
	return _origConPrintf(fmt, ...)
end

dofile("Launch.lua")
__mainObject__.continuousIntegrationMode = os.getenv("CI")
runCallback("OnInit")
runCallback("OnFrame")
build = __mainObject__.main.modes["BUILD"]

-- 弹窗收集器：#2769 的 unrecognisedGems 走这条路，正文里逐行列出认不出的宝石
local _popups = {}
if type(main) == "table" and main.OpenMessagePopup then
	main.OpenMessagePopup = function(self, title, body)
		_popups[#_popups + 1] = { title = tostring(title), body = tostring(body or "") }
	end
end

local function readAll(path)
	local f = io.open(path, "rb")
	if not f then return nil end
	local t = f:read("*a")
	f:close()
	return t
end

local json = require("dkjson")
local INPUT = (arg and arg[2]) or "char_data.json"
local raw = readAll(INPUT)
if not raw then
	io.stdout:write("@@@IMPORT_GAPS@@@" .. json.encode({ error = "读不到 char_data: " .. tostring(INPUT) }) .. "\n")
	io.stdout:flush()
	return
end
local data = json.decode(raw)

local adapterPath = (arg and arg[4]) or "pob2_adapter.lua"
adapterPath = adapterPath:gsub("\\", "/")
local adapter = dofile(adapterPath)
adapter.apply(build, data)
build.importTab:ImportItemsAndSkills(data)
build.importTab:ImportPassiveTreeAndJewels(data)
adapter.allocTree(build, data)

local out = {
	popups = _popups,
	conlog = _conLog,
	popupCount = #_popups,
	conlogCount = #_conLog,
}
io.stdout:write("@@@IMPORT_GAPS@@@" .. json.encode(out) .. "\n")
io.stdout:flush()
'''


CAT_LABEL = {
    CAT_GEM: "技能/辅助宝石",
    CAT_BASE: "装备基底",
    CAT_TREE: "天赋树节点",
    CAT_PASSIVE: "角色天赋节点落空",
}


def _load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def _has_cjk(text):
    return any("\u4e00" <= ch <= "\u9fff" for ch in str(text or ""))


def _classify(name, known, en2cn, cn2ens, kind_label):
    """把一个 PoB2 不认的名字分成「纯 PoB2 缺口」或「我们词典可补」。"""
    if _has_cjk(name):
        return DICT_FIXABLE, "名字里还有中文：词典里没有这一条的中文名映射，原样送进了 PoB2"
    cn = en2cn.get(name)
    if cn:
        alts = [e for e in cn2ens.get(cn, []) if e != name and e in known]
        if alts:
            return DICT_FIXABLE, "同一个中文名「%s」还有 PoB2 认识的英文名：%s" % (cn, "、".join(alts))
    return POB2_GAP, "PoB2 的表里没有这个%s" % kind_label


class _Ctx:
    """判定用的对照表（PoB2 认识的集合 + 我们词典的映射）。"""

    def __init__(self, engine=None):
        from engine_data import pob2_base_names
        from verify_lexicon import ggg_gems

        skill, support = ggg_gems()
        self.gem_pob2 = set(skill) | set(support)
        self.base_pob2 = set(pob2_base_names(engine))

        doms = (_load_json(DATA / "lexicon.json", {}) or {}).get("domains") or {}
        self.gem_en2cn = {}
        for d in ("gem_skill", "gem_support"):
            for en, cn in ((doms.get(d) or {}).get("en") or {}).items():
                self.gem_en2cn.setdefault(en, cn)
        self.gem_cn2ens = {}
        for f in ("skill_bulk.json", "support_gem_bulk.json"):
            for r in (_load_json(DATA / f, []) or []):
                self._add(self.gem_cn2ens, r.get("cn"), r.get("en"))

        self.base_en2cn = {}
        self.base_cn2ens = {}
        for r in (_load_json(DATA / "base_cn_en_full.json", []) or []):
            self._add(self.base_cn2ens, r.get("cn"), r.get("en"))
            if r.get("cn") and r.get("en"):
                self.base_en2cn.setdefault(r["en"], r["cn"])
        for cn, en in (_load_json(DATA / "base_types_cn_en.json", {}) or {}).items():
            self._add(self.base_cn2ens, cn, en)
            if en:
                self.base_en2cn.setdefault(en, cn)

    @staticmethod
    def _add(m, cn, en):
        if not cn or not en:
            return
        lst = m.setdefault(cn, [])
        if en not in lst:
            lst.append(en)


def run_probe(char_path, tree_version="", engine=None, timeout=420):
    """跑一次导入探针，返回引擎上报的原始内容。"""
    from engine_data import engine_dir

    eng = Path(engine) if engine else engine_dir()
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    if tree_version:
        env["POB2_TREE_VERSION"] = tree_version
    # 探针写成临时文件再跑，跑完删掉（工具本身不落任何产物）
    fd, tmp = tempfile.mkstemp(prefix="pob_import_gaps_", suffix=".lua")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(_PROBE_LUA)
        cmd = [sys.executable, str(HERE / "run_lua.py"), str(eng), tmp,
               str(char_path), "1", str(HERE / "pob2_adapter.lua")]
        proc = subprocess.run(cmd, cwd=str(HERE), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=env, timeout=timeout)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    out = proc.stdout or ""
    i = out.find(MARKER)
    if i < 0:
        raise RuntimeError("探针没有输出标记（exit=%s）\nstdout 尾部: %s\nstderr 尾部: %s"
                           % (proc.returncode, out[-600:], (proc.stderr or "")[-600:]))
    payload = out[i + len(MARKER):].split("\n", 1)[0].strip()
    try:
        return json.loads(payload), proc
    except Exception as e:
        raise RuntimeError("探针输出不是合法 JSON: %s（原文 %s）" % (e, payload[:300]))


def parse_reports(payload, ctx):
    """从引擎上报的原始内容里解析三类缺口。

    这三类都是 PoB2 自己报的（#2769 及同批的另两处）：
      skill_or_support  认不出的技能/辅助宝石（弹窗正文逐行列出）
      item_base         认不出的装备基底（ConPrintf）
      tree_node         天赋树连接指向的节点不存在（ConPrintf，与角色无关）
    """
    gaps = []
    popups = payload.get("popups")
    if not isinstance(popups, list):
        popups = []
    for p in popups:
        if (p.get("title") or "") != "Unrecognised Gems":
            continue
        for line in (p.get("body") or "").split("\n"):
            name = line.strip()
            if not name:
                continue
            low = name.lower()
            if "not recognised" in low or "not recognized" in low:
                continue
            cls, why = _classify(name, ctx.gem_pob2, ctx.gem_en2cn, ctx.gem_cn2ens, "技能/辅助宝石")
            gaps.append({"category": CAT_GEM, "name": name, "source": "pob2_report",
                         "classification": cls, "reason": why,
                         "cn": ctx.gem_en2cn.get(name),
                         "where": "skills[].socketedItems[]"})

    for line in (payload.get("conlog") or []):
        line = str(line)
        m = re.match(r"^Unrecognised base in imported item:\s*(.+?)\s*$", line)
        if m:
            name = m.group(1)
            cls, why = _classify(name, ctx.base_pob2, ctx.base_en2cn, ctx.base_cn2ens, "基底")
            gaps.append({"category": CAT_BASE, "name": name, "source": "pob2_report",
                         "classification": cls, "reason": why,
                         "cn": ctx.base_en2cn.get(name),
                         "where": "equipment[].baseName"})
            continue
        m = re.match(r"^missing node\s+(\S+)\s*$", line)
        if m:
            gaps.append({"category": CAT_TREE, "name": m.group(1), "source": "pob2_report",
                         "classification": POB2_GAP,
                         "reason": "PoB2 天赋树数据里这条连接指向的节点不存在（树数据自身的缺口，与角色无关）",
                         "cn": None, "where": "TreeData/<ver>/tree.lua"})

    return gaps


def compute_passive_gaps(char, tv, engine=None):
    """角色用到的天赋节点里 PoB2 树里没有的那些。

    PoB2 对未知的被动 hash 是静默忽略的（不报错也不上报），
    所以这一类只能由工具自己比对树节点表。
    """
    from engine_data import tree_nodes

    gaps = []
    nodes = set()
    if tv:
        try:
            nodes = set(tree_nodes(engine=engine, version=tv))
        except Exception:
            nodes = set()
    ps = char.get("passives") or {}
    reason = "国服已用这个天赋节点，PoB2 的 %s 树里没有（PoB2 对未知 hash 静默忽略，不会上报）" % tv
    for nid in (ps.get("hashes") or []):
        if str(nid) not in nodes:
            gaps.append({"category": CAT_PASSIVE, "name": str(nid), "source": "computed",
                         "classification": POB2_GAP, "reason": reason,
                         "cn": None, "where": "passives.hashes"})
    for setname, ids in (ps.get("specialisations") or {}).items():
        for nid in (ids or []):
            if str(nid) not in nodes:
                gaps.append({"category": CAT_PASSIVE, "name": str(nid), "source": "computed",
                             "classification": POB2_GAP, "reason": reason,
                             "cn": None, "where": "passives.specialisations.%s" % setname})

    return gaps


def collect(char_path, engine=None):
    """跑一次导入，收集三类 PoB2 上报 + 一类工具自算的缺口。"""
    char_path = Path(char_path)
    char = _load_json(char_path, {}) or {}
    tv = char.get("treeVersion") or ""
    payload, _proc = run_probe(char_path, tree_version=tv, engine=engine)
    ctx = _Ctx(engine)
    gaps = parse_reports(payload, ctx)
    gaps.extend(compute_passive_gaps(char, tv, engine=engine))

    by_cat = {}
    for g in gaps:
        by_cat[g["category"]] = by_cat.get(g["category"], 0) + 1
    return {
        "char_data": str(char_path),
        "tree_version": tv,
        "engine_dir": str(engine) if engine else None,
        "summary": {
            "total": len(gaps),
            "pob2_gap": sum(1 for g in gaps if g["classification"] == POB2_GAP),
            "dictionary_fixable": sum(1 for g in gaps if g["classification"] == DICT_FIXABLE),
            "by_category": by_cat,
        },
        "gaps": gaps,
    }


def print_human(res):
    s = res["summary"]
    print("PoB2 导入缺口清单")
    print("  角色数据: %s" % res["char_data"])
    print("  树版本:   %s" % (res["tree_version"] or "(未标注)"))
    print("")
    print("  纯 PoB2 缺口: %d 条" % s["pob2_gap"])
    print("  我们词典可补: %d 条" % s["dictionary_fixable"])
    for cls in (POB2_GAP, DICT_FIXABLE):
        rows = [g for g in res["gaps"] if g["classification"] == cls]
        if not rows:
            continue
        title = "纯 PoB2 缺口（等上游补数据）" if cls == POB2_GAP else "我们词典可补"
        print("")
        print("  %s" % title)
        for cat in (CAT_GEM, CAT_BASE, CAT_TREE, CAT_PASSIVE):
            sub = [g for g in rows if g["category"] == cat]
            if not sub:
                continue
            print("    %s: %d 条" % (CAT_LABEL[cat], len(sub)))
            for g in sub:
                extra = ("（%s）" % g["cn"]) if g.get("cn") else ""
                print("      %s%s  %s" % (g["name"], extra, g["reason"]))


def _resolve_char(a):
    if a.char:
        p = Path(a.char)
        if p.is_dir():
            p = p / "char_data.json"
        if p.is_file():
            return p
        raise SystemExit("找不到 char_data: %s" % p)
    if a.data_dir:
        p = Path(a.data_dir) / "char_data.json"
        if p.is_file():
            return p
        raise SystemExit("角色目录里没有 char_data.json: %s" % a.data_dir)
    from test_paths import resolve_role_data
    d = Path(resolve_role_data())
    p = d / "char_data.json"
    if not p.is_file():
        raise SystemExit("没有可用的角色产物目录（用 --data-dir 指定）")
    return p


def main():
    ap = argparse.ArgumentParser(description="列全 PoB2 导入时认不出的技能/基底/树节点")
    ap.add_argument("--char", default=None, help="char_data.json 路径，或角色产物目录")
    ap.add_argument("--data-dir", default=None, help="角色产物目录（含 char_data.json）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--engine", default=None, help="覆盖 PoB2 引擎目录")
    a = ap.parse_args()
    char_path = _resolve_char(a)
    res = collect(char_path, engine=a.engine)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print_human(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
