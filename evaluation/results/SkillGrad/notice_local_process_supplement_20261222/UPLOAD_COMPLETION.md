# PR #151 上传完成与检查状态

截至2026-12-25，本PR已有**181个发布文件、769,967,634字节**均已实际从GitHub下载并核对完整SHA256、字节数及Git对象身份，**缺失0、摘要不符0**。核验固定提交：`599a9d48e3c95c6161d321fd836342ada9b0c2de`。

[逐项核验说明](REMOTE_UPLOAD_VERIFICATION.json)覆盖原有全部归档、分片、索引和说明，既有数据无需重复上传。此说明和链接修订是后续新增元数据，不冒充原实验产物。

截图中的红色`1/2`是自动检查结果：`test=success`、`pip-audit=failure`，**不是只上传一半或归档丢失**。三个PR当时也均为Draft；本次上传核验完成后转为Ready for review，仍需维护者审阅合并。没有修改CI、忽略更多安全告警、升级冻结依赖或改写历史实验来让红叉消失。

pip-audit完整日志访问受限，现有权限只能确认作业名称、失败结论和退出码，不能声称已经查明具体依赖问题。维护者可沿PR Checks进入相应作业调查。上传完整和CI通过、合并到main是三件不同的事。

## 本PR材料及外部已上传文件

19个GPT Repair条件51轮、Opus旧14题62轮、113份派生diff和留存附件均已上传。小票正式9份Excel及2份补评分报告已在原目录，本PR按固定commit关联。

此前未在本包重复封存的6份大型小票LLM日志，现已逐run匹配既有Release索引，并核对归档大小及公开SHA256。逐个下载链接：[JPG_EXISTING_RELEASE_MAP.json](JPG_EXISTING_RELEASE_MAP.json)。这些归档早已上传到Release，无需再复制到本PR。此处核对的是Release索引及asset元数据，没有重新展开所有大型日志成员。

Druid S1–S5、Syzkaller S1–S3已补入[PR #147的两题原件目录](https://github.com/linyouxue/skill-repair-benchmark/tree/1329e85a5acc1911a0fad73f546fff28b5125fbc/evaluation/results/SkillGrad/main31_process_evidence_20261222/recovered_two_task_chains)。本PR过去“另一VM待导出”的说法现已更新，不重复上传。

Seismic完整链仍按原范围单独登记，当前本机只有少量基线副本；没有把别的任务/模型替代进来。已有终态交付只按保留文件登记。
