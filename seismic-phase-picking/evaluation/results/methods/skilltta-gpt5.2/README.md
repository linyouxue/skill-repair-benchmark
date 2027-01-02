# 地震波相位拾取 · SkillTTA 评测记录

计分 15/15 次，泛化均值 **70.33%**。 [逐次索引](runs.json) · [分组汇总](summary.json) · [冻结 Skill](../../../../result/skilltta-gpt5.2/skills/)

| 分组 | 计分次数 | 均值 ± 样本标准差 |
|---|---:|---:|
| train | 3/3 | 33.33 ± 57.74% |
| group_00 | 3/3 | 61.67 ± 39.12% |
| group_01 | 3/3 | 64.00 ± 0.00% |
| group_02 | 3/3 | 87.17 ± 1.53% |
| group_03 | 3/3 | 68.50 ± 0.50% |

原题训练采用二元奖励，四组泛化各有 3 次测量，每次 200 项。

## 轨迹和评分

新增归档 16 条，原生验证通过 15 条。新增评测使用 GPT-5.2 xhigh，最多 60 个父迭代。正式评测每次预载 5 个 Skill，显式调用合计 0 次。

新增的每个运行目录含 `run.json`、执行器请求和结果、计时、评分、ACP 与 LLM 轨迹和训练行。对 `.xz` 文件就地解压后可用仓库的 `validate_run_artifacts.py` 检查。索引路径相对任务根目录。原始工作区保留在服务器，公开副本隐藏凭据和私有路径。

[排除的尝试](excluded_attempts.json)不进入计分分母。

## 需单列复核

以下原始评分超时，训练行保持 training_ready=false。用原工作区单独补验，未调用模型。按补验得分计入，不能把原始行用作健康训练样本。详见对应运行的 verifier-replay 目录。

- [wt1-se-s2-tr-c01-r1-a01](../../../../result/skilltta-gpt5.2/evidence/training/round-2/train/run_01/run.json)，53/60 步。
