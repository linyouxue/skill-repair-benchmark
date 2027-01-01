# 最终验收决定

**OVERALL_EXPERIMENT_COMPLIANCE = UNVERIFIED**

没有发现明确违反实验规则的证据。7个顶层项PASS；仅Verifier原始进程退出码缺独立记录，VERIFIER_INTEGRITY=UNVERIFIED。
5轮训练分数23、17、27、16、43/43，三个泛化分数27、43、43/43与原始逐项CTRF一致，结果按现状保留。
不签发“全部关键项PASS”的最终合规验收，不改变既有冻结S5，不撤销或覆盖成绩，不标任何轮次正式FAIL，不自动重跑。

```ini
MODEL_AND_REASONING = PASS
AGENT_ITERATION_BUDGET = PASS
AUTOMATIC_RECOVERY_INTEGRITY = PASS
SKILL_INHERITANCE_S0_S5 = PASS
TRAINING_ROUND_VALIDITY = PASS
GENERALIZATION_ISOLATION = PASS
VERIFIER_INTEGRITY = UNVERIFIED
REQUEST_ACCOUNTING = PASS
OVERALL_EXPERIMENT_COMPLIANCE = UNVERIFIED
RESULTS_RETAINED = YES
EXISTING_S5_FREEZE_UNCHANGED = YES
NEW_UNCONDITIONAL_ACCEPTANCE_FREEZE = NOT_ISSUED
MODEL_GENERATION_REQUESTS_THIS_AUDIT = 0
OFFICIAL_VERIFIER_RUNS_THIS_AUDIT = 0
```

## 最小补证

只需要已有的8次有效Verifier执行之Docker exec/SDK返回对象或完整执行日志，包含：
rollout_id、Verifier命令、exec_id（若有）、实际return_code、时间/关联ID；能关联既有Excel哈希及CTRF输出。
有效评分调用ID：

- 训练1：rar-r01-v02（不是最初加固失败的rar-train-r01-a08）。
- 训练2：rar-train-r02-a10。
- 训练3：rar-train-r03-a08。
- 训练4：rar-train-r04-a08。
- 训练5：rar-train-r05-a08。
- 三组测试：rar-group_01-a08、rar-group_02-a08、rar-group_03-a08。

原始目录：
source://rar-experiment/formal-run-03/jobs/rar-verifier-recovery/rar-r01-v02/
source://rar-experiment/formal-run-03/jobs/rar-formal-skillgrad/<对应rollout_id>/
以及原始Executor/容器运行日志的外部留存位置（若当时收集）。
本次已搜索上述目录、原运行顶层日志、results.jsonl和trainer记录，未找到独立退出码回执。
缺口分析：source://rar-experiment/formal-run-03-final-compliance-audit/evidence/VERIFIER_EXIT_CODE_EVIDENCE_SEARCH.json。

不要重新运行Verifier或模型来伪造历史退出码。若没有历史留存，该事实只能保持UNVERIFIED；是否按原生BenchFlow“新鲜有效reward/CTRF即成立”的契约接受这一证据限制，需要单独明确决定，不能由审计擅自改成PASS。
确切退出码未知不等于Verifier失败；且原协议允许非零退出同时保留有效评分，不应仅因非零数值自动否定成绩。

## 不构成单独方法否决项

真实完整费用UNKNOWN、上游Azure Resource身份未独立确认、目录上下文上限未独立压测，均保持披露；本轮不重做Provider资格验证，不安排补跑。

审计结束复核：原实验5276个清单文件及请求追加日志逐字节保持不变；本轮模型请求0、Verifier执行0。详见evidence/SOURCE_IMMUTABILITY_AND_ZERO_CALLS.json。
