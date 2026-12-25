"""Pure-stdlib environment reuse for A07 AIHUBMIX. Default dry run reads no evidence.

Historical 145/75 and fresh77 executed under their original identities. This
issuer validates a new controller/plan; it neither reruns nor relabels controls.
"""
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import types

ROOT = Path(__file__).resolve().parents[6]
BATCH = ROOT / 'experiments/gpt52-generalization-xhigh-20261219'
FAULT = BATCH / 'startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation'
PREP = FAULT / 'a07-aihubmix-epoch-preparation'
CONTROLLER = FAULT / 'formal-controller-candidate/run_generalization_xhigh_aihubmix_candidate.py'
NEW_CONTROLLER = '882c94d7d4f2c83dd7bd5b11d95833511b58061a10070588b19e8b8b644bf91c'
OLD_VALIDATION = '2e7439fbdcbf18a7c9589550f561b77e16c8666afe045b645ba35b5c4661a217'
LEGACY = BATCH / 'startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-recovery-preparation/certify_flink_fresh_cache_environment_reuse_attempt06_candidate.py'
LEGACY_SHA = 'bc2dbd99cd03a3b1ac169062cc1682b100d7b888cf3ba9415c21b18f8a981402'
BASE = ROOT / 'scripts/certify_flink_sse_environment_reuse_attempt04.py'
BASE_SHA = '19cde37582b27988b97f99248341e872b13ff61b409cee5dbaa96e978cf68db3'
OLD_PLAN_SHA = 'def4d416eea75598d8a27710a0248235401538ab4de996d54b91941ed5cc360f'
TEMPLATE_SHA = 'bbb3cf460c700d350b4c8272c098c73b0957ec03defbc685082260fff223298b'
CACHE_BASELINE = BATCH / 'startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-recovery-preparation/ROOT_ACTUAL_A06_AND_SIX_CACHE_PREPARATION.json'
CACHE_BASELINE_SHA = 'ed833bdb00704229abeadfe5acf496f0dceffc781b3c65004638eaf8ff3091b9'
SAME_DEFINITIONS = ('checked_public_file','validate_sse_transport_plan','sse_terminal_evidence','formal_sse_route_evidence','log_observer','valid_gpt52_response_model','native_callback_gate','validate_connection_events','recovery_terminal_gate','frozen_install_terminal_gate','now','sha','runpath','taskpath','prepare','probe','InputGate','KeptSandbox','EvidencePlanes','worker','refresh','supervise')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_historical():
    """Execute only pinned stdlib issuer definitions, without import-loader pyc writes."""
    assert sha(BASE) == BASE_SHA and sha(LEGACY) == LEGACY_SHA
    base = types.ModuleType('original_environment_reference')
    base.__file__ = str(BASE)
    exec(compile(BASE.read_bytes(), str(BASE), 'exec'), base.__dict__)
    assert base.NEW_CONTROLLER == OLD_VALIDATION
    legacy = types.ModuleType('original_fresh_control_reference')
    legacy.__file__ = str(LEGACY)
    legacy.base = base
    tree = ast.parse(LEGACY.read_text())
    body = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in {'spec','base'} for t in node.targets):
            continue
        if isinstance(node, ast.Assert):
            continue  # the identical base/legacy pins were checked above
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == 'exec_module':
            continue
        if isinstance(node, ast.If):
            continue  # no CLI execution
        body.append(node)
    exec(compile(ast.Module(body=body, type_ignores=[]), str(LEGACY), 'exec'), legacy.__dict__)
    assert legacy.base is base and base.NEW_CONTROLLER == OLD_VALIDATION
    return legacy


def fixed(path, digest, base):
    path = base.safe(path)
    assert sha(path) == digest, 'Pinned public evidence changed'
    return json.loads(path.read_bytes())


def plan_template(base):
    return fixed(PREP / 'PROPOSED_PLAN.json', TEMPLATE_SHA, base)


def normalize_root_flags(plan):
    result = json.loads(json.dumps(plan))
    for key in ('proposal_only','root_adopted','formal_execution_approved'):
        assert type(result[key]) is bool
        result[key] = False
    return result


def validate_plan(plan, old, template):
    assert normalize_root_flags(plan) == normalize_root_flags(template), 'Only separately adopted root flags may differ from the reviewed proposal'
    assert plan['controller_sha256'] == NEW_CONTROLLER
    assert plan['tasks']['reserves-at-risk-calc'] == old['tasks']['reserves-at-risk-calc']
    a,b = old['tasks']['flink-query'],plan['tasks']['flink-query']
    assert {k:v for k,v in a.items() if k != 'slots'} == {k:v for k,v in b.items() if k != 'slots'}
    assert len(a['slots']) == len(b['slots']) == 9
    for i,(before,after) in enumerate(zip(a['slots'],b['slots'])):
        if i != 2:
            assert before == after, 'Other seventeen logical slots must remain exact'
    selected = b['slots'][2]
    assert (selected['task'],selected['split'],selected['trial'],selected['attempt']) == ('flink-query','scale',3,7)
    assert selected['core_sha256'] == a['slots'][2]['core_sha256'] and len(selected['core_sha256']) == 13
    return b['slots']


def scientific_source(legacy, controller_path):
    assert sha(controller_path) == NEW_CONTROLLER
    old = ROOT / 'scripts/run_generalization_xhigh_sse_candidate.py'
    assert sha(old) == OLD_VALIDATION
    earlier = legacy.base.scientific_source((legacy.base.OLD_ARCHIVE/'run_generalization_xhigh.py').read_text(), old.read_text())
    defs = lambda p: {n.name:n for n in ast.parse(p.read_text()).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
    a,b=defs(old),defs(controller_path)
    for name in SAME_DEFINITIONS:
        assert ast.dump(a[name],include_attributes=False) == ast.dump(b[name],include_attributes=False), 'Scientific/native definition changed: '+name
    return {'old185_to_original2e_checks':earlier,'original2e_to_new882_complete_AST_equal':list(SAME_DEFINITIONS),'same_complete_definition_count':22,'old_controller_sha256':OLD_VALIDATION,'new_validation_controller_sha256':NEW_CONTROLLER}


def verify_task_inputs(legacy, old, plan, slots):
    base=legacy.base
    cache_rows={(x['split'],x['trial']):x for x in plan['fresh_uv_cache_epoch']['per_slot']}
    old_cache_rows={(x['split'],x['trial']):x for x in old['fresh_uv_cache_epoch']['per_slot']}
    baseline=fixed(CACHE_BASELINE,CACHE_BASELINE_SHA,base)
    preserved={(x['split'],x['trial']):x for x in baseline['facts'] if x['split'] != 'scale'}
    assert len(cache_rows)==7 and len(preserved)==6
    facts=[]
    for i,(before,after) in enumerate(zip(old['tasks']['flink-query']['slots'],slots)):
        task=base.safe(Path(after['task_path']),BATCH/'runtime_tasks/flink-query')
        nodes=list(task.rglob('*'))
        assert not any(p.is_symlink() for p in nodes)
        actual={p.relative_to(task).as_posix() for p in nodes if p.is_file()}
        assert actual==set(after['prepared_sha256']) and len(actual)==45
        assert after['core_sha256']==before['core_sha256'] and len(after['core_sha256'])==13
        for rel,digest in after['prepared_sha256'].items():
            assert sha(base.safe(task/rel,task))==digest
        for rel,digest in after['core_sha256'].items():
            assert sha(base.safe(task/rel,task))==digest
        if i == 2:
            first=(base.safe(Path(before['task_path']))/'environment/docker-compose.yaml').read_bytes()
            second=(task/'environment/docker-compose.yaml').read_bytes()
            key=('scale',3)
            source_bind=(old_cache_rows[key]['host_cache']+':/root/.cache/uv').encode()
            target_bind=(cache_rows[key]['host_cache']+':/root/.cache/uv').encode()
            assert first.count(source_bind)==second.count(target_bind)==1
            assert first.count(before['label'].encode())==second.count(after['label'].encode())==1
            assert first.replace(source_bind,target_bind).replace(before['label'].encode(),after['label'].encode())==second
            for rel in actual-{'environment/docker-compose.yaml'}:
                assert before['prepared_sha256'][rel]==after['prepared_sha256'][rel]
    cache_paths=[]
    for key,row in cache_rows.items():
        cache=base.safe(Path(row['host_cache']),BATCH/'runtime_uv_caches/flink-query/formal-epoch01')
        assert row['container_cache']=='/root/.cache/uv'
        state='absent';inode=None
        if os.path.lexists(cache):
            stat=cache.stat()
            assert cache.is_dir() and not cache.is_symlink() and stat.st_uid==os.getuid() and stat.st_mode & 0o777==0o755
            assert not any(cache.iterdir()),'Future cache is not initially empty'
            state='owned-empty0755';inode=(stat.st_dev,stat.st_ino)
        if key in preserved:
            expected=preserved[key]
            assert str(cache)==expected['host_cache'] and state=='owned-empty0755'
            assert inode==(expected['device'],expected['inode']) and stat.st_uid==expected['uid'],'Unused cache identity changed'
        else:
            assert key==('scale',3) and str(cache)==str(BATCH/'runtime_uv_caches/flink-query/formal-epoch01/scale/run_03_attempt_07')
        cache_paths.append(cache)
        facts.append({'split':key[0],'trial':key[1],'host_cache':str(cache),'state':state,'device_inode':inode})
    assert len(set(cache_paths))==7
    present=[tuple(x['device_inode']) for x in facts if x['device_inode'] is not None]
    assert len(present)==len(set(present))
    snapshot=base.load(base.CANARY_DIR/'PLAN.json')['input_snapshot']['protected_sha256']
    frozen=BATCH/'frozen/flink-query/skills';files=[p for p in frozen.rglob('*') if p.is_file()]
    assert len(files)==26 and not any(p.is_symlink() for p in frozen.rglob('*'))
    for path in files:
        assert sha(base.safe(path,frozen))==snapshot[path.relative_to(ROOT).as_posix()]
    assert not os.path.lexists(slots[2]['output_path']), 'Replacement output already exists'
    return {'prepared_files_per_slot':45,'core_files_per_slot':13,'frozen_files':26,'only_A06_to_A07_compose_cache_bind_and_label_changed':True,'other17slots_exact':True,'six_unused_cache_original_inodes_preserved':True,'cache_facts':facts,'cache_created_or_copied_by_issuer':False}


def certificate(plan_path,controller_path=CONTROLLER):
    legacy=load_historical();base=legacy.base
    plan_path=base.safe(plan_path);controller_path=base.safe(controller_path)
    template=plan_template(base);old=fixed(PREP/'history/plan.json',OLD_PLAN_SHA,base)
    plan=base.load(plan_path);slots=validate_plan(plan,old,template)
    science=scientific_source(legacy,controller_path)
    for key,row in fixed(PREP/'SOURCE_IDENTITY_MAP.json','367a0975c8fa09d5a9699c02d807bbe546b16e823a1d0bb96fe5592620b64e22',base)['source10'].items():
        assert plan[key]==row['sha256']==sha(base.safe(Path(row['file'])))
    inputs=verify_task_inputs(legacy,old,plan,slots)
    reference=base.reference_environment()
    fresh=legacy.fresh_control_environment()
    assert fresh['validation_controller_sha256']==OLD_VALIDATION and base.NEW_CONTROLLER==OLD_VALIDATION
    return {'schema':'Flink-AIHUBMIX-fresh-cache-environment-only-compatibility-v1','created_at':datetime.now(timezone.utc).isoformat(),'task':'flink-query','canary_reusable':True,'environment_compatible':True,
        'new_model_calls':0,'new_docker_or_native_or_canary_runs':0,'certificate_issuer_sha256':sha(Path(__file__)),
        'execution_controller_sha256':base.OLD_CONTROLLER,'original_execution_plan_sha256':base.OLD_PLAN,
        'validation_controller_sha256':NEW_CONTROLLER,'current_plan_sha256_at_validation':sha(plan_path),'validation_plan_file':str(plan_path),
        'original_report_sha256':base.PINS[(BATCH/'RUNTIME_CANARY_flink-query.json').relative_to(ROOT).as_posix()],
        'original_native_REPORT_sha256':base.PINS[(base.CANARY_DIR/'REPORT.json').relative_to(ROOT).as_posix()],
        'original_exact171_REPORT_sha256':base.PINS[(base.INSTALL_DIR/'REPORT.json').relative_to(ROOT).as_posix()],
        'actual_canary_and_install_same_image_id':base.IMAGE,'old_controls_actually_executed':True,'scientific_source_checks':science,'input_checks':inputs,'reference_checks':reference,'fresh_cache_control':fresh,
        'original_canary_reconstructed_not_archived':True,'original_JAR_or_image_historical_binary_identity_claimed':False,
        'SSE_transport_proof_validated_by_this_certificate':False,'formal_ready':False,'formal_execution_approved':False,'publication_approved':False,'root_adopted':False,
        'scope':'Environment reuse only. Historical controls retain actual identities. AIHUBMIX short/long provider evidence is a separate gate; no 900-second stability claim. Every future native171 install remains mandatory.'}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-environment-reuse',action='store_true')
    parser.add_argument('--plan',type=Path)
    parser.add_argument('--controller',type=Path,default=CONTROLLER)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args(argv)
    if not args.verify_environment_reuse:
        print(json.dumps({'dry_run':True,'certificate_written':False,'new_model_calls':0,'new_docker_or_native_or_canary_runs':0}))
        return
    assert args.plan is not None and args.output is not None
    legacy=load_historical();out=legacy.base.safe(args.output,FAULT/'formal-controller-candidate')
    assert out.parent.is_dir() and not os.path.lexists(out)
    result=certificate(args.plan,args.controller)
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
    print(json.dumps({'environment_compatible':True,'formal_ready':False,'certificate_sha256':sha(out)}))


if __name__=='__main__':
    main()
