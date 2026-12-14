# MMG2Skill / GPT-5.2 xhigh · Controlled22

[实验结果](FINAL_RESULTS.md) · [逐轮修复索引](evidence/repairs/rounds.csv) · [日志说明](evidence/repairs/FORMAT.md)

[GitHub 逐次执行与选版](evidence/executions/) · [缺失及不完整记录](archive-gaps.md)

归档覆盖 69 个修复轮、15 次单独执行的 R0、22 次北大复测和 3 次被替换的历史执行。另有 7 条 R0 引用已有记录。每个条件的 selection.json 记录选中的运行编号、候选、分数与选版依据。复测不改变后续轮次采用的反馈或最终选版，末轮满分仍为 12/22。公开轨迹移除凭据、私密推理、环境秘密和隐藏评分内容，完整工作区留在实验机。

本批 22 条输入共 69 个修复轮，末轮满分 12 条。此次补充修复过程，成绩不变。
每轮保留实际使用的反馈、轨迹观测、Analyzer 和 Refiner 的可用请求与回复、
候选差异及测试状态。预算耗尽、输出截断、缺失回复和保留原候选的情况均单列。

以 [D3 第 2 轮](evidence/repairs/location-data-to-d3/round-2/) 为例，原执行得 0 分，
第 3 轮使用了这份反馈。北大对第 2 轮同一候选的后续重评得 1 分。
[重评索引](evidence/pku-frozen-slot-retest-index.json) 包含 20 个修复轮和 2 条 R0，
均未增加修复轮次。原始会话留在实验机，公开日志已过滤凭据、私有路径和内部推理。
