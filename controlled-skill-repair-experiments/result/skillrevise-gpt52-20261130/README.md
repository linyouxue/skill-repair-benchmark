# SkillRevise GPT-5.2 控制22条件

22/22均有权威结果（包含有效失败）。summary.json和trials逐条记录评分、运行ID、选择摘要及最终完整Skill。5位置+12留一+5多点，初始条件包通过不算优化器修复成功。

## 执行过程（2026-12-12补交）

此前本目录只提供结果摘要；现在已补充本地保存的完整过程材料，不需要重跑实验。

- [过程材料说明](process/README.md)：范围、解压方式与未保存内容的限制。
- [22条件覆盖情况](process/coverage.json)。
- [逐条件索引](process/trials/)：初始、候选、最终执行ID，诊断、效用、接受/拒绝与选择记录。
- [118个档案的校验与分片索引](process/archive_index.json)。
- [过程档案](process/evidence/)：保存的优化器输入/回复、全部候选版本、ACP/LLM轨迹、verifier分项、源码与运行配置，含隔离的旧无效尝试。

Opus控制实验已有过程材料，见[Opus说明](../skillrevise-opus47/README.md)、[压缩证据索引](../skillrevise-opus47/evidence/index.json)、[时间线](../skillrevise-opus47/trajectory_timelines/)。

本次只补交已有记录，没有新增模型或评分调用，没有人工Gold语义签字。未保存的独立检索日志等内容不补造；具体限制见process/README.md。原始凭据、私密取证和工作区不公开。
