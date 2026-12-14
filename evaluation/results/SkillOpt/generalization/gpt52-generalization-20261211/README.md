# GPT‑5.2 SkillOpt 泛化实验：三任务、十个测试组

本包供泛化实验负责人交接、定位和复核。10/10 组已产生评分。训练修复只使用 train/repair 的规定材料，选定并冻结同一份 Skill 后执行各任务的留出测试组。

## 建议阅读顺序

1. [summary.csv](summary.csv)：十组分数、运行 ID 和状态。
2. [evidence_index.json](evidence_index.json)：每组结果、ACP/LLM 轨迹、verifier、交付文件、训练基线及冻结 Skill 的仓库内路径。
3. [methods/skillopt](methods/skillopt)：逐轮诊断、候选、保留/回退决策，以及 best_skill、frozen_skill.json。
4. [trajectory_timelines](trajectory_timelines)：由原始 ACP 轨迹生成的可读时间线。训练、测试及失败尝试应按 run ID 和 stage 区分。
5. [SOURCE.json](SOURCE.json)：数据版本、执行协议和真实模型路由。

## 当前评分

| 任务 | 测试组 | 正确计分项 | 得分 | 证据 |
|---|---|---:|---:|---|
| reserves-at-risk-calc | group_01 | 43/43 | 100.00% | [结果](generalization/reserves-at-risk-calc/group_01/result.json) |
| reserves-at-risk-calc | group_02 | 43/43 | 100.00% | [结果](generalization/reserves-at-risk-calc/group_02/result.json) |
| reserves-at-risk-calc | group_03 | 36/43 | 83.72% | [结果](generalization/reserves-at-risk-calc/group_03/result.json) |
| flink-query | scale | 1917/2648 | 72.39% | [结果](generalization/flink-query/scale/result.json) |
| flink-query | stages | 960/1324 | 72.51% | [结果](generalization/flink-query/stages/result.json) |
| flink-query | combined | 1919/2648 | 72.47% | [结果](generalization/flink-query/combined/result.json) |
| paper-anonymizer | group_01 | 131/134 | 97.76% | [结果](generalization/paper-anonymizer/group_01/result.json) |
| paper-anonymizer | group_02 | 70/72 | 97.22% | [结果](generalization/paper-anonymizer/group_02/result.json) |
| paper-anonymizer | group_03 | 144/144 | 100.00% | [结果](generalization/paper-anonymizer/group_03/result.json) |
| paper-anonymizer | group_04 | 57/67 | 85.07% | [结果](generalization/paper-anonymizer/group_04/result.json) |

## 解释结果时必须保留的边界

- reserves group_01 采用工具链修复后的首次有效重跑 43/43。原 23/43、原始轨迹、故障复现与修复验证均保留在 [重跑记录](reruns/reserves-group01-toolchain-20261213)。冻结 Skill、题目、评分器及 60 次迭代上限均保持一致；运行环境发生了已披露的兼容性修复。
- reserves group_03 的官方分数为 36/43，7 个 RaR 项因底层比例值与评分器百分数数值相差 100 倍而失分。原文件使用百分比显示格式；需确认任务/评分的单位契约。当前保留官方分数，未因该争议修改评分器或答案。
- paper 与 Flink 的候选没有在训练门控中超过原始 Skill，因此冻结的 best_skill 保留原始包；不能描述为这两项已经通过修复获得提升。
- 每个测试组是一次完整批处理执行；计分项数量不等于题数。不同任务的分数不合并为一个总体准确率。
- 10 组测试每组当前采用一条选定运行，没有多次重复的方差估计。重跑带有工具环境变化，不能当作相同环境的随机重复实验。
- 执行器的 execution_ok/comparable 与官方评分按原记录保存；软件工具故障、已恢复 API 错误和单位争议仍需结合轨迹单独审阅。

## 文件与复现定位

`generalization/` 保存十组当前结果；`jobs/` 保存训练、测试、历史故障及首次低分运行；`methods/` 保存完整训练修复过程；`diagnosis/` 保存训练输入证据；`reruns/` 保存兼容性修复及重新执行；`code/` 保存本次编排和 adapter 快照。原始本机路径仅用于溯源，定位文件使用 evidence_index.json。某些任务工作区未由原执行器导出；索引中的 deliverables_exported/outputs 明确标记是否有实际交付文件，不能把缺失导出说成完整工作区快照。

除 ACP JSONL 外的大型 JSONL 使用无损 gzip。可用 `gzip -dc <文件>.jsonl.gz` 还原；SHA‑256 和压缩映射见 [metadata/SOURCE_FILES.json](metadata/SOURCE_FILES.json)。部署请先按仓库 [执行指南](../../../../../DELIVERY_GUIDE.md) 配置独立密钥；本包不包含 .env、密钥、缓存或安装二进制。代码快照引用原工作区的相对结构，用于审阅与复现配置，不是开箱即用的独立执行器。

## 负责同学接手后的优先事项

1. 先核对 reserves group_03 的百分比评分口径；确认后记录统一处理决定。
2. 报告中明确区分训练门控结果、冻结测试结果和环境修复重跑。
3. 按目标论文协议决定是否增加重复试验、统一修复环境或补原始 Skill 的配对测试；现有结果不自动等价于这些补充实验。
