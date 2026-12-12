# Flink 原始 Skill 的 combined 组

第 2 次采用北大服务器的独立重跑，模型为 Tatu GPT-5.2 xhigh，预加载两份原始 Skill，显式调用次数为 0。模型用完 60 步，最后三次工具调用均执行成功。Maven 编译通过，Flink 生成了可评分的输出。

| 次序 | 运行编号 | 答对项数 | 正确率 |
|---|---|---:|---:|
| 1 | [flink-full-original-skill-combined-r01](flink-full-original-skill-combined-r01/run.json) | 1,922/2,648 | 72.58% |
| 2 | [flink-full-original-skill-combined-r02-rerun-20261212](flink-full-original-skill-combined-r02-rerun-20261212/run.json) | 1,919/2,648 | 72.47% |
| 3 | [flink-combined-maven-original-skill-r03-20261212](flink-combined-maven-original-skill-r03-20261212/run.json) | 1,923/2,648 | 72.62% |

本组均值为 **72.56%**，原始 Skill 的三组泛化等权均值为 **72.35%**。第 3 次采用离线 Maven 补测。模型用满 60 步后评分准备超时，已从原容器保存的工作区补评分。[第 3 次原记录](flink-full-original-skill-combined-r03-checkpoint-01/run.json)为 0 分，保留供追溯。

[第 2 次轨迹](flink-full-original-skill-combined-r02-rerun-20261212/trajectory/) · [逐项评分](flink-full-original-skill-combined-r02-rerun-20261212/verifier/accuracy.json) · [实际输出](flink-full-original-skill-combined-r02-rerun-20261212/verifier/actual-flink.txt) · [Java 源码与 JAR](https://github.com/linyouxue/skill-repair-benchmark/releases/download/flink-v2-evidence-20261118/flink-full-original-skill-combined-r02-rerun-20261212-workspace.tar.xz) · [汇总结果](../../summary.json)
