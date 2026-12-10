# 训练轨迹 · group_00 光驱

本包收录 GPT-5.2（xhigh）在 `linux-iface-official-group_00-cdrom` 上的评分前作答记录。先读[实际题面](task_prompt.md)，再读[逐步对话与工具观察](records/transcript.md)。模型运行正常结束并交付两份文件。[运行索引](index.json) · [交付文件清单](outputs/submission_manifest.json)

| 轨迹 | 内容 |
|---|---|
| [ATIF](records/atif.public.json.xz) | 39 步，包含题面、模型公开回复、工具调用和观察 |
| [ACP](records/acp_trajectory.public.jsonl.xz) | 43 个会话事件，保留原顺序 |
| [LLM](records/llm_trajectory.public.jsonl.xz) | 28 次模型请求及响应的公开摘录 |

轨迹保留可公开的原文，删节处以标记表示。真实内核模糊测试目标描述与生成命令、内部推理和私有请求信息已省略。包内不含 verifier 的诊断或评分文件。模型在题面中看见的评分规则属于原始输入。
