# SkillRevise 中间过程补充材料

## 2026-12-16：优先从已有文件提取，无实验重跑

新进展见 `existing_file_recovery_20261216.md`。本轮模型、任务程序和评分调用均为0。从258条执行记录行中整理2463对终端请求/回复、2415段惰性Python命令源码、65次完整cat展示及7处同次文件文本匹配，原始/脱敏哈希分列。这些统计包含重复来源或不同批次行，不是独立任务数；源码提取不等于程序已执行成功。

Suricata原始 `/root/local.rules` 已从同次评分归档找回，并与末次完整cat展示相互印证，明确关闭一个交付文件缺口。110项中剩余阻塞条目由32降为31；其他独立重执行、快照、补丁记录仍需终态验收，不因本轮提取自动改成完成。

逐轮对照从原152行关联补至395/395行：116行通过读取原报告明确引用的结果/选版文件补回真实编号，另将127行关联至80份既有归档候选索引。未新建实验，也未改变历史选版。最后2条制造代码归一化记录复用同一个历史GPT-5.2输入；原选版reward为null、方法元数据为0.0，保留不一致，仅绑定身份，不认证有效原分数，也不计两个独立实验。索引见 `saved_round_identity_recovery_20261216.json`、`round_crosswalk.json` 与 `archived_round_records/`。

`archived_round_inputs/` 同时补入80个历史候选执行保存的完整Skill输入包，共1270个文件，包含保存的脚本与附件；逐成员原件/脱敏哈希和包哈希在对应归档候选记录的 `saved_skill_package` 字段。它们不是重新生成的候选；保存输入包也不独立证明模型原生加载或实际遵循。

## 自动续补：当前准确状态

本轮增加 `run_configuration_index.json`（277条保存配置/输入）、`editor_recovery_summary.json`（160条执行的426份工具时点文件状态）、`round_crosswalk.json`（395行保存方法报告的逐轮关联）、`trajectory_audit_summary.json`（277条当前规则校验）及 `notice_fulfilment_status.json`（逐执行限制）。汇总数不是独立任务数量，也不表示全部最终评分产物已恢复。自动过程日志见 `automatic_completion_log.md`。

七个轨迹包又补入原始 `results.jsonl`、时间及结果元数据；新包哈希以本目录最新 `saved_trace_completion.json` 和 `SHA256SUMS.csv` 为准。SEC超时复现仍隔离：日志结构通过不等于执行有效，不能替代历史成功财报。

`control_dialogue_reexecution.json` 是两个控制案例的新增程序复现，使用现有任务镜像、无网络容器和现有pytest8.4.1依赖（原验证入口要求8.3.4）。原包34/35、候选33/35，仅为本次验证，不替代历史0.833/0.667，不据此声称同次历史产物验收通过。首次依赖缺元数据错误日志单独保留。任务摘要匹配不自动证明原评分器、依赖或工作区终态相同。

13份公开基线的原始分项评分现已从固定公开提交 `8ba14a7a28962b095b8bdbbe7a1121d830751c50` 找回，见 `original_baseline_scoring_recovery.json`，不是重跑评分。早先“缺失”的判断来自本地导入时未纳入 verifier 目录，现予更正。TicToc逐项3/3、原始加权reward为0.85、导入整题二值结果为0，三者分别保留，不用通过项比例改写原成绩。

仍需核验：Flink异常候选未完成的原评分/完整产物、逐任务终态交付契约、Google最终完整工作树、部分无序号关联及PR27严格同次拒绝案例。`notice110_recovery_registry.json` 登记110项的重叠离线恢复尝试、失败原因和后续动作，`notice110_recovery_summary.md` 给出分项统计。不得将程序重执行或编辑器快照写出等同于原始终态交付已验收，更不能将本次补充描述为通知已全部完成。

本次登记包含331份恢复尝试收据、257个评分前/后或中断快照归档，均按成员逐项校验；原始与脱敏后哈希分列。`offline_recovery/tools/` 保存恢复适配代码。Google完整工作区复现的前两次启动均在模型实质执行前被证据钩子阻断，见 `google_workspace_attempts.json`，不计任务能力得分。已修复Java任务无python3及启动后Python3.8兼容问题，并在实际失败容器无模型验证、4项捕获单元测试通过；后续批次仍受D盘15GiB启动安全余量约束，不能据此声称四组复现已完成。

独立复核修正：Flink第二训练候选的完整Skill通过启动系统提示的SKILL_FILE块直接注入，与保存输入文本一致；目录名称未匹配是自动提取假阴性，不是未暴露Skill。最终199行能确认目录可用或直接文本注入，78行缺保存的预期输入字节，仍不推断。

## 首批续补记录（已随 cf52bb2a 发布）

七次缺失的完整 ACP/LLM 轨迹已按执行编号打包为 `saved_execution.tar.gz`，并补入保存的 Skill 输入、执行请求、配置、原始评分和已有镜像身份记录。每包的 `saved_execution_manifest.json` 分别保留原件 SHA256 与脱敏后 SHA256。`saved_trace_completion.json` 是七包总入口。输入清单证明保存的输入字节，不独立证明模型实际加载或使用了它们；没有重建历史时间点的镜像或评分器。

`delivery_review_triage.csv` 和每次执行的 `delivery_review.json` 对原 103 条待审记录进行非执行式分流：57 条存在编辑器完整创建文本、23 条有程序写文件线索、13 条已有补丁、8 条需核对任务交付约定与终止原因、2 条已有再生成结果。它们是恢复线索，不代表完整终态文件已经恢复，也不是模型补跑清单。编辑器后续替换、shell 写入可能改变终态。

首批轨迹续补没有调用模型、执行历史命令或重新评分，已随cf52bb2a推送；此后新增的两份对话程序复现和独立评分已另行标注，不混入首批或历史成绩。证据分支发布不等于并入main。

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

`remaining_review.json` 保留初次自动筛查的103次执行，不是当前缺失统计，亦不是补跑清单；当前逐项状态以 `notice110_recovery_registry.json` 为准。`original_zero_delivery_review.json` 复核其中57条原零分记录：50条存在原始输出或补丁的证据、5条在原评分时明确缺少具体必需交付、2条仍待核查。输出“存在”不等于完整终态原件已导出。Flink 第二训练候选在超时前留下代码和部分输出展示，不能补造原本未完成的原评分。

本目录进行了常见密钥、令牌、私钥标记的静态扫描，未发现匹配项。材料已推送至 `codex/skillrevise-intermediate-evidence-20261215` 分支。历史成绩未改变。后续审查结果见 `evidence_gap_audit.md`。
