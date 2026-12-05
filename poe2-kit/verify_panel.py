#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""面板验收：PoB2 输出 vs 国服 API 游戏连接原值

基准分级：
  A 游戏连接原值 = GetRoleKeyData（角色级）+ GetEquipments.properties（物品级）  <- 唯一基准
  B 腾讯 AI 面板  = GetPanelAttr（含 estimated_*，仅参考）
  C 截图                                                              <- 不用

用法:
  python poe2-kit/verify_panel.py
      当前角色：data/char_data.json，样本目录按角色身份(name+level)在 samples/ 下自动匹配
  python poe2-kit/verify_panel.py --samples samples/poe2-cn-wegame-char3 --ws 2
      指定样本目录与武器组口径

武器组口径（--ws）：
  1 = 第一武器组（默认）。国服属性面板显示的是"当前装备"，实测对应第一武器组。
  2 = 第二武器组（load_probe.lua 的第 6 个参数；以前这里没传，导致两个 ws 返回同一套面板）。
"""
import json, re, subprocess, sys
import _proc  # noqa: E402  (无弹窗子进程)
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable


def jload(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def num(v):
    if v is None:
        return None
    try:
        return float(str(v).replace("%", ""))
    except Exception:
        return None


from sample_match import role_of_sample as _role_of_sample, match_sample
from pob2_bridge import Bridge  # noqa: E402 桥接层（唯一 PoB2 结果读取通道）


def main(argv):
    cd_path = HERE / "data" / "char_data.json"
    data_dir = HERE / "data"
    samples = None
    ws = 1
    i = 0
    while i < len(argv):
        if argv[i] == "--samples" and i + 1 < len(argv):
            samples = Path(argv[i + 1]); i += 2; continue
        if argv[i] == "--ws" and i + 1 < len(argv):
            ws = int(argv[i + 1]); i += 2; continue
        if argv[i] == "--char" and i + 1 < len(argv):
            cd_path = Path(argv[i + 1]); i += 2; continue
        if argv[i] == "--data-dir" and i + 1 < len(argv):
            data_dir = Path(argv[i + 1]); i += 2; continue
        i += 1
    if not cd_path.is_file():
        print("找不到当前角色数据：%s（先跑转换器/管线）" % cd_path)
        return 1
    if samples is None:
        samples, err = match_sample(cd_path)
        if err:
            print(err)
            return 1
    else:
        samples = samples.resolve()
    kd_p = samples / "GetRoleKeyData.json"
    if not kd_p.is_file():
        print("样本目录不可用（缺 GetRoleKeyData.json）：%s" % samples)
        return 1
    cd = jload(cd_path)
    kd = jload(kd_p)["data"]
    pa = jload(samples / "GetPanelAttr.json")
    # load_probe.lua 参数：<char_data> [mainSocketGroup] [adapter] [weaponSet]
    # weaponSet 是第 6 个位置参数（arg[5]）——以前没传，WS 永远缺省 => 只能算第一武器组
    pr = _proc.run([PY, str(HERE / "run_lua.py"),
                         str(ROOT / "poe2-engine" / "PoE2Game"),
                         str(HERE / "load_probe.lua"),
                         str(cd_path.resolve()), "1",
                         str(HERE / "pob2_adapter.lua"), str(ws)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = [l for l in pr.stdout.splitlines() if l.strip().startswith("{")]
    if not lines:
        print("PoB2 output parse failed:")
        print(pr.stderr[-600:])
        return 1
    j = json.loads(lines[-1])
    m, p = j["main"], j["player"]
    ra = kd.get("resist_attr") or {}
    ab = kd.get("abilities") or {}
    rows = [
        ("life", num(kd.get("life")), m.get("Life")),
        ("mana", num(kd.get("mana")), m.get("Mana")),
        ("spirit", num(kd.get("spirit")), m.get("Spirit")),
        ("strength", num(ab.get("strength")), p.get("Str")),
        ("intelligence", num(ab.get("intelligence")), p.get("Int")),
        ("dexterity", num(ab.get("dexterity")), p.get("Dex")),
        ("fire_res", num(ra.get("fire_resistance")), p.get("FireResist")),
        ("cold_res", num(ra.get("cold_resistance")), p.get("ColdResist")),
        ("light_res", num(ra.get("lightning_resistance")), p.get("LightningResist")),
        ("chaos_res", num(ra.get("chaos_resistance")), p.get("ChaosResist")),
    ]
    print("=" * 62)
    print("面板验收  基准 = GetRoleKeyData (游戏连接原值)  角色: %s  样本: %s  武器组口径: ws%d"
          % ((cd.get("character") or {}).get("name"), samples.name, ws))
    print("=" * 62)
    print("%-14s %10s %10s %9s" % ("attr", "PoB2", "game", "diff"))
    ok = tot = 0
    for name, g, pob in rows:
        if g is None or pob is None:
            continue
        tot += 1
        d = pob - g
        mark = "OK" if abs(d) < 1 else ("~" if abs(d) / max(1.0, abs(g)) < 0.02 else "X")
        if mark == "OK":
            ok += 1
        print("%-14s %10.1f %10.1f %9.1f  %s" % (name, pob, g, d, mark))
    print("-" * 62)
    print("一致 %d / %d" % (ok, tot))
    if ws == 2:
        print("注：ws2 口径。游戏属性面板显示的是当前装备（=ws1），ws2 只在技能 DPS 口径上出现；")
        print("    双武器组角色上 PoB2 不支持武器组切换（issue #510），两套武器的效果会合并计算。")
    print("")
    print("[参考] GetPanelAttr (腾讯 AI 面板, 仅参考):")
    for k in ("armour", "evasion_rating", "estimated_evasion_chance",
              "life", "energy_shield", "mana"):
        if isinstance(pa, dict) and k in pa:
            print("   %-26s %s" % (k, pa[k]))
    print("")
    print("[参考] GetRoleKeyData.skills (游戏原值 DPS，已是显示口径):")
    sk = kd.get("skills") or []
    if isinstance(sk, dict):
        items = list(sk.items())
    else:
        items = [(s.get("name"), s.get("total_dps")) for s in sk if isinstance(s, dict)]
    for k, v in items[:12]:
        print("   %-26s %s" % (k, v))
    # ---- 可比性说明（通用规则，不含角色/装备/数量信息）----
    facts = None
    try:
        facts = Bridge(data_dir).get_resource_conversion_facts()
    except Exception:
        facts = None
    if facts and facts.get("ok") and facts.get("conversions"):
        print("")
        print("[可比性] 检测到资源转换: " + ", ".join(
            "%s -> %s" % (c.get("from"), c.get("to")) for c in facts["conversions"]))
        print("          PoB2 按槽位逐件转换（只覆盖当前计算环境在身的装备槽）；")
        print("          多武器组角色上另一武器组的装备不参与 -> 该类资源数值与游戏内不是同一口径。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
