# 通知要求的本机过程补档：GPT控制19条件、Opus旧14题

> 上传完整性已复核：[全部文件下载校验与CI状态说明](UPLOAD_COMPLETION.md)。截图中的红叉不是漏传提示。

本包按《通知_张潇予.md》补交**已存在的原始材料**。不是新实验、不重跑、不重新评分。原发布目录、正式分数、Original Skill和冻结源码保持不变。主分支基线固定为`834519e16faac300822f66435384ffdcb3cffff0`。

## 本次补了什么

| 范围 | 本次内容 | 入口 |
| --- | --- | --- |
| GPT-5.2控制实验已有成绩的19个Repair条件 | 51轮原始D/M/P、输入/候选、交接、实际留存的加载快照、ACP/LLM、training row、原始评分及选版对应 | [逐条件CSV](task_index.csv)、[逐轮CSV](round_index.csv) |
| Opus原有15题中的本机14条完整修复链 | 62轮同类原件；原始S0/终态及留存分支按源路径保留 | [逐题索引](task_index.json)、[逐轮详细索引](round_index.json) |
| 修改前后 | 113份本次从保全输入/候选计算的辅助diff；不冒充历史原始patch | [diffs](diffs/) |
| 实际加载关系 | executor_request、输入/候选、handoff、留存inputs/skills逐文件对应，所有文件hash在manifest | [loaded_skill_index.json](loaded_skill_index.json) |
| 终态附件 | 31份留存Verifier附件，涉及13个任务或条件；可能含输入/截图/诊断，不能一概当作Agent交付或全套终态文件 | [terminal_artifacts.json](terminal_artifacts.json) |
| 小票统计 | 固定commit关联已有9份正式Excel、2份补评分报告及轨迹Release；补评分与原中断状态保持分开 | [jpg_existing_evidence_links.json](jpg_existing_evidence_links.json) |

共索引**12,665条源文件路径**；其中**6,475条新增封存**，**6,190条引用GitHub已有完全相同的文件**。新增内容按摘要去重为4,637个对象，压缩归档753,939,835字节。相同文件不重复作为普通文件上传。

`opus15/`包含15个原任务目录，其中Seismic只是本机少量基线材料，**不能说本包恢复了15条完整修复链**。表内14题/62轮均与正式终态核对。控制19是Repair条件数量，不和Control基线槽混算；也不代表新增19个实验结果。

## 正式运行对应与检查

- 控制51轮：原始benchmark_result、native result和executor_request逐文件SHA256匹配现有公开native-summary的源摘要；19个终态final_summary摘要和最终Skill树hash匹配现有公开final-summary。
- Opus旧14题：final_summary选中run与正式all29 manifest一致；终态benchmark_result原始字节SHA256匹配当前正式发布副本。
- 全部113轮的ACP、含真实请求/响应与usage的LLM、rollout-level training row通过仓库确定性工件检查：**113/113**，见[artifact_gate.json](artifact_gate.json)。这是工件结构/记录检查，**不是重新认定全部历史输入权限、上下文、评分语义或reward-hacking审计通过**。
- 113轮均索引到D/M/P留存路径。路径存在不保证每次历史请求的所有输入与工具权限都可重建，既有审计限制继续有效。
- 导出后重新核对12,665个源文件SHA256，全部未变，见[SOURCE_PRESERVATION.json](SOURCE_PRESERVATION.json)。没有读取possible_solutions正文、导出Secret文件、隐藏Gold/Oracle目录或Verifier源码。
- 发布副本高置信凭证扫描与源/发布摘要验证见[VALIDATION.json](VALIDATION.json)、[REDACTIONS.json](REDACTIONS.json)。没有修改冻结Skill字节来适配新schema或填补旧日志。

## 历史分支与未补齐内容

1. 原目录中断、重试、未采用/无效尝试照实留存，**仅作为隔离的历史补充证据，不计为新增有效结果，不作为已验收的训练数据**。113轮检查只指原final_summary与公开canonical audit指定的修复轮，不能用来替未采用分支认证。
2. **Druid S1–S5、Syzkaller S1–S3已上传完成**：精确原件已补入[PR147的两题补充目录](https://github.com/linyouxue/skill-repair-benchmark/tree/1329e85a5acc1911a0fad73f546fff28b5125fbc/evaluation/results/SkillGrad/main31_process_evidence_20261222/recovered_two_task_chains)。本PR只关联、不重复上传；之前“另一VM待导出”的说明已过时。
3. **Seismic S1–S2**：用户同样报告另一VM已找到；本机原Opus目录只有部分基线材料。本包不将其算作第15条完整链，更不拿其它模型/任务代替。
4. **独立最终交付物**只索引实际保留文件，不从轨迹重造。没有附件不自动证明当时未产出，也不因缺件修改成绩。每题完整交付需求仍需按[终态附件索引](terminal_artifacts.json)逐项确认。
5. 本机小票6份大型多模态原始LLM日志未在此包重复封存，因为这6个run均已有Release归档。现已逐run关联归档URL、大小及公开SHA256，见[JPG_EXISTING_RELEASE_MAP.json](JPG_EXISTING_RELEASE_MAP.json)；原排除登记保留在[EXCLUSIONS.json](EXCLUSIONS.json)。不是六份日志未上传到任何位置，也不新增实验次数。
6. Google Auto迁移交接包属于准备材料，含平台依赖、镜像及组织者评测资产，本次没有把它冒充已完成的八槽结果上传；不启动其运行脚本、不补实验或补评分。

完整对应见[GAPS.json](GAPS.json)、[notice_upload_status.json](notice_upload_status.json)。本次不扩大Opus新增14题已获接受部分的追查范围。

## 如何下载与恢复

`file_manifest.json`把源相对路径映射到新归档对象或固定commit已有文件。ZIP按内容去重，直接解压得到`objects/<SHA256>`，不是原始目录；使用恢复工具还原路径。

归档分片最大20MiB，按archive_index中的顺序拼接后验证整个ZIP和各对象。已有文件固定引用commit，不跟随浮动main。恢复工具只用Python标准库、只写新目录、不执行封存代码：

```bash
python restore.py /path/to/new-evidence --fetch-missing
python restore.py /path/to/new-one-condition --lane controlled22 --condition location-dialogue-parser --fetch-missing
python restore.py /path/to/new-one-task --lane opus15 --condition paper-anonymizer --fetch-missing
```

加`--verify-only`可只校验。默认不覆盖非空目标目录。由于本包全局按内容去重，恢复单题仍可能需要读取多个归档组；`--fetch-missing`还会读取所选路径对应的固定commit已有GitHub文件。无论本地或下载均检查实际大小及SHA256。

[SHA256SUMS](SHA256SUMS)覆盖所有发布文件。历史源记录、压缩对象和路径映射分别留存，评分仍以原正式发布为准。**本包等待人工审核合并，不直接写main。**

## 逐题/条件入口

| 范围 | 条件或任务 | 终态 | 轮数 |
| --- | --- | --- | ---: |
| controlled22 | `location-data-to-d3` | S1 / 1.0 | 1 |
| controlled22 | `location-dialogue-parser` | S1 / 1.0 | 1 |
| controlled22 | `location-flink-query` | S5 / 0.0 | 5 |
| controlled22 | `location-manufacturing-equipment-maintenance` | S5 / 0.0 | 5 |
| controlled22 | `location-pddl-airport-planning` | S2 / 1.0 | 2 |
| controlled22 | `single-flink-query-RI-001` | S5 / 0.0 | 5 |
| controlled22 | `single-flink-query-RI-002` | S3 / 1.0 | 3 |
| controlled22 | `single-flink-query-all` | S5 / 0.0 | 5 |
| controlled22 | `single-manufacturing-equipment-maintenance-RI-001` | S5 / 0.0 | 5 |
| controlled22 | `single-manufacturing-equipment-maintenance-RI-002` | S2 / 1.0 | 2 |
| controlled22 | `single-manufacturing-equipment-maintenance-all` | S1 / 1.0 | 1 |
| controlled22 | `single-sec-financial-report-RI-001` | S5 / 0.0 | 5 |
| controlled22 | `single-sec-financial-report-RI-002` | S1 / 1.0 | 1 |
| controlled22 | `single-sec-financial-report-RI-003` | S1 / 1.0 | 1 |
| controlled22 | `single-sec-financial-report-all` | S5 / 0.0 | 5 |
| controlled22 | `single-video-silence-remover-RI-001` | S1 / 1.0 | 1 |
| controlled22 | `single-video-silence-remover-RI-002` | S1 / 1.0 | 1 |
| controlled22 | `single-video-silence-remover-RI-003` | S1 / 1.0 | 1 |
| controlled22 | `single-video-silence-remover-all` | S1 / 1.0 | 1 |
| opus15 | `azure-bgp-oscillation-route-leak` | S5 / 0.0 | 5 |
| opus15 | `data-to-d3` | S5 / 0.0 | 5 |
| opus15 | `dynamic-object-aware-egomotion` | S5 / 0.0 | 5 |
| opus15 | `enterprise-information-search` | S5 / 0.0 | 5 |
| opus15 | `fix-build-agentops` | S5 / 0.0 | 5 |
| opus15 | `flink-query` | S1 / 1.0 | 1 |
| opus15 | `jpg-ocr-stat` | S5 / 0.0 | 5 |
| opus15 | `manufacturing-equipment-maintenance` | S5 / 0.0 | 5 |
| opus15 | `paper-anonymizer` | S1 / 1.0 | 1 |
| opus15 | `pddl-airport-planning` | S5 / 0.0 | 5 |
| opus15 | `python-scala-translation` | S5 / 0.0 | 5 |
| opus15 | `reserves-at-risk-calc` | S5 / 0.0 | 5 |
| opus15 | `shock-analysis-supply` | S5 / 0.0 | 5 |
| opus15 | `video-silence-remover` | S5 / 0.0 | 5 |


## 原VM Seismic补档（本次新增）

此前Seismic仅基线是原主机范围的历史记录；现已从skillgrad-new核验并导出Opus S1/S2完整留存链及3个Patch0隔离目录，见[补充说明](seismic_opus_s1_s2/README.md)。Opus原15题过程覆盖由14题62轮扩为15题64轮，GPT控制51轮及其余内容不改。仍缺独立输出/原始patch的情况见补充GAPS。
