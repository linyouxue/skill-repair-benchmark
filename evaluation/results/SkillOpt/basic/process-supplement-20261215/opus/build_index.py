#!/usr/bin/env python3
"""Join existing Opus run, package and score evidence without rerunning models."""
from __future__ import annotations
import csv
import difflib
import gzip
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
REPO="https://github.com/linyouxue/skill-repair-benchmark"
REF="73769f72a0ab5e65e61218b1277f6fee1387bf59"
INDEX_REF="245a724bf3ab0243c36f0bb5e2a339a074382e2f"
PREFIX="evaluation/results/SkillOpt/basic/process-supplement-20261215/opus"
ALL_PATH="evaluation/results/SkillOpt-Opus47-All29-20261206"
GOLD_PATH="evaluation/results/SkillOpt-Opus47-Gold15-JPGRefresh-20261025"
ALL=ROOT/"main-upload-worktree"/ALL_PATH
GOLD=ROOT/"eval/skill-repair-benchmark"/GOLD_PATH
PRIORITY=("data-to-d3","dynamic-object-aware-egomotion","shock-analysis-supply","video-silence-remover")
RECOVERED=[]

def read(p):return json.loads(p.read_text(encoding="utf8"))
def write(p,v):
 p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(v if isinstance(v,str) else json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def url(p,ref=REF):return f"{REPO}/blob/{ref}/{p}"
def treeurl(p,ref=REF):return f"{REPO}/tree/{ref}/{p}"
def reference(local,repository,ref=REF):
 return {"repository_path":repository,"fixed_ref":ref,"url":url(repository,ref),"sha256":sha(local) if local.is_file() else None,"kind":"file" if local.is_file() else "directory"}
def copy_file(src,dst):
 dst.parent.mkdir(parents=True,exist_ok=True)
 data=src.read_bytes();compress=src.name.endswith(".jsonl") and src.name!="acp_trajectory.jsonl"
 if compress:
  dst=dst.with_name(dst.name+".gz")
  with dst.open("wb") as f,gzip.GzipFile(fileobj=f,mode="wb",filename="",mtime=0) as g:g.write(data)
 else:shutil.copy2(src,dst)
 RECOVERED.append({"source_workspace_path":str(src.relative_to(ROOT)),"repository_path":PREFIX+"/"+str(dst.relative_to(OUT)),"source_sha256":hashlib.sha256(data).hexdigest(),"published_sha256":sha(dst),"lossless_gzip":compress})
 return dst
def copy_tree(src,dst):
 for p in sorted(src.rglob("*")):
  if p.is_file() and not p.is_symlink() and not any(x in p.parts for x in ("__pycache__",".git")) and p.name not in (".DS_Store",".env") and p.suffix not in (".lock",".pyc"):
   copy_file(p,dst/p.relative_to(src))
def manifest(bundle):
 if not bundle.is_dir():return None
 rows=[];d=hashlib.sha256()
 for p in sorted(bundle.rglob("*"),key=lambda p:p.relative_to(bundle).as_posix()):
  if not p.is_file() or p.is_symlink():continue
  relative=p.relative_to(bundle).as_posix();data=p.read_bytes();b=relative.encode()
  d.update(len(b).to_bytes(8,"big"));d.update(b);d.update(len(data).to_bytes(8,"big"));d.update(data)
  rows.append({"path":relative,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()})
 return {"protocol_bundle_sha256":"sha256:"+d.hexdigest(),"file_count":len(rows),"files":rows}
def location(local):
 if local.is_relative_to(ALL):return reference(local,ALL_PATH+"/"+str(local.relative_to(ALL)))
 if local.is_relative_to(GOLD):return reference(local,GOLD_PATH+"/"+str(local.relative_to(GOLD)))
 if local.is_relative_to(OUT):return {"repository_path":PREFIX+"/"+str(local.relative_to(OUT)),"supplement_relative_path":str(local.relative_to(OUT)),"sha256":sha(local) if local.is_file() else None}
 raise ValueError(str(local))
def csvwrite(path,rows,fields):
 b=io.StringIO();w=csv.DictWriter(b,fieldnames=fields);w.writeheader();w.writerows({k:x.get(k) for k in fields} for x in rows);write(path,b.getvalue())

def main():
 OUT.mkdir(parents=True,exist_ok=True)
 status=read(ALL/"run_status.json");paired=read(ALL/"trajectory_evidence_index.json");bytask={r["task_id"]:r for r in paired["tasks"]}
 # The unpublished remaining-14 repair process and four scored early gates.
 remaining=ROOT/"experiments/opus47-remaining14-skillopt-opus47-tatu-20261205"
 copy_tree(remaining/"methods/skillopt",OUT/"recovered/remaining14/methods/skillopt")
 known={t[k]["rollout_id"] for t in paired["tasks"] for k in ("original_run","repaired_run")}
 extra=[]
 for p in sorted((remaining/"methods/skillopt").glob("*/workspace/round_*/gate_result.json")):
  gate=read(p);rid=gate.get("rollout_id")
  if rid and rid not in known:
   src=remaining/"jobs/skillopt"/rid;dst=OUT/"recovered/remaining14/jobs/skillopt"/rid
   copy_tree(src,dst);extra.append({"rollout_id":rid,"task_id":gate.get("task_id"),"stage":gate.get("stage"),"reward":gate.get("reward"),"repository_path":PREFIX+"/"+str(dst.relative_to(OUT))})
 records=[];flat=[];event_rows=[];missing=[];run_gates=[]
 validator_path=ROOT/"skill-repair-benchmark/.agents/skills/benchflow-experiment-review/scripts/validate_run_artifacts.py"
 spec=importlib.util.spec_from_file_location("opus_review_validator",validator_path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 for task in status["tasks"]:
  tid=task["task_id"];pair=bytask[tid];source=ROOT/"experiments"/task["source_run_id"]
  if source.name==remaining.name:method=OUT/"recovered/remaining14/methods/skillopt"/tid
  else:method=GOLD/"runs"/source.name/"methods/skillopt"/tid
  if tid=="jpg-ocr-stat":method=GOLD/"runs/opus47-gold15-jpg-refresh-v3-20261025/methods/skillopt/jpg-ocr-stat"
  loop=read(method/"workspace/repair_loop.json") if (method/"workspace/repair_loop.json").is_file() else {}
  rounds=[]
  for rd in sorted((method/"workspace").glob("round_*")):
   if not rd.is_dir():continue
   n=int(rd.name.split("_")[-1]);gate=read(rd/"gate_result.json") if (rd/"gate_result.json").exists() else {}
   decision=next((x for x in loop.get("rounds",[]) if x.get("round")==n),{})
   if (rd/"decision.json").is_file():decision=read(rd/"decision.json")
   candidate=rd/"candidate_skill"
   if not candidate.is_dir():
    rawgate=ROOT/str(gate.get("rollout_dir",""));candidate=rawgate/"inputs/skills"
   candidate_ref=location(candidate) if candidate.is_relative_to(OUT) or candidate.is_relative_to(GOLD) else None
   if candidate_ref is None and gate.get("rollout_id"):
    if gate["rollout_id"]==pair["repaired_run"]["rollout_id"]:candidate_ref=location(ALL/pair["repaired_run"]["repository_skill_bundle"])
    elif candidate.is_dir():
     recovered=OUT/"recovered/candidate_snapshots"/gate["rollout_id"];copy_tree(candidate,recovered);candidate_ref=location(recovered)
   rr={"round":n,"candidate":candidate_ref,"diagnosis":location(rd/"diagnosis.json") if (rd/"diagnosis.json").exists() else None,"diagnosis_raw":location(rd/"diagnosis_raw.json") if (rd/"diagnosis_raw.json").exists() else None,"raw_score":location(rd/"gate_result.json") if (rd/"gate_result.json").exists() else None,"rollout_id":gate.get("rollout_id"),"reward":gate.get("reward"),"decision":decision.get("decision"),"reason":decision.get("reason"),"individual_diagnosis_samples":[location(p) for p in sorted((rd/"diagnosis_samples").glob("sample_*.json"))]}
   before=method/"before_skill";canpath=OUT/candidate_ref["supplement_relative_path"] if candidate_ref and candidate_ref.get("supplement_relative_path") else candidate
   # A textual diff is derived from real snapshots, not a reconstructed candidate.
   if before.is_dir() and canpath.is_dir():
    chunks=[]
    paths={str(p.relative_to(before)) for p in before.rglob('*') if p.is_file()}|{str(p.relative_to(canpath)) for p in canpath.rglob('*') if p.is_file()}
    for relative in sorted(paths):
     a=before/relative;b=canpath/relative
     try:aa=a.read_text().splitlines(True) if a.exists() else [];bb=b.read_text().splitlines(True) if b.exists() else []
     except UnicodeDecodeError:continue
     chunks.extend(difflib.unified_diff(aa,bb,fromfile='original/'+relative,tofile=f'round-{n}/'+relative))
    diff=OUT/'tasks'/tid/f'round-{n}'/'diff.patch';write(diff,''.join(chunks));rr['derived_diff']=location(diff)
   rounds.append(rr)
  role='original_run' if task.get('selected_original_baseline_after_revert') else 'repaired_run'
  selected=pair[role]
  assert selected['rollout_id']==task['rollout_id'],(tid,role)
  loaded=[];deliveries=[]
  for run_role in ('original_run','repaired_run'):
   entry=pair[run_role];run=ALL/entry['repository_path'];raw=read(run/'result.json');request=read(run/'executor_request.json');exe=raw.get('executor') or raw.get('agent_result',{}).get('executor',{})
   bundle=(run/'skills') if run_role=='repaired_run' else None
   recorded={'role':run_role,'rollout_id':entry['rollout_id'],'condition':request.get('condition'),'stage':request.get('stage'),'request':location(run/'executor_request.json'),'raw_result':location(run/'result.json'),'expected_sha256':exe.get('skill_bundle_sha256'),'observed_sha256':exe.get('observed_skill_bundle_sha256'),'observed_matches_expected':exe.get('skill_context_preload_matches_expected'),'preloaded_skill_files':exe.get('preloaded_skill_files',[]),'saved_bundle':location(bundle) if bundle and bundle.is_dir() else None,'independent_saved_bundle_manifest':manifest(bundle) if bundle and bundle.is_dir() else None}
   if recorded['independent_saved_bundle_manifest']:
    recorded['saved_bundle_matches_recorded_sha256']=recorded['independent_saved_bundle_manifest']['protocol_bundle_sha256']==recorded['expected_sha256']
   source_job=ROOT/entry['source']
   actual_snapshot=source_job/'inputs/skills'
   actual_manifest=manifest(actual_snapshot)
   recorded['same_run_snapshot_manifest']=actual_manifest
   recorded['same_run_snapshot_matches_observed']=bool(actual_manifest and actual_manifest['protocol_bundle_sha256']==recorded['observed_sha256'])
   if run_role=='repaired_run' and recorded.get('saved_bundle_matches_recorded_sha256') is False:
    if not recorded['same_run_snapshot_matches_observed']:
     raise RuntimeError(f'No authentic candidate snapshot for {tid}')
    dest=OUT/'recovered/loaded_candidates'/entry['rollout_id'];copy_tree(actual_snapshot,dest)
    recorded['corrected_same_run_bundle']=location(dest)
    recorded['public_snapshot_status']='mismatch: existing repaired_run/skills is the final reverted original, not the loaded candidate'
   else:recorded['public_snapshot_status']='matches_recorded_hash' if recorded.get('saved_bundle_matches_recorded_sha256') else 'original_snapshot_not_in_paired_archive'
   if run_role=='original_run' and actual_manifest:
    before_manifest=manifest(method/'before_skill')
    if before_manifest and before_manifest['protocol_bundle_sha256']==actual_manifest['protocol_bundle_sha256']:
     recorded['actual_original_bundle']=location(method/'before_skill')
    elif manifest(ALL/'tasks'/tid/'skills')['protocol_bundle_sha256']==actual_manifest['protocol_bundle_sha256']:
     recorded['actual_original_bundle']=location(ALL/'tasks'/tid/'skills')
    else:
     dest=OUT/'recovered/loaded_originals'/entry['rollout_id'];copy_tree(actual_snapshot,dest)
     recorded['actual_original_bundle']=location(dest)
   loaded.append(recorded)
   outputs=[p for p in (source_job/'artifacts').rglob('*') if p.is_file()] if (source_job/'artifacts').is_dir() else []
   recovered=[]
   if outputs:
    dest=OUT/'recovered/actual_outputs'/entry['rollout_id'];copy_tree(source_job/'artifacts',dest)
    recovered=[location(dest/p.relative_to(source_job/'artifacts')) for p in outputs]
   deliveries.append({'role':run_role,'rollout_id':entry['rollout_id'],'status':'actual_export_recovered' if outputs else 'not_retained_in_available_same_run_exports','files':recovered,'note':'No workspace file is reconstructed or borrowed from another rollout.'})
   trajectory=run/'trajectory/acp_trajectory.jsonl'
   for line_no,line in enumerate(trajectory.read_text(errors='replace').splitlines(),1):
    try:event=json.loads(line)
    except ValueError:continue
    title=str(event.get('title',''));body=json.dumps(event,ensure_ascii=False)
    if event.get('type')=='tool_call' and (event.get('kind')=='edit' or re.search(r'write_text|write_bytes|open\([^\n]+[\x27\"]w|cat\s*>|sed\s+-i|Editing |Write |Create ',title+' '+body,re.I)):
     event_rows.append({'task_id':tid,'role':run_role,'rollout_id':entry['rollout_id'],'line':line_no,'tool_call_id':event.get('tool_call_id'),'kind':event.get('kind'),'title':title[:700],'event_sha256':hashlib.sha256(line.encode()).hexdigest(),'trace_url':url(ALL_PATH+'/'+entry['repository_path']+'/trajectory/acp_trajectory.jsonl')+f'#L{line_no}','evidence_type':'existing_tool_call_only_not_a_recovered_workspace_file'})
   # Prefer exact same-run local originals for the modern artifact gate.
   if source_job.is_dir() and (source_job/'result.json').is_file():
    if (source_job/'trajectory/llm_trajectory.jsonl').is_file() and (source_job/'results.jsonl').is_file():
     result=module.validate_rollout(source_job);result['artifact_source']='exact_local_source'
    else:
     with TemporaryDirectory(prefix='opus-artifact-gate-',dir=OUT) as directory:
      temp=Path(directory)
      for relative in ('result.json','config.json','executor_request.json','timing.json','trajectory/acp_trajectory.jsonl','trajectory/llm_trajectory.jsonl','results.jsonl'):
       p=run/relative;destination=temp/relative;destination.parent.mkdir(parents=True,exist_ok=True)
       if p.is_file():shutil.copy2(p,destination)
       elif p.with_name(p.name+'.gz').is_file():
        data=gzip.decompress(p.with_name(p.name+'.gz').read_bytes())
        expected=entry['files'].get(relative,{}).get('sha256')
        assert not expected or hashlib.sha256(data).hexdigest()==expected,(tid,run_role,relative)
        destination.write_bytes(data)
      result=module.validate_rollout(temp)
      result['issues']=[s.replace(str(temp),entry['repository_path']) for s in result['issues']]
      result['artifact_source']='formal_same_run_archive_temporarily_decompressed_with_source_hash_verification'
    result['root']=entry['repository_path'];result['rollout_id']=entry['rollout_id'];result['role']=run_role;result['task_id']=tid
    result['issues']=[s.replace(str(ROOT),'<original-workspace>') for s in result['issues']]
    result['warnings']=[s.replace(str(ROOT),'<original-workspace>') for s in result['warnings']]
    run_gates.append(result)
   else:run_gates.append({'task_id':tid,'role':run_role,'rollout_id':entry['rollout_id'],'healthy':False,'status':'manual_archive_gate_required','issues':['Exact local source run directory unavailable; compressed formal archive is retained.']})
  selection={'task_id':tid,'rounds':len(rounds),'selected_rollout_id':selected['rollout_id'],'selected_role':role,'selected_round':next((r['round'] for r in rounds if r['rollout_id']==selected['rollout_id']),None),'kept_original':role=='original_run','first_original_pass':bool(pair['original_run'].get('task_passed')),'candidate_rounds_executed':len(rounds),'selected_score':task['reward'],'repaired_run_role':pair['repaired_run_role'],'selection_note':'All29 repaired_run is an unselected candidate, not the selected final.' if role=='original_run' else 'Selected final is the exact repaired_run rollout.'}
  record={'task_id':tid,'selection':selection,'original_score':pair['original_run']['reward'],'last_healthy_candidate_score':pair['repaired_run']['reward'],'method_process_root':location(method) if method.exists() else None,'original_skill':location(method/'before_skill') if (method/'before_skill').exists() else None,'final_selected_skill':location(ALL/'tasks'/tid/'skills'),'rounds':rounds,'loaded_skill_evidence':loaded,'run_pairs':[{'role':k,'rollout_id':pair[k]['rollout_id'],'run':location(ALL/pair[k]['repository_path']),'verifier':location(ALL/pair[k]['repository_path']/'verifier'),'timeline_url':url(ALL_PATH+'/'+pair[k]['timeline'])} for k in ('original_run','repaired_run')],'deliverables':deliveries}
  records.append(record);write(OUT/'tasks'/tid/'selection.json',selection);write(OUT/'tasks'/tid/'loaded_skill.json',loaded);write(OUT/'tasks'/tid/'rounds.json',rounds)
  flat.append({'task_id':tid,'selected_rollout_id':selected['rollout_id'],'selected_reward':task['reward'],'selected_role':role,'kept_original':role=='original_run','candidate_rounds':len(rounds),'original_rollout_id':pair['original_run']['rollout_id'],'original_reward':pair['original_run']['reward'],'last_candidate_rollout_id':pair['repaired_run']['rollout_id'],'last_candidate_reward':pair['repaired_run']['reward'],'selected_result_url':url(ALL_PATH+'/'+selected['repository_path']+'/benchmark_result.json'),'actual_output_status':next(x['status'] for x in deliveries if x['role']==role)})
 # Explicitly enumerate absent independent samples; do not synthesize them.
 for tid in PRIORITY:
  base=GOLD/'runs/opus47-15-skillopt-opus47-tatu-20261008/methods/skillopt'/tid/'workspace/round_1'
  for sample in (1,2,3):
   wanted=base/'diagnosis_samples'/f'sample_{sample}.json';assert not wanted.exists()
   missing.append({'task_id':tid,'round':1,'sample':sample,'status':'not_saved_individually_in_available_original_files','merged_parsed_diagnosis':location(base/'diagnosis.json'),'raw_prefix_metadata':location(base/'diagnosis_raw.json'),'raw_prefix_chars':len(read(base/'diagnosis_raw.json').get('raw_text_prefix','')),'new_model_calls':0})
 write(OUT/'TASK_PROCESS_INDEX.json',{'source_ref':REF,'tasks':records,'score_policy':'Original published scores preserved; this supplement joins evidence and does not create experiments.'})
 csvwrite(OUT/'TASK_PROCESS_INDEX.csv',flat,list(flat[0]))
 csvwrite(OUT/'PROGRAM_EVENT_INDEX.csv',event_rows,['task_id','role','rollout_id','line','tool_call_id','kind','title','event_sha256','trace_url','evidence_type'])
 write(OUT/'MISSING_DIAGNOSIS_SAMPLES.json',{'expected':12,'recovered':0,'missing':missing,'policy':'No new diagnosis calls. Merged parsed answers and original response prefixes remain available.'})
 write(OUT/'EXTRA_SCORED_GATES.json',extra)
 write(OUT/'RECOVERED_FILE_MANIFEST.json',{'files':RECOVERED})
 write(OUT/'ARTIFACT_GATE.json',{'validator':'benchflow-experiment-review/scripts/validate_run_artifacts.py','review_scope':'deterministic artifact gate on exact source run IDs; not a semantic reward-hacking verdict','historical_scores_unchanged':True,'checked':len(run_gates),'healthy_under_current_gate':sum(x['healthy'] for x in run_gates),'unhealthy_under_current_gate':sum(not x['healthy'] for x in run_gates),'runs':run_gates})
 write(OUT/'INDEX_REUSE_PLAN.json',{'source_ref':INDEX_REF,'copy_unchanged_blobs':[{'repository_path':GOLD_PATH+'/diagnosis-samples.csv','blob_sha':'cc40e9a2590332143ad25555edbe25e266e635f3','bytes':38218},{'repository_path':GOLD_PATH+'/edit-outcomes.csv','blob_sha':'130f992673b7d2e0273ddbde0587f63df32c847b','bytes':53377}],'note':'Reuse these definitions and bytes; this supplement does not redefine diagnosis or edit sample counts.'})
 print(json.dumps({'tasks':len(records),'kept_original':sum(r['selection']['kept_original'] for r in records),'missing_individual_samples':len(missing),'additional_scored_gates':len(extra),'recovered_files':len(RECOVERED),'program_event_pointers':len(event_rows),'artifact_gate_healthy':sum(x['healthy'] for x in run_gates),'artifact_gate_total':len(run_gates)}))

if __name__=='__main__':main()
