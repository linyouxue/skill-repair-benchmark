# PR #153 上传完成与检查状态

截至2026-12-25，本PR已有**70个发布文件、184,750,524字节**均已实际从GitHub下载并核对完整SHA256、字节数及Git对象身份，**缺失0、摘要不符0**。核验固定提交：`741cf01df7f515def3cdd56eea378c7cbb03a709`。

[逐项核验说明](REMOTE_UPLOAD_VERIFICATION.json)覆盖原有全部归档、分片、索引和说明，既有数据无需重复上传。此说明和链接修订是后续新增元数据，不冒充原实验产物。

截图中的红色`1/2`是自动检查结果：`test=success`、`pip-audit=failure`，**不是只上传一半或归档丢失**。三个PR当时也均为Draft；本次上传核验完成后转为Ready for review，仍需维护者审阅合并。没有修改CI、忽略更多安全告警、升级冻结依赖或改写历史实验来让红叉消失。

pip-audit完整日志访问受限，现有权限只能确认作业名称、失败结论和退出码，不能声称已经查明具体依赖问题。维护者可沿PR Checks进入相应作业调查。上传完整和CI通过、合并到main是三件不同的事。

## 本PR材料及结果边界

27次Control基线782个源文件的封存/关联、A007完整原ZIP及其491个成员清单、A001–A006六包409个留存文件均已上传。前六次补充入口：[full_gold_data_to_d3_attempts001_006](full_gold_data_to_d3_attempts001_006/README.md)。

A001–A007属于同一Full Gold Data-to-D3实验槽位，A007为新启动的第7次尝试，不是Checkpoint续跑。前六次基础设施/评分无效分类、A007原生Verifier超时和projected报告均保留，不当作新有效PASS/FAIL。A007原ZIPSHA256仍为`059e34a82a10b61e27f177b2e019b4140a38252cb56eb36a6b8f77869dfeeb62`。
