#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""层 5 判据的测试用例（J5-0 ~ J5-9）。

J5-8 / J5-9 用合成 fixture 直接测违规检测函数；
J5-0 ~ J5-7 在临时目录造市场产物，驱动 check_market.check() 跑真实判定。
全部离线：不联网、不依赖真实产物目录。
"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_market as cl5  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ==================== J5-8 advice.live 的 reason 指向实测 ====================
_adv_ok = {"live": [
    {"dim": "gem_level", "source": "技能/辅助宝石等级",
     "reason": "实测：每 1 单位 ΔDPS 9763.4735 / ΔEHP 0.0",
     "dpsPerUnit": 9763.4735, "verdict": "有效"},
    {"dim": "affix", "source": "装备词缀",
     "reason": "实测：每 1 单位 ΔDPS 100.0 / ΔEHP 0.0",
     "dpsPerUnit": 100.0, "verdict": "有效"}]}
_v58 = cl5.violations_j5_8(_adv_ok)
check("J5-8 正常（reason 指向实测）-> 无违规", not _v58, str(_v58)[:200])

# 故意违规 A：reason 是推断而不是实测
_bad58a = {"live": [{"dim": "affix", "source": "装备词缀",
                    "reason": "推测这条词缀收益不错", "dpsPerUnit": 100.0}]}
_v58a = cl5.violations_j5_8(_bad58a)
check("J5-8 故意违规（reason 是推断）-> 判据点名", len(_v58a) == 1, str(_v58a)[:200])

# 故意违规 B：缺 source（说不清来自哪个维度）
_bad58b = {"live": [{"dim": "affix",
                    "reason": "实测：每 1 单位 ΔDPS 100.0", "dpsPerUnit": 100.0}]}
_v58b = cl5.violations_j5_8(_bad58b)
check("J5-8 故意违规（缺 source）-> 判据点名", len(_v58b) == 1, str(_v58b)[:200])

# ==================== J5-9 缺口来自 fact_card.gaps ====================
_fc_ok = {"source": "PoB2 原生（不推算）",
          "gaps": {"resists": {"Fire": {"current": 80, "cap": 80, "gap": 0},
                             "Chaos": {"current": 45, "cap": 80, "gap": 35}}}}
_v59 = cl5.violations_j5_9(_fc_ok)
check("J5-9 正常（缺口来自实测）-> 无违规", not _v59, str(_v59)[:200])

# 故意违规 A：source 不指向 PoB2
_bad59a = dict(_fc_ok)
_bad59a["source"] = "估算值"
_v59a = cl5.violations_j5_9(_bad59a)
check("J5-9 故意违规（source 不是 PoB2）-> 判据点名", len(_v59a) >= 1, str(_v59a)[:200])

# 故意违规 B：source 没声明非推算
_bad59b = dict(_fc_ok)
_bad59b["source"] = "PoB2 原生"
_v59b = cl5.violations_j5_9(_bad59b)
check("J5-9 故意违规（未声明不推算）-> 判据点名", len(_v59b) >= 1, str(_v59b)[:200])

# 故意违规 C：抗性缺口缺实测值
_bad59c = {"source": "PoB2 原生（不推算）",
           "gaps": {"resists": {"Fire": {"current": 80, "cap": 80}}}}
_v59c = cl5.violations_j5_9(_bad59c)
check("J5-9 故意违规（缺口缺 gap 实测值）-> 判据点名", len(_v59c) >= 1, str(_v59c)[:200])

# 故意违规 D：gaps 为空
_bad59d = {"source": "PoB2 原生（不推算）", "gaps": {}}
_v59d = cl5.violations_j5_9(_bad59d)
check("J5-9 故意违规（gaps 为空）-> 判据点名", len(_v59d) >= 1, str(_v59d)[:200])


# ==================== J5-0 ~ J5-7 集成（临时目录造市场产物） ====================
def _mk_market(dirpath, league, rows, extra=None, char_league=None):
    """造一份市场产物（★ J5-1~J5-7 读的都是这个形态）。

    char_league：角色当前赛季（★ 默认与产物联赛相同；★ 不同就是 J5-1 违规）。
    """
    _d = Path(dirpath)
    _d.mkdir(parents=True, exist_ok=True)
    (_d / "char_data.json").write_text(
        json.dumps({"character": {"leagueName": char_league or league}}, ensure_ascii=False),
        encoding="utf-8")
    _art = {"league": league, "rows": rows,
            "fetchedAt": "2026-12-10T10:00:00+08:00",
            "source": "GGG 官方 trade2"}
    if extra:
        _art.update(extra)
    (_d / "market_swap.json").write_text(
        json.dumps(_art, ensure_ascii=False), encoding="utf-8")


def _run_check(dirpath):
    """跑一次 check_market.check，★ 返回 (items, details)。"""
    _rep = cl5.Report()
    cl5.check(str(dirpath), _rep)
    return _rep.items, _rep.details


_GOOD_URL = "https://poe.game.qq.com/trade2/search/%E5%91%A8%E5%B9%B4/abc-_-123"
_ROW_OK = {"id": "m1", "name": "某装备", "accepted": True, "url": _GOOD_URL,
           "league": "S1", "dpsDelta": 1000.0,
           "price": {"amount": 2, "currency": "exalted"}}

with tempfile.TemporaryDirectory() as _t5:
    _d5 = Path(_t5)
    # 正常产物：全部判据应过
    _mk_market(_d5, "S1", [_ROW_OK])
    _items5, _det5 = _run_check(_d5)
    _by = dict((i["tag"], i) for i in _items5)
    for _t in ("J5-0", "J5-1", "J5-2", "J5-3", "J5-4", "J5-5", "J5-6", "J5-7"):
        if _t in _by:
            check("层5 %s 正常产物 -> 过" % _t, _by[_t]["pass"],
                  str(_by[_t])[:180])
        else:
            check("层5 %s 有判据项" % _t, False, "没有 %s" % _t)

    # J5-8 / J5-9 在没有 advice/fact_card 时应报缺失而不是静默过
    check("J5-8 缺 advice.json -> 报缺失且不静默过",
          _by.get("J5-8") is not None and _by["J5-8"]["pass"] is False,
          str(_by.get("J5-8"))[:180])

    # 故意违规：联赛与角色不一致 -> J5-1 红
    with tempfile.TemporaryDirectory() as _t5b:
        _d5b = Path(_t5b)
        _mk_market(_d5b, "S9", [_ROW_OK], char_league="S1")
        _items5b, _det5b = _run_check(_d5b)
        _byb = dict((i["tag"], i) for i in _items5b)
        check("J5-1 故意违规（联赛与角色不一致）-> 判据点名",
              _byb.get("J5-1") is not None and _byb["J5-1"]["pass"] is False,
              str(_byb.get("J5-1"))[:180])

    # 故意违规：行缺 accepted -> J5-2 红
    with tempfile.TemporaryDirectory() as _t5c:
        _d5c = Path(_t5c)
        _row_bad = dict(_ROW_OK)
        _row_bad.pop("accepted")
        _mk_market(_d5c, "S1", [_row_bad])
        _items5c, _det5c = _run_check(_d5c)
        _byc = dict((i["tag"], i) for i in _items5c)
        check("J5-2 故意违规（行缺 accepted）-> 判据点名",
              _byc.get("J5-2") is not None and _byc["J5-2"]["pass"] is False,
              str(_byc.get("J5-2"))[:180])

    # 故意违规：未知币种 -> J5-4 红
    with tempfile.TemporaryDirectory() as _t5d:
        _d5d = Path(_t5d)
        _row_cur = dict(_ROW_OK)
        _row_cur["price"] = {"amount": 3, "currency": "gcp"}
        _mk_market(_d5d, "S1", [_row_cur])
        _items5d, _det5d = _run_check(_d5d)
        _byd = dict((i["tag"], i) for i in _items5d)
        check("J5-4 故意违规（未知币种）-> 判据点名",
              _byd.get("J5-4") is not None and _byd["J5-4"]["pass"] is False,
              str(_byd.get("J5-4"))[:180])


print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
