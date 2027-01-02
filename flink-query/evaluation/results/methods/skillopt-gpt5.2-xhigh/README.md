# Flink 泛化测试

保留历史 GPT‑5.2 high 修复选版及冻结包，三组各有 3 次经独立验收的 GPT‑5.2 xhigh 泛化结果。三个组等权平均正确率为 **64.38%**。原 9 条提前结束的记录、分数及索引均留档，未计入本次均值。Chat 对照未计入。

| 组别 | run_01 | run_02 | run_03 | 平均正确率 | 样本标准差 |
|---|---:|---:|---:|---:|---:|
| scale | 72.39% | 72.39% | 72.39% | 72.39% | 0.00% |
| stages | 0.00% | 72.66% | 72.51% | 48.39% | 41.91% |
| combined | 72.28% | 72.32% | 72.47% | 72.36% | 0.10% |

[汇总](summary.json) · [逐次索引](run-index.json) · [新旧对应表](../../../../result/skillopt-gpt5.2-xhigh/metadata/pr142/replacement-map.json) · [原索引](../../../../result/skillopt-gpt5.2-xhigh/metadata/pr142/prior-run-index.json) · [修复选版](../../../../result/skillopt-gpt5.2-xhigh/README.md)

## 逐次结果

[各次运行环境](runtime_version_matrix.json) · [原环境记录](../../../../result/skillopt-gpt5.2-xhigh/metadata/pr142/prior-runtime_version_matrix.json) · [跨批次核对](../../../../result/skillopt-gpt5.2-xhigh/metadata/pr142/CROSSCHECK_09.json)

| 位置 | 原记录（异常） | 重跑（采纳） | 结束方式 | 步数 | 正确项 / 总项 | 显式 Skill 调用 | 估算费用（美元） |
|---|---|---|---|---:|---:|---:|---:|
| scale/run_01 | [0a1dfe4e5352-xhigh-flink-query-scale-r01-a03](scale/run_01/) | [38b4482680f4-flink-nv2-scale-r01-a06](guarded-nativev2/scale/run_01/) | max_iterations | 60 | 1917 / 2648 | 0 | 3.85938 |
| scale/run_02 | [5ff12c74ab2b-xhigh-flink-query-scale-r02-a02](scale/run_02/) | [312022baaa26-flink-nv2-scale-r02-a03](guarded-nativev2/scale/run_02/) | finish | 51 | 1917 / 2648 | 0 | 1.40889 |
| scale/run_03 | [88a0d5b3b25f-xhigh-flink-query-scale-r03-a09](scale/run_03/) | [f25b6e08eaa4-flink-nv2-scale-r03-a12](guarded-nativev2/scale/run_03/) | finish | 53 | 1917 / 2648 | 0 | 1.66397 |
| stages/run_01 | [47686a2aac3c-xhigh-flink-query-stages-r01](stages/run_01/) | [b4fcf9638d11-flink-nv2-stages-r01-a03](guarded-nativev2/stages/run_01/) | max_iterations | 60 | 0 / 1324 | 0 | 1.85192 |
| stages/run_02 | [38034757c774-xhigh-flink-query-stages-r02](stages/run_02/) | [e0be3650e2ee-flink-nv2-stages-r02-a02](guarded-nativev2/stages/run_02/) | max_iterations | 60 | 962 / 1324 | 0 | 1.89051 |
| stages/run_03 | [eb50bb238068-xhigh-flink-query-stages-r03](stages/run_03/) | [aa9234717553-flink-nv2-stages-r03-a02](guarded-nativev2/stages/run_03/) | finish | 22 | 960 / 1324 | 0 | 0.70657 |
| combined/run_01 | [4cf667cd077a-xhigh-flink-query-combined-r01](combined/run_01/) | [7a6b0e1418cd-flink-nv2-combined-r01-a03](guarded-nativev2/combined/run_01/) | finish | 34 | 1914 / 2648 | 0 | 0.99939 |
| combined/run_02 | [f3b51bc8e0c5-xhigh-flink-query-combined-r02](combined/run_02/) | [15f42f40bcc7-flink-nv2-combined-r02-a02](guarded-nativev2/combined/run_02/) | finish | 32 | 1915 / 2648 | 0 | 0.95386 |
| combined/run_03 | [1c6a062592d2-xhigh-flink-query-combined-r03](combined/run_03/) | [3b2e73f1a2f5-flink-nv2-combined-r03-a02](guarded-nativev2/combined/run_03/) | finish | 38 | 1919 / 2648 | 0 | 1.04453 |

数据为 flink-factorial-v2，采用 item-accuracy-v2 原生评分。scale 和 combined 的基础项数各为 2648，stages 为 1324，额外错误项会增加分母。编译或运行失败未产出计数时保留空值和原始分数。表格百分比按原始分数四舍五入。9 次费用按 method_result.json 的 cost_usd 合计约 14.37902 美元，另有 6 次隔离尝试，已记录费用约 1.93191 美元。以上未含接口探测和中断请求未返回的用量，实际账单以供应方为准。

第一个有效位置 scale/run_01 的执行后校验器沿用了旧目录层级，查找源文件失败。原始门禁失败标记保留。仅更正校验器的两个路径后，通过留存的进程退出记录、文件摘要及全部 60 条请求和响应离线复核，见[复验记录](guarded-nativev2/scale/run_01/POSTHOC_TRANSPORT_GATE.json)。其他位置使用修正后的路径。stages/run_01 的模型用满 60 步，原评分器因命令超时未给成绩。用原镜像、核对过哈希的原交付和相同评分脚本单独补评。首次离线容器的主机名解析失败记录已隔离。指定 localhost 后 Flink 正常结束，实际输出为空，按官方规则计 0/1324。使用相同 JAR 和数据的[独立诊断](../../../../result/skillopt-gpt5.2-xhigh/metadata/pr142/SOURCE_CHECK.json)显示，两个数据源的 transient running 字段在 Flink 序列化往返后都变为 false，发出的作业事件由 3130 条降至 0 条，任务事件由 84232 条降至 0 条。原始评分仍为空，原验证器缺分错误和训练记录均保留。详见[独立补评记录](guarded-nativev2/stages/run_01/INDEPENDENT_VERIFIER_REVIEW.json)。原生 results.jsonl 可能将总 token 数列为输入、输出列为零，索引另按上游 usage 列出输入与输出。

## 重跑原因与执行方式

重跑过程中，若一次继续提示已用完，仍有预算且末条只描述待做动作、未完成交付也无最终结论，则按相同标准排除。此类记录的原始评分和轨迹见[排除记录](excluded/)，原位置沿用相同参数补跑。

首个位置 a04 在网关启动阶段失败，a05 在第 10 次回调因旧解析器不识别 keepalive 心跳而中断。两条均未产生评分，不计作零分。详见[隔离清单](../../../../result/skillopt-gpt5.2-xhigh/metadata/pr142/quarantines.json)、[异常复核](../../../../result/skillopt-gpt5.2-xhigh/metadata/pr142/QUARANTINE_A04_A05.json)和[心跳回放](../../../../result/skillopt-gpt5.2-xhigh/metadata/pr142/HEARTBEAT_REPLAY.json)。

原 9 条 NativeV2 轨迹中，8 条走了 2 步，1 条走了 3 步。模型列目录或查找文件后，在普通文本里说明下一步计划。上游末条响应没有结构化工具调用，旧版 OpenHands 将该文本当作结束。原项目没有改动，编译缺少 JobEvent 和 TaskEvent。9 条原生分数均为零，正确数和分母均为空。未发现用户查询进度触发取消的迹象。模型为何停止发工具调用仍未确定。

沿用 NativeV2 Responses、Tatu AIHUBMIX-default、GPT‑5.2 xhigh、每次 60 次父迭代，调用记录和原始工具结果逐条核验。使用上游提交 0be4d056 的 OpenHands 启动器。首次纯文本结束时，执行器最多追加一次继续使用工具的提示，仍计入同一预算。9 次实际触发提示。每次独立验收，首次正常轨迹即采纳，保留正常的零分和预算结束。网络经本机限定 Tatu 的 CONNECT 转发，TLS 验证开启。传输层保留并计数带序号的 keepalive 心跳，仍要求完整结束事件。该批次同时变更了执行器、心跳处理和网络路径，无法将分数差异单独归因于提示。配置中 openai-completions 是原有路由标记，实际协议由逐次 Responses 记录核验。

每次重跑目录含原生 jobs、核验前导出的 actual-output.tar.gz、可读源码 actual-output、独立验收 INDEPENDENT_REVIEW.json 及执行器返回的 ACP_RETURN.json。保留完整轨迹，JSONL 用 xz 无损压缩。derived-context 是同一次运行的逐请求 V7 视图，不增加样本数。未验证拼接为单条训练样本的可行性。公开副本已遮盖密钥、私有路径和敏感请求头，原始私有网络日志留在本地。
