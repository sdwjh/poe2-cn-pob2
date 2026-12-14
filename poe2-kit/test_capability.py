#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""能力清单（★ capability_summary）的测试。

★ 只读不计算：★ 不触发实测、★ 不调 PoB2、★ records_full.jsonl 只读统计（★ 不写回）。
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_paths  # noqa: E402
ROLE = test_paths.resolve_role_data()
os.environ["POE2_DATA_DIR"] = str(ROLE)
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


# ---------- 1 返回结构 ----------
_r = api.capability_summary()
check("1 ok=true", _r.get("ok") is True, str(_r)[:160])
check("1 tools 非空", bool(_r.get("tools")), str(list((_r.get("tools") or {}).keys()))[:160])
for _k in ("compare_build_to_ladder", "run_variant_measurement", "run_combined_measurement"):
    check("1 tools 含 %s" % _k, _k in (_r.get("tools") or {}),
          str(list((_r.get("tools") or {}).keys()))[:200])

# ---------- 2 unavailable_dimensions（★ 单连接边界下说明原因）----------
_got = set((_r.get("unavailable_dimensions") or {}).keys())
check("2 有不可用维度", bool(_got), str(sorted(_got)))
check("2 每个不可用维度都有 reason",
      all(bool((_r.get("unavailable_dimensions") or {}).get(k)) for k in _got),
      str(_r.get("unavailable_dimensions"))[:200])
check("2 需要外部对照的维度说明是单连接边界",
      ("边界" in ((_r.get("unavailable_dimensions") or {}).get("keystone") or ""))
      and ("边界" in ((_r.get("unavailable_dimensions") or {}).get("quest_rewards") or "")),
      str(_r.get("unavailable_dimensions"))[:240])

# ---------- 3 data_boundaries（★ 边界内没有外部对照样本）----------
_db = _r.get("data_boundaries") or {}
check("3 same_archetype_sample == 0（★ 没有外部对照样本）",
      _db.get("same_archetype_sample") == 0, str(_db)[:200])
check("3 generic_reference_sample == 0（★ 没有外部对照样本）",
      _db.get("generic_reference_sample") == 0, str(_db)[:200])
check("3 note 说明是单连接边界",
      ("边界" in (_db.get("note") or "")), str(_db)[:240])
check("3 仓库里没有 ladder 对照快照（★ 旧角色的，已删）",
      not (HERE / "data" / "ladder_snapshot.json").exists(),
      str(HERE / "data" / "ladder_snapshot.json"))

# ---------- 4 工具清单来自实际函数 ----------
check("4 每个 key 都有对应函数",
      all(hasattr(api, k) for k in (_r.get("tools") or {})),
      str([k for k in (_r.get("tools") or {}) if not hasattr(api, k)])[:160])
check("4 本模块定义的公开函数都被列进清单（★ 不漏）",
      all(k in (_r.get("tools") or {}) for k in dir(api)
          if not k.startswith("_") and callable(getattr(api, k, None))
          and getattr(getattr(api, k, None), "__module__", "") == api.__name__),
      str([k for k in dir(api) if not k.startswith("_") and callable(getattr(api, k, None))
           and getattr(getattr(api, k, None), "__module__", "") == api.__name__
           and k not in (_r.get("tools") or {})])[:200])

# ---------- 5 只读不计算（★ 记录行数不变）----------
_rec = Path(ROLE) / "scan" / "records_full.jsonl"
_before = len([x for x in _rec.read_text(encoding="utf-8").splitlines() if x.strip()]) if _rec.is_file() else 0
api.capability_summary()
_after = len([x for x in _rec.read_text(encoding="utf-8").splitlines() if x.strip()]) if _rec.is_file() else 0
check("5 只读不计算（★ records_full.jsonl 行数不变）", _before == _after,
      "%d -> %d" % (_before, _after))

# ---------- 6 recommended_next（★ 确定性建议）----------
_rn = _r.get("recommended_next") or {}
check("6 recommended_next 存在且为 dict", bool(_rn) and isinstance(_rn, dict),
      str(_rn)[:160])
# 6.1 blocked 集合 == unavailable_dimensions 的 key 集合（★ 派生，★ 不硬编码）
_rnb = set(_rn.get("blocked") or [])
check("6 blocked == unavailable_dimensions key 集合",
      _rnb == _got, "blocked=%s un=%s" % (sorted(_rnb), sorted(_got)))
# 6.2 can_* 与对应工具是否在 tools 里一致（★ 派生，★ 不硬编码）
for _tool, _flag in (("compare_build_to_ladder", "can_compare_bd"),
                     ("run_variant_measurement", "can_measure_variant"),
                     ("run_combined_measurement", "can_measure_combined")):
    _expect = _tool in (_r.get("tools") or {})
    check("6 %s == (%s in tools)" % (_flag, _tool), _rn.get(_flag) is _expect,
          "flag=%s in_tools=%s" % (_rn.get(_flag), _expect))
# 6.3 suggestion 含 blocked 每个维度名（★ blocked 非空时）
_sug = _rn.get("suggestion") or ""
_missing = [k for k in sorted(_rn.get("blocked") or []) if k not in _sug]
check("6 suggestion 含每个 blocked 维度名（★ blocked 非空）",
      (not _rn.get("blocked")) or not _missing,
      "missing=%s suggestion=%s" % (_missing, _sug[:200]))
# 6.4 suggestion 措辞与样本量分支一致（★ >20 与 ≤20 两分支）
_both_gt = (_db.get("same_archetype_sample") or 0) > 20 and (_db.get("generic_reference_sample") or 0) > 20
check("6 suggestion 样本量分支措辞一致（★ >20/≤20）",
      bool(_sug) and ((">20" in _sug) == _both_gt) and (("<20" in _sug or "≤20" in _sug) == (not _both_gt)),
      "both_gt=%s suggestion=%s" % (_both_gt, _sug[:200]))

# ---------- 7 measured_variants（★ 只读统计实测证据）----------
import tempfile
_scan_orig = getattr(api, "SCAN", None)
try:
    # 7.1 文件缺失 -> total_accepted=0，不抛异常
    _tmp1 = Path(tempfile.mkdtemp())
    api.SCAN = _tmp1
    _mv0 = api.capability_summary()["data_boundaries"]["measured_variants"]
    check("7.1 缺失记录文件 -> total_accepted=0 不抛（note=无实测记录）",
          _mv0.get("total_accepted") == 0 and _mv0.get("by_type") == {}
          and _mv0.get("note") == "无实测记录", str(_mv0)[:200])
    # 7.1b 格式异常 -> total_accepted=0，不抛异常
    _tmp1b = Path(tempfile.mkdtemp())
    (_tmp1b / "records_full.jsonl").write_text("not a json line\n{坏行\n", encoding="utf-8")
    api.SCAN = _tmp1b
    _mv0b = api.capability_summary()["data_boundaries"]["measured_variants"]
    check("7.1b 坏行格式异常 -> total_accepted=0 不抛", _mv0b.get("total_accepted") == 0,
          str(_mv0b)[:200])
    # 7.2 fixture：2×support_swap + 1×combined accepted=true，1×passive_toggle accepted=false 不计
    _tmp2 = Path(tempfile.mkdtemp())
    (_tmp2 / "records_full.jsonl").write_text("\n".join([
        json.dumps({"accepted": True, "variant_type": "support_swap"}, ensure_ascii=False),
        json.dumps({"accepted": True, "variant_type": "support_swap"}, ensure_ascii=False),
        json.dumps({"accepted": True, "variant_type": "combined"}, ensure_ascii=False),
        json.dumps({"accepted": False, "variant_type": "passive_toggle"}, ensure_ascii=False),
    ]) + "\n", encoding="utf-8")
    api.SCAN = _tmp2
    _mv = api.capability_summary()["data_boundaries"]["measured_variants"]
    check("7.2a fixture total_accepted==3（★ accepted=false 不计入）",
          _mv.get("total_accepted") == 3, str(_mv)[:200])
    check("7.2b by_type 只统计实际记录（★ support_swap×2 combined×1，★ 无预设 passive_toggle）",
          _mv.get("by_type") == {"support_swap": 2, "combined": 1}, str(_mv.get("by_type")))
finally:
    api.SCAN = _scan_orig
# 7.3 真实记录：capability_summary() 调用前后行数不变（★ 只读不写）
_b7 = len([x for x in _rec.read_text(encoding="utf-8").splitlines() if x.strip()]) if _rec.is_file() else 0
api.capability_summary()
_a7 = len([x for x in _rec.read_text(encoding="utf-8").splitlines() if x.strip()]) if _rec.is_file() else 0
check("7.3 measured_variants 只读（★ records_full.jsonl 行数不变）", _b7 == _a7, "%d -> %d" % (_b7, _a7))


# ---------- 8 last_used 与 mark_tool_used ----------
# ★ mark_tool_used 现在**会落盘**（★ 写 tool_usage.json）-> ★ 本组把落盘目标指到**临时路径**：
#   1) 不污染真实的 poe2-kit/data/tool_usage.json（★ 运行产物，★ 不该被测试写脏）；
#   2) 本组「last_used 默认是 null」在**重复运行**下依然稳定（★ 不依赖上次运行的残留）。
try:
    api.set_tool_usage_file_override(Path(tempfile.mkdtemp()) / "tool_usage.json")
    _r6 = api.capability_summary()
    _tools6 = _r6.get("tools") or {}
    check("8 每个工具条目都有 last_used 字段",
          all("last_used" in (v or {}) for v in _tools6.values()),
          str([k for k, v in _tools6.items() if "last_used" not in (v or {})])[:160])
    check("8 last_used 默认是 null",
          all((v or {}).get("last_used") is None for v in _tools6.values()),
          str([(k, (v or {}).get("last_used")) for k, v in list(_tools6.items())[:3]])[:160])
    _m6 = api.mark_tool_used("compare_build_to_ladder")
    check("8 mark_tool_used(已存在的工具) -> ok=true",
          _m6.get("ok") is True and _m6.get("tool") == "compare_build_to_ladder", str(_m6)[:160])
    _m6b = api.mark_tool_used("not_a_tool")
    check("8 mark_tool_used(不存在的工具) -> ok=false + reason",
          _m6b.get("ok") is False and ("not_a_tool" in (_m6b.get("reason") or "")), str(_m6b)[:160])
finally:
    api.clear_tool_usage_file_override()

# ---------- 9 mark_tool_used 持久化（★ tool_usage.json 原子写）----------
# 每个用例都把工具使用表指到独立临时路径（set_tool_usage_file_override），测完还原（不污染真实产物）。
import datetime as _dt  # noqa: E402



def _usage_tmp_path():
    """造一个独立的临时 tool_usage.json 路径（并指过去）"""
    _p = Path(tempfile.mkdtemp()) / "tool_usage.json"
    api.set_tool_usage_file_override(_p)
    return _p


try:
    # 9.1 合法工具 -> ok=true + persisted=true + 文件里有该键 + 时间戳可被 fromisoformat 解析
    _p91 = _usage_tmp_path()
    _m91 = api.mark_tool_used("compare_build_to_ladder")
    _d91 = json.loads(_p91.read_text(encoding="utf-8")) if _p91.is_file() else {}
    try:
        _ts91 = _dt.datetime.fromisoformat(_m91.get("last_used") or "")
    except Exception:
        _ts91 = None
    check("9.1 mark_tool_used(合法工具) -> ok/persisted/落盘/时间戳可解析",
          _m91.get("ok") is True and _m91.get("persisted") is True
          and _d91.get("compare_build_to_ladder") == _m91.get("last_used")
          and _ts91 is not None, str(_m91)[:160])

    # 9.2 capability_summary 回读 last_used（★ 非 null 且 == 上一步写入的值）
    _p92 = _usage_tmp_path()
    _m92 = api.mark_tool_used("compare_build_to_ladder")
    _sum92 = api.capability_summary()
    _last92 = ((_sum92.get("tools") or {}).get("compare_build_to_ladder") or {}).get("last_used")
    check("9.2 capability_summary 回读 last_used == 写入值",
          _last92 is not None and _last92 == _m92.get("last_used"),
          "last_used=%s written=%s" % (_last92, _m92.get("last_used")))

    # 9.3 非法工具 -> ok=false 且**不落盘**（★ 只有校验通过的合法工具才写）
    _p93 = _usage_tmp_path()
    api.mark_tool_used("compare_build_to_ladder")   # ★ 先写一个合法工具（★ 让文件存在）
    _m93 = api.mark_tool_used("not_a_tool")
    _d93 = json.loads(_p93.read_text(encoding="utf-8")) if _p93.is_file() else {}
    check("9.3 mark_tool_used(非法工具) -> ok=false 且不落盘",
          _m93.get("ok") is False and "not_a_tool" not in _d93,
          str(_m93)[:160])

    # 9.4 文件缺失 -> capability_summary 正常返回、last_used 全 None、不抛异常
    _p94 = _usage_tmp_path()
    api.mark_tool_used("compare_build_to_ladder")
    if _p94.is_file():
        _p94.unlink()
    try:
        _sum94 = api.capability_summary()
        _err94 = None
    except Exception as e:
        _sum94 = {}
        _err94 = e
    check("9.4 文件缺失 -> capability_summary 正常、last_used 全 None、不抛",
          _err94 is None and bool(_sum94.get("tools"))
          and all((v or {}).get("last_used") is None
                  for v in (_sum94.get("tools") or {}).values()),
          "err=%s" % (_err94,))

    # 9.5 坏 JSON -> capability_summary 正常返回、last_used 全 None、不抛异常
    _p95 = _usage_tmp_path()
    _p95.write_text("{ not json", encoding="utf-8")
    try:
        _sum95 = api.capability_summary()
        _err95 = None
    except Exception as e:
        _sum95 = {}
        _err95 = e
    check("9.5 坏 JSON -> capability_summary 正常、last_used 全 None、不抛",
          _err95 is None and bool(_sum95.get("tools"))
          and all((v or {}).get("last_used") is None
                  for v in (_sum95.get("tools") or {}).values()),
          "err=%s" % (_err95,))
    # 9.5b tool_usage_status：读失败时留痕（区分「文件没有」和「文件坏了」）
    _st94 = (_sum94.get("data_boundaries") or {}).get("tool_usage_status")
    check("9.5b 文件缺失 -> tool_usage_status == missing",
          _st94 == "missing", "status=%s" % (_st94,))
    _st95 = (_sum95.get("data_boundaries") or {}).get("tool_usage_status")
    check("9.5c 坏 JSON -> tool_usage_status == corrupt",
          _st95 == "corrupt", "status=%s" % (_st95,))

    # 9.5d 正常文件 -> tool_usage_status == ok
    _p95d = _usage_tmp_path()
    _p95d.write_text(json.dumps({"compare_build_to_ladder": "2026-12-10T00:00:00+08:00"}),
                       encoding="utf-8")
    api.set_tool_usage_file_override(_p95d)
    _sum95d = api.capability_summary()
    _st95d = (_sum95d.get("data_boundaries") or {}).get("tool_usage_status")
    _lu95d = ((_sum95d.get("tools") or {}).get("compare_build_to_ladder") or {}).get("last_used")
    check("9.5d 正常文件 -> tool_usage_status == ok 且 last_used 有值",
          _st95d == "ok" and _lu95d == "2026-12-10T00:00:00+08:00",
          "status=%s last_used=%s" % (_st95d, _lu95d))

    # 9.5e 状态透出到 status_snapshot（派生自 capability_summary）
    _snap95e = api.status_snapshot()
    _st95e = (_snap95e.get("data_state") or {}).get("tool_usage_status")
    check("9.5e status_snapshot 带 tool_usage_status",
          _st95e == "ok", "status=%s" % (_st95e,))

    # 9.6 写入失败（★ 父目录不存在）-> persisted=false、ok 仍为 true、不抛异常
    _p96 = Path(tempfile.mkdtemp()) / "no_such_dir" / "tool_usage.json"
    api.set_tool_usage_file_override(_p96)
    try:
        _m96 = api.mark_tool_used("compare_build_to_ladder")
        _err96 = None
    except Exception as e:
        _m96 = {}
        _err96 = e
    check("9.6 写入失败 -> persisted=false、ok=true、不抛异常、无 .tmp 残留",
          _err96 is None and _m96.get("ok") is True and _m96.get("persisted") is False
          and not _p96.with_name("tool_usage.json.tmp").exists(),
          "err=%s res=%s" % (_err96, str(_m96)[:120]))
finally:
    api.clear_tool_usage_file_override()



# ---------- 10 recommended_next 的 usage 字段（★ recently_used / not_yet_used / usage_note）----------
# ★ 本组把落盘目标指到**独立临时路径**，★ 测完还原（★ 不污染真实产物）。
try:
    # 10.1 无使用记录 -> recently_used 空、not_yet_used 含所有工具、usage_note 写「无使用记录」
    _p101 = Path(tempfile.mkdtemp()) / "tool_usage.json"
    api.set_tool_usage_file_override(_p101)
    _sum101 = api.capability_summary()
    _rn101 = _sum101.get("recommended_next") or {}
    _tools101 = _sum101.get("tools") or {}
    check("10.1 无使用记录 -> recently_used 为空",
          _rn101.get("recently_used") == [], str(_rn101)[:200])
    check("10.1 无使用记录 -> not_yet_used 含所有工具",
          set(_rn101.get("not_yet_used") or []) == set(_tools101.keys()),
          "rn=%d tools=%d" % (len(_rn101.get("not_yet_used") or []), len(_tools101)))
    check("10.1 无使用记录 -> usage_note 写「无使用记录」",
          (_rn101.get("usage_note") or "") == "无使用记录", str(_rn101.get("usage_note"))[:140])

    # 10.2 标记一个工具后 -> recently_used 含它、not_yet_used 不含、usage_note 含时间戳
    _p102 = Path(tempfile.mkdtemp()) / "tool_usage.json"
    api.set_tool_usage_file_override(_p102)
    _m102 = api.mark_tool_used("compare_build_to_ladder")
    _sum102 = api.capability_summary()
    _rn102 = _sum102.get("recommended_next") or {}
    check("10.2 标记后 recently_used 含该工具",
          "compare_build_to_ladder" in (_rn102.get("recently_used") or []), str(_rn102)[:200])
    check("10.2 标记后 not_yet_used 不含该工具",
          "compare_build_to_ladder" not in (_rn102.get("not_yet_used") or []), str(_rn102)[:200])
    check("10.2 usage_note 含时间戳",
          (_m102.get("last_used") or "") in (_rn102.get("usage_note") or ""),
          "note=%s ts=%s" % (str(_rn102.get("usage_note"))[:140], _m102.get("last_used")))
    check("10.2 usage_note 含「最近用过」与「尚未使用」两段",
          ("最近用过" in (_rn102.get("usage_note") or ""))
          and ("尚未使用" in (_rn102.get("usage_note") or "")),
          str(_rn102.get("usage_note"))[:200])

    # 10.3 recommended_next 只读不写（★ 调用前后 tool_usage.json 内容不变）
    _p103 = Path(tempfile.mkdtemp()) / "tool_usage.json"
    api.set_tool_usage_file_override(_p103)
    api.mark_tool_used("resolve_goal")
    _before103 = _p103.read_text(encoding="utf-8")
    for _ in range(3):
        _s103 = api.capability_summary()
        _rn103 = _s103.get("recommended_next") or {}
    _after103 = _p103.read_text(encoding="utf-8")
    check("10.3 recommended_next 只读不写（★ 文件内容不变）",
          _before103 == _after103,
          "before=%d after=%d" % (len(_before103), len(_after103)))
    check("10.3 只读时 recently_used 仍能读到已标记工具",
          "resolve_goal" in ((_rn103.get("recently_used") or [])), str(_rn103)[:200])
finally:
    api.clear_tool_usage_file_override()


# ---------- 11 status_snapshot()（★ 一次读完环境）----------
import subprocess as _sp  # noqa: E402


def _git_out(args):
    """★ 测试自己跑一次 git（★ 与被测实现独立对比）。"""
    try:
        _p = _sp.run(["git"] + list(args), capture_output=True, text=True,
                     encoding="utf-8", errors="replace", timeout=10, cwd=str(api.HERE))
        if _p.returncode != 0:
            return None
        return (_p.stdout or "").strip()
    except Exception:
        return None


_snap11 = api.status_snapshot()
check("11 status_snapshot() 返回 ok=true", _snap11.get("ok") is True, str(_snap11)[:200])
for _f11 in ("environment", "capabilities", "data_state", "suggested_first_action"):
    check("11 顶层字段齐全：%s" % _f11, _f11 in _snap11, str(list(_snap11.keys()))[:160])

# 11.2 environment.head == 自己跑的 git rev-parse --short HEAD
_exp_head11 = _git_out(["rev-parse", "--short", "HEAD"])
check("11.2 environment.head == git rev-parse --short HEAD",
      (_snap11.get("environment") or {}).get("head") == _exp_head11,
      "got=%r exp=%r" % ((_snap11.get("environment") or {}).get("head"), _exp_head11))

# 11.3 working_tree_clean == 实际 git status --porcelain 是否为空
_exp_clean11 = (_git_out(["status", "--porcelain"]) == "")
check("11.3 environment.working_tree_clean 与实际 git status 一致",
      (_snap11.get("environment") or {}).get("working_tree_clean") == _exp_clean11,
      "got=%r exp=%r" % ((_snap11.get("environment") or {}).get("working_tree_clean"), _exp_clean11))

# 11.4 capabilities.available_tools == capability_summary()["tool_count"]
_cap11 = api.capability_summary()
check("11.4 capabilities.available_tools == capability_summary 的 tool_count",
      (_snap11.get("capabilities") or {}).get("available_tools") == _cap11.get("tool_count"),
      "snap=%r cap=%r" % ((_snap11.get("capabilities") or {}).get("available_tools"), _cap11.get("tool_count")))

# 11.5 data_state.unavailable_dimensions == capability_summary 的 unavailable_dimensions 的 key 列表
check("11.5 data_state.unavailable_dimensions == 对照层不可用维度 key 列表",
      (_snap11.get("data_state") or {}).get("unavailable_dimensions")
      == sorted((_cap11.get("unavailable_dimensions") or {}).keys()),
      str((_snap11.get("data_state") or {}).get("unavailable_dimensions"))[:160])

# 11.6 只读不写：★ 调用前后 tool_usage.json 行数不变
_rec11 = api._TOOL_USAGE_FILE
_n11b = (len(_rec11.read_text(encoding="utf-8").splitlines())
         if _rec11.is_file() else 0)
for _ in range(3):
    api.status_snapshot()
_n11a = (len(_rec11.read_text(encoding="utf-8").splitlines())
         if _rec11.is_file() else 0)
check("11.6 status_snapshot 只读不写（★ tool_usage.json 行数不变）", _n11b == _n11a,
      "%d -> %d" % (_n11b, _n11a))

print()


# ---------- 12 工具使用表路径运行期解析 ----------
# 场景：import 之后才设 POE2_TOOL_USAGE_FILE -> 路径必须跟着变。
# 旧实现（import 时求值）会锁死路径，多角色场景写错文件且不报错。
_env12_saved = os.environ.get('POE2_TOOL_USAGE_FILE')
try:
    os.environ.pop('POE2_TOOL_USAGE_FILE', None)
    api.clear_tool_usage_file_override()
    _d12 = api._resolve_tool_usage_file()
    check('12 无环境变量时固定落到 kit/data（不跟随角色目录）',
          _d12 == (api.HERE / 'data' / 'tool_usage.json').resolve(),
          'resolved=%s' % (_d12,))
    # 设了 POE2_DATA_DIR 也不该改落点（使用记录是会话级元数据，不是角色产物）
    _role_dir12 = api._resolve_data_dir()
    if (_role_dir12 / 'tool_usage.json').parent.is_dir():
        check('12 设了 POE2_DATA_DIR 仍落到 kit/data（不写角色目录）',
              api._resolve_tool_usage_file()
              == (api.HERE / 'data' / 'tool_usage.json').resolve(),
              'role=%s resolved=%s' % (_role_dir12, api._resolve_tool_usage_file()))
    with tempfile.TemporaryDirectory() as _tmp12:
        _want12 = Path(_tmp12) / 'tool_usage.json'
        os.environ['POE2_TOOL_USAGE_FILE'] = str(_want12)
        _d12b = api._resolve_tool_usage_file()
        check('12 运行期解析跟随 POE2_TOOL_USAGE_FILE（不锁死在 import 时的值）',
              _d12b == _want12.resolve(),
              'resolved=%s expect=%s' % (_d12b, _want12))
        check('12 api._TOOL_USAGE_FILE 与解析函数一致（外部读法不返回陈旧常量）',
              api._TOOL_USAGE_FILE == api._resolve_tool_usage_file(),
              'attr=%s resolve=%s' % (api._TOOL_USAGE_FILE, api._resolve_tool_usage_file()))
    with tempfile.TemporaryDirectory() as _tmp12b:
        _ov12 = Path(_tmp12b) / 'tool_usage.json'
        api.set_tool_usage_file_override(_ov12)
        _ok12 = api._TOOL_USAGE_FILE == _ov12.resolve()
        api.clear_tool_usage_file_override()
        _back12 = api._TOOL_USAGE_FILE == api._resolve_tool_usage_file()
        check('12 显式覆盖生效、清除后回到运行期解析',
              _ok12 and _back12,
              'override_ok=%s back_ok=%s' % (_ok12, _back12))
finally:
    api.clear_tool_usage_file_override()
    if _env12_saved is None:
        os.environ.pop('POE2_TOOL_USAGE_FILE', None)
    else:
        os.environ['POE2_TOOL_USAGE_FILE'] = _env12_saved

print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
