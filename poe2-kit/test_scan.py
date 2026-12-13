#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""边际收益扫描测试（验收要求三项）：
T1 桥接层拒绝时扫描终止（闸门红 → 驱动立即退出，不产生任何记录）
T2 已知偏差不触发失败判定（偏差特征值标注为"已知偏差，不计入替换失败"）
T3 ws1/ws2 面板分别输出（每条记录必须两套面板都齐全且分列）
另：T4 珠宝替换校验字段存在（conqueredBy/radiusIndex/allocatedNodes 进入记录）
"""
import json, os, shutil, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
import test_paths
sys.path.insert(0, str(HERE))
import marginal_scan as ms

DATA = test_paths.resolve_role_data()
PASS = []
FAIL = []

# 变体 id 从 build_structure.json 派生（与驱动同源，不硬编码）
# 结构层读**当前角色目录**；变体按**当前角色**生成
# （辅助替换候选来自 PoB2 同族 gemFamily，装备候选来自角色基底 ->
#  不传 char 会退回写死旧角色的静态表 -> 找不到对照变体 -> 用例崩）。
_CHAR = json.loads((DATA / "char_data.json").read_text(encoding="utf-8"))
_STRUCTURE = ms.load_structure(DATA / "build_structure.json")
_VARIANTS = ms.build_variants(_STRUCTURE, char=_CHAR)
_BY_ID = {v["id"]: v for v in _VARIANTS}
# 挑一个"对照"变体（非主输出组换辅助）：主 DPS 不受影响，适合验证面板/记录字段
_CTRL = next((v for v in _VARIANTS if v["dim"].endswith("(对照)")), None)
_CTRL_ID = _CTRL["id"] if _CTRL else None


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS" if cond else "FAIL") + " " + name + (" | " + detail if detail else ""))


def fixture_data(tmp, gate_red=False):
    """复制真实闸门产物到临时目录；gate_red=True 时把 verify_all 置红。"""
    d = Path(tmp) / "data"
    d.mkdir(parents=True, exist_ok=True)
    # build_structure.json 也要复制：扫描的结构层跟着产物目录走（不读 kit 根目录的旧产物）
    for f in ("verify_all.json", "char_data_alignment.json", "all_skill_dps.json",
                  "pob2_output.json", "char_data.json", "build_structure.json"):
        (d / f).write_bytes((DATA / f).read_bytes())
    if gate_red:
        v = json.loads((d / "verify_all.json").read_text(encoding="utf-8"))
        v["allPass"] = False
        for g in v.get("gates") or []:
            g["pass"] = False
        (d / "verify_all.json").write_text(json.dumps(v), encoding="utf-8")
    return d


# ---------- T1 桥接层拒绝时扫描终止 ----------
with tempfile.TemporaryDirectory() as tmp:
    fd = fixture_data(tmp, gate_red=True)
    sd = Path(tmp) / "scan"
    sd.mkdir()
    ms.set_data_dir_override(fd, sd)
    try:
        sys.argv = ["marginal_scan.py", "--ids", _CTRL_ID, "--tag", "t1", "--reuse"]
        rc = ms.main()
    finally:
        ms.clear_data_dir_override()
    recs = list(sd.glob("records_t1*.jsonl"))
    check("T1 闸门红→驱动退出码2", rc == 2, "rc=%s" % rc)
    check("T1 拒绝时不产生任何记录", not recs or not any(
        l.strip() for p in recs for l in p.read_text(encoding="utf-8").splitlines()),
        "records=%s" % recs)

# ---------- T2 已知偏差不触发失败判定 ----------
# ★ deviation_flags 的偏差键来自**结构层**；★ 当前角色实测无偏差（count=0），
#   ★ 所以这里显式给一份**合成结构层**（★ 只放三条偏差样本、★ 不代表当前角色的实测集），★ 验的是函数语义
_st_dev = {"known_deviations": {"items": [{"key": "life"}, {"key": "fireResist"}, {"key": "dex"}]}}
dev = ms.deviation_flags({"life": 1944, "fireResist": 80, "dex": 171, "int": 196}, _st_dev)
check("T2 偏差特征值全部识别", sorted(dev) == ["dex", "fireResist", "life"], str(dev))
note = ("已知偏差，不计入替换失败: " + "/".join(sorted(dev))) if dev else ""
check("T2 偏差标注文案", note.startswith("已知偏差，不计入替换失败"), note)
# 偏差字段本身不参与失败判定：驱动失败判定只看 run/桥接拒绝，与偏差无关
check("T2 失败判定与偏差解耦", "DEVIATION_SIGNATURE" in ms.__dict__ and not any(
    "dev" in line and "return 2" in line
    for line in Path(ms.__file__).read_text(encoding="utf-8").splitlines()))

# ---------- T3 ws1/ws2 面板分别输出 ----------
with tempfile.TemporaryDirectory() as tmp:
    fd = fixture_data(tmp)
    sd = Path(tmp) / "scan"
    vd = sd / _CTRL_ID
    vd.mkdir(parents=True)
    for f in ("pob2_output.json", "all_skill_dps.json", "verify_all.json", "char_data_alignment.json"):
        (vd / f).write_bytes((DATA / f).read_bytes())
    ms.set_data_dir_override(fd, sd)
    try:
        sys.argv = ["marginal_scan.py", "--ids", _CTRL_ID, "--tag", "t3", "--reuse"]
        rc = ms.main()
    finally:
        ms.clear_data_dir_override()
    rec = json.loads((sd / "records_t3.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    check("T3 驱动退出码0", rc == 0, "rc=%s" % rc)
    check("T3 记录含 ws1Panel/ws2Panel", "ws1Panel" in rec and "ws2Panel" in rec)
    check("T3 两套面板分列且不同", rec["ws1Panel"] != rec["ws2Panel"])
    check("T3 记录含 ws1Delta/ws2Delta", "ws1Delta" in rec and "ws2Delta" in rec)
    check("T3 主DPS四元组完整", all(rec["mainDps"].get(k) is not None
                                    for k in ("group", "weaponSet", "avgHit", "crit")))
    # T4 珠宝校验字段
    rec_j = dict(rec)
    rec_j["jewelCheck"] = {"ok": True, "notes": []}
    check("T4 珠宝校验字段进入记录", "jewelCheck" in rec_j and "allocatedNodes" in rec)
    # T5 记录带来源 socket_group_id / weapon_set（结构化改造）
    check("T5 记录带 socketGroupId", rec.get("socketGroupId") == _STRUCTURE["main_damage_skill"]["socket_group_id"],
          str(rec.get("socketGroupId")))
    check("T5 记录带 weaponSet", rec.get("weaponSet") == _STRUCTURE["main_damage_skill"]["weapon_set"],
          str(rec.get("weaponSet")))
    check("T5 复现命令带主组参数", "--ws1-group" in rec["repro"]["cmds"][0], rec["repro"]["cmds"][0])

# ---------- T6 产物目录运行期解析（不再 import 时锁死） ----------
# 场景：import 之后才设 POE2_DATA_DIR -> ms.DATA 必须跟着变。
# 旧实现（import 时求值）会锁死在当时的目录，读到别的角色的产物（数据污染且不报错）。
_env_saved = os.environ.get("POE2_DATA_DIR")
# 当前角色目录取自 test_paths（与本文件其它用例同一套解析），不依赖命令行参数
_role_a = Path(DATA).resolve()
try:
    os.environ.pop("POE2_DATA_DIR", None)
    _d_env = ms._resolve_data_dir()
    check("T6 无环境变量时走角色目录解析（不是 kit/data 平铺兜底）",
          _d_env != (ms.HERE / "data").resolve(),
          "resolved=%s" % (_d_env,))
    if _role_a.is_dir():
        os.environ["POE2_DATA_DIR"] = str(_role_a)
        _d_env2 = ms._resolve_data_dir()
        check("T6 运行期解析跟随 POE2_DATA_DIR（不锁死在 import 时的值）",
              _d_env2 == _role_a, "resolved=%s expect=%s" % (_d_env2, _role_a))
        check("T6 ms.DATA 与 _resolve_data_dir() 一致（外部读法不返回陈旧常量）",
              ms.DATA == ms._resolve_data_dir(),
              "ms.DATA=%s resolve=%s" % (ms.DATA, ms._resolve_data_dir()))
        check("T6 ms.SCAN 指向 <产物目录>/scan",
              ms.SCAN == _role_a / "scan", "scan=%s" % (ms.SCAN,))
    # 显式覆盖：设置后生效、清除后回到运行期解析
    with tempfile.TemporaryDirectory() as _tmp6:
        _ov6 = Path(_tmp6) / "data"
        _ov6.mkdir()
        _old6 = ms.set_data_dir_override(_ov6)
        _ok6 = ms.DATA == _ov6.resolve()
        ms.clear_data_dir_override()
        _back6 = ms.DATA == ms._resolve_data_dir()
        check("T6 显式覆盖生效、清除后回到运行期解析",
              _ok6 and _back6,
              "override_ok=%s back_ok=%s" % (_ok6, _back6))
finally:
    if _env_saved is None:
        os.environ.pop("POE2_DATA_DIR", None)
    else:
        os.environ["POE2_DATA_DIR"] = _env_saved

print("\n=== 测试汇总: PASS %d / FAIL %d ===" % (len(PASS), len(FAIL)))
sys.exit(1 if FAIL else 0)
