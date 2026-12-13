# CausalFlow GPT-5.2 · Main31

[逐题修复日志](repair_logs/index.csv) · [执行成绩](scores.json) · [方法提交](submission.json)

`causalflow-gpt52-20261117` 本批 31 题有 4 题通过、27 题未通过。本次补充修复记录，执行编号和成绩不变。索引按题目列出来源批次、所选执行编号和结果。

每题的 `repair_logs/<task_id>/` 收录方法日志、因果归因与干预记录、请求事件、审计摘要和适配器输出。28 题记录为 `no_causal_steps`，只有 lab-unit-harmonization、seismic-phase-picking、software-dependency-audit 三题有反事实修复内容。请求事件也包括错误和恢复，不能按行数统计付费调用。

日志已脱敏，省略凭据、私有环境信息、内部推理与隐藏评分内容。两道安全相关任务只保留过程元数据。原有单步回放收据仍在 `causalflow/`。
