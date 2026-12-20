"""Explicit install-only Docker canary. Default is read-only dry inspection.

No rollout.install_agent/connect/prompt/run/verify call is made. The oracle,
model=None configuration only creates the native environment. OpenHands is
installed by the separately constrained native install function, then stopped.
"""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import uuid

ROOT = Path(__file__).resolve().parents[3]
BASE = Path(__file__).resolve().parent
BATCH = ROOT / 'experiments/gpt52-generalization-xhigh-20261219'
R1 = BATCH / 'runs/reserves-at-risk-calc/group_01/run_01'
MANIFEST = BASE / 'R1_CONSTRAINTS_CANDIDATE.json'
sys.path.insert(0, str(ROOT))
from scripts.gpt52_frozen_agent_install import FrozenAgentInstall, EVIDENCE_NAME


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write('\n')


def verify(directory, hashes):
    for rel, digest in hashes.items():
        path = Path(directory) / rel
        assert path.is_file() and not path.is_symlink() and sha(path) == digest, rel


def inspect():
    freeze = FrozenAgentInstall(MANIFEST)
    audit = load(R1 / 'INDEPENDENT_AUDIT.json')
    assert sha(R1 / 'INDEPENDENT_AUDIT.json') == '260fa22958c77bfc9730b38601edd290494ef2231abd0914dc9e12705f781fd3'
    verify(R1, audit['source_files_sha256'])
    slot = load(R1 / 'slot.json')
    task = Path(slot['task_path'])
    verify(task, slot['prepared_sha256'])
    verify(task, slot['core_sha256'])
    assert len(slot['prepared_sha256']) == 18 and len(slot['core_sha256']) == 6
    return freeze, slot, audit


def protected_hashes(slot, audit):
    paths = [Path(__file__), MANIFEST, R1/'INDEPENDENT_AUDIT.json']
    paths += [R1 / rel for rel in audit['source_files_sha256']]
    paths += [Path(slot['task_path']) / rel for rel in slot['prepared_sha256']]
    paths += [p for p in (BATCH/'frozen/reserves-at-risk-calc').rglob('*') if p.is_file()]
    paths += [ROOT/'scripts'/name for name in (
        'gpt52_frozen_agent_install.py', 'run_generalization_xhigh.py',
        'check_generalization_xhigh_runtime.py', 'generalization_resources.py',
        'tatu_network.py', 'gpt52_gateway_timeout.py', 'gpt52_gateway_connection_policy.py',
        'gateway_log_retention_candidate.py',
    )]
    paths += [BATCH/name for name in (
        'plan.json', 'status.json', 'AUDIT.json', 'PROVIDER_PREFLIGHT.json',
        'RUNTIME_CANARY_reserves-at-risk-calc.json', 'AGENT_PREFLIGHT_reserves-at-risk-calc.json',
    )]
    return {str(p.relative_to(ROOT)): sha(p) for p in paths}


class CaptureExec:
    """Tee complete installer/probe stdout+stderr without changing results."""
    def __init__(self, inner, directory):
        self.inner, self.directory, self.calls = inner, directory, []
        directory.mkdir(mode=0o700)

    def __getattr__(self, name):
        return getattr(self.inner, name)

    async def exec(self, command, *args, **kwargs):
        number = len(self.calls) + 1
        record = {'number': number, 'command_sha256': hashlib.sha256(command.encode()).hexdigest(),
                  'timeout_sec': kwargs.get('timeout_sec'), 'returned': False}
        self.calls.append(record)
        try:
            result = await self.inner.exec(command, *args, **kwargs)
            record.update(returned=True, return_code=result.return_code)
            for name in ('stdout', 'stderr'):
                data = (getattr(result, name, '') or '').encode('utf-8')
                target = self.directory / f'exec_{number:03d}.{name}.txt'
                fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, 'wb') as handle:
                    handle.write(data)
                record[name] = {'file': target.name, 'sha256': sha(target), 'bytes': len(data)}
            return result
        finally:
            # The index is local canary evidence, not canonical run metadata.
            target = self.directory/'INDEX.json'
            temporary = self.directory/'INDEX.tmp'
            temporary.write_text(json.dumps(self.calls, indent=2)+'\n')
            temporary.chmod(0o600)
            temporary.replace(target)


async def execute(output):
    freeze, slot, audit = inspect()
    before = protected_hashes(slot, audit)
    assert output.resolve().is_relative_to((BASE/'canaries').resolve())
    output.mkdir(parents=True, mode=0o700, exist_ok=False)
    label = 'frozen-oh-install-' + uuid.uuid4().hex[:12]
    task = output/'tasks/reserves-at-risk-calc'
    shutil.copytree(slot['task_path'], task)
    compose = task/'environment/docker-compose.yaml'
    original = compose.read_text()
    assert slot['label'] in original
    compose.write_text(original.replace(slot['label'], label))
    target_hashes = dict(slot['prepared_sha256'])
    target_hashes['environment/docker-compose.yaml'] = sha(compose)
    verify(task, target_hashes)
    verify(task, slot['core_sha256'])
    write(output/'PREPARED_INPUT_HASHES.json', {
        'source_slot_sha256': sha(R1/'slot.json'), 'task_label': label,
        'prepared_sha256': target_hashes, 'core_sha256': slot['core_sha256'],
        'only_changed_source_file': 'environment/docker-compose.yaml',
        'hidden_answer_values_parsed_or_used': False,
    })
    # These deferred imports cannot start Docker in the default/dry path.
    sys.path.insert(0, str(ROOT/'skill-repair-benchmark/src'))
    from benchflow.rollout import Rollout, RolloutConfig
    from benchflow.contracts import default_rollout_planes
    from benchflow import rollout_planes
    from benchflow.agents import registry
    from scripts.generalization_resources import ResourceRecorder, resource_gates_passed
    from scripts.run_generalization_xhigh import EvidencePlanes

    recorder = ResourceRecorder(output, label, workspace='/root')
    planes = EvidencePlanes(default_rollout_planes(), 'reserves-at-risk-calc', output, recorder)
    config = RolloutConfig.from_legacy(task_path=task, agent='oracle', model=None,
        environment='docker', sandbox_user='agent', skill_mode='no-skill', usage_tracking='off',
        job_name='frozen-install-only', rollout_name=uuid.uuid4().hex[:12]+'-'+label,
        jobs_dir=output/'environment-jobs')
    config.planes = planes
    rollout = Rollout(config)
    install_dir = output/'install-only-rollout'
    assert not install_dir.exists()
    old_launch = registry.AGENT_LAUNCH['openhands']
    old_config = registry.AGENTS['openhands']
    report = {'schema':'openhands-frozen-install-only-native-canary-v1',
              'created_at':datetime.now(timezone.utc).isoformat(), 'directory':str(output),
              'model_calls':0, 'formal_trial':False, 'grade_or_oracle_execution':False,
              'connect_or_prompt_called':False, 'agent_config':'oracle/model=None for environment only',
              'helper_sha256':sha(ROOT/'scripts/gpt52_frozen_agent_install.py'),
              'manifest_sha256':sha(MANIFEST), 'driver_sha256':sha(Path(__file__)),
              'protected_source_sha256_before':before, 'passed':False}
    primary = None
    capture = None
    recorder.start()
    try:
        print(json.dumps({'phase':'native_environment_setup','directory':str(output)}), flush=True)
        await rollout.setup()
        await rollout.start()
        capture = CaptureExec(rollout._env, output/'exec-logs')
        version = await capture.exec('uv --version', timeout_sec=30)
        help_result = await capture.exec('uv tool install --help', timeout_sec=30)
        assert version.return_code == help_result.return_code == 0
        assert version.stdout.strip().startswith('uv ')
        assert '--constraints' in help_result.stdout
        report['target_uv_version'] = version.stdout.strip()
        report['target_uv_tool_install_constraints_supported'] = True
        freeze.install()
        print(json.dumps({'phase':'native_openhands_install_and_exact171_guard'}), flush=True)
        # Explicit module attribute avoids a stale cached installer alias.
        installed = await rollout_planes.install_agent(capture, 'openhands', install_dir,
                                                       sandbox_setup_timeout=120)
        frozen = load(install_dir/'agent'/EVIDENCE_NAME)
        assert frozen['passed'] and frozen['actual_versions'] == freeze.expected
        assert frozen['actual_versions']['starlette'] == '1.11.1'
        assert installed.launch_cmd == old_launch and installed.install_timeout == old_config.install_timeout
        report.update(native_install_and_exact171_passed=True,
                      frozen_install_report_sha256=sha(install_dir/'agent'/EVIDENCE_NAME),
                      actual_packages=frozen['actual_packages'], tool_python=frozen['python'],
                      platform=frozen['platform'], machine=frozen['machine'],
                      launch_and_native_install_timeout_unchanged=True)
    except BaseException as exc:
        primary = exc
        report['primary_error_type'] = type(exc).__name__
    finally:
        cleanup_errors = []
        try:
            freeze.uninstall()
            report['registry_and_installer_aliases_restored'] = registry.AGENTS['openhands'] is old_config
            assert registry.AGENT_LAUNCH['openhands'] == old_launch
        except BaseException as exc:
            cleanup_errors.append(type(exc).__name__)
        try:
            await rollout.cleanup()
            report['native_cleanup_passed'] = True
        except BaseException as exc:
            cleanup_errors.append(type(exc).__name__)
        finally:
            recorder.stop()
        summary = load(output/'resource_summary.json')
        stopped = load(output/'RESOURCE_STOP.json') if (output/'RESOURCE_STOP.json').exists() else {}
        report['resources'] = summary
        report['resource_gates_passed'] = resource_gates_passed(summary)
        report['resource_stop'] = stopped
        report['resource_stop_gate_passed'] = bool(stopped.get('background_thread_stopped_before_container_stop')
            and stopped.get('final_live_probe_complete') and stopped.get('final_live_containers') == 1)
        report['cleanup_errors'] = cleanup_errors
        after = {rel:sha(ROOT/rel) for rel in before}
        report['protected_sources_and_all_R1_originals_unchanged'] = before == after
        verify(task, target_hashes)
        verify(task, slot['core_sha256'])
        report['prepared18_and_core6_unchanged_after_install'] = True
        report['exec_log_index_sha256'] = sha(output/'exec-logs/INDEX.json') if capture else None
        report['passed'] = bool(primary is None and not cleanup_errors
            and report.get('native_install_and_exact171_passed')
            and report.get('native_cleanup_passed') and report.get('registry_and_installer_aliases_restored')
            and report['resource_gates_passed'] and report['resource_stop_gate_passed'] and before == after)
        report['finished_at'] = datetime.now(timezone.utc).isoformat()
        write(output/'REPORT.json', report)
    print(json.dumps({'install_only':True, 'passed':report['passed'], 'model_calls':0,
                      'report':str(output/'REPORT.json'), 'report_sha256':sha(output/'REPORT.json')}), flush=True)
    if primary is not None:
        raise primary
    if not report['passed']:
        raise RuntimeError('Install-only canary failed; preserve evidence and do not start a model')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true', help='Explicitly allow the no-model Docker installation')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    freeze, slot, _ = inspect()
    if not args.execute:
        print(json.dumps({'execute':False, 'dry_run':True, 'Docker_or_network_calls':0,
            'manifest_sha256':sha(MANIFEST), 'helper_sha256':sha(ROOT/'scripts/gpt52_frozen_agent_install.py'),
            'expected_packages':len(freeze.expected), 'prepared_files':len(slot['prepared_sha256']),
            'core_files':len(slot['core_sha256']), 'requires_explicit_execute':True}))
        return
    output = args.output or BASE/'canaries'/('install-'+uuid.uuid4().hex[:12])
    asyncio.run(execute(output))


if __name__ == '__main__':
    main()
