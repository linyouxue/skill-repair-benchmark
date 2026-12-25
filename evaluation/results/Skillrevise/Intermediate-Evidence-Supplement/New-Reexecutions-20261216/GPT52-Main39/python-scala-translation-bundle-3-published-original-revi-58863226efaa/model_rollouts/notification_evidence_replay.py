"""Frozen-bundle supplementary runs. Never alters old selection or scores."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import sys
import inspect
from uuid import uuid4

ROOT=Path('/home/eraser/skillrevise-handoff-experiments')
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(Path(__file__).resolve().parent))
OUT=ROOT/'runs/notification-completion-20261214'

def read(p): return json.loads(Path(p).read_text())
def save(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=str)+'\n')
def hashes(root): return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}

def prepare_m03():
    home=OUT/'m03'
    if (home/'plan.json').exists(): return
    if home.exists(): raise RuntimeError('Partial preparation retained')
    original=ROOT/'runs/controlled-opus47-native-r2/single-flink-query-all'
    recovered=ROOT/'runs/controlled-gpt52-infra-recovery2-20261130/single-flink-query-all'
    if hashes(original/'input/skills') != hashes(recovered/'input/skills'):
        raise RuntimeError('M03 base bundles differ')
    a,b=hashes(original/'tasks/flink-query'),hashes(recovered/'tasks/flink-query')
    differences=[p for p in set(a)|set(b) if a.get(p)!=b.get(p)]
    if differences!=['verifier/test.sh']: raise RuntimeError('Unexpected task differences: '+str(differences))
    if a['verifier/test_outputs.py']!=b['verifier/test_outputs.py']: raise RuntimeError('Assertions changed')
    shutil.copytree(recovered/'tasks',home/'tasks')
    shutil.copy2(recovered/'images.json',home/'images.json')
    for variant in ['base','completion_only']:
        shutil.copytree(original/'input/skills',home/variant/'skills')
    relative='senior-data-engineer/SKILL.md'
    official=Path('/home/eraser/skill-repair-controlled-datasets-20261020/organizer/conditions/flink-query/leave_RI-002')/relative
    if hashlib.sha256(official.read_bytes()).hexdigest()!='f382d57d4aba4dece93270fc0f18c79bcb40b3956a949ef15344fb571c13a106':
        raise RuntimeError('Official completion-only source changed')
    shutil.copy2(official,home/'completion_only/skills'/relative)
    before,after=hashes(home/'base/skills'),hashes(home/'completion_only/skills')
    assert [p for p in before if before[p]!=after[p]]==[relative]
    (home/'completion_only.diff.patch').write_text(''.join(difflib.unified_diff(
        (home/'base/skills'/relative).read_text().splitlines(True),official.read_text().splitlines(True),
        fromfile='all_faults/'+relative,tofile='completion_only/'+relative)))
    save(home/'plan.json',dict(model='tatu-anthropic/claude-opus-4-7',parent_iteration_cap=60,
        base_source=str(original),completion_only_source=str(official),
        variants=dict(base=before,completion_only=after),repeats_per_variant=2,
        task_assertions_sha256=a['verifier/test_outputs.py'],task_files_changed=differences,
        environment_adaptation='Reuse byte-checked original data/tasks with previously recorded offline dependency bootstrap only',
        selection='Four prespecified trials, not best-of selection; old outcomes unchanged'))

def run(args):
    from notification_artifact_capture import install as capture
    from skillrevise.benchmarks.unified_executor_adapter import build_shared_executor
    from meeting_prebuilt_compose_guard import install as image_guard
    from run_meeting_control_infra_retry import install_transport_retry
    if shutil.disk_usage('/mnt/d').free<15*1024**3: raise RuntimeError('D free below 15GiB start reserve')
    if args.mode=='m03':
        prepare_m03();home=OUT/'m03'
        source_bundle=home/args.variant/'skills';task='flink-query';model='tatu-anthropic/claude-opus-4-7';effort=None
        tasks=home/'tasks';manifest=home/'images.json'
        target=home/'runs'/(args.variant+'-'+args.repeat)
        origin=dict(kind='M03_prespecified_control',variant=args.variant,repeat=args.repeat)
        guard=1
    else:
        source=Path(args.source_run).resolve(strict=True)
        req=read(source/'executor_request.json')
        home=next((p for p in source.parents if (p/'tasks').is_dir() and (p/'images.json').is_file()),None)
        routes_file=OUT/'replay_routes.json'
        routes=read(routes_file) if routes_file.exists() else []
        route=next((r.get('route') for r in routes if r.get('source')==str(source) and r.get('route')),None)
        if route:
            tasks=Path(route['tasks_root']);manifest=Path(route['image_manifest'])
        elif home:
            tasks=home/'tasks';manifest=home/'images.json'
        else: raise RuntimeError('Task/image source must be pinned explicitly; cannot infer '+str(source))
        task=req['task_id']
        source_bundle=source/'inputs/skills';model=req['model_selection']['model'];effort=req['model_selection'].get('reasoning_effort')
        target=(Path(args.output_root) if args.output_root else OUT/'supplementary')/source.name
        guard=req.get('completion_guard',{}).get('text_only_retry_limit_per_step',1)
        origin=dict(kind='supplementary_frozen_bundle_reexecution',source_run=str(source),source_rollout_id=req['rollout_id'],
            source_request_sha256=hashlib.sha256((source/'executor_request.json').read_bytes()).hexdigest(),old_score_not_replaced=True)
    if target.exists(): raise RuntimeError('Run directory exists; retain it and do not resample')
    if not list(source_bundle.rglob('SKILL.md')): raise RuntimeError('Saved actual Skill bundle missing')
    target.mkdir(parents=True)
    # Materialize only this task's immutable manifest; an image alias may differ
    # while its inspected content ID remains identical. Old manifests stay intact.
    entries=read(manifest)['tasks']
    selected=dict(entries[task])
    if args.mode=='replay' and selected.get('task_digest')!=req.get('task_digest'):
        raise RuntimeError('Historical task digest differs; explicit adaptation review required')
    if args.mode=='replay' and route:
        selected['image']=route['available_tag']
        if selected['image_id']!=route['image_id']: raise RuntimeError('Image route identity changed')
    save(target/'image_manifest.json',dict(schema_version=1,tasks={task:selected}))
    manifest=target/'image_manifest.json'
    shutil.copytree(source_bundle,target/'skills')
    frozen=hashes(target/'skills')
    save(target/'started.json',dict(**origin,model=model,reasoning_effort=effort,bundle_hashes=frozen,tasks_root=str(tasks),image_manifest=str(manifest)))
    for p in [Path(__file__),Path(__file__).parent/'notification_artifact_capture.py',Path(__file__).parent/'meeting_prebuilt_compose_guard.py']:
        shutil.copy2(p,target/p.name)
    adaptation=target/'runtime_adapter_source';adaptation.mkdir()
    inventory=[]
    import skillrevise.benchmarks.unified_executor_adapter as current_adapter
    import benchmark_executor.executor as current_executor
    import benchflow.rollout as current_rollout
    for mod in [current_adapter,current_executor,current_rollout]:
        p=Path(inspect.getfile(mod));dest=adaptation/(mod.__name__.replace('.','_')+'.py')
        shutil.copy2(p,dest);inventory.append(dict(module=mod.__name__,path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),snapshot=str(dest.relative_to(target))))
    save(target/'runtime_adapter_source_inventory.json',inventory)
    capture();install_transport_retry();image_guard(manifest)
    executor=build_shared_executor(tasks_root=tasks,jobs_root=target/'jobs',model=model,reasoning_effort=effort,
        text_only_retry_limit=guard,verifier_proxy_mode='off',prebuilt_images_manifest=manifest)
    identifier=task+'-notification-'+uuid4().hex[:12]
    result=executor.run(task_id=task,method_id='skillrevise-notification-evidence-20261214',stage=args.mode,
        rollout_id=identifier,condition='method-skill',skill_bundle=target/'skills')
    payload=result.to_dict()
    if hashes(target/'skills')!=frozen: raise RuntimeError('Frozen Skill changed during execution')
    save(target/'result.json',dict(origin=origin,rollout_id=identifier,result=payload,bundle_hashes=frozen))
    print(json.dumps(dict(rollout_id=identifier,execution_ok=payload.get('execution_ok'),reward=payload.get('reward'),source=str(target))),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare-m03','m03','replay'])
    p.add_argument('--variant',choices=['base','completion_only']);p.add_argument('--repeat',choices=['r1','r2'])
    p.add_argument('--source-run')
    p.add_argument('--output-root')
    args=p.parse_args()
    if args.mode=='prepare-m03': return prepare_m03()
    if args.mode=='m03' and (not args.variant or not args.repeat): raise ValueError('Prespecified variant/repeat required')
    if args.mode=='replay' and not args.source_run: raise ValueError('Exact source run required')
    run(args)

if __name__=='__main__': main()
