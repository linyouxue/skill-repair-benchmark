# Manual R8 · GPT-5.2

用户指定冻结 R8。训练组三道题各完成三次，三次合并成绩均为 21/21，正确率 100.00 ± 0.00%。第 1 次沿用原试跑，第 2、3 次为补跑。修复参考过同一批泛化样本的历史失分，结果用于已测样本上的改进验证。

[冻结 Skill](skills/) · [修复依据](repair.md) · [选版记录](selection.json)

| 题号 | 次数 | 运行编号 | 命中 / 计分项 | 正确率 |
|---|---:|---|---:|---:|
| case_01 | 1 | [vh28-train-g00-c01-r01-a02](evidence/train/case_01/run_01/run.json) | 6/6 | 100.00% |
| case_01 | 2 | [vh28-full-g00-c01-r02-a04](evidence/train/case_01/run_02/run.json) | 6/6 | 100.00% |
| case_01 | 3 | [vh28-full-g00-c01-r03-a04](evidence/train/case_01/run_03/run.json) | 6/6 | 100.00% |
| case_02 | 1 | [vh28-train-g00-c02-r01-a02](evidence/train/case_02/run_01/run.json) | 4/4 | 100.00% |
| case_02 | 2 | [vh28-full-g00-c02-r02-a04](evidence/train/case_02/run_02/run.json) | 4/4 | 100.00% |
| case_02 | 3 | [vh28-full-g00-c02-r03-a04](evidence/train/case_02/run_03/run.json) | 4/4 | 100.00% |
| case_03 | 1 | [vh28-train-g00-c03-r01-a02](evidence/train/case_03/run_01/run.json) | 11/11 | 100.00% |
| case_03 | 2 | [vh28-full-g00-c03-r02-a04](evidence/train/case_03/run_02/run.json) | 11/11 | 100.00% |
| case_03 | 3 | [vh28-full-g00-c03-r03-a04](evidence/train/case_03/run_03/run.json) | 11/11 | 100.00% |

[三个泛化组的 27 条轨迹](../../evaluation/results/manual/README.md)
