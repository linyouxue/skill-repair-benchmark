#!/usr/bin/env python3
"""Prepare publication overlays only; never mutate a formal evidence package."""
import importlib.util,json,difflib,hashlib
from pathlib import Path
P=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('base',P/'build_index.py');b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
R=b.read(P/'TASK_PROCESS_INDEX.json');index=b.read(b.ALL/'trajectory_evidence_index.json');corrections=[];selected=[];all_checks=[]
by={x['task_id']:x for x in index['tasks']}
for task in R['tasks']:
 tid=task['task_id'];record=next(x for x in task['loaded_skill_evidence'] if x['role']=='repaired_run');pair=by[tid];entry=pair['repaired_run'];old=b.ALL/entry['repository_skill_bundle'];oldmanifest=b.manifest(old);sel=b.manifest(b.ALL/'tasks'/tid/'skills');selected.append({'task_id':tid,'repository_path':b.ALL_PATH+'/tasks/'+tid+'/skills','bundle_sha256':sel['protocol_bundle_sha256'],'policy':'unchanged'})
 corrected=record.get('corrected_same_run_bundle');actual=P/corrected['supplement_relative_path'] if corrected else old;actualmanifest=b.manifest(actual)
 assert actualmanifest['protocol_bundle_sha256']==record['expected_sha256']==record['observed_sha256'],tid
 assert actualmanifest['file_count']==entry['skill_bundle_manifest']['skill_bundle_file_count'],tid
 all_checks.append({'task_id':tid,'rollout_id':entry['rollout_id'],'expected':record['expected_sha256'],'observed':record['observed_sha256'],'after_correction_bundle':actualmanifest['protocol_bundle_sha256'],'matches':True})
 if not corrected:continue
 assert oldmanifest['protocol_bundle_sha256']==sel['protocol_bundle_sha256'],tid
 oldfiles={x['path']:x for x in oldmanifest['files']};newfiles={x['path']:x for x in actualmanifest['files']};different=[{'path':path,'old_sha256':oldfiles.get(path,{}).get('sha256'),'correct_sha256':newfiles.get(path,{}).get('sha256')}for path in sorted(oldfiles.keys()|newfiles.keys())if oldfiles.get(path)!=newfiles.get(path)]
 assert different,tid
 mapping=[{'source':str((actual/x['path']).relative_to(P)),'repository_path':b.ALL_PATH+'/'+entry['repository_skill_bundle']+'/'+x['path'],'sha256':x['sha256'],'bytes':x['bytes']}for x in actualmanifest['files']]
 target=b.ALL_PATH+'/'+entry['repository_skill_bundle']
 correction={'task_id':tid,'rollout_id':entry['rollout_id'],'target_path':target,'source_directory':str(actual.relative_to(P)),'source_workspace_directory':entry['source']+'/inputs/skills','expected_bundle_sha256':record['expected_sha256'],'observed_bundle_sha256':record['observed_sha256'],'correct_bundle_sha256':actualmanifest['protocol_bundle_sha256'],'old_wrong_snapshot':{'fixed_ref':b.REF,'url':b.treeurl(target),'bundle_sha256':oldmanifest['protocol_bundle_sha256'],'equals_unchanged_selected_original':True,'files':oldmanifest['files']},'correct_files':actualmanifest['files'],'file_differences':different,'files':mapping,'selected_skill_unchanged':True,'historical_scores_unchanged':True}
 corrections.append(correction)
 entry['skill_bundle_source']=entry['source']+'/inputs/skills'
 entry['snapshot_correction']={'reason':'The historical archive copied the selected original into the rejected candidate slot. Replaced from exact same-run inputs/skills.','old_immutable_snapshot':correction['old_wrong_snapshot'],'correct_source':entry['skill_bundle_source'],'expected_sha256':record['expected_sha256'],'observed_sha256':record['observed_sha256'],'correct_files':actualmanifest['files'],'selected_skill_unchanged':True,'score_unchanged':True}
 # Existing repository_files never covered Skill snapshots. Add these files explicitly.
 for row in actualmanifest['files']:entry['repository_files']['skills/'+row['path']]={'bytes':row['bytes'],'sha256':row['sha256']}
 record['correction_plan']='SNAPSHOT_CORRECTION_PLAN.json';record['current_repaired_run_bundle_after_publication']={'repository_path':target,'fixed_ref':None,'expected_sha256':record['expected_sha256'],'note':'Published by this supplement; the earlier fixed-ref saved_bundle remains historical evidence of the archive error.'}
 for rd in task['rounds']:
  if rd['rollout_id']==entry['rollout_id']:
   rd['candidate']=corrected;rd['candidate']['same_run_rollout_id']=entry['rollout_id']
   # Regenerate the derived diff from the true candidate, never the reverted original.
   orig=task['original_skill'];before=b.GOLD/Path(orig['repository_path']).relative_to(b.GOLD_PATH) if orig['repository_path'].startswith(b.GOLD_PATH) else P/orig['supplement_relative_path']
   chunks=[];paths={p.relative_to(before).as_posix() for p in before.rglob('*')if p.is_file()}|{p.relative_to(actual).as_posix()for p in actual.rglob('*')if p.is_file()}
   for relative in sorted(paths):
    a=before/relative;c=actual/relative
    try:aa=a.read_text().splitlines(True)if a.exists()else[];cc=c.read_text().splitlines(True)if c.exists()else[]
    except UnicodeDecodeError:continue
    chunks.extend(difflib.unified_diff(aa,cc,fromfile='original/'+relative,tofile=f"round-{rd['round']}/"+relative))
   b.write(P/'tasks'/tid/f"round-{rd['round']}"/'diff.patch',''.join(chunks))
 b.write(P/'tasks'/tid/'rounds.json',task['rounds']);b.write(P/'tasks'/tid/'loaded_skill.json',task['loaded_skill_evidence'])
assert len(corrections)==11
b.write(P/'TASK_PROCESS_INDEX.json',R)
index['snapshot_correction_review']={'corrected_reverted_candidates':11,'unchanged_kept_candidates':18,'bundle_hash_algorithm':'SHA256 over files sorted by relative POSIX string: uint64be(path length), UTF8 path, uint64be(content length), content','same_run_hash_checks':29,'scores_changed':False,'selected_skill_trees_changed':False}
overlays=[]
def overlay(relative,value):
 local=P/'overlays'/b.ALL_PATH/relative;b.write(local,value);overlays.append({'source':local.relative_to(P).as_posix(),'repository_path':b.ALL_PATH+'/'+relative})
overlay('trajectory_evidence_index.json',index)
# Strengthen the published validator: file count alone cannot identify an incorrect candidate.
validator=(b.ALL/'tools/validate_trajectory_evidence.py').read_text()
needle='''                count = sum(1 for file in skills.rglob("*") if file.is_file())
                if count != run["skill_bundle_manifest"]["skill_bundle_file_count"]:
                    raise ValueError(f"Candidate Skill snapshot mismatch: {task_id}")'''
replacement='''                paths = sorted((p for p in skills.rglob("*") if p.is_file() and not p.is_symlink()), key=lambda p: p.relative_to(skills).as_posix())
                if len(paths) != run["skill_bundle_manifest"]["skill_bundle_file_count"]:
                    raise ValueError(f"Candidate Skill snapshot count mismatch: {task_id}")
                bundle_digest = hashlib.sha256()
                for path in paths:
                    relative = path.relative_to(skills).as_posix().encode("utf-8")
                    contents = path.read_bytes()
                    bundle_digest.update(len(relative).to_bytes(8, "big"))
                    bundle_digest.update(relative)
                    bundle_digest.update(len(contents).to_bytes(8, "big"))
                    bundle_digest.update(contents)
                actual_bundle = "sha256:" + bundle_digest.hexdigest()
                raw_result = read_json(root / "result.json")
                executor = raw_result.get("executor") or raw_result.get("agent_result", {}).get("executor", {})
                expected_bundle = run["skill_bundle_manifest"]["skill_bundle_sha256"]
                if actual_bundle != expected_bundle or actual_bundle != executor.get("skill_bundle_sha256") or actual_bundle != executor.get("observed_skill_bundle_sha256"):
                    raise ValueError(f"Candidate Skill snapshot content mismatch: {task_id}")'''
assert needle in validator;validator=validator.replace(needle,replacement)
overlay('tools/validate_trajectory_evidence.py',validator)
validation=b.read(b.ALL/'VALIDATION.json');old_count=validation.pop('trajectory_hashed_run_files');new_count=sum(len(t[k]['repository_files'])for t in index['tasks']for k in('original_run','repaired_run'))
validation['historical_trajectory_hashed_run_files']=old_count
validation['historical_validation_scope']='The previous 630 file checks excluded candidate Skill content. Raw runs and scores remain unchanged; this supplement repairs 11 candidate snapshots.'
validation['trajectory_files_declared_for_hash_validation']=new_count
validation['candidate_snapshot_validation']={'status':'29/29 exact loaded bundle hashes independently verified against result executor expected and observed','bundle_checks':all_checks,'corrected_snapshots':11,'new_explicit_snapshot_file_hashes':new_count-old_count,'full_uploaded_package_validator':'Run tools/validate_trajectory_evidence.py after applying these overlays and snapshot replacements; historical 630 count is not a current complete-package validation claim.'}
validation['artifact_gate']={'checked':58,'healthy':58,'scope':'Exact source run metadata/ACP/LLM/training rows; formal same-run lossless gzip archives decompressed with original SHA validation as needed.','report':b.PREFIX+'/ARTIFACT_GATE.json'}
overlay('VALIDATION.json',validation)
plan={'schema_version':'same-run-candidate-snapshot-correction-v1','source_ref':b.REF,'action':'replace_entire_target_tree_from_source_directory','correction_count':11,'expected_updated_trajectory_hash_file_count':new_count,'corrections':corrections,'overlay_files':overlays,'unchanged_selected_skill_bundles':selected,'all_29_candidate_bundle_checks':all_checks,'score_policy':'No raw run, score, selection, timeline or selected tasks/<task>/skills changes.','hash_algorithm':'Relative POSIX string sorted, path/content uint64 big endian length framing, SHA256.','publication_note':'Old wrong snapshots remain inspectable at immutable source_ref links; only canonical repaired_run/skills is corrected.'}
b.write(P/'SNAPSHOT_CORRECTION_PLAN.json',plan)
print(json.dumps({'corrections':len(corrections),'new_snapshot_files':new_count-old_count,'declared_hash_files':new_count,'overlays':len(overlays),'different_files':sum(len(c['file_differences'])for c in corrections)}))
