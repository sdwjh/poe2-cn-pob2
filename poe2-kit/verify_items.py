#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""物品级验收：PoB2 的 armourData  vs  腾讯 GetEquipments.properties（游戏原值）

这是【纯游戏原值 vs 纯游戏原值】的比对 —— 不涉及截图、不涉及腾讯 AI 面板，
因此是对转换层正确性最硬的证明。

用法:
  python poe2-kit/verify_items.py
      当前角色：data/char_data.json，样本目录按角色身份(name+level)在 samples/ 下自动匹配
  python poe2-kit/verify_items.py --char data/char_data2.json --samples samples/poe2-cn-wegame-char2
      指定数据与样本
  python poe2-kit/verify_items.py --all
      历史基线：char1 + char2 双角色回归（固定样本目录）

为什么改成"当前角色"模式：闸门 G4 以前硬编码 char1/char2 两个角色，
查别的角色时会拿 char1 的样本去对当前角色的数据 -> 必然对不上 -> 闸门红 -> 整链拒绝。
现在默认按角色身份自动匹配样本，查任何角色都能对得上。
"""
import json, subprocess, re, sys
import _proc  # noqa: E402  (无弹窗子进程)
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE.parent / "samples"
PY = sys.executable
PROBE = HERE / "diag_item.lua"
# PoB2 武器槽命名（Classes/ItemsTab.lua:32 baseSlots + :2696-2699）：
#   "Weapon 1"=set1 主手, "Weapon 2"=set1 副手, "Weapon 1 Swap"=set2 主手, "Weapon 2 Swap"=set2 副手
# 国服 inventoryId: Weapon=set1 主手, Offhand=set1 副手, Weapon2=set2 主手, Offhand2=set2 副手
SLOTMAP = {"Helmet":"Helm","Body Armour":"BodyArmour","Gloves":"Gloves","Boots":"Boots",
  "Weapon 1":"Weapon","Weapon 2":"Offhand","Weapon 1 Swap":"Weapon2","Weapon 2 Swap":"Offhand2",
  "Amulet":"Amulet","Belt":"Belt","Ring 1":"Ring","Ring 2":"Ring2","Flask 1":"Flask"}
PROP = {"Armour":"护甲","Evasion":"闪避","EnergyShield":"能量护盾","Ward":"符文结界"}
# 历史基线（--all）：固定角色 + 固定样本目录
LEGACY = [("char1", "char_data.json", 1, "poe2-cn-wegame"),
          ("char2", "char_data2.json", 3, "poe2-cn-wegame-char2")]


from sample_match import role_of_sample as _role_of_sample, match_sample


def main_group_of(cd_path):
    """探针的主技能组：优先取结构层主输出组，没有就退回 1（物品原值与组无关）。"""
    st = HERE / "build_structure.json"
    if st.is_file():
        try:
            s = json.loads(st.read_text(encoding="utf-8"))
            gid = (s.get("main_damage_skill") or {}).get("socket_group_id")
            if gid:
                return int(gid)
        except Exception:
            pass
    return 1


def run_case(tag, cdf, gi, sdir, data_dir=None):
    """跑一个角色的物品级比对，返回 (一致数, 总数)。"""
    # ★ data_dir 必须贯穿进来：--data-dir 指定的产物目录（角色隔离用）
    cd_path = (Path(data_dir) if data_dir else (HERE / "data")) / cdf
    if not cd_path.is_file():
        print("%s 跳过：缺少 %s" % (tag, cdf))
        return 0, 0
    pr = _proc.run([PY, str(HERE / "run_lua.py"), str(HERE.parent / "poe2-engine" / "PoE2Game"),
                         str(PROBE), str(cd_path.resolve()), str(gi), str(HERE / "pob2_adapter.lua")],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    ls = [l for l in pr.stdout.splitlines() if l.strip().startswith("{")]
    if not ls:
        print("%s 探针失败（PoB2 引擎未就位？）：%s" % (tag, (pr.stderr or "")[-300:]))
        return 0, 0
    j = json.loads(ls[-1])
    eq = json.loads((Path(sdir) / "GetEquipments.json").read_text(encoding="utf-8"))
    game = {}
    for e in eq["equipments"]:
        g = {}
        for p in (e.get("properties") or []):
            m = re.match(r"^\[([^|\]]+)", str(p.get("name") or ""))
            if m and p.get("values"):
                try: g[m.group(1)] = float(p["values"][0][0])
                except Exception: pass
        game[e["inventoryId"]] = g
    cd = json.loads(cd_path.read_text(encoding="utf-8"))
    who = (cd.get("character") or {}).get("name") or "?"
    # 身份校验：样本角色与数据角色不是同一个人就跳过（拿错样本比会得到误导的 XX）
    sid = _role_of_sample(sdir)
    if sid and who and sid[0] != who:
        print("%s 跳过：样本角色=%s 与数据角色=%s 不一致（不拿错样本硬比）" % (tag, sid[0], who))
        return 0, 0
    print("=" * 70)
    print("%s  物品级：PoB2 armourData  vs  腾讯 GetEquipments.properties（游戏原值）  角色=%s  样本=%s"
          % (tag, who, Path(sdir).name))
    print("=" * 70)
    ok = tot = 0
    for it in j.get("items") or []:
        gid = SLOTMAP.get(it["slot"])
        g = game.get(gid) or {}
        parts = []
        for k in ("Armour", "Evasion", "EnergyShield", "Ward"):
            a = it.get(k) or 0
            b = g.get(k) or 0
            if a == 0 and b == 0: continue
            tot += 1
            mk = "OK" if abs(a - b) < 0.5 else "XX"
            if mk == "OK": ok += 1
            parts.append("%s %g/%g %s" % (PROP[k], a, b, mk))
        if parts:
            print("  %-13s %-27s %s" % (it["slot"], str(it["base"])[:26], "  |  ".join(parts)))
    return ok, tot


def main(argv):
    if "--all" in argv:
        cases = []
        for tag, cdf, gi, sd in LEGACY:
            sdir = S / sd
            if not sdir.is_dir():
                print("%s 跳过：缺少样本目录 %s" % (tag, sd))
                continue
            cases.append((tag, cdf, gi, sdir, None))
        if not cases:
            print("没有可跑的历史基线样本（samples/poe2-cn-wegame*），先准备样本。")
            return 1
    else:
        cdf = "char_data.json"
        sdir = None
        data_dir = HERE / "data"
        i = 0
        while i < len(argv):
            if argv[i] == "--char" and i + 1 < len(argv):
                cdf = argv[i + 1]; i += 2; continue
            if argv[i] == "--samples" and i + 1 < len(argv):
                sdir = Path(argv[i + 1]); i += 2; continue
            if argv[i] == "--data-dir" and i + 1 < len(argv):
                data_dir = Path(argv[i + 1]); i += 2; continue
            i += 1
        cd_path = data_dir / cdf
        if not cd_path.is_file():
            print("找不到当前角色数据：%s（先跑转换器/管线）" % cd_path)
            return 1
        if sdir is None:
            sdir, err = match_sample(cd_path)
            if err:
                print(err)
                return 1
        else:
            sdir = sdir.resolve()
            if not (sdir / "GetEquipments.json").is_file():
                print("样本目录不可用（缺 GetEquipments.json）：%s" % sdir)
                return 1
        cases = [("当前角色", cdf, main_group_of(cd_path), sdir, data_dir)]
    ok = tot = 0
    for tag, cdf, gi, sdir, _dd in cases:
        a, b = run_case(tag, cdf, gi, sdir, _dd)
        ok += a; tot += b
    print("=" * 70)
    print("★★ 物品级一致 %d / %d" % (ok, tot))
    return 0 if tot and ok == tot else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
