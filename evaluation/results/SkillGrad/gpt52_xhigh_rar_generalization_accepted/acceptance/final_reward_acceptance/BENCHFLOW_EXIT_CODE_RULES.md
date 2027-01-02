# 实际 BenchFlow 的退出码与 Reward 规则

## 版本与核查范围

实际环境发行元数据：BenchFlow **0.6.7**。
原执行executor_request.json记录base_commit=aadad44acf27f193df98f438443116d514f51fb8，protocol_id=skillrepair-v1，protocol_version=2。
原执行使用本地已接受的源码适配；本核查读取实际解析路径，并将完整源码只读复制到evidence/source/供复核。
源码路径、SHA256及逐行摘录见evidence/SOURCE_PATHS_AND_CODE_EXCERPTS.json。
本轮没有换装、编译、执行评分器或重新进行环境资格验证。

## 实际代码路径

1. source://benchmark-repository/src/benchflow/task/verifier_core.py:392–408：verify先清理旧reward输出，再选择脚本评分器，防止沿用过期reward。
2. 同文件:611–628：实际执行test脚本，读取test_return_code。
3. 同文件:660–673：若stdout出现依赖安装失败，失败闭锁，已有reward也不作为可信评分。
4. 同文件:675–690：非零test_return_code同时存在本次reward文件时，警告并明确accepting reward。
5. 同文件:692–712：解析reward.json或reward.txt；没有reward则抛错，成功返回VerifierResult。
6. 同文件:259–277：空文件、非数值及不合法reward会触发解析/校验异常。
7. source://benchmark-repository/src/benchflow/rollout/_setup.py:487–542：等待Verifier返回并canonicalize；超时/异常变成rewards=None和Verifier错误，不生成伪成功。
8. source://benchmark-repository/src/benchflow/rollout/__init__.py:1877–1920：保存self._rewards并返回。
9. source://benchmark-repository/src/benchflow/rollout/_results.py:55–73、425–475：将接收的reward写入result.json及原生rewards.jsonl。
10. source://benchmark-repository/src/benchmark_executor/result.py:355–365：BenchmarkResult读取raw.rewards.reward并验证有限数值；source://benchmark-repository/src/benchmark_executor/executor.py:289–321保存派生BenchmarkResult。
11. source://rar-experiment/formal-run-03/config/run_formal.py:114–137、233–251：采用result.reward并追加训练/泛化状态，没有把分数写死。

## 协议要求的解释

- Verifier退出码是否必须为0？**否**，实际实现明确允许非零退出同时接收本次有效reward。
- 非零退出是否自动证明有效？**否**，仍须有可信、可解析的新鲜reward及本任务要求的评分证据。
- 是否强制独立持久化原始退出码作为有效性必要条件？**核查的实际协议、正式结果schema与任务规则中未规定此要求**。执行时读取退出码不等于要求将其作为独立结果字段持久化。
- 依据：BENCHMARK_EXECUTOR.md第5节列出正式证据与reward失败闭锁规则；DELIVERY_GUIDE.md第7.1节要求官方评分真实执行、保留错误、允许独立Verifier恢复，并明确不能只看容器退出码。
- 原RaR task.md及test.sh要求原Verifier与43项真实评分，没有另行规定必须保存Docker exec返回码收据。

7次常规reward的原生终态事件与第1轮Rollout.verify真实返回记录足以证明接收链；本轮将退出码缺失作为可披露证据限制，而不更改实际协议要求。

## 退出码搜索结果

上一轮搜索记录保留于：
source://rar-experiment/formal-run-03-final-compliance-audit/evidence/VERIFIER_EXIT_CODE_EVIDENCE_SEARCH.json
本轮读取实际原始rewards.jsonl、result.json、BenchmarkResult、trainer、恢复脚本返回日志及协议源码，未取得额外历史退出码。
**PROCESS_EXIT_CODE_EVIDENCE = UNVERIFIED**。
没有重新运行Verifier、推断历史rc=0或制作事后返回码。
