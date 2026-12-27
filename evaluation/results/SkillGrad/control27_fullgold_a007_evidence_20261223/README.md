# GPT-5.2 Control基线27次 + 用户指定Full Gold Data-to-D3 A007原包

> 上传完整性已复核：[全部文件下载校验与CI状态说明](UPLOAD_COMPLETION.md)。截图中的红叉不是漏传提示。

这是通知要求的**已有运行原件补档**。本次不执行模型、不运行Agent或Verifier、不重新评分、不修改原始Skill、冻结源码或正式历史成绩。固定主分支基线：`68c3be3f5df34336bff2751004d3502c84401aab`。

## 两部分材料，分别登记

| 范围 | 本次上传 | 结果边界 |
| --- | --- | --- |
| 27次已有有效Control基线 | 原请求/结果/评分、ACP/LLM、training row、留存Skill快照和附件；按现有正式native-summary精确选中 | 保留原有{'valid_fail': 20, 'valid_pass': 7}；不是19个Repair条件，也不新增修复轮 |
| `SkillGrad-D3-FullGold-A007-20261211.zip` | 用户截图指定的完整ZIP原件，491成员，附逐文件SHA256和可浏览运行记录 | 原生Verifier超时，reward=null；包内另有15/15通过的projected报告，不能静默替代原生判决 |

**后续授权补充：已核实A001–A007属于同一Full Gold Data-to-D3实验序列。按用户本轮条件授权，现补入[前六次留存证据](full_gold_data_to_d3_attempts001_006/README.md)。A007是新启动的第7次尝试，不是Checkpoint续跑。** 前六次均按原基础设施/评分无效分类隔离保存；A007也不加入27次有效Control分母，成员和现有槽位成绩不改。

前次[PR #151](https://github.com/linyouxue/skill-repair-benchmark/pull/151)上传的是19个Repair条件的51轮和Opus旧14题62轮，本次补其未涵盖的Control基线，二者不混算。GPT主整题补档继续位于[PR #147](https://github.com/linyouxue/skill-repair-benchmark/pull/147)。

## 27次Control：原件与正式记录的对应

- [逐运行CSV](controls/control_index.csv)、[详细索引](controls/control_index.json)、[原选版关联](controls/selection.json)。Original/Full Gold/损坏条件Control均按原身份保留；baseline修复候选轮数为0，不人为补造D/M/P。
- 每次原始`benchmark_result.json`、`result.json`、`executor_request.json`的SHA256逐项匹配固定commit的公开native-summary，共27/27。不按目录mtime或最高分重新选版。
- 782个源文件，316,477,148字节；新增封存565条路径，直接引用已有GitHub文件217条。[file_manifest](controls/file_manifest.json)保留源/发布摘要、相对路径、运行ID及原权限。
- 新内容按SHA256去重为478对象，压缩归档171,197,154字节，分片最多20MiB；对象与原路径通过manifest关联。
- [工件检查](controls/artifact_gate.json)27/27通过，检查ACP、含请求/响应与usage的LLM和training row。只认证工件结构/记录，不构成新的完整历史权限、上下文、科学有效性或reward-hacking认证。
- [源保全复核](controls/SOURCE_PRESERVATION.json)确认导出后全部782个源文件SHA256未变。没有模型调用、Verifier执行、Docker操作、安装依赖或清理缓存。
- [终态附件](controls/terminal_artifacts.json)只登记实际留存文件。附件可能是输入、截图或诊断，不等于每个任务完整交付均已留存；没有的文件不从轨迹重造。

## 用户指定A007原始ZIP

直接下载：[SkillGrad-D3-FullGold-A007-20261211.zip](full_gold_data_to_d3_a007/SkillGrad-D3-FullGold-A007-20261211.zip)。

- 原包大小：5,106,512字节；完整SHA256：`059e34a82a10b61e27f177b2e019b4140a38252cb56eb36a6b8f77869dfeeb62`。**上传ZIP与用户微信目录中的文件逐字节一致**，不重打包、不执行其中脚本。
- 包内491个文件，包括`OUTPUT/`的HTML/JS/CSS和数据、运行请求、ACP/LLM、输出快照、源码与环境记录、评分附件等。逐文件hash见[archive_file_manifest.json](full_gold_data_to_d3_a007/archive_file_manifest.json)。
- 可浏览：[原生benchmark结果](full_gold_data_to_d3_a007/browsable/rollout/benchmark_result.json)、[原始result](full_gold_data_to_d3_a007/browsable/rollout/result.json)、[15项测试表](full_gold_data_to_d3_a007/browsable/02_tests.csv)、[projected CTRF](full_gold_data_to_d3_a007/browsable/rollout/verifier/ctrf.projected.json)。这些浏览副本与ZIP相应成员字节相同。
- 原生记录：`full-gold-data-to-d3-a007`，`vllm/gpt-5.2`，`execution_ok=false`，`reward=null`，`verifier crashed: Command timed out after 180 seconds`。包内projected报告记载15/15，但不能据此改写原生JSON为PASS；本PR保留两种记录及限制，不做新评分。
- 当前工件门检查结果和原包保全见[archive_acceptance.json](full_gold_data_to_d3_a007/archive_acceptance.json)。因为原生评分器失败，本归档单独隔离为历史证据，不当作新增有效实验或已验收训练数据。

## 下载、恢复和校验

27次Control的新归档是`objects/<SHA256>`去重格式，不能直接解压当作原路径。恢复工具只用Python标准库、只写全新空目录、不执行任务代码：

```bash
python controls/restore.py /path/to/new-controls --fetch-missing
python controls/restore.py /path/to/new-one --control-id condition-single-flink-query-RI-001 --fetch-missing
```

`--verify-only`只验证；默认拒绝覆盖非空目录。缺失分片从本PR分支下载，既有文件固定引用基线commit；所有实际下载字节都核对大小和SHA256。恢复单题可能需要读取多个去重归档组。

A007为普通ZIP，直接解压到独立新目录即可。不要运行包内脚本来查看本次结果。

整体校验：[SHA256SUMS](SHA256SUMS)、[VALIDATION.json](VALIDATION.json)；前六次新增原件的完整恢复和来源校验见[补充VALIDATION](full_gold_data_to_d3_attempts001_006/VALIDATION.json)。秘密文件、possible_solutions、隐藏Gold/Oracle目录、任务Verifier源码和缓存不从VM导出；A007整包逐成员安全检查后保留，源码中的6处环境变量映射/重放占位符/注释样例已复核为误报，没有改写原包。

## 本次没有做的事

不重跑27次基线、A001–A007；不把新补的前六次无效尝试计为有效成绩；不修改CONTROL/REPAIR membership、统计分母和旧成绩；不上传迁移镜像、宿主依赖或无关实验目录。缺失终态产物仍按实际保留披露。

本PR仅新增此独立目录，等待人工审核合并，不直接写main。
