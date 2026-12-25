# Full Gold Data-to-D3：A001–A006相关历史证据补充

用户先指定只上传A007；后续明确授权“若A007接着前六次，就把前六次也上传”。本次依据实际身份核对完成该条件，补充同一实验槽位前六次留存证据。历史评分、原始JSON、Original/Full Gold Skill及A007原ZIP均未修改。

## 与A007是什么关系

**同一实验序列，A007是第7次独立尝试，不是从A006 Checkpoint续跑。**

- A001–A007的`task_id=data-to-d3`、`stage=full_gold`、任务digest、完整Skill manifest、`vllm/gpt-5.2`路由、`reasoning_effort=null`一致。精确摘要在[attempts_and_lineage.json](attempts_and_lineage.json)。
- A007 `code/launch.py`第35行要求运行目录不存在且输出为空；第50行以`attempt=7`新建执行。没有继承前次Agent状态或任务输出的证据。
- A007的环境/镜像与历史控制运行有变化，原包provenance已明确披露，不能声称全部运行环境逐字节相同。
- 前六次是同一条件的基础设施/评分异常历史尝试，不是S0–S5修复轮，也不新增6道题或6个有效结果。

## 六次原记录及文件

| Attempt | 历史分类 | 关键问题 | 下载 |
| --- | --- | --- | --- |
| 001 | INFRA_INVALID | ACP -32603；留存1条模型轨迹 | [attempt_001.zip](attempt_001.zip) |
| 002 | INFRA_INVALID | 安装/用户初始化Docker exec超时；ACP为空 | [attempt_002.zip](attempt_002.zip) |
| 003 | EVALUATOR_INVALID | 原生reward=0、execution_ok=true，但评分器SVG图例读取异常；14/15不等于有效FAIL | [attempt_003.zip](attempt_003.zip) |
| 004 | INFRA_INVALID | ACP session_new在首个prompt前超时 | [attempt_004.zip](attempt_004.zip) |
| 005 | INFRA_INVALID | 第6次请求约600秒超时；留有52个输出文件但无HTML | [attempt_005.zip](attempt_005.zip) |
| 006 | INFRA_INVALID | 握手及请求超时；正式输出为空 | [attempt_006.zip](attempt_006.zip) |

见[逐次CSV](attempts.csv)、[逐文件manifest](file_manifest.json)、[归档清单](archive_index.json)。409个留存文件分6包，共7,106,792字节；原相对目录不改。ZIP解压后是`attempt_00N/...`，只用来审阅历史证据，不要执行包内脚本。

包括各次原始请求/结果、ACP/LLM与留存training row、评分输出/截图、错误、会话/进程取证、留存输出和相关隔离诊断。`formal-archive/preflight`中的测试属于工程诊断，不能算正式模型实验。无效、中断记录原样保留并隔离，**不当作新增有效实验或已验收训练数据**。

## 来源和限制

来源是本机`full-gold-data-to-d3-owner-handoff-20261208/03_formal_attempts/`的已脱敏交接副本。409文件逐一匹配该交接包原始`MANIFEST/FILE_MANIFEST.csv`中的发布摘要，导出前后SHA256不变。本次没有恢复、猜测或补造未留存正文，也没有逆转交接包既有脱敏。上游副本的截取/脱敏状态见[VALIDATION.json](VALIDATION.json)。

只补六个正式尝试目录内的可公开证据。任务registry、隐藏Gold/Oracle、任务Verifier源码、Secret、缓存和无关依赖未读取/上传，准确排除项见[EXCLUSIONS.json](EXCLUSIONS.json)。尤其A003完整HTML/JS/CSS输出树仍未恢复，不能从轨迹重造。历史owner说明中的“007未启动”是2026-12-08当时状态，不能拿来覆盖后续A007已有证据。

源说明按原字节保存在[historical_owner_notes](historical_owner_notes/)；它们是历史快照，不作为新的执行指令。当前工件检查见[artifact_gate.json](artifact_gate.json)，只用于揭示缺件/结构问题，不覆盖历史无效分类。本阶段没有模型、Agent、Docker或Verifier执行，没有重新评分。

原A007仍在[独立目录](../full_gold_data_to_d3_a007/)，原ZIP未改动；27个已有有效Control的成员和7 PASS/20 FAIL也未改动。
