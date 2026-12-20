# 论文匿名化原 Skill Baseline

使用 SkillsBench 随题提供的 `academic-pdf-redaction` 和 `pdf` 两份 Skill。五组均由 Tatu GPT-5.2 运行，推理强度为 `xhigh`，父迭代预算为 60，每个执行步骤最多续问一次，同时提供 terminal 与 finish 时使用 `tool_choice=required`，请求未设置输出 token 上限。模型每次处理该组全部论文，评分器按应遮字段、正文保留区域和 PDF 元数据逐项计分。[官方 Skill](../../../environment/skills/) · [评分规则](../../../README.md#评分)

| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 | 组内均值 |
|---|---:|---:|---:|---:|
| `train` | [136/155](train-r01/run.json) | [132/155](train-r02/run.json) | [135/155](train-r03/run.json) | 86.67% |
| `group_01` | [291/309](group_01-r01/run.json) | [245/309](group_01-r02/run.json) | [277/309](group_01-r03/run.json) | 87.70% |
| `group_02` | [143/179](group_02-r01/run.json) | [165/179](group_02-r02/run.json) | [165/179](group_02-r03/run.json) | 88.08% |
| `group_03` | [278/354](group_03-r01/run.json) | [269/354](group_03-r02/run.json) | [346/354](group_03-r03/run.json) | 84.09% |
| `group_04` | [115/158](group_04-r01/run.json) | [109/158](group_04-r02/run.json) | [116/158](group_04-r03/run.json) | 71.73% |

四个泛化组等权平均为 **82.90%**。15 次运行均预加载两份 Skill，显式调用数均为 0。全部交齐，未替换任何运行。train 第 2 次同时用作[诊断材料](../../../diagnosis/README.md)。

原执行器的评分环境缺少 NumPy，首次评分使用归档提交补评。调整编号、标点、身份链接和页面保留检查后，统一重评同一批提交。train 的均值由 82.15% 变为 86.67%，四组泛化均值由 81.27% 变为 82.90%。变化来自评分修订，模型未重跑。

每个运行目录保留原执行记录、ACP 和模型轨迹及实际匿名 PDF。原执行记录保留当时的评分状态。最终成绩以 `verifier/` 和 `run.json` 为准，`replay-receipt.json` 列出初评和重评的差异。模型请求与响应以 XZ 压缩保存，隐去本地用户名及工作路径。[各方法对照](../README.md) · [全部运行索引](../runs.json)

## 运行编号

| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 |
|---|---|---|---|
| train | [`paper-nb1217-train-r01-a01`](train-r01/run.json) | [`paper-nb1217-train-r02-a01`](train-r02/run.json) | [`paper-nb1217-train-r03-a01`](train-r03/run.json) |
| group_01 | [`paper-nb1217-group-01-r01-a01`](group_01-r01/run.json) | [`paper-nb1217-group-01-r02-a01`](group_01-r02/run.json) | [`paper-nb1217-group-01-r03-a01`](group_01-r03/run.json) |
| group_02 | [`paper-nb1217-group-02-r01-a01`](group_02-r01/run.json) | [`paper-nb1217-group-02-r02-a01`](group_02-r02/run.json) | [`paper-nb1217-group-02-r03-a01`](group_02-r03/run.json) |
| group_03 | [`paper-nb1217-group-03-r01-a01`](group_03-r01/run.json) | [`paper-nb1217-group-03-r02-a01`](group_03-r02/run.json) | [`paper-nb1217-group-03-r03-a01`](group_03-r03/run.json) |
| group_04 | [`paper-nb1217-group-04-r01-a01`](group_04-r01/run.json) | [`paper-nb1217-group-04-r02-a01`](group_04-r02/run.json) | [`paper-nb1217-group-04-r03-a01`](group_04-r03/run.json) |
