# SkillGrad Opus 4.7 29题只读最终审计

审计日期 2026-12-11（Asia/Shanghai）。**总体结论 FAIL，当前交付尚不满足本次严格的正式提交验收条件。** 主要原因是新增14题复用S0的底层实际模型版本仍为 UNVERIFIED，并非发现了29题统计错误或伪造评分。原目录保持原字节，未启动实验、容器、Runner或模型请求。

| 独立结论 | 结论 | 依据与边界 |
|---|---|---|
| A 实验结果记录真实性 | PASS（记录与评分层面） | 新14题43个canonical正式结果均有有效评分、request/result及非空ACP；原15题只读发布引用与执行前冻结副本完全一致。本结论不等同于确认历史S0底层模型。 |
| B 实验协议合规性 | UNVERIFIED，影响正式提交资格 | S0-01为BLOCKER；D/M/P完整信息边界和全过程单Worker存在MAJOR证据缺口。未发现成功的禁止路径读取或跨任务读入。 |
| C 最终提交完整性 | CONDITIONAL_PASS | 原目录18条清单及归档10856条清单全部匹配，结构可读；独立复核仍依赖外部历史源文件、运行源码和缺失的身份回执。 |

## 独立复算

| 范围 | PASS | FAIL | 总数 |
|---|---:|---:|---:|
| 原15题冻结引用 | 3 | 12 | 15 |
| 新14题正式终态 | 7 | 7 | 14 |
| 合计 | 10 | 19 | 29 |

29个唯一ID，无遗漏或额外任务；与执行前 frozen manifest、PR100本地保存的原始submission/selected集合及本次用户清单一致。PR100仅用于任务范围，不采用其SkillOpt结果或产物；没有重新联网审计范围。当前本地Git不含PR100合并对象，使用此前保存的原文件响应，出处见 analysis_data.json 的 github_metadata。

| 新增任务 | 结果 | 阶段 |
|---|---|---|
| adaptive-cruise-control | FAIL | S5 |
| debug-trl-grpo | PASS | S1 |
| energy-ac-optimal-power-flow | PASS | S1 |
| fix-visual-stability | FAIL | S5 |
| hvac-control | FAIL | S5 |
| latex-formula-extraction | FAIL | S5 |
| manufacturing-fjsp-optimization | FAIL | S5 |
| paratransit-routing | PASS | S1 |
| pptx-reference-formatting | PASS | S1 |
| r2r-mpc-control | PASS | S1 |
| suricata-custom-exfil | FAIL | S5 |
| threejs-to-obj | PASS | S1 |
| tictoc-unnecessary-abort-detection | PASS | S2 |
| travel-planning | FAIL | S5 |

新增首次PASS为S1六题、S2一题。含冻结原15题后，已登记首次PASS为S1八题、S2两题。43个消费轮次，最大S5，S6=0。基础设施无效清单11条对应54个request实例中的11个非canonical实例；其中只涉及9个不同的早期rollout ID，不能仅按ID去重丢弃重启证据。每个实例以task、rollout_id、created_at共同标识。恢复后的正式计轮连续，PASS立即停止，FAIL均止于有效S5。

实际引用历史S0=14，Fresh-S0=0。**严格 S0_REUSE_VALID=UNVERIFIED；14题任务/Skill/Verifier与历史结果绑定通过，14题底层实际模型身份待补证。** 不把未核实等同于无效或GPT替换。

新请求总数2884（含启动探针1次）；回执2882，无回执2。canonical Formal模型dispatch1628次，其中成功1627、失败传输1次；无效/被排除Formal尝试中的模型dispatch193次。其余D/M/P dispatch1062次。实际费用 unavailable。

## 问题及最小处理

**BLOCKER S0-01 — UNVERIFIED**。历史请求及配置确定指向 OpenRouter Opus 4.7，但成功 response.body.model 均为 BenchFlow 别名。metadata.provider_model 来自配置，不是上游独立模型回执。现存包不足以按本次标准确认底层实际模型版本，不能确认 S0_REUSE_VALID=14。

最小处理：只补交离线保存的 OpenRouter 原始未改写响应、generation 元数据或可核对原始 generation ID 的提供方回执，证明所选 S0 实际底层模型；逐题逐请求关联现有轨迹和哈希。不自动联网取回执，不补跑。

**MAJOR PERM-01 — UNVERIFIED**。1339 条工具调用和输入快照可核对，未发现成功读取禁止路径。完整序列化模型输入及当时权限实现源码没有在最终包形成可独立重放的闭环，provenance 明确 os_access_audit=false。不能据此证明每个角色的全部可见输入均合规。

最小处理：补交当时已存在且与冻结 SHA256 一致的角色 prompt、工具实现、sanitizer/输入适配器源码与实际输入记录。以现有 query/input 快照、stage_inputs、工具输出逐项闭合；不能新生成记录冒充历史输入。

**MAJOR WORKER-01 — UNVERIFIED**。已结算请求的跨任务区间峰值为1，43个正式计轮窗口无重叠，串行队列源码与日志一致；两条无回执请求缺完整结束边界，缺全程进程事件日志，不能将观测峰值1升级为全过程无例外证明。当前已知 Ubuntu SSH 超时，未核查当前遗留进程。

最小处理：补交既有 Worker/PID 生命周期及停止记录，关联两条早期无回执请求；需要主机检查时另行决定。本次不启动虚拟机或服务。

**MINOR DISK-01 — UNVERIFIED**。用户及最终交付披露短暂低于10GiB、两次扩容及最终约36GiB，包内有 headroom 拒绝和重复归档保全记录，但没有完整的带时间 df/vgs/lvextend 原始转录。当前全部归档哈希和结构有效；无法证明全过程没有未归档的部分写入。

最小处理：补交已有控制台扩容记录与磁盘快照，保留低于阈值的客观披露。

**INFO COST-01 — DISCLOSED**。2884次新请求包含1次启动探针；2882条回执，2条无回执。实付金额与币种 unavailable，缺回执用量未知。失败请求也可能计费，不能按0元处理。

最小处理：保持 unavailable；有历史账单时补充对账。

**MINOR REF-01 — DISCLOSED**。最终包引用的历史S0四件原件可在本机 transfer 与冻结 Git 对象匹配，但原件依赖最终目录外的归档。隔离的旧TicToc S2 manifest仍保存原绝对路径，其对应当前路径已属于恢复后的新版本；重放旧尝试必须使用隔离目录原件。

最小处理：提交时附带既有历史源归档与版本化引用索引。旧 manifest 保持原字节，以新增索引解释路径映射。

## 完整性与取证范围

最终目录共19个顶层文件（含清单自身），18条SHA256全部匹配。归档共10858个普通文件，10856条内部清单全部匹配；未列入清单的两个文件是清单自身及 archive_symlink_inventory.json，未发现链接。全部JSON/JSONL可解析，43个canonical ACP合计2138行。25个空文件单列于 integrity_audit.json，均为辅助日志、无效尝试空轨迹/Diagnosis或.gitkeep。未将空文件计入有效结果。

43轮Patch→handoff→inputs/skills→容器内读取哈希逐文件一致；每轮继承上一轮Skill及Momentum，43组检查均通过。另逐轮比对 reward.txt 与 benchmark reward，43/43一致；37份CTRF summary、Debug直接验证输出、Suricata五轮pytest输出分别核对，TicToc按实际reward而非三个结构测试全通过标签判断PASS。审计没有用运行器自带 verified 标记替代这些比较。

原final目录审计前后SHA256全集一致。此目录内 evidence_copy 为对原归档的只读取证副本，不替换原件。source_hashes_before.json、analysis_data.json及审计脚本保留复核过程；audit_SHA256SUMS覆盖本审计目录全部文件（清单自身除外）。

已知Ubuntu连接来源为 PROJECT_CONTEXT.md:23；本次SSH在既有主机密钥校验下连接超时。未猜测地址、修改配置或启动主机。最终 infrastructure_blocked=0 是封账状态记录，当前主机可达性、剩余盘量及残留进程未重新确认。

## 交付与停止

[逐题CSV](task_level_audit.csv)、[逐题JSON](task_level_audit.json)、[S0核验](s0_provenance_audit.md)、[模型路由](route_and_model_audit.md)、[协议](protocol_compliance_audit.md)、[费用](cost_audit.md)、[完整性](integrity_audit.json)、[审计SHA256](audit_SHA256SUMS)。

审计已停止。等待用户决定如何补交既有身份和权限证据；不自动改写最终包、访问模型或补跑实验。
