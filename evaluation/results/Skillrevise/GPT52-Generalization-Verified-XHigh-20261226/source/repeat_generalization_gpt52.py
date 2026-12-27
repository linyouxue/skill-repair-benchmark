"""Two additional held-out trials; immutable original inputs and frozen Skills."""
import argparse
import hashlib
import importlib.util
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PINNED = ROOT / 'runs/generalization-gpt52-20261124-r2'
helper_path = PINNED / 'code/scripts/controlled_opus47.py'
pins = json.loads((PINNED / 'code_sha256.json').read_text())
if hashlib.sha256(helper_path.read_bytes()).hexdigest() != pins['scripts/controlled_opus47.py']:
    raise RuntimeError('Invalid original helper snapshot')
spec = importlib.util.spec_from_file_location('scripts.controlled_opus47', helper_path)
helper = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = helper
spec.loader.exec_module(helper)
helper.ROOT = ROOT
from scripts import generalization_gpt52 as original
from scripts import resume_generalization_isolated as isolation

SOURCE = original.RUN
OUTPUT = ROOT / 'runs/generalization-gpt52-repeats-20261212-r2'


def install_gateway_effort(effort):
    """Set the model deployment default without requesting an ACP option."""
    from benchflow.providers import litellm_runtime
    configure = litellm_runtime.litellm_proxy_config

    def with_effort(route, *args, **kwargs):
        config = configure(route, *args, **kwargs)
        if route.requested_model != 'vllm/gpt-5.2':
            return config
        for entry in config['model_list']:
            params = entry['litellm_params']
            params['reasoning_effort'] = effort
            params['allowed_openai_params'] = ['reasoning_effort']
        return config

    litellm_runtime.litellm_proxy_config = with_effort


def check_code():
    for relative, expected in pins.items():
        actual = helper_path if relative == 'scripts/controlled_opus47.py' else ROOT / relative
        if hashlib.sha256(actual.read_bytes()).hexdigest() != expected:
            raise RuntimeError('Pinned code changed: ' + relative)


def worker(task, split, repeat, *, output, reasoning_effort):
    check_code()
    frozen = SOURCE / task / 'frozen_skills'
    expected = original.read(SOURCE / task / 'freeze.json')['bundle_hashes']
    if original.hashes(frozen) != expected:
        raise RuntimeError('Frozen Skill changed')
    source_home = SOURCE / task / split
    expected_tasks = dict(original.read(source_home / 'prepared.json')['task_hashes'])
    transport = source_home / 'download_transport_recovery.json'
    if transport.exists():
        for name, change in original.read(transport)['changes'].items():
            relative = 'environment/' + name
            if expected_tasks[relative] != change['original_sha256']:
                raise RuntimeError('Unknown transport base')
            expected_tasks[relative] = change['hardened_sha256']
    if original.hashes(source_home / 'tasks' / task) != expected_tasks:
        raise RuntimeError('Prepared task changed')
    home = OUTPUT / 'prepared' / task / split
    if not home.exists():
        home.mkdir(parents=True)
        shutil.copytree(source_home / 'tasks', home / 'tasks')
        shutil.copy2(source_home / 'manifest.json', home / 'manifest.json')
    if original.hashes(home / 'tasks' / task) != expected_tasks:
        raise RuntimeError('Repeated task changed')
    destination = output / task / split / repeat
    report = destination / 'evaluation.json'
    if report.exists():
        print(f'RETAIN existing {task}/{split}/{repeat}', flush=True)
        return
    if (destination / 'started.json').exists():
        raise RuntimeError('Interrupted trial retained; inspect before retry')
    original.build_images(home)
    destination.mkdir(parents=True, exist_ok=True)
    original.write(destination / 'started.json', {'task': task, 'split': split, 'repeat': repeat,
        'frozen_bundle_hashes': expected, 'source': str(SOURCE), 'model': 'vllm/gpt-5.2',
        'reasoning_effort': reasoning_effort})
    original.RUN = destination
    isolation.install_request_recovery()
    install_gateway_effort(reasoning_effort)
    from skillrevise.benchmarks.unified_executor_adapter import build_shared_executor
    executor = build_shared_executor(tasks_root=home / 'tasks', jobs_root=destination / 'jobs',
        model='vllm/gpt-5.2', reasoning_effort=None, text_only_retry_limit=1,
        verifier_proxy_mode='off', prebuilt_images_manifest=home / 'images.json')
    identifier = f'{task}-{split}-{reasoning_effort}-{repeat}-{uuid.uuid4().hex[:12]}'
    result = executor.run(task_id=task, method_id='skillrevise-generalization-gpt52',
        stage='frozen-' + split, rollout_id=identifier, condition='method-skill', skill_bundle=frozen)
    from scripts.replay_final_bundles_for_vfr import _result_dict
    payload = _result_dict(result)
    if original.hashes(frozen) != expected:
        raise RuntimeError('Frozen Skill changed during execution')
    original.write(report, {'task_id': task, 'split': split, 'repeat': repeat,
        'rollout_id': identifier, 'frozen_bundle_hashes': expected,
        'reasoning_effort': reasoning_effort, 'reasoning_effort_source': 'litellm_deployment',
        'result': payload})
    print(f'{task}/{split}/{repeat}: execution_ok={payload.get("execution_ok")} reward={payload.get("reward")}', flush=True)


def main():
    parser = argparse.ArgumentParser()
    tasks = ('flink-query', 'reserves-at-risk-calc')
    parser.add_argument('--task', choices=('all', *tasks))
    parser.add_argument('--worker', nargs=3, metavar=('TASK', 'SPLIT', 'REPEAT'))
    args = parser.parse_args()
    output = ROOT / 'runs/generalization-gpt52-xhigh-gateway-20261216'
    if args.worker:
        task, split, repeat = args.worker
        if task not in tasks or split not in original.SPLITS[task][1:] or repeat not in ('repeat_01', 'repeat_02', 'repeat_03'):
            raise ValueError('Unknown trial or task on hold pending dataset update')
        worker(task, split, repeat, output=output, reasoning_effort='xhigh')
        return
    if not args.task:
        parser.error('--task is required for batch execution')
    import fcntl
    output.mkdir(parents=True, exist_ok=True)
    with (output / 'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check_code()
        audit = original.read(SOURCE / 'final_audit.json')
        if not audit['complete'] or audit['valid_heldout_tests'] != 10:
            raise RuntimeError('Original results not complete')
        selected = tasks if args.task == 'all' else (args.task,)
        original.write(output / ('plan-' + args.task + '.json'), {'source': str(SOURCE), 'additional_trials': 9 * len(selected),
            'tasks': list(selected), 'repeats_per_group': 3, 'text_only_retry_limit': 1,
            'reasoning_effort': 'xhigh', 'held_tasks': ['paper-anonymizer'],
            'retrain': False, 'score_based_retries': False,
            'launcher_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
        status = []
        for repeat in ('repeat_01', 'repeat_02', 'repeat_03'):
            for task, splits in [(task, original.SPLITS[task]) for task in selected]:
                for split in splits[1:]:
                    print(f'START {task}/{split}/{repeat}', flush=True)
                    completed = subprocess.run([sys.executable, __file__, '--worker', task, split, repeat], cwd=ROOT)
                    report = output / task / split / repeat / 'evaluation.json'
                    result = original.read(report)['result'] if report.exists() else {}
                    status.append({'task': task, 'split': split, 'repeat': repeat,
                        'exit_code': completed.returncode, 'reward': result.get('reward'),
                        'execution_ok': result.get('execution_ok')})
                    original.write(output / ('progress-' + args.task + '.json'), status)
        print('FINISHED scheduled attempts; check progress.json for infrastructure errors.', flush=True)


if __name__ == '__main__':
    main()
