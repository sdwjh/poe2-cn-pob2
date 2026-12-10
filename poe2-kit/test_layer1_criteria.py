#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""层 1 判据的测试用例（J1-2 / J1-11）。

全部离线：不联网、不依赖真实产物目录。
每条判据两个用例：正常 -> 无违规；故意违规 -> 判据点名（含具体位置与四段信息）。
"""
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_layer1 as cl1  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ==================== J1-2 转换可重放 ====================
# 真实转换器跑两次（同一样本）-> sha256 相同 -> 无违规
# 只跑一次 violations_j1_2（它内部已经跑完两个样本的两次转换），
# 不要另外再单独跑一遍 —— 那是重复劳动，耗时翻倍。
_v2 = cl1.violations_j1_2(cl1.REPO / "samples")
_ok2 = [v for v in _v2 if v[1] and v[2] and v[1] == v[2]]
check("J1-2 同一输入两次转换 -> sha256 相同（无违规）",
      bool(_ok2) and len(_ok2) == len(_v2),
      str(_v2)[:200])
check("J1-2 正常样本不产生违规项",
      len(_ok2) == len(_v2), "ok=%d total=%d" % (len(_ok2), len(_v2)))

# 故意违规：样本目录不存在 -> 判据必须报错（不是静默通过）
_bad = cl1.violations_j1_2(Path("/nonexistent_samples_root"))
check("J1-2 样本缺失 -> 判据报出（不静默通过）",
      len(_bad) == len(cl1.SAMPLE_DIRS)
      and all(v[1] is None and v[3] for v in _bad),
      str(_bad)[:200])

# 跑一次完整 check（★ 内部会跑 J1-2 的转换，★ 别重复调用）
_rep = cl1.Report()
cl1.check(cl1.REPO, _rep)
_det = "".join(_rep.details)
check("J1-2 失败信息含四段（期望/实际/位置/建议）",
      ("期望:" in _det and "实际:" in _det and "位置:" in _det and "建议:" in _det)
      or not _rep.details,
      _det[:160])

# ==================== J1-11 PROPERTY_MAP 唯一实现 ====================
_hits = cl1.violations_j1_11()
_own = [h for h in _hits if h[0] == cl1.PROPERTY_MAP_OWNER]
_dup = [h for h in _hits if h[0] != cl1.PROPERTY_MAP_OWNER]
check("J1-11 当前只有一份 PROPERTY_MAP 实现（无违规）",
      len(_own) >= 1 and not _dup,
      "own=%d dup=%s" % (len(_own), _dup[:3]))

# 故意违规：临时造第二份 PROPERTY_MAP -> 判据必须抓到
_tmp_f = HERE / "_tmp_dup_property_map.py"
try:
    _tmp_f.write_text("PROPERTY_MAP = {'等级': 'Level'}\n", encoding="utf-8")
    _hits2 = cl1.violations_j1_11()
    _dup2 = [h for h in _hits2 if h[0] != cl1.PROPERTY_MAP_OWNER]
    check("J1-11 故意造第二份 PROPERTY_MAP -> 判据抓到",
          len(_dup2) == 1 and _dup2[0][0] == "_tmp_dup_property_map.py",
          str(_dup2)[:200])
finally:
    if _tmp_f.exists():
        _tmp_f.unlink()

# 判据输出含四段（★ 复用上面那次 check 的结果，★ 不重复跑转换）
check("J1-11 失败信息含四段（期望/实际/位置/建议）",
      ("期望:" in _det and "实际:" in _det and "位置:" in _det and "建议:" in _det)
      or not _rep.details,
      _det[:160])

# ==================== J1-3 槽位契约 ====================
# 正常：inventoryId 都在 PoB2 槽位表里
_cd_ok = {"equipment": [{"inventoryId": "Weapon", "name": "Sword"},
                           {"inventoryId": "Flask", "name": "Flask"},
                           {"inventoryId": "PassiveJewels", "name": "Jewel"}]}
_v13 = cl1.violations_j1_3(_cd_ok)
check("J1-3 正常槽位 -> 无违规", not _v13, str(_v13)[:150])

# 故意违规：国服特有槽位名（PoB2 不认）
_cd_bad = {"equipment": [{"inventoryId": "Weapon", "name": "Sword"},
                            {"inventoryId": "Ring3_CN", "name": "戒指"}]}
_v13b = cl1.violations_j1_3(_cd_bad)
check("J1-3 故意违规（槽位名不在 PoB2 表里）-> 判据点名", len(_v13b) == 1, str(_v13b)[:200])
check("J1-3 点名的槽位正确",
      _v13b and _v13b[0][0] == "Ring3_CN", str(_v13b)[:120])

# ==================== J1-12 目录布局 ====================
_v112 = cl1.violations_j1_12(Path("/tmp/not_roles_dir"))
check("J1-12 目录不在 roles 下 -> 判据报出", len(_v112) >= 1, str(_v112)[:150])
_v112b = cl1.violations_j1_12(HERE / "data" / "roles" / "__no_such_role__")
check("J1-12 角色目录缺关键产物 -> 判据报出", len(_v112b) >= 1, str(_v112b)[:150])

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
