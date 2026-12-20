"""Pure OFFLINE environment reuse for the exact new Flink SSE epoch.

No native imports, env/credentials, subprocess, Docker, compiler or model calls.
Existing actual AMD64 and 171 controls remain old executions. The certificate
never grants SSE/provider/formal/publication readiness. Default CLI writes nothing.
"""
from __future__ import annotations
import argparse
import ast
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import tarfile

ROOT=Path(__file__).resolve().parents[1]
BATCH=ROOT/'experiments/gpt52-generalization-xhigh-20261219'
OLD_CONTROLLER='185cfeab833cf88bef283e892445d90df9ca68ce8b6d05285ce6cc0a22b4050f'
OLD_PLAN='c1418f9aabb6e97205a4bf16f813f215161633aa4dfd5f3b04dd848a44f90640'
NEW_CONTROLLER='2e7439fbdcbf18a7c9589550f561b77e16c8666afe045b645ba35b5c4661a217'
IMAGE='sha256:1d4b943e0d42d584e1ddb572c9888c2406d246e23bb7cd8551053ef2118cc70a'
FROZEN='66fd88c422af825df0da40189990687bb8ff6ead014910d9aa3fb6fe5e0007d8'
CANARY_DIR=BATCH/'runtime_canaries/flink-query/nonmodel-full-20261220-a02'
INSTALL_DIR=BATCH/'install_canaries/flink-query/exact171-20261220-a05'
OLD_ARCHIVE=BATCH/'startup_checks/flink-before-r03-provider-fault'
PINS={
 'scripts/certify_flink_native_canary.py':'baa7124d165f0ec88a11297d413aa3248b2bf7bb3b19499e69d1f07299118cbf',
 'scripts/gpt52_frozen_agent_install.py':'790e33e113c57e5cfd11f324116af1f1eb202fb0a3551d18170bba3619c35023',
 'experiments/stable-runtime-20261219/frozen-agent-install/R1_CONSTRAINTS_CANDIDATE.json':'94e77ea2451b915bc2d95ca215b197d300e3082df55f3f79330175008bfde74e',
 'adapters/common/executor_api.py':'469998450625298feb3594d5c26eb2298ddc5327ac591cdfabc73f13844d3a93',
 'scripts/run_generalization_pipeline.py':'1370b833284abdf4c2a0b71b0696d3bbf24104cea2ef85c0d7a4d00d2eb5c23c',
 'experiments/gpt52-generalization-xhigh-20261219/RUNTIME_CANARY_flink-query.json':'497cac18011953023270043b594cec619b1c58cfff95484936c94ecc3f52abee',
 'experiments/gpt52-generalization-xhigh-20261219/runtime_canaries/flink-query/nonmodel-full-20261220-a02/REPORT.json':'cc55a9c734708b3992c6f9a4772179b36a2acf8555d0e705288de7aeff018478',
 'experiments/gpt52-generalization-xhigh-20261219/runtime_canaries/flink-query/nonmodel-full-20261220-a02/ARTIFACT_MANIFEST.json':'6d5d47e404c0fa712ddd4cc8a312674f43d17948114a1eadae52655931d5ca78',
 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/FLINK_RUNTIME_CANARY_COMPATIBILITY_CERTIFICATE.json':'b00faed0f34d174b04dc944f5a445ed6a5b80555b9cbef84334bbc740fce7d85',
 'experiments/gpt52-generalization-xhigh-20261219/install_canaries/flink-query/exact171-20261220-a05/REPORT.json':'8eb7f07ef97f3e5a848431966200d77c3640d719d46bfd6c3eaab90b46273a86',
 'experiments/gpt52-generalization-xhigh-20261219/install_canaries/flink-query/exact171-20261220-a05/ARTIFACT_MANIFEST.json':'4c35d046df69bfb59aef47e9d6e4646fe9f3d18bb58fa3db0ce2243a28549510',
 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/FLINK_AMD64_INSTALL_A05_INDEPENDENT_REVIEW.json':'fd982190cc4be91fc11e56a6a0e69377f347b281b91b4e0ea001b6f962f089c6'}
SAME_FUNCTIONS=('backend_route_contract','checked_public_file','validate_backend_route','formal_route_evidence','log_observer','connection_recovery_observer','valid_gpt52_response_model','native_callback_gate','validate_connection_events','recovery_terminal_gate','frozen_install_terminal_gate','now','sha','runpath','taskpath','probe','InputGate','KeptSandbox','EvidencePlanes','refresh')
SCIENCE_KEYS=('model','actual_provider','reasoning_effort','method','parent_iteration_limit','trials_per_group','total_trials','concurrency','automatic_score_based_retries','training_selection_effort','selection_rule','source_commit','training_batch','paper_included','jpg_included','frozen_agent_install','prebody_connection_recovery','network_environment','provider_route','resource_collector_sha256','runtime_check_script_sha256','network_helper_sha256','gateway_timeout_helper_sha256','gateway_connection_policy_helper_sha256','gateway_log_retention_helper_sha256','backend_route_helper_sha256','upstream_transport_timeout_seconds','resource_stop_protocol')

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def safe(path,within=None):
    path=Path(path);within=Path(within or ROOT)
    assert path.is_absolute() and '..' not in path.parts and path.resolve().is_relative_to(within.resolve())
    for node in (path,*path.parents):
        if node==ROOT.parent:break
        assert not node.is_symlink(),'Symlink evidence is forbidden'
    assert not any(p.startswith('.env') or p in {'.local','.aws','.codex'} for p in path.parts)
    return path

def load(path):return json.loads(safe(path).read_bytes())

def verify_manifest(directory,mapping):
    assert isinstance(mapping,dict) and mapping
    actual={p.relative_to(directory).as_posix() for p in directory.rglob('*') if p.is_file()}
    assert not any(p.is_symlink() for p in directory.rglob('*'))
    assert actual==set(mapping)|{'ARTIFACT_MANIFEST.json'}
    for relative,digest in mapping.items():
        rel=PurePosixPath(relative);assert not rel.is_absolute() and '..' not in rel.parts
        assert sha(safe(directory/relative,directory))==digest
    return len(mapping)+1

def scientific_source(old,new):
    def definitions(text):return {n.name:n for n in ast.parse(text).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
    a,b=definitions(old),definitions(new)
    for name in SAME_FUNCTIONS:assert ast.dump(a[name])==ast.dump(b[name]),'Scientific function changed: '+name
    critical={'new_executor','executor.run','ResourceRecorder','EvidencePlanes','InputGate','default_rollout_planes','native_run'}
    def calls(node):return [ast.dump(n) for n in ast.walk(node) if isinstance(n,ast.Call) and ast.unparse(n.func) in critical]
    assert calls(a['worker'])==calls(b['worker']),'Executor/resource/budget/planes call changed'
    # Preserve the executable reasoning/parent-budget assertions, not merely
    # the presence of an unrelated number in metadata.
    def budgets(node):
        return [ast.dump(n) for n in ast.walk(node) if isinstance(n,ast.Assert)
                and ('reasoning_effort' in ast.unparse(n) or 'max_parent_iterations_per_step' in ast.unparse(n))]
    assert budgets(a['worker']) == budgets(b['worker']), 'Native reasoning/parent budget assertion changed'
    return {'same_AST_functions':list(SAME_FUNCTIONS),'critical_worker_calls_same':True}

def validate_plan(old,new):
    for key in SCIENCE_KEYS:assert new[key]==old[key],'Controlled plan changed: '+key
    assert new['tasks']['reserves-at-risk-calc']==old['tasks']['reserves-at-risk-calc']
    prior,actual=old['tasks']['flink-query'],new['tasks']['flink-query']
    assert prior['groups']==actual['groups']==['scale','stages','combined']
    assert prior['frozen_skill_sha256']==actual['frozen_skill_sha256']==FROZEN
    assert len(prior['slots'])==len(actual['slots'])==9
    changed=[]
    for a,b in zip(prior['slots'],actual['slots']):
        assert a['task']==b['task']=='flink-query' and (a['split'],a['trial'])==(b['split'],b['trial'])
        if a==b:continue
        assert (a['split'],a['trial'])==('scale',3) and b.get('attempt')==4
        assert b['label']=='xhigh-flink-query-scale-r03-a04'
        assert b['task_path']==str(BATCH/'runtime_tasks/flink-query/scale/run_03_attempt_04/flink-query')
        assert b['output_path']==str(BATCH/'runs/flink-query/scale/run_03_attempt_04')
        assert b['core_sha256']==a['core_sha256'] and set(b['prepared_sha256'])==set(a['prepared_sha256'])
        assert len(b['core_sha256'])==13 and len(b['prepared_sha256'])==45
        assert all(b['prepared_sha256'][k]==v for k,v in a['prepared_sha256'].items() if k!='environment/docker-compose.yaml')
        changed.append(('scale',3))
    assert changed==[('scale',3)],'Only the specifically prepared replacement is in scope'
    t=new['sse_transport']
    assert t['schema']=='Flink-fixed-Azure-SSE-transport-v1' and t['task']=='flink-query'
    assert t['frontend_stream'] is False and t['upstream_stream'] is True
    assert t['collection_elapsed_seconds']==t['native_idle_seconds']==3600 and t['formal_wall_seconds']==21600 and t['formal_parent_iterations']==60
    assert t['native_retry_policy_changed'] is False
    return actual['slots']

def verify_task_inputs(old,new,slots):
    for a,b in zip(old['tasks']['flink-query']['slots'],slots):
        directory=safe(Path(b['task_path']),BATCH/'runtime_tasks/flink-query')
        verify_manifest_keys={p.relative_to(directory).as_posix() for p in directory.rglob('*') if p.is_file()}
        assert len(b['prepared_sha256'])==45 and len(b['core_sha256'])==13
        assert verify_manifest_keys==set(b['prepared_sha256']) and not any(p.is_symlink() for p in directory.rglob('*'))
        for relative,digest in b['prepared_sha256'].items():assert sha(safe(directory/relative,directory))==digest
        for relative,digest in b['core_sha256'].items():assert sha(safe(directory/relative,directory))==digest
        if a!=b:
            first=(safe(Path(a['task_path']))/'environment/docker-compose.yaml').read_bytes()
            second=(directory/'environment/docker-compose.yaml').read_bytes()
            assert first.count(a['label'].encode())==second.count(b['label'].encode())==1
            assert first.replace(a['label'].encode(),b['label'].encode())==second,'Only compose label may change'
    frozen=BATCH/'frozen/flink-query/skills';files=sorted(p for p in frozen.rglob('*') if p.is_file())
    assert len(files)==26 and not any(p.is_symlink() for p in frozen.rglob('*'))
    # Reuse the same public training-selection file hashes embedded in old canary.
    snapshot=load(CANARY_DIR/'PLAN.json')['input_snapshot']['protected_sha256']
    for p in files:assert snapshot[p.relative_to(ROOT).as_posix()]==sha(safe(p))
    return {'prepared_files_per_slot':45,'core_files_per_slot':13,'frozen_files':26,'compose_only_label_delta':True}


def verify_protected(mapping):
    assert isinstance(mapping,dict) and mapping
    for relative,digest in mapping.items():
        if relative=='scripts/run_generalization_xhigh.py':
            path=OLD_ARCHIVE/'run_generalization_xhigh.py'
            assert digest==OLD_CONTROLLER
        elif relative==(BATCH/'plan.json').relative_to(ROOT).as_posix():
            path=OLD_ARCHIVE/'plan.json'
            assert digest==OLD_PLAN
        else:path=ROOT/relative
        assert sha(safe(path))==digest,'Original native/frozen protected source changed'
    return len(mapping)

def reference_environment():
    for relative,digest in PINS.items():assert sha(safe(ROOT/relative))==digest,'Pinned existing evidence/source changed'
    canonical=load(BATCH/'RUNTIME_CANARY_flink-query.json');report=load(CANARY_DIR/'REPORT.json')
    oldcert=load(BATCH/'startup_checks/FLINK_RUNTIME_CANARY_COMPATIBILITY_CERTIFICATE.json')
    install=load(INSTALL_DIR/'REPORT.json');review=load(BATCH/'startup_checks/FLINK_AMD64_INSTALL_A05_INDEPENDENT_REVIEW.json')
    assert canonical['passed'] is report['passed'] is oldcert['canary_reusable'] is True
    assert canonical['report_sha256']==PINS[(CANARY_DIR/'REPORT.json').relative_to(ROOT).as_posix()]
    assert canonical['image']==report['image']==install['source_native_canary_image']
    assert report['image']['id']==install['actual_image_id']==IMAGE and report['image']['architecture']=='amd64' and report['image']['os']=='linux'
    assert report['controller_sha256']==oldcert['execution_controller_sha256']==OLD_CONTROLLER
    assert oldcert['original_execution_plan_sha256']==OLD_PLAN
    assert oldcert['original_positive_correct_items']==1917 and oldcert['original_positive_total_items']==2648
    assert oldcert['original_negative_reward']==0 and oldcert['original_negative_correct_items'] is None and oldcert['original_negative_total_items'] is None
    assert oldcert['native_command_source_records_verified'] is oldcert['resource_gates_passed'] is oldcert['stop_and_export_gates_passed'] is True
    for key in ('passed','exact171_installed','native_aliases_restored','cleanup_passed','protected_unchanged','uv_version_and_help_checked','native_install_timeout_and_launch_unchanged'):assert install[key] is True
    assert install['model_calls']==0 and type(install['model_calls']) is int and install['formal_execution_approved'] is False
    assert not install['cleanup_errors'] and install['connect_prompt_grade_or_oracle_execution'] is False
    assert review['review_complete'] is review['installation_control_healthy'] is review['actual_x86_exact171_install_proved'] is True and review['blocking_findings']==[]
    assert review['reviewed_REPORT_sha256']==PINS[(INSTALL_DIR/'REPORT.json').relative_to(ROOT).as_posix()]
    cm=load(CANARY_DIR/'ARTIFACT_MANIFEST.json');im=load(INSTALL_DIR/'ARTIFACT_MANIFEST.json')
    assert cm==oldcert['canary_source_files_sha256']
    canary_count=verify_manifest(CANARY_DIR,cm);install_count=verify_manifest(INSTALL_DIR,im)
    protected_canary=verify_protected(load(CANARY_DIR/'PLAN.json')['input_snapshot']['protected_sha256'])
    protected_install=verify_protected(install['protected_sha256_before'])
    frozen=load(INSTALL_DIR/'install-only-rollout/agent/FROZEN_AGENT_INSTALL.json')
    expected=load(ROOT/'experiments/stable-runtime-20261219/frozen-agent-install/R1_CONSTRAINTS_CANDIDATE.json')
    assert frozen['passed'] is True and frozen['actual_packages']==171 and frozen['actual_versions']==expected['expected_versions']
    assert not frozen['missing'] and not frozen['extra'] and not frozen['changed']
    assert frozen['helper_sha256']==PINS['scripts/gpt52_frozen_agent_install.py']
    assert frozen['manifest_sha256']==PINS['experiments/stable-runtime-20261219/frozen-agent-install/R1_CONSTRAINTS_CANDIDATE.json']
    # Reuse only the reviewed pure raw-resource reconciler; never import native.
    src=ROOT/'scripts/certify_flink_native_canary.py'
    fn=next(n for n in ast.parse(src.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='resource_records')
    ns={'json':json,'math':math,'re':re}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),str(src),'exec'),ns)
    for directory,r in ((CANARY_DIR,report),(INSTALL_DIR,install)):
        ns['resource_records'](directory,r,load(directory/'resource_summary.json'),load(directory/'RESOURCE_STOP.json'))
    return {'canary_files':canary_count,'install_files':install_count,'image_id':IMAGE,'actual_agent_packages':171,'raw_resource_reconciliation_reused':True,'protected_canary_sources':protected_canary,'protected_install_sources':protected_install}

def certificate(plan_path,controller_path):
    plan_path=safe(plan_path);controller_path=safe(controller_path)
    assert sha(controller_path)==NEW_CONTROLLER,'Exact reviewed SSE controller required'
    plan=load(plan_path);old_plan_path=safe(OLD_ARCHIVE/'plan.json');old_source=safe(OLD_ARCHIVE/'run_generalization_xhigh.py')
    assert sha(old_plan_path)==OLD_PLAN and sha(old_source)==OLD_CONTROLLER
    assert plan['controller_sha256']==sha(controller_path)
    source=scientific_source(old_source.read_text(),controller_path.read_text())
    slots=validate_plan(load(old_plan_path),plan)
    inputs=verify_task_inputs(load(old_plan_path),plan,slots)
    reference=reference_environment()
    # Proof null or insufficient is a separate transport prerequisite, not a
    # reason to fabricate native environment incompatibility or formal readiness.
    return {'schema':'Flink-SSE-environment-only-compatibility-v1','created_at':datetime.now(timezone.utc).isoformat(),
        'task':'flink-query','canary_reusable':True,'environment_compatible':True,
        'new_model_calls':0,'new_docker_or_native_or_canary_runs':0,'certificate_issuer_sha256':sha(Path(__file__)),
        'execution_controller_sha256':OLD_CONTROLLER,'original_execution_plan_sha256':OLD_PLAN,
        'validation_controller_sha256':sha(controller_path),'validation_controller_file':str(controller_path),
        'current_plan_sha256_at_validation':sha(plan_path),'validation_plan_file':str(plan_path),
        'original_report_sha256':PINS[(BATCH/'RUNTIME_CANARY_flink-query.json').relative_to(ROOT).as_posix()],
        'original_native_REPORT_sha256':PINS[(CANARY_DIR/'REPORT.json').relative_to(ROOT).as_posix()],
        'original_exact171_REPORT_sha256':PINS[(INSTALL_DIR/'REPORT.json').relative_to(ROOT).as_posix()],
        'actual_canary_and_install_same_image_id':IMAGE,'old_controls_actually_executed':True,
        'original_canary_reconstructed_not_archived':True,'original_JAR_or_image_historical_binary_identity_claimed':False,
        'scientific_source_checks':source,'input_checks':inputs,'reference_checks':reference,
        'SSE_transport_proof_validated_by_this_certificate':False,'formal_ready':False,'formal_execution_approved':False,
        'publication_approved':False,'root_adopted':False,
        'scope':'Only reuse of previously executed AMD64/native-scoring and exact171 environment controls; no new execution. Actual SSE proof, source adoption and independent final task preflight remain separate.'}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--verify-environment-reuse',action='store_true');p.add_argument('--plan',type=Path);p.add_argument('--controller',type=Path,default=ROOT/'scripts/run_generalization_xhigh_sse_candidate.py');p.add_argument('--output',type=Path);a=p.parse_args(argv)
    if not a.verify_environment_reuse:
        print(json.dumps({'dry_run':True,'certificate_written':False,'new_model_calls':0,'new_docker_or_native_or_canary_runs':0}));return
    assert a.plan is not None and a.output is not None
    out=safe(a.output,BATCH/'startup_checks');assert out.parent.is_dir() and not out.exists()
    result=certificate(a.plan,a.controller)
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
    print(json.dumps({'environment_compatible':True,'formal_ready':False,'certificate_sha256':sha(out)}))
if __name__=='__main__':main()
