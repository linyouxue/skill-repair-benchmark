# Flink 作业阶段统计 · WML 评测记录

计分 12/12 次，泛化均值 **69.96%**。 [逐次索引](runs.json) · [分组汇总](summary.json) · [冻结 Skill](../../../../result/wml-gpt5.2/skills/)

| 分组 | 计分次数 | 均值 ± 样本标准差 |
|---|---:|---:|
| repair | 3/3 | 80.41 ± 13.43% |
| scale | 3/3 | 48.26 ± 41.80% |
| stages | 3/3 | 81.50 ± 12.52% |
| combined | 3/3 | 80.14 ± 13.54% |

每组首次请求未指定推理强度，4 条旧记录的响应均回显 high。新增 8 条使用 xhigh，按混合口径计分。stages 第 3 次采用 `fwml0102-stages-r03-a02`。按用户要求重跑 scale 第 2 次。原提交正常结束后运行失败，新提交用满 60 步，因多处 Java 类型无法解析而[编译失败](scale/fwml0102-scale-r02-a02/verifier/maven.stdout)。两次均为 0/2648，仅新提交计分。替换前后泛化均值均为 69.96%。

## 轨迹和评分

新增归档 8 条，原生验证通过 8 条。新增评测使用 GPT-5.2 xhigh，最多 60 个父迭代。正式评测每次预载 2 个 Skill，显式调用合计 0 次。

新增的每个运行目录含 `run.json`、执行器请求和结果、计时、评分、ACP 与 LLM 轨迹和训练行。对 `.xz` 文件就地解压后可用仓库的 `validate_run_artifacts.py` 检查。索引路径相对任务根目录。原始工作区保留在服务器，公开副本隐藏凭据和私有路径。

[排除的尝试](excluded_attempts.json)不进入计分分母。

## 复审替换记录

| 前次运行 | 处理原因 | 采用的运行 | 命中 / 总数 |
|---|---|---|---:|
| [`fwml0102-scale-r02-a01`](https://github.com/linyouxue/skill-repair-benchmark/blob/5fd877cb84a0cbac95a1e800d963738f837db043/flink-query/evaluation/results/methods/wml-gpt5.2/scale/fwml0102-scale-r02-a01/run.json) | 用户指定替换已正常提交的零分。原程序强制 BATCH，启动失败 | [`fwml0102-scale-r02-a02`](scale/fwml0102-scale-r02-a02/run.json) | 0/2648 |
