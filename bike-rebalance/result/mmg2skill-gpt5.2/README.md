# MMG2Skill 单车调度训练与冻结 Skill

训练组共 50 个有效位置，模型 Tatu GPT-5.2 xhigh。冻结版训练得分为 210/210（100.00%）。

[冻结完整 Skill](skills/) · [泛化实验](../../evaluation/results/methods/mmg2skill-gpt5.2/README.md) · [补跑说明](../../evaluation/results/replacements.md)

| 轮次 | 原训练总分 | 补跑后总分 | 冻结 | 完整候选 |
|---|---:|---:|---|---|
| 1 | 168/210 | 210/210 | 是 | [Skill](skills/) |
| 2 | 126/210 | 189/210 | 否 | [Skill](candidates/round_02/skills/) |
| 3 | 105/210 | 189/210 | 否 | [Skill](candidates/round_03/skills/) |
| 4 | 112/210 | 196/210 | 否 | [Skill](candidates/round_04/skills/) |
| 5 | 147/210 | 210/210 | 否 | [Skill](candidates/round_05/skills/) |

按原训练成绩冻结第 1 轮。补跑后第 1、5 轮并列满分，依然选第 1 轮；历史修复请求和反馈保持原样。

## 各轮逐题证据

| 轮次 | 题号 | 运行编号 | 得分 |
|---|---|---|---:|
| 1 | case_01 | [r01-g00-c01-a01](evidence/train/round_01/case_01/run.json) | 21/21 |
| 1 | case_02 | [r01-g00-c02-a01](evidence/train/round_01/case_02/run.json) | 21/21 |
| 1 | case_03 | [r01-g00-c03-a01](evidence/train/round_01/case_03/run.json) | 21/21 |
| 1 | case_04 | [r01-g00-c04-a01](evidence/train/round_01/case_04/run.json) | 21/21 |
| 1 | case_05 | [r01-g00-c05-a01](evidence/train/round_01/case_05/run.json) | 21/21 |
| 1 | case_06 | [r01-g00-c06-a01](evidence/train/round_01/case_06/run.json) | 21/21 |
| 1 | case_07 | [r01-g00-c07-a01](evidence/train/round_01/case_07/run.json) | 21/21 |
| 1 | case_08 | [r01-g00-c08-a01](evidence/train/round_01/case_08/run.json) | 21/21 |
| 1 | case_09 | [tr05-r01-g00-c09-new01](evidence/train/round_01/case_09/run.json) | 21/21 |
| 1 | case_10 | [tr19-r01-g00-c10-new01](evidence/train/round_01/case_10/run.json) | 21/21 |
| 2 | case_01 | [tr06-r02-g00-c01-new01](evidence/train/round_02/case_01/run.json) | 21/21 |
| 2 | case_02 | [r02-g00-c02-a01](evidence/train/round_02/case_02/run.json) | 0/21 |
| 2 | case_03 | [r02-g00-c03-a01](evidence/train/round_02/case_03/run.json) | 21/21 |
| 2 | case_04 | [r02-g00-c04-a01](evidence/train/round_02/case_04/run.json) | 21/21 |
| 2 | case_05 | [r02-g00-c05-a01](evidence/train/round_02/case_05/run.json) | 21/21 |
| 2 | case_06 | [r02-g00-c06-a01](evidence/train/round_02/case_06/run.json) | 21/21 |
| 2 | case_07 | [tr07-r02-g00-c07-new02](evidence/train/round_02/case_07/run.json) | 21/21 |
| 2 | case_08 | [r02-g00-c08-a01](evidence/train/round_02/case_08/run.json) | 21/21 |
| 2 | case_09 | [tr20-r02-g00-c09-new05](evidence/train/round_02/case_09/run.json) | 21/21 |
| 2 | case_10 | [r02-g00-c10-a01](evidence/train/round_02/case_10/run.json) | 21/21 |
| 3 | case_01 | [tr21-r03-g00-c01-new03](evidence/train/round_03/case_01/run.json) | 21/21 |
| 3 | case_02 | [r03-g00-c02-a01](evidence/train/round_03/case_02/run.json) | 21/21 |
| 3 | case_03 | [r03-g00-c03-a01](evidence/train/round_03/case_03/run.json) | 0/21 |
| 3 | case_04 | [tr08-r03-g00-c04-new01](evidence/train/round_03/case_04/run.json) | 21/21 |
| 3 | case_05 | [r03-g00-c05-a01](evidence/train/round_03/case_05/run.json) | 21/21 |
| 3 | case_06 | [r03-g00-c06-a01](evidence/train/round_03/case_06/run.json) | 21/21 |
| 3 | case_07 | [r03-g00-c07-a01](evidence/train/round_03/case_07/run.json) | 21/21 |
| 3 | case_08 | [tr09-r03-g00-c08-new01](evidence/train/round_03/case_08/run.json) | 21/21 |
| 3 | case_09 | [tr22-r03-g00-c09-new03](evidence/train/round_03/case_09/run.json) | 21/21 |
| 3 | case_10 | [r03-g00-c10-a01](evidence/train/round_03/case_10/run.json) | 21/21 |
| 4 | case_01 | [tr23-r04-g00-c01-new02](evidence/train/round_04/case_01/run.json) | 21/21 |
| 4 | case_02 | [r04-g00-c02-a01](evidence/train/round_04/case_02/run.json) | 21/21 |
| 4 | case_03 | [tr24-r04-g00-c03-new01](evidence/train/round_04/case_03/run.json) | 21/21 |
| 4 | case_04 | [r04-g00-c04-a02](evidence/train/round_04/case_04/run.json) | 12/21 |
| 4 | case_05 | [tr25-r04-g00-c05-new01](evidence/train/round_04/case_05/run.json) | 21/21 |
| 4 | case_06 | [r04-g00-c06-a03](evidence/train/round_04/case_06/run.json) | 21/21 |
| 4 | case_07 | [r04-g00-c07-a04](evidence/train/round_04/case_07/run.json) | 16/21 |
| 4 | case_08 | [r04-g00-c08-a03](evidence/train/round_04/case_08/run.json) | 21/21 |
| 4 | case_09 | [r04-g00-c09-a01](evidence/train/round_04/case_09/run.json) | 21/21 |
| 4 | case_10 | [tr26-r04-g00-c10-new01](evidence/train/round_04/case_10/run.json) | 21/21 |
| 5 | case_01 | [tr27-r05-g00-c01-new01](evidence/train/round_05/case_01/run.json) | 21/21 |
| 5 | case_02 | [r05-g00-c02-a01](evidence/train/round_05/case_02/run.json) | 21/21 |
| 5 | case_03 | [tr28-r05-g00-c03-new01](evidence/train/round_05/case_03/run.json) | 21/21 |
| 5 | case_04 | [r05-g00-c04-a01](evidence/train/round_05/case_04/run.json) | 21/21 |
| 5 | case_05 | [r05-g00-c05-a01](evidence/train/round_05/case_05/run.json) | 21/21 |
| 5 | case_06 | [r05-g00-c06-a01](evidence/train/round_05/case_06/run.json) | 21/21 |
| 5 | case_07 | [r05-g00-c07-a01](evidence/train/round_05/case_07/run.json) | 21/21 |
| 5 | case_08 | [tr29-r05-g00-c08-new01](evidence/train/round_05/case_08/run.json) | 21/21 |
| 5 | case_09 | [r05-g00-c09-a01](evidence/train/round_05/case_09/run.json) | 21/21 |
| 5 | case_10 | [r05-g00-c10-a01](evidence/train/round_05/case_10/run.json) | 21/21 |
