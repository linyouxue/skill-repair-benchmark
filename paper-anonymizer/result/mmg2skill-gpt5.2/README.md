# MMG2Skill 冻结 Skill

由 [训练组原 Skill 失败轨迹](../../diagnosis/README.md) 起步，按上一轮 Skill、训练轨迹和评分反馈连续修复。修复与评测使用 Tatu GPT-5.2 xhigh，评测 60 父迭代。最多五轮，按最高训练分选版（同分取最早），最终冻结第 2 轮完整五文件 bundle。

| 修复轮次 | 训练正确数 | 结果 |
|---|---:|---|
| [第 1 轮](evidence/repair/round-01/round.json) | 143/155 | 继续修复 |
| [第 2 轮](evidence/repair/round-02/round.json) | 151/155 | 冻结本轮 Skill |
| [第 3 轮](evidence/repair/round-03/round.json) | 147/155 | 继续修复 |
| [第 4 轮](evidence/repair/round-04/round.json) | 148/155 | 继续修复 |
| [第 5 轮](evidence/repair/round-05/round.json) | 147/155 | 达到轮数上限 |

[第 2 轮训练评测](evidence/train/run_01/run.json)为选版单次（97.42%），冻结后 [第 2 次](evidence/train/run_02/run.json) 和 [第 3 次](evidence/train/run_03/run.json) 独立复测。三个训练成绩为 151/155、152/155、150/155，均值 **97.42%**（样本标准差 0.65 个百分点）。每轮保留实际根因分析、模型请求响应、候选 bundle、匿名稿、轨迹及逐项评分；第 2 轮训练原件在 `evidence/train/run_01/` 统一保存。五轮最终出站记录均完整，修复过程中的传输错误与恢复记录保留。

[选版记录](selection.json) · [完整 Skill](skills/) · [五轮修复](evidence/repair/) · [三组测试](../../evaluation/results/methods/mmg2skill-gpt5.2/README.md)
