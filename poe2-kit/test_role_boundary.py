#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单一连接边界的测试。

规则（长期有效）：
  1. 只算一份连接数据 —— data/current_role.txt 指向的那份；
  2. 拿到新连接 -> 旧数据一律丢弃，重新抓取重新算；
  3. 不保留旧角色的任何产物与样本。

这里守的是**规则本身**：指针唯一、丢弃彻底、抓取前清空、换连接后目录里不留旧东西。
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import role_boundary as rb  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ---------- 1 指针是唯一真相来源 ----------
_s = rb.show()
check("1 有当前角色", bool(_s.get("role")), str(_s)[:140])
# 分享码：仓库里只放占位，真实码从环境变量 POE2_SHARE_CODE 读
#   （一条断言守住三件事：文件是占位、环境变量优先、没有环境变量时不把占位当成码）
_pointer_file = (HERE / "data" / rb.SHARE_POINTER)
_venv = os.environ.get(rb.SHARE_ENV, "")
os.environ[rb.SHARE_ENV] = "ENVTESTCODE"
_env_wins = rb.current_share_code() == "ENVTESTCODE"
if _venv:
    os.environ[rb.SHARE_ENV] = _venv
else:
    os.environ.pop(rb.SHARE_ENV, None)
check("1 分享码：仓库指针只放占位，环境变量优先，本地文件兜底",
      rb.SHARE_PLACEHOLDER in _pointer_file.read_text(encoding="utf-8")
      and _env_wins
      and rb.current_share_code() != rb.SHARE_PLACEHOLDER
      and (not (rb.DATA / rb.SHARE_LOCAL_POINTER).is_file()
           or bool((rb.DATA / rb.SHARE_LOCAL_POINTER).read_text(encoding="utf-8").strip())),
      "占位=%s 环境变量优先=%s 当前=%s"
      % (rb.SHARE_PLACEHOLDER in _pointer_file.read_text(encoding="utf-8"),
         _env_wins, rb.current_share_code()))
check("1 角色目录在 data/roles/ 下",
      (rb.role_dir().name == _s["role"]) and ("roles" in rb.role_dir().parts), str(rb.role_dir()))
check("1 样本目录在 samples/ 下", "samples" in rb.sample_dir().parts, str(rb.sample_dir()))
check("1 磁盘上的角色目录只有当前角色（★ 没有角色时为空集也算成立）",
      set(rb.list_roles()) <= {_s["role"]}, str(rb.list_roles()))
check("1 磁盘上的角色样本只有当前角色（★ 没有角色时为空集也算成立）",
      set(rb.list_samples()) <= {_s["role"]}, str(rb.list_samples()))

# ---------- 2 丢弃旧数据是彻底的 ----------
_tmp = Path(tempfile.mkdtemp(prefix="rb_test_"))
# 指针文件也是真实文件 -> 备份后还原（★ 测试不能改项目的边界）
_ptr_backup = {}
for _pf in (rb.DATA / rb.ROLE_POINTER, rb.DATA / rb.SHARE_POINTER,
            rb.DATA / rb.SHARE_LOCAL_POINTER):
    _ptr_backup[_pf] = _pf.read_bytes() if _pf.is_file() else None
try:
    _roles = _tmp / "roles"
    _samples = _tmp / "samples"
    _roles.mkdir(parents=True)
    _samples.mkdir(parents=True)
    for _n in ("old-a", "old-b"):
        (_roles / _n).mkdir()
        (_roles / _n / "char_data.json").write_text("{}", encoding="utf-8")
        (_samples / _n).mkdir()
        (_samples / _n / "GetRoleInfo.json").write_text("{}", encoding="utf-8")
    (_roles / "keep").mkdir()
    (_samples / "keep").mkdir()
    (_samples / "minimal").mkdir()
    _old_roles, _old_samples = rb.ROLES_DIR, rb.SAMPLES_DIR
    rb.ROLES_DIR, rb.SAMPLES_DIR = _roles, _samples
    _dr = rb.discard_stale_roles(keep="keep")
    _ds = rb.discard_stale_samples(keep="keep")
    check("2 旧角色产物目录被删", set(_dr) == {"old-a", "old-b"}, str(_dr))
    check("2 旧角色样本目录被删", set(_ds) == {"old-a", "old-b"}, str(_ds))
    check("2 当前角色目录留着", (_roles / "keep").is_dir(), str(list(_roles.iterdir())))
    check("2 minimal 留着（★ 它不是角色样本）", (_samples / "minimal").is_dir(),
          str(list(_samples.iterdir())))
    # 2b 清空角色产物
    (_roles / "keep" / "char_data.json").write_text("{}", encoding="utf-8")
    (_roles / "keep" / "scan").mkdir()
    rb.wipe_role_artifacts("keep")
    _gone = not (_roles / "keep" / "char_data.json").exists()
    check("2b 角色目录里的旧产物被清空", _gone, str(list((_roles / "keep").iterdir())))
    _gone2 = not (_roles / "keep" / "scan").exists()
    check("2b 角色目录里的旧子目录被清空", _gone2, str(list((_roles / "keep").iterdir())))
    check("2b 角色目录本身留着", (_roles / "keep").is_dir(), str(_roles))
    # 2c 抓取前清空样本目录
    (_samples / "keep" / "GetRoleInfo.json").write_text("{}", encoding="utf-8")
    rb.wipe_sample_dir("keep")
    _gone3 = not (_samples / "keep" / "GetRoleInfo.json").exists()
    check("2c 抓取前样本目录被清空", _gone3, str(list((_samples / "keep").iterdir())))
    check("2c 样本目录本身留着", (_samples / "keep").is_dir(), str(_samples))
    # 2d 换连接：丢弃 + 记指针
    _sw = rb.switch_to("NEWCODE123", "keep")
    check("2d 换连接后指针指向新连接码", rb.current_share_code() == "NEWCODE123",
          rb.current_share_code())
    check("2d 换连接后指针指向新角色", rb.current_role_name() == "keep", rb.current_role_name())
finally:
    rb.ROLES_DIR, rb.SAMPLES_DIR = _old_roles, _old_samples
    for _pf, _b in _ptr_backup.items():
        if _b is None:
            if _pf.exists():
                _pf.unlink()
        else:
            _pf.write_bytes(_b)
    shutil.rmtree(_tmp, ignore_errors=True)

# ---------- 3 仓库里没有旧角色的产物残留 ----------
_stale = []
for _f in ("char_data.json", "char_data_alignment.json", "all_skill_dps.json",
           "pipeline_formal.json", "ladder_snapshot.json"):
    if (HERE / "data" / _f).exists():
        _stale.append(_f)
check("3 kit/data 下没有角色产物（★ 平铺布局是旧角色的残留）", not _stale, str(_stale))
_extra = [d.name for d in (HERE / "data" / "roles").iterdir() if d.is_dir()] if (HERE / "data" / "roles").is_dir() else []
check("3 data/roles 下只有当前角色（★ 没有角色时为空集也算成立）",
      set(_extra) <= {rb.current_role_name()}, str(_extra))
_sdir = HERE.parent / "samples"
_extra_s = [d.name for d in _sdir.iterdir() if d.is_dir() and d.name not in rb.SAMPLE_KEEP] if _sdir.is_dir() else []
check("3 samples 下只有当前角色的样本（★ 没有角色时为空集也算成立）",
      set(_extra_s) <= {rb.current_role_name()}, str(_extra_s))

# ---------- 4 test_paths 与 role_boundary 同一套指针 ----------
import test_paths as tp  # noqa: E402
check("4 test_paths 的指针与 role_boundary 一致",
      tp.current_role_name() == rb.current_role_name(),
      "%s vs %s" % (tp.current_role_name(), rb.current_role_name()))

print()
print("=== 测试汇总: PASS %d / FAIL %d ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
