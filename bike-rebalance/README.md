# 单车调度评测

基于 SkillsBench 的 `bike-rebalance`。Agent 为两辆调度车规划路线，决定在 15 个站点各取还多少辆车，使总里程和未满足需求的罚金之和最小。任务包包含一题修复训练、四组泛化测试，以及 GPT-5.2 在原题上的失败诊断材料。

| 目录 | 内容 |
|---|---|
| [task.md](task.md) 和 [environment](environment/) | SkillsBench 原题、原输入、作答环境和四份原 Skill |
| [diagnosis](diagnosis/README.md) | 31 题归档中的原 Skill 失败轨迹、原题输入与允许反馈 |
| [evaluation](evaluation/README.md) | 四组测试、逐题导出和整组评分入口 |
| [verifier](verifier/) | SkillsBench 训练题的原评分器 |
| [result](result/README.md) | 训练题历史运行索引 |
| [evaluation/results](evaluation/results/README.md) | 四组 GT 和评分器的核验记录 |
| [source](source/README.md) | 纽约与芝加哥的行程出处、芝加哥站点表和需求构造方法 |

## 训练与泛化测试

| 数据集 | 地区站网 | 时段（当地时间） | 每辆罚值 | 独立实例数 | GT 项数 |
|---|---|---|---:|---:|---:|
| `train` | 纽约原题站网 | 原题给定需求 | 0.50 | 1 | 原题 verifier |
| `group_00` | 纽约 Citi Bike | 08:00–10:00 | 0.50 | 10 | 160 |
| `group_01` | 纽约 Citi Bike | 13:00–15:00 | 0.50 | 10 | 160 |
| `group_02` | 芝加哥 Divvy | 08:00–10:00 | 0.50 | 10 | 160 |
| `group_03` | 芝加哥 Divvy | 13:00–15:00 | 0.50 | 10 | 160 |

00 与 01、02 与 03 对比时段。00 与 02、01 与 03 对比地区站网，站点布局和当地需求随城市一起变化。四组按同一批 10 个日期配对，每题有 15 个站点和两辆调度车，每辆车最多装 25 辆。每站设 20 个可用车桩，初始有 10 辆车。每偏离需求 1 辆，四组都增加 0.50 英里等价成本。[日期与分组](evaluation/manifest.json)

## 同学接入

用 `train` 和诊断材料修复、选版。冻结完整 Skill 后按组和实例号逐题导出。使用 BenchmarkExecutor 的任务 ID `bike-rebalance`，导出任务的父目录作为 `tasks_root`，每个实例独立运行并记录 rollout ID。每次提交一份 `/root/report.json`，沿用统一执行器每题最多 60 次主 Agent 迭代的预算。

```bash
python bike-rebalance/evaluation/prepare_task.py --split group_02 --case case_01 --output /tmp/bike-g02-c01/tasks/bike-rebalance
```

## 评分

训练题按原题 verifier 评分。泛化题重放两辆车的路线和实际取还量，每个站的净调拨量和汇总一致且命中 GT 得 1 分，总成本达到最优值且汇总一致再得 1 分。**整组正确率 = 10 题得分之和 ÷ 160**。缺交一题计 0/16。距离和成本使用 `1e-5` 绝对容差。[泛化评分入口](evaluation/score.py)
