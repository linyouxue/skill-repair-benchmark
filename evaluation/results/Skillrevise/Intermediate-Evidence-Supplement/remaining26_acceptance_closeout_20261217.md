# 本批26条材料验收收尾

## 范围

本批为 `remaining62_action_matrix_20261216.json` 中需要新增执行的26条：25条独立程序、构建或验证复现，以及1条冻结Skill的新增模型执行。它们补足新的可交付过程证据，不冒充历史容器原件，不替换任何原始成绩、失败记录或优化器选择。其他历史证据缺口的原件身份限制仍保留。

## 最后一条：Scala

- 原执行：`python-scala-translation-bundle-3-published-original-revi-58863226efaa`。
- 新执行：`python-scala-translation-notification-13c99720de08`，GPT-5.2，使用与原来源完全相同的6份冻结Skill，未再次诊断、修订或挑选最优结果。
- 官方校验以真实执行叶子目录为入口，healthy 1/1，无issues/warnings；ACP、LLM和训练结果行完整，`training_ready=true`。此前父目录汇总被误当作trial的问题不涉及真实轨迹缺失，旧错误报告保留作为排查记录。
- 独立AI审查已逐条核对27次工具调用、Skill注入、评分隔离与交付对应关系，未发现访问隐藏评分器或修改评分。`TokenizerSpec.scala` 是任务Dockerfile明确提供的公开测试，不是隐藏答案泄漏。
- 原始verifier检查25/25通过，reward=1.0。新增结果独立保存，历史结果不变。
- `Tokenizer.scala` 已从验证前归档提取，13780字节，SHA256：`8187341fe8867feeed84cba7157e61f7b25509f769cb110b22ae94a682c1965a`。
- 归档包含完整轨迹、评分器输出、训练格式结果、Skill/config/适配代码快照及验证前后交付。前一次网络基础设施失败另行归档隔离，不计为健康执行或模型能力失败。

## 证据入口

- 总清单：[26条新增证据索引](remaining26_new_execution_progress_20261216.json)。
- 最终模型材料：`New-Reexecutions-20261216/GPT52-Main39/python-scala-translation-bundle-3-published-original-revi-58863226efaa/model_rollouts_r2/`。
- 正式模型验收清单：上述目录的 `acceptance/model_evidence_manifest.json`。
- 官方校验与独立审查：`acceptance/official_leaf_gate.json`、`acceptance/independent_review.json`。
- 直接交付：`delivery/Tokenizer.scala`；原始归档和哈希在 `rollout/evidence_capture/`。
- 失败尝试：相邻 `model_rollouts/`，明确标为 `quarantined_infrastructure_failure`。

## 验收命令及发布边界

`python -B scripts/validate_remaining26_new_evidence.py` 会复核26行身份、所有文件/归档哈希、分片重组、独立检查、最终模型的官方gate、独立审查、冻结Skill和交付对应关系。只有全部通过，清单才能标为 `fully_complete=true`。

“本地验收完成”不等于“已经提交或推送GitHub”。本轮不自动修改远程仓库；后续上传应使用本批脱敏归档和清单，并保留失败隔离标识。
