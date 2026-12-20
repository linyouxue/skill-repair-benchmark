# SkillGrad / Paratera Claude Opus 4.7 小票识别

按 [Release 运行索引](evidence/attempt_index.json) 采纳的 9 次运行，三组平均字段正确率为 **72.50%（261/360）**。每次识别 20 张小票，每张分别检查日期和金额，共 40 项。每组取 3 次正确率的算术平均。

| 测试组 | 第 1 次 | 第 2 次 | 第 3 次 | 合计 | 组内正确率 |
|---|---:|---:|---:|---:|---:|
| `group_01` | [27/40](group_01/run_01/) | [19/40](group_01/run_02/) | [18/40](group_01/run_03/) | 64/120 | **53.33%** |
| `group_02` | [37/40](group_02/run_01/) | [38/40](group_02/run_02/) | [38/40](group_02/run_03/) | 113/120 | **94.17%** |
| `group_03` | [31/40](group_03/run_01/) | [29/40](group_03/run_02/) | [24/40](group_03/run_03/) | 84/120 | **70.00%** |

第 1 组金额答对 19/60，日期答对 45/60。第 2 组金额答对 54/60，日期答对 59/60。第 3 组两类字段均为 42/60。9 次均交付了 Excel，没有一次 40 项全对。

## 逐次运行

点击左侧目录查看原表、运行配置和评分，点击运行编号查看轨迹及完整归档。目录按各组采纳顺序编号，原运行编号中的 `r1`、`r2`、`r3` 是启动时的标签。

| 运行目录 | 日期 | 金额 | 正确率 | 已用步数与结束方式 | 评分 | 运行编号与轨迹 |
|---|---:|---:|---:|---|---|---|
| [group_01/run_01](group_01/run_01/) | 16/20 | 11/20 | 67.50% | 65/65，达到上限 | 原生 | [`jpg-skillgrad-g1-r3-20261115-002`](group_01/run_01/trajectory/) |
| [group_01/run_02](group_01/run_02/) | 15/20 | 4/20 | 47.50% | 65/65，达到上限 | **补算** | [`jpg-skillgrad-g1-r1-20261115-006`](group_01/run_02/trajectory/) |
| [group_01/run_03](group_01/run_03/) | 14/20 | 4/20 | 45.00% | 65/65，达到上限 | 原生 | [`jpg-skillgrad-g1-r2-20261115-003`](group_01/run_03/trajectory/) |
| [group_02/run_01](group_02/run_01/) | 19/20 | 18/20 | 92.50% | 65/65，达到上限 | 原生 | [`jpg-skillgrad-g2-r1-20261116-001`](group_02/run_01/trajectory/) |
| [group_02/run_02](group_02/run_02/) | 20/20 | 18/20 | 95.00% | 56/65，主动结束 | 原生 | [`jpg-skillgrad-g2-r3-20261116-002`](group_02/run_02/trajectory/) |
| [group_02/run_03](group_02/run_03/) | 20/20 | 18/20 | 95.00% | 37/65，主动结束 | 原生 | [`jpg-skillgrad-g2-r2-20261117-008`](group_02/run_03/trajectory/) |
| [group_03/run_01](group_03/run_01/) | 15/20 | 16/20 | 77.50% | 65/65，达到上限 | 原生 | [`jpg-skillgrad-g3-r1-20261117-004`](group_03/run_01/trajectory/) |
| [group_03/run_02](group_03/run_02/) | 13/20 | 16/20 | 72.50% | 65/65，达到上限 | 原生 | [`jpg-skillgrad-g3-r3-20261117-006`](group_03/run_02/trajectory/) |
| [group_03/run_03](group_03/run_03/) | 14/20 | 10/20 | 60.00% | 65/65，达到上限 | **补算** | [`jpg-skillgrad-g3-r2-20261117-007`](group_03/run_03/trajectory/) |

## 哪些运行计入均值

[原始 Release](https://github.com/linyouxue/skill-repair-benchmark/releases/tag/skillgrad-jpg-generalization-evidence-v1) 共收录 23 次尝试。发布者按每组启动顺序，取前三次导出原始 Excel 且有有效评分的完整运行。表中 7 次使用原生评分。第 1 组第 2 次和第 3 组第 3 次已交表，但原评分器运行失败。发布者保留失败状态，使用冻结的官方评分器对原表补算，分别得 19/40 和 24/40。两份补算报告在各自的 `verifier/official_verifier_only_reassessment.json` 中。本次整理用相同版本的评分器复核 9 份原表，360 个字段的对错均与发布记录一致，没有重新调用模型。

**缺交会影响均值。** 以下两次都跑满 65 步，最后一次工具调用已完成，但没有交出 Excel。Release 将它们排除。若只将这两次缺交按零分计入、其余排除规则不变，再按时间取前三次，三组平均为 **60.83%（219/360）**。

| 未纳入的运行 | 原始记录 | 按零分计入后的组内成绩 |
|---|---|---|
| [`jpg-skillgrad-g1-r2-20261115-002`](https://github.com/linyouxue/skill-repair-benchmark/releases/download/skillgrad-jpg-generalization-evidence-v1/g1-r2-missing-excel-verifier-failure.tar.gz) | 第 1 组缺交，原评分器也失败，没有原生分数 | 0、27、19，共 46/120（38.33%） |
| [`jpg-skillgrad-g3-r2-20261117-005`](https://github.com/linyouxue/skill-repair-benchmark/releases/download/skillgrad-jpg-generalization-evidence-v1/g3-r2-native-000-005.tar.gz) | 第 3 组执行器正常完成，原生评分为 0/40 | 31、0、29，共 60/120（50.00%） |

第 1 组另有一次 26/40，开始时间晚于三次采纳运行。第 2 组有安装、环境复用、导出和执行器收尾故障，第 3 组另有三次安装失败。这些记录均留在 Release。第 2 组在两种统计方式下均为 113/120（94.17%）。

## 版本和材料

- **冻结 Skill** 沿用[原题的 SkillGrad S1](../../../../result/skillgrad__paratera-opus47-jpg/README.md) 和 [PR #75 的完整文件](https://github.com/linyouxue/skill-repair-benchmark/tree/75e03f0a14f050f63eeb050c6bd014ef1253be85/jpg-ocr-stat/result/skillgrad__paratera-opus47-jpg/skills)。9 次运行加载了完全相同的 18 个文件。每次预载 5 份 Skill，显式 Skill 工具调用次数均为 0。
- **数据和评分** 使用 [`87e83a9` 的三个泛化组](https://github.com/linyouxue/skill-repair-benchmark/tree/87e83a996d1fa33ea8380cb4a693ba077ef6574f/jpg-ocr-stat/evaluation) 和[官方逐字段评分器](https://github.com/linyouxue/skill-repair-benchmark/blob/87e83a996d1fa33ea8380cb4a693ba077ef6574f/jpg-ocr-stat/verifier/score_accuracy.py)。每次采用 BenchmarkExecutor 和 OpenHands，执行模型为 `paratera/Claude-Opus-4.7`，最多 65 次父迭代。纯文本结束时最多续跑 1 次，共用 65 步。
- **文件位置** 每个运行目录保留原始 `stat_ocr.xlsx`、`trajectory/acp_trajectory.jsonl`、`verifier/`、`result.json` 及执行配置。完整 LLM 请求与响应留在 Release，每次的 `trajectory/README.md` 给出对应下载链接和包内路径。索引中的 `repo_archive` 是原始归档位置，可按 `archive` 文件名查找 Release 附件。
