"""Offline fresh-per-trial-cache environment reuse; never starts native or a model.

Old145/75 are native-image/scoring references. The separately executed fresh
install control is e3aa/utility185/plan9e89. Formal validation remains2e.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[5]
BATCH=ROOT/'experiments/gpt52-generalization-xhigh-20261219'
D=BATCH/'startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-recovery-preparation'
BASE_SOURCE=ROOT/'scripts/certify_flink_sse_environment_reuse_attempt04.py'
BASE_SOURCE_SHA='19cde37582b27988b97f99248341e872b13ff61b409cee5dbaa96e978cf68db3'
BASE_PLAN=BATCH/'startup_checks/flink-before-r03-a04-install-failure-recovery/plan.json'
BASE_PLAN_SHA='9e89ba71c85f95dde58a73320e50f4e43f3d571c5c1905f1a4addc22940714af'
SLOT_CANDIDATES=D/'PENDING_SLOT_CANDIDATES.json'
SLOT_CANDIDATES_SHA='e68b5187fe51cd05a14aa43028842c8aed39adb7a22160029b62c29e94f0a46b'
CONTROL=BATCH/'install_canaries/flink-query/cache-validation-20261220-a01'
REVIEW_DIR=BATCH/'startup_checks/flink-cache-install-control-preparation-20261220/actual-control-a01-independent-review'
CONTROL_PINS={
 'REPORT.json':'cc8296633f588fb948e4f61e58e22679be3fe2e5c79a706ea954c7a187dc8704',
 'ARTIFACT_MANIFEST.json':'0b59158f119db9afb109a99a937777a5f886118bfff17ca0fec5ffddd84ea5b5',
 'CACHE_BEFORE.json':'a66a6e187039e5014f0eb00ce6b95ab8312de181b50424daef6c1891c57356b8',
 'CACHE_AFTER.json':'be6d3dd31b23ac4023bb5a6a41e6c06dad8510208853e4cdf6d3e2970d084e7d'}
REVIEW_PINS={
 'INDEPENDENT_TERMINAL_REVIEW.json':'44839bc6fb145bc917212c9a7ce3a01fc92c8991f1a8fb7361d5840b2a567721',
 'SOURCE_HASHES.json':'50a74a386b45db2ecfc8e9b7f7bf5e47489a3a3c18f8876ddbf7432ef7f2969b',
 'EXECUTION_SOURCE_SNAPSHOTS_ADDENDUM.json':'82d02dc9fbe9c5cc185c233eacdc0286ccb1fb8cec38c2de3530064e41a9312c',
 'ROOT_ACTUAL_FRESH_CACHE_CONTROL_ADOPTION.json':'569a0d67f5630c5251c0cd73a31deebe48483b91e53065cfefd5cbadacf39568'}
DRIVER='e3aa0c2ef5e852d8174a38b4a8ee647bdb649801f6ef756c680d0a34901f8918'
SCANNER='68801acb4278d63f59df6d761d2c02ec964b64e967f71465a8e760254d2f346a'

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

assert sha(BASE_SOURCE)==BASE_SOURCE_SHA
spec=importlib.util.spec_from_file_location('reviewed_original_flink_environment_issuer',BASE_SOURCE)
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)

def fixed(path,pin):
 path=base.safe(path);assert sha(path)==pin,'Pinned proof changed'
 return json.loads(path.read_bytes())

def distribution_map(pairs):
 assert isinstance(pairs,list)
 result={}
 for pair in pairs:
  assert isinstance(pair,list) and len(pair)==2 and all(isinstance(x,str) for x in pair)
  name,version=pair;assert re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*',name)
  name=re.sub(r'[-_.]+','-',name).lower();assert name not in result
  result[name]=version
 return result

def slots_and_caches():
 declared=fixed(SLOT_CANDIDATES,SLOT_CANDIDATES_SHA)['slots']
 indexed={(s['split'],s['trial']):s for s in declared}
 assert len(declared)==len(indexed)==7
 caches={key:BATCH/'runtime_uv_caches/flink-query/formal-epoch01'/key[0]/('run_03_attempt_06' if key==('scale',3) else f'run_{key[1]:02d}') for key in indexed}
 assert len(set(caches.values()))==7
 return indexed,caches

def validate_plan(old,new):
 assert old==fixed(BASE_PLAN,BASE_PLAN_SHA)
 allowed={'tasks','fresh_uv_cache_epoch','recovery12','proposal_only','root_adopted','formal_execution_approved'}
 for key,value in old.items():
  if key not in allowed:assert new[key]==value,'Controlled plan changed: '+key
 assert new['tasks']['reserves-at-risk-calc']==old['tasks']['reserves-at-risk-calc']
 prior,actual=old['tasks']['flink-query'],new['tasks']['flink-query']
 assert {k:v for k,v in prior.items() if k!='slots'}=={k:v for k,v in actual.items() if k!='slots'}
 assert prior['frozen_skill_sha256']==base.FROZEN and len(prior['slots'])==len(actual['slots'])==9
 indexed,caches=slots_and_caches();changed=[]
 for a,b in zip(prior['slots'],actual['slots']):
  key=(a['split'],a['trial']);assert key==(b['split'],b['trial']) and a['task']==b['task']=='flink-query'
  if key not in indexed:assert a==b,'Retained healthy slot changed'
  else:assert b==indexed[key],'Unreviewed pending slot changed';changed.append(key)
 assert set(changed)==set(indexed)
 epoch=new['fresh_uv_cache_epoch']
 assert epoch['schema']=='Flink-independent-fresh-empty-UV-per-pending-trial-v1'
 assert epoch['pending_count']==7 and epoch['cache_mode']=='0755' and epoch['container_cache_path']=='/root/.cache/uv'
 assert epoch['native_UV_LINK_MODE_changed'] is False and epoch['old_two_nonstream_results_retained'] is True
 rows={(x['split'],x['trial']):x for x in epoch['per_slot']}
 assert len(epoch['per_slot'])==len(rows)==7 and set(rows)==set(caches)
 for key,cache in caches.items():assert rows[key]['host_cache']==str(cache) and rows[key]['container_cache']=='/root/.cache/uv'
 expected={
  'policy_file':str(BATCH/'startup_checks/flink-uv-cache-full-integrity-preparation-20261220/ROOT_FRESH_CACHE_STRATEGY_ADOPTION.json'),
  'policy_sha256':'de0768d89fcc63a72b37c18578cf161b7bdeee5730992b6a5567aec0dd2c9f7e',
  'control_report_file':str(CONTROL/'REPORT.json'),'control_report_sha256':CONTROL_PINS['REPORT.json'],
  'control_independent_review_file':str(REVIEW_DIR/'INDEPENDENT_TERMINAL_REVIEW.json'),'control_independent_review_sha256':REVIEW_PINS['INDEPENDENT_TERMINAL_REVIEW.json'],
  'control_source_ledger_file':str(REVIEW_DIR/'SOURCE_HASHES.json'),'control_source_ledger_sha256':REVIEW_PINS['SOURCE_HASHES.json'],
  'control_root_adoption_file':str(REVIEW_DIR/'ROOT_ACTUAL_FRESH_CACHE_CONTROL_ADOPTION.json'),'control_root_adoption_sha256':REVIEW_PINS['ROOT_ACTUAL_FRESH_CACHE_CONTROL_ADOPTION.json'],
  'control_execution_driver_sha256':DRIVER,'control_execution_plan_sha256':BASE_PLAN_SHA,
  'control_actual_utility_controller_sha256':base.OLD_CONTROLLER,'validation_controller_sha256':base.NEW_CONTROLLER}
 for key,value in expected.items():assert epoch[key]==value,'Fresh control identity changed: '+key
 assert new['controller_sha256']==base.NEW_CONTROLLER
 return actual['slots']

def verify_task_inputs(old,new,slots):
 indexed,caches=slots_and_caches();facts=[]
 for a,b in zip(old['tasks']['flink-query']['slots'],slots):
  task=base.safe(Path(b['task_path']),BATCH/'runtime_tasks/flink-query')
  actual={p.relative_to(task).as_posix() for p in task.rglob('*') if p.is_file()}
  assert actual==set(b['prepared_sha256']) and len(actual)==45 and len(b['core_sha256'])==13
  assert not any(p.is_symlink() for p in task.rglob('*'))
  for rel,digest in b['prepared_sha256'].items():assert sha(base.safe(task/rel,task))==digest
  assert b['core_sha256']==a['core_sha256']
  for rel,digest in b['core_sha256'].items():assert sha(base.safe(task/rel,task))==digest
  key=(b['split'],b['trial'])
  if key not in indexed:continue
  first=(base.safe(Path(a['task_path']))/'environment/docker-compose.yaml').read_bytes()
  second=(task/'environment/docker-compose.yaml').read_bytes()
  shared=str(ROOT/'experiments/gpt52-generalization-20261211/uv_cache/flink-query')+':/root/.cache/uv'
  fresh=str(caches[key])+':/root/.cache/uv'
  assert first.count(shared.encode())==second.count(fresh.encode())==1
  assert first.count(a['label'].encode())==second.count(b['label'].encode())==1
  assert first.replace(shared.encode(),fresh.encode()).replace(a['label'].encode(),b['label'].encode())==second
  cache=base.safe(caches[key],BATCH/'runtime_uv_caches/flink-query/formal-epoch01')
  state='absent'
  if os.path.lexists(cache):
   assert cache.is_dir() and not cache.is_symlink() and cache.stat().st_mode & 0o777==0o755
   assert cache.stat().st_uid==os.getuid() and not any(cache.iterdir()),'Pending cache is not fresh/owned/empty'
   state='empty-mode0755'
  facts.append({'split':key[0],'trial':key[1],'host_cache':str(cache),'state_at_validation':state})
 frozen=BATCH/'frozen/flink-query/skills';snapshot=base.load(base.CANARY_DIR/'PLAN.json')['input_snapshot']['protected_sha256']
 files=[p for p in frozen.rglob('*') if p.is_file()];assert len(files)==26
 for p in files:assert sha(base.safe(p,frozen))==snapshot[p.relative_to(ROOT).as_posix()]
 return {'prepared_files_per_slot':45,'core_files_per_slot':13,'frozen_files':26,'seven_compose_only_host_bind_and_R03_label_delta':True,'pending_cache_facts':facts,'cache_created_copied_or_seeded_by_issuer':False}

def fresh_control_environment():
 for name,pin in CONTROL_PINS.items():assert sha(base.safe(CONTROL/name,CONTROL))==pin
 proofs={name:fixed(REVIEW_DIR/name,pin) for name,pin in REVIEW_PINS.items()}
 report=base.load(CONTROL/'REPORT.json');review=proofs['INDEPENDENT_TERMINAL_REVIEW.json'];ledger=proofs['SOURCE_HASHES.json'];adopt=proofs['ROOT_ACTUAL_FRESH_CACHE_CONTROL_ADOPTION.json']
 assert review['review_complete'] is review['passed'] is review['eligible_for_fresh_cache_environment_evidence'] is True and review['blocking_findings']==[]
 assert review['reviewer_is_author'] is False and review['actual_report_sha256']==CONTROL_PINS['REPORT.json'] and review['source_ledger_sha256']==REVIEW_PINS['SOURCE_HASHES.json']
 assert review['reviewed_driver_sha256']==DRIVER and review['reviewed_scanner_sha256']==SCANNER
 assert review['actual_execution_utility_controller_sha256']==base.OLD_CONTROLLER and review['formal_validation_controller_sha256']==base.NEW_CONTROLLER and review['actual_plan_sha256']==BASE_PLAN_SHA
 assert adopt['root_adopted'] is True and adopt['actual77_artifact_set_and_bytes_verified'] is True
 assert adopt['actual_control_report_sha256']==CONTROL_PINS['REPORT.json'] and adopt['independent_terminal_review_sha256']==REVIEW_PINS['INDEPENDENT_TERMINAL_REVIEW.json']
 assert adopt['actual_source_ledger_sha256']==REVIEW_PINS['SOURCE_HASHES.json'] and adopt['model_calls']==0
 assert adopt['execution_driver_sha256']==DRIVER and adopt['execution_utility_controller_sha256']==base.OLD_CONTROLLER and adopt['execution_plan_sha256']==BASE_PLAN_SHA and adopt['validation_candidate_controller_sha256']==base.NEW_CONTROLLER
 assert adopt['actual171_installed_and_root_agent_imports'] is adopt['cache_initial_empty_mode0755'] is adopt['cache_after177_all_complete'] is adopt['independent_actual_fresh_bind_verified'] is adopt['resources_and_cleanup_all_passed'] is True
 manifest=base.load(CONTROL/'ARTIFACT_MANIFEST.json');count=base.verify_manifest(CONTROL,manifest);assert count==77
 assert ledger['source_file_count']==77 and ledger['two_complete_hash_snapshots_equal'] is True
 assert ledger['source_files_sha256']=={**manifest,'ARTIFACT_MANIFEST.json':CONTROL_PINS['ARTIFACT_MANIFEST.json']}
 assert report['passed'] is report['exact171_installed'] is report['native_aliases_restored'] is report['cleanup_passed'] is report['protected_unchanged'] is True
 assert report['model_calls']==0 and type(report['model_calls']) is int and report['connect_prompt_grade_or_oracle_execution'] is False
 assert report['actual_control_plan_sha256']==BASE_PLAN_SHA and report['actual_environment_utility_controller_sha256']==base.OLD_CONTROLLER and report['formal_validation_candidate_controller_sha256']==base.NEW_CONTROLLER
 assert report['protected_sha256_before']['scripts/inspect_uv_cache_integrity.py']==SCANNER
 assert report['protected_sha256_before'][(BATCH/'startup_checks/flink-cache-install-control-preparation-20261220/run_install_only.py').relative_to(ROOT).as_posix()]==DRIVER
 assert report['actual_image_id']==base.IMAGE and report['old_shared_cache_used_or_copied'] is report['native_UV_LINK_MODE_changed'] is False
 assert report['uv_version_and_help_checked'] is report['native_install_timeout_and_launch_unchanged'] is True and not report['cleanup_errors']
 before=base.load(CONTROL/'CACHE_BEFORE.json');after=base.load(CONTROL/'CACHE_AFTER.json')
 assert report['fresh_cache_before_sha256']==CONTROL_PINS['CACHE_BEFORE.json'] and report['fresh_cache_after_sha256']==CONTROL_PINS['CACHE_AFTER.json']
 assert before['empty'] is True and before['archive_count']==0 and before['cache_root_mode']=='0o755' and before['complete'] is False
 assert after['complete'] is after['all_archives_have_complete_RECORD_evidence'] is after['all_symlink_targets_are_known_nonlink_nodes_inside_cache'] is True
 assert after['archive_count']==after['complete_archives']==177 and after['incomplete_or_unverified_archives']==0
 assert report['fresh_cache_record_scan']==after
 frozen=base.load(CONTROL/'install-only-rollout/agent/FROZEN_AGENT_INSTALL.json');expected=base.load(base.ROOT/'experiments/stable-runtime-20261219/frozen-agent-install/R1_CONSTRAINTS_CANDIDATE.json')
 assert frozen['passed'] is True and frozen['actual_packages']==171 and frozen['actual_versions']==expected['expected_versions']
 for user in ('root','agent'):
  v=report['root_and_agent_entrypoint_imports'][user]
  assert v['passed'] is True and v['machine']=='x86_64' and v['python'][:2]==[3,12] and v['network_attempts']==v['subprocess_attempts']==v['model_calls']==0
  assert distribution_map(v['distributions'])==expected['expected_versions']
 # Every mutable execution source is preserved in the reviewed snapshots;
 # immutable task/Skill files remain checked at their original paths.
 snapshots=proofs['EXECUTION_SOURCE_SNAPSHOTS_ADDENDUM.json']['snapshots']
 for rel,digest in report['protected_sha256_before'].items():
  path=ROOT/rel
  if rel in snapshots:
   assert snapshots[rel]['sha256']==digest
   path=base.safe(ROOT/snapshots[rel]['snapshot_file'],REVIEW_DIR/'execution-source-snapshots')
  assert sha(base.safe(path))==digest,'Original control source changed'
 # Reuse the already pinned raw-resource validator without native imports.
 import ast,math,re
 node=next(n for n in ast.parse((ROOT/'scripts/certify_flink_native_canary.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='resource_records')
 assert sha(ROOT/'scripts/certify_flink_native_canary.py')==base.PINS['scripts/certify_flink_native_canary.py']
 ns={'json':json,'math':math,'re':re};exec(compile(ast.Module(body=[node],type_ignores=[]),'<reviewed-resource-gate>','exec'),ns)
 ns['resource_records'](CONTROL,report,base.load(CONTROL/'resource_summary.json'),base.load(CONTROL/'RESOURCE_STOP.json'))
 return {'actual_control_files':77,'actual_report_sha256':CONTROL_PINS['REPORT.json'],'independent_review_sha256':REVIEW_PINS['INDEPENDENT_TERMINAL_REVIEW.json'],'root_adoption_sha256':REVIEW_PINS['ROOT_ACTUAL_FRESH_CACHE_CONTROL_ADOPTION.json'],'execution_driver_sha256':DRIVER,'execution_utility_controller_sha256':base.OLD_CONTROLLER,'execution_plan_sha256':BASE_PLAN_SHA,'validation_controller_sha256':base.NEW_CONTROLLER,'actual171_installed':True,'fresh_cache_initial_empty_mode0755':True,'fresh_cache177_RECORD_complete':True,'new_model_or_native_runs_in_this_certificate':0}

def certificate(plan_path,controller_path):
 plan_path=base.safe(plan_path);controller_path=base.safe(controller_path)
 assert sha(controller_path)==base.NEW_CONTROLLER
 plan=base.load(plan_path);old=fixed(BASE_PLAN,BASE_PLAN_SHA)
 science=base.scientific_source((base.OLD_ARCHIVE/'run_generalization_xhigh.py').read_text(),controller_path.read_text())
 slots=validate_plan(old,plan);inputs=verify_task_inputs(old,plan,slots)
 reference=base.reference_environment();fresh=fresh_control_environment()
 return {'schema':'Flink-fresh-cache-environment-only-compatibility-v1','created_at':datetime.now(timezone.utc).isoformat(),'task':'flink-query','canary_reusable':True,'environment_compatible':True,
  'new_model_calls':0,'new_docker_or_native_or_canary_runs':0,'certificate_issuer_sha256':sha(Path(__file__)),
  'execution_controller_sha256':base.OLD_CONTROLLER,'original_execution_plan_sha256':base.OLD_PLAN,
  'validation_controller_sha256':base.NEW_CONTROLLER,'current_plan_sha256_at_validation':sha(plan_path),'validation_plan_file':str(plan_path),
  'original_report_sha256':base.PINS[(BATCH/'RUNTIME_CANARY_flink-query.json').relative_to(ROOT).as_posix()],
  'original_native_REPORT_sha256':base.PINS[(base.CANARY_DIR/'REPORT.json').relative_to(ROOT).as_posix()],
  'original_exact171_REPORT_sha256':base.PINS[(base.INSTALL_DIR/'REPORT.json').relative_to(ROOT).as_posix()],
  'actual_canary_and_install_same_image_id':base.IMAGE,'old_controls_actually_executed':True,'scientific_source_checks':science,'input_checks':inputs,'reference_checks':reference,'fresh_cache_control':fresh,
  'original_canary_reconstructed_not_archived':True,'original_JAR_or_image_historical_binary_identity_claimed':False,
  'SSE_transport_proof_validated_by_this_certificate':False,'formal_ready':False,'formal_execution_approved':False,'publication_approved':False,'root_adopted':False,
  'scope':'Offline reuse of original native image/scoring controls plus separately executed fresh-cache zero-model installation; each future native171 remains mandatory. Not a provider-stability proof or formal execution permit.'}

def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--verify-environment-reuse',action='store_true');p.add_argument('--plan',type=Path);p.add_argument('--controller',type=Path,default=ROOT/'scripts/run_generalization_xhigh_sse_candidate.py');p.add_argument('--output',type=Path);a=p.parse_args(argv)
 if not a.verify_environment_reuse:print(json.dumps({'dry_run':True,'certificate_written':False,'new_model_calls':0,'new_docker_or_native_or_canary_runs':0}));return
 assert a.plan is not None and a.output is not None
 out=base.safe(a.output,BATCH/'startup_checks');assert out.parent.is_dir() and not os.path.lexists(out)
 result=certificate(a.plan,a.controller);fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 with os.fdopen(fd,'w') as stream:json.dump(result,stream,ensure_ascii=False,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
 print(json.dumps({'environment_compatible':True,'formal_ready':False,'certificate_sha256':sha(out)}))

if __name__=='__main__':main()
