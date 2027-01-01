# RaR GPT-5.2 xhigh 最终验收决定

**情况A成立：PASS_WITH_DOCUMENTED_LIMITATION。**

实验方法与成绩验收通过，但历史Verifier进程退出码未独立留存。
8次Official Verifier的真实43项结果、对应Excel及原生reward接收/采用链均已证明；实际协议不强制独立保存退出码。
没有因追求PASS放宽实际评分规则，也没有重跑任何实验。

    METHOD_AND_SCORE_VALIDITY = PASS
    NATIVE_REWARD_ACCEPTANCE = PASS
    PROCESS_EXIT_CODE_EVIDENCE = UNVERIFIED
    OVERALL_EXPERIMENT_ACCEPTANCE = PASS_WITH_DOCUMENTED_LIMITATION
    EXPERIMENT_RESULTS = FORMALLY_ACCEPTED_AND_FROZEN
    MODEL_GENERATION_REQUESTS_THIS_ROUND = 0
    OFFICIAL_VERIFIER_RUNS_THIS_ROUND = 0
    ORIGINAL_EXPERIMENT_ASSETS_MODIFIED = 0

正式冻结：
- 5轮训练：23、17、27、16、43 / 43。
- 3组泛化：27、43、43 / 43。
- 完整最终Skill：S5，SkillGrad树SHA256=b48a0ffb9e607f62f7d02d5db4608e46ded965ea993d2de1d6d8b1e6ec37c0e8。
- 原始输入、Excel、CTRF、轨迹、请求账本和历史记录保持不变；可用于后续实验对比与论文分析。

第1轮必须如实记载为原Agent输出的独立原生Verifier恢复得分，不能把原失败BenchmarkResult改写为成功。
原审计40项记录及UNVERIFIED报告原样保留：source://rar-experiment/formal-run-03-final-compliance-audit/FINAL_ACCEPTANCE_DECISION.md。
本决定是依据本轮指定的原生reward接收标准所作的追加验收，不覆盖历史判断。

## 必须随结果披露的限制

8次有效评分的历史进程退出码UNKNOWN；不能声称已独立核实为0。
BenchFlow0.6.7实际代码允许非零退出但产生有效reward。每次43项CTRF、实际Excel、reward及原生采用记录一致，故缺少独立rc不单独否定方法与成绩。
不补跑或重新构造历史rc。

## 冻结依据

EXPERIMENT_FREEZE_MANIFEST.json记录完整S5逐文件哈希、8次成绩、原始Excel/CTRF/reward/接收事件哈希、原实验与前审计manifest哈希。
验收证据：NATIVE_REWARD_ACCEPTANCE_AUDIT.md、REWARD_TRACE_MATRIX.csv、BENCHFLOW_EXIT_CODE_RULES.md及evidence/EIGHT_NATIVE_REWARD_CHAINS.json。
