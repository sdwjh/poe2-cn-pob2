# -*- coding: utf-8 -*-
"""通用桥：GGG 资产名(icon 末段) <-> PoB2 英文名 —— 无词典，任意角色可用。

原理：
  腾讯 API 的 icon URL 末段（xxx.png 之前）就是 GGG 的资产文件名，语言无关。
  例：SolarAmulet -> PoB2 "Solar Amulet"；RitualJewel -> "Ritual Jewel"
  GGG 的英文名与资产名只差【分词】，所以用"字母序列包含"匹配：
      norm(asset) 是 norm(EN name) 的子序列（或反之）=> 命中。

作用：词典（stat_templates / mod_*）未覆盖某个国服物品时的**最后兜底** ——
  没有它，这类物品会进 UNRESOLVED，转换器 --strict 直接失败。

路径全部相对本文件（不再硬编码开发机绝对路径）：
  GGG 数据 = 引擎目录 poe2-engine/PoE2Game（与 ground.py / guardrails.py 同一套解析）
  引擎缺失时调用方会优雅降级（转换器的 import 已包 try/except）。
"""
import base64, json, re, urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent.parent / "poe2-engine" / "PoE2Game"


def ggg_sets():
    """GGG 侧的名字集合（基础/符文/传奇/宝石）—— 直接读引擎数据。"""
    bases = set()
    for f in (ENGINE / "Data" / "Bases").glob("*.lua"):
        bases |= set(re.findall(r'^itemBases\["((?:[^"\\]|\\.)+)"\]', f.read_text(encoding="utf-8"), re.M))
    mr = (ENGINE / "Data" / "ModRunes.lua").read_text(encoding="utf-8")
    runes = set(re.findall(r'^\t\["((?:[^"\\]|\\.)+)"\]\s*=\s*\{', mr, re.M))
    uniq = set()
    for f in (ENGINE / "Data" / "Uniques").glob("*.lua"):
        for m in re.finditer(r'\[\[\s*([\s\S]*?)\]\]', f.read_text(encoding="utf-8")):
            h = m.group(1).split("\n")[0].strip()
            if h and not h.startswith("--"):
                uniq.add(h.split(",")[0].strip())
    gt = (ENGINE / "Data" / "Gems.lua").read_text(encoding="utf-8")
    gems = set(re.findall(r'\n\s*name = "([^"]*)"', gt))
    gemb = set(re.findall(r'\n\s*baseTypeName = "([^"]*)"', gt))
    assets = set()
    for m in re.finditer(r'gameId = "Metadata/Items/Gems/([^"]*)"', gt):
        assets.add(m.group(1).rsplit("/", 1)[-1])
    return {"base": bases, "rune": runes, "unique": uniq, "gem": gems | gemb,
            "gem_asset": assets}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def build_index(domains):
    """每个域：norm -> 原名（可能有多个，取最短）"""
    idx = {}
    for dom, names in domains.items():
        m = {}
        for n in names:
            k = norm(n)
            if not k:
                continue
            if k not in m or len(n) < len(m[k]):
                m[k] = n
        idx[dom] = m
    return idx


def asset_from_icon(icon):
    """从 icon URL 提取 GGG 资产名"""
    if not icon:
        return None
    # 1) 末段 .png 之前的文件名
    path = urllib.parse.unquote(icon.split("?")[0])
    seg = path.rstrip("/").split("/")[-1]
    if "." in seg:
        seg = seg.rsplit(".", 1)[0]
    # 2) base64 解出的 f 字段（更准）
    m = re.search(r"/gen/image/([A-Za-z0-9+/=]+)/", icon)
    if m:
        try:
            j = json.loads(base64.b64decode(m.group(1)).decode("utf-8"))
            f = j.get("f") or ""
            if f:
                return f.rsplit("/", 1)[-1]
        except Exception:
            pass
    return seg or None


def resolve(asset, idx, doms=("base", "rune", "unique", "gem")):
    """资产名 -> (域, 英文名)"""
    if not asset:
        return None
    k = norm(asset)
    if not k:
        return None
    # 1) 精确
    for d in doms:
        if k in idx[d]:
            return d, idx[d][k]
    # 2) 包含（asset 可能是 base+变体后缀）
    cands = []
    for d in doms:
        for nk, n in idx[d].items():
            if len(nk) < 6:
                continue
            if nk in k or k in nk:
                cands.append((abs(len(nk) - len(k)), d, n))
    if cands:
        cands.sort()
        return cands[0][1], cands[0][2]
    return None


