# WML + GPT-5.2 运行索引

[WML](../../../../result/wml-gpt5.2/skills/) [有效 12/12](runs.json)，泛化均值 69.96%。每组保留原有 1 次并补齐 2 次，四组均为 3/3。修复组第 1 次采用 [wml-flink-repair-12](../../../../result/wml-gpt5.2/evidence/repair/wml-flink-repair-12/run.json)，stages 第 3 次采用 `fwml0102-stages-r03-a02`。 以下单次成绩和缺项说明仅记录早期归档状态。

早期仅有一条审计有效结果的每组泛化成绩，不构成重复测量均值。无效 attempt 和 repair 重跑关系也全部列在 `runs.json`。

| 数据集 | 采用结果 | 正确率 |
|---|---|---:|
| `repair` | 无有效结果 | — |
| `scale` | `wml-flink-scale-04` | 72.39% |
| `stages` | `wml-flink-stages-07` | 72.36% |
| `combined` | `wml-flink-combined-04` | 95.77% |
| 三组等权均值 | — | 80.17% |

每个有效运行的 `run.json` 列出该目录中的执行器、verifier、输出和压缩轨迹材料。其他 attempt 保留在 `attempts/` 子目录。repair attempt 及总审计材料见 [结果交付](../../../../result/wml-gpt5.2/README.md)。
