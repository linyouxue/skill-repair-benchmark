#!/usr/bin/env python3
"""Complete handoff notes using existing exact-run evidence."""
from pathlib import Path
import json,hashlib,gzip,importlib.util
P=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('base',P/'build_index.py');b=importlib.util.module_from_spec(s);s.loader.exec_module(b)
R='jpg-ocr-stat/result/skillopt__opus47-tatu-r2-image-aware'
j=next(t for t in b.read(P/'TASK_PROCESS_INDEX.json')['tasks']if t['task_id']=='jpg-ocr-stat')
lineage={'policy':'Original-task repair rounds, the selected bundle and the independent final run retain their original identities and scores.','repair_source':b.reference(b.GOLD/'runs/opus47-gold15-jpg-refresh-v3-20261025/methods/skillopt/jpg-ocr-stat',b.GOLD_PATH+'/runs/opus47-gold15-jpg-refresh-v3-20261025/methods/skillopt/jpg-ocr-stat'),'before_bundle':j['original_skill'],'rounds':[{'round':x['round'],'rollout_id':x['rollout_id'],'score_fields':round(x['reward']*44),'denominator':44,'decision':x['decision'],'candidate_bundle':x['candidate'],'raw_score':x['raw_score']}for x in j['rounds']],'frozen_final':{'bundle_repository_path':R+'/skills','bundle_sha256':'sha256:308ba3999891b130089e78fb4ce2cf97f425798d22d929a4545e000645a17a61','all29_selected_rollout_id':j['selection']['selected_rollout_id'],'all29_score':'44/44','all29_exact_run':next(x for x in j['run_pairs'] if x['role']=='repaired_run')},'scores_unchanged':True}
b.write(P/'JPG_ORIGINAL_LINEAGE.json',lineage)
readme='''# Opus 4.7 基础实验过程补档（2026-12-15）

本目录只整理已留存的原始证据、恢复同一运行保存的文件，并修正候选 Skill 的归档错位。没有调用模型、重跑实验、改分或改选版。All29 正式结果仍是 **29 题，18 通过、11 失败**；58 条原始/候选运行只按各自 rollout ID 对接。

| 入口 | 内容 |
|---|---|
| [TASK_PROCESS_INDEX.json](TASK_PROCESS_INDEX.json) / [CSV](TASK_PROCESS_INDEX.csv) | 29 题原始分数、候选轮次、keep/revert、最终选版、实际加载版本、运行日志和交付物状态 |
| [tasks/](tasks/) | 每题 selection、loaded_skill、rounds；diff.patch 是对真实前后快照计算的派生差异，非原始编辑日志 |
| [SNAPSHOT_CORRECTION_PLAN.json](SNAPSHOT_CORRECTION_PLAN.json) | 必须发布的 11 棵 repaired_run/skills 整树替换和 3 份元数据 overlay；包含每文件源→目标映射和 SHA |
| [ARTIFACT_GATE.json](ARTIFACT_GATE.json) | 当前运行产物门禁：58 / 58 healthy。压缩 LLM/results 在临时目录无损解压并核对原始 SHA 后验证 |
| [MISSING_DIAGNOSIS_SAMPLES.json](MISSING_DIAGNOSIS_SAMPLES.json) | 四题第一轮 12 份独立诊断未留存，逐份明确标缺；保留已有合并解析答案及原始响应前缀入口 |
| [PROGRAM_EVENT_INDEX.csv](PROGRAM_EVENT_INDEX.csv) | 315 条真实生成/修改工具事件，精确 ACP 行号和事件 SHA。事件引用不等于恢复的程序文件 |
| [EXTRA_SCORED_GATES.json](EXTRA_SCORED_GATES.json) | 剩余 14 题中 4 条先前未在 All29 最后一轮轨迹对中归档的已评分早期候选运行 |
| [RECOVERED_FILE_MANIFEST.json](RECOVERED_FILE_MANIFEST.json) | 恢复原文件的源路径、原始 SHA、发布 SHA；JSONL 无损 gzip 时同时保留两种校验值 |
| [JPG_ORIGINAL_LINEAGE.json](JPG_ORIGINAL_LINEAGE.json) | JPG 原题两轮修复、选版、冻结包与最终运行 |
| [INDEX_REUSE_PLAN.json](INDEX_REUSE_PLAN.json) | 按固定 commit 245a724 原样复用已有 diagnosis-samples.csv / edit-outcomes.csv 的路径和 Git blob SHA |

## 必须区分的两个 Skill 槽位

11 题最终 revert 选择原包，但 repaired_run 是落选候选，两个槽位应保存不同内容。本次发现历史 All29 的这 11 棵 repaired_run/skills 错放了最终原包。我们从每条 repaired_run **同一个 rollout 的 inputs/skills** 恢复真正加载的候选：恢复包哈希逐个等于执行器 expected 和 observed；原错包逐个等于最终原包。共 98 个候选文件中，19 个文件与错包实际不同，证据见 correction plan。

发布时整树覆盖 correction plan 中的 11 个目标，并应用 overlays 中的 index、validator 和 VALIDATION；**tasks/<task>/skills 选中包、原始分数、轨迹、时间线均保持原样**。旧错件仍用固定 commit 73769f7 的不可变链接保留历史。新 validator 从只比文件数改为比较完整内容 bundle SHA；原 630 项运行文件哈希清单未覆盖候选 Skill，加入这 98 项后为 728 项。完整上传包应在应用修正后再执行该 validator，不能把历史 630 项声明当作完整候选包验证。

## 已恢复与仍缺少的内容

旧 15 题过程直接引用正式 Gold15 包，剩余 14 题未入正式包的 methods/skillopt 原件放在 recovered/remaining14；额外四条早期 gate 轨迹按原 rollout 保存。既有原始/候选 ACP、LLM、training rows 和 Markdown 时间线直接引用正式 All29 原件。压缩轨迹不是缺失轨迹，报告保留原始校验值并验证解压后内容。

data-to-d3、dynamic-object-aware-egomotion、shock-analysis-supply、video-silence-remover 的第一轮每题 3 份独立诊断均未在可用本地源中保存，合计 **12 份仍缺失**。diagnosis.json 是已解析合并答案；diagnosis_raw.json 只有 raw_text_prefix 等信息，不能称为完整原始响应（data-to-d3 前缀还达到 4000 字符上限）。不以新调用或拆分合并答案补造样本。 四题的 [12 份新诊断](../../diagnosis-supplement-20261219/README.md) 单列为 2026-12-19 补跑。

58 条 exact run 中只在 JPG 的原始/候选两条运行找到留存的导出 artifacts（共 3 文件），已恢复到 recovered/actual_outputs；其余 **56 条未保留可核对的同 run 最终交付文件**，均明确标为 not_retained_in_available_same_run_exports。完整轨迹中可查生成程序事件，但本补档不据此重建文件后称为原文件，也不借用同名任务的另一轮产物。

## JPG 原题选版

JPG v3 第一轮得 43/44，第二轮得 39/44 后回退。冻结第一轮的五份 Skill，独立原题最终运行得 44/44。

## 校验与边界

本次 58 / 58 的 healthy 是确定性的运行产物门禁（元数据、ACP、LLM、训练行等），不是新的成绩或对 reward hacking 的语义裁定。原批次仍缺 12 份独立诊断原件和 56 条运行的原始交付文件。所有 source_workspace 路径只用作出处；可在仓库打开的路径由 repository_path / 固定 commit 链接提供。

复现：先运行 build_index.py 再运行 finalize_supplement.py 和 complete_notes.py，只会重建本补档目录；不会改正式实验源。发布程序应使用 SNAPSHOT_CORRECTION_PLAN.json 的映射，不上传未压缩大型 LLM/results 副本。
'''
b.write(P/'README.md',readme)
print('notes completed')
