# MMG2Skill / GPT-5.2 xhigh · Controlled22

[实验结果](FINAL_RESULTS.md) · [逐轮修复索引](evidence/repairs/rounds.csv) · [日志说明](evidence/repairs/FORMAT.md)

[公开执行归档](https://huggingface.co/datasets/linyouxue07/SkillRepairBench/tree/main/controlled22/mmg2skill-gpt5.2-xhigh) · [缺失及不完整记录](archive-gaps.md)

成绩表分列原执行与复测入口。复测不改变修复时使用的反馈或最终选版。公开副本移除凭据、私密推理、环境秘密和隐藏评分内容。

本批 22 条输入共 69 个修复轮，末轮满分 12 条。此次补充修复过程，成绩不变。
每轮保留实际使用的反馈、轨迹观测、Analyzer 和 Refiner 的可用请求与回复、
候选差异及测试状态。预算耗尽、输出截断、缺失回复和保留原候选的情况均单列。

以 [D3 第 2 轮](evidence/repairs/location-data-to-d3/round-2/) 为例，原执行得 0 分，
第 3 轮使用了这份反馈。北大对第 2 轮同一候选的后续重评得 1 分。
[重评索引](evidence/pku-frozen-slot-retest-index.json) 包含 20 个修复轮和 2 条 R0，
均未增加修复轮次。原始会话留在实验机，公开日志已过滤凭据、私有路径和内部推理。
