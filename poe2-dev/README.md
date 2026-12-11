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

# 跑全量回归（测试文件与测试入口同在 kit 目录）
cd ..\poe2-kit
python run_all_tests.py
# 需要先有产物：pob2_output.json / all_skill_dps.json / build_structure.json 等
```

## 内容

| 类别 | 内容 |
|---|---|
| 扫描工具 | pareto_scan.py（Pareto 前沿 + 贡献归因） |
| 测试 | 10 个 test_*.py **在 poe2-kit/**（与 run_all_tests.py 同目录，测试按自身目录解析 data/ 路径） |
| 调试探针 | scan_probe.lua / scan_cand_probe.lua / scan_lib_probe.lua / dump_classes.lua |
| 开发文档 | EXTENSIONS.md / FORMULA.md / DEVIATIONS.md / JEWELS-15.md / MARKET-CN.md / ALIGNMENT-REPORT.md / VERSION-UPGRADE.md / EXTERNAL-QUERY-SOURCES.md |
| 最小样本 | samples-mini/（3 个角色，826 KB）：转换器 + G2/G3/G4 闸门的离线输入；**公开仓库不提交**（含账号标识），见根 README |

完整样本集（5 个角色 / 1.14 MB）与 PoB2 源码（约 417 MB）**不进任何包**。

