"""Guarded offline native Responses companion; no execution or publication permit.

Pure b3 core and all native results remain unchanged. Only explicit terminal,
healthy audited runs are read; default CLI performs no evidence I/O.
"""
from copy import deepcopy
from datetime import datetime
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import types

ROOT = Path(__file__).absolute().parents[6]
BATCH = ROOT/'experiments/gpt52-generalization-xhigh-20261219'
PINS = {'core': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/full-context-v7-preparation/derive_full_context_training_v7.py', 'sha256': 'b3f83ac7d5eb69755cc8dfb2175400d4a37bcdc1d04da9a1e705734c45f26467'}, 'controller': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/formal-native-responses-v2-lifecycle-controller-candidate/run_generalization_native_responses_candidate.py', 'sha256': 'b6f308f209c452449dcfa23ca4053c4ec36709aae66890ad58b582c0291dff6d'}, 'gate': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/formal-native-responses-v2-controller-candidate/native_responses_formal_gate.py', 'sha256': '7a96558dc9c8d5f7e3c6243c4753536a581836465e48a6a95e114bf4be31f13b'}, 'bundle': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-runtime-v2-lifecycle-candidate/native_responses_call_bundle.py', 'sha256': 'f36fe762f5e0ef2775a2263e0ce00d46b8dad51563fd4d69cbe76829daf2c526'}, 'validator': {'file': 'skill-repair-benchmark/.agents/skills/benchflow-experiment-review/scripts/validate_run_artifacts.py', 'sha256': '3b04e627f6dc3c5bfc47825f0c7cc838f3fbf4cb8ed03afc4e42358e5c609215'}, 'task_digest_source': {'file': 'skill-repair-benchmark/src/benchflow/_utils/task_authoring/__init__.py', 'sha256': '6eb569b103fa449dec9ad4a93816e9258d216a3806e1ba5b18ba0ca5eb92d864'}, 'parent': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-runtime-v2-lifecycle-candidate/native_responses_runtime_parent.py', 'sha256': '5a9527de4a62f75da85576e1151defc7f8d5003219e2dd7a8d1e5c443a8ab8e0'}, 'capture': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-runtime-v2-candidate/native_responses_capture.py', 'sha256': '6cf23222566ea1d6c869d99f984c93d01950f9ba88a5a3e0a01a5273fcbd7532'}, 'plane': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-plane-guard-v2-candidate/plane_guard.py', 'sha256': 'd2b775d972bc7f578da4c6b1ab35d4a13078584d85266d4d45d4b555d45c4b19'}, 'post': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-owned-retry-lifecycle-candidate/native_responses_post.py', 'sha256': 'f1b9e1a8702f2e8f43c81f9c5688a3b2a680db8fa9d75fe7d8f3deae91043686'}}

POSTHOC_BINDINGS = {'certificate': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-message-phase-posthoc-validator-candidate/ROOT_SCALE_R01_A03_POSTHOC_COMPATIBILITY.json', 'sha256': 'f4321cfd7059f78a07eda38458cc384b23306b3db14efcc39bf54fa51837f079'}, 'validator': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-message-phase-posthoc-validator-candidate/native_responses_call_bundle.py', 'sha256': 'a21a98dcbdfae9c066b4a838505de9339f1405cd7a1b8edb1810a0c75c404101'}, 'independent_code_review': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-message-phase-posthoc-validator-candidate/INDEPENDENT_CODE_REVIEW.json', 'sha256': '8acfc412df5ba2fcf7b38c2518d347728a0d52475300182cc68d975e83317b45'}, 'independent_actual_revalidation': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-message-phase-posthoc-validator-independent-review/ACTUAL_TWO_CALL_POSTHOC_VALIDATION.json', 'sha256': '7422911158fbd67ce27f663967c1027e721e86358aa5db785fea054b24f5f4e8'}, 'root_code_adoption': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-message-phase-posthoc-validator-candidate/ROOT_OFFLINE_VALIDATOR_ADOPTION.json', 'sha256': 'ded77a591118b79297bc31909f9ba4062f7107ce4714a08b38738898782139c3'}, 'native_audit': {'file': 'experiments/gpt52-generalization-xhigh-20261219/runs/flink-query/scale/run_01_attempt_03/INDEPENDENT_AUDIT.json', 'sha256': '8253ca0a40bb1cad2533697369821a3932440530fb8ae5a0dba54c64d30bfcaa'}, 'native_audit_adoption': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/formal-native-responses-v2-lifecycle-controller-candidate/scale-r01-a03-native-terminal-review/ROOT_NATIVE_ZERO_AUDIT_ADOPTION.json', 'sha256': '9326494ec155a50d560f732b303d49eb5468e54b33eaec5d38721442dd89471a'}}

SKILL = '66fd88c422af825df0da40189990687bb8ff6ead014910d9aa3fb6fe5e0007d8'

class Rejected(ValueError):
    pass

def require(ok, why):
    if not ok: raise Rejected(why)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def file_sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def encoded(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def same(a,b):
    return encoded(a)==encoded(b)

def safe(path, within):
    path=Path(path)
    require(path.is_absolute() and '..' not in path.parts and path.is_relative_to(Path(within)), 'absolute bounded source path required')
    for node in (path,*path.parents):
        require(not node.is_symlink(),'source symlink')
        if node==Path(within):break
    return path

def modules():
    result={}
    for role in PINS:
        pin=PINS[role];path=safe(ROOT/pin['file'],ROOT);raw=path.read_bytes()
        require(sha(raw)==pin['sha256'],'pinned source changed: '+role)
        if role not in ('core','controller','gate','bundle','validator'):continue
        module=types.ModuleType('v7_runtime_'+role);module.__file__=str(path)
        exec(compile(raw,str(path),'exec'),module.__dict__);result[role]=module
    return result

def snapshot(run):
    result={}
    for path in run.rglob('*'):
        mode=path.lstat().st_mode
        require(not stat.S_ISLNK(mode) and (stat.S_ISDIR(mode) or stat.S_ISREG(mode)),'nonregular source member')
        if stat.S_ISREG(mode):
            require(not path.name.startswith('.env') and path.suffix not in ('.pem','.key'),'credential-named source member; source unchanged')
            result[path.relative_to(run).as_posix()]=file_sha(path)
    return result

def expected_task_digest(mapping):
    require(type(mapping) is dict and len(mapping)==45,'prepared45 task map')
    h=hashlib.sha256()
    for rel,digest in sorted(mapping.items()):
        require(not Path(rel).is_absolute() and '..' not in Path(rel).parts and re.fullmatch('[0-9a-f]{64}',digest),'task member identity')
        if Path(rel).name=='.benchflow-source.json':continue
        h.update(rel.encode());h.update(b'\0');h.update(bytes.fromhex(digest))
    return 'sha256:'+h.hexdigest()


def posthoc_support(method,audit,data):
    """Exact one-run validation exception; never rewrites original gate data.

    Whole-run scientific health still comes from the independent native audit.
    a21 is an offline checker, never the bundle executed by the C3 worker.
    """
    evidence={}
    def bound(role):
        ref=POSTHOC_BINDINGS[role];path=safe(ROOT/ref['file'],ROOT)
        raw=path.read_bytes();require(sha(raw)==ref['sha256'],'posthoc '+role+' source changed')
        evidence[role]=deepcopy(ref)
        return raw
    cert=json.loads(bound('certificate'));review=json.loads(bound('independent_code_review'))
    adopted=json.loads(bound('root_code_adoption'));replay=json.loads(bound('independent_actual_revalidation'))
    checker_raw=bound('validator');run=data['run'];before=data['source_files_sha256']
    signed_audit=json.loads(bound('native_audit'));native_adoption=json.loads(bound('native_audit_adoption'))
    require(safe(ROOT/POSTHOC_BINDINGS['native_audit']['file'],ROOT)==run/'INDEPENDENT_AUDIT.json' and before['INDEPENDENT_AUDIT.json']==POSTHOC_BINDINGS['native_audit']['sha256'] and same(signed_audit,audit),'posthoc exact independent native audit')
    require(native_adoption.get('root_adopted') is True and native_adoption.get('healthy') is True and native_adoption.get('classification')==audit['classification'] and native_adoption.get('native_audit_sha256')==POSTHOC_BINDINGS['native_audit']['sha256'] and safe(ROOT/native_adoption['run_root'],ROOT)==run and native_adoption.get('rollout_id')==method['rollout_id'] and native_adoption.get('posthoc_compatibility_sha256')==POSTHOC_BINDINGS['certificate']['sha256'],'posthoc native audit root adoption')
    require(cert.get('schema')=='root-perrun-phase-null-posthoc-compatibility-v1' and cert.get('root_adopted') is True and cert.get('passed') is True and cert.get('posthoc_transport_validation_passed') is True,'posthoc root certificate')
    require(safe(ROOT/cert['run_root'],ROOT)==run and cert['rollout_id']==method['rollout_id']==audit['rollout_id'],'posthoc exact run/rollout')
    require(cert['executed_controller_sha256']==PINS['controller']['sha256']==audit['execution_controller_sha256'] and cert['executed_plan_sha256']==data['plan_sha256']==audit['execution_plan_sha256'],'posthoc actual execution epoch')
    require(cert['executed_bundle_sha256']==PINS['bundle']['sha256']==data['execution_sources']['native_responses_bundle_sha256'],'posthoc original executed bundle')
    require(cert['executed_source_sha256']==data['execution_sources'] and audit.get('execution_bundle_sha256')==PINS['bundle']['sha256'] and audit['source_files_sha256']['EXECUTION_RECEIPT.json']==cert['execution_receipt']['sha256'],'posthoc original source14 through audited receipt')
    for field,name in (('execution_receipt','EXECUTION_RECEIPT.json'),('original_environment_acceptance','ENVIRONMENT_ACCEPTANCE.json'),('original_transport_gate','NATIVE_RESPONSES_TRANSPORT_GATE.json'),('method_result','method_result.json')):
        ref=cert[field];require(safe(ROOT/ref['file'],ROOT)==run/name and ref['sha256']==before[name],'posthoc original '+name+' binding')
    for key in ('validator','independent_code_review','independent_actual_revalidation','root_code_adoption'):
        require(cert[key]==POSTHOC_BINDINGS[key],'posthoc certificate evidence identity')
    require(cert.get('original_environment_passed') is False and cert.get('original_transport_passed') is False and cert.get('execution_source_relabelled') is False and cert.get('original_ENV_or_score_modified') is False and cert.get('model_rerun') is False,'posthoc original false flags preserved')
    require(cert.get('whole_run_healthy_decided') is False and cert.get('full_native_audit_required') is True and cert.get('context_companion_audit_required') is True and cert.get('future_execution_source_rebinding_authorized') is False,'posthoc separate scientific audit')
    require(cert.get('native_reward')==method['reward']==audit['native_reward'] and cert.get('old_failure_code')=='native_output_changed','posthoc native reward and exact cause')
    require(review.get('review_complete') is True and review.get('code_ready') is True and review.get('blocking_findings')==[] and review.get('reviewed_validator_sha256')==POSTHOC_BINDINGS['validator']['sha256'] and review.get('executed_baseline_bundle_sha256')==PINS['bundle']['sha256'],'posthoc independent checker review')
    require(adopted.get('root_adopted') is True and adopted.get('passed') is True and adopted.get('validator')==POSTHOC_BINDINGS['validator'] and adopted.get('independent_code_review')==POSTHOC_BINDINGS['independent_code_review'] and adopted.get('independent_actual_revalidation')==POSTHOC_BINDINGS['independent_actual_revalidation'],'posthoc root code adoption')
    count=len(data['exchanges']);require(type(cert.get('validated_call_count')) is int and cert['validated_call_count']==count>0 and replay.get('actual_two_calls_validated')==count,'posthoc complete call coverage')
    require(safe(Path(replay['actual_run']),ROOT)==run and replay['actual_execution_controller_sha256']==PINS['controller']['sha256'] and replay['actual_executed_bundle_sha256']==PINS['bundle']['sha256'] and replay['actual_execution_receipt_sha256']==before['EXECUTION_RECEIPT.json'] and replay['posthoc_validator_sha256']==POSTHOC_BINDINGS['validator']['sha256'],'posthoc independent replay identity')
    calls=replay['calls'];require(len(calls)==count and all(x['ordinal']==i+1 and x['old_executed_validator_code']=='native_output_changed' and x['new_posthoc_result'].get('passed') is True for i,x in enumerate(calls)),'posthoc replay original failure scope')
    require(data['environment'].get('passed') is False and data['transport_gate'].get('passed') is False,'posthoc original false gates required')
    require(data['environment'].get('failure_classes')==data['transport_gate'].get('failure_classes')==['native_Responses_terminal_evidence_invalid'] and data['environment'].get('cleanup_error_classes')==[] and data['environment'].get('gateway_logs_retained') is True,'posthoc only original local checker failure')
    require(same(data['environment'].get('sse_transport_gate'),data['transport_gate']) and data['environment'].get('old_Chat_prebody_installed') is False,'posthoc original gate copies')
    require(all(x['new_posthoc_result']['source_sha256']=={r:PINS[r]['sha256']for r in ('parent','capture','plane','post')} and x['new_posthoc_result']['posthoc_validator_sha256']==POSTHOC_BINDINGS['validator']['sha256'] for x in calls),'posthoc replay execution source pins')
    module=types.ModuleType('validation_only_message_phase_checker');module.__file__=str(ROOT/POSTHOC_BINDINGS['validator']['file']);exec(compile(checker_raw,module.__file__,'exec'),module.__dict__)
    evidence.update(validation_only=True,original_environment_passed=False,original_transport_passed=False,executed_bundle_sha256=PINS['bundle']['sha256'],executed_controller_sha256=PINS['controller']['sha256'],execution_plan_sha256=data['plan_sha256'],native_audit_sha256=before['INDEPENDENT_AUDIT.json'],validated_call_count=count,original_gate_failure_classes=deepcopy(data['transport_gate']['failure_classes']),independent_actual_call_identities=[{'capture_id':x['new_posthoc_result']['capture_id'],'transport_id':x['new_posthoc_result']['transport_id'],'pid':x['new_posthoc_result']['pid'],'phase_default_count':x['new_posthoc_result']['comparison_only_message_phase_absent_to_null_count']}for x in calls])
    return evidence,module

def validate_epoch(method,audit,data):
    plan,receipt=data['plan'],data['receipt']
    require(audit.get('healthy') is True and audit.get('review_complete') is True and audit.get('ready_for_publication') is True and audit.get('blocking_findings')==[] and audit.get('classification') in ('healthy_pass','healthy_fail'),'native audit not independently healthy')
    require(method.get('task_id')==audit.get('task')==audit.get('task_id')=='flink-query','Flink only')
    require(method.get('termination_reason')==audit.get('termination_reason') in ('end_turn','max_iterations'),'unsupported export outcome; native score unchanged; never rerun')
    require(audit.get('frozen_skill_sha256')==SKILL and plan['tasks']['flink-query']['frozen_skill_sha256']==SKILL,'frozen Skill identity')
    require(plan.get('root_adopted') is True and plan.get('proposal_only') is False,'archived plan unadopted')
    require(audit.get('execution_controller_sha256')==receipt.get('controller_sha256')==PINS['controller']['sha256'],'old or unknown controller')
    require(data['plan_sha256']==audit.get('execution_plan_sha256')==receipt.get('execution_plan_sha256'),'execution plan SHA')
    source=data['execution_sources']
    require(receipt.get('source_sha256')==source and all(plan.get(k)==v for k,v in source.items()),'execution source14 receipt/plan identity')
    if data.get('posthoc_compatibility_evidence') is None:
        require(audit.get('execution_source_sha256')==source,'execution source14 native audit identity')
    else:
        require(data['source_files_sha256']['INDEPENDENT_AUDIT.json']==POSTHOC_BINDINGS['native_audit']['sha256'] and audit.get('execution_bundle_sha256')==PINS['bundle']['sha256'] and audit['source_files_sha256']['EXECUTION_RECEIPT.json']=='e3c60741e9dda0c93d8ab5b0daa3d2b02d7765874e10a0110b3e8529f24c0718','posthoc exact audit receipt source14 identity')
    require(receipt.get('schema')=='Flink-native-Responses-run-execution-identity-v1' and receipt.get('actual_execution_not_validation_relabel') is True,'actual native Responses receipt')
    require(same(receipt.get('native_responses_transport'),plan['native_responses_transport']),'receipt protocol')
    require(plan.get('model')=='ai360/gpt-5.2' and plan.get('reasoning_effort')=='xhigh' and type(plan.get('parent_iteration_limit')) is int and plan['parent_iteration_limit']==60,'plan protocol budget')
    selected=[s for s in plan['tasks']['flink-query']['slots'] if s['split']==audit.get('split') and s['trial']==audit.get('trial')]
    require(len(selected)==1,'selected slot ambiguous');selected=selected[0]
    require(same(receipt.get('selected_slot'),selected) and receipt.get('selected_slot_sha256')==sha(json.dumps(selected,sort_keys=True,separators=(',',':')).encode()),'selected receipt hash')
    attempt=selected.get('attempt',1);split=selected['split'];trial=selected['trial']
    require(split in ('scale','stages','combined') and type(trial) is int and trial in (1,2,3) and type(attempt) is int and attempt>0 and audit.get('attempt')==attempt,'matrix identity')
    require((split!='scale' and attempt==1) or (split=='scale' and trial in (1,2) and attempt>=2) or (split=='scale' and trial==3 and attempt>=9),'historical Chat or unknown native-v2 slot')
    require(plan['native_responses_transport'].get('epoch')=='flink-native-Responses-actual171-v2' and plan['native_responses_transport'].get('primary_cohort')=={'protocol':'NativeV2','independent_trials':9,'groups':3,'trials_per_group':3,'old_two_Chat_trials':'preserved historical references; not primary cohort or quarantine; no causal score claim'},'uniform primary9 protocol contract')
    rid=sha(selected['label'].encode())[:12]+'-'+selected['label'];run=data['run'];roll=data['roll']
    expected=Path(selected.get('output_path',str(BATCH/'runs/flink-query'/split/f'run_{trial:02d}')))
    require(expected==run==Path(audit['output']) and roll==run/'jobs/skillopt'/rid==Path(audit['rollout_dir']) and method.get('rollout_id')==audit.get('rollout_id')==receipt.get('rollout_id')==rid,'run rollout identity')
    require(all(data['slot'].get(k)==v for k,v in selected.items()) and set(data['slot'])-set(selected)<= {'started_at','reasoning_effort','parent_iteration_limit','upstream_transport_timeout_seconds'},'runtime slot mismatch')
    cfg,req,result,benchmark=(data[k] for k in ('config','request','result','benchmark'))
    require(cfg.get('task_path')==req.get('task_id')==result.get('task_name')==benchmark.get('task_id')=='flink-query','native basename task identity')
    task_digest=expected_task_digest(selected['prepared_sha256'])
    require(cfg.get('task_digest')==req.get('task_digest')==result.get('task_digest')==task_digest,'native digest differs from prebound prepared45')
    require(cfg.get('model')==result.get('model')==benchmark.get('model')==method.get('model')=='ai360/gpt-5.2' and cfg.get('reasoning_effort')==benchmark.get('reasoning_effort')==method.get('reasoning_effort')=='xhigh' and req.get('model_selection')=={'model':'ai360/gpt-5.2','provider_route':'ai360','reasoning_effort':'xhigh'},'native model effort')
    require(cfg.get('agent')=='openhands' and cfg.get('skill_mode')=='with-skill' and cfg.get('loop')=={'strategy':'single-shot'} and len(cfg.get('scenes',[]))==1 and len(cfg['scenes'][0].get('turns',[]))==1,'native agent Skill single shot')
    require(req.get('condition')=='method-skill' and req.get('rollout_id')==result.get('rollout_name')==benchmark.get('rollout_id')==rid and benchmark.get('termination_reason')==method['termination_reason'],'native rollout or termination')
    require(type(cfg.get('timeout_sec')) is int and cfg['timeout_sec']==21600 and type(cfg.get('agent_idle_timeout_sec')) is int and cfg['agent_idle_timeout_sec']==3600,'native wall idle')
    for executor in (cfg['executor'],req['protocol'],result['executor'],result['agent_result']['executor']):
        for key,value in (('max_parent_iterations_per_step',60),('wall_clock_safety_timeout_sec',21600),('idle_safety_timeout_sec',3600),('llm_request_safety_timeout_sec',3600)):
            require(type(executor.get(key)) is int and executor[key]==value,'native protocol budget: '+key)
        require(executor.get('delegation_disabled') is True and executor.get('protocol_id')=='skillrepair-v1','native protocol')
    require(result['executor']==result['agent_result']['executor'] and all(result['executor'].get(k)==v for k,v in cfg['executor'].items()),'native executor copies')
    for key in ('error','error_category','verifier_error','verifier_error_category','export_error','idle_timeout_info','agent_timeout_info','transport_error_info','verifier_timeout_info','api_error_info','suspected_api_error_info'):
        require(key in result and result[key] is None,'native top error: '+key)
    require(result.get('partial_trajectory') is False and result.get('trajectory_summary',{}).get('partial_trajectory') is False,'native partial')
    for key in ('execution_ok','comparable','trajectory_complete','iteration_accounting_complete','protocol_evidence_valid'):
        require(method.get(key) is True and benchmark.get(key)==method[key],'native method benchmark flag: '+key)
    for key in ('error','error_category','verifier_error','verifier_error_category','export_error'):
        require(method.get(key) is None and benchmark.get(key) is None,'native method error')
    row=data['native_row'];exchanges=data['exchanges'];count=len(exchanges)
    require(count>0 and method.get('provider_requests')==audit.get('provider_requests')==count and len(row.get('trajectory',[]))==count,'provider/Prime call coverage')
    require(row.get('error') is None and row.get('is_completed') is True and row.get('is_truncated') is False and row.get('info',{}).get('training_ready') is True,'native row flags')
    require(row['info'].get('rollout_name')==rid,'native row rollout')
    iterations=method.get('agent_iterations')
    require(type(iterations) is int and 0 < iterations <= 60 and audit.get('agent_iterations')==benchmark.get('agent_iterations')==iterations,'parent iteration accounting')
    if 'iterations_used' in result['agent_result']:
        require(result['agent_result']['iterations_used']==iterations,'native agent iteration disagreement')
    rewards=[method.get('reward'),audit.get('native_reward'),row.get('reward'),row.get('score'),result.get('rewards',{}).get('reward'),benchmark.get('reward')]
    require(all(type(v) in (int,float) and math.isfinite(v) for v in rewards) and all(v==rewards[0] for v in rewards),'native score disagreement')
    require(data['artifact'].get('exit_code')==0,'native artifact hard gate')
    gate=data['transport_gate'];env=data['environment']
    if data.get('posthoc_compatibility_evidence') is None:
        require(env.get('passed') is True,'native environment gate')
        require(gate.get('passed') is True and gate.get('failure_classes')==[] and type(gate.get('callbacks')) is int and gate['callbacks']==gate.get('httpx_send_entries')==count and env.get('sse_transport_gate')==gate and env.get('old_Chat_prebody_installed') is False,'native transport gates')
    else:
        compatibility=data['posthoc_compatibility_evidence']
        require(compatibility['certificate']==POSTHOC_BINDINGS['certificate'] and compatibility['validated_call_count']==count and env.get('passed') is False and gate.get('passed') is False,'posthoc explicitly retained false gates')
    require(data['callback_gate'].get('passed') is True and data['callback_gate'].get('callbacks')==count and env.get('native_callback_gate')==data['callback_gate'],'native callback gate')
    require(data['fresh_callback_gate']['passed'] is True,'recomputed complete callback gate')
    return {'epoch':'flink-native-Responses-actual171-v2','execution_controller_sha256':source['controller_sha256'],'execution_plan_sha256':data['plan_sha256'],'selected_slot_sha256':receipt['selected_slot_sha256'],'selected_attempt':attempt,'receipt_is_actual_execution':True,'canonical_plan_read':False}


def normal_max_evidence(method: dict, audit: dict, data: dict) -> dict:
    """Validate native parent accounting, separately from provider-call count.

    Pure evidence check: never changes native flags, errors, prompts or scores.
    The MaxIterationsReached ACP error is an expected *budget event*, not a
    license to accept a top-level runtime/provider error or partial trajectory.
    """
    def integer(value, expected, why):
        require(type(value) is int and value == expected, why)

    require(method.get('task_id') == audit.get('task') == audit.get('task_id') == 'flink-query', 'max support is Flink-only')
    require(method.get('model') == 'ai360/gpt-5.2' and method.get('reasoning_effort') == 'xhigh', 'max model/effort mismatch')
    require(audit.get('healthy') is True and audit.get('review_complete') is True
            and audit.get('ready_for_publication') is True and audit.get('classification') in ('healthy_pass', 'healthy_fail')
            and audit.get('blocking_findings') == [], 'max native audit not approved')
    require(method.get('termination_reason') == audit.get('termination_reason') == 'max_iterations', 'max tag mismatch')
    require(audit.get('frozen_skill_sha256') == '66fd88c422af825df0da40189990687bb8ff6ead014910d9aa3fb6fe5e0007d8', 'max frozen Skill changed')
    epoch = validate_epoch(method, audit, data)
    slot, cfg, req, result = (data[k] for k in ('slot', 'config', 'request', 'result'))
    require(slot.get('task') == 'flink-query' and slot.get('split') == audit.get('split')
            and slot.get('trial') == audit.get('trial') and audit.get('attempt') == epoch['selected_attempt'], 'max selected slot mismatch')
    require(slot.get('split') in ('scale', 'stages', 'combined') and type(slot.get('trial')) is int
            and slot['trial'] in (1, 2, 3), 'max slot outside selected matrix')
    require(cfg.get('task_path') == req.get('task_id') == 'flink-query', 'max config/request task identity')
    require(cfg.get('agent') == 'openhands' and cfg.get('model') == method['model']
            and cfg.get('reasoning_effort') == 'xhigh' and cfg.get('skill_mode') == 'with-skill', 'max config identity')
    require(cfg.get('loop') == {'strategy': 'single-shot'} and len(cfg.get('scenes', [])) == 1
            and len(cfg['scenes'][0].get('turns', [])) == 1, 'max is not single-shot')
    require(req.get('condition') == 'method-skill' and req.get('rollout_id') == method.get('rollout_id')
            and result.get('rollout_name') == method['rollout_id'] and result.get('task_name') == 'flink-query', 'max rollout identity')
    integer(data['plan'].get('parent_iteration_limit'), 60, 'plan parent budget')
    integer(slot.get('parent_iteration_limit'), 60, 'slot parent budget')
    integer(method.get('agent_iterations'), 60, 'method parent accounting')
    integer(audit.get('agent_iterations'), 60, 'audit parent accounting')
    integer(cfg.get('timeout_sec'), 21600, 'wall safety changed')
    integer(cfg.get('agent_idle_timeout_sec'), 3600, 'idle safety changed')
    for executor in (cfg['executor'], req['protocol'], result['executor'], result['agent_result']['executor']):
        integer(executor.get('max_parent_iterations_per_step'), 60, 'native parent budget')
        for key, expected in (('wall_clock_safety_timeout_sec', 21600), ('idle_safety_timeout_sec', 3600), ('llm_request_safety_timeout_sec', 3600)):
            integer(executor.get(key), expected, 'native safety budget changed: ' + key)
        require(executor.get('delegation_disabled') is True and executor.get('protocol_id') == 'skillrepair-v1', 'native protocol changed')
    for key, value in cfg['executor'].items():
        require(result['executor'].get(key) == value, 'native executor config changed: ' + key)
    ar, ex = result['agent_result'], result['executor']
    require(ar['executor'] == ex, 'native executor copies disagree')
    for key in ('iteration_accounting_complete', 'iteration_limit_reached'):
        require(ex.get(key) is True, 'missing actual budget accounting: ' + key)
    integer(ex.get('iteration_limit_hits'), 1, 'not exactly one limit hit')
    integer(ar.get('iterations_used'), 60, 'agent parent count')
    integer(ar.get('max_iterations_per_run'), 60, 'agent maximum count')
    require(ar.get('stop_reason') == ex.get('stop_reason') == 'max_iterations'
            and ar.get('acp_stop_reason') == 'max_turn_requests', 'native stop reason mismatch')
    acp, agent_acp = data['acp'], data['agent_acp']
    require(acp == agent_acp and acp, 'ACP copies disagree')
    outcomes = [e for e in acp if e.get('type') == 'agent_iteration_outcome']
    require(len(outcomes) == 1 and acp[-1] == outcomes[0], 'missing/duplicate/nonterminal budget outcome')
    outcome = outcomes[0]
    for key, value in {'prompt_ordinal': 1, 'iterations_used': 60, 'max_iterations': 60, 'preloaded_skill_count': 2}.items():
        integer(outcome.get(key), value, 'budget outcome count: ' + key)
    require(all(outcome.get(k) == v for k, v in {'stop_reason': 'max_iterations', 'acp_stop_reason': 'max_turn_requests',
            'execution_status': 'error', 'error_code': 'MaxIterationsReached', 'skill_context_preloaded': True,
            'skill_bundle_sha256': 'sha256:02e5d03f489a292a0427c7da9655698fee90df0f88ff87a7d472d48c7f9829a1'}.items()), 'not the normal native parent-limit signature')
    require(outcome.get('skill_context_preloaded') is True, 'max Skill preload flag is not boolean true')
    prompt_run = {k: v for k, v in outcome.items() if k != 'type'}
    require(ex.get('prompt_runs') == ar.get('prompt_runs') == [prompt_run], 'native prompt accounting disagrees')
    normal = audit.get('normal_budget_termination', {})
    require(normal.get('kind') == 'parent_iteration_limit' and normal.get('healthy_completed_native_trial') is True
            and normal.get('genuine_wall_timeout') is False and normal.get('voluntary_end_turn_or_finish') is False
            and normal.get('raw_ACP_outcome') == outcome, 'normal-budget semantic audit missing')
    for key in ('error', 'error_category', 'verifier_error', 'verifier_error_category', 'export_error',
                'idle_timeout_info', 'agent_timeout_info', 'transport_error_info', 'verifier_timeout_info', 'api_error_info', 'suspected_api_error_info'):
        require(key in result and result[key] is None, 'native runtime error: ' + key)
    require(result.get('partial_trajectory') is False and result.get('trajectory_summary', {}).get('partial_trajectory') is False, 'partial native max run')
    for key in ('execution_ok', 'comparable', 'trajectory_complete', 'iteration_accounting_complete', 'protocol_evidence_valid'):
        require(method.get(key) is True, 'max method incomplete: ' + key)
    for key in ('error', 'error_category', 'verifier_error', 'verifier_error_category', 'export_error'):
        require(method.get(key) is None, 'max method error: ' + key)
    for key in ('rollout_id', 'task_id', 'reward', 'termination_reason', 'agent_iterations', 'provider_requests',
                'execution_ok', 'comparable', 'trajectory_complete', 'iteration_accounting_complete', 'protocol_evidence_valid',
                'error', 'error_category', 'verifier_error', 'verifier_error_category', 'export_error'):
        require(data['benchmark'].get(key) == method.get(key), 'benchmark/method conflict: ' + key)
    require(data['environment'].get('passed') is True and data['artifact'].get('exit_code') == 0, 'native hard gates failed')
    row, exchanges = data['native_row'], data['exchanges']
    require(row.get('error') is None and row.get('is_completed') is True and row.get('is_truncated') is False
            and row.get('info', {}).get('training_ready') is True, 'max native flags not complete')
    count = len(exchanges)
    require(count > 0 and len(row.get('trajectory', [])) == count, 'max exchange coverage')
    integer(method.get('provider_requests'), count, 'method provider accounting')
    integer(audit.get('provider_requests'), count, 'audit provider accounting')
    # Shared native Responses epoch guard already validates every callback/model/error/usage.
    return {'kind': 'normal_60_parent_iteration_limit', 'raw_ACP_outcome': deepcopy(outcome),
            'parent_iterations': 60, 'provider_exchanges': count, 'provider_count_is_not_parent_count_definition': True,
            'execution_plan_sha256': data['plan_sha256'], 'native_source_flags': {k: deepcopy(row.get(k)) for k in ('is_completed', 'is_truncated', 'error', 'stop_condition')},
            'native_info_training_ready': row['info']['training_ready'], 'native_partial_trajectory': result['partial_trajectory'],
            'execution_epoch_evidence': epoch}


def runtime_private_root(run, runtime_id):
    return safe(ROOT/'.local/native-responses-formal-vault'/BATCH.name/run.relative_to(BATCH)/runtime_id,ROOT/'.local/native-responses-formal-vault')


def load_run(run):
    run=safe(Path(run).absolute(),BATCH/'runs/flink-query')
    audit_raw=(run/'INDEPENDENT_AUDIT.json').read_bytes()
    # No other run artifact is opened until the explicit terminal audit exists.
    basic=json.loads(audit_raw)
    require(basic.get('healthy') is True and basic.get('review_complete') is True and basic.get('execution_controller_sha256')==PINS['controller']['sha256'],'missing healthy exactepoch audit')
    mods=modules();core=mods['core'];read_json=core.object_json
    audit=read_json(audit_raw);before=snapshot(run)
    require(type(audit.get('source_files_sha256')) is dict and set(before)==set(audit['source_files_sha256'])|{'INDEPENDENT_AUDIT.json'} and all(before.get(k)==v for k,v in audit['source_files_sha256'].items()),'full native audit ledger mismatch')
    def read(relative):
        path=safe(run/relative,run);require(str(path.relative_to(run)) in before,'unaudited source');return read_json(path.read_bytes())
    def lines(path):
        values=[];hashes=[]
        with safe(path,run).open('rb') as stream:
            for raw in stream:
                require(bool(raw.strip()),'blank native JSONL line');values.append(read_json(raw));hashes.append(sha(raw))
        require(values,'empty native JSONL');return values,hashes
    method=read('method_result.json');roll=safe(Path(method['rollout_dir']),run);prefix=roll.relative_to(run).as_posix()
    plan_raw=(run/'EXECUTION_PLAN.json').read_bytes();plan=read_json(plan_raw)
    controller=mods['controller']
    sources={key:file_sha(safe(ROOT/relative,ROOT)) for key,relative in controller.SOURCE_FILES.items()}
    require(len(sources)==14,'execution source count')
    controller.validate_sse_transport_plan(plan);controller.validate_backend_route(plan);controller.validate_sse_provider_evidence(plan)
    require(file_sha(ROOT/PINS['task_digest_source']['file'])==PINS['task_digest_source']['sha256'],'native taskdigest source changed')
    native_results=(roll/'results.jsonl').read_bytes();rows=native_results.splitlines();require(len(rows)==1,'native results row count');row=read_json(rows[0])
    exchanges,line_shas=lines(roll/'trajectory/llm_trajectory.jsonl')
    data={'run':run,'roll':roll,'plan':plan,'plan_raw':plan_raw,'plan_sha256':sha(plan_raw),'receipt':read('EXECUTION_RECEIPT.json'),'slot':read('slot.json'),
          'environment':read('ENVIRONMENT_ACCEPTANCE.json'),'artifact':read('ARTIFACT_GATE.json'),'transport_gate':read('NATIVE_RESPONSES_TRANSPORT_GATE.json'),
          'callback_gate':read('NATIVE_CALLBACK_GATE.json'),'native_row':row,'exchanges':exchanges,'execution_sources':sources,
          'fresh_callback_gate':mods['gate'].callback_gate(exchanges),'source_files_sha256':before}
    for key,name in (('config','config.json'),('request','executor_request.json'),('result','result.json'),('benchmark','benchmark_result.json')):data[key]=read(prefix+'/'+name)
    data['acp'],_=lines(roll/'trajectory/acp_trajectory.jsonl');data['agent_acp'],_=lines(roll/'agent/acp_trajectory.jsonl')
    health=mods['validator'].validate_rollout(roll)
    require(health.get('healthy') is True and health.get('issues')==[],'recomputed native ACP/LLM/Prime health failed')
    frozen=controller.frozen_install_terminal_gate(run,plan)
    require(frozen.get('passed') is True and data['environment'].get('frozen_agent_install_gate')==frozen,'actual171 installation gate')
    compatibility=None;call_validator=mods['bundle']
    if data['environment'].get('passed') is not True or data['transport_gate'].get('passed') is not True:
        compatibility,call_validator=posthoc_support(method,audit,data)
        data['posthoc_compatibility_evidence']=compatibility
    epoch=validate_epoch(method,audit,data)
    termination={'kind':'end_turn','execution_epoch_evidence':epoch}
    if method['termination_reason']=='max_iterations':
        termination=normal_max_evidence(method,audit,data)
        calls=[x for x in exchanges[-1]['metadata']['provider_native_response']['output'] if x.get('type')=='function_call']
        completed={e.get('tool_call_id') for e in data['acp'] if e.get('type')=='tool_call' and e.get('status')=='completed'}
        require(calls and all(c.get('name')!='finish' and c.get('call_id') in completed for c in calls),'normalmax terminal tool observations unsupported; do not invent')
    runtime=read('gateway-native-responses/NATIVE_RESPONSES_RUNTIME.json')
    require(runtime.get('errors')==[] and len(runtime.get('runtimes',[]))==1,'single native Responses runtime')
    owned=runtime['runtimes'][0];pid=owned['process_pid']
    require(type(pid) is int and pid>1 and owned['child_health_verified'] is True and owned['writer_returned'] is True and (data['transport_gate'].get('actual_proxy_pid')==pid if compatibility is None else all(x['pid']==pid for x in compatibility['independent_actual_call_identities'])),'runtime installation PID')
    private=runtime_private_root(run,owned['id'])
    require(private.stat().st_uid==os.geteuid() and stat.S_IMODE(private.stat().st_mode)==0o700,'private vault ownership')
    captures=owned['captures'];require(captures and captures[-1]['proxy_process_exited'] is True,'proxy not recorded exited')
    current_private=snapshot(private)
    ledger={k:v['sha256'] for k,v in captures[-1]['private_files_hash_only'].items()}
    require(current_private==ledger,'complete private source ledger mismatch')
    anchor_numbers=[i for i,c in enumerate(captures,1) if 'CHILD_INSTALLED.json' in c['files_sha256']];require(anchor_numbers,'child anchor missing')
    public=run/'gateway-native-responses';latest=public/(owned['id']+'-'+str(len(captures)))/'SNAPSHOT.json';anchor_dir=public/(owned['id']+'-'+str(anchor_numbers[-1]))
    require(same(read(str(latest.relative_to(run))),captures[-1]),'latest parent snapshot differs')
    def link(path):return {'file':str(path),'sha256':file_sha(path)}
    bootstraps=sorted(private.glob('bootstrap-plan-*.json'));require(bootstraps,'private bootstrap missing')
    receipt={'schema':'native-responses-call-bundle-receipt-v1','mode':'formal-child','private_root':str(private),'pid':pid,
             'sources':{role:{'file':str(ROOT/controller.NATIVE_COMPONENTS[role]['file']),'sha256':controller.NATIVE_COMPONENTS[role]['sha256']} for role in ('parent','capture','plane','post')},
             'anchor':link(anchor_dir/'CHILD_INSTALLED.json'),'anchor_manifest':link(anchor_dir/'SNAPSHOT.json'),'manifest':link(latest),'bootstrap_plan':link(bootstraps[-1])}
    fids={x['metadata']['native_frontend_capture_id'] for x in exchanges};tids={x['metadata']['provider_capture_id'] for x in exchanges}
    require({p.name for p in (private/'frontend').iterdir()}==fids and {p.name for p in (private/'transport').iterdir()}==tids,'orphan or partial private call')
    reports=[];providers=[];links=[];trial={k:deepcopy(method.get(k)) for k in ('task_id','model','reasoning_effort','rollout_id','reward','termination_reason','agent_iterations','provider_requests','execution_ok','comparable','trajectory_complete','iteration_accounting_complete','protocol_evidence_valid')}
    for i,(exchange,step) in enumerate(zip(exchanges,row['trajectory'])):
        require(step.get('extras',{}).get('exchange_index')==i and step.get('is_truncated') is False and same(step.get('response'),exchange['response']['body']) and type(step.get('reward')) in (int,float) and math.isfinite(step['reward']),'Prime step response/index/reward mismatch')
        meta=exchange['metadata'];front=meta['native_frontend_capture_id'];transport=meta['provider_capture_id']
        report=call_validator.validate_call_bundle(private/'frontend'/front,private/'transport'/transport,exchange,receipt)
        require(report['passed'] is True and report['executed_parent_verified'] is True and report.get('source_profile')=='formal-native-responses-actual171-v2' and report.get('source_sha256')=={r:PINS[r]['sha256']for r in ('parent','capture','plane','post')},'formal-v2 percall bundle failed')
        if compatibility is not None:
            prior=compatibility['independent_actual_call_identities'][i]
            require(report.get('validation_mode')=='posthoc-pinned-message-phase-DTO-default' and report.get('validation_baseline_executed_bundle_sha256')==PINS['bundle']['sha256'] and report.get('posthoc_validator_sha256')==POSTHOC_BINDINGS['validator']['sha256'] and report.get('original_execution_ENV_or_score_modified') is False and prior=={'capture_id':front,'transport_id':transport,'pid':report['pid'],'phase_default_count':report['comparison_only_message_phase_absent_to_null_count']} and prior['phase_default_count']>0,'posthoc recomputed percall evidence')
        reports.append(report);provider=meta['provider_native_response'];providers.append(provider)
        links.append({'exchange_index':i,'capture_id':front,'transport_id':transport,'provider_response_id':provider['id'],'frontend_response_id':exchange['response']['body']['id'],
            'request_body_sha256':core.digest(exchange['request']['body']),'native_response_sha256':core.digest(exchange['response']['body']),'provider_terminal_sha256':core.digest(provider),'exchange_canonical_sha256':core.digest(exchange),
            'source_sha256':sources,'artifact_sha256':{'official_llm_jsonl':before[prefix+'/trajectory/llm_trajectory.jsonl'],'official_llm_line':line_shas[i],'native_original_results':sha(native_results),'execution_plan':data['plan_sha256'],'execution_receipt':before['EXECUTION_RECEIPT.json'],'native_audit':before['INDEPENDENT_AUDIT.json']},
            'native_step_reward':deepcopy(step['reward']),'private_bundle_artifact_sha256':report['artifact_sha256'],'official_artifact_redaction_comparison':True})
    projection=core.derive_native_views(exchanges,providers,links,native_trial_metadata=trial)
    prime_links=[core.link_chat_projection(view,{'artifact_file':prefix+'/results.jsonl','artifact_sha256':sha(native_results),'exchange_index':i,'native_step_reward':deepcopy(row['trajectory'][i]['reward']),'native_step_prompt_sha256':core.digest(row['trajectory'][i]['prompt']),'native_step_completion_sha256':core.digest(row['trajectory'][i]['completion'])}) for i,view in enumerate(projection['views'])]
    require(snapshot(run)==before and snapshot(private)==current_private,'sources drifted during conversion')
    manifest={'schema':'private-full-native-responses-context-evidence-candidate-v7-runtime-v2','primary_protocol':'NativeV2','primary_cohort_size':9,'registry_target':'CONTEXT_COMPANIONS_flink-query_native_v2.json','source_run':str(run.relative_to(ROOT)),'rollout_id':method['rollout_id'],'experiment_count':1,'exchange_view_count':len(exchanges),
        'native_trial_reward':row['reward'],'native_score':row['score'],'native_correct_items':audit['native_correct_items'],'native_total_items':audit['native_total_items'],'source_files_sha256':before,
        'native_original_results_sha256':sha(native_results),'native_llm_sha256':before[prefix+'/trajectory/llm_trajectory.jsonl'],'converter_sha256':file_sha(Path(__file__)),
        'pure_core_sha256':PINS['core']['sha256'],'source_helper_versions_sha256':{v['file']:v['sha256'] for v in PINS.values()},'execution_epoch_evidence':epoch,'source_termination_evidence':termination,
        'per_exchange_format_valid':True,'per_exchange_actual_context_complete':True,'all_provider_exchanges_accounted_for':True,'runtime_source_and_health_anchors_verified_by_wrapper':True,
        'context_fidelity_plane':'official complete native logged JSON after the pinned native artifact redactor; not unredacted wire bytes','private_raw_payloads_copied':False,'official_redaction_correspondence_per_call':reports,
        'native_original_view':'Original Prime row byte-identical; its official normalizer may merge same-callID tool outputs and strip typed reasoning. This is only a lossy linked projection; original training_ready unchanged.',
        'Prime_projection_limitation_evidence':{'file':'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-v2-prime-structure-preflight/STRUCTURE_RESULT.json','sha256':'f5ed63f47e97a6dd17dae273d0fdc8d1ced62028875f348cff2ae4ca693db088'},
        'private_full_SSE_and_original_frontend_provider_remain_local_hash_linked':True,'opaque_decoded_or_replay_ready':False,'flat_SFT_ready':False,'percall_view_canonical_sha256':[core.digest(v)for v in projection['views']],'collection_canonical_sha256':core.digest(projection),'lossy_prime_projection_links':prime_links,
        'episode_flatten_ready':False,'episode_context_prefix_ready':False,'training_ready':False,'adopted':False,'publication_allowed':False,'model_calls':0,'network_calls':0,'training_runs':0,
        'posthoc_compatibility_evidence':compatibility,'original_local_gate_status':{'environment_passed':data['environment']['passed'],'transport_passed':data['transport_gate']['passed'],'environment_sha256':before['ENVIRONMENT_ACCEPTANCE.json'],'transport_gate_sha256':before['NATIVE_RESPONSES_TRANSPORT_GATE.json']},'validation_only_source_bindings':POSTHOC_BINDINGS if compatibility is not None else {},'core_projection_flags_unchanged':True,'source_method_termination_reason':method['termination_reason'],'supported_run_scope':'Only this signed healthy exact C3lifecycle NativeV2 perrun epoch in primary9; old2 historical Chat are not read or re-exported.',
        'unsupported_outcome_policy':'Other outcomes or core-unsupported legitimate incomplete reason are export-unsupported, not unhealthy science and never cause a rerun.',
        'current_run_context_independent_review':'Not performed by converter. Separate review/rootadoption and explicit registry required.','target_trainer_tokenizer_and_max_context':'Not evaluated; provider usage is not target tokenizer proof.',
        'privacy_scan':{'actual_credentials_scanned':False,'publication_privacy_ready':False,'note':'Only explicit caller-supplied RAM secrets can be checked; final exact-secret/recursive package scans remain mandatory.'}}
    return projection,{'manifest':manifest,'native_original_bytes':native_results,'native_row':row,'run':run,'private_root':private,'private_files_sha256':current_private}


CREDENTIAL_PATTERNS=(re.compile(rb'sk-[A-Za-z0-9_-]{20,}'),re.compile(rb'AKIA[A-Z0-9]{16}'),re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),re.compile(rb'(?i)Bearer[ \t]+[A-Za-z0-9_.~+/-]{16,}'))

def scan_payloads(payloads, secret_values=None):
    if secret_values is not None:
        require(type(secret_values) in (tuple,list) and bool(secret_values) and all(type(x) is bytes and bool(x) for x in secret_values),'explicit nonempty RAM secret values required')
    for raw in payloads.values():
        require(not any(p.search(raw) for p in CREDENTIAL_PATTERNS),'high-confidence credential detected; source unchanged')
        require(not any(value in raw for value in secret_values or ()),'actual credential detected; source unchanged')
    return {'high_confidence_patterns_scanned':True,'actual_credentials_scanned':secret_values is not None,'payload_count':len(payloads),'publication_privacy_ready':False,'publication_still_requires_package_privacy_scan':True}


def write_candidate(dest,candidate,evidence,*,secret_values=None):
    dest=Path(dest).absolute();base=BATCH/'derived-training-candidates'
    require(dest.parent==base and dest.name not in ('','.','..') and not os.path.lexists(dest),'new direct candidate child required')
    safe(base,BATCH)
    manifest=deepcopy(evidence['manifest'])
    require(snapshot(evidence['run'])==manifest['source_files_sha256'] and snapshot(evidence['private_root'])==evidence['private_files_sha256'],'source drift before writer')
    require(type(candidate) is dict and candidate.get('episode') is None and candidate.get('episode_flatten_ready') is False and candidate.get('training_ready') is False,'no flat or training claims permitted')
    require([sha(encoded(view))for view in candidate.get('views',[])]==manifest['percall_view_canonical_sha256'] and sha(encoded(candidate))==manifest['collection_canonical_sha256'],'candidate changed since verified load')
    payloads={'native-results.original.jsonl':evidence['native_original_bytes'],'full-context-exchanges.candidate.jsonl':b''.join(encoded(x)+b'\n' for x in candidate['views'])}
    require(sha(payloads['native-results.original.jsonl'])==manifest['native_original_results_sha256'] and len(candidate['views'])==manifest['exchange_view_count'],'writer candidate coverage')
    manifest['privacy_scan']=scan_payloads(payloads,secret_values);manifest['candidate_artifact_sha256']={name:sha(raw) for name,raw in payloads.items()}
    payloads['MANIFEST.json']=json.dumps(manifest,indent=2,ensure_ascii=False,allow_nan=False).encode()+b'\n'
    scan_payloads(payloads,secret_values)
    base.mkdir(mode=0o700,exist_ok=True);require(not base.is_symlink() and base.stat().st_uid==os.geteuid() and stat.S_IMODE(base.stat().st_mode)==0o700,'private candidate base')
    dest.mkdir(mode=0o700)
    for name,raw in payloads.items():
        fd=os.open(dest/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600)
        with os.fdopen(fd,'wb') as handle:handle.write(raw);handle.flush();os.fsync(handle.fileno())
    require(snapshot(evidence['run'])==manifest['source_files_sha256'] and snapshot(evidence['private_root'])==evidence['private_files_sha256'],'source drift after writer; candidate not adopted')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',type=Path);parser.add_argument('--out',type=Path);args=parser.parse_args(argv)
    if args.run is None:
        require(args.out is None,'run required');print(json.dumps({'dry_run':True,'files_read_or_written':False,'credentials_or_native_network_calls':False,'actual_derive':False}));return 0
    candidate,evidence=load_run(args.run)
    if args.out is not None:write_candidate(args.out,candidate,evidence)
    print(json.dumps({'exchange_views':len(candidate['views']),'native_trial_reward':evidence['manifest']['native_trial_reward'],'canonical_adopted':False,'training_ready':False,'model_calls':0,'network_calls':0}));return 0

if __name__=='__main__':raise SystemExit(main())
