#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨层判据的测试用例（JX-1 / JX-2 / JX-4）。

★ JX-1 / JX-4 用**源码级**反向验证（★ 造一份违规副本，★ 判据必须抓到）；
★ JX-2 用真实目录解析验证（★ 不联网）。
"""
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_crosslayer as cc  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ==================== JX-1 具名白名单 ====================
_v1 = cc.violations_jx_1()
check("JX-1 现状（regress.py 用具名白名单）-> 无违规", not _v1, str(_v1)[:200])

# 故意违规：临时换一份带数字额度的 regress.py -> 判据必须抓到
_src = (HERE / "regress.py").read_text(encoding="utf-8")
_bak = HERE / "_tmp_regress_backup.py"
try:
    shutil.copyfile(HERE / "regress.py", _bak)
    _bad = _src.replace("_KNOWN_SELFCHECK_BAD = ()",
                        "_KNOWN_SELFCHECK_BAD = ()  # len(_bad) <= 4")
    (HERE / "regress.py").write_text(_bad, encoding="utf-8")
    _v1b = cc.violations_jx_1()
    check("JX-1 故意违规（数字额度）-> 判据抓到", len(_v1b) >= 1, str(_v1b)[:200])
finally:
    shutil.copyfile(_bak, HERE / "regress.py")
    _bak.unlink(missing_ok=True)
check("JX-1 还原后无违规", not cc.violations_jx_1(), str(cc.violations_jx_1())[:200])

# ==================== JX-2 runner 支持角色布局 ====================
_v2 = cc.violations_jx_2()
check("JX-2 现状（runner 支持 --data-dir）-> 无违规", not _v2, str(_v2)[:200])

# 故意违规：临时换一份不支持 --data-dir 的 runner -> 判据必须抓到
_rat = (HERE / "run_all_tests.py").read_text(encoding="utf-8")
_bak2 = HERE / "_tmp_runner_backup.py"
try:
    shutil.copyfile(HERE / "run_all_tests.py", _bak2)
    # ★ 负例要破坏**真实代码**，★ 只改文档字符串是抓不到的
    _bad2 = _rat.replace('    if "--data-dir" in sys.argv:',
                        '    if "--never-used" in sys.argv:')
    _bad2 = _bad2.replace('_env["POE2_DATA_DIR"] = str(_dd)',
                          '_env["POE2_OLD_ENV"] = str(_dd)')
    (HERE / "run_all_tests.py").write_text(_bad2, encoding="utf-8")
    _v2b = cc.violations_jx_2()
    check("JX-2 故意违规（runner 不支持 --data-dir）-> 判据抓到", len(_v2b) >= 1, str(_v2b)[:200])
finally:
    shutil.copyfile(_bak2, HERE / "run_all_tests.py")
    _bak2.unlink(missing_ok=True)
check("JX-2 还原后无违规", not cc.violations_jx_2(), str(cc.violations_jx_2())[:200])

# ==================== JX-4 判据输出四段 ====================
_v4 = cc.violations_jx_4()
check("JX-4 现状（判据脚本都有四段）-> 无违规", not _v4, str(_v4)[:200])

# 故意违规：临时把某个判据脚本的四段删掉一段 -> 判据必须抓到
_target = HERE / cc.CRITERIA_SCRIPTS[1]
_bak3 = HERE / "_tmp_crit_backup.py"
try:
    shutil.copyfile(_target, _bak3)
    _bad3 = _bak3.read_text(encoding="utf-8").replace("期望:", "XX:")
    _target.write_text(_bad3, encoding="utf-8")
    _v4b = cc.violations_jx_4()
    check("JX-4 故意违规（判据脚本缺四段之一）-> 判据抓到", len(_v4b) >= 1, str(_v4b)[:200])
finally:
    shutil.copyfile(_bak3, _target)
    _bak3.unlink(missing_ok=True)
check("JX-4 还原后无违规", not cc.violations_jx_4(), str(cc.violations_jx_4())[:200])

# ==================== JX-5 主流程不 import 可选外部源 ====================
_v5 = cc.violations_jx_5()
check("JX-5 现状（主流程不 import 可选外部源）-> 无违规", not _v5, str(_v5)[:200])

# 故意违规：临时给一个主流程模块加上 import knowledge_graph -> 判据必须抓到
_target5 = HERE / cc.MAIN_FLOW_MODULES[2]
_bak5 = HERE / "_tmp_mainflow_backup.py"
try:
    shutil.copyfile(_target5, _bak5)
    _bad5 = _bak5.read_text(encoding="utf-8").replace("import json", "import json\nimport knowledge_graph", 1)
    _target5.write_text(_bad5, encoding="utf-8")
    _v5b = cc.violations_jx_5()
    check("JX-5 故意违规（主流程 import 可选外部源）-> 判据抓到", len(_v5b) >= 1, str(_v5b)[:200])
finally:
    shutil.copyfile(_bak5, _target5)
    _bak5.unlink(missing_ok=True)
check("JX-5 还原后无违规", not cc.violations_jx_5(), str(cc.violations_jx_5())[:200])


print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
