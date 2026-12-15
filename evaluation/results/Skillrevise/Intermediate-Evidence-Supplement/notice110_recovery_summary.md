# 110项补档：逐执行恢复登记

13份原始基线评分已从固定公开提交找回。110是证据义务数，不是110道题；r1–r4是重叠恢复尝试，不累计为任务数。

| 当前状态 | 条数 |
| --- | ---: |
| `blocked_or_partial` | 32 |
| `editor_states_materialized_independent_snapshot` | 13 |
| `historical_program_attempts_completed` | 38 |
| `original_itemized_scoring_recovered` | 13 |
| `original_required_item_absence_documented` | 5 |
| `original_verifier_never_completed` | 1 |
| `patches_applied_to_pinned_image_project` | 8 |

完整索引：`notice110_recovery_registry.json`。每项含原执行编号、批次、条件、每次尝试路径、程序返回码、新独立检查结果和下一步。所有失败尝试保留，未按得分挑选。

“程序尝试完成”和“快照已写出”均不等于原始终态交付已验收。原评分与新独立检查分开登记；5条原本缺少必需交付的记录保留失败证据，Flink未完成原评分保留超时事实。四组Google完整工作区的新模型复现另行登记，不能补造原运行终态。
