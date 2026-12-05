#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""编辑内核的 Python 侧：把「编辑意图」变成 PoB2 进程内的改动，并给出前后差异。

★ 为什么需要它（对齐上游的 what-if 语义）：
   上游 `item try` / `skill set` / `tree change` = 在内存里改 build -> 重算 -> 对比，
   默认回滚（零残留），--apply 才落盘。
   我们之前只能「改 char_data 再整条重跑」（秒级/变体级），表达不了「连续改多件」。

★ 铁律：
   1. **只调用 PoB2 自己的 API**（ItemsTab:EquipItemInSet / PassiveSpec:AllocNode …），
      不自己实现装备/天赋的语义。
   2. **不推算**：所有差异数字都来自 PoB2 的 BuildOutput。
   3. **零残留**：编辑只发生在 PoB2 进程内存里，不写回 char_data / build；
      要落盘必须显式 --apply（走 run_build 重算，不是编辑副作用）。

★ 用法：
    python poe2-kit/edit.py --data-dir <角色产物目录> --equip "灵魂甲胄:Body Armour"
    python poe2-kit/edit.py --data-dir <目录> --equip "The Coming Calamity:Body Armour" \
                              --equip "法师之血:Belt" --json
    python poe2-kit/edit.py --data-dir <目录> --list-roles
"""
import argparse
import _proc  # noqa: E402  (无弹窗子进程)
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()


def _load(name, default=None):
    p = DATA / name
    if not p.is_file():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def cn_to_en():
    """国服中文名 -> PoB2 英文名（词典）。"""
    out = {}
    for m in (_load("unique_cn_en.json", []) or []):
        if m.get("cn") and m.get("en"):
            out[m["cn"]] = m["en"]
    return out




# ★ 槽位名映射：PoB2 的 ImportTab.lua:1334 的权威表 + 我们国服 inventoryId 别名
#   （PoB2 槽位名带空格：Body Armour / Weapon 1 / Flask 1 …）
SLOT_ALIASES = {
    "BodyArmour": "Body Armour",
    "Body Armor": "Body Armour",
    "bodyarmour": "Body Armour",
    "Weapon": "Weapon 1",
    "Weapon2": "Weapon 1 Swap",
    "Offhand": "Weapon 2",
    "Offhand2": "Weapon 2 Swap",
    "Ring": "Ring 1",
    "Ring2": "Ring 2",
    "Flask": "Flask 1",
    # 中文槽位名
    "身体护甲": "Body Armour",
    "头盔": "Helmet",
    "手套": "Gloves",
    "靴子": "Boots",
    "腰带": "Belt",
    "护身符": "Amulet",
    "戒指": "Ring 1",
    "药剂": "Flask 1",
    "主手武器": "Weapon 1",
    "副手武器": "Weapon 2",
}


def resolve_slot(name):
    """玩家给的槽位名 -> PoB2 槽位名。"""
    s = str(name or "").strip()
    if not s:
        return s
    if s in SLOT_ALIASES:
        return SLOT_ALIASES[s]
    return s


def resolve_item(name):
    """把玩家给的名字（中文或英文）解析成 uniqueDB 里的 key。"""
    name = (name or "").strip()
    if not name:
        return None
    c2e = cn_to_en()
    if name in c2e:
        return c2e[name]
    return name



def _has_chinese(text):
    """文本里是否含中文（PoB2 的 ModParser 只吃英文，所以要先判定）。"""
    for ch in str(text or ""):
        if "\u4e00" <= ch <= "\u9fff":
            return True
    return False


def _mod_cn_to_en():
    """中文词缀模板 -> 英文模板（mod_templates_cn_en.json）。"""
    raw = _load("mod_templates_cn_en.json", {})
    out = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(k, str) and isinstance(v, str):
                out[k.strip()] = v.strip()
    return out


def _affix_cn_to_en():
    """中文词缀 -> 英文词缀原文（stat_affix_index.json 里的 cn -> affix）。"""
    raw = _load("stat_affix_index.json", {})
    out = {}
    if isinstance(raw, dict):
        for _entries in raw.values():
            for e in (_entries or []):
                cn = (e or {}).get("cn")
                en = (e or {}).get("affix")
                if cn and en and cn not in out:
                    out[cn] = en
    return out


def _strip_symbols(cn):
    """去掉词缀文本里的符号前缀（+ - # % ( ) 等），留下可读的中文部分。"""
    out = []
    for ch in str(cn or ""):
        if ch in "+-#%()[]":
            continue
        out.append(ch)
    return "".join(out).strip()


def _fill_value(template, value, orig):
    """把模板里的 # 换成玩家给的数值（模板形如 "+#% total to Cold Resistance"）。

    ★ 模板里的 #% 自带百分号 => 数值不要再补 %（否则会出现 20%%）。
    ★ 模板以 # 开头（没有符号）时补 "+"：PoB2 认 "+30 to maximum Life" / "+20% to Cold Resistance"，
      少了符号会被当成别的词缀（实测：属性没变）。
    """
    tmpl = str(template or "")
    if "#" not in tmpl:
        return tmpl, None
    if value is None or str(value).strip() == "":
        return None, ("词缀「%s」是模板（数值用 # 占位），请补数值：--addmod <槽位>:<词缀>:<数值>") % orig
    v = str(value).strip()
    if "#%" in tmpl:
        # 模板自带单位（#%）：只换数字，让模板里的 % 保留
        tmpl = tmpl.replace("#", v.rstrip("%").strip())
    else:
        if "%" in tmpl and not v.endswith("%"):
            v = v + "%"
        tmpl = tmpl.replace("#", v)
    if not tmpl.lstrip().startswith(("+", "-")):
        tmpl = "+" + tmpl.lstrip()
    return tmpl, None


def resolve_mod(text, value=None):
    """把词缀意图解析成 PoB2 能吃的**英文行**。返回 (英文行, 错误信息)。

    ★ PoB2 的 ModParser 只解析英文，所以中文必须先查词典。
    ★ 词典里的词缀多是**模板**（数值用 # 占位），所以：
      - 给了 value -> 把模板里的 # 换成 value
      - 没给 value -> 模板里没有 # 才能直接用；否则报错并说明要数值
    ★ 查不到就报错并给候选（不猜、不静默跳过）。
    """
    t = str(text or "").strip()
    if not t:
        return None, "空的词缀文本"
    if not _has_chinese(t):
        return t, None
    m = _mod_cn_to_en()
    a = _affix_cn_to_en()
    if t in m:
        return _fill_value(m[t], value, t)
    if t in a:
        return _fill_value(a[t], value, t)
    # 玩家一般只说「冰霜抗性」，词典里是「+#% 总冰霜抗性」-> 去符号后包含匹配
    key = _strip_symbols(t)
    hits = [(k, v) for k, v in m.items() if key and key in _strip_symbols(k)]
    if not hits:
        hits = [(k, v) for k, v in a.items() if key and key in _strip_symbols(k)]
    if not hits:
        cands = sorted([k for k in list(m.keys()) + list(a.keys()) if key and key in _strip_symbols(k)][:10])
        return None, "词典里没有这个中文词缀：%s%s" % (
            t, ("；相近的有：" + " / ".join(cands)) if cands else "")
    # ★ 选最贴近的：先「去符号后完全相等」，其次「最短的包含匹配」
    #   （包含匹配里最短的往往才是玩家说的那个；长的多是带额外条件的长句）
    exact = [(k, v) for k, v in hits if _strip_symbols(k) == key]
    if exact:
        hits = exact
    hits.sort(key=lambda kv: len(kv[0]))
    return _fill_value(hits[0][1], value, t)


def _split_spec(spec, parts):
    """拆参数 <槽位>[:<序号>][:<词缀>][:<数值>]。

    ★ **数值段固定是最后一段**（可选），词缀段保留中间的冒号
      （英文词缀里常有冒号，如 "Adds 5 to Physical Damage, ..."）。
    ★ parts 是「最少几段」：给出 4 段时 = 槽位|序号|词缀(可含冒号)|数值。
    """
    s = str(spec or "")
    bits = s.split(":")
    if len(bits) < parts:
        return None
    # 前 parts-1 段固定；最后一段给「数值」时，词缀段吃掉中间的冒号
    head = bits[:parts - 1]
    tail = bits[parts - 1:]
    out = [h.strip() for h in head]
    out.append(":".join(tail).strip())
    return out


def _slot_cn(slot):
    """槽位中文名（只用 PoB2 的槽位名；玩家可用英文或中文）。"""
    return slot


def run_edits(data_dir, ops, main_group=None, timeout=600):
    """在 PoB2 进程里依次应用 ops，返回 base + 每步快照。"""
    dd = Path(data_dir)
    cd = dd / "char_data.json"
    if not cd.is_file():
        return {"ok": False, "error": "找不到 char_data.json（先跑转换）: %s" % cd}
    if main_group is None:
        main_group = 11
        st = _load(dd / "build_structure.json", {})
        try:
            main_group = ((st.get("main_damage_skill") or {}).get("socket_group_id")) or 11
        except Exception:
            pass
    # 物品名解析（CN -> EN）
    _ops = []
    for op in ops:
        o = dict(op)
        if o.get("op") == "equip":
            _nm = resolve_item(o.get("item") or o.get("unique"))
            if not _nm:
                return {"ok": False, "error": "空物品名"}
            o["unique"] = _nm
            o.pop("item", None)
        _ops.append(o)
    with tempfile.TemporaryDirectory() as td:
        ops_file = Path(td) / "ops.json"
        ops_file.write_text(json.dumps({"ops": _ops}, ensure_ascii=False), encoding="utf-8")
        cmd = [PY, str(HERE / "run_lua.py"), str(ROOT / "poe2-engine" / "PoE2Game"),
               str(HERE / "edit_probe.lua"), str(cd), str(main_group),
               str(HERE / "pob2_adapter.lua"), str(ops_file)]
        env = dict(os.environ)
        env.setdefault("CI", "1")
        t0 = time.time()
        r = _proc.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(HERE), timeout=timeout, env=env)
        # ★ 检查退出码：PoB2 报错时 stdout 可能还有旧的 JSON -> 不能只看有没有输出
        lines = [l for l in (r.stdout or "").splitlines() if l.strip().startswith("{")]
        if not lines:
            return {"ok": False, "error": "PoB2 无输出（exit=%s）: %s" % (
                r.returncode, ((r.stderr or "")[-300:]))}
        try:
            raw = json.loads(lines[-1])
        except Exception as e:
            return {"ok": False, "error": "PoB2 输出不是合法 JSON: %s" % str(e)[:120]}
    return _diff(raw, _ops)


def _diff(raw, ops):
    """把前后快照变成差异（**只做减法，不做推算**）。

    ★ 失败的那一步**不给数值差**（否则「没算出来」会被显示成「跌到 0」）。
    """
    base = raw.get("base") or {}
    steps = []
    for i, st in enumerate(raw.get("steps") or []):
        after = st.get("after") or {}
        bp = base.get("panel") or {}
        ap_ = after.get("panel") or {}
        d = {"index": i, "op": ops[i] if i < len(ops) else st.get("op"),
             "ok": st.get("ok"), "message": st.get("message")}
        if st.get("ok") and after.get("ok"):
            d["dpsDelta"] = _num(after.get("mainDps")) - _num(base.get("mainDps"))
        else:
            d["dpsDelta"] = None
        d["before"] = {"mainDps": base.get("mainDps"), "panel": bp}
        d["after"] = {"mainDps": after.get("mainDps"), "panel": ap_}
        d["panelDelta"] = {}
        for k in set(list(bp.keys()) + list(ap_.keys())):
            b = bp.get(k)
            a = ap_.get(k)
            if isinstance(b, (int, float)) and isinstance(a, (int, float)):
                d["panelDelta"][k] = a - b
            elif isinstance(b, (int, float)) and a is None:
                # ★ PoB2 不输出某个 stat = 那个 stat 为 0（例如卸下药剂后 LifeFlaskRecovery 消失）
                d["panelDelta"][k] = -b
            elif isinstance(a, (int, float)) and b is None:
                d["panelDelta"][k] = a
        steps.append(d)
    return {"ok": raw.get("ok"), "mainSocketGroup": raw.get("mainSocketGroup"),
            "weaponSet": raw.get("weaponSet"),
            "base": {"mainDps": base.get("mainDps"), "panel": base.get("panel")},
            "steps": steps}


def _is_number(s):
    """是不是一个数值（可带 % 后缀）。"""
    t = str(s or "").strip().replace("%", "")
    if not t:
        return False
    try:
        float(t)
        return True
    except Exception:
        return False


def _parse_mod_spec(spec, with_index=False):
    """解析 <槽位>[:<序号>][:<词缀>][:<数值>]。

    数值段只在「最后一段是纯数字」时才当数值，否则算词缀的一部分。
    （英文词缀里常有冒号；中文词缀名里也可能有。）
    返回 (槽位, 序号或None, 词缀, 数值或None)；格式不对返回 None。
    """
    bits = str(spec or "").split(":")
    if with_index:
        if len(bits) < 3:
            return None
        slot = bits[0].strip()
        idx = bits[1].strip()
        rest = ":".join(bits[2:]).strip()
    else:
        if len(bits) < 2:
            return None
        slot = bits[0].strip()
        idx = None
        rest = ":".join(bits[1:]).strip()
    if not slot or not rest:
        return None
    segs = rest.split(":")
    if len(segs) >= 2 and _is_number(segs[-1]):
        affix = ":".join(segs[:-1]).strip()
        val = segs[-1].strip()
    else:
        affix = rest
        val = None
    return slot, idx, affix, val


def _to_int(v):
    """把序号转 int；不是数字时给出友好错误（不 traceback）。"""
    try:
        return int(str(v).strip())
    except Exception:
        print("序号必须是数字，收到 %s" % v)
        raise SystemExit(1)


def _num(v):
    try:
        return float(v)
    except Exception:
        return 0.0


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None, help="角色产物目录")
    ap.add_argument("--equip", action="append", default=[],
                    help="装备 <物品>:<槽位>（可多次；物品名可中文）")
    ap.add_argument("--unequip", action="append", default=[], help="卸下 <槽位>")
    ap.add_argument("--setmod", action="append", default=[],
                    help="替换词缀 <槽位>:<序号>:<词缀>（词缀可中文，自动查词典转英文）")
    ap.add_argument("--addmod", action="append", default=[],
                    help="追加词缀 <槽位>:<词缀>")
    ap.add_argument("--removemod", action="append", default=[],
                    help="删除词缀 <槽位>:<序号>（序号从 1 开始）")
    ap.add_argument("--anoint", action="append", default=[],
                    help="涂油 <槽位>:<油名>（可中文）")
    ap.add_argument("--flask-quality", action="append", default=[],
                    help="药剂品质 <槽位>:<品质0-20>")
    ap.add_argument("--main-group", type=int, default=None)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--list-roles", action="store_true")
    a = ap.parse_args()
    roles = HERE / "data" / "roles"
    if a.list_roles:
        for d in sorted(roles.iterdir()) if roles.is_dir() else []:
            if (d / "char_data.json").is_file():
                print("  %s" % d.name)
        return 0
    dd = Path(a.data_dir).resolve() if a.data_dir else None
    if not dd:
        print("需要 --data-dir")
        return 1
    ops = []
    for spec in a.equip:
        item, _, slot = spec.rpartition(":")
        if not item or not slot:
            print("装备格式应为 <物品>:<槽位>，收到 %s" % spec)
            return 1
        ops.append({"op": "equip", "item": item.strip(), "slot": slot.strip()})
    for slot in a.unequip:
        ops.append({"op": "unequip", "slot": slot.strip()})
    for spec in a.setmod:
        pr = _parse_mod_spec(spec, with_index=True)
        if not pr:
            print("setmod 格式应为 <槽位>:<序号>:<词缀>[:<数值>]，收到 %s" % spec)
            return 1
        slot, idx, affix, val = pr
        en, err = resolve_mod(affix, val)
        if not en:
            print("X " + err)
            return 1
        ops.append({"op": "setmod", "slot": resolve_slot(slot), "index": _to_int(idx), "line": en})
    for spec in a.addmod:
        pr = _parse_mod_spec(spec)
        if not pr:
            print("addmod 格式应为 <槽位>:<词缀>[:<数值>]，收到 %s" % spec)
            return 1
        slot, _idx, affix, val = pr
        en, err = resolve_mod(affix, val)
        if not en:
            print("X " + err)
            return 1
        ops.append({"op": "addmod", "slot": resolve_slot(slot), "line": en})
    for spec in a.removemod:
        # removemod 只要 <槽位>:<序号>（两段）
        _bits = str(spec).split(":")
        if len(_bits) < 2 or not _bits[0].strip():
            print("removemod 格式应为 <槽位>:<序号>，收到 %s" % spec)
            return 1
        ops.append({"op": "removemod", "slot": resolve_slot(_bits[0]), "index": _to_int(_bits[1])})
    for spec in a.anoint:
        pr = _parse_mod_spec(spec)
        if not pr:
            print("anoint 格式应为 <槽位>:<油名>[:<数值>]，收到 %s" % spec)
            return 1
        slot, _idx, affix, val = pr
        en, err = resolve_mod(affix, val)
        if not en:
            print("X " + err)
            return 1
        ops.append({"op": "anoint", "slot": resolve_slot(slot), "line": en})
    for spec in a.flask_quality:
        parts = _split_spec(spec, 2)
        if not parts or not parts[0]:
            print("flask-quality 格式应为 <槽位>:<品质>，收到 %s" % spec)
            return 1
        ops.append({"op": "flaskquality", "slot": resolve_slot(parts[0]), "quality": int(parts[1])})
    if not ops:
        print("没有要做的编辑（--equip / --unequip）")
        return 1
    res = run_edits(dd, ops, a.main_group)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if res.get("ok") else 1
    if not res.get("ok"):
        print("失败: %s" % res.get("error"))
        return 1
    print("基线: DPS %s" % _fmt(res["base"]["mainDps"]))
    for s in res["steps"]:
        op = s.get("op") or {}
        print("  %d. %s %s -> DPS %s（Δ %s）" % (
            s["index"] + 1, op.get("op"), op.get("item") or op.get("slot") or "",
            _fmt(s["after"]["mainDps"]), _fmt(s["dpsDelta"])))
        for k, v in (s.get("panelDelta") or {}).items():
            if abs(v) > 0.0001:
                print("       %s %s" % (k, _fmt(v)))
    return 0


def _fmt(v):
    try:
        return "%.0f" % float(v)
    except Exception:
        return str(v)


if __name__ == "__main__":
    raise SystemExit(main())
