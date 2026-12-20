# 评测证据

- 每个采用结果包含原始工作簿、BenchFlow 结果、ACP 和 LLM 轨迹、镜像记录、正式判分与 verifier 复算。 [逐组运行](runs/) · [汇总](summary.json)
- 训练组及三组泛化的参考解法验收报告与主镜像构建记录。 [环境与参考验收](environment/)
- 冻结 Skill 文件哈希与训练组上的 SkillAxe 修复记录。 [冻结哈希](frozen-skills.sha256.json) · [修复证据](repair/)
- 各次尝试的状态记录标明执行与供应商错误，采用结果可在汇总中定位。原始排除 attempt 保存在实验服务器。 [尝试记录](audit/attempts/) · [复算审计脚本](audit/audit_skillaxe_azure_generalization.py)
- 脱敏文本的原始 SHA-256 和归档文件的 SHA-256 可分别核对。轨迹原始哈希基于未压缩的原始字节。 [原始哈希](sanitized-files.original-sha256.json) · [归档哈希](SHA256SUMS)
