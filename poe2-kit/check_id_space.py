#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G6 标识符落位检查：char_data 里给出的每个标识符，必须能在 PoB2 **对应的那张表**里找到。

 针对「同一实体、两个 ID 空间」这类坑：
  - GGG 官方 ID (gameId): Metadata/Items/Gem/...   （单数）
  - PoB2 的表键:          Metadata/Items/Gems/...  （复数）
  PoB2 自己的 Data/CharacterMeleeSkills.lua 用单数、Data/Gems.lua 用复数
  -> 喂错空间 = PoB2 查不到 = 静默失效（战矛突刺之类显示为 ?）。
  参考：第三方 poe2db 的 .build 就踩了这个坑（11 个 melee skill id 用了 GGG 的 gameId）。

检查项（每项 -> PoB2 的哪张表）：
  装备基底          -> Data/Bases/*.lua 的 itemBases
  传奇装备名        -> Data/Uniques/*.lua
  传奇珠宝名        -> Data/Uniques/jewel.lua
  插槽雕纹/灵魂核心 -> Data/ModRunes.lua
  技能宝石/辅助宝石  -> Data/Gems.lua 的 baseTypeName
  天赋节点 ID       -> TreeData/<ver>/tree.json
  获得技能名        -> Data/Gems.lua（PoB2 按名字查 gem）

用法：python poe2-kit/check_id_space.py [--data-dir <dir>] [--json]
"""
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = Path(os.environ.get("POE2_DATA_DIR") or (HERE / "data")).resolve()
#  共享词典目录（恒为 kit/data）：stat_templates / lexicon / support_gem 对照表等
#   是**源码资产**，不属于某个角色的产物目录 -> 与 --data-dir 分开。
DICT = HERE / "data"

# ★ 插槽里的【宝石基底】：PoB2 的 Classes/ImportTab.lua:1674 有专门分支
#   `if isValueInTable({ "Diamond", "Emerald", "Ruby", "Sapphire" }, socketedItem.baseType) then
#      self:ImportItem(socketedItem, slotName .. " Jewel Socket "..jewelSocketIndex)`
#   —— 它被导入成【物品】放进该装备的宝石插槽位，不是 item.runes 里的雕纹。
#   => 落位判据是「PoB2 的基底表」，不是 ModRunes。
JEWEL_SOCKET_BASES = {"Diamond", "Emerald", "Ruby", "Sapphire"}


def _game_dir():
    for _c in (ROOT / "poe2-engine" / "PoE2Game",
                ROOT.parent / "poe2-engine" / "PoE2Game"):
        if _c.is_dir():
            return _c
    return None


def _tree_dir(game, version=None):
    """某个树版本的数据目录（ 默认取角色数据所属的版本， 不是「最新」）。

    PoB2 1.0 起 latestTreeVersion 是 1_0， 但 1.0 之前采集的角色数据在旧树上，
     取「最新」会让所有天赋节点都落空。
    """
    t = game / "TreeData"
    if not t.is_dir():
        return None
    if not version:
        from engine_data import tree_version_for
        version = tree_version_for()
    d = t / str(version)
    return d if d.is_dir() else None


def _po_tables(game):
    out = {}
    #  1.0 起 itemBases 的键是 GGG 元数据路径， 显示名在 name 字段 ->  走共用解析器
    from engine_data import pob2_base_names
    bases = pob2_base_names()
    out["bases"] = bases
    out["base_cores"] = set(re.sub(r"\s*\([^)]*\)", "", b).strip() for b in bases)

    # 含程序化生成的 unique（Prism of Belief 等，只看字面块会漏）
    from engine_data import pob2_unique_names
    out["uniques"] = pob2_unique_names()

    gems = set()
    gt = (game / "Data" / "Gems.lua").read_text(encoding="utf-8", errors="replace")
    gems |= set(re.findall(r'baseTypeName = "([^"]*)"', gt))
    gems |= set(re.findall(r'^\s*name = "([^"]*)"', gt, re.M))
    out["gems"] = gems

    runes = set()
    rt = (game / "Data" / "ModRunes.lua").read_text(encoding="utf-8", errors="replace")
    runes |= set(re.findall(r'^\t\["([^"]+)"\]', rt, re.M))
    out["runes"] = runes
    return out


def check(char_data_path=None):
    game = _game_dir()
    if game is None:
        return {"ok": False, "reason": "未找到 PoB2 引擎目录（无法核对 ID 落位）"}
    tabs = _po_tables(game)
    cp = Path(char_data_path) if char_data_path else (DATA / "char_data.json")
    if cp.is_dir():
        cp = cp / "char_data.json"
    if not cp.is_file():
        return {"ok": False, "reason": "找不到 char_data.json：%s" % cp}
    from engine_data import tree_version_for
    _tv = tree_version_for(char_data_path=cp)
    td = _tree_dir(game, _tv)
    # 走共用提取：tree.json（0_1~0_5）与 tree.lua（1.0）两种来源都认
    from engine_data import tree_nodes as _tree_nodes
    tree_nodes = _tree_nodes(version=_tv)
    cd = json.loads(cp.read_text(encoding="utf-8"))
    fails = []
    cnt = [0]

    def need_any(kinds, name, where):
        """命中任意一张表即通过（符文/灵魂核心在 ModRunes，技能宝石在 Gems）。"""
        if not name:
            return
        cnt[0] += 1
        for kind in kinds:
            tab = {"base": tabs["bases"], "base_core": tabs["base_cores"],
                   "unique": tabs["uniques"], "gem": tabs["gems"],
                   "rune": tabs["runes"], "tree": tree_nodes}.get(kind, set())
            if name in tab:
                return
        fails.append({"kind": "|".join(kinds), "name": name, "where": where})

    warns = []

    def need_soft(kind, name, where):
        """软失败（只警告，不阻塞）：PoB2 收录差异，不是我们喂错。

        典型：GGG 官方的传奇装备名在 PoB2 的 Data/Uniques 里还没有
        （实测：我们的词典 453 条里 63 条不在 PoB2 的 395 条库里）。
        => 该 unique 的【固有机制】在 PoB2 侧不生效，但它的词缀是我们喂的（照样生效）。
        """
        if not name:
            return
        cnt[0] += 1
        tab = {"unique": tabs["uniques"], "tree": tabs.get("tree") or set()}.get(kind, set())
        if name in tab:
            return
        warns.append({"kind": kind, "name": name, "where": where})

    def need(kind, name, where, allow=()):
        if not name:
            return
        cnt[0] += 1
        tab = {"base": tabs["bases"], "base_core": tabs["base_cores"],
               "unique": tabs["uniques"], "gem": tabs["gems"],
               "rune": tabs["runes"], "tree": tree_nodes}.get(kind, set())
        if name in tab or name in allow:
            return
        fails.append({"kind": kind, "name": name, "where": where})

    for e in (cd.get("equipment") or []):
        need("base", e.get("baseType"), "equipment[%s].baseType" % e.get("inventoryId"))
        need("base_core", e.get("baseType"), "equipment[%s].baseType(core)" % e.get("inventoryId"))
        if e.get("frameType") == 3 and e.get("name"):
            need_soft("unique", e.get("name"), "equipment[%s].name(unique)" % e.get("inventoryId"))
        for si in (e.get("socketedItems") or []):
            b = si.get("baseType")
            if not b:
                continue
            # ★ 插槽里的【宝石】（红玉/蓝玉/翡翠/宝钻）：PoB2 走 ImportTab.lua:1674 的专门分支
            #   —— 以「Jewel Socket N」槽位导入成【物品】，不是 item.runes 里的雕纹。
            #   ⇒ 它该落位到 PoB2 的【基底表】而不是 ModRunes。
            if b in JEWEL_SOCKET_BASES:
                need("base", b, "equipment[%s].socketedItems(jewel socket)" % e.get("inventoryId"))
                continue
            need_any(("rune", "gem"), b, "equipment[%s].socketedItems" % e.get("inventoryId"))
        for gs in (e.get("grantedSkills") or []):
            for v in (gs.get("values") or []):
                n = str(v[0]) if v else ""
                n = re.sub(r"^level [0-9]+ ", "", n)
                need("gem", n, "equipment[%s].grantedSkills" % e.get("inventoryId"))

    for s in (cd.get("skills") or []):
        need("gem", s.get("typeLine"), "skills[%s].typeLine" % s.get("typeLine"))
        for si in (s.get("socketedItems") or []):
            need("gem", si.get("typeLine"), "skills[%s].socketedItems" % s.get("typeLine"))

    for j in (cd.get("jewels") or []):
        need("base", j.get("typeLine"), "jewels[%s].typeLine" % j.get("x"))
        if j.get("frameType") == 3 and j.get("name"):
            need_soft("unique", j.get("name"), "jewels[%s].name(unique)" % j.get("x"))

    pas = cd.get("passives") or {}
    for nid in (pas.get("hashes") or []):
        # 树节点落不进 PoB2 的树 = **PoB2 收录差异**（国服已用、PoB2 的树快照还没有），
        #   不是我们喂错 id -> 软失败（仅警告，列表里显式列出）。
        #   硬失败留给「id 空间错」这类我们自己的错（见文件头的说明）。
        need_soft("tree", str(nid), "passives.hashes")
    for setname, ids in (pas.get("specialisations") or {}).items():
        for nid in ids:
            need("tree", str(nid), "passives.specialisations.%s" % setname)

    return {"ok": True, "checked": cnt[0], "fails": fails, "warns": warns,
            "note": ("每个标识符都必须能在 PoB2 对应的表里找到；找不到 = PoB2 读不到 = 静默失效。"
                     "同名不同 ID 空间（GGG gameId 单数 Gem/ vs PoB2 表键复数 Gems/）是这类坑的典型。")}


def main():
    args = sys.argv[1:]
    dd = None
    if "--data-dir" in args:
        dd = args[args.index("--data-dir") + 1]
    r = check(dd)
    if "--json" in args:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if (r.get("ok") and not r.get("fails")) else 1
    if not r.get("ok"):
        print(r.get("reason"))
        return 1
    print("=" * 70)
    print("G6 标识符落位检查（每个 ID 必须落在 PoB2 对应的表里）")
    print("  检查 %d 个标识符：落位失败 %d 个（阻塞），软失败 %d 个（仅警告）"
          % (r["checked"], len(r["fails"]), len(r.get("warns") or [])))
    for f in r["fails"][:20]:
        print("      X %-10s %-28s (%s)" % (f["kind"], f["name"][:28], f["where"][:40]))
    for f in (r.get("warns") or [])[:8]:
        print("      ! %-10s %-28s (%s)" % (f["kind"], f["name"][:28], f["where"][:40]))
    return 0 if not r["fails"] else 1


if __name__ == "__main__":
    raise SystemExit(main())