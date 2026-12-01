# 论文匿名化实验的证据

- [逐次索引与均值](summary.json) 记录 15 个测量位的部署、attempt、分数、终止原因和证据路径。每次的目录包含执行器原生记录、gzip 压缩的 ACP 和 LLM 轨迹、原始输出 PDF、正式 verifier 记录和同镜像复算结果。 [逐次运行](runs/)
- 五个数据组的官方参考验收分别为 67/67、134/134、72/72、144/144、67/67。实际镜像 ID、验收命令、日志哈希和导出校验可在环境证据中复核。 [镜像与验收](environment/) · [导出与参考核对](environment/export-and-oracle-review.json)
- 修复候选由 SkillAxe 生成并冻结。训练输入、反馈和历史轨迹、诊断输出、修改文件名、方法脚本及冻结清单随附。 [修复过程](repair/) · [冻结 Skill SHA-256](frozen-skills.sha256.json)
- Azure 有 26 条已归档 attempt，其中 13 条采用、7 条空闲超时、4 条模型请求返回非 200、2 条关键 PDF 缺失且评分为零。另有 1 条按用户指示中断。训练集和 Group 1 第 1 次各用 AIHUBMIX 补跑一次并通过审计。无效和中断 attempt 的原始文件保存在运行服务器。 [Azure 逐次记录](audit/azure-attempts.json) · [中断记录](audit/azure-pause.json) · [AIHUBMIX 复核](audit/aihubmix.json)
- 发布副本对文本证据中的凭据样式字符串和运行主机路径做了脱敏。轨迹保留所有事件。PDF、冻结 Skill 和原始评分文件以原始字节保存。 [脱敏文件的原始 SHA-256](sanitized-files.original-sha256.json)
