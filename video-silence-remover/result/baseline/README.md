# 原 Skill Baseline

使用任务自带的 [7 份原始 Skill](../../environment/skills/) 和 [group_00](../../evaluation/group_00/) 的三段东京大学课堂录像。每题独立运行三次。case_01 第 2、3 次仅交付成片，缺少剪辑清单，按零分计入。

| 题号 | 次数 | 运行编号 | 命中 | 漏删 | 多删 | 区间正确率 |
|---|---:|---|---:|---:|---:|---:|
| case_01 | 1 | [video-c01-group-00-r01-infra01](evidence/train/case_01/run_01/run.json) | 5 | 1 | 5 | 5/11（45.45%） |
| case_01 | 2 | [vf-g00-c01-r02](evidence/train/case_01/run_02/run.json) | 0 | 6 | 0 | 0/6（0.00%） |
| case_01 | 3 | [vf-g00-c01-r03-retry3](evidence/train/case_01/run_03/run.json) | 0 | 6 | 0 | 0/6（0.00%） |
| case_02 | 1 | [vf-g00-c02-r01-retry1](evidence/train/case_02/run_01/run.json) | 3 | 1 | 2 | 3/6（50.00%） |
| case_02 | 2 | [vf-g00-c02-r02](evidence/train/case_02/run_02/run.json) | 3 | 1 | 1 | 3/5（60.00%） |
| case_02 | 3 | [vf-g00-c02-r03-retry2](evidence/train/case_02/run_03/run.json) | 2 | 2 | 1 | 2/5（40.00%） |
| case_03 | 1 | [vf-g00-c03-r01-retry3](evidence/train/case_03/run_01/run.json) | 9 | 2 | 9 | 9/20（45.00%） |
| case_03 | 2 | [vf-g00-c03-r02](evidence/train/case_03/run_02/run.json) | 8 | 3 | 9 | 8/20（40.00%） |
| case_03 | 3 | [vf-g00-c03-r03-retry1](evidence/train/case_03/run_03/run.json) | 8 | 3 | 10 | 8/21（38.10%） |

每轮先合并三道题的命中、漏删和多删数，得到 17/37、11/31、10/32。三轮平均 **37.56%**。仅用 case_03 第 3 次运行作为[诊断材料](../../diagnosis/README.md)，汇总时只计一次。

[训练运行证据](evidence/train/) · [测试证据](../../evaluation/results/baseline/) · [汇总](../../evaluation/results/README.md)
