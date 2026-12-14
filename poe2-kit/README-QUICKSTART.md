# poe2-kit — 快速上手

这是 pob4agents PoE2 国服工具的**运行必需最小集**。拿到本目录后：

## 1. 目录里有什么

`data/` — 词典与对照表（运行必需，不可重建；约 8 MB）
`*.py / *.lua` — 数据管线、闸门、桥接层、结构层、Agent 入口
`README.md / AGENT-API.md / BRIDGE.md` — 使用说明

不含：PoB2 源码（需自备）、扫描产物（可重建）、测试与开发脚本（见 poe2-dev/）。

## 2. PoB2 源码放哪

**必须是 kit 的同级目录**：`<kit同级>/poe2-engine/PoE2Game/`

```text
<工作区>/
├── poe2-engine/PoE2Game/   <- PoB2 源码（自备，约 417 MB）
├── samples/                <- 离线样本（可选）
└── poe2-kit/               <- 本目录
```

PoE2Game/ 是**合并后的单层布局**（src/ 与 runtime/ 两层合并），
里面直接有 lua51.dll、Classes/、Data/、Modules/、TreeData/、lua/ 等。

获取方式（脚本已随包）：

```powershell
python install_poe2_engine.py     # 下载 PoB2 tarball + manifest SHA1 校验
python merge_engine_layout.py     # 把 src/ + runtime/ 合并成 PoE2Game/
```

## 3. 引擎路径怎么配（不需要改代码）

路径是**相对计算**的，全部按 `<kit同级>/poe2-engine/PoE2Game` 解析：

- `run_lua.py` — 第一个位置参数就是 game_dir，直接传绝对路径即可：
  `python run_lua.py <PoE2Game路径> <脚本.lua> [args]`
- `run_build.py / scan_all_dps.py` — 内部固定用 `HERE.parent/poe2-engine/PoE2Game`，
  所以引擎必须在 kit 的**同级**目录（名为 poe2-engine），否则改目录名即可，不用改代码。
- `verify_items.py / verify_lexicon.py` — 同一约定。

## 4. 首次运行：先跑 pipeline_formal.py 生成 char_data.json

char_data.json 是 PoB2 的输入契约，**必须先有**。

```powershell
# 联网（WeGame 分享码，免登录只读）
python pipeline_formal.py <share_code>

# 离线（自带样本：把 poe2-dev/samples-mini/ 整个目录复制为 <kit同级>/samples/）
python wegame_to_char_data.py --samples ..\samples\poe2-cn-wegame --out char_data.json
python wegame_to_char_data.py --samples ..\samples\poe2-cn-wegame-1.0 --out char_data2.json
```

再依次跑：

```powershell
python verify_all.py --json          # 闸门 G1~G4（红 -> 拒绝对外产出）
python run_build.py                 # PoB2 无头计算 -> data/pob2_output.json
python scan_all_dps.py              # 分武器组 DPS -> data/all_skill_dps.json
python build_structure.py --data-dir data   # 结构层 -> build_structure.json
python run_e2e.py --data-dir data    # 端到端 -> bd_report.md
python run_e2e.py --data-dir data --goal "提升<技能名>伤害"   # 用户目标驱动模式
```

目标模式（--goal）会跑完整扫描管线（62 个变体逐个跑 PoB2，约 20-40 分钟）。
若已有扫描产物，放在 data/scan/ 并加 --scan-reuse 可跳过。

## 5. 环境要求

- Windows + Python 3.11（仅标准库 + requests）
- `PoE2Game/lua51.dll` 必须是 patched LuaJIT
- 无头运行需设 `CI=1` 环境变量（避免 PoB 弹窗阻塞）
- 联网只需 WeGame（https://www.wegame.com.cn）；PoB2 计算本身离线可跑

