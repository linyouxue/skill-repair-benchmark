# 隔离的 SkillHone 异常尝试

以下两条原始异常尝试不进入最终 12 次统计，仅保留原始来源轨迹、结果行、隔离原因与替换映射。旧 ID、0 分原件和异常记录永久保留来源，不覆盖正式槽位记录。

- [`original_group_01_run_02/`](original_group_01_run_02/isolation.json)：原 `group_01` 第 2 次（`syzsh20-g01-rep02`，会话 `joint__syzsh20-g01-rep02`），模型只预告下一步后提前结束，0/129；正式替换为 [`evaluation/results/methods/skillhone-gpt5.2/group_01/run_02/`](../../../../evaluation/results/methods/skillhone-gpt5.2/group_01/run_02/run.json)（同一槽位补跑，用满 60 步未提交，正常预算耗尽 0/129，保留）。
- [`original_group_03_run_02/`](original_group_03_run_02/isolation.json)：原 `group_03` 第 2 次（`syzsh20-g03-rep02`，会话 `joint__syzsh20-g03-rep02`），模型输出纯文本工具调用后提前结束，0/129；正式替换为 [`evaluation/results/methods/skillhone-gpt5.2/group_03/run_02/`](../../../../evaluation/results/methods/skillhone-gpt5.2/group_03/run_02/run.json)（54 步结构化结束并交齐六份文件，111/129）。

每个目录包含 [`isolation.json`](original_group_01_run_02/isolation.json) 与 `run/` 原始运行证据（`benchmark_result.json`、`config.json`、`executor_request.json`、`result.json`、`timing.json`、`results.jsonl.xz`、`trajectory/`、`verifier/`）；`results.jsonl.xz` 与 LLM 轨迹均为无损压缩。可机读索引见 [index.json](index.json)。
