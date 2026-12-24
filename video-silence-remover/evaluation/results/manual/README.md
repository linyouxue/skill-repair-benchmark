# Manual R8 泛化单次试跑

训练 100%，三个泛化组等权均值 65.02%。每题一次，已使用历史泛化失分开展修复，未进行三次全量评测。

[逐次索引](runs.csv) · [汇总](summary.json) · [证据核验](audit.csv)

12 个题次共 114 次实际 GPT-5.2 xhigh 请求，113 次成功响应回显 xhigh，全部交齐视频和报告。

## group_01 · MIT 约 10 分钟

| 题号 | 运行编号 | 命中 / 计分项 | 正确率 |
|---|---|---:|---:|
| case_01 | [vh28-generalize-g01-c01-r01-a01](group_01/case_01/run_01/run.json) | 8/14 | 57.14% |
| case_02 | [vh28-generalize-g01-c02-r01-a01](group_01/case_02/run_01/run.json) | 2/4 | 50.00% |
| case_03 | [vh28-generalize-g01-c03-r01-a01](group_01/case_03/run_01/run.json) | 7/11 | 63.64% |

## group_02 · 东京大学约 20 分钟

| 题号 | 运行编号 | 命中 / 计分项 | 正确率 |
|---|---|---:|---:|
| case_01 | [vh28-generalize-g02-c01-r01-a01](group_02/case_01/run_01/run.json) | 11/19 | 57.89% |
| case_02 | [vh28-generalize-g02-c02-r01-a01](group_02/case_02/run_01/run.json) | 15/19 | 78.95% |
| case_03 | [vh28-generalize-g02-c03-r01-a01](group_02/case_03/run_01/run.json) | 16/18 | 88.89% |

## group_03 · MIT 约 20 分钟

| 题号 | 运行编号 | 命中 / 计分项 | 正确率 |
|---|---|---:|---:|
| case_01 | [vh28-generalize-g03-c01-r01-a01](group_03/case_01/run_01/run.json) | 8/16 | 50.00% |
| case_02 | [vh28-generalize-g03-c02-r01-a01](group_03/case_02/run_01/run.json) | 19/34 | 55.88% |
| case_03 | [vh28-generalize-g03-c03-r01-a01](group_03/case_03/run_01/run.json) | 16/20 | 80.00% |
