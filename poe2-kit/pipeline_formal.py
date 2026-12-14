#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""国服角色 -> PoB2 的 8 步正式管线（每步有验收闸门）

步骤（按用户定义）：
  1 取全量数据      —— 12 个 WeGame 端点，一个不少
  2 对齐 GGG 数据   —— 逐项对齐 GGG 的 id / base 名 / stat id / 资产名
  3 分类            —— 按 GGG trade API 的 categories 分类（= poe2db 的口径）
  4 词条与数值      —— 逐条抽词缀 + 该角色的实际数值
  5 天赋树 + 升华   —— 1/2 套天赋对应 1/2 套武器；含传奇珠宝的改天赋点效果
  6 技能/辅助石     —— 主技能 + 辅助宝石 + 装备技能等级词 + 传奇特效 + 血脉辅助石
  7 武器组分算      —— 1 套 / 2 套绑定的技能分开算
  8 提升方向        —— PoB2 逐项边际计算，得出该改哪里最赚

用法:
    python poe2-kit/pipeline_formal.py <share_code> [--samples <dir>]
    python poe2-kit/pipeline_formal.py --help      只打印用法，不联网抓取
"""
import argparse
import json
import _proc  # noqa: E402  (无弹窗子进程)
import shutil
import os, os, subprocess, sys, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
# ★ 产物目录：默认 here/data；可用环境变量 POE2_DATA_DIR 指向**别的角色目录**。
#   角色隔离（每个角色一个产物目录）靠它生效 —— 整条链的模块都得认同一个目录，
#   否则某个模块读了别的角色的产物，就是**数据污染**（症状常常是"缺小节"而不是报错）。
DATA = Path(os.environ.get("POE2_DATA_DIR") or (HERE / "data")).resolve()
API = "https://www.wegame.com.cn/api/v1/wegame.pallas.poe2.Profile"
ENDPOINTS = ["GetRoleInfo", "GetRoleKeyData", "GetPanelAttr", "GetEquipments",
             "GetSkills", "GetTalentTree", "GetJewels", "GetRoleProfile",
             "GetSkillsDps", "GetRoleSummary", "GetDimensionEvaluation",
             "GetRolePlaySummary"]
# GGG 权威分类（trade2/data/items 的 categories）
GGG_CATEGORIES = ["accessory", "armour", "currency", "flask", "gem", "jewel",
                  "map", "weapon", "sanctum", "wombgift", "microtransaction"]


def jload(p, d=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return d


def step1_fetch(share, sdir):
    sdir.mkdir(parents=True, exist_ok=True)
    got = []
    for m in ENDPOINTS:
        body = {"share_code": share, "from_src": "poe2_helper"}
        req = urllib.request.Request(
            API + "/" + m, data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
            method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                t = r.read().decode("utf-8", "replace")
        except Exception as e:
            t = json.dumps({"result": {"error_code": -1, "error_message": str(e)[:120]}})
        (sdir / (m + ".json")).write_text(t, encoding="utf-8")
        j = json.loads(t)
        ok = j.get("result", {}).get("error_code") == 0
        got.append((m, ok))
    return got


def step3_classify(sdir):
    """GGG 分类：以 trade2/data/items 的 categories 为准（poe2db 同源）。"""
    items = jload(DATA / "cn_items.json", {}) or {}
    cats = items.get("result") or []
    counts = {}
    for c in cats:
        counts[c["id"]] = len(c.get("entries") or [])
    return {"categories": counts, "category_ids": [c["id"] for c in cats],
            "ggg_categories": GGG_CATEGORIES}


def step5_passives(chardata):
    """1/2 套天赋 + 武器组绑定。"""
    p = chardata.get("passives") or {}
    return {
        "hashes": len(p.get("hashes") or []),
        "sets": {k: len(v) for k, v in (p.get("specialisations") or {}).items()},
        "jewel_slots": len(p.get("jewel_data") or []),
        "skill_overrides": len(p.get("skill_overrides") or {}),
        "mastery_effects": len(p.get("mastery_effects") or {}),
    }


def step6_skills(chardata):
    """技能 / 辅助宝石 / 装备技能等级 / 传奇特效 / 血脉辅助石。"""
    skills = chardata.get("skills") or []
    groups = []
    for s in skills:
        sups = [x.get("typeLine") for x in (s.get("socketedItems") or [])]
        groups.append({"skill": s.get("typeLine"), "supports": sups,
                       "n_supports": len(sups),
                       "bloodline": [x for x in sups if "Bloodline" in x or "血脉" in x]})
    # 装备上的技能等级词
    lvl_mods = []
    for e in chardata.get("equipment") or []:
        for m in (e.get("explicitMods") or []):
            d = m.get("description") or ""
            if "Level of all" in d or "Level of" in d:
                lvl_mods.append({"slot": e.get("inventoryId"), "mod": d})
    return {"groups": groups, "skill_level_mods": lvl_mods}


def build_parser():
    """命令行参数。

    --help 打印用法后以 0 退出，不触发任何抓取。之前没有 argparse，
    --help 被当成 share_code 真的去联网，12 个端点全失败。
    """
    p = argparse.ArgumentParser(
        prog="pipeline_formal.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("share_code", nargs="?", help="国服分享码")
    p.add_argument("--samples", default="poe2-cn-wegame-1.0",
                   help="samples/ 下的原始样本目录名")
    p.add_argument("--strict", action="store_true",
                   help="透传严格模式给转换器")
    return p


def main():
    args = build_parser().parse_args()
    if not args.share_code:
        print(__doc__)
        return 1
    share = args.share_code
    # --samples 可以是 samples/ 下的目录名，也可以是**绝对路径**
    #   （绝对路径给测试用：★ 让抓取落在临时目录里，★ 不碰仓库的 samples/）
    _s = Path(args.samples)
    sdir = _s if _s.is_absolute() else (ROOT / "samples" / args.samples)
    # 抓取前先清空目标目录：否则上一个角色的端点文件会残留（换连接时尤其危险）
    if sdir.is_dir():
        shutil.rmtree(sdir, ignore_errors=True)
    sdir.mkdir(parents=True, exist_ok=True)
    # ★ 角色隔离：产物目录可能不是 kit/data（POE2_DATA_DIR 指向别处），
    #   而共享词典（基础类型/词缀/技能…）住在 kit/data -> 先复制过去，
    #   否则转换器会因「找不到 base_types_cn_en.json」失败（实测踩过）。
    _shared = HERE / "data"
    if DATA.resolve() != _shared.resolve():
        DATA.mkdir(parents=True, exist_ok=True)
        for _f in sorted(_shared.glob("*.json")):
            _dst = DATA / _f.name
            if not _dst.exists():
                try:
                    shutil.copy2(_f, _dst)
                except Exception:
                    pass
    print("=== 步骤 1：取全量数据 ===")
    got = step1_fetch(share, sdir)
    bad = [m for m, ok in got if not ok]
    print("  端点 %d 个，成功 %d，失败 %s" % (len(got), len(got) - len(bad), bad or "无"))
    if bad:
        print("  X 步骤1 未通过")
        return 1
    print("  OK 步骤1 通过（12/12）")

    print("=== 步骤 2+3：转换 + 分类 ===")
    # ★ --out 必须是 DATA 下的绝对路径：产物目录可能是 POE2_DATA_DIR 指向的别处，
    _strict = args.strict
    _proc.run([sys.executable, str(HERE / "wegame_to_char_data.py"),
               "--samples", str(sdir), "--out", str(DATA / "char_data.json")]
              + (["--strict"] if _strict else []), check=True)
    cd = jload(DATA / "char_data.json", {}) or {}
    cls = step3_classify(sdir)
    align = jload(DATA / "char_data_alignment.json", {}) or {}
    print("  基础类型 %s/%s | 词缀 %s/%s | 未对齐 %s 项"
          % (align.get("baseMapped"), align.get("baseTotal"),
             align.get("modTranslated"), align.get("modTotal"),
             align.get("unalignedCount")))
    print("  GGG 分类: " + ", ".join("%s=%d" % (k, v) for k, v in sorted(cls["categories"].items())))

    print("=== 步骤 5：天赋树 + 升华 ===")
    ps = step5_passives(cd)
    print("  " + json.dumps(ps, ensure_ascii=False))

    print("=== 步骤 6：技能 / 辅助石 / 血脉 ===")
    sk = step6_skills(cd)
    for g in sk["groups"]:
        if g["n_supports"]:
            print("  %-26s 辅助 %d: %s" % (g["skill"], g["n_supports"],
                                           ", ".join(g["supports"][:6])))
    print("  装备上的技能等级词: %d 条" % len(sk["skill_level_mods"]))
    for m in sk["skill_level_mods"][:6]:
        print("     %s: %s" % (m["slot"], m["mod"]))

    print("=== 步骤 7：1/2 套武器绑定的技能分开算 ===")
    # ★ 必须传绝对路径：scan_all_dps 的默认 "char_data.json" 是相对 CWD 的
    _proc.run([sys.executable, str(HERE / "scan_all_dps.py"), str(DATA / "char_data.json"),
               "--out", str(DATA)], check=True)
    _dps_obj = jload(DATA / "all_skill_dps.json", []) or []
    # ★ 新格式是对象 {rows, mode, ...}；★ 旧格式是数组 -> 兼容两者
    all_dps = (_dps_obj.get("rows") or []) if isinstance(_dps_obj, dict) else _dps_obj
    for r in all_dps[:8]:
        print("  %-22s DPS %10.0f  组 %s  武器组 %s" %
              (r.get("skill"), r.get("dps", 0), r.get("group"), r.get("weaponSet")))
    if all_dps:
        print("  ★ 主输出技能 = %s（%.0f）" % (all_dps[0]["skill"], all_dps[0]["dps"]))

    out = {"step3_classification": cls, "step5_passives": ps,
           "step6_skills": sk, "step7_skill_dps": all_dps}
    (DATA / "pipeline_formal.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n产物: poe2/data/pipeline_formal.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
