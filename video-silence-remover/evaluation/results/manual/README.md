# Manual R8 三次评测

训练 100.00 ± 0.00%，三个泛化组等权均值 65.02%。保留首轮 12 个有效题次，补跑 24 个题次，四组各 9/9，共 36/36。修复参考过历史泛化失分，结果用于已测样本上的改进验证。

[逐次索引](runs.csv) · [汇总](summary.json) · [证据核验](audit.csv) · [训练记录](../../../result/manual/README.md)

36 个题次发出 318 次明确指定 xhigh 的 Tatu GPT-5.2 请求，316 次成功响应回显 xhigh。全部交齐视频和报告，均预载 7 份 Skill 正文，原生 Skill 调用为 0。

| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 | 均值 ± 标准差（%） | 有效题次 |
|---|---:|---:|---:|---:|---:|
| train | 21/21 | 21/21 | 21/21 | 100.00 ± 0.00 | 9/9 |
| group_01 | 17/29 | 17/29 | 17/29 | 58.62 ± 0.00 | 9/9 |
| group_02 | 42/56 | 42/56 | 42/56 | 75.00 ± 0.00 | 9/9 |
| group_03 | 43/70 | 43/70 | 43/70 | 61.43 ± 0.00 | 9/9 |

## group_01 · MIT 约 10 分钟

| 题号 | 次数 | 运行编号 | 命中 / 计分项 | 正确率 |
|---|---:|---|---:|---:|
| case_01 | 1 | [vh28-generalize-g01-c01-r01-a01](group_01/case_01/run_01/run.json) | 8/14 | 57.14% |
| case_01 | 2 | [vh28-full-g01-c01-r02-a04](group_01/case_01/run_02/run.json) | 8/14 | 57.14% |
| case_01 | 3 | [vh28-full-g01-c01-r03-a04](group_01/case_01/run_03/run.json) | 8/14 | 57.14% |
| case_02 | 1 | [vh28-generalize-g01-c02-r01-a01](group_01/case_02/run_01/run.json) | 2/4 | 50.00% |
| case_02 | 2 | [vh28-full-g01-c02-r02-a04](group_01/case_02/run_02/run.json) | 2/4 | 50.00% |
| case_02 | 3 | [vh28-full-g01-c02-r03-a04](group_01/case_02/run_03/run.json) | 2/4 | 50.00% |
| case_03 | 1 | [vh28-generalize-g01-c03-r01-a01](group_01/case_03/run_01/run.json) | 7/11 | 63.64% |
| case_03 | 2 | [vh28-full-g01-c03-r02-a04](group_01/case_03/run_02/run.json) | 7/11 | 63.64% |
| case_03 | 3 | [vh28-full-g01-c03-r03-a04](group_01/case_03/run_03/run.json) | 7/11 | 63.64% |

## group_02 · 东京大学约 20 分钟

| 题号 | 次数 | 运行编号 | 命中 / 计分项 | 正确率 |
|---|---:|---|---:|---:|
| case_01 | 1 | [vh28-generalize-g02-c01-r01-a01](group_02/case_01/run_01/run.json) | 11/19 | 57.89% |
| case_01 | 2 | [vh28-full-g02-c01-r02-a04](group_02/case_01/run_02/run.json) | 11/19 | 57.89% |
| case_01 | 3 | [vh28-full-g02-c01-r03-a05](group_02/case_01/run_03/run.json) | 11/19 | 57.89% |
| case_02 | 1 | [vh28-generalize-g02-c02-r01-a01](group_02/case_02/run_01/run.json) | 15/19 | 78.95% |
| case_02 | 2 | [vh28-full-g02-c02-r02-a06](group_02/case_02/run_02/run.json) | 15/19 | 78.95% |
| case_02 | 3 | [vh28-full-g02-c02-r03-a04](group_02/case_02/run_03/run.json) | 15/19 | 78.95% |
| case_03 | 1 | [vh28-generalize-g02-c03-r01-a01](group_02/case_03/run_01/run.json) | 16/18 | 88.89% |
| case_03 | 2 | [vh28-full-g02-c03-r02-a04](group_02/case_03/run_02/run.json) | 16/18 | 88.89% |
| case_03 | 3 | [vh28-full-g02-c03-r03-a04](group_02/case_03/run_03/run.json) | 16/18 | 88.89% |

## group_03 · MIT 约 20 分钟

| 题号 | 次数 | 运行编号 | 命中 / 计分项 | 正确率 |
|---|---:|---|---:|---:|
| case_01 | 1 | [vh28-generalize-g03-c01-r01-a01](group_03/case_01/run_01/run.json) | 8/16 | 50.00% |
| case_01 | 2 | [vh28-full-g03-c01-r02-a04](group_03/case_01/run_02/run.json) | 8/16 | 50.00% |
| case_01 | 3 | [vh28-full-g03-c01-r03-a04](group_03/case_01/run_03/run.json) | 8/16 | 50.00% |
| case_02 | 1 | [vh28-generalize-g03-c02-r01-a01](group_03/case_02/run_01/run.json) | 19/34 | 55.88% |
| case_02 | 2 | [vh28-full-g03-c02-r02-a04](group_03/case_02/run_02/run.json) | 19/34 | 55.88% |
| case_02 | 3 | [vh28-full-g03-c02-r03-a04](group_03/case_02/run_03/run.json) | 19/34 | 55.88% |
| case_03 | 1 | [vh28-generalize-g03-c03-r01-a01](group_03/case_03/run_01/run.json) | 16/20 | 80.00% |
| case_03 | 2 | [vh28-full-g03-c03-r02-a04](group_03/case_03/run_02/run.json) | 16/20 | 80.00% |
| case_03 | 3 | [vh28-full-g03-c03-r03-a04](group_03/case_03/run_03/run.json) | 16/20 | 80.00% |
