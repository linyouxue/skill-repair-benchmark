# 原 Skill Baseline

使用任务自带的 [7 份原始 Skill](../../environment/skills/) 和东京大学训练视频。三次运行均正常交付成片与清单。

| 次数 | 运行编号 | 命中 | 漏删 | 多删 | 区间正确率 |
|---:|---|---:|---:|---:|---:|
| 1 | [vf-g00-c03-r01-retry3](evidence/train/run_01/run.json) | 9 | 2 | 9 | 9/20（45.00%） |
| 2 | [vf-g00-c03-r02](evidence/train/run_02/run.json) | 8 | 3 | 9 | 8/20（40.00%） |
| 3 | [vf-g00-c03-r03-retry1](evidence/train/run_03/run.json) | 8 | 3 | 10 | 8/21（38.10%） |

三次平均 **41.03%**。第 3 次按指定选为[诊断材料](../../diagnosis/README.md)。它是 3 次训练记录中的一条，汇总时只计一次。

[训练运行证据](evidence/train/) · [测试证据](../../evaluation/results/baseline/) · [汇总](../../evaluation/results/README.md)
