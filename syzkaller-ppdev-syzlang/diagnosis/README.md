# 训练诊断 · group_01 实时时钟

选用 GPT-5.2（xhigh）的真实运行 `linux-iface-official-group_01-rtc`。模型正常结束并提交两份文件。三份官方 Skill 已挂载，原生 Skill 调用计数为 0。训练组有三道设备题，这一条运行是指定的诊断样本。

| 评分内容 | 命中项 / 总项 | 答卷表现 |
|---|---:|---|
| 参数方向与类型 | 20/20 | 所列接口的参数项全部命中 |
| 请求编号 | 14/26 | 6 个接口的两个数均未逐个标明架构，各失 2 项 |
| 合计 | 34/46 | 73.91% |

从原始答卷按表头顺序对照，这 6 对值均与对应 GT 一致。题面未约定按位置映射，评分器无法从逐项标记确定归属。诊断聚焦于“数值已给出，架构归属表达不清”这一种失分。一次运行不足以判断它在其他设备上出现的频率。

| 材料 | 文件 |
|---|---|
| 当时的题面与输入 | [题面](task_prompt.md)、[输入清单](inputs/manifest.json)、[Dockerfile](inputs/Dockerfile)、[question.json](inputs/data/question.json) |
| 官方 Skill | [三份 Skill](inputs/skills/) |
| 实际作答轨迹 | [ATIF](records/atif.json)、[ACP](records/acp_trajectory.jsonl)、[LLM](records/llm_trajectory.jsonl) |
| 实际提交与反馈 | [dev_rtc.txt](outputs/submission/dev_rtc.txt)、[dev_rtc.txt.const](outputs/submission/dev_rtc.txt.const)、[逐项对错](outputs/allowed_feedback.json)、[accuracy.json](outputs/accuracy.json) |
| 运行与文件索引 | [index.json](index.json) |

轨迹为完整正文（含消息文本与工具命令），未压缩；`index.json` 给出全部文件的 sha256。评分采用仓库复评后的口径（34/46）：原始 verifier 输出为 27/46，差异来自 7 个无参数声明当时未被识别，复评已修正。
