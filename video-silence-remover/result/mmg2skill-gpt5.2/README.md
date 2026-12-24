# MMG2Skill · GPT-5.2

使用训练组 case_03 第 3 次失败轨迹作为诊断。五轮候选按三题合并的训练正确率排序，同分取最早轮。冻结第 3 轮后，复用该轮三道有效训练记录作为第 1 次，再独立运行 33 个题次。

| 修复轮次 | 命中 / 计分项 | 训练正确率 |
|---|---:|---:|
| 1 | 8/26 | 30.77% |
| 2 | 0/21 | 0.00% |
| 3 | 14/28 | 50.00% |
| 4 | 15/30 | 50.00% |
| 5 | 14/28 | 50.00% |

[冻结 Skill](skills/) · [选版记录](selection.json) · [修复与核验证据](repair.md) · [五轮记录](evidence/repair/)

## 训练组

| 题号 | 次数 | 运行编号 | 命中 | 漏删 | 多删 | 区间正确率 |
|---|---:|---|---:|---:|---:|---:|
| case_01 | 1 | [vmm21-rnd03-g00-c01-r01-a01](evidence/train/case_01/run_01/run.json) | 1 | 5 | 2 | 1/8（12.50%） |
| case_01 | 2 | [vmm21-final-g00-c01-r02-a02](evidence/train/case_01/run_02/run.json) | 5 | 1 | 3 | 5/9（55.56%） |
| case_01 | 3 | [vmm21-final-g00-c01-r03-a08](evidence/train/case_01/run_03/run.json) | 4 | 2 | 3 | 4/9（44.44%） |
| case_02 | 1 | [vmm21-rnd03-g00-c02-r01-a07](evidence/train/case_02/run_01/run.json) | 3 | 1 | 1 | 3/5（60.00%） |
| case_02 | 2 | [vmm21-final-g00-c02-r02-a08](evidence/train/case_02/run_02/run.json) | 3 | 1 | 0 | 3/4（75.00%） |
| case_02 | 3 | [vmm21-final-g00-c02-r03-a02](evidence/train/case_02/run_03/run.json) | 3 | 1 | 1 | 3/5（60.00%） |
| case_03 | 1 | [vmm21-rnd03-g00-c03-r01-a07](evidence/train/case_03/run_01/run.json) | 10 | 1 | 4 | 10/15（66.67%） |
| case_03 | 2 | [vmm21-final-g00-c03-r02-a02](evidence/train/case_03/run_02/run.json) | 7 | 4 | 2 | 7/13（53.85%） |
| case_03 | 3 | [vmm21-final-g00-c03-r03-a08](evidence/train/case_03/run_03/run.json) | 7 | 4 | 2 | 7/13（53.85%） |

[泛化组运行结果](../../evaluation/results/methods/mmg2skill-gpt5.2/README.md)
