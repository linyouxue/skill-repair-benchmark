# PR #147 上传完成与检查状态

截至2026-12-25，本PR已有**250个发布文件、841,001,736字节**均已实际从GitHub下载并核对完整SHA256、字节数及Git对象身份，**缺失0、摘要不符0**。核验固定提交：`1329e85a5acc1911a0fad73f546fff28b5125fbc`。

[逐项核验说明](REMOTE_UPLOAD_VERIFICATION.json)覆盖原有全部归档、分片、索引和说明，既有数据无需重复上传。此说明和链接修订是后续新增元数据，不冒充原实验产物。

截图中的红色`1/2`是自动检查结果：`test=success`、`pip-audit=failure`，**不是只上传一半或归档丢失**。三个PR当时也均为Draft；本次上传核验完成后转为Ready for review，仍需维护者审阅合并。没有修改CI、忽略更多安全告警、升级冻结依赖或改写历史实验来让红叉消失。

pip-audit完整日志访问受限，现有权限只能确认作业名称、失败结论和退出码，不能声称已经查明具体依赖问题。维护者可沿PR Checks进入相应作业调查。上传完整和CI通过、合并到main是三件不同的事。

## 本PR材料及保留缺口

原29题119轮和Druid/Syzkaller新增8轮均已有文件：总31题过程关联、127个原记录canonical修复轮次。两题原始链入口：[recovered_two_task_chains](recovered_two_task_chains/README.md)。

Azure BGP、Lab-unit、Energy-market、Dynamic-object四题S1仍缺Patcher原始日志。这是历史留存缺件，不是已打包文件漏传；不从轨迹重造。独立终态交付仍只按实存文件索引，不能把上传包校验通过等同每题全部历史产物齐全。
