# GPT‑5.2 31 题基础实验：中间过程补档索引

本补档把已公布的同次运行串联为：原包 → 每轮候选/诊断/差异 → 实际加载清单 → 完整轨迹/原始评分 → 最终选版。只新增索引和由原件计算的 diff，不调用模型、不重跑、不改分。正式原始包固定到 commit `73769f72a0ab5e65e61218b1277f6fee1387bf59`；其目录树为 `7b79c14be7e8d4ac8958e7fa2d9e6916e96ba9f8`。

## 从哪里开始

- [31 题机器索引](task_process_index.json) / [CSV](task_process_index.csv)。
- [全部已发布历史轮次分数](round_scores.csv)：包含本轮选定来源及已被取代的早期来源，不把后者重复计作新的31题成绩。
- 每题 `selection.json` 区分保留候选和退回原包；`rounds.json` 列出每个真实 gate attempt 的原始分数与诊断位置；每轮 diff.patch 由起始包与保存的候选逐字节比较生成。
- `loaded_skill.json` 记录请求/配置/观察到的 bundle SHA、逐文件 SHA‑256，以及启动原生 Skill catalog / 显式 SKILL_FILE 注入的原始行号和内容哈希。Excel 的两个 Skill 以完整正文预载，逐字节核对预载正文与运行快照；不能只因原生 catalog 不列它们就判为未加载。旧基线的代理 LLM 请求未保存系统上下文时，回溯同次 ACP 的启动 System Prompt，而非据此判为没加载。原始基线未重复上传 inputs 时，使用正式 before_skill 与记录的预期/观察哈希对齐，不声称拥有缺失的原始输入快照。
- [原始基线与公开归档的同次运行核对](baseline_public_join.json)：逐题比较请求、配置、结果、ACP 和 LLM 原件的 Git blob 哈希，不仅按题名拼接。
- [执行证据门控](artifact_gate.json) 使用仓库 benchflow-experiment-review 的原 validator；严格门控不通过的记录单列，不因此重写历史成绩。

## 当前结论及缺口

31 题原成绩仍为 10 通过、21 未通过。21 题最终采用修复候选，10 题两轮回退后采用原始基线；本表没有“原包首跑通过、0轮候选”的题。所选运行硬门控通过 31/31；实际用包哈希对应通过 31/31；启动任务 Skill 正文/目录对应通过 31/31，最终 best_skill 与真正选定运行用包对应31/31。原始基线31题的5类核心文件与公开同次运行逐字节核对155/155一致。

这31个所选运行均没有留存完整的最终 /app 工作区导出。`outputs.json` 明确列出评分器留存的文件，例如 PPTX、XLSX、截图或诊断；这些文件的身份按原始位置标注，不把截图当完整网页程序。`program_steps.json` 只指向真实 ACP 工具调用的行号和事件哈希；它不是重新生成的交付文件。[缺失清单](missing_deliverables.json) 保留各题最终工作区缺口，不能据此宣称全部最终交付已补齐。

通知优先的九题均在下表中标识于 JSON/CSV 的 priority_in_notification 字段。无需复制正式包已公开的原件；链接统一携带固定 commit 和同一 run ID。

| 任务 | 选定结果分数 | 最终选用 | 实际修复轮数 | 选版 | 加载证据 | 交付/程序 |
|---|---:|---|---:|---|---|---|
| dialogue-parser | 1.0 | 修复候选 | 1 | [选版](tasks/dialogue-parser/selection.json) | [实际加载](tasks/dialogue-parser/loaded_skill.json) | [交付/程序线索](tasks/dialogue-parser/outputs.json) |
| exoplanet-detection-period | 1.0 | 修复候选 | 1 | [选版](tasks/exoplanet-detection-period/selection.json) | [实际加载](tasks/exoplanet-detection-period/loaded_skill.json) | [交付/程序线索](tasks/exoplanet-detection-period/outputs.json) |
| python-scala-translation | 1.0 | 修复候选 | 2 | [选版](tasks/python-scala-translation/selection.json) | [实际加载](tasks/python-scala-translation/loaded_skill.json) | [交付/程序线索](tasks/python-scala-translation/outputs.json) |
| sec-financial-report | 1.0 | 修复候选 | 1 | [选版](tasks/sec-financial-report/selection.json) | [实际加载](tasks/sec-financial-report/loaded_skill.json) | [交付/程序线索](tasks/sec-financial-report/outputs.json) |
| software-dependency-audit | 1.0 | 修复候选 | 1 | [选版](tasks/software-dependency-audit/selection.json) | [实际加载](tasks/software-dependency-audit/loaded_skill.json) | [交付/程序线索](tasks/software-dependency-audit/outputs.json) |
| video-silence-remover | 0.0 | 原包回退 | 2 | [选版](tasks/video-silence-remover/selection.json) | [实际加载](tasks/video-silence-remover/loaded_skill.json) | [交付/程序线索](tasks/video-silence-remover/outputs.json) |
| lab-unit-harmonization | 0.833 | 修复候选 | 2 | [选版](tasks/lab-unit-harmonization/selection.json) | [实际加载](tasks/lab-unit-harmonization/loaded_skill.json) | [交付/程序线索](tasks/lab-unit-harmonization/outputs.json) |
| data-to-d3 | 1.0 | 修复候选 | 2 | [选版](tasks/data-to-d3/selection.json) | [实际加载](tasks/data-to-d3/loaded_skill.json) | [交付/程序线索](tasks/data-to-d3/outputs.json) |
| dynamic-object-aware-egomotion | 0.0 | 原包回退 | 2 | [选版](tasks/dynamic-object-aware-egomotion/selection.json) | [实际加载](tasks/dynamic-object-aware-egomotion/loaded_skill.json) | [交付/程序线索](tasks/dynamic-object-aware-egomotion/outputs.json) |
| multilingual-video-dubbing | 0.0 | 原包回退 | 2 | [选版](tasks/multilingual-video-dubbing/selection.json) | [实际加载](tasks/multilingual-video-dubbing/loaded_skill.json) | [交付/程序线索](tasks/multilingual-video-dubbing/outputs.json) |
| enterprise-information-search | 0.0 | 原包回退 | 2 | [选版](tasks/enterprise-information-search/selection.json) | [实际加载](tasks/enterprise-information-search/loaded_skill.json) | [交付/程序线索](tasks/enterprise-information-search/outputs.json) |
| reserves-at-risk-calc | 0.0 | 原包回退 | 2 | [选版](tasks/reserves-at-risk-calc/selection.json) | [实际加载](tasks/reserves-at-risk-calc/loaded_skill.json) | [交付/程序线索](tasks/reserves-at-risk-calc/outputs.json) |
| fix-druid-loophole-cve | 0.0 | 原包回退 | 2 | [选版](tasks/fix-druid-loophole-cve/selection.json) | [实际加载](tasks/fix-druid-loophole-cve/loaded_skill.json) | [交付/程序线索](tasks/fix-druid-loophole-cve/outputs.json) |
| flink-query | 0.0 | 原包回退 | 2 | [选版](tasks/flink-query/selection.json) | [实际加载](tasks/flink-query/loaded_skill.json) | [交付/程序线索](tasks/flink-query/outputs.json) |
| azure-bgp-oscillation-route-leak | 1.0 | 修复候选 | 1 | [选版](tasks/azure-bgp-oscillation-route-leak/selection.json) | [实际加载](tasks/azure-bgp-oscillation-route-leak/loaded_skill.json) | [交付/程序线索](tasks/azure-bgp-oscillation-route-leak/outputs.json) |
| bike-rebalance | 0.0 | 修复候选 | 2 | [选版](tasks/bike-rebalance/selection.json) | [实际加载](tasks/bike-rebalance/loaded_skill.json) | [交付/程序线索](tasks/bike-rebalance/outputs.json) |
| energy-market-pricing | 0.0 | 修复候选 | 2 | [选版](tasks/energy-market-pricing/selection.json) | [实际加载](tasks/energy-market-pricing/loaded_skill.json) | [交付/程序线索](tasks/energy-market-pricing/outputs.json) |
| seismic-phase-picking | 0.0 | 原包回退 | 2 | [选版](tasks/seismic-phase-picking/selection.json) | [实际加载](tasks/seismic-phase-picking/loaded_skill.json) | [交付/程序线索](tasks/seismic-phase-picking/outputs.json) |
| exceltable-in-ppt | 1.0 | 修复候选 | 2 | [选版](tasks/exceltable-in-ppt/selection.json) | [实际加载](tasks/exceltable-in-ppt/loaded_skill.json) | [交付/程序线索](tasks/exceltable-in-ppt/outputs.json) |
| paper-anonymizer | 0.0 | 修复候选 | 2 | [选版](tasks/paper-anonymizer/selection.json) | [实际加载](tasks/paper-anonymizer/loaded_skill.json) | [交付/程序线索](tasks/paper-anonymizer/outputs.json) |
| fix-build-agentops | 0.0 | 原包回退 | 2 | [选版](tasks/fix-build-agentops/selection.json) | [实际加载](tasks/fix-build-agentops/loaded_skill.json) | [交付/程序线索](tasks/fix-build-agentops/outputs.json) |
| energy-unit-commitment | 0.0 | 修复候选 | 2 | [选版](tasks/energy-unit-commitment/selection.json) | [实际加载](tasks/energy-unit-commitment/loaded_skill.json) | [交付/程序线索](tasks/energy-unit-commitment/outputs.json) |
| simpo-code-reproduction | 0.0 | 修复候选 | 2 | [选版](tasks/simpo-code-reproduction/selection.json) | [实际加载](tasks/simpo-code-reproduction/loaded_skill.json) | [交付/程序线索](tasks/simpo-code-reproduction/outputs.json) |
| manufacturing-equipment-maintenance | 1.0 | 修复候选 | 1 | [选版](tasks/manufacturing-equipment-maintenance/selection.json) | [实际加载](tasks/manufacturing-equipment-maintenance/loaded_skill.json) | [交付/程序线索](tasks/manufacturing-equipment-maintenance/outputs.json) |
| pddl-airport-planning | 1.0 | 修复候选 | 1 | [选版](tasks/pddl-airport-planning/selection.json) | [实际加载](tasks/pddl-airport-planning/loaded_skill.json) | [交付/程序线索](tasks/pddl-airport-planning/outputs.json) |
| organize-messy-files | 0.0 | 修复候选 | 2 | [选版](tasks/organize-messy-files/selection.json) | [实际加载](tasks/organize-messy-files/loaded_skill.json) | [交付/程序线索](tasks/organize-messy-files/outputs.json) |
| syzkaller-ppdev-syzlang | 0.0 | 修复候选 | 2 | [选版](tasks/syzkaller-ppdev-syzlang/selection.json) | [实际加载](tasks/syzkaller-ppdev-syzlang/loaded_skill.json) | [交付/程序线索](tasks/syzkaller-ppdev-syzlang/outputs.json) |
| drone-planning-control | 0.2 | 修复候选 | 2 | [选版](tasks/drone-planning-control/selection.json) | [实际加载](tasks/drone-planning-control/loaded_skill.json) | [交付/程序线索](tasks/drone-planning-control/outputs.json) |
| fix-build-google-auto | 0.0 | 修复候选 | 2 | [选版](tasks/fix-build-google-auto/selection.json) | [实际加载](tasks/fix-build-google-auto/loaded_skill.json) | [交付/程序线索](tasks/fix-build-google-auto/outputs.json) |
| shock-analysis-supply | 0.0 | 修复候选 | 2 | [选版](tasks/shock-analysis-supply/selection.json) | [实际加载](tasks/shock-analysis-supply/loaded_skill.json) | [交付/程序线索](tasks/shock-analysis-supply/outputs.json) |
| jpg-ocr-stat | 0.0 | 原包回退 | 2 | [选版](tasks/jpg-ocr-stat/selection.json) | [实际加载](tasks/jpg-ocr-stat/loaded_skill.json) | [交付/程序线索](tasks/jpg-ocr-stat/outputs.json) |

## 历史同名批次的边界

[legacy_model_provenance.json](legacy_model_provenance.json) 单独登记旧 `SkillOpt-adapted-gpt52-n3L4R2-v25`：元数据实际为 GPT‑5.5 修复和执行，run ID 为 `skillsbench87-gpt52-skillopt-n3L4R2-20260920T130308Z`。它不加入当前31题，也不因题名相同就套用20261017批次的运行、交付或用包证据。
