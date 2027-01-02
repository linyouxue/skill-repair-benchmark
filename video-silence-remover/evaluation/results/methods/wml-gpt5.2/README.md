# 教学视频去静音 · WML 评测记录

计分 36/36 次，泛化均值 **20.65%**。 [逐次索引](runs.json) · [分组汇总](summary.json) · [冻结 Skill](../../../../result/wml-gpt5.2/skills/)

| 分组 | 计分次数 | 均值 ± 样本标准差 |
|---|---:|---:|
| group_00 | 9/9 | 31.53 ± 16.99% |
| group_01 | 9/9 | 12.18 ± 15.50% |
| group_02 | 9/9 | 32.34 ± 8.74% |
| group_03 | 9/9 | 17.42 ± 5.66% |

每次重复先合并 3 道题的命中数和分母，再对 3 次重复计算均值与样本标准差。

## 轨迹和评分

新增归档 36 条，原生验证通过 36 条。新增评测使用 GPT-5.2 xhigh，最多 60 个父迭代。正式评测每次预载 7 个 Skill，显式调用合计 1 次。

新增的每个运行目录含 `run.json`、执行器请求和结果、计时、评分、ACP 与 LLM 轨迹和训练行。对 `.xz` 文件就地解压后可用仓库的 `validate_run_artifacts.py` 检查。索引路径相对任务根目录。原始工作区保留在服务器，公开副本隐藏凭据和私有路径。

保留区间评分和交付指纹，未重复上传视频及音频。

[排除的尝试](excluded_attempts.json)不进入计分分母。

## 需单列复核

以下运行耗尽纯文本续答后预告下一步，未调用 finish 且未提交。按本次历史执行器口径暂保留零分，列出供独立审核。结构校验通过不代表任务完成。

- [wt1-vi-w1-g0-c02-r1-a01](group_00/case_02/run_01/run.json)，4/60 步。
- [wt1-vi-w1-g0-c03-r2-a01](group_00/case_03/run_02/run.json)，5/60 步。
- [wt1-vi-w1-g1-c01-r3-a01](group_01/case_01/run_03/run.json)，4/60 步。
- [wt1-vi-w1-g1-c02-r1-a01](group_01/case_02/run_01/run.json)，5/60 步。
- [wt1-vi-w1-g1-c03-r2-a01](group_01/case_03/run_02/run.json)，4/60 步。
- [wt1-vi-w1-g2-c01-r3-a01](group_02/case_01/run_03/run.json)，4/60 步。
- [wt1-vi-w1-g2-c02-r1-a01](group_02/case_02/run_01/run.json)，6/60 步。
- [wt1-vi-w1-g3-c01-r2-a01](group_03/case_01/run_02/run.json)，9/60 步。
