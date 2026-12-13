#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""形态级变体（★ 辅助组合替换 / 天赋节点增删）的测试。

★ 变体构造只做「确定性改写」：★ 不猜、★ 不映射、★ 不验证连通性。
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_paths  # noqa: E402
os.environ["POE2_DATA_DIR"] = str(test_paths.resolve_role_data())
import marginal_scan as ms  # noqa: E402
import agent_api as api  # noqa: E402

ROLE = test_paths.resolve_role_data()
CHAR = ROLE / "char_data.json"
PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


def _char():
    return json.loads(CHAR.read_text(encoding="utf-8"))


def _pick_group(char, n=None, min_supports=1):
    """找一个带辅助的技能组（不写死组号）。

    辅助的定义直接用生产代码的（ms._group_supports）：
    1.0 允许把**主动技能**插进另一个技能的插槽，那类条目不是辅助；
    混进来会让「替换辅助」变成「删主动技能」。
    """
    for i, sk in enumerate(char.get("skills") or []):
        _gi, sups = ms._group_supports(char, i)
        if n is not None:
            if len(sups) == n:
                return i, sups
        elif len(sups) >= min_supports:
            return i, sups
    return None, None




def _pick_groups(char, min_supports=1):
    """★ 多个带辅助的技能组（★ 不写死组号）。"""
    out = []
    for i, sk in enumerate(char.get("skills") or []):
        _gi, sups = ms._group_supports(char, i)
        if len(sups) >= min_supports:
            out.append((i, sups))
    return out
_c = _char()
_dict = ms.support_gem_names()

# ---------- 1 support_swap 构造正确 ----------
_i, _sups = _pick_group(_c, min_supports=2)
check("1 找到带辅助的技能组", _i is not None and len(_sups) >= 2, str(_sups))
_rm = _sups[0] if _sups else None
_add = next((x for x in ("Elemental Armament III", "Elemental Armament I", "Verglas",
                              "Execute III", "Embitter") if x in _dict and x not in _sups), None)
_v = ms.build_support_swap_variant(_c, _i, remove_support=_rm, add_support=_add)
check("1 变体 accepted=true", _v.get("accepted") is True, str(_v)[:180])
_vc = ms.apply_variant(_c, _v, {})
_new_sups = [si.get("typeLine") for si in _vc["skills"][_i].get("socketedItems") or []
                if si.get("support")]
check("1 移除的辅助不见了", _rm not in _new_sups, str(_new_sups))
check("1 加入的辅助在组里", _add in _new_sups, str(_new_sups))
check("1 其他辅助没动",
      [s for s in _new_sups if s not in (_rm, _add)] == [s for s in _sups if s != _rm],
      str(_new_sups))
check("1 辅助数量不变（★ 替换而非新增）", len(_new_sups) == len(_sups),
      "%d vs %d" % (len(_new_sups), len(_sups)))
check("1 其他字段没动（★ 主技能/装备/天赋）",
      _vc["skills"][_i]["typeLine"] == _c["skills"][_i]["typeLine"]
      and _vc["equipment"] == _c["equipment"]
      and _vc["passives"] == _c["passives"], "")

# ---------- 2 词典外 / 重复 / 超上限 -> 一律拒绝 ----------
_v2 = ms.build_support_swap_variant(_c, _i, remove_support=_rm, add_support="TotallyNotAGemXyz")
check("2 词典外辅助 -> accepted=false", _v2.get("accepted") is False, str(_v2)[:180])
check("2 reason 含「不在词典」", ("不在词典" in (_v2.get("reason") or "")),
      str(_v2.get("reason"))[:140])
_v2b = ms.build_support_swap_variant(_c, _i, remove_support=None, add_support=_sups[0])
check("2b 重复辅助 -> accepted=false + 「重复」",
      _v2b.get("accepted") is False and ("重复" in (_v2b.get("reason") or "")),
      str(_v2b.get("reason"))[:140])
_i5, _sups5 = _pick_group(_c, n=ms.MAX_SUPPORTS_PER_GROUP)
if _i5 is not None:
    _addn = next((x for x in ("Elemental Armament III", "Elemental Armament I", "Verglas")
                  if x in _dict and x not in _sups5), None)
    _v2c = ms.build_support_swap_variant(_c, _i5, remove_support=None, add_support=_addn)
    check("2c 超过 PoB2 上限 -> accepted=false + 「上限」",
          _v2c.get("accepted") is False and ("上限" in (_v2c.get("reason") or "")),
          str(_v2c.get("reason"))[:140])

# ---------- 3 passive_toggle 只接受 hash ----------
_v3 = ms.build_passive_toggle_variant(_c, add_hashes=["Elemental Focus"], remove_hashes=[])
check("3 节点名输入 -> accepted=false", _v3.get("accepted") is False, str(_v3)[:180])
check("3 reason 含「只支持 hash 输入」", ("只支持 hash 输入" in (_v3.get("reason") or "")),
      str(_v3.get("reason"))[:160])
_cur = _c["passives"]["hashes"]
_v3b = ms.build_passive_toggle_variant(_c, add_hashes=[999999], remove_hashes=[_cur[0]])
check("3b hash 输入 -> accepted=true", _v3b.get("accepted") is True, str(_v3b)[:160])
_vc3 = ms.apply_variant(_c, _v3b, {})
check("3b 应用后 hash 集合正确（★ 增删）",
      (999999 in _vc3["passives"]["hashes"]) and (_cur[0] not in _vc3["passives"]["hashes"]),
      str(_vc3["passives"]["hashes"][:5]))
check("3b 其他字段没动（★ 技能/装备）",
      _vc3["skills"] == _c["skills"] and _vc3["equipment"] == _c["equipment"], "")
_v3c = ms.build_passive_toggle_variant(_c, add_hashes=[_cur[0]], remove_hashes=[])
check("3c 已存在节点 -> accepted=false + 「节点已存在」",
      _v3c.get("accepted") is False and ("节点已存在" in (_v3c.get("reason") or "")),
      str(_v3c.get("reason"))[:140])

# ---------- 4 归因字段完整（★ 只记改了什么 + 实测结果）----------
_f = ms.variant_record_fields(_v, 12345.6, -50.2)
for _k in ("variant_type", "group_id", "removed", "added", "delta_dps", "delta_ehp", "accepted"):
    check("4 归因字段含 %s" % _k, _k in _f, str(_f)[:220])
_fj = json.dumps(_f, ensure_ascii=False)
check("4 归因不写评价（★ 无「应该/更好/错误/推荐」）",
      not any(w in _fj for w in ("应该", "更好", "错误", "推荐")), _fj[:200])
_f3 = ms.variant_record_fields(_v3b, 8900.2, 0.0)
check("4b 天赋变体归因含 added/removed（★ hash 列表）",
      _f3.get("added") == [999999] and _f3.get("removed") == [_cur[0]], str(_f3)[:200])

# ---------- 5 报告小节存在 ----------
import run_e2e as _e2e
_lines = []
_e2e._render_variant_changes(_lines, {})
_txt = "\n".join(_lines)
check("5 报告含「形态变更实测」节", ("形态变更实测" in _txt), _txt[:220])
check("5 无记录时标「本轮未实测」", ("本轮未实测" in _txt), _txt[:260])
_lines2 = []
_e2e._render_variant_changes(_lines2, {"variant_records": {"scanned": True, "records": [
    {"id": "supswap_g11_a_b", "variant_type": "support_swap", "group_id": 11,
     "removed": "Garukhan's Resolve", "added": "Elemental Armament II",
     "added_level": 20, "added_quality": 20, "deltaDps": 12345.6, "accepted": True},
    {"id": "passtoggle_a1_r2", "variant_type": "passive_toggle",
     "added": [12345], "removed": [67890], "deltaDps": 8900.2, "accepted": True}]}})
_txt2 = "\n".join(_lines2)
check("5 有记录时列出辅助组合替换",
      ("辅助组合替换" in _txt2) and ("Elemental Armament II" in _txt2), _txt2[:320])
check("5 有记录时列出天赋节点增删",
      ("天赋节点增删" in _txt2) and ("12345" in _txt2), _txt2[:320])
check("5 小节只列实测、★ 不判断对错",
      ("不判断" in _txt2) and ("错误" not in _txt2), _txt2[:320])


# ---------- 21 组合变更（★ combined）----------
_groups21 = _pick_groups(_c, min_supports=2)
check("21 找到两个带辅助的组", len(_groups21) >= 2, str(len(_groups21)))
_g1 = _groups21[0] if _groups21 else (None, None)
_g2 = _groups21[1] if len(_groups21) > 1 else (None, None)
_used21 = set((_g1[1] or []) + (_g2[1] or []))
_cand21 = [x for x in ("Elemental Armament III", "Elemental Armament I", "Verglas",
                        "Execute III", "Embitter") if x in _dict and x not in _used21]
_add21a = _cand21[0] if _cand21 else None
_add21b = _cand21[1] if len(_cand21) > 1 else None
_ch21 = [{"kind": "support_swap", "group_id": _g1[0], "remove": _g1[1][0], "add": _add21a},
         {"kind": "support_swap", "group_id": _g2[0], "remove": _g2[1][0], "add": _add21b},
         {"kind": "passive_toggle", "add_hashes": [999999], "remove_hashes": []}]
_v21, _ok21, _why21 = ms.build_combined_variant(_c, _ch21)
check("21a 组合变体 accepted=true", _ok21 is True, str(_why21)[:160])
check("21a 变体标记 variant_type=combined",
      (_v21 or {}).get("variant_type") == "combined", str(_v21)[:160])
if _ok21:
    _vc21 = ms.apply_variant(_c, _v21, {})
    _ns21a = [x.get("typeLine") for x in _vc21["skills"][_g1[0]].get("socketedItems", [])]
    _ns21b = [x.get("typeLine") for x in _vc21["skills"][_g2[0]].get("socketedItems", [])]
    check("21a 第 1 组辅助已换",
          (_g1[1][0] not in _ns21a) and (_add21a in _ns21a), str(_ns21a))
    check("21a 第 2 组辅助已换",
          (_g2[1][0] not in _ns21b) and (_add21b in _ns21b), str(_ns21b))
    check("21a 天赋 hash 已加", 999999 in _vc21["passives"]["hashes"],
          str(_vc21["passives"]["hashes"][:5]))
    check("21a 其他字段没动（★ 装备/技能）",
          _vc21["equipment"] == _c["equipment"] and _vc21["skills"][_g2[0]]["typeLine"] == _c["skills"][_g2[0]]["typeLine"], "")

# 21b 任一 change 被拒 -> 整体拒绝（★ reason 指出第几项）
_ch21b = [{"kind": "passive_toggle", "add_hashes": [999998]},
          {"kind": "support_swap", "group_id": _g1[0], "remove": _g1[1][0], "add": "NotAGemXyz"}]
_v21b, _ok21b, _why21b = ms.build_combined_variant(_c, _ch21b)
check("21b 任一 change 被拒 -> 整体拒绝", _ok21b is False, str(_why21b)[:160])
check("21b reason 指出第几项 + 原因",
      ("第 2 项" in _why21b) and ("不在词典" in _why21b), str(_why21b)[:160])

# 21c 组合上限
_v21c, _ok21c, _why21c = ms.build_combined_variant(
    _c, [{"kind": "passive_toggle", "add_hashes": [1]} for _ in range(11)])
check("21c 超过上限 -> 拒绝 + 「上限」",
      _ok21c is False and ("上限" in _why21c), str(_why21c)[:140])

# 21d run_combined_measurement 参数校验（★ 不跑实测）
_r21d1 = api.run_combined_measurement([])
check("21d 空 changes -> 「必须指定至少一个变动」",
      _r21d1.get("ok") is False and ("必须指定至少一个变动" in (_r21d1.get("reason") or "")),
      str(_r21d1)[:140])
_r21d2 = api.run_combined_measurement([{"kind": "equip_swap", "x": 1}])
check("21d 非法 kind -> ok=false + reason",
      _r21d2.get("ok") is False and bool(_r21d2.get("reason")), str(_r21d2)[:160])
_r21d3 = api.run_combined_measurement([{"kind": "support_swap", "group_id": 11, "remove": "A"}])
check("21d support_swap 缺 add -> ok=false + reason",
      _r21d3.get("ok") is False and ("add" in (_r21d3.get("reason") or "")), str(_r21d3)[:160])
_r21d4 = api.run_combined_measurement([{"kind": "passive_toggle"}])
check("21d passive_toggle 缺 hash -> ok=false + reason",
      _r21d4.get("ok") is False and ("hash" in (_r21d4.get("reason") or "")), str(_r21d4)[:160])
_r21d5 = api.run_combined_measurement([{"kind": "passive_toggle", "add_hashes": [1]}] * 11)
check("21d 超过上限 -> ok=false + 「上限」",
      _r21d5.get("ok") is False and ("上限" in (_r21d5.get("reason") or "")), str(_r21d5)[:140])

# 21e 不猜组合（★ 空 changes 的 reason 里没有候选组合）
check("21e 空 changes 不给候选组合",
      ("Elemental Armament" not in (_r21d1.get("reason") or ""))
      and ("Perfection" not in (_r21d1.get("reason") or "")), str(_r21d1.get("reason"))[:140])

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
