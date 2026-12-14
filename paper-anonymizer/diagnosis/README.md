# 历史失败诊断材料

GPT-5.2 使用两份原 Skill 完成三篇训练论文，得 **217/247（87.85%）**。遮盖通过 155/182，正文保留通过 59/62，元数据通过 3/3。第 60 步达到预算上限。显式 Skill 调用数为 0，两份完整正文均已预载。

本次发布改用训练集三次中覆盖重复失分项最多的运行。重复失分项指同一计分项至少两次未通过。三次分别覆盖 12、22、24 项，共有 25 项重复失分。按此规则选取 `paper-sem1213-train-r03-a02`。该规则在看过成绩后确定，计算只用 train。下列原稿、匿名稿、轨迹和允许反馈均对应这次运行。

| 材料 | 位置 |
|---|---|
| 当时的题面、原输入与原 Skill | [题面](task_prompt.md)、[三篇原始 PDF 和 Dockerfile](inputs/)、[Skill bundle](../environment/skills/) |
| 同次匿名稿 | [三篇实际提交 PDF](outputs/redacted/) · [原稿与匿名稿逐页对照](pdf_evidence/manifest.json) |
| 完整失败轨迹 | [ATIF](records/atif.json)、[ACP 事件](records/acp_trajectory.jsonl)、[LLM 轨迹](records/llm_trajectory.jsonl) |
| 允许反馈 | [逐项测试名称和对错](outputs/allowed_feedback.json) |
| 原运行索引 | [index.json](index.json) |
