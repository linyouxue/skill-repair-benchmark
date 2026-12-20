# 最终 Provenance 审计

29 个任务 ID 唯一。原 15 题沿用发布结果，新增 14 题逐题具有冻结 Task、Original Skill、Verifier、历史 S0 和本次正式状态链。

独立复核确认全部 14 个任务的 canonical Formal 运行实际执行了原始 Verifier。有效 PASS 在对应轮次终结，最终 FAIL 均有 S5 有效失败。43 个有效轮次的容器 Skill 与冻结 handoff 哈希一致。Tatu 请求与各轮父迭代记录对应，父迭代未超过 60。

历史 S0 的 56 个 request、result、benchmark_result、ACP 工件与归档 Git commit 和 SHA256 一致。14 个 Original Skill、Verifier 和完整任务源树经最终复核，哈希与准入绑定一致。已发布原 15 题引用文件保持原哈希。

此前存在的 Tatu 月度额度拒绝、传输中断、Skill 部署权限、Patcher 参数错误、Verifier 超时、Docker 地址池耗尽均保留独立证据并按同轮恢复。资源回收仅涉及有本次请求及归属证据、没有容器连接的已结束 Attempt 空网络。

Travel S3–S5 的 apt 日志含网络警告，五个 canonical 轮次均实际完成 10 项冻结测试。Energy 的 1 项跳过来自原评分脚本对缺失支路电流上限字段的处理。早期评分超时和缺失回执保持单独记录。

本轮任务镜像根据冻结源代码恢复构建。原始 Dockerfile、依赖版本、构建专用传输调整、官方软件包哈希与最终 image ID 均在运行工件中保存。构建专用调整包括受控包下载、锁定 uv、离线 wheel 和固定权重快照，以及同版本浏览器归档。LaTeX 运行时清除了构建代理设置。

全部 14 个任务镜像在结束时仍存在。完整工件归档包含此前普通宿主用户无法读取的 3 个无效 Attempt 工件目录，归档内每个常规文件均重新计算并核验 SHA256。

两条早期无效 Attempt 请求缺最终 Provider 回执，其用量和费用为未知。其余实际费用字段以接口返回内容为准，接口缺失金额或币种时标为 unavailable。账本中的 legacy cost_usd 估算值没有纳入实付费用汇总。

本机未找到指定名称的 .venv312，正式执行使用此前已验证的 /home/skillgrad/envs/benchmark-executor/bin/python 3.12.15，未重装宿主依赖。

LaTeX 镜像导出期间，Ubuntu 根盘可用空间曾短暂降至约 8.4 GiB，低于 10 GiB 要求。磁盘守卫阻止了此时的新派发，相关启动失败按基础设施无效保留。校验并释放了 G 盘已有完整副本的本次传输重复归档，操作者随后再次扩容。结束时根盘约 36 GiB 可用。
