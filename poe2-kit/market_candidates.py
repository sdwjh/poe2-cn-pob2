#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""国服在售物品 -> 候选池（把市场接进换装建议）。

★ 做什么：
   1. 用**国服官方交易站**搜当前在售物品（类目 + 词缀过滤）
   2. fetch 物品正文与 **listing（价格/卖家/上架时间）**
   3. 输出成与 `data/scan/candidates.json` **同构**的候选条目（多一个 price 字段）
      -> 可以直接喂给 measure_swap.py 做「换上值多少」实测

★ 口径：
   - 物品字段全部来自 GGG 官方返回（explicitMods/implicitMods/properties…），**我们不翻译、不推算**
   - 价格原样保留 GGG 的 {type, amount, currency}（如 {"~b/o", 1, "regal"} = 1 个崇高币）
   - 词缀过滤用 **GGG 官方 stat id**（data/stat_affix_index.json 里有中文名 -> stat id）

★ 用法：
    python poe2-kit/market_candidates.py --category armour --rarity UNIQUE --limit 20 \
        --out data/market_cn/listing_candidates.json
    python poe2-kit/market_candidates.py --stat "最大生命值" --min 100 --limit 10
"""
import argparse
import json
import re
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def _base_en():
    """中文基底 -> 英文基底（1766 条，data/base_cn_en_full.json）。"""
    try:
        b = _load(DATA / "base_cn_en_full.json", []) or []
    except Exception:
        b = []
    out = {}
    for x in b:
        if isinstance(x, dict) and x.get("cn") and x.get("en"):
            out[str(x["cn"]).strip()] = str(x["en"]).strip()
    return out


# ★ PoB2 的珠宝半径标签（权威：引擎 Modules/Data.lua:668-684 -> Small/Medium/Large/Very Large/Variable）
#   ★ 只列**实测在国服市场出现过的**中文用词（语义唯一对应）；
#   其余用词实测出现时再补（不预写，避免用猜的对应关系）。
_JEWEL_RADIUS_CN = {
    "小": "Small",
    "变量": "Variable",
}


def _unique_en():
    """国服 unique 名 -> 英文（data/unique_cn_en.json，461 条）。"""
    j = _load(HERE / "data" / "unique_cn_en.json", []) or []
    if isinstance(j, dict):
        j = [{"cn": k, "en": v} for k, v in j.items()]
    out = {}
    for x in j:
        cn = (x.get("cn") or "").strip()
        en = (x.get("en") or "").strip()
        if cn and en:
            out[cn] = en
    return out


def _prop_line(pn, vals):
    """属性行 -> PoB2 的英文属性行。返回 (英文 or None, 说明)。

    ★ 属性名映射**复用转换层的 PROPERTY_MAP / PROPERTY_ALIAS**（单一事实源，
      wegame_to_char_data.py:32/58）—— 那是 PoB2 ImportTab 精确匹配的字符串
      （ImportTab.lua:1435-1447: Quality / Radius / Limited to / Evasion Rating / ...）。
    ★ 国服的 properties 里混了三种东西：
      1) 真正的属性：[Evasion|闪避值] / 护甲
      2) **基底名**：艾兹麦 [Buckler|轻盾] / 瓦尔 护甲 -> 跳过（不是属性）
      3) 塞进 properties 的**词缀**：[Block|格挡]几率 -> 跳过（不是 PoB2 属性名）
    ★ 跳过的一律返回 None（调用方标记 -> 不静默用错值）。
    """
    import wegame_to_char_data as _w
    pm = dict(_w.PROPERTY_MAP)
    pm.setdefault("范围", "Radius")   # 国服**市场**用「范围」，角色数据用「半径」
    alias = dict(_w.PROPERTY_ALIAS)
    name = (pn or "").strip()
    if not name:
        return None, "空属性名"
    _rest = ""
    m = re.match(r"^\[([^\]|]+)\|[^\]]*\]\s*(.*)$", name)
    if m:
        _rest = (m.group(2) or "").strip()
        name = m.group(1).strip()
    en = pm.get(name) or alias.get(name)
    if not en:
        return None, "属性名无映射: %s" % (pn or "").strip()
    if _rest:
        # ★ 带中文后缀（如「几率」）-> 不是 PoB2 的属性名 -> 跳过
        return None, "属性名带后缀（非 PoB2 属性）: %s" % (pn or "").strip()
    # ★ 珠宝半径的值也要英文化（PoB2 只认 Small/Medium/Large/Very Large/Variable）
    if en == "Radius":
        _vs = [_JEWEL_RADIUS_CN.get(str(v), str(v)) for v in (vals or [])]
        return "Radius: %s" % (", ".join(_vs) if _vs else ""), None
    return "%s: %s" % (en, ", ".join(str(v) for v in (vals or []))), None


def ggg_item_base_en(it):
    """国服物品 -> 英文基底名（★ PoB2 的基底表用英文名）。"""
    bl = (it.get("baseType") or it.get("typeLine") or "").strip()
    return _base_en().get(bl, bl)

def ggg_item_text(it):
    """把国服 GGG 返回的 item JSON -> **GGG 原版物品文本**（PoB2 的 ParseRaw 直接吃）。

    ★ 格式（GGG 原版）：
      Rarity / 名字 / 基底 / Item Level / -------- / 属性行 / -------- / 词缀行
    ★ 国服返回的三样都是**本地化**的，我们要还原成 GGG 原版：
      - 基底名  -> data/base_cn_en_full.json
      - unique 名 -> data/unique_cn_en.json
      - 属性名  -> 转换层的 PROPERTY_MAP（PoB2 ImportTab 精确匹配的字符串）
      - 词缀行  -> explicitMods[].hash（GGG stat id）走 cn_text.affix_to_en
    ★ 查不到映射 -> **保留中文并标记**（不静默丢词缀/属性）。
    """
    import cn_text
    ls = []
    ls.append("Rarity: %s" % (it.get("rarity") or "NORMAL"))
    _orig_nm = (it.get("name") or "").strip()
    nm = _orig_nm
    _rar = (it.get("rarity") or "NORMAL").upper()
    if _orig_nm:
        _uen = _unique_en()
        _mapped = _uen.get(_orig_nm)
        if _mapped:
            nm = _mapped
        elif _rar == "UNIQUE":
            # ★ UNIQUE 的名字影响 PoB2 识别 -> 查不到就**保留中文**（调用方会标记 -> 跳过该物品）
            nm = _orig_nm
        else:
            # ★ RARE/MAGIC 的名字只是显示 -> 查不到就**省略名字行**（GGG 原版也允许无名 rare）
            nm = ""

    bl = (it.get("baseType") or it.get("typeLine") or "").strip()
    bl = _base_en().get(bl, bl)
    if nm:
        ls.append(nm)
    if bl:
        ls.append(bl)
    if it.get("ilvl"):
        ls.append("Item Level: %s" % it["ilvl"])
    props = it.get("properties") or []
    if props:
        ls.append("--------")
        for pr in props:
            pn = (pr.get("name") or "").strip()
            vals = pr.get("values") or []
            vs = []
            for v in vals:
                if isinstance(v, list) and v:
                    vs.append(str(v[0]))
                elif v is not None:
                    vs.append(str(v))
            if not pn or not vs:
                continue
            # ★ 属性行英文化（PoB2 精确匹配的名字）
            _pe, _perr = _prop_line(pn, vs)
            if _pe:
                ls.append(_pe)
            else:
                # ★ 无映射 -> 保留中文（调用方会标记 -> 不静默用错值）
                ls.append("%s: %s" % (pn, ", ".join(vs)))
    ex = it.get("explicitMods") or []
    im = it.get("implicitMods") or []
    conv = []
    for m in list(im) + list(ex):
        d = (m or {}).get("description")
        if not d:
            continue
        en, note = cn_text.affix_to_en(d, stat_hash=(m or {}).get("hash"))
        conv.append(en if en else d)
    if conv:
        ls.append("--------")
        ls.extend(conv)
    return "\n".join(ls)

def char_data_item(it, slot_hint=None):
    """国服市场的在售物品 -> char_data 里的物品条目（PoB2 的 itemData 结构）。

    ★ 为什么要这一步：国服 API 给的是**本地化**文本，PoB2 只吃 GGG 原版英文；
      而且**在售物品的词缀是那个玩家的实际值**（确定值）-> 用来做换装实测，
      数值比「词缀范围中值」可信。
    ★ 查不到英文映射 -> 返回 None（调用方跳过，不静默用中文）。
    """
    import cn_text
    _rar = (it.get("rarity") or "NORMAL").upper()
    _nm_cn = (it.get("name") or "").strip()
    _nm_en = _unique_en().get(_nm_cn, "") if _rar == "UNIQUE" else ""
    if _rar == "UNIQUE" and not _nm_en:
        return None            # ★ unique 名查不到 -> 不能用（名字影响 PoB2 识别）
    _bl_cn = (it.get("baseType") or it.get("typeLine") or "").strip()
    _bl_en = _base_en().get(_bl_cn, "")
    if not _bl_en:
        return None            # ★ 基底名查不到 -> PoB2 按基底匹配，缺了会被静默丢弃
    # ★ 属性行（Radius / Limited to 等）
    _props = []
    for _pr in (it.get("properties") or []):
        _pn = (_pr.get("name") or "").strip()
        _vals = [_pr.get("values")]
        _vs = []
        for _v in (_pr.get("values") or []):
            if isinstance(_v, list) and _v:
                _vs.append(str(_v[0]))
            elif _v is not None:
                _vs.append(str(_v))
        if not _pn or not _vs:
            continue
        _pe, _perr = _prop_line(_pn, _vs)
        if not _pe:
            return None        # ★ 属性行没映射 -> 不用（不静默丢属性）
        _name, _val = _pe.split(":", 1)
        _props.append({"name": _name.strip(), "values": [[_val.strip()]]})
    # ★ 词缀行（英文）
    _mods = []
    for _m in (it.get("explicitMods") or []):
        _d = (_m or {}).get("description")
        if not _d:
            continue
        _en, _note = cn_text.affix_to_en(_d, stat_hash=(_m or {}).get("hash"))
        if not _en:
            return None        # ★ 词缀没转成英文 -> 不用（不静默丢词缀）
        _mods.append({"description": _en})
    _frame = {"NORMAL": 0, "MAGIC": 1, "RARE": 2, "UNIQUE": 3}.get(_rar, 2)
    _out = {
        "name": _nm_en,
        "typeLine": _bl_en,
        "frameType": _frame,
        "properties": _props,
        "explicitMods": _mods,
        "implicitMods": [],
    }
    if slot_hint:
        _out["x"] = slot_hint
    return _out


# ★ GGG stat id 的类型优先级（实测自国服官方 stats 清单 data/market_cn/stats.json）：
#   explicit 3038 / crafted 1049 / enchant 996 / fractured 798 / desecrated 754
#   rune 583 / implicit 170 / sanctum 164 / skill 130 / pseudo 36
#   排序原则：**玩家在装备上能看到的普通词缀排前面**（explicit > crafted > ...）。
_TYPE_RANK = ["explicit", "crafted", "enchant", "fractured", "desecrated",
              "rune", "implicit", "sanctum", "skill", "pseudo"]

def stat_ids_for(cn_text):
    """中文词缀 -> GGG 官方 stat id 列表（**按贴合度排序**）。

    ★ 从国服 GGG 官方 stats 清单反查（data/market_cn/stats.json）：
      官方清单 = {"result":[{"id":"pseudo","entries":[{"id":…,"text":中文}]}]}
    ★ 排序：**完全相等优先** -> 类型优先级（explicit > crafted > …）-> 文本短优先。
      （否则「生命上限」会匹配到 103 个变体，不知道该用哪个）
    """
    stats = _load(DATA / "market_cn" / "stats.json", {}) or {}
    key = str(cn_text or "").strip()
    if not key:
        return []
    hits = []
    for grp in (stats.get("result") or []):
        for e in (grp.get("entries") or []):
            txt = str(e.get("text") or "").strip()
            sid = e.get("id")
            if not txt or not sid:
                continue
            if txt == key:
                hits.append((0, len(txt), sid))
            elif key in txt or txt in key:
                hits.append((1, len(txt), sid))
    def _rank(h):
        exact, ln, sid = h
        t = sid.split(".")[0]
        tr = _TYPE_RANK.index(t) if t in _TYPE_RANK else 99
        return (exact, tr, ln, sid)
    return [h[2] for h in sorted(hits, key=_rank)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--category", default="armour", help="GGG 粗类目（armour/weapon/accessory/jewel/gem/flask…）")
    ap.add_argument("--rarity", default=None, help="RARE / UNIQUE / NORMAL…（GGG 的写法）")
    ap.add_argument("--stat", default=None, help="中文词缀名 -> GGG stat id 过滤")
    ap.add_argument("--min", type=float, default=None, help="词缀数值下限")
    ap.add_argument("--league", default="永久", help="国服联赛 id（中文）")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    import market_probe as mp
    stats_and = None
    if a.stat:
        sids = stat_ids_for(a.stat)
        if not sids:
            print("词典里没有这个中文词缀：%s" % a.stat)
            return 1
        stats_and = [{"id": s, "value": {"min": a.min}} for s in sids[:1]]
        print("用 stat id 过滤: %s" % sids[:1])
    r = mp.search(a.league, a.category, a.rarity, "any", stats_and)
    if not r.get("ok"):
        print("搜索失败: %s" % r.get("error"))
        return 1
    print("搜索到 total=%s，取前 %d 条" % (r.get("total"), min(a.limit, 10)))
    ids = [x["id"] for x in (r.get("result") or [])][:min(a.limit, 10)]
    items = mp.fetch_items(r.get("queryId"), ids)
    out = []
    for _id, it in items.items():
        if it.get("_error"):
            continue
        out.append({
            "text": ggg_item_text(it),
            "json": it.get("json"),
            "id": _id,
            "name": it.get("name"), "baseName": it.get("typeLine"),
            "rarity": it.get("rarity"), "ilvl": it.get("ilvl"),
            "explicitLines": [m.get("description") for m in (it.get("explicitMods") or []) if m.get("description")],
            "implicitLines": [m.get("description") for m in (it.get("implicitMods") or []) if m.get("description")],
            "price": it.get("price"), "fee": it.get("fee"),
            "stash": it.get("stash"), "indexed": it.get("indexed"),
            "source": "国服官方交易站",
        })
    print("取到 %d 件在售物品" % len(out))
    for x in out[:8]:
        pr = x.get("price") or {}
        print("  %-34s %-8s %s%s" % (str(x.get("name"))[:34], str(x.get("rarity")),
                                      pr.get("amount"), pr.get("currency")))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps({"league": a.league, "category": a.category,
                                          "items": out}, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
        print("已写 %s" % a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
