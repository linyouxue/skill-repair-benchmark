#!/usr/bin/env python3
"""Join the immutable controlled-22 archive without running or regrading tasks."""
from __future__ import annotations
import csv
import difflib
import hashlib
import io
import json
from pathlib import Path
from collections import Counter

ROOT = Path('/Users/elsie/Desktop/SkillOpt-eva')
SOURCE = ROOT / 'eval/skill-repair-benchmark/evaluation/results/SkillOpt-GPT52-ControlledLocationSingle-R2L5-20261101'
OUT = ROOT / 'upload/basic-process-supplement-20261215/controlled'
SOURCE_COMMIT = 'fdedc4277a67d460db5ef4cf4a82e47b91f3058a'

def read(p):
    return json.loads(p.read_text()) if p.is_file() else {}

def write(p, value):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)+'\n')

def rel(p):
    return 'archive/'+p.relative_to(SOURCE).as_posix() if p.exists() else None

def file_map(directory):
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.rglob('*')) if p.is_file()}

def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, list):
        for value in obj: yield from strings(value)
    elif isinstance(obj, dict):
        for key,value in obj.items():
            if key not in ('headers','tools'): yield from strings(value)

def diff(before, after):
    pieces=[];changes=[]
    bm=file_map(before);am=file_map(after)
    for name in sorted(set(bm)|set(am)):
        if bm.get(name)==am.get(name): continue
        changes.append({'file':name,'before_sha256':bm.get(name),'after_sha256':am.get(name)})
        b=(before/name).read_bytes() if name in bm else b''
        a=(after/name).read_bytes() if name in am else b''
        try:
            bt=b.decode('utf-8');at=a.decode('utf-8')
            pieces.extend(difflib.unified_diff(bt.splitlines(keepends=True),at.splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
        except UnicodeDecodeError:
            pieces.append(f'Binary files a/{name} and b/{name} differ\n')
    return ''.join(pieces),changes

def trajectory_index(job, destination):
    acp=job/'trajectory/acp_trajectory.jsonl'
    events=[json.loads(line) for line in acp.read_text().splitlines() if line.strip()] if acp.exists() else []
    calls=[]
    for ordinal,event in enumerate(events,1):
        if event.get('type')!='tool_call': continue
        calls.append({'acp_line':ordinal,'tool_call_id':event.get('tool_call_id'),
                      'kind':event.get('kind'),'title':event.get('title'),
                      'status':event.get('status')})
    llm=job/'trajectory/llm_trajectory.jsonl'
    programs=[]; tool_arguments=[]; first_text=[]
    if llm.exists():
        for line_no,line in enumerate(llm.open(),1):
            if not line.strip(): continue
            item=json.loads(line)
            if not first_text: first_text=list(strings(item.get('request',{}).get('body',{})))
            body=item.get('response',{}).get('body',{})
            if not isinstance(body,dict):continue
            for choice_idx,choice in enumerate(body.get('choices',[])):
                message=choice.get('message') or {}
                for idx,call in enumerate(message.get('tool_calls') or []):
                    function=call.get('function',{})
                    try:args=json.loads(function.get('arguments','{}'))
                    except (json.JSONDecodeError,TypeError):continue
                    record={'llm_line':line_no,'tool_call_id':call.get('id'),
                          'json_pointer':f'/response/body/choices/{choice_idx}/message/tool_calls/{idx}/function/arguments',
                          'tool':function.get('name'),'arguments':args,
                          'observed_acp_events':[x for x in calls if x['tool_call_id']==call.get('id')],
                          'provenance':'verbatim decoded model tool arguments; not a recovered final workspace file'}
                    tool_arguments.append(record)
                    command=args.get('command','')
                    if any(key in args for key in ('new_str','file_text','file_content','content')) or command in ('create','str_replace','insert') or (isinstance(command,str) and '<<' in command):
                        programs.append(record)
    write(destination/'tool_calls.csv',csv_text(calls))
    write(destination/'generated_programs_from_trace.json',{'source':rel(llm),'kind':'trace_extraction_not_workspace_export','events':programs})
    write(destination/'tool_arguments_from_trace.json',{'source':rel(llm),'kind':'all_model_tool_arguments_for_generation_and_self_check_provenance','events':tool_arguments})
    return calls, programs, first_text, tool_arguments

def csv_text(rows):
    if not rows:return ''
    stream=io.StringIO();writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows);return stream.getvalue()

def retained(job):
    result=[]
    verifier=job/'verifier'
    for path in sorted(verifier.rglob('*')):
        if not path.is_file():continue
        suffix=path.suffix.lower()
        if suffix in ('.mp4','.png','.jpg','.jpeg','.pdf','.xlsx','.csv','.diff','.patch','.html') or path.name=='compression_report.json':
            result.append({'path':rel(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                           'bytes':path.stat().st_size,'role':'retained_verifier_artifact',
                           'note':'retained in the same scoring run; not a complete workspace export'})
    return result

def main():
    scorecards=list(csv.DictReader((SOURCE/'summaries/scorecard.csv').open()))
    audit=read(SOURCE/'summaries/result-audit.json')
    semantic=read(SOURCE/'summaries/semantic-review.json')
    semantic_by={r['trial_id']:r for r in semantic['trials']}
    static_by={r['trial_id']:r for r in read(SOURCE/'summaries/candidate-static-audit.json')['trials']}
    gate=read(OUT/'historical_trajectory_gate.json')
    gate_by={r['root'].split('SkillOpt-GPT52-ControlledLocationSingle-R2L5-20261101/',1)[-1]:r for r in gate['rollouts']}
    rows=[]; gaps=[]; units=[]
    for key,selection in audit['selected'].items():
        job=(SOURCE/selection['result']).parent
        review=gate_by[job.relative_to(SOURCE).as_posix()]
        assert review['healthy'], (key,review['issues'])
        result=read(job/'result.json')
        assert result['rewards']['reward']==selection['reward']
        units.append({'unit_id':key,'result':rel(job/'result.json'),'reward':selection['reward'],
                      'rollout_dir':rel(job),'historical_trajectory_gate':'healthy',
                      'retained_verifier_artifacts':retained(job),
                      'final_workspace_outputs_exported':any(p.is_file() for p in (job/'artifacts').rglob('*'))})
    for card in scorecards:
        tid=card['trial_id'];dataset=card['dataset'];chosen=audit['selected'][tid]
        job=(SOURCE/chosen['result']).parent;config=read(job/'config.json')
        requested=config.get('requested_skills_dir','')
        attempt=requested.split('/prepared/repaired/',1)[1].split('/')[2]
        candidate=SOURCE/'candidates'/dataset/tid/attempt
        before=SOURCE/'inputs'/dataset/tid/'skills'
        after=candidate/'skills';loaded=job/'inputs/skills'
        bm=file_map(before);am=file_map(after);lm=file_map(loaded)
        assert am==lm,(tid,attempt,'loaded candidate mismatch')
        response=read(candidate/'response.json')
        assert response['candidate_bundle_sha256']==card['candidate_sha256'],(tid,'scorecard candidate mismatch')
        assert static_by[tid]['candidate']==candidate.relative_to(SOURCE).as_posix(),(tid,'semantic evidence candidate mismatch')
        destination=OUT/'conditions'/tid
        calls,programs,first_text,tool_arguments=trajectory_index(job,destination)
        first_skill=[]
        for name in lm:
            if not name.endswith('SKILL.md'):continue
            text=(loaded/name).read_text().strip()
            first_skill.append({'file':name,'snapshot_sha256':lm[name],
                                 'full_text_exact_in_first_request':any(text in s for s in first_text),
                                 'prefix_300_exact_in_first_request':any(text[:300] in s for s in first_text)})
        load_record={'paths_relative_to':'package_root','trial_id':tid,'run':rel(job),
             'evidence_levels':{
               'L1_declared_configuration':{'requested_skills_dir':requested,'effective_skills_dir':config.get('effective_skills_dir'),
                   'skills_sandbox_dir':config.get('skills_sandbox_dir'),'include_task_skills':config.get('include_task_skills'),'config':rel(job/'config.json')},
               'L2_same_run_file_snapshot':{'directory':rel(loaded),'file_sha256':lm,'matches_selected_candidate':True,'candidate_directory':rel(after)},
               'L3_observed_prompt_or_tools':{'llm_source':rel(job/'trajectory/llm_trajectory.jsonl'),'first_request_line':1,
                    'skill_documents':first_skill,'all_skill_md_full_text_observed_in_first_request':all(x['full_text_exact_in_first_request'] for x in first_skill),
                    'tool_trace':rel(job/'trajectory/acp_trajectory.jsonl'),'tool_call_index':f'conditions/{tid}/tool_calls.csv',
                    'limits':'Snapshot equality proves bytes placed into the run; a declared path alone is not proof of model observation. Full text/prefix matches are reported separately.'}}}
        write(destination/'loaded_skill.json',load_record)
        round_rows=[]
        for attempt_dir in sorted((SOURCE/'repair_traces'/dataset/tid).glob('attempt-*')):
            attempt_id=attempt_dir.name
            previous=before
            for round_dir in sorted(attempt_dir.glob('round-*')):
                number=int(round_dir.name.split('-')[-1])
                snapshot=round_dir/'candidate_skills'
                if not snapshot.is_dir() and number==2:
                    snapshot=SOURCE/'candidates'/dataset/tid/attempt_id/'skills'
                available=snapshot.is_dir() and (number!=2 or (SOURCE/'candidates'/dataset/tid/attempt_id/'response.json').is_file())
                loc=destination/'rounds'/attempt_id/round_dir.name
                changes=[];diff_path=None
                if available:
                    patch,changes=diff(previous,snapshot)
                    write(loc/'diff.patch',patch)
                    diff_path=f'conditions/{tid}/rounds/{attempt_id}/{round_dir.name}/diff.patch'
                    previous=snapshot
                samples=[rel(p) for p in sorted((round_dir/'diagnosis_samples').glob('sample_*.json'))]
                record={'attempt':attempt_id,'round':number,'candidate_skills':rel(snapshot) if available else None,
                     'candidate_snapshot_available':available,'diagnosis':rel(round_dir/'diagnosis.json'),
                     'diagnosis_raw':rel(round_dir/'diagnosis_raw.json'),'diagnosis_samples':samples,
                     'optimization_manifest':rel(round_dir/'optimization_manifest.json'),
                     'rewrite_records':[rel(p) for p in sorted((round_dir/'rewrite_raw').glob('*.json'))],
                     'diff':diff_path,'changed_files':changes,
                     'executor_reward':None,'evaluation_status':'not_executed_by_design',
                     'score_note':'Repair rounds were not gated individually. Only final R2 candidates were executed; execution repetitions are indexed separately.'}
                write(loc/'round.json',record);round_rows.append(record)
                if not available:gaps.append({'trial_id':tid,'kind':'missing_candidate_snapshot','attempt':attempt_id,'round':number,
                    'raw_diagnosis_preserved':(round_dir/'diagnosis.json').is_file() or (round_dir/'diagnosis_raw.json').is_file()})
        repeats=[]
        for p in sorted((SOURCE/'eval_runs/repaired'/dataset/tid).glob('attempt-*/rep-*/jobs/*/task__*/result.json')):
            result=read(p);terminal=p.parent.relative_to(SOURCE).as_posix();v=gate_by.get(terminal,{})
            repeats.append({'result':rel(p),'reward':(result.get('rewards') or {}).get('reward'),
                            'selected':p==SOURCE/chosen['result'],'historical_trajectory_gate':v.get('status','not_checked'),
                            'issues':v.get('issues',[]),'error':result.get('error'),'error_category':result.get('error_category'),
                            'config':rel(p.parent/'config.json'),'acp':rel(p.parent/'trajectory/acp_trajectory.jsonl'),
                            'llm':rel(p.parent/'trajectory/llm_trajectory.jsonl')})
        outputs=[{'path':rel(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted((job/'artifacts').rglob('*')) if p.is_file()]
        real=retained(job)
        if not outputs:gaps.append({'trial_id':tid,'kind':'full_final_workspace_not_exported','retained_verifier_artifact_count':len(real),'trace_program_arguments_available':bool(programs)})
        selection={'paths_relative_to':'package_root','trial_id':tid,'task_id':card['task_id'],'condition':card['condition'],
          'source_commit':SOURCE_COMMIT,'original_condition_input':rel(before),
          'original_input_semantics':'For leave_one_out, the condition input already contains non-target Gold repairs; this is not the pristine original task Skill.',
          'repair_rounds_per_successful_attempt':2,'selected_attempt':attempt,'selected_round':2,'selected_candidate':rel(after),
          'selected_result':rel(job/'result.json'),'selected_reward':chosen['reward'],'scorecard_candidate_sha256':card['candidate_sha256'],
          'kept_original':False,'same_task_gate':False,
          'selection_reason':'The protocol submits the final round-2 candidate. Execution retries follow the original result-audit selection; round-level keep/revert was disabled.',
          'original_first_run_pass':False,'rounds':round_rows,'execution_repetitions':repeats,
          'loaded_skill_manifest':f'conditions/{tid}/loaded_skill.json',
          'verifier':rel(job/'verifier'),'verifier_files':[rel(p) for p in sorted((job/'verifier').rglob('*')) if p.is_file()],
          'individual_scoring':{'source':rel(job/'verifier/ctrf.json'),'original_record':read(job/'verifier/ctrf.json'),
              'reward_source':rel(job/'verifier/reward.txt'),'score_policy':'Original verifier values only; no regrading or recomputation.'},
          'retained_verifier_artifacts':real,'final_workspace_outputs':outputs,
          'final_workspace_export_status':'present' if outputs else 'not_exported_in_archived_or_local_raw_run',
          'generated_programs_from_trace':f'conditions/{tid}/generated_programs_from_trace.json',
          'all_tool_arguments_from_trace':f'conditions/{tid}/tool_arguments_from_trace.json',
          'reported_delivery_from_trace':{'events':[x for x in tool_arguments if x['tool']=='finish'],
              'limitation':'Agent-reported paths in finish arguments are historical claims. Existence is only established for separately indexed retained verifier files or exported artifacts.'},
          'semantic_review':{'target_semantically_repaired':card['target_semantically_repaired'],'non_target_gold_preserved':card['non_target_gold_preserved'],'notes':card['notes'],
              'status':'original_report_not_rejudged','semantic_review_source':rel(SOURCE/'summaries/semantic-review.json'),
              'original_review_record':semantic_by[tid],
              'version_binding':{'semantic_review_declared_candidate_audit':semantic['evidence']['candidate_audit'],
                 'archived_candidate_audit':rel(SOURCE/'summaries/candidate-static-audit.json'),
                 'candidate_in_declared_audit':static_by[tid]['candidate'],
                 'matches_runtime_selected_candidate':True,
                 'scorecard_candidate_sha256':card['candidate_sha256'],
                 'matches_candidate_response_sha256':True,
                 'limitation':'The semantic-review row itself has no candidate hash; version association is through its declared same-batch candidate-static-audit, whose candidate path matches the runtime selection. This is not a new semantic judgment.'}},
          'historical_trajectory_gate':'healthy'}
        write(destination/'selection.json',selection)
        rows.append({'trial_id':tid,'task_id':card['task_id'],'condition':card['condition'],'selected_attempt':attempt,'selected_round':2,
          'reward':chosen['reward'],'target_semantically_repaired':card['target_semantically_repaired'],
          'candidate_matches_loaded_snapshot':True,'full_skill_md_in_first_request':all(x['full_text_exact_in_first_request'] for x in first_skill),
          'retained_verifier_artifacts':len(real),'full_workspace_exported':bool(outputs),
          'program_argument_records':len(programs),'same_task_gate':False,
          'selection':f'conditions/{tid}/selection.json','actual_loading':f'conditions/{tid}/loaded_skill.json','source_result':rel(job/'result.json')})
    assert len(rows)==22 and len(units)==55
    write(OUT/'process-index.json',{'source_commit':SOURCE_COMMIT,'source_archive_tree':'6d33c316b8bd9f70c4cd15434439fefc4b3faea3','paths_relative_to':'package_root','conditions':rows})
    write(OUT/'process-index.csv',csv_text(rows))
    write(OUT/'selected-execution-units.json',{'units':units,'selected_count':55,'selected_rewards_unchanged':True,'all_selected_pass_current_trajectory_gate':True})
    write(OUT/'missing-evidence.json',{'issues':gaps,'full_workspace_missing_conditions':sum(not r['full_workspace_exported'] for r in rows),
      'conditions_with_retained_verifier_artifacts':sum(r['retained_verifier_artifacts']>0 for r in rows),
      'conditions_without_retained_verifier_artifacts':sum(r['retained_verifier_artifacts']==0 for r in rows),
      'note':'Missing full workspace does not mean verifier has no retained artifacts. Screenshots, video/report, and patches are indexed separately.'})
    summary={'conditions':22,'selected_execution_units':55,'selected_healthy_modern_validator':55,
      'all_terminal_runs_checked':gate['summary']['checked'],'all_terminal_runs_healthy':gate['summary']['healthy'],'all_terminal_runs_unhealthy':gate['summary']['unhealthy'],
      'historical_invalid_attempts_reported':sum(audit['invalid_attempts_by_infra_reason'].values()),
      'conditions_with_snapshot_match':sum(r['candidate_matches_loaded_snapshot'] for r in rows),
      'conditions_all_skill_md_full_in_first_request':sum(r['full_skill_md_in_first_request'] for r in rows),
      'retained_verifier_artifact_conditions':sum(r['retained_verifier_artifacts']>0 for r in rows),
      'retained_verifier_artifact_files':sum(r['retained_verifier_artifacts'] for r in rows),
      'missing_failed_attempt_round_snapshots':sum(x['kind']=='missing_candidate_snapshot' for x in gaps),
      'semantic_review_candidate_audit_matches_runtime_selection':22,
      'native_pass_original_selected_results':sum(float(r['reward']) for r in rows),
      'full_workspace_exported_conditions':sum(r['full_workspace_exported'] for r in rows)}
    write(OUT/'VALIDATION.json',summary)
    write(OUT/'README.md',f'''# SkillOpt GPT‑5.2 控制变量：过程与选版补充

本目录按固定提交 `{SOURCE_COMMIT}` 中的原始数据建立同条件、同候选、同次运行的对应关系。`archive/` 是原始完整归档的逐字节 Git tree 引用；本补充不发起模型请求、不补造分数、不重新解释历史选择。

## 从哪里开始

- [22 条条件总表](process-index.csv) 与 [机器可读索引](process-index.json)。
- `conditions/<trial_id>/selection.json`：条件原包、全部修复尝试/两轮候选、真实执行重复、原始得分和最终选定运行。
- `conditions/<trial_id>/loaded_skill.json`：L1 配置声明、L2 同 run 文件快照及逐文件 SHA‑256、L3 首个实际模型请求全文/前缀匹配；三种证据明确分层。
- `conditions/<trial_id>/rounds/<attempt>/round-00N/diff.patch`：从归档快照推导的文本差异；原始诊断、模型回答与改写记录链接仍指向 `archive/`。
- `conditions/<trial_id>/tool_calls.csv`、`tool_arguments_from_trace.json` 及 `generated_programs_from_trace.json`：同次 ACP 工具行、全部原始模型工具参数，以及代码编辑/内嵌脚本参数（包含 terminal heredoc）。每项附真实 tool_call ID、LLM行与ACP状态；这些是带来源的轨迹摘录，不冒充最终工作区文件。`selection.json` 同时保留原 ctrf 逐项评分和 finish 报告的交付声明；声明与实际保留文件分别记录。
- [55 个选定执行单元](selected-execution-units.json)、[现代轨迹门控原始输出](historical_trajectory_gate.json)、[缺失证据](missing-evidence.json)。

## 选版与分数边界

协议为 N=3、L=5/file、R=2，两轮之间不执行任务门控；第二轮从第一轮候选继续，只对最终候选运行任务。未执行的轮次分数为 null，并明确记为 `not_executed_by_design`，不能补填同一最终分数。执行 rep 重试按原 result-audit 的55条选择保留，不把基础设施异常当任务失败。

22 个方法候选原生通过11个；**严格语义完整修复4/22是原档报告值，本次未重新评判**。原 semantic-review 的行没有逐候选哈希，但其声明的 candidate-static-audit 在全部22条上都指向实际选中候选；scorecard 候选哈希也全部与该候选 response 一致。同 run 文件快照进一步逐文件核对一致。控制输入含其他 Gold 修复时属于 leave-one-out 条件原包，不能称为真正原始 Skill 首跑；这些22条的候选轮数都不是0。

## 优先核对的记录

- `single-flink-query-RI-002`：最终加载 candidate attempt-001，与同 run 快照逐文件一致；轨迹显示执行器创建 TaskEvent/JobEvent，并自行实现 LongestSessionPerJob 和完成事件/状态处理。原语义审阅仍为目标未完整修复，原生满分不能归因于 Skill 已补齐该缺陷。具体源码编辑请求及同 run 构建/运行调用均已索引。
- `single-video-silence-remover-RI-003`：选中的是 **attempt-002 / round-002 / rep-002**，不是失败的 attempt-001。原 semantic-review 引用的静态审计也明确指向 attempt-002；scorecard 哈希 `e946497da10409770e594138f0f6d73c90e15014305b119b0a7bbdf3dad48de2` 与该候选 response 一致，没有发现语义审阅引用 attempt-001 的证据。七份 SKILL.md 全文可在首个 LLM 请求精确匹配；工具调用使用该版本的各脚本。verifier 中实际保留 compressed_video.mp4 和 compression_report.json，直接链接同次评分文件。
- `location-data-to-d3`、`single-manufacturing-equipment-maintenance-RI-002` 分别关联 rep-003 与 rep-002；原生与严格语义判断继续并列，不用原生满分代替语义完整修复。

## 目前确实还有哪些缺口

22 条方法选定运行的 artifacts/ 均未导出完整最终工作区，本地 raw run 的对应目录也为空。但其中 **{summary['retained_verifier_artifact_conditions']} 条**保留了真实 verifier 产物：D3 截图、四条视频的 mp4/报告，以及两条 Google Auto 的补丁。其他15条只保留评分与日志，完整交付文件没有找回，不能宣称补齐。生成程序可在真实工具事件/LLM编辑参数中定位，但不能因此宣称恢复了最终文件。

共保留14个 verifier 产物文件。22条都有代码编辑或内嵌脚本参数可定位；这不等于22份最终交付均已找回。例如制造维护 RI‑002 的 solve_reflow.py 生成命令在 LLM 第9、10、11行及 ACP 第19、21、23行，均标记 completed；最终工作区文件依然没有导出。另外6个失败修复尝试的第二轮候选快照缺失，已逐项列入 missing-evidence.json，保留其真实诊断和失败记录。

现代门控检查82条有结果的历史 rollout：55 healthy、27 unhealthy；原 result-audit 的55条选定结果全部通过。原报告另外登记一条未终止/无末端result的尝试，因此历史异常计28而门控只枚举27；两种数量口径均保留。旧失败和未完成记录属于归档溯源，不进入选定55条的统计。

复核结论：**publishable with quarantines**——55条选定执行满足轨迹门控；27条可识别异常与1条无末端记录保持历史隔离；完整工作区缺失按上述清单继续披露。
''')
    print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
