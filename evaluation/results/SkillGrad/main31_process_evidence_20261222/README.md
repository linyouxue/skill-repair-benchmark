# SkillGrad GPT-5.2 MAIN31：29题过程补档＋2题原VM修复链恢复

> 上传完整性已复核：[全部文件下载校验与CI状态说明](UPLOAD_COMPLETION.md)。截图中的红叉不是漏传提示。

这是对已有正式结果的**原件补档**，不是新实验、重跑或重新评分。保留原本机29题过程补档，并补入从原VM `skillgrad-new` 找回的Druid/Syzkaller两题8轮原始修复链，当前31题均有过程材料关联。原main31三个发布目录及其评分、Skill、配置全部不改。

## 29题与31题的关系

当前固定main基线：`d883afec85cd5c4838e42bb03d1a5decff6ab155`。

| 正式发布范围 | 题数 | 本次本机原件 |
| --- | ---: | --- |
| main31_clean_20261004_finalized | 25 | 25题终态匹配 |
| main31_local_recovery_four_20261019_v1 | 4 | 4题终态匹配 |
| main31_local_recovery_two_20261112_v1 | 2 | 原VM两题8轮已导出，canonical S5/S3与正式发布字节匹配 |

因此用户记得的“本地29题”正确；31是整个正式发布范围，原本机29目录不包含另两题；另两题现通过独立VM补充目录关联。

**29/29终态本地目录和reward与当前正式发布匹配；29/29最终Skill逐文件Git对象身份完全匹配。** 索引明确分开物理源路径、现有发布路径、当前选中run和旧分支。

## 原VM两题补充

[Druid/Syzkaller原始修复链](recovered_two_task_chains/README.md)补入 **8轮、1,731个原路径、242,540,312字节**及留存重试。原29题13,977路径、119轮的归档保持原样；合计为 **15,708路径、127个原记录canonical轮次**，分开索引，不重复计入旧S2或未选中重试。

两题终态8份请求/结果/评分/ACP和32份最终Skill文件与现有正式发布逐字节匹配；24份D/M/P JSONL通过解析检查。逐文件SHA256、原绝对路径、源文件未变证明及恢复工具均在独立补充目录中。未重跑或改评分；Druid保持FAIL @ S5，Syzkaller保持PASS @ S3。

## 原29题批次内容

- 13,977个留存文件，2,338,381,649字节；保留源文件SHA256与发布SHA256。
- 119个按原final_summary记载的修复轮次：原始Skill、完整输入/候选包、留存Diagnosis/Momentum/Patcher产物、ACP/LLM、training row、原始评分及运行身份文件。
- 119份本次依据保全输入/候选生成的[辅助diff](diffs/)；不冒充当时生成的原始patch。二进制变更用hash列明。
- [逐轮索引](rounds.json)、[逐题CSV](task_index.csv)、[选中运行关联](selection.json)、[终态附件](terminal_artifacts.json)。
- 中断、同轮重试、旧废弃/未采用目录按原路径留存。**这些保全副本不计为新增有效实验，不供作健康训练样本，不替换active canonical。**
- 找到并保留独立PPTX、RAR工作簿、视频/配音、AgentOps任务补丁等附件。部分Verifier目录还含输入、截图、诊断文件，附件存在不等于每个任务要求的交付都齐全，不把所有附件都称为Agent产物。

## 明确未补齐的内容

1. **已关闭：Druid当前S5与Syzkaller当前S3修复链原件缺口。** 两题现从原VM只读导出，见[两题8轮补充](recovered_two_task_chains/README.md)。原Windows S0和旧S2的历史范围说明仍保留，当前关联使用精确canonical原件。
2. 本机另有Syzkaller旧S2导出，单独以`syzkaller_export/`保留，默认restore不选中。它不是当前S3，不能用旧S2重算或覆盖正式结果，未作为此次119轮的健康/计轮证据。
3. Azure、Lab、Energy-market、Dynamic-object四题的S1未找到Patcher原始日志；只保留已有D/M文字产物、候选、评分和hash对应。其它115轮的D/M/P路径均已列出，但路径存在本身也不等于当时全部序列化模型输入都已留存。
4. 独立最终任务文件仍按实际保留内容索引；没有outputs文件不自动判成模型未产出，也不从轨迹重造。未做每个任务交付要求的重新评分/全面复评。
5. 原记录可能含早期未更新的round_result状态，优先沿[task_index](task_index.json)和原final_summary的active canonical定位，不以mtime或目录中任一valid标记选版。没有人为采取best-reward选版。

详见[GAPS.json](GAPS.json)。这些是取证/留存缺口，不改原正式PASS/FAIL。

## 工件与保全验证

仓库`benchflow-experiment-review`自带的无模型工件检查已用于119个active local29轮次：**119/119通过**，覆盖result、非空可解析ACP、含请求/响应及usage的LLM轨迹与training row。完整结果和工具版本hash见[artifact_gate.json](artifact_gate.json)，检查工具副本见[validate_run_artifacts.py](validate_run_artifacts.py)。

这只是工件结构/记录健康检查，**不是对全部历史权限、完整模型输入、单Worker、评分语义或reward-hacking的新一轮独立认证**。保留此前历史报告的范围和限制，不因此改写历史数据。

归档传输后对13,977个源文件重新只读计算SHA256，全部未变，见[SOURCE_PRESERVATION.json](SOURCE_PRESERVATION.json)。没有宿主依赖安装、Docker构建、清理、模型请求或Verifier执行。

## 凭证与文件范围

只发布与本次补档有关的实验文件；没有扫描/导出用户Secret文件、possible_solutions正文、oracle/Gold目录、Verifier源码或测试定义。对副本执行凭证模式检查；样例文档连接串不是运行凭证，已复核并保留，避免误改冻结Skill。检查范围/潜在遮蔽记录见[REDACTIONS.json](REDACTIONS.json)，源与发布摘要见[file_manifest.json](file_manifest.json)。

源文件内容保持不变。本包没有为匹配新schema改写旧日志或填补缺失调用。实际费用不由物理文件数量推算，未知值不填0。

## 下载与恢复

55组ZIP按内容对象去重，**不是每个路径各放一份重复文件**；`file_manifest.json`将每个原始相对路径映射到对象。单个发布分片最多20MiB；先按archive_index顺序拼接，再验证ZIP及成员SHA256。

使用Python标准库恢复到全新目录（无需装包，不执行任务代码）：

```bash
python restore.py /path/to/new-evidence-directory --task data-to-d3
```

默认恢复local29；显式加`--include-older-syzkaller`才包含旧S2参考。若仅下载了脚本/索引，可加`--fetch-missing`按清单hash下载所选任务分片；不会访问模型。`--verify-only`只校验不写恢复文件。

**zip内是`objects/<SHA256>`对象，必须用restore.py才能恢复原任务路径；不能把直接解压后的objects目录误作任务工作区。**

完整性以[SHA256SUMS](SHA256SUMS)、[VALIDATION.json](VALIDATION.json)为准；源码/新旧发布绑定见[SOURCE_PROVENANCE.json](SOURCE_PROVENANCE.json)。本包为补档PR，等待人审合并；不替换31题已有成绩。

## 逐题入口

| 任务 | 正式终态 | 本机源状态 | 过程入口 |
| --- | --- | --- | --- |
| exoplanet-detection-period | S1 / 1.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| data-to-d3 | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| flink-query | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| python-scala-translation | S3 / 1.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| organize-messy-files | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| dialogue-parser | S5 / 0.833 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| paper-anonymizer | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| pddl-airport-planning | S1 / 1.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| sec-financial-report | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| enterprise-information-search | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| exceltable-in-ppt | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| energy-unit-commitment | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| manufacturing-equipment-maintenance | S1 / 1.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| jpg-ocr-stat | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| shock-analysis-supply | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| drone-planning-control | S4 / 1.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| simpo-code-reproduction | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| reserves-at-risk-calc | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| software-dependency-audit | S2 / 1.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| bike-rebalance | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| video-silence-remover | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| fix-build-agentops | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| fix-build-google-auto | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| multilingual-video-dubbing | S1 / 1.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| seismic-phase-picking | S1 / 1.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| azure-bgp-oscillation-route-leak | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| lab-unit-harmonization | S5 / 0.438 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| energy-market-pricing | S5 / 0.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| dynamic-object-aware-egomotion | S5 / 1.0 | 终态与最终Skill匹配 | [索引](task_index.json) / [轮次](rounds.json) |
| syzkaller-ppdev-syzlang | S3 / 1.0 | 原VM S1–S3及留存重试已补齐 | [索引](task_index.json) / [补充轮次](recovered_two_task_chains/rounds.json) |
| fix-druid-loophole-cve | S5 / 0.0 | 原VM S1–S5及留存重试已补齐 | [索引](task_index.json) / [补充轮次](recovered_two_task_chains/rounds.json) |

