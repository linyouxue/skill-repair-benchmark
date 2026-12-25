# 通知中间材料补交（2026-12-14）

只补交已保存记录，不新增模型/评分调用、不改选版。generalization含三题保存的方法请求/回复、候选、冻结包、配置与恢复记录，runs中泛化包保留原始轨迹与逐项评分。其他任务仅补已保存artifacts及原始执行身份/评分元数据，不重复上传既有完整日志。

run_output_inventory.json逐次列run_id、任务、组别、原始分数、产物路径与哈希。输出来自同次运行的artifacts，绝不从日志拼造。不含产物的运行明确标记no_saved_artifact_files_found；这不等于模型当时没交付，而是此处未找到导出的原件。saved_artifacts_exported也不证明满足全部交付契约。

archive_index.json登记包内文件数、整体SHA与分片路径。分片依序拼接再校验解压。已脱敏；不公开.env、容器工作区、私密取证或镜像。

GPT控制22条件的此前方法/候选/选版/全部执行日志见controlled-skill-repair-experiments/result/skillrevise-gpt52-20261130/process，Opus控制见同级skillrevise-opus47。历史主整题已有档案可复用，当前新增索引不是重新选出的权威成绩表。

derived/另从50份保存的源报告导出原始Markdown、每阶段已评分版本和提案版本、diff.patch、诊断理由与原始选版JSON。注意同一iteration中的evaluation对应skill，而不是自动对应它提出的下一版revision。loaded_skills/包含579条运行保存的inputs/skills哈希；这不代替原生Skill加载轨迹审查。派生文件均标记源记录，不是新方法输出。

尚未完成：全部交付契约逐文件核对、缺失产物恢复、三例完整闭环验收、Opus Flink M03新2+2实验及PR整合。Docker Desktop引擎当前不可用，无法验证容器是否仍可恢复。不得将本补交描述为通知已全部完成。
