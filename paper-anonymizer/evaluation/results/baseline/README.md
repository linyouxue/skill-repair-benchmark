# 论文匿名化原 Skill Baseline

使用 SkillsBench 随题提供的 `academic-pdf-redaction` 和 `pdf` 两份 Skill。四组均由 Tatu GPT-5.2 运行，推理强度为 `xhigh`，父迭代预算为 60，每个执行步骤最多续问一次，同时提供 terminal 与 finish 时使用 `tool_choice=required`，请求未设置输出 token 上限。模型每次处理该组全部论文，评分器按应遮字段、正文保留区域和 PDF 元数据逐项计分。[官方 Skill](../../../environment/skills/) · [评分规则](../../../README.md#评分)

| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 | 组内均值 |
|---|---:|---:|---:|---:|
| `train` | [136/155](train-r01/run.json) | [132/155](train-r02/run.json) | [135/155](train-r03/run.json) | 86.67% |
| `group_01` | [143/179](group_01-r01/run.json) | [165/179](group_01-r02/run.json) | [165/179](group_01-r03/run.json) | 88.08% |
| `group_02` | [116/158](group_02-r01/run.json) | [111/158](group_02-r02/run.json) | [118/158](group_02-r03/run.json) | 72.78% |
| `group_03` | [128/178](group_03-r01/run.json) | [127/178](group_03-r02/run.json) | [117/178](group_03-r03/run.json) | 69.66% |

三个泛化组等权平均为 **76.84%**。12 次运行均预加载两份 Skill，显式调用数均为 0。全部交齐，未替换任何运行。train 第 2 次同时用作[诊断材料](../../../diagnosis/README.md)。

原始运行编号保持不变。现 group_01 沿用旧 group_02，现 group_02 沿用旧 group_04 的提交。训练组和这两个泛化组的原始执行环境缺少 NumPy，使用归档提交离线评分。修正两条脚注单位标注后，group_02 的三次成绩从 115、109、116 提高至 116、111、118（分母 158）。group_03 换用三篇新论文，在独立 verifier 服务中直接评分。第 1 次有 3 个请求错误，均在同次运行内恢复。

每个运行目录保留原始执行状态、ACP 和模型轨迹及实际匿名 PDF。最终成绩以 `verifier/` 和 `run.json` 为准，`replay-receipt.json` 区分离线复评与直接评分。模型请求与响应以 XZ 压缩保存，隐去本地用户名及工作路径。[各方法对照](../README.md) · [全部运行索引](../runs.json)

## 运行编号

| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 |
|---|---|---|---|
| train | [`paper-nb1217-train-r01-a01`](train-r01/run.json) | [`paper-nb1217-train-r02-a01`](train-r02/run.json) | [`paper-nb1217-train-r03-a01`](train-r03/run.json) |
| group_01 | [`paper-nb1217-group-02-r01-a01`](group_01-r01/run.json) | [`paper-nb1217-group-02-r02-a01`](group_01-r02/run.json) | [`paper-nb1217-group-02-r03-a01`](group_01-r03/run.json) |
| group_02 | [`paper-nb1217-group-04-r01-a01`](group_02-r01/run.json) | [`paper-nb1217-group-04-r02-a01`](group_02-r02/run.json) | [`paper-nb1217-group-04-r03-a01`](group_02-r03/run.json) |
| group_03 | [`paper-na21220-group-03-r01-a01`](group_03-r01/run.json) | [`paper-na21220-group-03-r02-a01`](group_03-r02/run.json) | [`paper-na21220-group-03-r03-a01`](group_03-r03/run.json) |
