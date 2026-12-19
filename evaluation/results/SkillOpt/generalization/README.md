# 泛化实验：冻结 Skill 后的新输入测试

本目录供泛化实验负责同学快速定位实验设计、成绩和证据。训练阶段只使用规定训练材料；选定版本后冻结 Skill，再处理测试组。基础原题与控制变量实验见 [基础实验](../basic/README.md)。

## 实验清单

| 实验包 | 模型 | 测试范围 | 状态与入口 |
|---|---|---|---|
| JPG 小票识别 | Opus 4.7 | 原题 3 次、group_02 冻结测试 3 次 | [已在 main 的结果包](../../../../jpg-ocr-stat/result/skillopt__opus47-tatu-r2-image-aware/README.md) |
| 黄金储备风险计算 | GPT‑5.2 | group_01、02、03，3 组 | [本轮统一结果包](gpt52-generalization-20261211/README.md) |
| Flink 查询 | GPT‑5.2 | scale、stages、combined，3 组 | [本轮统一结果包](gpt52-generalization-20261211/README.md) |
| 论文匿名化 | GPT‑5.2 | group_01、02、03、04，4 组 | [本轮统一结果包](gpt52-generalization-20261211/README.md) |

三任务合计 10 个测试组；这是三个批处理任务的数据划分数量，各组有自己的计分项。JPG 为另一套 Opus 实验，不包含在这 10 组中。JPG 的 65 次迭代预算与本轮 GPT‑5.2 的 60 次预算不同，分开汇报。JPG group_02 的替换运行已在 [PR #54](https://github.com/linyouxue/skill-repair-benchmark/pull/54) 披露。

## 负责人从这几个文件开始

1. [十组逐项结果表](gpt52-generalization-20261211/summary.csv)。
2. [证据导航](gpt52-generalization-20261211/evidence_index.json)：能直接在仓库里定位每组结果、输出、轨迹及训练选版来源。
3. [训练修复与冻结包](gpt52-generalization-20261211/methods/skillopt)。
4. [可读轨迹时间线](gpt52-generalization-20261211/trajectory_timelines)。
5. [reserves 第一组工具修复重跑](gpt52-generalization-20261211/reruns/reserves-group01-toolchain-20261213)：含原始 23/43 与修复后 43/43 的完整溯源。

## 目前需要优先复核

- reserves group_03 的 36/43 涉及百分比存储与评分数值口径；先核查单位契约，保留官方分数和原文件。
- reserves group_01 是更改工具环境后的复跑；其他组的环境条件与重跑情况必须逐项披露。
- paper、Flink 在训练门控后保留的是原始 Skill；这些测试衡量冻结选定包的表现，不自动证明修复产生增益。
- 三任务十组目前没有各组多次重复的方差估计，也没有新补原始 Skill 的完整配对终测；按后续论文协议决定补充范围。

泛化负责人维护：数据组划分、训练/测试隔离、冻结版本、逐组得分、环境与重复运行记录。主实验通过率及 22 条控制条件由基础实验负责人维护。
