## 生存向实测：每个部位补一条生存词缀

缺口表只能挑出「缺某族」的部位，能测的部位很少。
这个模块反过来做：对每个装备部位补一条生存词缀，直接测生存评分的增量。

| 项 | 值 |
|---|---|
| 基线生存评分 | 16014.3 |
| 基线 DPS | 23315.821310715 |
| 样本 | 48 条 |
| 生存增量为正 | 32 条 |
| 增量为 0 | 16 条 |
| 报错 | 0 条 |
| 耗时 | 1063.5 秒 |

复现命令：

~~~bash
python poe2-kit/measure_survival.py --data-dir poe2-kit/data/roles/poe2-cn-wegame-1.0
~~~

### 为正的样例

| 部位 | 词缀族 | 补的词缀 | Δ生存 | ΔDPS |
|---|---|---|---|---|
| Ring | life | +(10-19) to maximum Life | 15.0 | 0.0 |
| Ring | res_fire | +(6-10)% to Fire Resistance | 800.0 | 0.0 |
| Ring | res_cold | +(6-10)% to Cold Resistance | 800.0 | 0.0 |
| Ring | res_lightning | +(6-10)% to Lightning Resistance | 500.0 | 0.0 |
| Belt | life | +(10-19) to maximum Life | 15.0 | 0.0 |
| Belt | res_fire | +(6-10)% to Fire Resistance | 800.0 | 0.0 |
| Belt | res_cold | +(6-10)% to Cold Resistance | 800.0 | 0.0 |
| Belt | res_lightning | +(6-10)% to Lightning Resistance | 500.0 | 0.0 |
| Ring2 | life | +(10-19) to maximum Life | 15.0 | 0.0 |
| Ring2 | res_fire | +(6-10)% to Fire Resistance | 800.0 | 0.0 |
| Ring2 | res_cold | +(6-10)% to Cold Resistance | 800.0 | 0.0 |
| Ring2 | res_lightning | +(6-10)% to Lightning Resistance | 500.0 | 0.0 |
| Amulet | life | +(10-19) to maximum Life | 15.0 | 0.0 |
| Amulet | res_fire | +(6-10)% to Fire Resistance | 800.0 | 0.0 |
| Amulet | res_cold | +(6-10)% to Cold Resistance | 800.0 | 0.0 |
| Amulet | res_lightning | +(6-10)% to Lightning Resistance | 500.0 | 0.0 |
| Helm | life | +(10-19) to maximum Life | 15.0 | 0.0 |
| Helm | res_fire | +(6-10)% to Fire Resistance | 800.0 | 0.0 |
| Helm | res_cold | +(6-10)% to Cold Resistance | 800.0 | 0.0 |
| Helm | res_lightning | +(6-10)% to Lightning Resistance | 500.0 | 0.0 |
| Gloves | life | +(10-19) to maximum Life | 15.0 | 0.0 |
| Gloves | res_fire | +(6-10)% to Fire Resistance | 800.0 | 0.0 |
| Gloves | res_cold | +(6-10)% to Cold Resistance | 800.0 | 0.0 |
| Gloves | res_lightning | +(6-10)% to Lightning Resistance | 500.0 | 0.0 |
| Weapon | life | +(10-19) to maximum Life | 15.0 | 0.0 |
| Weapon | res_fire | +(6-10)% to Fire Resistance | 800.0 | 0.0 |
| Weapon | res_cold | +(6-10)% to Cold Resistance | 800.0 | 0.0 |
| Weapon | res_lightning | +(6-10)% to Lightning Resistance | 500.0 | 0.0 |
| Boots | life | +(10-19) to maximum Life | 15.0 | 0.0 |
| Boots | res_fire | +(6-10)% to Fire Resistance | 800.0 | 0.0 |
| Boots | res_cold | +(6-10)% to Cold Resistance | 800.0 | 0.0 |
| Boots | res_lightning | +(6-10)% to Lightning Resistance | 500.0 | 0.0 |

### 为 0 的样例与原因

| 部位 | 词缀族 | Δ生存 |
|---|---|---|
| Offhand | life | 0.0 |
| Offhand | res_fire | 0.0 |
| Offhand | res_cold | 0.0 |
| Offhand | res_lightning | 0.0 |
| Flask | life | 0.0 |
| Flask | res_fire | 0.0 |
| Flask | res_cold | 0.0 |
| Flask | res_lightning | 0.0 |
| Weapon2 | life | 0.0 |
| Weapon2 | res_fire | 0.0 |
| Weapon2 | res_cold | 0.0 |
| Weapon2 | res_lightning | 0.0 |
| Flask | life | 0.0 |
| Flask | res_fire | 0.0 |
| Flask | res_cold | 0.0 |
| Flask | res_lightning | 0.0 |

- Offhand：那个盾 PoB2 没导入（name 与基底不一致），所以给副手加词缀不改变面板。
- Flask / Weapon2：这些部位在 PoB2 里没有独立面板（ flask 不进面板、
  Weapon2 是双手时的副手占位），所以增量为 0。

### 量级对比

生存增益的量级比 DPS 小两个数量级：

| 类型 | 增量 |
|---|---|
| 生命上限 | +15 |
| 火焰/冰霜抗性 | +800 |
| 闪电抗性 | +500 |
| DPS 词缀（暴击率等） | +200 ~ +4300 |

所以生存线的优先级判断不能只看增量绝对值，要看这条词缀在整体生存评分里的占比。

