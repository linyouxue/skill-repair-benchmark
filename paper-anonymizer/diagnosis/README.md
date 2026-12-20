# 历史失败诊断材料

GPT-5.2 使用两份原 Skill 完成三篇训练论文，重评得 **132/155（85.16%）**。遮盖通过 68/90，正文保留通过 61/62，元数据通过 3/3。第 24 步正常结束。显式 Skill 调用数为 0，两份完整正文均已预载。

核对三次 train 提交后，选取第 2 次 `paper-nb1217-train-r02-a01`。该次在两篇论文中按整页跳过参考文献起始页，漏掉标题上方的作者姓名。普通参考文献条目允许保留。诊断包对应同一次运行，允许反馈使用本版评分器的结果。

| 材料 | 位置 |
|---|---|
| 当时的题面、原输入与原 Skill | [题面](task_prompt.md)、[三篇原始 PDF 和 Dockerfile](inputs/)、[Skill bundle](../environment/skills/) |
| 同次匿名稿 | [三篇实际提交 PDF](outputs/redacted/) · [原稿与匿名稿逐页对照](pdf_evidence/manifest.json) |
| 完整失败轨迹 | [ATIF](records/atif.json)、[ACP 事件](records/acp_trajectory.jsonl)、[LLM 轨迹](records/llm_trajectory.jsonl) |
| 允许反馈 | [逐项测试名称和对错](outputs/allowed_feedback.json) |
| 原运行索引 | [index.json](index.json) |
