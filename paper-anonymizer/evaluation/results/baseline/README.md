# 论文匿名化原 Skill Baseline

使用 SkillsBench 随题提供的 `academic-pdf-redaction` 和 `pdf` 两份 Skill。五组均由 Tatu GPT-5.2 运行，推理强度为 `xhigh`，父迭代预算为 60，每个执行步骤最多续问一次，请求未设置输出 token 上限。模型每次处理该组全部论文，评分器按应遮字段、正文保留区域和 PDF 元数据逐项计分。[官方 Skill](../../../environment/skills/) · [评分规则](../../../README.md#评分)

| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 | 组内均值 |
|---|---:|---:|---:|---:|
| `train` | [67/67](train-r01/run.json) | [66/67](train-r02/run.json) | [67/67](train-r03/run.json) | 99.50% |
| `group_01` | [133/134](group_01-r01/run.json) | [133/134](group_01-r02/run.json) | [132/134](group_01-r03/run.json) | 99.00% |
| `group_02` | [72/72](group_02-r01/run.json) | [72/72](group_02-r02/run.json) | [71/72](group_02-r03/run.json) | 99.54% |
| `group_03` | [140/144](group_03-r01/run.json) | [143/144](group_03-r02/run.json) | [144/144](group_03-r03/run.json) | 98.84% |
| `group_04` | [63/67](group_04-r01/run.json) | [67/67](group_04-r02/run.json) | [67/67](group_04-r03/run.json) | 98.01% |

四个泛化组等权平均为 **98.85%**。15 次入表运行均预加载两份 Skill，显式 Skill 工具调用数均为 0。

train 第 3 次和 group_02 第 2 次的首次运行均缺交全部 PDF。两次是在看到缺交结果后定向补跑的，分别由 0/67 提升至 67/67、由 0/72 提升至 72/72。两条首次运行的轨迹和评分另存于 [train-r03](initial-missing/train-r03/run.json) 和 [group_02-r02](initial-missing/group_02-r02/run.json)。

每个运行目录包含执行配置、ACP 与模型轨迹、逐项评分及实际提交的 PDF。模型原始请求与响应以 XZ 无损压缩存储。发生评分回放的运行另附 `replay-receipt.json`，其 `verifier/` 目录对应回放后的有效成绩。提交文件取自评分前的工作区归档。[各方法对照](../README.md) · [全部运行索引](../runs.json)
