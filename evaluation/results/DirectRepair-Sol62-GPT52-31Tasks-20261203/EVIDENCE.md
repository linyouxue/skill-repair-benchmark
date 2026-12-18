# 补充原始实验记录（2026-12-18）

北大服务器的 31 个 Sol 修复会话和 39 次已发布的 GPT‑5.2 执行均找到了原始记录。以下文件按现有 scores.json 中的运行编号提取，主轮为 11/31 严格通过，原有 7 次纯文字早停复测和 1 次 Druid 独立复核均保留。

## 评分前交付文件

每次执行的 `artifacts/pre-verifier-files/` 保存从该次评分前工作区原归档直接提取的程序及交付文件，`artifacts/pre-verifier-index.json` 记录归档位置、文件原路径和字节数。共覆盖 39 个归档、332 个直接提取文件。任务数据、虚拟环境、框架缓存和 Git 对象等体积较大的输入仍在北大原归档。文件整理任务的完整文件路径和大小清单保留在索引中，实际 100 份 PDF、2 份 DOCX、1 份 PPTX 是原输入文件，其归档仍在北大；复测产生的 manifest.tsv 与两轮 verifier 的 file_structure.json 可核对移动后的结构。存在空交付、未达指定路径的执行或仅部分产物时，索引及 verifier 记录如实保留。SimPO 包含 loss.npz、python_info.txt 与评分前脚本，而原依赖环境留在原归档。

## Sol 原始调用

29 个常规题的 `repair_logs/<task>/repair_trajectory_full.jsonl` 直接来自北大原始调用记录，首条记录含实际完整修复输入（原题、原始 Skill 正文、历史 ACP 和历史模型对话），其后为原始响应中的可公开字段、调用参数、工具返回和最终交付消息，共 532 次模型响应。公共副本清理了私有提供方标识、缓存标识、内部推理内容和私有工作区路径；两道安全相关题沿用此前公开的 45 次修复调用元数据，完整记录仍在北大。[完整调用索引](repair_logs/full_call_index.json) · [既有 31 题修复日志索引](repair_logs/index.csv)

## 官方自动评测明细

39 次执行均保存原始 reward.txt；34 次另有原始 CTRF 及公开的 verifier 日志。Druid 和 Syzkaller 的三次执行采用原 CTRF 的 summary 与逐项 name/status 投影。Python 转 Scala 的两次执行保留原生编译评分日志及现存 native-sbt-events.jsonl。下表 reward 逐项与 scores.json 核对相等。

## 两组完整 Skill 对照

| 任务 | 原始包 | 修后包 | 可应用差异 | 实际执行证据 |
| --- | --- | --- | --- | --- |
| dialogue-parser | [original_skill](tasks/dialogue-parser/original_skill) | [repaired_skill](tasks/dialogue-parser/repaired_skill) | [diff.patch](tasks/dialogue-parser/diff.patch) | [solution.py](tasks/dialogue-parser/repaired_run/artifacts/pre-verifier-files/solution.py) 与修后 dialogue_graph.py 逐字节一致；ACP 第 8 行记录复制命令。 |
| software-dependency-audit | [original_skill](tasks/software-dependency-audit/original_skill) | [repaired_skill](tasks/software-dependency-audit/repaired_skill) | [diff.patch](tasks/software-dependency-audit/diff.patch) | ACP 第 12 行实际执行修后新增 audit_npm_lock.py，保存 [security_audit.csv](tasks/software-dependency-audit/repaired_run/artifacts/pre-verifier-files/security_audit.csv)。 |

两份原始包直接来自北大修复输入，逐文件与固定 Git 提交中的原始 Gold 包一致。diff.patch 已在原始包副本上应用并逐文件比较，结果与仓库中实际执行的修后包一致。每题的 skill_pair.json 记录原、修后 bundle 标识、运行编号、差异和实际工具调用证据。

## 逐次执行索引

| 运行 ID | reward | 提取文件数 | 评分前产物索引 | verifier |
| --- | ---: | ---: | --- | --- |
| azure-bgp-oscillation-route-leak-r001 | 0.0 | 1 | [原归档索引](tasks/azure-bgp-oscillation-route-leak/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/azure-bgp-oscillation-route-leak/repaired_run/verifier/) |
| bike-rebalance-r002 | 1.0 | 1 | [原归档索引](tasks/bike-rebalance/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/bike-rebalance/repaired_run/verifier/) |
| data-to-d3-r001 | 1.0 | 55 | [原归档索引](tasks/data-to-d3/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/data-to-d3/repaired_run/verifier/) |
| dialogue-parser-r001 | 1.0 | 3 | [原归档索引](tasks/dialogue-parser/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/dialogue-parser/repaired_run/verifier/) |
| drone-planning-control-r001 | 0.0 | 1 | [原归档索引](tasks/drone-planning-control/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/drone-planning-control/repaired_run/verifier/) |
| drone-planning-control-r002 | 0.433333 | 211 | [原归档索引](tasks/drone-planning-control/guard_retest_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/drone-planning-control/guard_retest_run/verifier/) |
| dynamic-object-aware-egomotion-r001 | 0.0 | 2 | [原归档索引](tasks/dynamic-object-aware-egomotion/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/dynamic-object-aware-egomotion/repaired_run/verifier/) |
| energy-market-pricing-r001 | 1.0 | 1 | [原归档索引](tasks/energy-market-pricing/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/energy-market-pricing/repaired_run/verifier/) |
| energy-unit-commitment-r001 | 0.0 | 0 | [原归档索引](tasks/energy-unit-commitment/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/energy-unit-commitment/repaired_run/verifier/) |
| energy-unit-commitment-r002 | 1.0 | 1 | [原归档索引](tasks/energy-unit-commitment/guard_retest_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/energy-unit-commitment/guard_retest_run/verifier/) |
| enterprise-information-search-r001 | 0.0 | 1 | [原归档索引](tasks/enterprise-information-search/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/enterprise-information-search/repaired_run/verifier/) |
| exceltable-in-ppt-r001 | 1.0 | 1 | [原归档索引](tasks/exceltable-in-ppt/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/exceltable-in-ppt/repaired_run/verifier/) |
| exoplanet-detection-period-r003 | 1.0 | 1 | [原归档索引](tasks/exoplanet-detection-period/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/exoplanet-detection-period/repaired_run/verifier/) |
| fix-build-agentops-r003 | 0.0 | 1 | [原归档索引](tasks/fix-build-agentops/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/fix-build-agentops/repaired_run/verifier/) |
| fix-build-google-auto-r001 | 0.0 | 1 | [原归档索引](tasks/fix-build-google-auto/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/fix-build-google-auto/repaired_run/verifier/) |
| flink-query-r001 | 0.0 | 9 | [原归档索引](tasks/flink-query/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/flink-query/repaired_run/verifier/) |
| jpg-ocr-stat-r001 | 1.0 | 1 | [原归档索引](tasks/jpg-ocr-stat/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/jpg-ocr-stat/repaired_run/verifier/) |
| lab-unit-harmonization-r002 | 0.0 | 0 | [原归档索引](tasks/lab-unit-harmonization/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/lab-unit-harmonization/repaired_run/verifier/) |
| lab-unit-harmonization-r003 | 1.0 | 1 | [原归档索引](tasks/lab-unit-harmonization/guard_retest_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/lab-unit-harmonization/guard_retest_run/verifier/) |
| manufacturing-equipment-maintenance-r001 | 1.0 | 5 | [原归档索引](tasks/manufacturing-equipment-maintenance/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/manufacturing-equipment-maintenance/repaired_run/verifier/) |
| multilingual-video-dubbing-r001 | 0.0 | 0 | [原归档索引](tasks/multilingual-video-dubbing/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/multilingual-video-dubbing/repaired_run/verifier/) |
| organize-messy-files-r001 | 0.0 | 0 | [原归档索引](tasks/organize-messy-files/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/organize-messy-files/repaired_run/verifier/) |
| organize-messy-files-r003 | 0.0 | 1 | [原归档索引](tasks/organize-messy-files/guard_retest_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/organize-messy-files/guard_retest_run/verifier/) |
| paper-anonymizer-r002 | 0.0 | 0 | [原归档索引](tasks/paper-anonymizer/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/paper-anonymizer/repaired_run/verifier/) |
| paper-anonymizer-r003 | 1.0 | 6 | [原归档索引](tasks/paper-anonymizer/guard_retest_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/paper-anonymizer/guard_retest_run/verifier/) |
| pddl-airport-planning-r001 | 0.0 | 3 | [原归档索引](tasks/pddl-airport-planning/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/pddl-airport-planning/repaired_run/verifier/) |
| python-scala-translation-r001 | 0.0 | 4 | [原归档索引](tasks/python-scala-translation/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/python-scala-translation/repaired_run/verifier/) |
| python-scala-translation-r002 | 0.0 | 5 | [原归档索引](tasks/python-scala-translation/guard_retest_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/python-scala-translation/guard_retest_run/verifier/) |
| reserves-at-risk-calc-r002 | 0.0 | 1 | [原归档索引](tasks/reserves-at-risk-calc/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/reserves-at-risk-calc/repaired_run/verifier/) |
| sec-financial-report-r001 | 0.0 | 0 | [原归档索引](tasks/sec-financial-report/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/sec-financial-report/repaired_run/verifier/) |
| sec-financial-report-r003 | 1.0 | 1 | [原归档索引](tasks/sec-financial-report/guard_retest_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/sec-financial-report/guard_retest_run/verifier/) |
| seismic-phase-picking-r002 | 1.0 | 1 | [原归档索引](tasks/seismic-phase-picking/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/seismic-phase-picking/repaired_run/verifier/) |
| shock-analysis-supply-r002 | 0.0 | 3 | [原归档索引](tasks/shock-analysis-supply/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/shock-analysis-supply/repaired_run/verifier/) |
| simpo-code-reproduction-r001 | 1.0 | 6 | [原归档索引](tasks/simpo-code-reproduction/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/simpo-code-reproduction/repaired_run/verifier/) |
| software-dependency-audit-r001 | 1.0 | 1 | [原归档索引](tasks/software-dependency-audit/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/software-dependency-audit/repaired_run/verifier/) |
| video-silence-remover-r001 | 0.0 | 2 | [原归档索引](tasks/video-silence-remover/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/video-silence-remover/repaired_run/verifier/) |
| fix-druid-loophole-cve-r001 | 0.0 | 0 | [原归档索引](tasks/fix-druid-loophole-cve/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/fix-druid-loophole-cve/repaired_run/verifier/) |
| fix-druid-loophole-cve-r002 | 0.0 | 1 | [原归档索引](tasks/fix-druid-loophole-cve/rerun_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/fix-druid-loophole-cve/rerun_run/verifier/) |
| syzkaller-ppdev-syzlang-r001 | 0.0 | 0 | [原归档索引](tasks/syzkaller-ppdev-syzlang/repaired_run/artifacts/pre-verifier-index.json) | [评分明细](tasks/syzkaller-ppdev-syzlang/repaired_run/verifier/) |

[机器可读逐次证据清单](evidence_inventory.json)
