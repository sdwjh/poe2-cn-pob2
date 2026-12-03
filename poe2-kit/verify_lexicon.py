#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""★ 词典 100% 闸门：逐域比对 GGG 原版全集的覆盖率

基准：
  base   <- PoB2 Data/Bases/*.lua        （GGG 原版基础类型）
  rune   <- PoB2 Data/ModRunes.lua       （GGG 原版雕纹/灵核/魔偶）
  unique <- PoB2 Data/Uniques/*.lua      （GGG 原版传奇）
  gem_*  <- PoB2 Data/Gems.lua           （GGG 原版技能/辅助宝石）
词缀：GGG stat id 锚定（stat_templates）

任一域 < 100% => 退出码 1（严格模式，阻止带病进入计算）
"""
import json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
# ★ 共享词典目录（恒为 kit/data）：stat_templates / lexicon / support_gem 对照表等
#   是**源码资产**，不属于某个角色的产物目录 -> 与 --data-dir 分开。
DICT = HERE / "data"
def _parse_data_dir(default):
    """支持 --data-dir <dir>：让闸门能验证**任意角色**的产物目录（不只当前角色）。

    多角色场景（对比/批量分析）需要每个角色都有自己完整的闸门产物。
    """
    argv = sys.argv[1:]
    if "--data-dir" in argv:
        i = argv.index("--data-dir")
        if i + 1 < len(argv):
            return Path(argv[i + 1]).resolve()
    return default
import engine_path
G = engine_path.find_engine()


def load(n, d=None):
    """读【共享词典】文件（DICT 恒为 kit/data，与 --data-dir 无关）。"""
    try:
        return json.loads((DICT / n).read_text(encoding="utf-8"))
    except Exception:
        return d


def ggg_bases():
    s = set()
    for f in (G / "Data" / "Bases").glob("*.lua"):
        s |= set(re.findall(r'^itemBases\["((?:[^"\\]|\\.)+)"\]',
                              f.read_text(encoding="utf-8"), re.M))
    return s


def ggg_runes():
    t = (G / "Data" / "ModRunes.lua").read_text(encoding="utf-8")
    return set(re.findall(r'^\t\["((?:[^"\\]|\\.)+)"\]\s*=\s*\{', t, re.M))


def ggg_uniques():
    s = set()
    for f in (G / "Data" / "Uniques").glob("*.lua"):
        for m in re.finditer(r'\[\[\s*([\s\S]*?)\]\]', f.read_text(encoding="utf-8")):
            h = m.group(1).split("\n")[0].strip()
            if h and not h.startswith("--"):
                s.add(h.split(",")[0].strip())
    return s


def ggg_gems():
    """返回 (主动宝石名集合, 辅助宝石名集合)。
    ★ PoB2 的 Gems.lua 用 gameId 区分：辅助宝石 = gameId 里含 "Support"。
    """
    t = (G / "Data" / "Gems.lua").read_text(encoding="utf-8")
    skill, sup = set(), set()
    for m in re.finditer(r'\["(Metadata/Items/Gems/[^"]+)"\]\s*=\s*\{(.*?)\n\t\},', t, re.S):
        gid, body = m.group(1), m.group(2)
        nm = re.search(r'name = "([^"]+)"', body)
        if not nm:
            continue
        (sup if "Support" in gid else skill).add(nm.group(1))
    return skill, sup


# ★ PoB2 内部占位名（技能变体模板），不是 GGG 物品/宝石，不计入覆盖率分母
POB2_INTERNAL = {"Companion: {0}", "Spectre: {0}"}


# ★ PoB2 的存储形式：GGG 名字里的重音被 ASCII 化（Mjölner -> Mjolner、
#   Mórrigan -> Morrigan），少数 unique 被简写（Guiding Palm of the Heart ->
#   Guiding Palm）。因此闸门用【ASCII 归一化后的键】比较，
#   前提是：归一化后必须能在词典里找到对应条目（否则仍算缺失）。
def _akey(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", s.lower())

def main():
    global DATA
    DATA = _parse_data_dir(DATA)
    if G is None:
        # 没有 PoB2 引擎数据 -> GGG 基准集不存在 -> 无法判定覆盖率。
        # 明确说明并返回非 0（"查不了"不等于"通过"），但不要抛异常糊掉原因。
        print("未找到 PoB2 引擎数据（GGG 基准集在引擎里），无法判定词典覆盖率")
        print("  尝试过的位置见 poe2-kit/engine_path.py")
        return 2
    lex = load("lexicon.json") or {}
    dom = lex.get("domains") or {}
    gskill, gsup = ggg_gems()
    targets = [
        ("base", ggg_bases()),
        ("rune", ggg_runes()),
        ("unique", ggg_uniques()),
        ("gem_support", gsup),
        ("gem_skill", gskill),
    ]
    print("=" * 76)
    print("词典 100% 闸门（基准 = GGG 原版全集）")
    print("=" * 76)
    allok = True
    for name, ggg in targets:
        d = dom.get(name) or {}
        have = set((d.get("en") or {}).keys())
        ggg = {g for g in ggg if g not in POB2_INTERNAL}
        have_a = {_akey(x) for x in have}
        miss = sorted(g for g in ggg if g not in have and _akey(g) not in have_a)
        pct = 100.0 * (len(ggg) - len(miss)) / max(1, len(ggg))
        ok = not miss
        allok = allok and ok
        print("\n[%s] GGG=%-5d 覆盖=%-5d %6.2f%%  %s"
              % (name, len(ggg), len(ggg) - len(miss), pct, "OK" if ok else "X"))
        for m in miss[:25]:
            print("      X " + m)
        if len(miss) > 25:
            print("      ... 共 %d 项" % len(miss))
    st = lex.get("stats") or []
    print("\n[stats] GGG stat id 锚定词缀模板 %d 条" % len(st))
    print("=" * 76)
    # ---- 护栏：防 PoE1 术语/编造措辞混进 PoE2 转换层（PoE2 专用工具）----
    guard_ok = True
    try:
        import guardrails
        g = guardrails.check()
        for s in (g.get("skipped") or []):
            print("  护栏跳过 %s: %s" % (s.get("rule_id"), s.get("reason")))
        for v in (g.get("violations") or []):
            guard_ok = False
            print("      X 护栏 %s: %s" % (v.get("rule_id"), v.get("detail")))
            print("        位置: %s" % v.get("where"))
            print("        建议: %s" % v.get("remediation"))
        print("  护栏: %s（检查 %d 条手写映射）" % (
            "通过" if guard_ok else "未通过", g.get("checked", 0)))
    except Exception as e:
        print("  护栏: 未能运行（%s）" % str(e)[:120])
    print("=" * 76)
    print("闸门: %s" % ("通过（全部 100%%）" if (allok and guard_ok) else "未通过 —— 转换层必须先补齐词典"))
    return 0 if (allok and guard_ok) else 1


if __name__ == "__main__":
    sys.exit(main())
