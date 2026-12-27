# 脱敏与证据完整性

来源文件或摘录共 22,078 条。脱敏 75 个文件，其中 72 个属于源码或运行依赖。另有 6 个范围摘录。识别为代码表达式或环境变量名的 67 个副本已恢复原字节。原件和副本 SHA、大小、权限、字段与脱敏范围分别记录在 `FILE_MANIFEST.csv` 和 `TRANSFER_SCAN.json`。

源端扫描所选文件中的现用 TATU 凭据、常见密钥格式、认证字段、含凭据 URL、JWT 与私钥。筛查阶段只改交付副本。第三方源码的剩余格式命中含测试或文档占位符，保守脱敏。这些缓存副本的身份与原始 Linux 包可能不同，严谨执行须用已验证的原镜像或由获授权来源核对、恢复原依赖。对脱敏的 Python 源文件做静态语法检查时发生错误 0 个，详情见 `SOURCE_DELIVERY_CHECK.json`。

Oracle、Gold/Expected 答案、宽范围试验数据及凭据文件均未纳入。两份冻结 Verifier 由获授权负责人在 evaluator 环境保管。`UNAVAILABLE_PATHS.csv` 中三个目录通过对应停止容器的 `docker cp` 只读列表复核为空，见 `ARTIFACT_MOUNTS_VERIFICATION.json`。003 完整页面树未恢复。正式原始证据与账本只读。
