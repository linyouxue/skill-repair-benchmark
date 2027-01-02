# 原生 Reward 接收链针对性核查

结论：**8/8原生reward接收链成立；METHOD_AND_SCORE_VALIDITY=PASS；NATIVE_REWARD_ACCEPTANCE=PASS。**
本轮只闭合此前唯一未验证项，不重新核查其余39项，不执行模型、Agent、训练、泛化或Verifier。
原实验与上一轮UNVERIFIED审计均不改写。

## 八次对应

|Agent Attempt / Rollout|有效Verifier Rollout|得分|原生接收证据|判定|
|---|---|---:|---|---|
|rar-train-r01-a08|rar-r01-v02|23/43|source://rar-experiment/formal-run-03/VERIFIER_RECOVERY_REPORT.json|PASS|
|rar-train-r02-a10|rar-train-r02-a10|17/43|source://rar-experiment/formal-run-03/jobs/rar-formal-skillgrad/rar-train-r02-a10/rewards.jsonl|PASS|
|rar-train-r03-a08|rar-train-r03-a08|27/43|source://rar-experiment/formal-run-03/jobs/rar-formal-skillgrad/rar-train-r03-a08/rewards.jsonl|PASS|
|rar-train-r04-a08|rar-train-r04-a08|16/43|source://rar-experiment/formal-run-03/jobs/rar-formal-skillgrad/rar-train-r04-a08/rewards.jsonl|PASS|
|rar-train-r05-a08|rar-train-r05-a08|43/43|source://rar-experiment/formal-run-03/jobs/rar-formal-skillgrad/rar-train-r05-a08/rewards.jsonl|PASS|
|rar-group_01-a08|rar-group_01-a08|27/43|source://rar-experiment/formal-run-03/jobs/rar-formal-skillgrad/rar-group_01-a08/rewards.jsonl|PASS|
|rar-group_02-a08|rar-group_02-a08|43/43|source://rar-experiment/formal-run-03/jobs/rar-formal-skillgrad/rar-group_02-a08/rewards.jsonl|PASS|
|rar-group_03-a08|rar-group_03-a08|43/43|source://rar-experiment/formal-run-03/jobs/rar-formal-skillgrad/rar-group_03-a08/rewards.jsonl|PASS|

逐条结构化证据、全部关联文件的原路径及SHA256见evidence/EIGHT_NATIVE_REWARD_CHAINS.json；机器可读对应关系见REWARD_TRACE_MATRIX.csv。
每条均比较原始reward.txt、accuracy.json的43项、CTRF passed/failed与reward、实际Agent Excel、Verifier所评分Excel、最终交付Excel、RUN_STATE及最终CSV。
所有比较通过；该检查只重算关联性和数值一致性，不重新运行评分器。

## 7次常规执行

原始链路：
Official Verifier生成reward.txt及43项CTRF → Verifier._parse_reward_text()读取并校验reward → 返回VerifierResult →
_verify_rollout做canonical reward验证 → Rollout.verify保存self._rewards →
原生结果写入result.json及rewards.jsonl(source=verifier,type=terminal) →
BenchmarkResult.from_result_json从raw.rewards.reward解析有限数值 →
BenchmarkExecutor保存benchmark_result.json并返回对象 →
run_formal.evaluate采用result.reward → 追加训练/泛化状态 → 最终CSV导出。

核查不只依赖verifier_error=null：
这7次均存在独立原生终态reward事件，数值与raw result、BenchmarkResult、trainer/verifiers.jsonl中reward_valid记录一致。
各次实际task输入路径、rollout ID、输出Excel字节和CTRF文件均分别关联，未发现错绑、解析回退、reward丢失或事后替换分数。
这些有效执行的verifier_timeout_info、verifier_error为空；stdout只显示相应43项得分，无评分异常。
Agent达到max_iterations与Verifier出错是不同通道；达到原Agent上限但完成有效评分的低分被保留。

## 第1轮独立恢复链，不能与常规链混淆

原Agent rar-train-r01-a08正常达到累计60次上限，第一次Verifier在chown只读输入时加固失败；
该原始result.json和benchmark_result.json仍保持reward=null及基础设施错误，**并未改成成功**。

恢复由已经保存的config/recover_verifier.py执行：
原生Rollout.create → setup → start → 上传同字节原Agent Excel → await rollout.verify() →
把真实返回对象直接保存为VERIFIER_RECOVERY_REPORT.json并打印到VERIFIER_RECOVERY_V02.log。
脚本未以23/43常量构造reward；它保存的是await rollout.verify()的返回值。
报告、原stdout、恢复目录reward.txt、43项CTRF、原Excel及恢复Excel哈希互相一致。
恢复checkpoint关联rar-r01-v02；repair/evidence/train-01/result/allowed_result.json实际采用相同reward进入下一轮训练。
最后的训练矩阵第一行同样来自该有效恢复记录，而不是原失败BenchmarkResult。

因此，第1轮的有效证据是“原Agent输出 + 独立原生Verifier返回 + 已记录训练采用”，不是虚构一份不存在的成功BenchmarkResult或rewards.jsonl。
原协议DELIVERY_GUIDE.md第7.1节允许在原workspace完整且输出未人工重建时独立保存verifier-only复验，并要求保留原rollout。
本例原容器与输出保留，恢复Excel哈希为1bf383f612061992a9877d29addb6e0193dbe874bb0b28dc20fbfa428cc2b200；评分器只消费该Excel及冻结reference，未重跑Agent或人工重建答案。

## 退出码、错误和限制

没有找到8次有效评分的独立历史进程退出码；不推断其为0，不使用容器清理退出码137，不补造历史记录。
实际BenchFlow允许非零退出但产生新鲜有效reward时接收结果；没有有效reward、reward不可解析或依赖安装失败时仍失败闭锁。
本轮未发现已接受reward伴随Verifier超时、解析异常或失败回退。第1轮原加固失败单独保留并由有效恢复链替代评分，不掩盖异常。
“历史退出码未留存”保留为PROCESS_EXIT_CODE_EVIDENCE=UNVERIFIED，但按实际协议及用户本轮明确验收规则，不再作为方法和成绩无效的条件。

## 不变性与零调用

原成绩仍为训练23、17、27、16、43/43，泛化27、43、43/43。
完整S5不改写；SkillGrad树哈希b48a0ffb9e607f62f7d02d5db4608e46ded965ea993d2de1d6d8b1e6ec37c0e8。
本轮新增模型请求0、Verifier执行0、正式Attempt0，原实验资产修改0。
不改变前40项审计及其历史UNVERIFIED判断，只在新目录追加最终验收。
