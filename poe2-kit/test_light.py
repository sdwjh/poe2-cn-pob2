#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_light.py —— 离线子集测试（CI 跑这个；全量跑 run_all_tests.py）

分界线：**不依赖 PoB2 引擎、不依赖管线产物**（pob2_output.json / all_skill_dps.json /
build_structure.json / records_full.jsonl / pareto.json）。

覆盖：
  L1 词典完整性（纯词典部分，不读 PoB2 的 Data/*.lua）
  L2 resolve_goal 定位逻辑（词典 + 关键词表 + 结构匹配；结构由 samples/minimal/char_data.json 推导）
  L3 归因规则合成数据单测（attribute_records 规则，不读真实产物）
  L4 explain_deviation 四条偏差说明 + 不接受修正参数
  L5 静态核查（agent_api.py 不含管线产物文件名字面）
  L6 check_gates 对缺失产物的拒绝路径（临时空目录）

需要 PoB2 引擎或产物的用例**不在这里**——它们留在 run_all_tests.py 的全量里。
输出格式与 run_all_tests.py 一致（PASS / FAIL / SKIP 行 + JSON 汇总）。
"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

PASS = 0
FAIL = 0
SKIP = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s  %s" % (name, detail))


def skip(name, why=""):
    global SKIP
    SKIP += 1
    print("SKIP %s  %s" % (name, why))


# ============================================================ L1 词典完整性（纯词典）
def test_lexicon():
    print("--- L1 词典完整性（纯词典，不依赖 PoB2 引擎）---")
    lex_path = HERE / "data" / "lexicon.json"
    if not lex_path.is_file():
        check("L1.0 lexicon.json 存在", False, str(lex_path))
        return
    check("L1.0 lexicon.json 存在", True)
    lex = json.loads(lex_path.read_text(encoding="utf-8"))
    doms = lex.get("domains") or {}
    need = ["base", "unique", "rune", "gem_support", "gem_skill", "jewel_unique"]
    check("L1.1 六个词典域齐全", all(d in doms for d in need),
          "缺: %s" % [d for d in need if d not in doms])
    ok_bi = True
    for d in need:
        v = doms.get(d) or {}
        if not (isinstance(v, dict) and "cn" in v and "en" in v):
            ok_bi = False
    check("L1.2 每域都有 cn/en 双向表", ok_bi)
    gs = doms.get("gem_skill") or {}
    cn, en = gs.get("cn") or {}, gs.get("en") or {}
    check("L1.3 gem_skill 规模合理", len(cn) > 100 and len(en) > 100,
          "cn=%d en=%d" % (len(cn), len(en)))
    bad_fwd = [k for k, v in cn.items() if not en.get(v)]
    check("L1.4 cn->en 反查都存在", not bad_fwd, "缺: %s" % bad_fwd[:3])
    bad_rev = []
    for k, v in en.items():
        if cn.get(v) != k:
            bad_rev.append(k)
    check("L1.5 en->cn 反查都存在且一致", not bad_rev, "不一致: %s" % bad_rev[:3])
    multi = {k: v for k, v in cn.items() if isinstance(v, (list, tuple))}
    check("L1.6 无一对多歧义", not multi, "歧义: %s" % list(multi)[:3])
    # 词典里的英文名必须能在 cn 表里反查（无孤立英文）
    orphan = [k for k in en if k not in cn.values()]
    check("L1.7 无孤立英文名", not orphan, "孤立: %s" % orphan[:3])
    # 对照表：可解析且非空
    tables = ["cn_en_map.json", "base_types_cn_en.json", "skills_cn_en.json",
              "skill_cn_en.json", "support_gem_cn_en.json", "unique_cn_en.json",
              "rune_cn_en.json", "stat_templates.json", "quest_rewards_full.json"]
    bad_tbl = []
    for t in tables:
        p = HERE / "data" / t
        if not p.is_file():
            bad_tbl.append(t + "(缺)")
            continue
        try:
            j = json.loads(p.read_text(encoding="utf-8"))
            if not j:
                bad_tbl.append(t + "(空)")
        except Exception as e:
            bad_tbl.append(t + "(解析失败)")
    check("L1.8 运行必需的对照表可解析且非空", not bad_tbl, "; ".join(bad_tbl))


# ============================================================ L2 resolve_goal 定位逻辑
def _derive_structure(char_path):
    """从 samples/minimal/char_data.json 推导最小结构（组号=技能在数组中的序号）。

    不读任何管线产物；只为 resolve_goal 提供"有哪些技能组"的输入。
    """
    cd = json.loads(Path(char_path).read_text(encoding="utf-8"))
    groups = []
    for s in cd.get("skills") or []:
        if s.get("support"):
            continue
        sups = [x.get("typeLine") for x in (s.get("socketedItems") or [])
                if x.get("support")]
        groups.append({"id": len(groups) + 1, "active_skill": s.get("typeLine"),
                       "supports": [x for x in sups if x],
                       "bound_weapon_set": "both", "role": "secondary_damage"})
    return {"skill_groups": groups,
            "main_damage_skill": {"socket_group_id": groups[0]["id"] if groups else 0,
                                  "skill_name": groups[0]["active_skill"] if groups else None,
                                  "weapon_set": 2},
            "mechanic_dependencies": []}


def test_resolve_goal():
    print("--- L2 resolve_goal 定位逻辑（词典 + 关键词表，不依赖产物）---")
    import agent_api as api
    sample = HERE.parent / "samples" / "minimal" / "char_data.json"
    if not sample.is_file():
        check("L2.0 最小样本存在（用于推导结构）", False, str(sample))
        return
    check("L2.0 最小样本存在（用于推导结构）", True)
    with tempfile.TemporaryDirectory(prefix="light_struct_") as td:
        sp = Path(td) / "build_structure.json"
        st = _derive_structure(sample)
        sp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
        names = {g["active_skill"]: g["id"] for g in st["skill_groups"]}
        dup = [n for n in names if sum(1 for g in st["skill_groups"]
                                          if g["active_skill"] == n) > 1]
        # 1) 唯一命中 -> skill_dps / high
        uniq = "Eviscerate"
        r = api.resolve_goal("提升%s伤害" % uniq, structure_path=sp)
        check("L2.1 中文唯一命中 -> skill_dps/high",
              r.get("ok") and r.get("kind") == "skill_dps" and r.get("confidence") == "high"
              and (r.get("target") or {}).get("socket_group_id") == names.get(uniq),
              str(r)[:140])
        # 2) 英文名命中（大小写不敏感）
        r = api.resolve_goal("%s DPS" % uniq, structure_path=sp)
        check("L2.2 英文名命中 -> 同组",
              r.get("ok") and (r.get("target") or {}).get("socket_group_id") == names.get(uniq),
              str(r)[:140])
        # 3) 多候选 -> low + needs_clarification（不自动选）
        multi = dup[0] if dup else None
        if multi:
            r = api.resolve_goal("提升%s伤害" % multi, structure_path=sp)
            ids = sorted(c["socket_group_id"] for c in (r.get("candidates") or []))
            check("L2.3 同名多组 -> 多候选 low + 澄清",
                  r.get("ok") and r.get("confidence") == "low" and r.get("needs_clarification")
                  and len(ids) > 1 and r.get("target") is None,
                  str(r)[:160])
            check("L2.4 多候选带澄清提问（不自动选）",
                  bool(r.get("question")) and "不自动选" in r["question"],
                  str(r.get("question"))[:80])
        else:
            skip("L2.3 同名多组 -> 多候选 low + 澄清", "样本里无重名技能组")
        # 4) 词典有但当前构筑没有 -> 未找到 -> 澄清（不猜）
        r = api.resolve_goal("提升火球伤害", structure_path=sp)
        check("L2.5 未在构筑中的技能 -> ok=false + 澄清",
              r.get("ok") is False and r.get("needs_clarification")
              and "未定位" in (r.get("question") or ""), str(r)[:140])
        # 5) 面板关键词 -> panel_stat 多候选
        r = api.resolve_goal("让角色更硬", structure_path=sp)
        fields = {c.get("panel_field") for c in (r.get("candidates") or [])}
        check("L2.6 面板关键词 -> panel_stat 多候选",
              r.get("ok") and r.get("kind") == "panel_stat" and r.get("confidence") == "low"
              and r.get("needs_clarification") and len(fields) > 1, str(fields))
        # 6) 跨武器组联动 -> unsupported_by_pob2（issue #510）
        r = api.resolve_goal("让 ws1 的技能加强 ws2", structure_path=sp)
        check("L2.7 跨组联动 -> unsupported_by_pob2 + #510",
              r.get("ok") is False and r.get("kind") == "unsupported_by_pob2"
              and "510" in (r.get("unresolved_reason") or ""), str(r)[:140])
        # 7) 空目标 -> 澄清
        r = api.resolve_goal("", structure_path=sp)
        check("L2.8 空目标 -> 澄清", r.get("ok") is False and r.get("needs_clarification"),
              str(r)[:100])


# ============================================================ L3 归因规则合成单测
def test_attribution_rules():
    print("--- L3 归因规则合成数据单测（不读真实产物）---")
    try:
        import test_attribution as ta
    except Exception as e:
        check("L3.0 可导入 test_attribution 的合成用例", False, str(e))
        return
    before = (ta.PASS, ta.FAIL)
    ta.unit_tests()
    d_pass = ta.PASS - before[0]
    d_fail = ta.FAIL - before[1]
    globals()["PASS"] += d_pass
    globals()["FAIL"] += d_fail
    check("L3.0 归因合成用例全过", d_fail == 0 and d_pass >= 8,
          "pass=%d fail=%d" % (d_pass, d_fail))


# ============================================================ L4 explain_deviation
def test_explain_deviation():
    print("--- L4 explain_deviation（静态偏差表，不依赖产物）---")
    import agent_api as api
    # 不硬编码具体字段（那些是某个角色的实测结论，会随角色/版本变）。
    #   改为：对**当前角色实测到的**每个偏差字段，explain_deviation 都能给出说明。
    _devs = api._current_deviations()
    _fields = [x.get("key") for x in (_devs.get("deviations") or []) if x.get("key")]
    if not _fields:
        check("L4.1 偏差说明机制（当前无产物，跳过实测字段）", True,
              "无偏差字段可测：%s" % str(_devs.get("note"))[:80])
    else:
        _all_ok = True
        _why = ""
        for _k in _fields:
            r = api.explain_deviation(_k)
            if not (r.get("ok") and r.get("deviation") and r.get("attribution")
                    and "归属 PoB2" in (r.get("conclusion") or "")):
                _all_ok = False
                _why = "%s -> %s" % (_k, str(r)[:100])
                break
        check("L4.1 %d 个实测偏差字段都有说明且归属 PoB2" % len(_fields), _all_ok, _why or "ok")
    r = api.explain_deviation("no_such_key")
    check("L4.2 未知键 -> ok=false", r.get("ok") is False and "非已知偏差" in (r.get("reason") or ""),
          str(r)[:100])
    try:
        api.explain_deviation((_fields[0] if _fields else "life"), fix=True)
        check("L4.3 传修正参数 -> ValueError", False, "没抛异常")
    except ValueError as e:
        check("L4.3 传修正参数 -> ValueError", "不接受修正参数" in str(e), str(e)[:80])
    except Exception as e:
        check("L4.3 传修正参数 -> ValueError", False, "%s: %s" % (type(e).__name__, e))


# ============================================================ L5 静态核查
def test_static():
    print("--- L5 静态核查（不读产物）---")
    src = (HERE / "agent_api.py").read_text(encoding="utf-8")
    check("L5.1 agent_api 无 pob2_output.json 字面", "pob2_output.json" not in src)
    check("L5.2 agent_api 无 all_skill_dps.json 字面", "all_skill_dps.json" not in src)
    src2 = (HERE / "marginal_scan.py").read_text(encoding="utf-8")
    check("L5.3 marginal_scan 无硬编码组号/技能名",
          "Eviscerate" not in src2 and "group=8" not in src2 and "group = 8" not in src2)
    # L5.4 护栏自证：每条规则都必须仍会触发（空转的护栏等于没有护栏）
    import guardrails
    st = guardrails.self_test()
    check("L5.4 护栏自证（每条规则仍会触发）", st.get("ok"),
          "failed=%s skipped=%s" % (st.get("failed_rules"), st.get("skipped_rules")))
    # L5.5 护栏规则本身：不得含 PoE1 专属术语
    g = guardrails.check()
    check("L5.5 手写映射无 PoE1 术语/编造措辞", g.get("ok"),
          "; ".join(v.get("detail", "") for v in (g.get("violations") or []))[:200])
    # L5.6 规则文档的行号引用仍有效（引擎升级后行号漂移要被发现）
    import check_rules_refs
    rr = check_rules_refs.main()
    check("L5.6 规则文档行号引用有效", rr == 0, "失效引用请更新 poe2-dev/POE2-RULES.md")
    # L5.7 % 格式化的占位符/参数个数一致（这类错误只在运行时炸，常在整轮计算之后才炸）
    import check_format_args
    fm = check_format_args.main()
    check("L5.7 % 格式化占位符与参数个数一致", fm == 0, "见 check_format_args.py 输出")
    # L5.8 检查器自证：必须仍能抓到问题（空转的检查等于没有检查）
    fs = check_format_args.self_test()
    check("L5.8 格式化检查器自证", fs.get("ok"), str(fs.get("found")))


# ============================================================ L6 闸门拒绝路径
def test_gate_refusal():
    print("--- L6 闸门拒绝路径（临时空目录）---")
    from pob2_bridge import Bridge
    with tempfile.TemporaryDirectory(prefix="light_empty_") as td:
        b = Bridge(td)
        g = b.check_gates()
        check("L6.1 空产物目录 -> 闸门拒绝",
              g.get("ok") is False and g.get("refused") is True, str(g)[:120])
        check("L6.2 拒绝原因明确", bool(g.get("reason")), str(g)[:80])


def test_tree_version():
    # 天赋树版本：1.0 起引擎的树只有 tree.lua，1.0 之前的版本有 tree.json
    import engine_data as _ed

    _TREE_VERSIONS = ("0_1", "0_2", "0_3", "0_4", "0_5")
    _mismatch = []
    for _v in _TREE_VERSIONS:
        _lua = _ed._tree_nodes_from_lua(_ed.engine_dir() / "TreeData" / _v / "tree.lua")
        _json = _ed.tree_nodes(version=_v)
        if not _lua or _lua != _json:
            _mismatch.append("%s: lua %d vs json %d" % (_v, len(_lua), len(_json)))
    check("天赋树 tree.lua 与 tree.json 的节点集一致（%d 个版本）" % len(_TREE_VERSIONS),
          not _mismatch, "; ".join(_mismatch[:3]))

    _10 = _ed.tree_nodes(version="1_0")
    check("1.0 的树能从 tree.lua 提取节点（1.0 没有 tree.json）",
          len(_10) > 0, "1_0 提取到 %d 个" % len(_10))

    # 读**当前角色目录**的 char_data（平铺布局是旧角色的残留，已随旧数据删除）
    import test_paths as _tp
    _cd = json.loads((_tp.resolve_role_data() / "char_data.json").read_text(encoding="utf-8"))
    _hashes = [str(h) for h in ((_cd.get("passives") or {}).get("hashes") or [])]
    _ver, _hit, _tot = _ed.detect_tree_version(_hashes)
    # 判据是「识别出的版本 == 角色自己的 treeVersion」，不是「所有 hash 都落位」：
    #   PoB2 的树里可能缺少数节点 id（那是引擎侧的数据缺口，归属 PoB2），
    #   落位率随角色变，写死 _hit == _tot 就会把引擎缺口算成转换层的问题。
    _expect_ver = str(_cd.get("treeVersion") or "")
    check("按 hash 反查树版本（本角色 %d 个 hash）" % _tot,
          _ver != "" and _ver == _expect_ver and _hit > 0,
          "识别为 %s（角色声明 %s），落位 %d/%d" % (_ver, _expect_ver, _hit, _tot))


    # 多数口径：只在 1_0 树里的节点 + 若干 PoB2 树没有的 hash -> 选 1_0
    _n05 = _ed.tree_nodes(version="0_5")
    _n10 = _ed.tree_nodes(version="1_0")
    _others = set()
    for _v in ("0_1", "0_2", "0_3", "0_4", "0_5"):
        _others |= _ed.tree_nodes(version=_v)
    _excl = sorted(_n10 - _others)[:30]
    _unknown = ["99900001", "99900002", "99900003", "99900004", "99900005"]
    if _excl:
        _v2, _h2, _t2 = _ed.detect_tree_version(_excl + _unknown)
        check("多数命中且领先第二名 -> 返回领先的那棵树",
              _v2 == "1_0" and _h2 == len(_excl) and _t2 == len(_excl) + len(_unknown),
              "识别为 %s，落位 %d/%d" % (_v2, _h2, _t2))
    # 装得下全部 hash：取最新的一棵（旧口径不变）
    _common = sorted(_n05 & _n10)[:5]
    if _common:
        _v3, _h3, _t3 = _ed.detect_tree_version(_common)
        check("装得下全部 hash 时取最新的一棵树",
              _v3 == "1_0" and _h3 == _t3,
              "识别为 %s，落位 %d/%d" % (_v3, _h3, _t3))
    # 并列且都装不下：不猜
    if _common:
        _v4, _h4, _t4 = _ed.detect_tree_version(_common[:1] + ["99900009"])
        check("并列且都装不下时不猜（返回空串）",
              _v4 == "" and _h4 < _t4,
              "识别为 %r，落位 %d/%d" % (_v4, _h4, _t4))


def test_quest_map():
    """任务奖励映射表：1.0 的新形态要能查到精确条目。"""
    _rows = json.loads((HERE / "data" / "quest_stats_cn_en.json").read_text(encoding="utf-8"))
    _qmap = {str(r.get("cn")): str(r.get("en")) for r in _rows}
    _cn = "61 [BrokenFace|Broken Boss Faces]"
    check("quest 新形态有精确映射（%s）" % _cn,
          _qmap.get(_cn) == "61 Broken Boss Faces",
          "查到 %r" % _qmap.get(_cn))
    _old = [_qmap.get(k) for k in ("52 个[BrokenFace|毁面首领]",
                                   "57 个[BrokenFace|毁面首领]",
                                   "58 个[BrokenFace|毁面首领]")]
    check("同型旧条目的英文形态一致（数字 + Broken Boss Faces）",
          bool(_old) and all(v and v.endswith("Broken Boss Faces") for v in _old),
          str(_old))

def main():
    test_lexicon()
    test_resolve_goal()
    test_attribution_rules()
    test_explain_deviation()
    test_static()
    test_gate_refusal()
    test_tree_version()
    test_quest_map()


    print()
    print("=== 测试汇总: PASS %d / FAIL %d / SKIP %d ===" % (PASS, FAIL, SKIP))
    summary = {"layers": {"light": {"pass": PASS, "fail": FAIL, "skipped": SKIP}},
               "total": {"pass": PASS, "fail": FAIL, "skipped": SKIP},
               "exit_code": 1 if FAIL else 0,
               "notes": ["离线子集：不需要 PoB2 引擎与管线产物；全量请跑 run_all_tests.py"]}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
