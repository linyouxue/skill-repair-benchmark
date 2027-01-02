# 单车调度评测

[WML](result/wml-gpt5.2/skills/) [有效 40/40](evaluation/results/methods/wml-gpt5.2/runs.json)，泛化均值 89.37%。[SkillTTA](result/skilltta-gpt5.2/skills/) [有效 40/40](evaluation/results/methods/skilltta-gpt5.2/runs.json)，泛化均值 96.51%。

基于 SkillsBench 的 `bike-rebalance`。Agent 为两辆调度车规划路线，决定在各站点取还多少辆车，使总里程和未满足需求的罚金之和最小。纽约上午的 10 题（`group_00`）用于修复和选版。从这组选择一条官方 Skill 的实际轨迹做诊断。冻结 Skill 后，其余三组共 30 题用于泛化评测。

| 目录 | 内容 |
|---|---|
| [task.md](task.md) 和 [environment](environment/) | 纽约上午训练组第 7 题、可直接运行的输入和四份原 Skill |
| [diagnosis](diagnosis/README.md) | 训练组第 7 题的输入、实际提交、原始轨迹与逐项评分反馈 |
| [evaluation](evaluation/README.md) | 三个泛化测试组与逐题导出入口 |
| [verifier](verifier/) | 训练第 7 题的参考答案和所有实例共用的逐项评分器 |
| [result](result/README.md) | 训练组官方 Skill 基线与逐题成绩 |
| [evaluation/results](evaluation/results/README.md) | 三个测试组的官方 Skill 基线、逐题成绩与 GT 核验记录 |
| [source](source/README.md) | 纽约和芝加哥的站网与行程来源，以及纽约上午 10 道训练实例 |

## 训练与泛化测试

| 数据集 | 地区站网 | 时段（当地时间） | 每辆罚值 | 独立实例数 | GT 项数 |
|---|---|---|---:|---:|---:|
| `group_00`（`train`，修复训练） | 纽约 Citi Bike | 08:00–10:00 | 0.50 | 10 | 210 |
| `group_01` | 纽约 Citi Bike | 13:00–15:00 | 0.50 | 10 | 210 |
| `group_02` | 芝加哥 Divvy | 08:00–10:00 | 0.50 | 10 | 210 |
| `group_03` | 芝加哥 Divvy | 13:00–15:00 | 0.50 | 10 | 210 |

00 与 01、02 与 03 对比时段。00 与 02、01 与 03 对比地区站网，站点布局和当地需求随城市一起变化。训练组和三个泛化组各有 20 站，按相同的 10 个三日窗口配对，两辆车各载 25 辆，罚值固定为 0.50。在 15 个核心站外，每城加入 2 个近站和 3 个相隔较远的外围站。十题中 5 题集中取车、5 题集中补车，同一编号的四组方向一致。每题 16 站各请求 5 辆，共 80 辆；两车合计最多满足 50 辆。[日期与分组](evaluation/manifest.json)

## 同学接入

根目录可直接运行训练组第 7 题，它也是唯一提供诊断轨迹的题。纽约上午的 10 道训练题可用 `--split train --case case_XX` 逐题导出，用于修复和选版。冻结完整 Skill 后，再导出三个泛化组。每题独立提交一份 `/root/report.json`，沿用最多 60 次主 Agent 迭代的预算。任务 ID 为 `bike-rebalance`，导出任务的父目录作为 `tasks_root`。[训练实例](source/group_00/inputs/) · [训练与测试划分](evaluation/splits.json)

```bash
python bike-rebalance/evaluation/prepare_task.py --split group_02 --case case_01 --output /tmp/bike-g02-c01/tasks/bike-rebalance
```

## 评分

训练组和三个泛化组使用同一评分器。每道题重放两辆车的路线和实际取还量，每个站的净调拨量和汇总一致且命中 GT 得 1 分，总成本达到最优值且汇总一致再得 1 分。**整组正确率 = 10 题得分之和 ÷ 210**。三个泛化组合并时分母为 630，训练组单列。缺交一题计 0/21。距离和成本使用 `1e-5` 绝对容差。[逐项评分入口](verifier/score.py)
