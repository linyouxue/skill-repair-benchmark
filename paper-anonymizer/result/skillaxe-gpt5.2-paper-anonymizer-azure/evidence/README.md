# 论文匿名化评测证据

- 五个数据组各三次 Azure 评测。逐次目录包括执行结果、镜像记录、压缩轨迹、63 份原始输出 PDF、正式评分和 verifier 复算。 [逐次成绩](summary.json) · [运行证据](runs/)
- 官方参考解法在五组分别通过 67/67、134/134、72/72、144/144、67/67。 [环境与参考验收](environment/)
- Azure 审计记录 31 个 attempt，其中 15 个采用、16 个排除。审计记录包括补跑关系、排除原因、轨迹及产物哈希和复算记录。原始排除 attempt 保存在运行服务器。 [Azure 审计](audit/azure-final.json)
- 修复阶段使用 AIHUBMIX，评测阶段使用 Azure。 [修复证据](repair/) · [冻结 Skill 哈希](frozen-skills.sha256.json)
- 发布副本对文本证据中的凭据样式字符串和运行主机路径做了脱敏。 [原始文件哈希](sanitized-files.original-sha256.json) · [发布文件哈希](SHA256SUMS)
