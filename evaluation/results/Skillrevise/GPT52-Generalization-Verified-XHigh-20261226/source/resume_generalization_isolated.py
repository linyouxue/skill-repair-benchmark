"""Resume pinned experiments with one fresh process per held-out split.

No changes to the pinned method code, frozen bundles, or valid results.
Isolation avoids the executor's process-global prebuilt-image loader retaining
the first split's manifest when subsequent splits use the same task ID.
"""
import hashlib
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import generalization_gpt52 as experiment


def check_pinned_code():
    pinned = experiment.read(experiment.RUN / 'code_sha256.json')
    for relative, expected in pinned.items():
        if hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() != expected:
            raise RuntimeError(f'Pinned code changed: {relative}')


def retry_config(config):
    """Bound transient transport retries; deterministic rejects stay immediate."""
    config['router_settings'] = {
        **config.get('router_settings', {}), 'num_retries': 2,
        'retry_policy': {
            'BadRequestErrorRetries': 0, 'AuthenticationErrorRetries': 0,
            'ContentPolicyViolationErrorRetries': 0, 'RateLimitErrorRetries': 0,
            'TimeoutErrorRetries': 2,
        },
    }
    return config


def install_request_recovery():
    os.environ['SKILL_REVISE_REVISION_LLM_HTTP_RETRY_ATTEMPTS'] = '3'
    from benchflow.providers import litellm_runtime
    original = litellm_runtime.litellm_proxy_config
    def config(*args, **kwargs):
        return retry_config(original(*args, **kwargs))
    litellm_runtime.litellm_proxy_config = config
    experiment.write(experiment.RUN / 'request_transport_recovery.json', {
        'num_retries': 2, 'deterministic_error_retries': 0,
        'model_and_sampling_changed': False, 'method_code_changed': False,
        'callback_logging_preserved': True,
        'optimizer_http_attempts': 3,
        'adapter_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    })


def require_complete_diagnosis(report):
    if any(item.source == 'llm_fallback' for item in report.evidence):
        raise RuntimeError('Full training diagnosis incomplete; refusing heuristic fallback revision')
    return report


def install_strict_diagnosis_and_baseline_resume(task):
    from datetime import datetime
    from skillrevise.method.diagnosis import LLMDiagnoser
    from skillrevise.benchmarks.unified_executor_adapter import (
        UnifiedBenchmarkAdapter, _trace_from_benchmark_result)
    from benchmark_executor.result import BenchmarkResult
    from benchflow._utils.task_authoring import task_digest
    home = experiment.RUN / task / experiment.SPLITS[task][0]
    experiment.write(home / 'diagnosis_protocol_recovery.json', {
        'require_all_training_windows': True, 'fallback_is_infrastructure_failure': True,
        'previous_interrupted_fallback_candidates_eligible': False,
        'successful_request_cache_retained': True, 'heldout_feedback_used': False,
        'adapter_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    })
    original_diagnose = LLMDiagnoser.diagnose
    def diagnose(self, *args, **kwargs):
        report = original_diagnose(self, *args, **kwargs)
        failures = [item for item in report.evidence if item.source == 'llm_fallback']
        if failures:
            experiment.write(home / 'diagnosis_fail_closed.json', {
                'reasons': [item.reason for item in failures],
                'heuristic_fallback_used_for_revision': False,
            })
        return require_complete_diagnosis(report)
    LLMDiagnoser.diagnose = diagnose
    original_run = UnifiedBenchmarkAdapter.run_original_skill
    def run(self, spec):
        if spec.task_id != task:
            return original_run(self, spec)
        digest = task_digest(self.bundle_materializer.tasks_root / task)
        matches = []
        for request_file in sorted((home / 'jobs' / self.method_id).glob('*/executor_request.json')):
            request = experiment.read(request_file)
            if (request.get('task_id') != task or request.get('method_id') != self.method_id
                    or request.get('condition') != 'original-skill'
                    or request.get('stage') != 'original-skill'
                    or request.get('task_digest') != digest
                    or request.get('model_selection', {}).get('model') != 'vllm/gpt-5.2'
                    or request.get('model_selection', {}).get('reasoning_effort') is not None):
                continue
            raw = request_file.parent / 'result.json'
            if not raw.is_file():
                continue
            result = BenchmarkResult.from_result_json(raw, request_json=request_file,
                task_id=task, rollout_id=request['rollout_id'], method_id=self.method_id,
                stage='original-skill', protocol_id=request['protocol']['protocol_id'],
                expected_model='vllm/gpt-5.2', expected_reasoning_effort=None)
            if not (result.execution_ok and result.reward is not None
                    and result.protocol_evidence_valid and result.trajectory_complete
                    and result.iteration_accounting_complete and result.skill_exposure.verified):
                continue
            endpoint = os.environ.get('BENCHFLOW_PROVIDER_BASE_URL', '').rstrip('/')
            if endpoint and result.provider_base_url.rstrip('/') != endpoint:
                continue
            matches.append((request, result))
        if len(matches) > 1:
            raise RuntimeError('Multiple valid original training runs; explicit pin required')
        if not matches:
            return original_run(self, spec)
        request, result = matches[0]
        trace = _trace_from_benchmark_result(task=spec, skill=None, result=result,
            run_id=request['rollout_id'], started=datetime.fromisoformat(request['created_at']),
            candidate_bundle=None)
        experiment.write(home / 'initial_training_resume.json', {
            'rollout_id': trace.run_id, 'reward': result.reward,
            'matched': 'task digest, model, endpoint, method, original condition, canonical protocol evidence',
            'new_agent_execution': False,
        })
        print('Reused valid original training rollout:', trace.run_id, flush=True)
        return trace
    UnifiedBenchmarkAdapter.run_original_skill = run


def recover_initial_provider_failure(task):
    home = experiment.RUN / task / experiment.SPLITS[task][0]
    report = home / 'result.json'
    if not report.exists() or (experiment.RUN / task / 'freeze.json').exists():
        return
    row = experiment.read(report)['bundle_results'][0]
    meta = row['initial_trace']['metadata']
    if (row.get('episodes') or row.get('selected_overrides') or meta.get('reward') is not None
            or meta.get('execution_ok') is not False):
        return
    result = meta.get('benchmark_result', {})
    trajectory = Path(result.get('rollout_dir', '')) / 'trajectory/acp_trajectory.jsonl'
    if not trajectory.is_file() or 'upstream_timeout_error' not in trajectory.read_text(errors='replace'):
        return
    marker = home / 'initial_request_recovery_applied.json'
    if marker.exists():
        raise RuntimeError('Initial provider recovery already used; refusing repeated whole-rollout retries')
    archive = home / ('infra-initial-' + str(time.time_ns()))
    archive.mkdir()
    for name in ('result.json', 'summary.json', 'command.json', 'diagnosis_manifest.json'):
        path = home / name
        if path.exists():
            path.rename(archive / name)
    experiment.write(marker, {'archive': str(archive),
        'reason': 'One recovery after adding bounded per-request transport retries',
        'initial_rollout_only': True, 'no_diagnosis_or_revision_completed': True,
        'old_jobs_retained': True, 'score_based_retry': False})
    print('Archived initial provider failure:', archive, flush=True)


def install_download_hardening():
    original = experiment.prepare

    def prepare(task, split):
        recovery = experiment.RUN / task / split / 'download_transport_recovery.json'
        if recovery.exists():
            for name, change in experiment.read(recovery).get('changes', {}).items():
                target = recovery.parent / 'tasks' / task / 'environment' / name
                current = hashlib.sha256(target.read_bytes()).hexdigest()
                if current == change['original_sha256']:
                    continue
                if current != change['hardened_sha256']:
                    raise RuntimeError(f'Export changed outside recorded transport adaptation: {target}')
                official = experiment.DATA / task / 'environment' / name
                raw = official.read_bytes()
                if hashlib.sha256(raw).hexdigest() != change['original_sha256']:
                    raise RuntimeError(f'Cannot verify original Dockerfile for {target}')
                target.write_bytes(raw)
        home = original(task, split)
        if task == 'flink-query':
            return home
        changes = {}
        for dockerfile in (home / 'tasks' / task / 'environment').glob('*Dockerfile'):
            before = dockerfile.read_bytes()
            text = before.decode('utf-8')
            marker = 'RUN apt-get '
            if marker in text:
                bootstrap = (
                    'RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates '
                    "&& sed -i 's|http://|https://|g' /etc/apt/sources.list.d/*.sources\n\n")
                text = text.replace(marker, bootstrap + marker, 1)
            hardened = text.replace('apt-get ', 'apt-get -o Acquire::Retries=5 '
                                   '-o Acquire::http::Timeout=60 -o Acquire::https::Timeout=60 ')
            if hardened != text:
                dockerfile.write_bytes(hardened.encode('utf-8'))
                changes[dockerfile.name] = {
                    'original_sha256': hashlib.sha256(before).hexdigest(),
                    'hardened_sha256': hashlib.sha256(dockerfile.read_bytes()).hexdigest(),
                }
        experiment.write(home / 'download_transport_recovery.json', {
            'changes': changes, 'dependency_versions_changed': False,
            'purpose': 'HTTPS APT sources with CA certificates, download retries and 60s transport timeout',
            'additional_transport_package': 'ca-certificates',
            'adapter_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        })
        return home

    experiment.prepare = prepare


def archive_upstream_failure(task, split):
    report = experiment.RUN / task / split / 'evaluation.json'
    if not report.exists():
        return False
    saved = experiment.read(report)
    result = saved['result']
    if (result.get('execution_ok') is not False or result.get('reward') is not None
            or result.get('termination_reason') != 'conversation_error'
            or result.get('error_category') != 'acp_error'):
        return False
    trajectory = Path(result['rollout_dir']) / 'trajectory/acp_trajectory.jsonl'
    if not trajectory.is_file():
        return False
    text = trajectory.read_text(errors='replace')
    if 'upstream_timeout_error' in text and '502' in text:
        reason = 'Confirmed upstream HTTP 502 timeout; no trustworthy reward'
    elif 'client_request_body_timeout' in text and '408' in text:
        reason = 'Confirmed upstream HTTP 408 request-body timeout; no trustworthy reward'
    else:
        return False
    archive = report.parent / ('infra-upstream-' + str(time.time_ns()))
    archive.mkdir()
    report.rename(archive / report.name)
    experiment.write(archive / 'recovery.json', {
        'reason': reason,
        'rollout_id': saved['rollout_id'], 'score_based_retry': False,
        'frozen_skill_changed': False, 'original_job_retained': True,
    })
    print(f'Archived upstream failure: {archive}', flush=True)
    return True


def main():
    if os.name != 'posix':
        raise RuntimeError('Run inside Ubuntu WSL')
    check_pinned_code()
    install_download_hardening()
    if len(sys.argv) == 3 and sys.argv[1] in ('--repair', '--build'):
        stage, task = sys.argv[1][2:], sys.argv[2]
        if stage == 'repair':
            install_request_recovery()
            recover_initial_provider_failure(task)
            install_strict_diagnosis_and_baseline_resume(task)
        sys.argv = ['generalization_gpt52', stage, '--task', task]
        experiment.main()
        return
    if len(sys.argv) == 4 and sys.argv[1] == '--split':
        task, split = sys.argv[2:]
        if split not in experiment.SPLITS[task][1:]:
            raise ValueError('Not a configured held-out split')
        install_request_recovery()
        experiment.evaluate(task, split)
        return
    parser = argparse.ArgumentParser()
    parser.add_argument('--task', choices=['all', *experiment.SPLITS], default='all')
    args = parser.parse_args()
    selected = experiment.SPLITS if args.task == 'all' else {args.task: experiment.SPLITS[args.task]}
    import fcntl
    experiment.RUN.mkdir(parents=True, exist_ok=True)
    with (experiment.RUN / 'recovery.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        processes = subprocess.check_output(['ps', '-eo', 'args'], text=True)
        if any('python' in line and 'scripts/generalization_gpt52.py ' in line
               for line in processes.splitlines()):
            raise RuntimeError('Existing experiment process; refusing duplicate')
        shell = ROOT / 'scripts/run_generalization_gpt52.sh'
        source = shell.read_text()
        entry = '.venv/bin/python scripts/generalization_gpt52.py "$stage" --task "$task"'
        if source.count(entry) != 1:
            raise RuntimeError('Unexpected environment wrapper')
        experiment.write(experiment.RUN / 'split_isolation_recovery.json', {
            'launcher_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'reason': 'Process-global prebuilt image loader retained previous split',
            'method_code_changed': False, 'score_based_retries': False,
            'valid_results_reused': True,
        })
        for task, splits in selected.items():
            repair_entry = f'.venv/bin/python scripts/resume_generalization_isolated.py --repair {task}'
            repaired = subprocess.run(['bash', '-c', source.replace(entry, repair_entry),
                                       str(shell), 'repair', task], cwd=ROOT)
            if repaired.returncode:
                raise RuntimeError(f'{task} training failed; retained evidence; stopping')
            for split in splits[1:]:
                print(f'[Isolated held-out] {task}/{split}', flush=True)
                worker = ('.venv/bin/python scripts/resume_generalization_isolated.py '
                          f'--split {task} {split}')
                for attempt in range(3):
                    # Only recover evidence-confirmed provider failures, never
                    # a valid low score, verifier failure, or unknown exception.
                    if attempt == 0:
                        archive_upstream_failure(task, split)
                    completed = subprocess.run(
                        ['bash', '-c', source.replace(entry, worker),
                         str(shell), 'test', task], cwd=ROOT)
                    if completed.returncode == 0:
                        break
                    if attempt == 2 or not archive_upstream_failure(task, split):
                        raise RuntimeError(f'{task}/{split} failed; retained evidence; stopping')
                    print(f'Retrying upstream infrastructure failure ({attempt+1}/2)', flush=True)
        print('DONE: requested task stages completed; use the full audit to verify overall completeness.', flush=True)


if __name__ == '__main__':
    main()
