# WML 黄金储备风险实验

模型使用 `gpt-5.2@AZUREOPENAI-default`，推理强度由服务端默认配置决定。仓库已发布对照的推理配置为 `xhigh`。

| 数据组 | 相对训练组变化 | 采用得分 |
|---|---|---:|
| train | A 组国家，2023 年 | [24/43 (55.81%)](../../../../result/wml-gpt5.2-azure/evidence/train/wml-rar-train-01/run.json) |
| group_01 | 只换国家 | [23/43 (53.49%)](group_01/wml-rar-group_01-02/run.json) |
| group_02 | 只换年份 | [16/43 (37.21%)](group_02/wml-rar-group_02-02/run.json) |
| group_03 | 同时换国家和年份 | [36/43 (83.72%)](group_03/wml-rar-group_03-02/run.json) |

三组泛化等权平均正确率为 **58.14%**。

未采用的运行记录

- [wml-rar-group_01-01](group_01/wml-rar-group_01-01/run.json)，API, verifier or export error（HTTP 500 × 3），原始奖励 53.49%
- [wml-rar-group_02-01](group_02/wml-rar-group_02-01/run.json)，idle_timeout（HTTP 500 × 1），原始奖励 0.00%
- [wml-rar-group_03-01](group_03/wml-rar-group_03-01/run.json)，idle_timeout（HTTP 500 × 1），原始奖励 0.00%

有效结果通过了运行和评分核验，其奖励可以低于满分。基础设施无效记录不计入泛化均值。

[成绩汇总](summary.json) · [逐次运行索引](runs.json) · [审计报告](AUDIT.md)
