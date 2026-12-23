# MMG2Skill R4 修复与评测

以训练组 case_03 第 3 次基线运行的失败轨迹为诊断样本。五轮分别得到 0/21、0/21、1/23、15/30 和 11/27。按三题合并的训练区间正确率选中第 4 轮。第 4 轮更新 6 份说明，完整执行包含 7 份说明和 7 份脚本。冻结版后续使用同一文件集，见[文件清单](skill_manifest.json)。

[各轮目录](evidence/repair/)中的 round.json 指向三题的实际评测证据。analysis.json 和 repair_run.json 记录分析和改动，model_calls.tar.xz 以相对路径保存脱敏的 Analyzer 和 Refiner 请求及响应。第 4 轮训练复用原运行，其他四轮仅作开发证据。选版成绩中的 15/30 包括 case_03 的原提交复评。

训练与泛化的 36 个题次均交由评分器计分，10 个题次未交付，另 2 个仅交视频，按原评分规则保留。22 个题次以 finish 结束，10 个以正常文本结束，4 个用完 60 步。

| 运行编号 | 复核及计分 |
|---|---|
| vmm21-rnd04-g00-c03-r01-a01 | 原视频探测超时，保留原评分，按原交付复评为 7/14 |
| vmm21-final-g01-c02-r03-a01 | 模型结束后评分超时，按归档复评为 3/8 |
| vmm21-final-g03-c01-r03-a01 | 模型结束后评分超时，归档缺交，复评为 0/14 |
| vmm21-final-g02-c01-r03-a01 | 宿主机解码异常，原镜像复核与原分数同为 9/18 |

两条原评分缺失的原始训练行维持 training_ready=false。原始执行器的分数和训练行随轨迹一并保留，当前分数使用 run.json 与 verifier/intervals.json。交付物以运行目录实际保留的文件及其 SHA-256 为准。

[训练与泛化逐次索引](../../evaluation/results/methods/mmg2skill-gpt5.2/runs.csv) · [逐次核验](../../evaluation/results/methods/mmg2skill-gpt5.2/audit.csv) · [汇总](../../evaluation/results/methods/mmg2skill-gpt5.2/summary.json)
