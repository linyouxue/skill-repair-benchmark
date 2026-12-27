"""New official datasets: train-only repair, freeze, three repeats per group."""
import argparse
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import generalization_gpt52 as base
from scripts import resume_generalization_isolated as recovery
from scripts.repeat_generalization_gpt52 import install_gateway_effort
from scripts import fetch_generalization_datasets as fetcher

COMMIT = '59fe5695ea4009ed2de864a8edab3b2f6e41cd47'
TASKS = ('energy-market-pricing', 'video-silence-remover')
GROUPS = ('group_00', 'group_01', 'group_02', 'group_03')
DATA = ROOT / ('data/generalization-set3-' + COMMIT[:8])
RUN = ROOT / 'runs/generalization-set3-gpt52-xhigh'
base.DATA, base.RUN = DATA, RUN
base.SPLITS = {task: ['train', *GROUPS[1:]] for task in TASKS}


def fetch():
    old = fetcher.allowed
    fetcher.COMMIT, fetcher.TASKS = COMMIT, TASKS
    fetcher.allowed = lambda name: (
        not name.startswith(('result/', 'tools/')) and
        (old(name) or name in {'evaluation/manifest.json', 'evaluation/public_rules.md',
                              'evaluation/Verifier.Dockerfile', 'evaluation/docker-compose.yaml',
                              'evaluation/test.sh', 'source/snapshot.json'}))
    fetcher.fetch(DATA, os.environ.get('GENERALIZATION_DATA_PROXY', ''))


def prepare_case(task, group, case=None):
    label = 'train' if group == 'group_00' and case in (None, 'case_03') else group
    home = RUN / task / (label if case in (None, 'case_03') and label == 'train' else
                         label + ('-' + case if case else ''))
    target = home / 'tasks' / task
    receipt = home / 'prepared.json'
    if receipt.exists():
        if base.hashes(target) != base.read(receipt)['task_hashes']:
            raise RuntimeError('Prepared task changed: ' + str(target))
        return home
    if target.exists():
        raise RuntimeError('Incomplete task export retained: ' + str(target))
    script = DATA / task / 'evaluation/prepare_task.py'
    args = [sys.executable, str(script), '--split', group, '--output', str(target)]
    if case:
        args += ['--case', case]
    subprocess.run(args, check=True)
    base.write(home / 'manifest.json', {'tasks': [{'task_id': task, 'family': 'generalization',
        'instruction': (target / 'task.md').read_text(), 'acceptance_criteria': []}]})
    base.write(receipt, {'task_hashes': base.hashes(target), 'commit': COMMIT,
                        'group': group, 'case': case})
    return home


def setup_gateway():
    os.environ['SKILL_REVISE_REVISION_LLM_EFFORT'] = 'xhigh'
    recovery.install_request_recovery()
    install_gateway_effort('xhigh')


def prepare_training(task, split):
    if split != 'train':
        raise ValueError('Repair may only access training task')
    return prepare_case(task, 'group_00', 'case_03' if task.startswith('video-') else None)


def raw_run(task, group, case, destination, condition, stage, bundle=None):
    home = prepare_case(task, group, case)
    base.build_images(home)
    setup_gateway()
    # Frozen evaluation uses the same strict wire-level gate as PR130. The
    # existing training-candidate comparison is not silently changed mid-run.
    verify_wire = stage.startswith('frozen-') or task.startswith('video-')
    if verify_wire:
        from scripts.run_pr130_train_xhigh import wire_patch
        destination.mkdir(parents=True,exist_ok=True)
        wire_patch(destination)
    from skillrevise.benchmarks.unified_executor_adapter import build_shared_executor
    from scripts.replay_final_bundles_for_vfr import _result_dict
    executor = build_shared_executor(tasks_root=home/'tasks', jobs_root=destination/'jobs',
        model='vllm/gpt-5.2', reasoning_effort=None, text_only_retry_limit=1,
        verifier_proxy_mode='off', prebuilt_images_manifest=home/'images.json')
    rollout = task + '-' + group + '-' + (case or 'single') + '-' + uuid.uuid4().hex[:12]
    result = executor.run(task_id=task, method_id='skillrevise-generalization-set3-xhigh',
        stage=stage, rollout_id=rollout, condition=condition, skill_bundle=bundle)
    payload = _result_dict(result)
    if not (result.execution_ok and result.reward is not None and result.protocol_evidence_valid
            and result.trajectory_complete and result.iteration_accounting_complete
            and result.skill_exposure.verified):
        base.write(destination/'invalid.json', payload)
        raise RuntimeError('Invalid rollout; retained evidence: ' + rollout)
    if verify_wire:
        wire=destination/'upstream_effort.jsonl'
        sent=[json.loads(x) for x in wire.read_text().splitlines()] if wire.exists() else []
        echoes=[]
        for line in (Path(payload['result_json']).parent/'trajectory/llm_trajectory.jsonl').read_text().splitlines():
            value=(json.loads(line).get('response',{}).get('body') or {}).get('reasoning')
            if isinstance(value,dict) and value.get('effort'):echoes.append(value['effort'])
        proof={'wire_count':len(sent),'response_effort_counts':{x:echoes.count(x) for x in set(echoes)}}
        base.write(destination/'xhigh_proof.json',proof)
        if not sent or not all(x['reasoning_effort']=='xhigh' for x in sent) or set(echoes)!={'xhigh'}:
            base.write(destination/'invalid.json',payload)
            raise RuntimeError('Frozen evaluation failed wire/response xhigh proof gate')
    row = {'task':task,'group':group,'case':case,'rollout_id':rollout,
           'reasoning_effort':'xhigh','reasoning_effort_source':'litellm_deployment','result':payload}
    if case:
        accuracy = Path(payload['result_json']).parent/'verifier/accuracy.json'
        metrics = base.read(accuracy)
        row['correct_items'], row['total_items'] = metrics['correct_items'], metrics['total_items']
    base.write(destination/'evaluation.json', row)
    print('VALID', task, group, case, result.reward, flush=True)


def repair(task):
    setup_gateway()
    base.prepare = prepare_training
    # The pinned window combiner joins summary/causal_judgment as strings.
    # Preserve structured replies as JSON text rather than dropping evidence
    # or rerunning a successful cached diagnosis.
    from skillrevise.method.diagnosis import LLMDiagnoser
    load_json = LLMDiagnoser._load_json
    def normalized_json(self, text):
        report = load_json(self, text)
        for key in ('summary','causal_judgment'):
            if key in report and not isinstance(report[key],str):
                report[key] = json.dumps(report[key],ensure_ascii=False,sort_keys=True)
        for key in ('labels','rewrite_targets'):
            if key in report and isinstance(report[key],list):
                report[key] = [item if isinstance(item,str) else json.dumps(item,ensure_ascii=False,sort_keys=True) for item in report[key]]
        if 'evidence' in report and not isinstance(report['evidence'],list):
            raise ValueError('Diagnosis evidence must be a list')
        return report
    LLMDiagnoser._load_json = normalized_json
    from scripts.set3_training_evidence import material
    def training_material(task_id):
        common, windows, receipt = material(DATA/task_id)
        base.write(RUN/task_id/'train'/'bounded_training_evidence.json', receipt)
        print('Bounded training evidence:', task_id, len(windows), 'windows', flush=True)
        return common, windows
    base.training_material = training_material
    if task == 'energy-market-pricing':
        # Resume the completed, protocol-valid original training rollout rather than
        # paying for it again after a transport-configuration-only failure.
        recovery.install_strict_diagnosis_and_baseline_resume(task)
    else:
        # Video baseline reuse requires all three training cases, not just case 03.
        from skillrevise.method.diagnosis import LLMDiagnoser
        diagnose = LLMDiagnoser.diagnose
        LLMDiagnoser.diagnose = lambda self,*a,**kw: recovery.require_complete_diagnosis(diagnose(self,*a,**kw))
    import skillrevise.cli as cli
    original_main = cli.main
    def main_with_xhigh_optimizer():
        # Keep the original repair method and historical snapshot unchanged.
        idx = sys.argv.index('--llm-command') + 1
        driver = ROOT/'scripts/set3_gpt52_xhigh_optimizer.py'
        sys.argv[idx] = shlex.join([sys.executable, str(driver)])
        # The previous 1200s process deadline killed a long gateway request
        # before its own retry handling could finish. Two bounded HTTP attempts
        # (including an optional length retry each) now fit under this deadline.
        sys.argv[sys.argv.index('--llm-timeout')+1] = '7500'
        os.environ['SKILL_REVISE_REVISION_LLM_HTTP_TIMEOUT'] = '1800'
        os.environ['SKILL_REVISE_REVISION_LLM_HTTP_RETRY_ATTEMPTS'] = '2'
        home = prepare_training(task, 'train')
        receipt = base.read(home/'command.json')
        receipt.update(argv=sys.argv[1:], optimizer_reasoning_effort='xhigh',
                       optimizer_reasoning_effort_source='openai_chat_completions',
                       optimizer_max_completion_tokens=int(os.environ['SKILL_REVISE_REVISION_LLM_MAX_TOKENS']),
                       optimizer_length_retry_max_completion_tokens=65536,
                       optimizer_http_timeout_seconds=1800,
                       optimizer_http_retry_attempts=2,
                       optimizer_process_timeout_seconds=7500,
                       optimizer_adapter_sha256=hashlib.sha256(driver.read_bytes()).hexdigest())
        base.write(home/'command.json', receipt)
        return original_main()
    cli.main = main_with_xhigh_optimizer
    original_factory = cli.build_shared_executor
    def factory(**kwargs):
        kwargs['text_only_retry_limit'] = 1
        return original_factory(**kwargs)
    cli.build_shared_executor = factory
    if task.startswith('video-'):
        from skillrevise.benchmarks.unified_executor_adapter import UnifiedBenchmarkAdapter
        from scripts.run_pr130_train_xhigh import wire_patch
        wire_dir=RUN/task/'training_wire'
        wire_dir.mkdir(parents=True,exist_ok=True)
        wire_patch(wire_dir)
        execute = UnifiedBenchmarkAdapter._run_condition
        def aggregate(self, spec, *, skill, condition, stage):
            wire_path=wire_dir/'upstream_effort.jsonl'
            before=len(wire_path.read_text().splitlines()) if wire_path.exists() else 0
            trace = execute(self, spec, skill=skill, condition=condition, stage=stage)
            if not trace.metadata.get('execution_ok'):
                return trace
            primary = trace.metadata['benchmark_result']
            sent=[json.loads(x) for x in wire_path.read_text().splitlines()[before:]] if wire_path.exists() else []
            echoes=[]
            for line in (Path(primary['result_json']).parent/'trajectory/llm_trajectory.jsonl').read_text().splitlines():
                value=(json.loads(line).get('response',{}).get('body') or {}).get('reasoning')
                if isinstance(value,dict) and value.get('effort'):echoes.append(value['effort'])
            proof=RUN/task/'training_group_evidence'/trace.run_id/'case_03'
            proof.mkdir(parents=True,exist_ok=True)
            base.write(proof/'upstream_effort.json',sent)
            base.write(proof/'xhigh_proof.json',{'wire_count':len(sent),'response_effort_counts':{x:echoes.count(x) for x in set(echoes)}})
            if not sent or not all(x['reasoning_effort']=='xhigh' for x in sent) or set(echoes)!={'xhigh'}:
                raise RuntimeError('Video primary training rollout did not verify xhigh')
            metrics = base.read(Path(primary['result_json']).parent/'verifier/accuracy.json')
            rows = [dict(case='case_03',correct_items=metrics['correct_items'],total_items=metrics['total_items'],result=primary)]
            bundle = trace.metadata.get('candidate_bundle',{}).get('root')
            for case in ('case_01','case_02'):
                dest = RUN/task/'training_group_evidence'/trace.run_id/case
                args = [sys.executable,__file__,'case',task,'group_00',case,str(dest),condition,stage,bundle or '-']
                subprocess.run(args,check=True,cwd=ROOT)
                rows.append(base.read(dest/'evaluation.json'))
            h = sum(row['correct_items'] for row in rows)
            n = sum(row['total_items'] for row in rows)
            if n <= 0:
                raise RuntimeError('Invalid training denominator')
            score = h/n
            trace.metadata.update(reward=score, training_group_cases=rows,
                                  aggregate_correct_items=h,aggregate_total_items=n)
            trace.success = score == 1
            trace.status = 'success' if trace.success else 'failure'
            trace.outcome_summary += f' Training group aggregated accuracy: {h}/{n}.'
            base.write(RUN/task/'training_group_evidence'/trace.run_id/'aggregate.json',
                       {'cases':rows,'reward':score,'correct_items':h,'total_items':n})
            return trace
        UnifiedBenchmarkAdapter._run_condition = aggregate
    base.repair(task)


def main():
    if len(sys.argv)>1:
        action = sys.argv[1]
        if action=='fetch':
            fetch(); return
        if action=='repair':
            repair(sys.argv[2]); return
        if action=='case':
            _,_,task,group,case,dest,condition,stage,bundle = sys.argv
            raw_run(task,group,None if case=='-' else case,Path(dest),condition,stage,None if bundle=='-' else Path(bundle)); return
    import fcntl
    RUN.mkdir(parents=True,exist_ok=True)
    with (RUN/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if not (DATA/'DOWNLOAD_MANIFEST.json').exists():
            fetch()
        manifest = base.read(DATA/'DOWNLOAD_MANIFEST.json')
        if manifest['commit'] != COMMIT:
            raise RuntimeError('Dataset revision mismatch')
        for item in manifest['files']:
            if hashlib.sha256((DATA/item['path']).read_bytes()).hexdigest()!=item['sha256']:
                raise RuntimeError('Data hash mismatch: '+item['path'])
        base.write(RUN/'plan.json',{'commit':COMMIT,'tasks':TASKS,'repeats':3,'effort':'xhigh',
                   'heldout_trials':36,'training_frozen_trials':12,'selection_on_training_only':True})
        status=[]
        for task in TASKS:
            print('REPAIR TRAIN ONLY',task,flush=True)
            subprocess.run([sys.executable,__file__,'repair',task],check=True,cwd=ROOT)
            frozen=RUN/task/'frozen_skills'
            expected=base.read(RUN/task/'freeze.json')['bundle_hashes']
            for group in GROUPS:
                for rep in range(1,4):
                    rows=[]
                    for case in (('case_01','case_02','case_03') if task.startswith('video-') else (None,)):
                        if base.hashes(frozen)!=expected: raise RuntimeError('Frozen skill drift')
                        dest=RUN/task/'repeats'/group/f'repeat_{rep:02d}'/(case or 'single')
                        report=dest/'evaluation.json'
                        if not report.exists():
                            subprocess.run([sys.executable,__file__,'case',task,group,case or '-',str(dest),
                                            'method-skill','frozen-'+group,str(frozen)],check=True,cwd=ROOT)
                        rows.append(base.read(report))
                    reward=(sum(item['correct_items'] for item in rows)/sum(item['total_items'] for item in rows)
                            if task.startswith('video-') else rows[0]['result']['reward'])
                    status.append(dict(task=task,group=group,repeat=rep,reward=reward,rollouts=[r['rollout_id'] for r in rows]))
                    base.write(RUN/'progress.json',status)
        print('DONE: all groups / repeats valid',flush=True)


if __name__=='__main__': main()
