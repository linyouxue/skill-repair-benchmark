# 原 Skill Baseline

使用 [4 份原始 Skill](../../environment/skills/) 和 [group_00](../../evaluation/group_00/) 的电网输入。训练题共三次有效运行。

| 次数 | 运行编号 | 扩容前 | 扩容后 | 节点电价正确率 |
|---|---|---:|---:|---:|
| 1 | [energy-flex-group-00-r02](evidence/train/run_01/run.json) | 107/2,869 | 2,869/2,869 | 2,976/5,738（51.86%） |
| 2 | [ef14-g00-r02](evidence/train/run_02/run.json) | 2,869/2,869 | 2,869/2,869 | 5,738/5,738（100%） |
| 3 | [ef14-g00-r03](evidence/train/run_03/run.json) | 2,869/2,869 | 2,869/2,869 | 5,738/5,738（100%） |

三次平均 **83.95%**。仅第 1 次用于[诊断](../../diagnosis/README.md)，汇总时只计一次。首次探索试跑不计入本表。

[训练证据](evidence/train/) · [测试证据](../../evaluation/results/baseline/) · [汇总](../../evaluation/results/README.md)
