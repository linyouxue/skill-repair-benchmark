# D/M/P、继承、计轮及单Worker审计

## 可确认的工件与计轮

逐轮比较43份当前round_input_manifest引用的文件SHA256、上一轮Skill逐文件集合、previous_momentum与上一轮current_momentum、Patch next_skill、正式handoff、rollout inputs/skills、容器内agent读取的sha256_by_file。43轮全部一致，见 analysis_data.json:lineage_checks。每个任务独立路径，没有观察到跨任务read_file目标。相同内容可以有相同SHA256，不能要求每轮即使未改动也产生不同内容哈希；本审计以task+stage与冻结目录唯一定位版本。

canonical序列对每题均从S1连续到终态；PASS止于首次有效PASS，七个FAIL全部到S5；S6=0。每轮对应真实request/result、Verifier输出、有效benchmark标志、容器身份及非空ACP。原始result/benchmark/ACP哈希与封账provenance一致。provider请求数按实际账本重算，不能把provider重试次数等同于parent iteration数。Manufacturing S3为61次provider尝试而parent iterations=60，其中1次传输失败，未额外消费修复轮。

无效尝试11个，54份不同created_at的executor_request中43个为canonical。早期TicToc S1、S2分别复用了相同rollout ID但created_at不同；保留全部实例，不把相同ID误当成同一请求或并发dispatch。原始错误路径、同轮retry admission/outcome、canonical状态分别留存。TicToc旧S1尽管raw execution_ok=true，但Verifier未启动，已被显式重新分类，旧S2后继隔离；恢复S1有效reward=0.10再进入S2有效PASS。该旧结果不计正式FAIL。Adaptive部署权限、Energy额度/Verifier超时/网络地址池、HVAC地址池、Travel verifier安装超时均在同轮恢复。Patcher/Momentum中断保留已完成阶段并继续，未作为有效FAIL耗轮。

早期round_result.json可能仍指原失败Attempt；最终以task_status.canonical_formals和已核验的canonical request/result为准。不能取目录中任意最后mtime或任意valid标志作为终态。

## 信息权限

共读取并扫描1339条D/M/P工具调用，977次read_file、328次write_file、25次path_exists、9次list_directory（包含归档无效尝试的保全副本，不能将该工具事件数当模型计费次数）。Momentum/Patcher的实际读取目标未出现raw trace、ACP、LLM trajectory或Verifier。没有跨task读取路径。

唯一禁止路径候选位于Adaptive S1 Diagnosis step11，读取evidence/expected/model_output_2/simulation_results.csv；对应tool_output明确File not found。没有读到expected内容，不判定为成功泄漏。其路径和返回错误保留在 analysis_data.json:read_boundary_candidates。

输入快照、diagnosis_query.md、stage_inputs哈希以及工具输出提供了角色实际接触资料的局部依据。provenance logging_started明确os_access_audit=false。meter只存完整请求摘要，归档未包含全部当时角色执行源码/完整序列化请求正文的可核验闭环。故“已观察工具调用未成功越界”可确认，“全部输入/权限边界已证明”仍为UNVERIFIED。不能用grep未命中替代权限证明，也不能凭os_access_audit=false反推确有越界。

## 单Worker

按每条已结算provider request_time+elapsed_seconds重建区间，跨任务同时活跃峰值=1，未见跨task请求重叠。43个canonical的created_at+wall_time_sec窗口之间无重叠。队列shell日志按前一任务退出后再启动后续任务，运行器dispatch前拒绝已有Docker workload，支持单Worker实际执行。

两条无回执请求没有可靠结束时间，归档没有覆盖整个运行的OS进程创建/结束审计，故全过程最大Worker数和最终无残留进程的严格断言为UNVERIFIED，不能仅以worker_limit=1盖章。当前已知Ubuntu SSH连接超时；未启动主机或实验以获取更多证据。

## 磁盘与保护

低于10GiB是已披露的约束偏离，不改写为全程满足。包内有Build disk headroom拒绝及重复传输归档释放前的SHA256/保留原件路径记录。全部canonical文件及归档哈希有效，未发现截断JSON/JSONL，但缺控制台df/vgs/lvextend原始连续记录，不能证明所有曾存在文件均没有部分写入。

归档的空网络回收记录及release_empty_owned_attempt_networks.py验证本completion method、已归档request、owner文件、无容器且复查网络身份，再删除空网络。未见image/volume/cache prune执行证据。历史15题冻结引用原字节一致。此结论限于已保存记录，不推断全机从未发生其他操作。

本审计未修改任何实验状态。结论及待补证见README中的S0-01、PERM-01、WORKER-01、DISK-01。
