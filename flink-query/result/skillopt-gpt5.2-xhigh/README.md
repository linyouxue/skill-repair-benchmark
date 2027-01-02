# Flink 的 SkillOpt 修复与泛化

保留历史 GPT‑5.2 high 修复选版及冻结包，三组各有 3 次经独立验收的 GPT‑5.2 xhigh 泛化结果。三个组等权平均正确率为 **64.38%**。原 9 条提前结束的记录、分数及索引均留档，未计入本次均值。Chat 对照未计入。

[逐次成绩及轨迹](../../evaluation/results/methods/skillopt-gpt5.2-xhigh/README.md) · [冻结包](skills/) · [历史修复](historical-high/method/) · [训练索引](metadata/training-index.json) · [选版记录](metadata/selection_provenance.json)

## 修复阶段复核

训练组原版执行 35 步并调用 finish，得 1268/1324。第 1 轮候选执行 37 步并修改 Java，Flink 无法推断第 42 行自定义数据源的返回类型，得 0 分。第 2 轮用满 60 步，得 1268/1324。两轮均回退，保留原始 26 个文件。三次都预载了两份 Skill，显式调用次数依次为 1、0、0。历史三条评测标明 high，诊断及生成请求未全部记录 effort。历史评测有 8 次请求报错后恢复，第 2 轮生成遇到参数错误后恢复。未发现另 5 条隔离记录进入诊断、反馈或选版，未重启修复。历史 Java 编辑依据 ACP 和评分日志核查。

[历史复核报告](metadata/pr142/HISTORICAL_HIGH_REVIEW.json) · [原泛化轨迹审查](metadata/pr142/NATIVE_V2_TERMINATION_AUDIT.json) · [离线回放](metadata/pr142/GUARD_REPLAY.json) · [重跑预审](metadata/pr142/AGENT_PREFLIGHT.json)

历史训练有 3 份失败或不完整的空 ACP 原件留档，未计入 9 次泛化。冻结包内 HOW_TO_USE.md 原有 3 个未选用的同级 Skill 引用，保留原文。旧版校验文件中的 packager_sha256 指向受委托的组件，入口与源码链另行留档。 [旧版打包源码链](metadata/ROOT_QUARANTINE_SCHEMA_CODE_ADOPTION_flink-query.json)

冻结目录按相对路径与内容计算的摘要为 `66fd88c422af825df0da40189990687bb8ff6ead014910d9aa3fb6fe5e0007d8`，执行器记录的打包摘要为 `sha256:02e5d03f489a292a0427c7da9655698fee90df0f88ff87a7d472d48c7f9829a1`。每次分别核验这两项。

## 冻结后泛化

| 组别 | run_01 | run_02 | run_03 | 平均正确率 | 样本标准差 |
|---|---:|---:|---:|---:|---:|
| scale | 72.39% | 72.39% | 72.39% | 72.39% | 0.00% |
| stages | 0.00% | 72.66% | 72.51% | 48.39% | 41.91% |
| combined | 72.28% | 72.32% | 72.47% | 72.36% | 0.10% |

沿用 NativeV2 Responses、Tatu AIHUBMIX-default、GPT‑5.2 xhigh、每次 60 次父迭代，调用记录和原始工具结果逐条核验。使用上游提交 0be4d056 的 OpenHands 启动器。首次纯文本结束时，执行器最多追加一次继续使用工具的提示，仍计入同一预算。9 次实际触发提示。每次独立验收，首次正常轨迹即采纳，保留正常的零分和预算结束。网络经本机限定 Tatu 的 CONNECT 转发，TLS 验证开启。传输层保留并计数带序号的 keepalive 心跳，仍要求完整结束事件。该批次同时变更了执行器、心跳处理和网络路径，无法将分数差异单独归因于提示。配置中 openai-completions 是原有路由标记，实际协议由逐次 Responses 记录核验。

[原批次运行环境](runtime-environment/)及[历史证据索引](metadata/recovery/INDEX.json)保留供核对，原有通过标记仅反映当时的验收范围。本次行为判定见[对应表](metadata/pr142/replacement-map.json)。
