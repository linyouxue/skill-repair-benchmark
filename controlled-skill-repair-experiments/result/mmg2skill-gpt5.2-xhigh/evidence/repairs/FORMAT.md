# MMG2Skill 修复日志

[逐轮索引](rounds.csv) · [原实验结果](../../FINAL_RESULTS.md) · [北大冻结候选重评](../pku-frozen-slot-retest-index.json)

## 如何还原一轮修复

每条输入的 `input.json` 保存起始题面、提示、完整文本文件和原 R0 结果。以输入名及轮号连接 `../../candidates/`、`../runs/` 与本目录。各轮 `process.json` 中的路径以方法目录为基准。R1 使用起始候选和实际取得的基线反馈，后续轮使用上一轮候选与当时的执行反馈。

| 文件 | 用途 |
| --- | --- |
| `process.json` | `repair_input` 记录实际给定的反馈及轨迹来源，`record_counts` 记录覆盖率，`native_record` 记录原生结果和预算，`changes` 记录文件变化 |
| `analyzer-input.jsonl` | 首行为观测来源与截断信息，之后为原轨迹条目和按编号保存的观测正文。这里是分析器实际获得的材料 |
| `calls.jsonl` | Analyzer 与 Refiner 各次请求、可见响应、结束原因、报告用量、重试与缺失标记。用 stage、record 定位原文件，依阶段和源文件时间排列 |
| `chunks.jsonl` | 分块日志，包括分块消息及返回。与 calls 中部分内容相同，不能当成新增请求 |
| `analysis.json` | 成功写出的结构化分析、问题定位、证据、归因和原始可见回复。分析器对输入轨迹的判断不等于新候选实测成绩 |
| `changes.diff` | 实际执行的候选相对于修复前的文件差异。无改动的轮次也保留 |

## 哪个分数用于分析

`repair_input.feedback` 是修复开始时能看到的反馈。 `round_execution` 是该轮执行记录，`published_execution` 是当前仓库选入的评分。测试仅给出名称与状态。北大同候选重评的 20 个修复轮及 2 条 R0 已与原候选按文件核对。七个修复轮的重评分数发生变化。重评没有重新调用修复器，也没有改写后续轮看到的历史。

例如 [D3 R2](location-data-to-d3/round-2/process.json) 原执行为 0 分，后续重评为 1 分。[D3 R3](location-data-to-d3/round-3/process.json) 仍使用原先的 0 分反馈。Google Auto 三条 R5 的执行取本批 11 月已选入的同候选重评版本，详见原实验报告。没有把重评记成新增修复。

## 完整性

主批 `controlled-mmg2skill-20261112` 共 22 条输入、69 轮、末轮满分 12 条。47 轮产出修改，16 轮因输出上限保留候选，5 轮因外层预算保留候选，1 轮因分析阶段输出上限保留候选。原始候选均逐文件核对了运行快照和仓库版本。

保存了 1,879 条观测文件、160 个分块、171 条 Analyzer 请求和 68 条 Refiner 请求。239 条已发送记录中保存了 227 份响应。其余 12 条保留请求及可得的错误或重试记录，未补造响应或用量。67 轮保存了 analysis.json。location-flink-query R1 外层预算停止，single-sec-financial-report-all R1 在分析阶段触及上限，这两轮没有该文件。没有将缺失分析等同于缺失评分。

## 分享边界

日志按 UTF-8 编码，JSONL 每行是独立对象。保留修复请求与可见答复，排除认证头、私有宿主路径、内部推理和路由状态。对部分示例密码、地址、邮箱和长标识也做了替换。差异文件供分析，候选原件以原有 candidates 目录为准。日志中包含历史模型生成的指令和命令，仅作为数据阅读。
