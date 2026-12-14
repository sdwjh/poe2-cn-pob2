#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""边界与对照层实测接口的测试。

边界：本工具只服务**一份连接数据**（最新给的那份），不保留旧角色。
ladder 同 BD 中位数对照依赖的是**另一个角色**的快照（archetype 与中位数都来自它），
拿它对照当前角色会给出误导性的差异，所以整块功能**不在边界内**。

本文件守两件事：
  1) 边界确实生效：对照层明确说不在边界内，不返回外部对照值，也不抛异常；
  2) 仍在用的实测接口（get_measured_variant / run_variant_measurement）行为不变。
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_paths  # noqa: E402
os.environ["POE2_DATA_DIR"] = str(test_paths.resolve_role_data())
import agent_api as api  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ---------- 1 边界：对照层不在边界内 ----------
_r = api.compare_build_to_ladder()
check("1 对照层明确不在边界内", _r.get("ok") is False and _r.get("out_of_scope") is True,
      str(_r)[:140])
check("1 给得出原因", bool(_r.get("reason")), str(_r)[:140])
check("1 不返回任何外部对照值（★ 没有 top_differences / archetype / all_dimensions）",
      not _r.get("top_differences") and not _r.get("archetype") and not _r.get("all_dimensions"),
      str({k: _r.get(k) for k in ("top_differences", "archetype", "all_dimensions")})[:160])
check("1 不抛异常（★ 不阻塞后续计算）", isinstance(_r, dict), str(type(_r)))

# ---------- 2 边界：旧角色的对照快照确实不在仓库里 ----------
SNAP = HERE / "data" / "ladder_snapshot.json"
check("2 仓库里没有 ladder 对照快照（★ 旧角色的，已删）", not SNAP.exists(), str(SNAP))

# ---------- 3 边界：报告里写清楚「不在边界内」 ----------
import run_e2e as _e2e
_lines = []
_e2e._render_ladder_compare(_lines, {"ladder_compare": _r})
_txt = "\n".join(_lines)
check("3 报告写明不在边界内", ("不在边界内" in _txt), _txt[:200])
check("3 报告说明所有数字来自当前角色的实测",
      ("当前这一份连接数据" in _txt), _txt[:240])
check("3 报告没有外部对照值（★ 没有 ladder 中位数与占比）",
      ("vs ladder" not in _txt) and ("ladder 占比" not in _txt)
      and ("差异最大的前三项" not in _txt), _txt[:240])

# ---------- 4 边界：能力清单里相关维度标成不可用并给原因 ----------
_cap = api.capability_summary()
_un = _cap.get("unavailable_dimensions") or {}
check("4 能力清单有不可用维度", bool(_un), str(list(_un.keys()))[:160])
check("4 每个不可用维度都有 reason",
      all(bool(v) for v in _un.values()), str(_un)[:200])
check("4 reason 说明原因（★ 不是「数据坏了」）",
      all(bool(v) and ("解析失败" not in v) and ("损坏" not in v) for v in _un.values()),
      str(_un)[:240])
check("4 需要外部对照的维度说明是单连接边界",
      ("边界" in (_un.get("keystone") or "")) and ("边界" in (_un.get("quest_rewards") or "")),
      str({k: _un.get(k) for k in ("keystone", "quest_rewards")})[:240])

# ---------- 16 prefer 语义（★ 多条命中怎么取舍）----------
_bk16 = tempfile.mkdtemp(prefix="ladder_pref_")
_rows16 = [
    {"id": "v1", "variant_type": "support_swap", "group_id": 11,
     "removed": "Garukhan's Resolve", "added": "Elemental Armament II",
     "accepted": True, "delta_dps": -500000.0, "delta_ehp": 0.0, "effectKind": "dps_change"},
    {"id": "v2", "variant_type": "support_swap", "group_id": 11,
     "removed": "Garukhan's Resolve", "added": "Elemental Armament III",
     "accepted": True, "delta_dps": -860000.0, "delta_ehp": 0.0, "effectKind": "dps_change"}]
_d16 = os.path.join(_bk16, "rec")
os.makedirs(_d16, exist_ok=True)
Path(_d16, "records_full.jsonl").write_text(
    "\n".join(json.dumps(r, ensure_ascii=False) for r in _rows16) + "\n", encoding="utf-8")
_q16 = {"variant_type": "support_swap", "group_id": 11, "removed": "Garukhan's Resolve"}
_best16 = api.get_measured_variant(scan_dir=_d16, prefer="best", **_q16)
_worst16 = api.get_measured_variant(scan_dir=_d16, prefer="worst", **_q16)
_mag16 = api.get_measured_variant(scan_dir=_d16, prefer="magnitude", **_q16)
check("16 prefer=best -> ΔDPS 最大的（★ -50 万）", (_best16 or {}).get("delta_dps") == -500000.0,
      str(_best16)[:180])
check("16 prefer=worst -> ΔDPS 最小的（★ -86 万）", (_worst16 or {}).get("delta_dps") == -860000.0,
      str(_worst16)[:180])
check("16 prefer=magnitude -> 绝对值最大的（★ -86 万）", (_mag16 or {}).get("delta_dps") == -860000.0,
      str(_mag16)[:180])
_def16 = api.get_measured_variant(scan_dir=_d16, **_q16)
check("16 默认就是 best", (_def16 or {}).get("delta_dps") == -500000.0, str(_def16)[:180])

# ---------- 17/18 run_variant_measurement 参数校验（★ 不跑实测）----------
_r17a = api.run_variant_measurement("equip_swap", add="X")
check("17 变体类型不合法 -> ok=false + reason",
      _r17a.get("ok") is False and bool(_r17a.get("reason")), str(_r17a)[:160])
_r17b = api.run_variant_measurement("support_swap", group_id=11, remove="Y")
check("17 support_swap 缺 add -> 「必须指定要加入的辅助」",
      _r17b.get("ok") is False and ("必须指定要加入的辅助" in (_r17b.get("reason") or "")),
      str(_r17b)[:160])
_r17c = api.run_variant_measurement("passive_toggle")
check("17 passive_toggle 缺 hash -> 「必须指定要新增或移除的天赋节点 hash」",
      _r17c.get("ok") is False and ("hash" in (_r17c.get("reason") or "")),
      str(_r17c)[:180])
_r17d = api.run_variant_measurement("support_swap", remove="Y", add="Z")
check("17 support_swap 缺 group_id -> ok=false + reason",
      _r17d.get("ok") is False and bool(_r17d.get("reason")), str(_r17d)[:160])

# ---------- 18 不自动推荐替换目标 ----------
_r18 = api.run_variant_measurement("support_swap", group_id=11, remove="Garukhan's Resolve")
check("18 add 为空 -> ok=false + 「必须指定要加入的辅助」",
      _r18.get("ok") is False and ("必须指定要加入的辅助" in (_r18.get("reason") or "")),
      str(_r18)[:160])
check("18 不自动推荐替换目标（★ reason 里没有候选辅助名）",
      ("Elemental Armament" not in (_r18.get("reason") or ""))
      and ("Perfection" not in (_r18.get("reason") or "")), str(_r18.get("reason"))[:160])

# ---------- 19 实测后记录可读（★ runner 模拟一次实测的写回）----------
_dd19 = os.path.join(_bk16, "role")
os.makedirs(os.path.join(_dd19, "scan"), exist_ok=True)


def _fake_runner(argv):
    """★ 模拟 marginal_scan：★ 把一条实测记录写回 records_full.jsonl。"""
    _rec = os.path.join(_dd19, "scan", "records_full.jsonl")
    _row = {"id": "supswap_fake", "variant_type": "support_swap", "group_id": 11,
            "removed": "Garukhan's Resolve", "added": "Elemental Armament III",
            "accepted": True, "delta_dps": -860403.5, "delta_ehp": 0.0,
            "effectKind": "dps_change"}
    with open(_rec, "a", encoding="utf-8") as _fh:
        _fh.write(json.dumps(_row, ensure_ascii=False) + "\n")
    return 0, "ok", ""


_r19 = api.run_variant_measurement("support_swap", group_id=11, remove="Garukhan's Resolve",
                                  add="Elemental Armament III", data_dir=_dd19, runner=_fake_runner)
check("19 实测成功 -> ok=true + record.delta_dps",
      _r19.get("ok") is True and (_r19.get("record") or {}).get("delta_dps") == -860403.5,
      str(_r19)[:200])
check("19 返回 duration_seconds（★ Agent 知道花了多久）",
      isinstance(_r19.get("duration_seconds"), (int, float)), str(_r19)[:160])
_mv19 = api.get_measured_variant("support_swap", group_id=11, removed="Garukhan's Resolve",
                                scan_dir=os.path.join(_dd19, "scan"))
check("19 写回后 get_measured_variant 能读到", (_mv19 or {}).get("delta_dps") == -860403.5,
      str(_mv19)[:200])

# ---------- 20 compare_build_to_ladder 不自动触发实测（★ 只读不写）----------
_rec20 = Path(_dd19, "scan", "records_full.jsonl")
_n20 = len([x for x in _rec20.read_text(encoding="utf-8").splitlines() if x.strip()])
api.compare_build_to_ladder(scan_dir=os.path.join(_dd19, "scan"))
_n20b = len([x for x in _rec20.read_text(encoding="utf-8").splitlines() if x.strip()])
check("20 对照层不触发实测（★ 记录行数不变）", _n20 == _n20b, "%d -> %d" % (_n20, _n20b))
shutil.rmtree(_bk16, ignore_errors=True)


# ---------- 21 combined 记录的实测关联（直接测 get_measured_variant）----------
_bk21 = tempfile.mkdtemp(prefix="ladder_comb_")
_d21 = os.path.join(_bk21, "rec")
os.makedirs(_d21, exist_ok=True)
_rec21 = {"id": "combined_x", "variant_type": "combined", "accepted": True,
          "delta_dps": 8900.2, "delta_ehp": -120.0, "effectKind": "dps_change",
          "changes": [{"kind": "support_swap", "group_id": 11, "remove": "A", "add": "B"},
                      {"kind": "passive_toggle", "add_hashes": [12345], "remove_hashes": []}]}
Path(_d21, "records_full.jsonl").write_text(json.dumps(_rec21, ensure_ascii=False) + "\n", encoding="utf-8")
_mv21 = api.get_measured_variant("combined", scan_dir=_d21,
                                require_change_kinds=("equip_swap",))
check("21 combined + require_change_kinds=equip_swap -> 无匹配（记录里没有换装）",
      _mv21 is None, str(_mv21)[:180])
_mv21b = api.get_measured_variant("combined", scan_dir=_d21)
check("21 combined 记录能读到", bool(_mv21b), str(_mv21b)[:180])
check("21 combined 记录带回 delta_dps / accepted / source",
      (_mv21b or {}).get("delta_dps") == 8900.2 and (_mv21b or {}).get("accepted") is True
      and bool((_mv21b or {}).get("source")), str(_mv21b)[:200])
# 21b 无记录时返回 None（调用方据此写「未实测」）
_d21b = os.path.join(_bk21, "rec2")
os.makedirs(_d21b, exist_ok=True)
Path(_d21b, "records_full.jsonl").write_text("", encoding="utf-8")
_mv21b2 = api.get_measured_variant("combined", scan_dir=_d21b)
check("21b 无 combined 记录 -> None", _mv21b2 is None, str(_mv21b2)[:180])
shutil.rmtree(_bk21, ignore_errors=True)