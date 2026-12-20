# reserves-at-risk-calc: GPT-5.2 xhigh 泛化测试

[完整冻结 Skill 与历史训练](../../../../result/skillopt-gpt5.2-xhigh/README.md) · [成绩汇总](summary.json) · [九次运行索引](run-index.json)

| 测试组 | 三次原生得分 | 均值 | 样本标准差 |
|---|---|---:|---:|
| group_01 | 1.000000, 1.000000, 1.000000 | 1.000000 | 0.000000 |
| group_02 | 0.837209, 1.000000, 1.000000 | 0.945736 | 0.093987 |
| group_03 | 1.000000, 1.000000, 1.000000 | 1.000000 | 0.000000 |

每组 run_01、run_02、run_03 各含原生 jobs/ 评分及 ACP/LLM/results.jsonl.xz、独立审计、资源日志和实际输出 actual-output.tar.gz 及可直接打开的 actual-output/。每个run的 derived-context/ 另附完整逐call上下文、原始MANIFEST和独立CONTEXT_AUDIT，原生compact结果永久保留且不改其标志。逐call视图仍只是一套实验；flat episode是否可合并单独列明，未评估目标训练器兼容性，不能据此宣称直接可训练。零分和正常超时按独立审查保留，不按分数挑选或重跑。冻结 Skill 和训练选版的历史 effort 为 high，本轮九次测试实际为 xhigh。

得分单位为原生 verifier 的逐项正确率（0–1）；协议题量为黄金储备每次43项，Flink scale/combined各2648项、stages1324项。每次原生 correct_items/total_items 及额外错误项保存在运行索引；若 grader 在编译等正常模型失败时未产出计数，原生计数记 null 并保留 failure_class，expected_total_items 仅标明协议题量，不补造0/总数、不重跑该0分。总体得分为三组均值等权平均 **0.981912**，不把不同组的题量混合加权。
