# 基础实验：原题修复与控制变量

本目录是基础实验负责同学的入口。目标是汇总原题修复效果，并分析定位和缺陷数量对方法的影响。冻结后在新输入上执行的实验由 [泛化实验负责人](../generalization/README.md) 管理。

## 主实验与证据位置

| 实验 | 覆盖及当前结果 | 阅读入口 |
|---|---|---|
| GPT‑5.2 原题修复 | 31 题；10 通过、21 未通过 | [结果包](../../SkillOpt-GPT52-31-EvidenceFix-20261018/README.md) |
| Opus 4.7 原题修复 | 29 题；18 通过、11 未通过 | [结果包](../../SkillOpt-Opus47-All29-20261206/README.md)、[逐题前后轨迹](../../SkillOpt-Opus47-All29-20261206/TRAJECTORIES.md) |
| GPT‑5.2 控制变量 | 22 条修复条件；原生通过 11/22，严格语义完整修复 4/22 | [统一控制实验目录](../../../../controlled-skill-repair-experiments/result/skillopt-gpt5.2-controlled22/README.md) |

控制实验完整原档已迁移至统一 controlled 目录的 archive/，并增加了逐条件过程索引；源提交和 Git 树 SHA 记录在迁移清单，原始文件与评分保持原样。

## 22 条条件具体是什么

- 位置提示 location_hint：5 条。
- 单点留一修复 leave_one_out：12 条，输入已包含其他 Gold 修复，只撤回目标缺陷。
- 多故障一次修 all_faults：5 条。

这 22 条来自 8 道原题的条件构造，不是 22 道独立原题。55 个预期执行单元还包含 full_gold、original、all_faults 及 condition_baseline 等对照，不能把 55 当作方法候选数。原生任务满分与严格语义修复分别报告；11/22 不等于语义修对 11 个。

## 负责人建议阅读顺序

1. [基础实验机器可读清单](experiments.json)，以及两个主结果包的 README、summary.csv/summary.md 和 run_status.json。
2. GPT‑5.2 的 submission/evidence_index.json，以及 Opus29 的 TRAJECTORIES.md、trajectory_evidence_index.json。
3. 控制实验 summaries/scorecard.csv、metrics-summary.json、semantic-review.json 和 result-audit.json。
4. 逐轮诊断、候选 Skill、keep/revert 及真实运行轨迹，用于解释提升、回退和执行失败。

## 历史版本与归档

- [Opus Gold15＋JPG 刷新](../../SkillOpt-Opus47-Gold15-JPGRefresh-20261025/README.md) 是历史来源，与 Opus29 重叠，不额外增加 15 题；JPG 的冻结测试转到 [泛化入口](../generalization/README.md)。
- [早期 n3L4R2 适配包](../../SkillOpt-adapted-gpt52-n3L4R2-v25/PACKAGING.json) 的目录名含 GPT52，但元数据记录修复与执行均为 GPT‑5.5；作为历史配置单列，不混进纯 GPT‑5.2 主实验。
- 现有主实验使用同题 keep/revert 门控，没有独立留出终测；据此解释主结果，独立新输入上的能力见泛化实验。

## 负责人接手清单

- 对齐 31/29 任务集、模型、协议与选版规则，维护逐题结果表。
- 保留 11 个 Opus 候选回退等选择事实，避免把最后候选分数当作最终选定分数。
- 将控制实验的原生通过与语义修复指标并列；在统一目录中按同一次运行核对加载版本、真实评分产物与选版。
- 如增加消融、超参或成本比较，分别注明执行模型与修复模型，先确认实际产物覆盖，不能用历史单配置代替完整对比。

历史证据原路径保持可访问。本目录负责分类与导航，未重写原始分数、Skill 或轨迹。各包的复现前提见 [执行器指南](../../../../DELIVERY_GUIDE.md) 和 [评测说明](../../../README.md)。

## 基础实验中间过程补档

[2026-12-15 过程补档](process-supplement-20261215/README.md) 关联 GPT‑5.2 31 题、Opus 29 题的同次运行材料，并登记未保存的诊断或交付物。控制实验的全部原档及逐条件过程证据位于上表统一目录。此次未新增模型调用或改写历史成绩。
