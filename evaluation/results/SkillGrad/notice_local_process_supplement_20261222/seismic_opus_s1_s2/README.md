# Opus 4.7 Seismic S1–S2 原始链

原VM `/home/skillgrad/experiments/seismic-phase-picking/` 只读导出：317个文件、17762429字节；ZIP 5052458字节，21分片。原文件导出前后SHA256及元数据一致。

S1=`seismic-phase-picking-s1`，有效失败reward 0；S2=`seismic-phase-picking-s2`，PASS reward 1。历史路由`litellm/opus47-tatu`，LLM记录实际标签`claude-opus-4-7`。不是GPT-5.2 Seismic。任务digest、两种历史Skill哈希口径、请求Skill manifest见[rounds.json](rounds.json)，不混同不同哈希算法。

保留S0来源、输入/完整候选Skill和handoff、6份D/M/P JSONL、原请求响应、ACP/LLM、training row、原评分/Verifier stdout和Agent输出文本。原始选版见[selection.json](selection.json)：3个Patch0隔离目录含非canonical同名S1，不能按run ID字符串独自选版，不计入2个有效轮次。

S2的4份核心文件及9份最终Skill文件与正式Opus固定commit逐字节相同，见[OFFICIAL_S2_MATCH.json](OFFICIAL_S2_MATCH.json)。不重选结果、不重跑、不评分、不启动容器。

逐文件绝对/恢复路径及SHA256见[file_manifest.json](file_manifest.json)和[SOURCE_SHA256SUMS](SOURCE_SHA256SUMS)。原始patch/diff与独立最终输出按实存登记，缺口见[GAPS.json](GAPS.json)，未从轨迹重建。

下载本目录后运行 `python restore.py NEW_DIRECTORY`；脚本只恢复归档文件至`NEW_DIRECTORY/home/skillgrad/experiments/...`，不执行封存代码。校验以[SHA256SUMS](SHA256SUMS)和[archive_index.json](archive_index.json)为准。原旧14题62轮及其他任务保持原样，增加本链后Opus旧15题共64轮。
