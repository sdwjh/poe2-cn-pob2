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


# ==================== J5-2 市场行的 accepted 与官方深链 ====================
_GOOD_URL = "https://poe.game.qq.com/trade2/search/%E5%91%A8%E5%B9%B4/abc-_-123"
_mkt_ok = [("market_swap.json", {}, [{"id": "m1", "accepted": True, "url": _GOOD_URL},
                                      {"id": "m2", "accepted": False, "url": _GOOD_URL}])]
_vs52 = cl5.violations_j5_2(_mkt_ok, "", "synthetic")
check("J5-2 正常市场记录 -> 无违规", not _vs52, str(_vs52)[:150])

# 故意违规 A：accepted=true 但没有官方深链
_mkt_bad1 = [("market_swap.json", {}, [{"id": "m3", "accepted": True, "url": None}])]
_vs52a = cl5.violations_j5_2(_mkt_bad1, "", "synthetic")
check("J5-2 故意违规（accepted=true 无深链）-> 判据点名", len(_vs52a) == 1, str(_vs52a)[:200])
check("J5-2 点名的条目 id 正确",
      _vs52a and _vs52a[0]["id"] == "m3", str(_vs52a)[:120])

# 故意违规 B：accepted=null 出现在可购买小节
_mkt_bad2 = [("market_find_ring.json", {}, [{"id": "m4", "accepted": None, "url": _GOOD_URL}])]
_rep_bad = "## 在售市场" + chr(10) + chr(10) + "- m4 | 某某戒指 | 价格 1 exalted" + chr(10)
_vs52b = cl5.violations_j5_2(_mkt_bad2, _rep_bad, "synthetic")
check("J5-2 故意违规（accepted=null 出现在可购买小节）-> 判据点名",
      len(_vs52b) == 1, str(_vs52b)[:200])
check("J5-2 失败信息含四段",
      bool(_vs52b) and all(k in _vs52b[0]["text"] for k in ("期望:", "实际:", "位置:", "建议:")),
      (_vs52b[0]["text"][:200] if _vs52b else "无违规"))


# ==================== J5-3 Δ 全为 0 的批次要说明原因 ====================
_recs53_ok = [{'id': 'sup_1', 'accepted': True, 'deltaDps': 0.0,
                'levelNote': '加入的辅助未指定等级，按 0 级计算'}]
_v53 = cl5.violations_j5_3(_recs53_ok, '')
check('J5-3 正常（Δ=0 但有原因说明）-> 无违规', not _v53, str(_v53)[:200])

# 故意违规：Δ=0 却没写原因 -> 判据必须抓到
_recs53_bad = [{'id': 'sup_1', 'accepted': True, 'deltaDps': 0.0}]
_v53b = cl5.violations_j5_3(_recs53_bad, '')
check('J5-3 故意违规（Δ=0 无原因说明）-> 判据抓到', len(_v53b) >= 1, str(_v53b)[:200])
check('J5-3 点名的记录 id 正确',
      any(x.get('id') == 'sup_1' for x in _v53b),
      str([x.get('id') for x in _v53b])[:160])
check('J5-3 失败信息含四段与真 0 / 没生效的区分',
      all(all(k in (x.get('text') or '') for k in ('期望:', '实际:', '位置:', '建议:'))
          for x in _v53b),
      str([(x.get('text') or '')[:80] for x in _v53b])[:200])

# 报告层：形态变更实测小节里 Δ=0 的行必须写出原因
_rep53_bad = ('## 形态变更实测' + chr(10) + chr(10) +
              '1. 组 11：移除 Verglas，加入 Physical Mastery → ΔDPS 0.0（accepted=true）' + chr(10))
_v53c = cl5.violations_j5_3([], _rep53_bad)
check('J5-3 故意违规（报告里 Δ=0 的行没写原因）-> 判据抓到', len(_v53c) >= 1, str(_v53c)[:200])
_rep53_ok = ('## 形态变更实测' + chr(10) + chr(10) +
            '1. 组 11：移除 Verglas，加入 Physical Mastery（未指定等级） → ΔDPS 0.0（accepted=true）' + chr(10))
_v53d = cl5.violations_j5_3([], _rep53_ok)
check('J5-3 正常（报告里 Δ=0 的行写了原因）-> 无违规', not _v53d, str(_v53d)[:200])

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
