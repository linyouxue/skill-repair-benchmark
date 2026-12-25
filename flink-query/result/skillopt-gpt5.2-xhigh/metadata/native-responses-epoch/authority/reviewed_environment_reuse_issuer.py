"""Read-only environment certificate for C4's offline-checker-only revision.

Explicit execution writes one derived certificate. Never calls Docker, native
libraries, provider APIs or edits task/run/control/cache originals.
"""
import argparse
import ast
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[5]
BATCH=ROOT/'experiments/gpt52-generalization-xhigh-20261219'
D=HERE.parent
OLD=D/'formal-native-responses-v2-lifecycle-controller-candidate'
CONTROLLER=HERE/'run_generalization_native_responses_candidate.py'
OLD_CONTROLLER='b6f308f209c452449dcfa23ca4053c4ec36709aae66890ad58b582c0291dff6d'
NEW_CONTROLLER='4d59e194774e86d17eb0329bad024e69927719605146ac2654ada97eb865feee'
OLD_PLAN_SHA='964037e6afbeffe2696c09240cb5806e45304efc540d001f18ff84be54df9270'
OLD_CERT_SHA='9462be86b0e48700c165c43523b3ff7045977aa11a87a9e4cda6d923ade32d8c'
BUNDLE=D/'native-responses-message-phase-posthoc-validator-candidate/native_responses_call_bundle.py'
BUNDLE_SHA='a21a98dcbdfae9c066b4a838505de9339f1405cd7a1b8edb1810a0c75c404101'
NEW_REVIEW=D/'native-responses-runtime-v2-lifecycle-candidate/ROOT_DTO_BUNDLE_CODE_REVIEW_AND_ADOPTION.json'
MATRIX=OLD/'UNIFORM9_INPUTS_CACHE_MATRIX_PROPOSAL.json'
MATRIX_SHA='b06b9be192e435477f04c62658d2236730fae41d8b9b2ce2ac0898f8d3dddebc'
RUN=BATCH/'runs/flink-query/scale/run_01_attempt_03'
AUDIT_SHA='8253ca0a40bb1cad2533697369821a3932440530fb8ae5a0dba54c64d30bfcaa'

def require(ok,code):
    if not ok:raise ValueError(code)

def safe(p):
    p=Path(p)
    require(p.is_absolute() and p.is_relative_to(ROOT) and '..'not in p.parts,'scope')
    for v in (p,*p.parents):
        if v==ROOT.parent:break
        require(not v.is_symlink(),'symlink')
    return p

def sha(p):return hashlib.sha256(safe(p).read_bytes()).hexdigest()
def read(p):return json.loads(safe(p).read_text())
def fixed(p,s):require(sha(p)==s,'fixed_reference_hash');return read(p)
def equal(a,b):return json.dumps(a,sort_keys=True,allow_nan=False,separators=(',',':'))==json.dumps(b,sort_keys=True,allow_nan=False,separators=(',',':'))

def expected_plan(before,review_ref):
    x=deepcopy(before)
    x['controller_sha256']=NEW_CONTROLLER
    x['native_responses_bundle_sha256']=BUNDLE_SHA
    x['native_responses_transport']['components']['bundle']={'file':BUNDLE.relative_to(ROOT).as_posix(),'sha256':BUNDLE_SHA}
    x['native_responses_v2_runtime_review']=review_ref
    x['fresh_uv_cache_epoch']['validation_controller_sha256']=NEW_CONTROLLER
    x['fresh_uv_cache_epoch']['pending_count']=8
    return x

def empty_cache(path,record):
    p=safe(path);st=p.stat()
    require(p.is_dir() and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o755 and not any(p.iterdir()),'pending_cache_not_owned_empty0755')
    require((st.st_dev,st.st_ino,st.st_uid)==(record['cache_device'],record['cache_inode'],record['cache_uid']),'pending_cache_identity_changed')
    return {'split':record['split'],'trial':record['trial'],'host_cache':str(p),'device':st.st_dev,'inode':st.st_ino,'uid':st.st_uid,'mode':'0755','empty':True}

def verify(plan_path):
    before=fixed(HERE/'C3_EXECUTED_PLAN_REFERENCE.json',OLD_PLAN_SHA)
    oldcert=fixed(OLD/'ACTUAL_LIFECYCLE_ENVIRONMENT_REUSE_CERTIFICATE.json',OLD_CERT_SHA)
    require(oldcert['environment_compatible'] is True and oldcert['canary_reusable'] is True and oldcert['validation_controller_sha256']==OLD_CONTROLLER and oldcert['current_plan_sha256_at_validation']==OLD_PLAN_SHA,'old_certificate_identity')
    require(sha(OLD/CONTROLLER.name)==OLD_CONTROLLER and sha(CONTROLLER)==NEW_CONTROLLER and sha(BUNDLE)==BUNDLE_SHA,'source_changed')
    def defs(p):return {n.name:ast.dump(n,include_attributes=False)for n in ast.parse(safe(p).read_text()).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
    require(defs(OLD/CONTROLLER.name)==defs(CONTROLLER),'controller_logic_changed')
    review=read(NEW_REVIEW)
    require(review.get('root_adopted') is True and review.get('review_complete') is True and review.get('code_ready') is True and review.get('blocking_findings')==[],'component_review')
    review_ref={'file':str(NEW_REVIEW),'sha256':sha(NEW_REVIEW)}
    plan=read(plan_path);require(equal(plan,expected_plan(before,review_ref)),'nonchecker_plan_delta')
    component_map={r:v['sha256']for r,v in plan['native_responses_transport']['components'].items()if r!='gate'}
    require(review['reviewed_component_sha256']==component_map,'reviewed_components_changed')
    for v in plan['native_responses_transport']['components'].values():require(sha(ROOT/v['file'])==v['sha256'],'component_source_changed')
    for p,s in plan['native_responses_host_sources'].items():require(sha(ROOT/p)==s,'host102_changed')
    audit=fixed(RUN/'INDEPENDENT_AUDIT.json',AUDIT_SHA)
    require(audit['review_complete'] is True and audit['healthy'] is True and audit['blocking_findings']==[] and audit['execution_controller_sha256']==OLD_CONTROLLER and audit['execution_plan_sha256']==OLD_PLAN_SHA,'prior_native_audit')
    observed={p.relative_to(RUN).as_posix():sha(p)for p in RUN.rglob('*')if p.is_file()}
    require(set(observed)==set(audit['source_files_sha256'])|{'INDEPENDENT_AUDIT.json'} and all(observed[k]==v for k,v in audit['source_files_sha256'].items()),'prior_native_ledger')
    compatibility=audit['posthoc_compatibility'];fixed(Path(compatibility['root_perrun_compatibility_file']),compatibility['root_perrun_compatibility_sha256'])
    matrix=fixed(MATRIX,MATRIX_SHA);cache_records={(r['split'],r['trial']):r for r in matrix['actual_independent_empty_caches']}
    slots=plan['tasks']['flink-query']['slots'];require(len(slots)==9 and len(cache_records)==9,'matrix')
    for slot in slots:
        task=safe(slot['task_path']);actual={p.relative_to(task).as_posix():sha(p)for p in task.rglob('*')if p.is_file()}
        require(len(actual)==45 and equal(actual,slot['prepared_sha256']) and len(slot['core_sha256'])==13,'prepared45_changed')
    facts=[]
    for row in plan['fresh_uv_cache_epoch']['per_slot']:
        key=(row['split'],row['trial']);rec=cache_records[key]
        require(row['host_cache']==rec['cache_path'] and row['container_cache']=='/root/.cache/uv','cache_mount_changed')
        if key!=('scale',1):facts.append(empty_cache(Path(row['host_cache']),rec))
    require(len(facts)==8 and len({(f['device'],f['inode'])for f in facts})==8,'eight_pending_caches')
    # Old native canary/install execution references are retained literally.
    historical_keys=('execution_controller_sha256','original_execution_plan_sha256','historical_execution_controller_role','original_report_sha256','original_native_REPORT_sha256','original_exact171_REPORT_sha256','actual_canary_and_install_same_image_id','old_controls_actually_executed','original_JAR_or_image_historical_binary_identity_claimed')
    return {**{k:oldcert[k]for k in historical_keys},'schema':'Flink-checker-only-continuation-environment-certificate-v1','created_at':datetime.now(timezone.utc).isoformat(),
            'task':'flink-query','environment_compatible':True,'canary_reusable':True,
            'certificate_issuer_sha256':sha(Path(__file__)),'validation_controller_sha256':NEW_CONTROLLER,'current_plan_sha256_at_validation':sha(plan_path),'validation_plan_file':str(plan_path),
            'validated_source_sha256':{**oldcert['validated_source_sha256'],'controller_sha256':NEW_CONTROLLER,'native_responses_bundle_sha256':BUNDLE_SHA},
            'prior_environment_certificate_file':str(OLD/'ACTUAL_LIFECYCLE_ENVIRONMENT_REUSE_CERTIFICATE.json'),'prior_environment_certificate_sha256':OLD_CERT_SHA,
            'prior_certificate_facts_scope':'Original C3 initial-nine environment/input/cache observations retained as historical facts, not claimed fresh at C4 time.',
            'input_checks':{'prepared_files_each':45,'core_files_each':13,'all9_slots_unchanged':True,'current_pending_cache_facts':facts,'first_native_trial_completed_cache_used_not_claimed_empty':True},
            'current_pending_count':8,'first_native_audit_file':str(RUN/'INDEPENDENT_AUDIT.json'),'first_native_audit_sha256':AUDIT_SHA,
            'parent_capture_plane_post_request_sources_unchanged':True,'offline_checker_revision_only':True,'new_model_calls':0,'new_docker_or_native_or_canary_runs':0,
            'formal_ready':False,'formal_execution_approved':False,'publication_approved':False,'root_adopted':False}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--execute',action='store_true');p.add_argument('--plan',type=Path);p.add_argument('--output',type=Path);a=p.parse_args(argv)
    if not a.execute:print(json.dumps({'dry_run':True,'file_reads':0,'model_Docker_calls':0}));return 0
    require(a.plan is not None and a.output is not None,'explicit_paths');out=safe(a.output);require(out.parent==HERE and not out.exists(),'exclusive_derived_output')
    data=verify(safe(a.plan))
    with out.open('x')as f:json.dump(data,f,indent=2);f.write('\n')
    print(json.dumps({'environment_compatible':True,'current_pending_count':8,'certificate_sha256':sha(out),'formal_execution_approved':False}));return 0

if __name__=='__main__':raise SystemExit(main())
