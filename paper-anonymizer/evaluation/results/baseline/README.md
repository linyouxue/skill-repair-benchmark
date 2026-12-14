# 论文匿名化原 Skill Baseline

使用 SkillsBench 随题提供的 `academic-pdf-redaction` 和 `pdf` 两份 Skill。五组均由 Tatu GPT-5.2 运行，推理强度为 `xhigh`，父迭代预算为 60，每个执行步骤最多续问一次，同时提供 terminal 与 finish 时使用 `tool_choice=required`，请求未设置输出 token 上限。模型每次处理该组全部论文，评分器按应遮字段、正文保留区域和 PDF 元数据逐项计分。[官方 Skill](../../../environment/skills/) · [评分规则](../../../README.md#评分)

| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 | 组内均值 |
|---|---:|---:|---:|---:|
| `train` | [232/247](train-r01/run.json) | [191/247](train-r02/run.json) | [217/247](train-r03/run.json) | 86.37% |
| `group_01` | [387/495](group_01-r01/run.json) | [379/495](group_01-r02/run.json) | [293/495](group_01-r03/run.json) | 71.31% |
| `group_02` | [259/289](group_02-r01/run.json) | [273/289](group_02-r02/run.json) | [203/289](group_02-r03/run.json) | 84.78% |
| `group_03` | [504/582](group_03-r01/run.json) | [502/582](group_03-r02/run.json) | [212/582](group_03-r03/run.json) | 69.76% |
| `group_04` | [163/247](group_04-r01/run.json) | [228/247](group_04-r02/run.json) | [199/247](group_04-r03/run.json) | 79.62% |

四个泛化组等权平均为 **76.37%**。15 次入表运行均预加载两份 Skill，显式 Skill 工具调用数均为 0。所有运行均计分，无缺交替换。train 第 3 次同时用作[诊断材料](../../../diagnosis/README.md)。

group_03 第 1 次评分超时，使用评分前归档中的六份匿名稿重放同一评分器，得 504/582，未重新调用模型。原执行记录保留超时状态，最终成绩见 [回放记录](group_03-r01/replay-receipt.json)。

每个运行目录包含执行配置、ACP 与模型轨迹、逐项评分及实际提交的 PDF。模型原始请求与响应以 XZ 无损压缩存储。发生评分回放的运行另附 `replay-receipt.json`，其 `verifier/` 目录对应回放后的有效成绩。提交文件取自评分前的工作区归档。[各方法对照](../README.md) · [全部运行索引](../runs.json)

## 运行编号

| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 |
|---|---|---|---|
| train | [`paper-sem1213-train-r01-a02`](train-r01/run.json) | [`paper-sem1213-train-r02-a02`](train-r02/run.json) | [`paper-sem1213-train-r03-a02`](train-r03/run.json) |
| group_01 | [`paper-sh1213-group-01-r01-a01`](group_01-r01/run.json) | [`paper-sh1213-group-01-r02-a01`](group_01-r02/run.json) | [`paper-sh1213-group-01-r03-a01`](group_01-r03/run.json) |
| group_02 | [`paper-sh1213-group-02-r01-a01`](group_02-r01/run.json) | [`paper-sh1213-group-02-r02-a01`](group_02-r02/run.json) | [`paper-sh1213-group-02-r03-a01`](group_02-r03/run.json) |
| group_03 | [`paper-sh1213-group-03-r01-a01`](group_03-r01/run.json) | [`paper-sh1213-group-03-r02-a01`](group_03-r02/run.json) | [`paper-sh1213-group-03-r03-a01`](group_03-r03/run.json) |
| group_04 | [`paper-sh1213-group-04-r01-a01`](group_04-r01/run.json) | [`paper-sh1213-group-04-r02-a01`](group_04-r02/run.json) | [`paper-sh1213-group-04-r03-a01`](group_04-r03/run.json) |
