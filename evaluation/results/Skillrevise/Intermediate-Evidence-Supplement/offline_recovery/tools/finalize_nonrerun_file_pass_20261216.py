"""Summarize bounded original-file recovery and explicit remaining limits."""
import collections,csv,hashlib,io,json,os
from pathlib import Path
R=Path(__file__).resolve().parents[1];E=R/'results/Intermediate-Evidence-Supplement'
if os.name=='nt':E=Path('\\\\?\\'+str(E))
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
reg=read(E/'notice110_recovery_registry.json');runs={r['run']:r for r in read(E/'delivery_index.json')['runs'] if r['block']!='Archive'}
tables=['sec_historical_delivery_closures_20261216.json','original_verifier_copy_closures_20261216.json','scalar_snapshot_delivery_closures_20261216.json','additional_text_delivery_closures_20261216.json']
closures=[dict(source_table=name,**r) for name in tables for r in read(E/name)['closures']];assert len(closures)==len({r['run'] for r in closures})==28
pending_states={'blocked_or_partial','historical_program_attempts_completed','editor_states_materialized_independent_snapshot','patches_applied_to_pinned_image_project'}
plan=[]
for entry in reg['runs']:
 if entry['status'] not in pending_states:continue
 r=runs[entry['run']];redactions=[]
 if r.get('editor_recovery'):
  editor=read(E/r['editor_recovery']['index'])
  for f in editor['files']:
   text=(E/f['output']).read_text(encoding='utf8')
   if '***REDACTED***' in text or '[REDACTED_SECRET]' in text:redactions.append(dict(original_path=f['original_path'],file=f['output'],reason='Saved source contains redaction placeholders; never fill unknown historical content by guessing'))
 notes={
 'blocked_or_partial':'已保存的原轨迹、程序线索和原分数可直接查阅；在已审查的原执行导出目录未找到完整终态产物。镜像缺失影响独立再生成，不代表需要先调用模型。',
 'historical_program_attempts_completed':'原程序及已有独立重执行归档已整理；不得把其中的新输出改称原评分产物。若需原始终态字节，当前存量证据仍不足。',
 'editor_states_materialized_independent_snapshot':'已有编辑时点源文件，仍不足以证明全部最终交付；有后续修改、缺失输出或源文本脱敏限制，按具体记录保留。',
 'patches_applied_to_pinned_image_project':'原补丁和已有独立工作树快照已保存；完整原工作树终态尚未证明。新模型执行也不能反证旧工作树内容。'}
 plan.append(dict(run=r['run'],block=r['block'],task=r['task'],condition=r['condition'],status=entry['status'],task_contract=r['original_task_message'],original_outcome=r['outcome'],original_saved_files=[dict(path=f['path'],kind=f['kind'],sha256=f['sha256'],repository=f.get('repository')) for f in r['files']],saved_editor_evidence=r.get('editor_recovery'),saved_terminal_evidence=r.get('nonexecuting_terminal_extraction'),redaction_limits=redactions,existing_recovery_attempts=[dict(phase=a['phase'],state=a['state'],receipt=a['receipt'],archives=[dict(path=z['path'],sha256=z['published_sha256'],members=[m['member'] for m in z['members']]) for z in a['archives']]) for a in entry['attempts']],assessment=notes[entry['status']],required_model_rerun_to_read_existing_files=False,historical_bytes_recoverable_by_new_model_run=False))
assert len(plan)==62
counts=dict(collections.Counter(r['status'] for r in reg['runs']))
archive_audit=read(E/'remaining_original_archive_audit_20261216.json');normalized=read(E/'normalized_trajectory_links_20261216.json')
result=dict(date='2026-12-16',model_calls=0,task_program_executions=0,scoring_calls=0,new_delivery_content_gaps_closed=28,all_delivery_content_gaps_closed_in_registry=29,registry_counts=counts,remaining_original_delivery_evidence_gaps=len(plan),remaining_by_task=dict(collections.Counter(r['task'] for r in plan)),original_archives_checked=archive_audit['archive_count'],remaining_runs_matched_to_archives=archive_audit['runs_with_archive_matches'],additional_normalized_trajectories_linked=normalized['records'],closure_tables=tables,remaining=plan,limits=['This is a source recovery result, not an assertion that all notification requirements are complete.','New experiments cannot manufacture historical original bytes; optional independent replications require new IDs and must not replace old scores.','Original absent outputs (5), unfinished original grading (1), scoring evidence recovered (13) are distinct from recovered delivery contents (29).'])
save(E/'nonrerun_file_completion_20261216.json',result)
out=io.StringIO();w=csv.DictWriter(out,['block','task','condition','run','status','task_contract','assessment','redacted_source_files']);w.writeheader()
for r in plan:w.writerow({**{k:r[k] for k in ['block','task','condition','run','status','task_contract','assessment']},'redacted_source_files':len(r['redaction_limits'])})
(E/'remaining_original_file_gaps_20261216.csv').write_text(out.getvalue(),encoding='utf-8-sig')
md=['# 不重跑实验的文件补齐结果 · 2026-12-16（第二批）','', '本轮没有调用模型、运行历史任务程序、编译或重新评分。只读取原文件、历史终端和评分器源码，生成恢复副本与索引。','', '## 本轮已明确补齐28条交付内容缺口','', '| 材料 | 执行记录数 |','| --- | ---: |','| 财报原答案JSON | 14 |','| LaTeX原文档、两次OBJ、四份Excel、模糊测试16份文件 | 8 |','| 两份原始周期文本、一次补充PDDL的两份评分前计划 | 3 |','| 财务答案文本、两次Syzlang描述/常量文件 | 3 |','', '这些是28条执行的交付内容，不是28个新实验。其中的文本恢复明确说明行尾/字节限制；原目录直接复制的文件保留原SHA256。先前找回的Suricata规则另计，当前累计29条交付内容缺口已关闭。','', '## 重要分类修正','', '- Three.js的 `verifier/outputs/object.obj` 是原代理交付的复制；只有 `verifier/expected/object.obj` 是参考生成器产物，不能混淆。','- LaTeX的原Markdown是复制件；渲染图片及对比表属于评分诊断。','- Excel文件名虽带 `_modified`，冻结评分脚本证明它们是原工作簿的复制。没有重新计算Excel或改写公式。','- ACC的原CSV会先被评分器删除后再生成，因此评分目录中的CSV不能当成代理评分前原字节；原程序、参数和报告仍可直接读取。','- 模糊测试原日志与最终ujson驱动存在版本时序差异，保留事实，不为得到成功记录而补跑。','', '## 其余62条不是“62条必须模型重跑”','', '| 当前证据情况 | 条数 |','| --- | ---: |']
md += [f"| {label} | {counts[state]} |" for state,label in [('historical_program_attempts_completed','已有独立程序重执行材料，原终态原件未认证'),('editor_states_materialized_independent_snapshot','已有编辑快照，最终交付仍不完整'),('patches_applied_to_pinned_image_project','已有补丁/独立工作树，完整原终态工作树未证明'),('blocked_or_partial','原导出缺完整产物；已有轨迹和源码线索')]]
md += ['', '已检查这些原执行目录的顶层文件、既有verifier/artifacts/output等清单及明确的额外导出位置，没有发现新的未登记交付文件；这是对已审查范围的结论，不声称其他任何位置都不可能存在副本。详见 `remaining_source_location_audit_20261216.json`。','', '剩余逐条的任务原文、原文件、编辑/终端证据、已有独立恢复包、脱敏限制和原因均在 `nonrerun_file_completion_20261216.json`；简表见 `remaining_original_file_gaps_20261216.csv`。读取、整理这些已存在材料不需要重跑。确实未保存的历史原件不能靠新模型实验恢复；如果另做完整过程复现，须新编号且不替换原成绩。','', '本轮将能核验的原文件/完整历史展示全部入档；未把部分预览拼成完整大文件，也未把现有独立重执行输出冒充旧评分原件。当前仍不能宣称整份通知全部完成。','']
md += ['## 旧归档再次交叉核查','',f"另核查{archive_audit['archive_count']}个已保存的原归档成员清单，剩余62条均匹配到对应旧归档。额外找到{normalized['records']}份此前未单独关联的 `trainer/atif.json` 标准化执行轨迹，已补固定提交、归档内部路径和哈希引用（`normalized_trajectory_links_20261216.json`），不重复计实验或冒充最终交付。没有发现其他未归类的同次交付payload。范围及边界见 `remaining_original_archive_audit_20261216.json`。",'']
(E/'nonrerun_file_completion_20261216.md').write_text('\n'.join(md),encoding='utf8')
summary=['# 110项证据补齐：当前统计','', '最新详细结果：`nonrerun_file_completion_20261216.md`。110是证据记录，不是110道任务。本批新增28条交付内容恢复，没有重跑实验。','', '| 状态 | 条数 |','| --- | ---: |']+[f'| `{k}` | {v} |' for k,v in sorted(counts.items())]+['','62条原交付证据缺口不等于62次必须模型重跑；原件、完整历史文本、独立重执行结果、未交付和未完成评分分开保留。','']
(E/'notice110_recovery_summary.md').write_text('\n'.join(summary),encoding='utf8')
status=read(E/'notice_fulfilment_status.json');status.update(notice_fully_complete=False,latest_existing_file_pass='nonrerun_file_completion_20261216.json',recovered_delivery_contents=29,remaining_original_delivery_evidence=62,delivery_recovery_tables=['existing_file_delivery_closures_20261216.json',*tables]);save(E/'notice_fulfilment_status.json',status)
for name in ['recover_sec_original_outputs_without_execution.py','recover_original_verifier_copies_20261216.py','recover_period_and_snapshot_deliveries_20261216.py','recover_additional_text_deliveries_20261216.py','audit_remaining_source_locations_20261216.py','audit_remaining_original_archives_20261216.py','link_saved_normalized_trajectories_20261216.py','finalize_nonrerun_file_pass_20261216.py','validate_nonrerun_file_pass_20261216.py']:(E/'offline_recovery/tools'/name).write_bytes((R/'scripts'/name).read_bytes())
(E/'offline_recovery/tools/test_nonrerun_recovery_safety.py').write_bytes((R/'tests/test_nonrerun_recovery_safety.py').read_bytes())
print('New closures28; delivery contents recovered29 total; remaining original evidence62. Model/task/scorer runs0.')
