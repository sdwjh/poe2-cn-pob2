# 辅助石枚举样例

辅助石选择的判据链：标签筛池 -> 加权排序 -> 条件打开 -> 少量实测确认。

复现命令：

~~~bash
python poe2-kit/support_enum.py --data-dir poe2-kit/data/roles/poe2-cn-wegame-1.0 \
    --skill Eviscerate --top-k 5 --out sup_enum.json
~~~

## 一、总览

| 项 | 值 |
|---|---|
| 目标技能 | Eviscerate |
| 兼容辅助石池 | 107 颗 |
| 同族最高等级预筛 | 开 |
| 分数阈值 | 最高分 × 0.50 |
| 实测 top K | 5 |
| 总耗时 | 5.8 秒 |

## 二、候选是怎么被筛出来的

四层筛选，每层都来自 PoB2 自己的数据：

1. requireSkillTypes 至少命中一个，excludeSkillTypes 一个都不命中（PoB2 插辅助石的门槛）
2. 属性需求满足（reqStr / reqDex / reqInt）—— 不足则 PoB2 整颗跳过
3. 标签相关：辅助石的 tags 与该组自己技能的 types 有交集
4. 影响输出：statMap 里有输出类 mod，或 constantStats 的 stat 名含输出关键词

然后按当前技能组的伤害构成给 statMap 的乘区加权：

排序分 = Σ(乘区基础权重 × 元素权重 × ModFlag 适用性)

| 数据 | 来源 |
|---|---|
| 乘区归类 | statMap 的 mod 声明（类型 + MORE/INC/ADD + ModFlag） |
| 元素权重 | 该组 activeSkill.skillTypes 的元素类型 + 当前装备的物理转元素词缀（比例取自词缀原文） |
| ModFlag 适用性 | mod 的第 4 参数（Melee / Attack / Hit / Spell）是否在该组 skillTypes 里 |

分数阈值把候选压到 10-15 颗，再跑实测 top K。

## 三、逐槽结果

| 组 | PoB2 组 | 技能 | 候选 | 加权后 | 实测 | 推荐 | ΔDPS | 单颗耗时 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 2 | Summon Squire | 28 | 10 | 5 | Avowed Inexorable Critical | 无基准 | 0.055 秒 |
| 2 | 3 | Infernal Step | 57 | 10 | 5 | Execute III | 2271.5 | 0.036 秒 |
| 4 | 4 | Echoing Strikes | 40 | 10 | 5 | Avowed Inexorable Critical | 无基准 | 0.038 秒 |
| 5 | 5 | Shield Charge | 51 | 10 | 5 | Clash | 无基准 | 0.038 秒 |
| 7 | 7 | Engage | 57 | 10 | 5 | Execute III | 1092.1 | 0.035 秒 |
| 8 | 8 | Eviscerate | 72 | 10 | 5 | Execute III | 2370.0 | 0.035 秒 |
| 10 | 10 | Time of Need | 28 | 10 | 5 | Avowed Inexorable Critical | 无基准 | 0.032 秒 |
| 11 | 11 | Mana Remnants | 28 | 10 | 5 | Avowed Inexorable Critical | 无基准 | 0.030 秒 |
| 12 | 12 | Sandblast | 67 | 10 | 5 | Execute III | 1513.5 | 0.034 秒 |
| 13 | 13 | Herald of Ash | 77 | 10 | 5 | Execute III | 无基准 | 0.030 秒 |

## 四、组 8 的乘区归类与实测明细

伤害构成：

~~~json
{
 "skillTypes": [
  "Area",
  "Attack",
  "ConsumesCharges",
  "HasUsageCondition",
  "Hit",
  "KillingBlowsSliceEnemies",
  "Melee",
  "MeleeSingleTarget",
  "Physical",
  "RequiresCharges",
  "SkillConsumesFrenzyChargesOnUse"
 ],
 "elements": {
  "physical": 0.9,
  "fire": 0.1
 },
 "hitWeight": 1.0,
 "dotWeight": 0.0,
 "melee": true,
 "projectile": false,
 "spell": false,
 "attack": true,
 "conversion": {
  "to": "fire",
  "pct": 0.1,
  "text": "Gain 10% of Physical Damage as Extra Fire Damage"
 },
 "source": "元素来自该组 activeSkill.skillTypes；转换来自当前装备的物理转元素词缀；直接/持续来自 skillTypes 的 Hit/Dot"
}
~~~

| 候选 | 乘区归类 | 加权分 | 条件处理 | 重算后 DPS | ΔDPS | 耗时 |
|---|---|---|---|---|---|---|
| Execute III | {"more_damage": 2.0} | 2.0 | 已打开条件：conditionLowLife | 25685.808047415 | 2370.0 | 0.039 秒 |
| Avowed Inexorable Critical | {"crit": 1.6} | 1.6 | 无法打开（Multiplier:SecondsSinceInevitableCrit、Multiplier:SecondsSinceInevitableCrit）：这些是状态类条件，需要特定战斗场景才成立 | 20512.244220801 | -2803.6 | 0.034 秒 |
| Clash | {"more_damage": 2.0} | 2.0 | 已打开条件：clashCondition、clashCondition | 19758.804726358 | -3557.0 | 0.038 秒 |
| Heavy Swing | {"more_damage": 0.9, "speed": 0.6} | 1.5 | - | 17807.317839804 | -5508.5 | 0.029 秒 |
| Deep Cuts II | {"more_damage": 1.0, "ailment": 0.45} | 1.45 | - | 13831.8014053 | -9484.0 | 0.034 秒 |

## 五、条件型辅助石

条件型不是降权，而是打开对应配置项再算。
条件名到 PoB2 配置项的映射从 Modules/ConfigOptions.lua 解析出来（123 条），不用手工维护。

| 条件 | 配置项 | 效果 |
|---|---|---|
| Condition:Moved2m（Momentum 移动后增伤） | momentumDamage | 可开 |
| Condition:EnemyHigherLifePercent（Clash 对高血量目标） | clashCondition | 可开 |
| Condition:LowLife（Execute 低血量） | conditionLowLife | 可开 |
| ActorCondition:Bleeding（Bloodlust 对流血敌人） | 无 | 状态类条件，需特定战斗场景 |
| Multiplier:SecondsSinceInevitableCrit | 无 | 状态类条件 |

状态类条件在静态计算里无法成立，输出里标「无法打开」并说明原因，
而不是把它算成 0 再降权。

## 六、耗时对比

同一颗辅助石，两条路径：

| 路径 | 单颗耗时 | 组 8 全测 77 颗 |
|---|---|---|
| 增量（daemon + setsupport + 只扫该组） | 0.032 秒 | 2.4 秒 |
| 全量（改 char_data -> run_build -> scan_all_dps） | 17.1 秒 | 21.9 分钟 |

**538 倍**，两边数值完全一致（同一颗辅助石的 DPS 相同）。

增量路径走的是 pob2_server.lua 的 setsupport 快路径
（源码注释写明「比 BuildOutput 快 89 倍」）加只扫指定组的 scanGroups，
所以单颗成本是「一个乘数」而不是全量 DPS。

## 七、读法与边界

- 没有 DPS 基准的组（召唤 / 光环 / 辅助类技能）不参与 ΔDPS 排序，标「无基准」。
- PoB2 组号与 char_data 的 skills 下标不同（PoB2 会跳过它不认识的技能，
  本角色 skills[3] Raise Shield 被跳过），所以映射按「主技能名 + 辅助序列」的签名匹配。
- 类别（力量 / 敏捷 / 智力）在引擎里是乘区计数，不是互斥；
  「同类别只保留一颗候选」是枚举侧的收敛口径。

