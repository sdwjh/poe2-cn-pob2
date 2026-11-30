# poe2-dev — 开发/回归工具

**本包单独跑不起来。** 目录里的脚本依赖另外两个包：

- `poe2-kit/` — 被 import 的代码（pob2_bridge / agent_api / marginal_scan 等）
- `poe2-artifacts/` — 被读取的产物（build_structure.json / data/scan/ 等）

## 怎么用

```powershell
# 目录布局（三个包同级）
#   <根>/poe2-kit/               <- 代码
#   <根>/poe2-dev/               <- 本包
#   <根>/poe2-artifacts/         <- 产物
#   <根>/poe2-engine/PoE2Game/    <- PoB2 源码（自备）

# 跑全量回归（在 kit 目录下执行，测试脚本在 dev 包）
cd ..\poe2-kit
copy ..\poe2-dev\test_*.py .
python run_all_tests.py
```

## 内容

| 类别 | 内容 |
|---|---|
| 扫描工具 | pareto_scan.py（Pareto 前沿 + 贡献归因） |
| 测试 | 9 个 test_*.py（桥接/扫描/结构层/归因/Agent 工具/Agent 问答/目标驱动） |
| 调试探针 | scan_probe.lua / scan_cand_probe.lua / scan_lib_probe.lua / dump_classes.lua |
| 开发文档 | EXTENSIONS.md / FORMULA.md / DEVIATIONS.md / JEWELS-15.md / MARKET-CN.md / ALIGNMENT-REPORT.md |
| 最小样本 | samples-mini/（3 个角色，826 KB）：转换器 + G2/G3/G4 闸门的离线输入 |

完整样本集（5 个角色 / 1.14 MB）与 PoB2 源码（约 417 MB）**不进任何包**。

