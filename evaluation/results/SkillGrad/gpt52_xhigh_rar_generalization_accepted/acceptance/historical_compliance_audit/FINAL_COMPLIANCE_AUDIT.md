# RaR GPT-5.2 xhigh 最终合规性核查

总体结论：**UNVERIFIED（仅缺证据，未发现明确实验规则违规）**。
七个顶层关键项PASS；Verifier逐项成绩与源码一致，但历史进程原始退出码缺少独立回执，因此Verifier完整审计及总体验收保留UNVERIFIED。
本审计未运行Agent、D/M/P、训练、泛化、Official Verifier或模型API；没有修改原实验文件。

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
MODEL_GENERATION_REQUESTS_THIS_AUDIT = 0
FORMAL_ATTEMPTS_THIS_AUDIT = 0
OFFICIAL_VERIFIER_RUNS_THIS_AUDIT = 0
EXPERIMENT_SOURCE_FILES_MODIFIED = NO
```

## 自动迭代与恢复

|执行|原生迭代/上限|本轮Agent物理请求|其中失败|终止|官方得分|
|---|---:|---:|---:|---|---:|
|rar-train-r01-a08|60/60|27|2|max_iterations|23/43|
|rar-train-r02-a10|60/60|60|0|max_iterations|17/43|
|rar-train-r03-a08|43/60|46|3|end_turn|27/43|
|rar-train-r04-a08|60/60|60|0|max_iterations|16/43|
|rar-train-r05-a08|42/60|43|1|end_turn|43/43|
|rar-group_01-a08|47/60|52|5|end_turn|27/43|
|rar-group_02-a08|60/60|63|3|max_iterations|43/43|
|rar-group_03-a08|50/60|52|2|end_turn|43/43|

表中物理请求只统计本轮各Agent阶段，不含D/M/P；失败替代的物理HTTP不能等同于原生迭代。
第1轮继承父Session的32对Action/Observation原始事件，逐文件保持前缀一致；历史按35次迭代占用，剩余25次实际产生25对新工具事件，原生最终总计60/60。未通过新Attempt重置上限。
其余原生迭代分别60、43、60、42、47、60、50，均≤60。
对所有461物理请求独立核对开始/结束时间，未发现本地上游重叠；同逻辑替代输入哈希完全一致，replacement_of前后对应。原生Session工具调用ID无重复、每个Action有对应Observation；不同测试组也没有共享工具调用ID。
这证明恢复未重新投递既有提交事件，不承诺Agent没有主动重复类似命令。超时请求的上游实际执行与账单仍UNKNOWN。
第2轮D恢复仅沿用已完成read_file输出，M交接恢复保留4个只读输出；本地409未发送上游请求，未消耗模型物理请求。未重做已成功D/M/P。

## Skill S0至S5

|版本|SkillGrad完整树SHA-256|BenchmarkExecutor完整包SHA-256|
|---|---|---|
|S0|e8b6e1943c652826420e5bd4612562043c4f1f9f970c150088f4091effb1a368|d63388fec63e8aa1bed7e9484ff2413cd7e767602e7ed4a59c335509fcef1731|
|S1|c2365efdbfb9e1e8b9d22c891e0d2071817b49f2309223f340551e542c553992|5d055ed5d5ab476bea84076875e1f2acc8462da7ba2d1a14910a97b324218592|
|S2|0cfe8f57deb9f96d344a5625cd953433b7187e9466d71c786748e4eadcb08037|e80069066075afaf06dca43dd6a0bb4f3fef1aced6aa69b87ba688ace1c74196|
|S3|9b97a7704f230b4c10810b2169e42f2f92d2f06e6dca952bf4b8a14e65b463fa|b29aeed1cb38cb97e69e6ce7ef85569c09ac6f5b4f9e8c16e7912ed8ab7b33e8|
|S4|650aaaa2013d48fbe152fe03ca35d53d6cd7349c673917f2b4a972e462f455f1|1718bbe1effdc86e9228a881f48f1fb92f32f9d36447b6e5f9ee121ad1f513f3|
|S5|b48a0ffb9e607f62f7d02d5db4608e46ded965ea993d2de1d6d8b1e6ec37c0e8|00a60156bb5f5bcfa43832ca278aeb464871c7fde15e0c6e26462edf93b4297e|

两种哈希序列化算法不同，不能直接比较字符串；本次分别独立重算后均与相应Manifest及实际加载事件一致。
五个round_input_manifest逐项验证trajectory、当前Skill、Diagnosis、前序Momentum、当前Momentum和输出Skill的实际字节。
D/M/P原始tool_call/tool_output被读取；最后write_file的实际content哈希与S1至S5最终文件一致。每轮BenchmarkExecutor inputs/skills完整内容及ACP observed_skill_bundle_sha256对应本轮候选Skill。
第1轮D/M/P复用formal-run-01成功材料，没有重复生成；第2轮训练诊断使用补齐的第1轮完整原生轨迹。后续各轮只承接上一轮训练轨迹和Momentum。
最终FINAL_SKILL完整内容等于训练第5轮S5，不是另选测试高分版本。证据见SKILL_INHERITANCE_AUDIT.json与evidence/DMP_TOOL_ACCESS_BOUNDARIES.json。

## 泛化隔离

三组first-wire messages均仅system,user，无历史assistant或tool消息；3个独立Session ID、工作区、容器网络和输入副本。
SOURCE_SHA256.json逐一对应各自冻结test-rar.xlsx、gold-prices.xlsx；完整Skill加载哈希一致。
全部训练物理请求结束后才出现第一组测试请求，之后无D/M/P训练调用；S5完整内容仍与冻结Manifest一致。
原始Skill完整装载及工具路径记录没有成功读取测试Gold、expected_output或Verifier源码到训练阶段的证据；缺失/拒绝读取的猜测路径不被误判为数据泄露。
测试01=27/43，02=43/43，03=43/43均为首次有效完成结果，没有为提升成绩重跑。

## 官方评分及唯一关键证据缺口

8组accuracy.json全部43项，逐项名字/正确性与CTRF tests完全对应，汇总、reward.txt、RUN_STATE结果及stdout一致；无skip/pending。
8份交付Excel与对应Agent artifacts/task-output及实际Verifier输出挂载源逐字节一致。
从8次有效评分所用保留容器只读提取score_accuracy.py、test.sh、expected_output.json，和各自冻结task-export逐文件SHA-256相同；24个上游源文件以及5份历史清单1421项也未变化。
第1轮原Agent评分加固错误仍保留，独立rar-r01-v02只补Verifier；其Excel SHA与原输出完全一致，未重跑Agent。CTRF_RESULTS中round_01与rar-r01-v02是同一评分副本，不能重复计作两个结果。

**未独立取得：8次有效Verifier进程的原始Docker exec返回码。**
result.json中的verifier_error=null、完整CTRF及reward能证明原生Runner接受了有效评分，但不能证明精确退出码为0：
verifier_core.py明确允许test_return_code非零但产生新reward时接受分数。保留容器Exited(137)是清理停止状态，也不能冒充评分脚本退出码。
因此本审计将该子项与顶层VERIFIER_INTEGRITY标为UNVERIFIED；没有将任何执行标为FAIL，也没有否定这些原始分数。
最小补证见FINAL_ACCEPTANCE_DECISION.md。未安排重跑、重新评分或新模型调用。

## 模型、请求及费用

实际461份wire请求均为gpt-5.2@AZUREOPENAI-default、Chat Completions、reasoning_effort=xhigh；继承父run的51份实际请求模型与effort也符合。
成功SSE含DONE；Usage原始事件与逐请求CSV对应。每个请求重新计算tokenizer估算及Guard条件，未发现超限继续派发。
当前TATU路由的400000上下文取自已保存目录声明；本审计仅证实配置Guard和实际请求符合，不宣称独立验证了上游真实最大容量，也不将它当作单独新违规。
新增461=437成功+24失败，其中18 ReadTimeout、6 HTTP错误；24次Usage UNKNOWN不置零。本轮已知输入16086382、输出1139749，合计17226131 Token。历史51保留，累计512；历史5次UNKNOWN与新增24次分别保留。
上游Azure Resource身份、真实完整账单依旧未独立取得；此前负责人已接受TATU MaaS路由，费用UNKNOWN不单独影响实验方法有效性。

## 核查方式与限制

只读原始证据、重新计算哈希、解析原始请求/SSE、比较D/M/P实际tool内容、Session原生事件、任务输入和保留Verifier容器文件；未调用原执行入口。
结论范围为留存的正式执行证据，不能证明日志之外不存在任何行为。本轮对缺失进程退出码保持UNVERIFIED，不生成事后成功回执。
原始VM/HTTP墙钟时间原样保留；存在与客户端日期偏移的既有记录，审计未重写时间，顺序使用各原始记录核验。

审计结束复核：原实验5276个清单文件及请求追加日志逐字节保持不变；本轮模型请求0、Verifier执行0。详见evidence/SOURCE_IMMUTABILITY_AND_ZERO_CALLS.json。
