# SkillTTA Flink · GPT-5.2 AzureOpenAI

SkillTTA 使用 Tatu 的 `gpt-5.2@AZUREOPENAI-default`，推理强度为 `xhigh`。OpenHands 每步最多 60 次父迭代和 3 次纯文本续行，容器配置为 2 vCPU、4 GiB。冻结 Skill 来自同一路由完成的诊断和两轮修复。

| 数据组 | 采纳结果 | 准确率 | 严格通过 |
|---|---:|---:|---:|
| repair | 3/3 | 99.85% | 0/3 |
| scale | 3/3 | 99.85% | 0/3 |
| stages | 3/3 | 99.85% | 0/3 |
| combined | 3/3 | 99.85% | 0/3 |

四组参考解法均为 100%。12 条采纳结果中，4 条全程无 API 错误，8 条在同一请求重试后恢复。每次评测均有少数 job 的结果与预期不符。全部 18 次尝试均保留，其中 6 次为补跑。

- [冻结 Skill](frozen_skill/flink-query/) · [诊断与迭代修复](training/)
- [原始运行、轨迹与产物](rollouts/) · [18 条 Markdown 轨迹索引](trajectory_timelines/trajectory_timeline_index.json)
- [审计报告](AUDIT.md) · [逐次测量索引](audit/measurement-index.json) · [逐次证据](audit/evidence-review.json)
- [任务与 verifier](tasks/) · [执行和审计脚本](method_source/) · [运行时代码](runtime/) · [SHA-256 清单](SHA256SUMS)

Markdown 轨迹由仓库的 `export_trajectory.py` 生成。18 条轨迹的运行条件均为 `method-skill`，因此位于 `trajectory_timelines/after/`。

从目录根运行 `shasum -a 256 -c SHA256SUMS` 可校验交付文件。含依赖的 Flink JAR 归档超过 GitHub 网页上传的单文件限制，目录可通过 Git 提交。
