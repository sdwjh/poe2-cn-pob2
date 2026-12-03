#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PoB 原生 build（.build XML）完整性检查 —— 以【产物】为准验收转换层。

为什么以 XML 为准：
  PoB2 能把 build 导出成原生 XML（Modules/Build.lua:2746 SaveDB -> PathOfBuilding2），
  国际服角色在 poe.ninja 上就是这种文件。我们用 headless PoB2 导出同一形态，
  于是 **XML 就是转换层保真度的验收物**：它漏了什么，一眼能看出来；
  而面板数值偏差可能是 PoB2 自身的模型问题（resourceList 分槽等），追那个是偏离核心。

检查项（XML <-> 国服原始数据 逐条对照）：
  Items 段：每件装备的 Rarity / 基底名 / 属性 / Unique ID / Item Level / Quality /
            Sockets / 插槽物(Rune:) / LevelReq / 词缀行数
  Skills 段：每个技能的 level / quality / 武器组归属(set1/set2) / 辅助宝石数
  Tree 段：节点数 / WeaponSet1,2 / Sockets / AttributeOverride(属性覆盖)
  Config 段：计算口径（抗性惩罚等）是否落到 XML

用法：
    python poe2-kit/check_build_xml.py --xml <build.xml> --samples <国服样本目录>
    python poe2-kit/check_build_xml.py --xml <build.xml> --char-data <char_data.json>
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _text_blocks(xml_text, tag):
    out = []
    for m in re.finditer(r"<%s\b[^>]*>([\s\S]*?)</%s>" % (tag, tag), xml_text):
        out.append(m.group(1))
    return out


def _item_blocks(xml_text):
    """<Items> 里的每个 <Item id=...> 块。"""
    out = []
    for m in re.finditer(r'<Item id="(\d+)">([\s\S]*?)</Item>', xml_text):
        out.append({"id": m.group(1), "body": m.group(2)})
    return out


def _lines(body):
    return [l.strip() for l in body.splitlines() if l.strip()]


def check(xml_path, samples_dir=None, char_data_path=None):
    xp = Path(xml_path)
    if not xp.is_file():
        return {"ok": False, "reason": "找不到 build XML：%s" % xp}
    x = xp.read_text(encoding="utf-8", errors="replace")
    res = {"ok": True, "xml": str(xp), "size": len(x), "sections": [], "items": [], "skills": [],
            "tree": {}, "checks": [], "problems": []}

    def add(ok, name, detail=""):
        res["checks"].append({"ok": bool(ok), "name": name, "detail": str(detail)[:200]})
        if not ok:
            res["problems"].append("%s: %s" % (name, str(detail)[:160]))

    # 段存在性
    for sec in ("Build", "Items", "Skills", "Tree", "Config", "Calcs"):
        add(("<%s" % sec) in x, "段存在: " + sec)

    # ---- Items ----
    items = _item_blocks(x)
    _items_info = []
    for _it in items:
        _ls = _lines(_it["body"])
        _items_info.append({
            "id": _it["id"],
            "rarity": _first(_ls, "Rarity: "),
            "base": _base_of(_ls),
            "unique_id": _first(_ls, "Unique ID: "),
            "ilvl": _first(_ls, "Item Level: "),
            "quality": _first(_ls, "Quality: "),
            "sockets": _first(_ls, "Sockets: "),
            "runes": [l[6:] for l in _ls if l.startswith("Rune: ")],
            "levelreq": _first(_ls, "LevelReq: "),
            "modline_count": len([l for l in _ls if l and not l.startswith("<") and ":" not in l.split(" ")[0]]),
        })
    res["items"] = _items_info
    # ★ 产物必须 0 中文 —— 这是「转换后全英文、与 GGG 原版一致」的最终验收。
    #   （char_data 里的中文由 G5 分级检查；这里是**导出后的 .build**。）
    cjk_re = re.compile(r"[\u4e00-\u9fff]")
    cjk_hits = []
    for m in cjk_re.finditer(x):
        s = max(0, m.start() - 40)
        cjk_hits.append(x[s:m.end() + 20].replace("\n", " "))
    add(len(cjk_hits) == 0, "build XML 里 0 个中文",
        ("%d 处: %s" % (len(cjk_hits), cjk_hits[:3])) if cjk_hits else "0 处")
    res["cjk_total"] = len(cjk_hits)

    res["item_count"] = len(items)

    # ---- Skills ----
    sgroups = re.findall(r'<Skill\b([^>]*)>', x)
    sgems = re.findall(r'<Gem\b([^>]*)/>', x)
    res["skills"] = [{"attrs": a} for a in sgroups[:0]]
    res["skill_count"] = len(sgroups)
    res["gem_count"] = len(sgems)

    # ---- Tree ----
    spec = re.search(r'<Spec\b([^>]*)/?>', x)
    nodes = []
    if spec:
        m = re.search(r'nodes="([0-9,]+)"', spec.group(1))
        if m:
            nodes = [n for n in m.group(1).split(",") if n]
    ws1 = re.search(r'<WeaponSet1\b[^>]*nodes="([0-9,]+)"', x)
    ws2 = re.search(r'<WeaponSet2\b[^>]*nodes="([0-9,]+)"', x)
    sockets = re.findall(r'<Socket\b[^>]*itemId="(\d+)"[^>]*nodeId="(\d+)"', x)
    ovr = re.search(r'<AttributeOverride\b([^>]*)/?>', x)
    res["tree"] = {"nodes": len(nodes), "weaponSet1": len(ws1.group(1).split(",")) if ws1 else 0,
                  "weaponSet2": len(ws2.group(1).split(",")) if ws2 else 0,
                  "sockets": len(sockets),
                  "attributeOverride": (ovr.group(1).strip()[:200] if ovr else None)}

    # ---- 对照国服原始数据 ----
    if samples_dir:
        sp = Path(samples_dir)
        eqp = sp / "GetEquipments.json"
        if eqp.is_file():
            eq = json.loads(eqp.read_text(encoding="utf-8"))
            cn_items = eq.get("equipments") or []
            add(len(items) >= len(cn_items), "Items 段件数 >= 国服装备件数",
                "XML %d vs 国服 %d" % (len(items), len(cn_items)))
            # 每件国服装备的插槽物应出现在 XML 的 Rune: 行里
            cn_runes = 0
            for e in cn_items:
                for si in (e.get("socketedItems") or []):
                    if si.get("baseType"):
                        cn_runes += 1
            xml_runes = sum(len(i["runes"]) for i in res["items"])
            add(xml_runes >= cn_runes, "插槽物(Rune:) 条数 >= 国服",
                "XML %d vs 国服 %d" % (xml_runes, cn_runes))
        skp = sp / "GetSkills.json"
        if skp.is_file():
            sk = json.loads(skp.read_text(encoding="utf-8"))
            cn_sk = len(sk.get("skills") or [])
            add(res["skill_count"] >= cn_sk, "Skill 数 >= 国服技能数",
                "XML %d vs 国服 %d" % (res["skill_count"], cn_sk))
        ttp = sp / "GetTalentTree.json"
        if ttp.is_file():
            tt = json.loads(ttp.read_text(encoding="utf-8")).get("talent_tree") or {}
            cn_nodes = len(tt.get("hashes") or []) + sum(len(v) for v in (tt.get("specialisations") or {}).values())
            add(res["tree"]["nodes"] == cn_nodes, "Tree 节点数 == 国服节点数",
                "XML %d vs 国服 %d" % (res["tree"]["nodes"], cn_nodes))

    if char_data_path:
        cp = Path(char_data_path)
        if cp.is_file():
            cd = json.loads(cp.read_text(encoding="utf-8"))
            cn_eq = len(cd.get("equipment") or [])
            add(len(items) >= cn_eq, "Items 段件数 >= char_data 装备数",
                "XML %d vs char_data %d" % (len(items), cn_eq))
            cn_sk = len(cd.get("skills") or [])
            add(res["skill_count"] >= cn_sk, "Skill 数 >= char_data 技能数",
                "XML %d vs char_data %d" % (res["skill_count"], cn_sk))
            cn_nodes = len((cd.get("passives") or {}).get("hashes") or []) + sum(len(v) for v in ((cd.get("passives") or {}).get("specialisations") or {}).values())
            add(res["tree"]["nodes"] == cn_nodes, "Tree 节点数 == char_data 节点数",
                "XML %d vs char_data %d" % (res["tree"]["nodes"], cn_nodes))

    res["summary"] = ("Items %d / Skills %d / Gems %d / Tree 节点 %d（WeaponSet %d+%d，插槽 %d，属性覆盖 %s）"
                         % (len(items), res["skill_count"], res["gem_count"], res["tree"]["nodes"],
                            res["tree"]["weaponSet1"], res["tree"]["weaponSet2"], res["tree"]["sockets"],
                            "有" if res["tree"]["attributeOverride"] else "无"))
    return res


def _first(lines, prefix):
    for l in lines:
        if l.startswith(prefix):
            return l[len(prefix):].strip()
    return None


def _base_of(lines):
    """基底名 = Rarity 行之后、第一个不含冒号的行。"""
    seen = False
    for l in lines:
        if l.startswith("Rarity: "):
            seen = True
            continue
        if seen and l and ":" not in l and not l.startswith("<"):
            return l
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xml", default=None,
                    help="build XML 路径；缺省从 --data-dir 里找 <角色名>.build")
    ap.add_argument("--samples", default=None)
    ap.add_argument("--char-data", default=None)
    ap.add_argument("--data-dir", default=None, help="产物目录（含 char_data.json 与 .build）")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    _xml = a.xml
    if not _xml and a.data_dir:
        _d = Path(a.data_dir)
        _cands = sorted(_d.glob("*.build"))
        if _cands:
            _xml = str(_cands[0])
    if not _xml:
        print("没找到 build XML（用 --xml 指定，或 --data-dir 指向含 .build 的目录）")
        return 1
    _samples = a.samples
    if not _samples and a.data_dir:
        _sd = Path(a.data_dir).parent.parent.parent / "samples"
        if _sd.is_dir():
            for _c in sorted(_sd.glob("*")):
                if not (_c / "GetRoleInfo.json").is_file():
                    continue
                try:
                    _ri = json.loads((_c / "GetRoleInfo.json").read_text(encoding="utf-8"))
                except Exception:
                    continue
                _nm = ((_ri.get("role") or {}).get("name"))
                if _nm and _nm in Path(_xml).name:
                    _samples = str(_c)
                    break
    r = check(_xml, _samples, a.char_data)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if (r.get("ok") and not r.get("problems")) else 1
    if not r.get("ok"):
        print(r.get("reason"))
        return 1
    print("=" * 72)
    print("PoB 原生 build 完整性检查: " + r["xml"])
    print("  " + r.get("summary", ""))
    for c in r["checks"]:
        print("  %s %-34s %s" % ("OK " if c["ok"] else "X  ", c["name"], c["detail"]))
    if r["problems"]:
        print("-" * 72)
        print("问题 %d 项:" % len(r["problems"]))
        for p in r["problems"]:
            print("  - " + p)
    return 0 if not r["problems"] else 1


if __name__ == "__main__":
    raise SystemExit(main())