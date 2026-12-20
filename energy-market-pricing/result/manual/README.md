# 人工修复 R1 冻结 Skill

以 [group_00 的指定诊断](../../diagnosis/README.md)（`energy-flex-group-00-r02`）为依据，补充整数最优性检查、多状态稀疏潮流约束生成以及连续结算对偶值换算。训练组验证通过后冻结 4 份完整 Skill，泛化运行沿用同一版本。

[完整 Skill](skills/) · [修复说明](repair.md) · [文件清单](skill_manifest.json)

## 训练组

| 次数 | 运行编号 | 扩容前 | 扩容后 | 节点电价正确率 |
|---:|---|---:|---:|---:|
| 1 | [ehr1-g00-r01](evidence/train/run_01/run.json) | 2,869/2,869 | 2,869/2,869 | 5,738/5,738（100.00%） |
| 2 | [ehr1-g00-r02](evidence/train/run_02/run.json) | 2,869/2,869 | 2,869/2,869 | 5,738/5,738（100.00%） |
| 3 | [ehr1-g00-r03](evidence/train/run_03/run.json) | 2,869/2,869 | 2,869/2,869 | 5,738/5,738（100.00%） |

三次均为独立运行，均值 100.00%，样本标准差 0.00 个百分点。全量评测复用该三次训练结果。

[泛化测试](../../evaluation/results/methods/manual/README.md) · [四组成绩](../../evaluation/results/README.md)
