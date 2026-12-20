# Flink 实验最终审计

## 11 月 30 日补跑

云端采纳结果更新为 **12/12**，均为 **99.85%**，严格通过 **0/12**。其中 **4 条**全程无 API 错误，**8 条**在同一请求重试成功后获采纳。累计 18 次尝试，含 6 次补跑。下方汇总保留补跑前的审计记录。

- `repair-01` 从 `r011` 补跑为 `r012`，停止原因为 `end_turn`。输出 644 行，verifier 复算一致，两个 job 的结果与预期不符。两次网关错误均经同请求重试恢复。[正式结果](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r012/benchmark_result.json) · [轨迹](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r012/trajectory/acp_trajectory.jsonl)
- `stages-03` 从 `r031` 补跑为 `r032`，停止原因为 `max_turn_requests`。输出 644 行，verifier 复算一致，两个 job 的结果与预期不符。两次网关错误均经同请求重试恢复。[正式结果](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r032/benchmark_result.json) · [轨迹](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r032/trajectory/acp_trajectory.jsonl)

[补跑记录](audit/targeted-retry-20261130.json) · [逐次证据](audit/evidence-review.json)

## 补跑前的记录

12 个测量条目共保留 16 次尝试，其中 4 次为补跑。按全程零 API 错误口径，4 条采纳结果符合该条件，准确率均为 99.85%，严格通过 0 条。云端另采纳了 6 条有网关故障的记录，其同一请求哈希随后取得 HTTP 200。这 6 条也都为 99.85%，在逐项审计中单独保留。

四组参考解法验收均为 100%，退出码均为 0，参考日志 SHA-256 全部通过。实测记录核对了对应 Linux amd64 镜像 ID 和资源配置。逐次 verifier 的独立进程退出码未写入正式结果，以下以评分文件、CTRF、执行器错误字段和评分复算确认状态。未在这些证据中发现影响奖励的 verifier 自身兼容性异常。

模型为 Tatu 的 `gpt-5.2@AZUREOPENAI-default`，端点 `https://maas.tatucloud.com/deployer/coding_tatu/v1`，推理强度 `xhigh`，OpenHands 每步最多 60 次父迭代和 3 次纯文本续行，2 vCPU、4 GiB。前两次网关超时尝试之后，请求读空闲上限调整为 900 秒，记录见 [transport-recovery.json](audit/transport-recovery.json)。

| 条目 | Attempt | 判定 | 奖励 | ACP 停止原因 | Flink 输出行数 | 同请求恢复次数 | 正式结果与轨迹 |
|---|---|---|---:|---|---:|---:|---|
| repair-01 | r010 | 网关超时 | 0.998489 | 无正常停止记录 | 644 | 0 | [结果](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r010/benchmark_result.json) · [ACP](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r010/trajectory/acp_trajectory.jsonl) · [模型](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r010/trajectory/llm_trajectory.jsonl) |
| repair-01 | r011 | 网关超时 | 0.998489 | 无正常停止记录 | 644 | 0 | [结果](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r011/benchmark_result.json) · [ACP](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r011/trajectory/acp_trajectory.jsonl) · [模型](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r011/trajectory/llm_trajectory.jsonl) |
| repair-02 | r020 | 网关恢复后采纳，任务语义失败 | 0.998489 | max_turn_requests | 644 | 3 | [结果](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r020/benchmark_result.json) · [ACP](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r020/trajectory/acp_trajectory.jsonl) · [模型](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r020/trajectory/llm_trajectory.jsonl) |
| repair-03 | r030 | Flink 类型擦除导致候选程序运行失败 | 0.000000 | max_turn_requests | 缺失 | 3 | [结果](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r030/benchmark_result.json) · [ACP](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r030/trajectory/acp_trajectory.jsonl) · [模型](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r030/trajectory/llm_trajectory.jsonl) |
| repair-03 | r031 | 采纳，任务语义失败 | 0.998489 | max_turn_requests | 644 | 0 | [结果](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r031/benchmark_result.json) · [ACP](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r031/trajectory/acp_trajectory.jsonl) · [模型](rollouts/repair/jobs/skilltta/skilltta-flink-repair-r031/trajectory/llm_trajectory.jsonl) |
| scale-01 | r010 | 网关恢复后采纳，任务语义失败 | 0.998489 | max_turn_requests | 1288 | 5 | [结果](rollouts/scale/jobs/skilltta/skilltta-flink-scale-r010/benchmark_result.json) · [ACP](rollouts/scale/jobs/skilltta/skilltta-flink-scale-r010/trajectory/acp_trajectory.jsonl) · [模型](rollouts/scale/jobs/skilltta/skilltta-flink-scale-r010/trajectory/llm_trajectory.jsonl) |
| scale-02 | r020 | 网关恢复后采纳，任务语义失败 | 0.998489 | end_turn | 1288 | 8 | [结果](rollouts/scale/jobs/skilltta/skilltta-flink-scale-r020/benchmark_result.json) · [ACP](rollouts/scale/jobs/skilltta/skilltta-flink-scale-r020/trajectory/acp_trajectory.jsonl) · [模型](rollouts/scale/jobs/skilltta/skilltta-flink-scale-r020/trajectory/llm_trajectory.jsonl) |
| scale-03 | r030 | 网关恢复后采纳，任务语义失败 | 0.998489 | end_turn | 1288 | 3 | [结果](rollouts/scale/jobs/skilltta/skilltta-flink-scale-r030/benchmark_result.json) · [ACP](rollouts/scale/jobs/skilltta/skilltta-flink-scale-r030/trajectory/acp_trajectory.jsonl) · [模型](rollouts/scale/jobs/skilltta/skilltta-flink-scale-r030/trajectory/llm_trajectory.jsonl) |
| stages-01 | r010 | 网关恢复后采纳，任务语义失败 | 0.998489 | end_turn | 644 | 3 | [结果](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r010/benchmark_result.json) · [ACP](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r010/trajectory/acp_trajectory.jsonl) · [模型](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r010/trajectory/llm_trajectory.jsonl) |
| stages-02 | r020 | 网关恢复后采纳，任务语义失败 | 0.998489 | max_turn_requests | 644 | 3 | [结果](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r020/benchmark_result.json) · [ACP](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r020/trajectory/acp_trajectory.jsonl) · [模型](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r020/trajectory/llm_trajectory.jsonl) |
| stages-03 | r030 | 候选程序编译失败 | 0.000000 | max_turn_requests | 缺失 | 0 | [结果](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r030/benchmark_result.json) · [ACP](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r030/trajectory/acp_trajectory.jsonl) · [模型](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r030/trajectory/llm_trajectory.jsonl) |
| stages-03 | r031 | 候选程序输出为空 | 0.000000 | max_turn_requests | 0 | 0 | [结果](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r031/benchmark_result.json) · [ACP](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r031/trajectory/acp_trajectory.jsonl) · [模型](rollouts/stages/jobs/skilltta/skilltta-flink-stages-r031/trajectory/llm_trajectory.jsonl) |
| combined-01 | r010 | 候选程序输出为空 | 0.000000 | max_turn_requests | 0 | 0 | [结果](rollouts/combined/jobs/skilltta/skilltta-flink-combined-r010/benchmark_result.json) · [ACP](rollouts/combined/jobs/skilltta/skilltta-flink-combined-r010/trajectory/acp_trajectory.jsonl) · [模型](rollouts/combined/jobs/skilltta/skilltta-flink-combined-r010/trajectory/llm_trajectory.jsonl) |
| combined-01 | r011 | 采纳，任务语义失败 | 0.998489 | end_turn | 1288 | 0 | [结果](rollouts/combined/jobs/skilltta/skilltta-flink-combined-r011/benchmark_result.json) · [ACP](rollouts/combined/jobs/skilltta/skilltta-flink-combined-r011/trajectory/acp_trajectory.jsonl) · [模型](rollouts/combined/jobs/skilltta/skilltta-flink-combined-r011/trajectory/llm_trajectory.jsonl) |
| combined-02 | r020 | 采纳，任务语义失败 | 0.998489 | max_turn_requests | 1288 | 0 | [结果](rollouts/combined/jobs/skilltta/skilltta-flink-combined-r020/benchmark_result.json) · [ACP](rollouts/combined/jobs/skilltta/skilltta-flink-combined-r020/trajectory/acp_trajectory.jsonl) · [模型](rollouts/combined/jobs/skilltta/skilltta-flink-combined-r020/trajectory/llm_trajectory.jsonl) |
| combined-03 | r030 | 采纳，任务语义失败 | 0.998489 | max_turn_requests | 1288 | 0 | [结果](rollouts/combined/jobs/skilltta/skilltta-flink-combined-r030/benchmark_result.json) · [ACP](rollouts/combined/jobs/skilltta/skilltta-flink-combined-r030/trajectory/acp_trajectory.jsonl) · [模型](rollouts/combined/jobs/skilltta/skilltta-flink-combined-r030/trajectory/llm_trajectory.jsonl) |

10 条采纳结果均已复算。小数据组各有 2 个 job 的最长阶段任务数不符，大数据组各有 4 个。输出可读且格式有效，失败发生在任务语义。轨迹中 6 条在迭代上限停止，4 条以 end_turn 结束。采纳条目有正式产物和评分，ACP 无悬挂工具调用。模型轨迹里最后一次响应为 tool_calls 的条目同时核对了 ACP 的工具执行记录。ACP 事件没有逐条时间戳时，索引保留原事件序号，模型响应另有时间戳。

修复组第三次和组合组第一次补跑后获得可采纳结果。修复组第一次的两个 attempt 均因网关超时终止，分类为基础设施无效。阶段组第三次的两次 attempt 都耗尽模型迭代预算，首轮候选程序编译失败，补跑产物为空。两个条目均已用完各自的一次补跑，最终采纳数保留为 10 条。四次零分尝试均缺少可用 Flink 输出。原始 attempt 与补跑对应关系见 [逐项索引](audit/measurement-index.json)。

逐项 JSON 含镜像 ID、CTRF 测试结果、评分复算、停机事件、产物实际读取检查和证据路径。审计脚本与证据见 [云端核查脚本](method_source/audit_rollout.py)、[本地核查脚本](method_source/review_flink_evidence.py)、[逐项证据](audit/evidence-review.json) 和 [文件哈希](SHA256SUMS)。
