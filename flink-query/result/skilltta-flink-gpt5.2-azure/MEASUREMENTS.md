# SkillTTA Flink · GPT-5.2 AzureOpenAI

## 11 月 30 日补跑

云端采纳结果更新为 **12/12**，均为 **99.85%**，严格通过 **0/12**。其中 **4 条**全程无 API 错误，**8 条**在同一请求重试成功后获采纳。累计 18 次尝试，含 6 次补跑。下方汇总保留补跑前的审计记录。

- `repair-01` 从 `r011` 补跑为 `r012`，停止原因为 `end_turn`。输出 644 行，verifier 复算一致，两个 job 的结果与预期不符。两次网关错误均经同请求重试恢复。[正式结果](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r012/benchmark_result.json) · [轨迹](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r012/trajectory/acp_trajectory.jsonl)
- `stages-03` 从 `r031` 补跑为 `r032`，停止原因为 `max_turn_requests`。输出 644 行，verifier 复算一致，两个 job 的结果与预期不符。两次网关错误均经同请求重试恢复。[正式结果](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r032/benchmark_result.json) · [轨迹](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r032/trajectory/acp_trajectory.jsonl)

[补跑记录](audit/targeted-retry-20261130.json) · [逐次证据](audit/evidence-review.json)

## 补跑前的记录

Tatu `gpt-5.2@AZUREOPENAI-default`，`xhigh`，OpenHands 每步最多 60 次父迭代和 3 次纯文本续行。每条运行使用 2 vCPU 和 4 GiB 内存。

27 个冻结 Skill 文件来自同一路由完成的诊断和两轮迭代修复。四组官方参考解法均获得 100% 准确率。

| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 | 有效结果均值 |
|---|---:|---:|---:|---:|
| `repair` | 无可采纳结果 | 99.85% | 99.85% | 99.85%（2 次） |
| `scale` | 99.85% | 99.85% | 99.85% | 99.85%（3 次） |
| `stages` | 99.85% | 99.85% | 无可采纳结果 | 99.85%（2 次） |
| `combined` | 99.85% | 99.85% | 99.85% | 99.85%（3 次） |

共 12 个测量槽位，云端采纳 10 条，其中 4 条全程无 API 错误，6 条在同请求重试后恢复。记录时间为 2026-11-29T00:07:58.527071+00:00（UTC）。
逐次记录含 verifier 复算、ACP 停止原因、工具事件尾部及网关故障的同请求重试记录。

- [逐次测量索引](audit/measurement-index.json)
- [冻结 Skill](frozen_skill/flink-query/)
- [诊断与迭代修复](training/)
- [原始评测与轨迹](rollouts/)
- [环境、配置和请求证据](audit/)

- [最终审计](AUDIT.md)
