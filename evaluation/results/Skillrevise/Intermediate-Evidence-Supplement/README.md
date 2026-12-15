# SkillRevise 中间过程补充材料

本目录按执行编号组织已有材料。`delivery_index.json` 记录 663 条扫描记录及原仓库归档路径，`coverage_summary.csv` 可按批次、任务和得分筛选，`priority12.csv` 是通知中的重点执行入口。`archive_index.json` 给出原压缩包及内部文件的校验信息。文件路径以本目录为基准，索引中的 `repository.archive` 和 `repository.member` 指向既有 Git 仓库原件。

## 证据导航

| 文件 | 用途 |
| --- | --- |
| `delivery_index.json` | 执行编号、原始评分、选版、Skill、轨迹、交付文件及来源 |
| `regeneration_index.json` | 四份历史程序再执行结果及校验值 |
| `google_patch_audit.json` | Google Auto 各次执行的编辑路径与归档补丁覆盖关系 |
| `Flink-M03/line_comparison.json` | M03 四次执行的全部输出行及集合差异 |
| `acceptance_cases.json` | 原包首跑通过、修订通过、候选被拒三类入口 |
| `remaining_review.json` | 尚需逐题判定交付要求的 103 次执行，不能直接视为缺文件 |
| `SHA256SUMS.csv` | 本目录逐文件 SHA256，清单本身除外 |

每个执行目录内的 `record.json` 是该次执行的摘要。`recovered` 文件是从历史轨迹提取的代码或输出片段。`regenerated` 文件是运行历史程序得到的新文件，保留独立来源，不改变原始得分。`Flink-M03` 和 `Supplementary` 的 `local` 目录是已有复现实验的本地快照。

## 本次核验

能源定价与地震波拾取各有 GPT-5.2、Opus 4.7 两份历史程序再执行结果。四份结果均通过对应任务原有测试的 4 项检查。地震程序使用的预训练模型名称保持与轨迹一致。GPT-5.2 地震结果有 175 条记录，Opus 4.7 有 212 条。再执行使用当前可用依赖，数值不能代替历史容器原件。

Google Auto 四次重点执行的编辑文件均由归档补丁覆盖。两个编辑记录还包含 `patch_1.diff` 文件本身，属于补丁生成动作。审计只覆盖编辑器操作和补丁头，终态工作树的其他 shell 修改仍需与轨迹逐条核对。

M03 四次输出按原评分器的行集合语义比较。`completion_only-r1` 有 644 行，得分 1。两个 `base` 运行各有 1234 行，均含这 644 行并各多 590 行，得分 0。`completion_only-r2` 有 698 行，含这 644 行并多 54 行，得分 0。完整行和每次文件校验值在 `Flink-M03/line_comparison.json`。

三个验收入口分别指向机场规划原包首跑、财报修订通过和论文匿名化候选被拒。财报的原包首轮逐项通过 1/2，整题得 0，选中修订版逐项通过 2/2，整题得 1。论文匿名化原包 63/67，候选 62/67，最终保留原包。

## 待补齐与发布状态

`remaining_review.json` 的 103 次执行目前缺少可直接确认的交付候选或轨迹恢复文件。它们包含失败、未生成交付物及可能由其他目录保存交付的情况。应逐题核对任务要求、已有归档、轨迹和历史程序后，才能形成确实缺失材料清单。Flink 第二训练候选在超时前留下代码和部分输出展示，尚未发现完整的最终交付文件。

本目录进行了常见密钥、令牌、私钥标记的静态扫描，未发现匹配项。材料已推送至 `codex/skillrevise-intermediate-evidence-20261215` 分支。历史成绩未改变。后续审查结果见 `evidence_gap_audit.md`。
