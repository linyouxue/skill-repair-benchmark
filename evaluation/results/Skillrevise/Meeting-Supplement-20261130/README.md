# SkillRevise：组会补跑结果（2026-11-30）

对应实验情况_20261123.md中SkillRevise分工，仅上传结果摘要、最终完整Skill、执行编号、选择摘要与必要协议说明；不上传原始HTTP请求、响应、请求头、全部运行目录或私密取证包。本地完整证据保留。本次整理没有新增模型或评分调用。

## 结果范围

- GPT-5.2控制实验22/22：见仓库controlled-skill-repair-experiments/result/skillrevise-gpt52-20261130，保留5位置、12留一、5多点条件，不按task_id去重。初始包通过不算修订成功；0分有效失败仍保留。
- 5条无提示对照：unhinted_controls.json，复用已有SkillRevise，不是no-skill。
- GPT点名3题最终执行：historical_final_runs.json，lab和设备维护1分，SimPO有效失败0分；对应旧完整Skill在evaluation/results/Skillrevise/tasks，原始证据本地保留。
- Opus点名5题最终执行：historical_final_runs.json；AgentOps原六版本环境污染与官方supported-python-v1五环境补验分开记录，不覆盖原成绩。旧完整Skill在evaluation/results/Skillrevise/ClaudeOpus47-Fail39-R4/tasks。
- Opus新增13题：opus_extension/tasks包含逐题结果与最终Skill，异常恢复完成。视觉评分1分但删除h-48类违反类名保留要求，官方检查未覆盖，保留成绩并披露，不为刷分重跑。
- 官方清单28题、29组缺陷；旧15题复用不是新跑29题。旧10题中D3端口冲突、reserves和shock-supply外部数据访问仍需隔离/上下文复核，详见opus_legacy10_review_summary.json，不能宣称28题均无保留验收。被排除的manufacturing-fjsp-optimization没有伪造结果。

## 验收边界

本轮35条件的80份去重证据结构门控通过，不等于全部通过或人工Gold语义签字。旧坏尝试在本地隔离保留，本次不上传运行日志。原始与公开文件身份由本次校验值说明；最终包并非所有候选包。初始通过、有效任务失败及接受等分候选均据实记录。原始执行与修复模型参数不因上传而追溯修改。
