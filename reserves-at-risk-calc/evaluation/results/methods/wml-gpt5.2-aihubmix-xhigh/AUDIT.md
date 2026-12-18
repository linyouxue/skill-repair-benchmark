# 黄金储备风险计算审计

四组官方参考工作簿各通过 43/43。复评在断网 Docker 容器中执行，挂载原工作簿为只读。采用记录的官方逐项评分与离线复评分一致。工作簿 ZIP 校验和内部 XML 解析均通过。

[参考验收日志与哈希](../../../../result/wml-gpt5.2-aihubmix-xhigh/audit/reference/) · [审计脚本](../../../../result/wml-gpt5.2-aihubmix-xhigh/audit/review.py)

各组按启动顺序采用前三条有效记录。每条记录有独立 rollout ID。历史 Azure 路由的运行使用另一套模型配置，保存在历史交付中。

执行器配置记录 `xhigh`，Responses 响应中的 `reasoning.effort` 也报告 `xhigh`。LiteLLM 的标准化请求记录缺少强度字段，服务端返回值是实际强度的核验依据。

参考验收镜像和运行镜像有各自的 ID。部分初期尝试缺少容器镜像快照。逐次索引记录可核验的快照和任务摘要。采用记录中有 6 条保存了对应 verifier 镜像的参考验收。审计由 Codex 辅助执行。

本批次共 19 次尝试，采用 12 条评分。通过以满分为准。采用结果中满分 3 条。逐项评分文件记录工作簿内容的扣分位置。四组都已达到三次有效运行。

采用记录中有 6 条在写入工作簿后承诺额外重算或检查，随后直接结束。这些工作簿已经保存并可打开，官方 verifier 会自行重算，生成可复核的逐项评分。逐次索引保留了模型承诺与终止所在的轨迹行。

| 尝试 | 状态 | 分数 | 终止状态 | 采用情况与依据 |
| --- | --- | ---: | --- | --- |
| [wml-rar-group_01-xhigh-01-try01](group_01/wml-rar-group_01-xhigh-01-try01/run.json) | scored | 26/43 | max_iterations | 采用，工作簿计算结果 step1 错 1 项, step2 错 9 项, step3 错 7 项 |
| [wml-rar-group_01-xhigh-02-try01](group_01/wml-rar-group_01-xhigh-02-try01/run.json) | scored | 27/43 | max_iterations | 采用，工作簿计算结果 step2 错 9 项, step3 错 7 项 |
| [wml-rar-group_01-xhigh-03-try01](group_01/wml-rar-group_01-xhigh-03-try01/run.json) | scored | 23/43 | end_turn | 采用，工作簿计算结果 step1 错 4 项, step2 错 9 项, step3 错 7 项 |
| [wml-rar-group_02-xhigh-01-try01](group_02/wml-rar-group_02-xhigh-01-try01/run.json) | scored | 23/43 | end_turn | 采用，工作簿计算结果 step1 错 4 项, step2 错 9 项, step3 错 7 项 |
| [wml-rar-group_02-xhigh-02-try01](group_02/wml-rar-group_02-xhigh-02-try01/run.json) | abnormal_trajectory | 0.0 | end_turn | The final message promises a workbook inspection and prints a command without executing it. The required workbook is absent. |
| [wml-rar-group_02-xhigh-02-try02](group_02/wml-rar-group_02-xhigh-02-try02/run.json) | scored | 43/43 | end_turn | 采用 |
| [wml-rar-group_02-xhigh-03-try01](group_02/wml-rar-group_02-xhigh-03-try01/run.json) | scored | 26/43 | end_turn | 采用，工作簿计算结果 step1 错 1 项, step2 错 9 项, step3 错 7 项 |
| [wml-rar-group_03-xhigh-01-try01](group_03/wml-rar-group_03-xhigh-01-try01/run.json) | scored | 22/43 | end_turn | 采用，工作簿计算结果 step1 错 4 项, step2 错 10 项, step3 错 7 项 |
| [wml-rar-group_03-xhigh-02-try01](group_03/wml-rar-group_03-xhigh-02-try01/run.json) | abnormal_trajectory | 0.5348837209302325 | max_iterations | The workbook exists, but the final message contains an unexecuted textual tool call. |
| [wml-rar-group_03-xhigh-02-try02](group_03/wml-rar-group_03-xhigh-02-try02/run.json) | abnormal_trajectory | 0.0 | end_turn | The final message promises a workbook inspection and prints a command without executing it. The required workbook is absent. |
| [wml-rar-group_03-xhigh-02-try03](group_03/wml-rar-group_03-xhigh-02-try03/run.json) | scored | 43/43 | end_turn | 采用 |
| [wml-rar-group_03-xhigh-03-try01](group_03/wml-rar-group_03-xhigh-03-try01/run.json) | scored | 43/43 | end_turn | 采用 |
| [wml-rar-train-xhigh-01-try01](../../../../result/wml-gpt5.2-aihubmix-xhigh/evidence/train/wml-rar-train-xhigh-01-try01/run.json) | infrastructure_invalid | None | infrastructure_error | other |
| [wml-rar-train-xhigh-01-try02](../../../../result/wml-gpt5.2-aihubmix-xhigh/evidence/train/wml-rar-train-xhigh-01-try02/run.json) | scored | 23/43 | end_turn | 采用，工作簿计算结果 step1 错 4 项, step2 错 9 项, step3 错 7 项 |
| [wml-rar-train-xhigh-01-try03](../../../../result/wml-gpt5.2-aihubmix-xhigh/evidence/train/wml-rar-train-xhigh-01-try03/run.json) | scored | 23/43 | end_turn | 采用，工作簿计算结果 step1 错 4 项, step2 错 9 项, step3 错 7 项 |
| [wml-rar-train-xhigh-02-try01](../../../../result/wml-gpt5.2-aihubmix-xhigh/evidence/train/wml-rar-train-xhigh-02-try01/run.json) | scored | 23/43 | end_turn | 采用，工作簿计算结果 step1 错 4 项, step2 错 9 项, step3 错 7 项 |
| [wml-rar-train-xhigh-03-try01](../../../../result/wml-gpt5.2-aihubmix-xhigh/evidence/train/wml-rar-train-xhigh-03-try01/run.json) | abnormal_trajectory | 0.6046511627906976 | max_iterations | The workbook exists, but the final message contains an unexecuted textual tool call. |
| [wml-rar-train-xhigh-03-try02](../../../../result/wml-gpt5.2-aihubmix-xhigh/evidence/train/wml-rar-train-xhigh-03-try02/run.json) | abnormal_trajectory | 0.0 | end_turn | The final message promises a workbook inspection and prints a command without executing it. The required workbook is absent. |
| [wml-rar-train-xhigh-03-try03](../../../../result/wml-gpt5.2-aihubmix-xhigh/evidence/train/wml-rar-train-xhigh-03-try03/run.json) | scored | 23/43 | end_turn | 额外有效记录，已达到本组所需次数 |
