# GPT-5.2 控制实验：执行与修订过程补交

22个条件均来自已有本地记录；本次没有运行模型、重验分或重选候选。

- trials/<条件>/selection_and_execution_index.json：权威来源、全部保存尝试、初始/候选/最终执行ID与逐轮诊断、效用、选择记录。不可将最后候选或accepted标志简单等同最终保留版本。
- evidence/：每次尝试的method包包含实际保存的优化器输入/回复、全部候选版本、输入和最终Skill、命令配置、历史源码及恢复记录；同目录执行包包含ACP/LLM完整文本轨迹、usage、verifier分项、训练行及实际Skill输入。
- archive_index.json：每个包的源目录、成员数、整体SHA256与分片路径。源绝对路径仅溯源，下载后按公开相对路径查找。

包含未接受候选及保存的旧无效执行，旧无效尝试不计作有效结果；权威选择以逐条件索引为准。40MiB分片按part001、part002顺序二进制拼接，校验整体SHA后解压tar.gz。公开副本已经脱敏，SHA针对公开副本，不冒充原始字节。

未保存的中间变量不补造：原则检索、utility分项和接受理由以请求/回复、result及历史源码实际保存字段为准；没有独立检索调用日志的阶段不可声称存在逐次独立日志。起始通过的条件按原机制不进入诊断修订。没有新增人工Gold语义评测。

不含.env、镜像、VHD、应用工作区、私密取证包和可重获任务数据。当前导出脚本不是历史实验源码；历史快照在各method包batch_source及code目录，启动冻结帮助模块另保留。公开前仍需项目负责人审阅。

Opus控制22条件的既有过程材料在同级../../skillrevise-opus47：trials中的original_run/selected_run、trajectory_timelines、evidence/index.json及压缩方法记录；不是本次新增模型运行。
