# SkillOpt GPT-5.2 xhigh: reserves-at-risk-calc

冻结 Skill 在 [skills/](skills/)；[历史训练及修复日志](historical-high/method/)和[选版来源](metadata/selection_provenance.json)使用 high，未用本轮测试调参。本轮仅将已冻结 Skill 在三组 held-out 测试中各独立执行三次，实际请求 reasoning_effort=xhigh。

[九次新测试](../../evaluation/results/methods/skillopt-gpt5.2-xhigh/README.md) · [历史训练轨迹索引](metadata/training-index.json) · [独立终审](metadata/AUDIT_reserves-at-risk-calc.json) · [计划](metadata/plan.json) · [文件来源与原件/发布副本哈希](metadata/FILES.json)

[恢复协议、原执行与离线验证身份、公开日志及诊断结论](metadata/recovery/README.md) · [实际包内证据索引](metadata/recovery/INDEX.json) · [逐run上下文伴随索引](metadata/context-companions/INDEX.json)

[逐次运行版本对照](metadata/RUNTIME_VERSION_MATRIX_reserves-at-risk-calc.json)：按已独立终审的运行更新；未满9条时仍为 partial，以表内完整性与已审数量标记为准。

[实际运行配置及兼容补丁](runtime-environment/)；环境正文不含隐藏答案或 verifier 数据；每个测试输入/准备文件的原件 SHA 可查 PREPARED_INPUT_HASHES.json，uv 原始二进制随包提供。

历史目录中 quarantine 标记的缺失轨迹/基础设施尝试仅留作过程记录，不计入九次有效试次；历史 high held-out 测试没有混入。本次未改变训练成绩、选版或冻结 Skill。上传副本仅遮盖凭据和个人主机路径；完整 JSONL 以无损 .xz 保存，解压后为相同结构的完整轨迹。

原 Responses 通道另有600秒透传默认值，现恢复为原计划的显式3600秒。本任务group_01第2次前四次尝试分别遇到600秒客户端限制、约900秒断连、第三和第四次真实3600秒socket-read超时。第三次27/43、第四次0/43均保留，但partial/comparable=false且有已证实外因，仍隔离而不纳入九条有效成绩；不合并故障或按分数筛选重跑。第五次另有建连故障并隔离。所有失败原轨迹完整留在本地，远程仅附控制登记、真实分数排除说明与原件哈希；本PR九条测试均为有效运行，首条健康运行保留。恢复05旧HTTP54150与Connection:close的短/80KiB合成探针不是长等待已根治的证明，最终传输环境及残余限制见独立终审和逐次配置。逐次环境/依赖版本与传输修复记录见独立终审及 metadata，跨批分差不能单独归因于 effort。
