"""Offline, fail-closed staging of audited frozen-Skill xhigh generalization.

--inspect never reads credentials or creates publishable evidence. --stage requires
nine canonical independent audits; no model calls, runner edits or remote writes.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import lzma
import math
from pathlib import Path, PurePosixPath
import re
import statistics
import subprocess
import sys
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_handoff_secrets import HIGH_CONFIDENCE, env_secrets  # noqa: E402

BATCH = ROOT / 'experiments/gpt52-generalization-xhigh-20261219'
OLD = ROOT / 'experiments/gpt52-generalization-20261211'
STAGE = ROOT / 'upload/skillopt-xhigh-20261219'
STATE = ROOT / 'upload/skillopt-xhigh-package-state-20261219'
METHOD = 'skillopt-gpt5.2-xhigh'
TASKS = {'reserves-at-risk-calc': ('group_01', 'group_02', 'group_03'),
         'flink-query': ('scale', 'stages', 'combined')}
VALIDATOR = ROOT / 'skill-repair-benchmark/.agents/skills/benchflow-experiment-review/scripts/validate_run_artifacts.py'
SECRET_KEYS = re.compile(r'(?i)^(authorization|proxy-authorization|x-api-key|api[_-]?key|password|secret|access_token|refresh_token|master[_-]?key|session[_-]?key|litellm[_-]?key)$')
SECRET_VALUES = (re.compile(rb'Bearer[ \t]+[A-Za-z0-9_.-]{20,}'), re.compile(rb'(?<![A-Za-z0-9_])sk-[A-Za-z0-9_-]{20,}'))
EXCLUDED = {'.git', '__pycache__', '.DS_Store'}
MAX_MEMBER = 256 * 1024 * 1024
MAX_EXPANDED = 4 * 1024 * 1024 * 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def load(path):
    return json.loads(path.read_text())


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encoded(value))


def safe_local(path, within=ROOT):
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    within.resolve().relative_to(ROOT.resolve())
    path.resolve().relative_to(within.resolve())
    for node in (path, *path.parents):
        if node == ROOT.parent:
            break
        assert not node.is_symlink(), 'Symlink source or target forbidden'
    return path


def skill_hash(bundle):
    d = hashlib.sha256()
    for p in sorted(bundle.rglob('*')):
        if p.is_file():
            safe_local(p)
            d.update(p.relative_to(bundle).as_posix().encode() + b'\0' + p.read_bytes())
    return d.hexdigest()


def task_readiness(task):
    plan = load(BATCH / 'plan.json')
    spec = plan['tasks'][task]
    findings, records = [], []
    assert plan['reasoning_effort'] == 'xhigh' and plan['trials_per_group'] == 3
    assert plan['automatic_score_based_retries'] is False
    expected = {(g, n) for g in TASKS[task] for n in (1, 2, 3)}
    assert {(s['split'], s['trial']) for s in spec['slots']} == expected and len(spec['slots']) == 9
    assert skill_hash(BATCH / 'frozen' / task / 'skills') == spec['frozen_skill_sha256']
    aggregate_file = BATCH / f'AUDIT_{task}.json'
    aggregate = load(aggregate_file) if aggregate_file.exists() else {}
    if not (aggregate.get('review_complete') and aggregate.get('ready_for_publication')
            and aggregate.get('blocking_findings') == []):
        findings.append('Canonical independent task audit is absent, pending or blocked')
    if aggregate:
        assert aggregate.get('task', aggregate.get('task_id')) == task
        if aggregate.get('review_complete'):
            assert aggregate['expected_trials'] == aggregate['healthy_trials'] == 9
            assert aggregate['missing_trials'] == aggregate['unhealthy_trials'] == 0
            assert aggregate['frozen_skill_sha256'] == spec['frozen_skill_sha256']
    indexed = {(r['split'], r['trial']): r for r in aggregate.get('runs', [])}
    if aggregate.get('review_complete'):
        assert len(aggregate['runs']) == len(indexed) == 9 and set(indexed) == expected
    for slot in spec['slots']:
        split, trial = slot['split'], slot['trial']
        out = BATCH / 'runs' / task / split / f'run_{trial:02d}'
        auditfile = out / 'INDEPENDENT_AUDIT.json'
        row = {'split': split, 'trial': trial, 'output': str(out.relative_to(ROOT)), 'ready': False}
        records.append(row)
        if not auditfile.exists():
            findings.append(f'{split}/run_{trial:02d}: independent audit missing')
            continue
        audit = load(auditfile)
        if not (audit.get('review_complete') and audit.get('ready_for_publication')
                and audit.get('healthy') and audit.get('blocking_findings') == []):
            findings.append(f'{split}/run_{trial:02d}: independent review pending or blocked')
            continue
        assert audit['task'] == audit['task_id'] == task
        assert audit['split'] == split and audit['trial'] == trial
        assert safe_local(Path(audit['output'])) == out
        assert audit['frozen_skill_sha256'] == spec['frozen_skill_sha256']
        assert audit['classification'] in ('healthy_pass', 'healthy_fail', 'healthy_normal_timeout')
        source_hashes = audit['source_files_sha256']
        actual_sources = {p.relative_to(out).as_posix() for p in out.rglob('*')
                          if p.is_file() and p != auditfile and not any(x in EXCLUDED for x in p.relative_to(out).parts)}
        assert set(source_hashes) == actual_sources, 'Audited source set changed'
        for relative, digest in source_hashes.items():
            name = PurePosixPath(relative)
            assert not name.is_absolute() and '..' not in name.parts
            assert sha(safe_local(out / relative, out).read_bytes()) == digest, 'Audited source content changed'
        rollout = safe_local(Path(audit['rollout_dir']), out)
        assert rollout.name == audit['rollout_id'] or audit['rollout_id'] in rollout.name
        ar = indexed.get((split, trial))
        assert ar and ar['audit_sha256'] == sha(auditfile.read_bytes())
        assert safe_local(Path(ar['audit_file'])) == auditfile
        assert ar['rollout_id'] == audit['rollout_id'] and ar['native_reward'] == audit['native_reward']
        assert safe_local(Path(ar['output'])) == out and ar['healthy']
        result = load(out / 'method_result.json')
        assert result['reward'] == audit['native_reward'] and result['rollout_id'] == audit['rollout_id']
        assert isinstance(audit['native_reward'], (float, int)) and math.isfinite(audit['native_reward'])
        for name in ('INPUT_GATE.json', 'ENVIRONMENT_ACCEPTANCE.json', 'OUTPUT_EXPORT.json'):
            assert load(out / name)['passed'], (out, name)
        assert load(out / 'ARTIFACT_GATE.json')['exit_code'] == 0
        for name in ('resources.jsonl', 'resource_summary.json', 'actual-output.tar.gz'):
            assert (out / name).is_file() and (out / name).stat().st_size > 0, (out, name)
        for name, digest in slot['prepared_sha256'].items():
            assert sha((safe_local(Path(slot['task_path'])) / name).read_bytes()) == digest
        llm_rows = 0
        for line in (rollout / 'trajectory/llm_trajectory.jsonl').read_text().splitlines():
            event = json.loads(line)
            assert event['request']['body']['reasoning_effort'] == 'xhigh'
            assert event['response']['status_code'] == 200
            usage = event['response']['body']['usage']
            assert usage.get('total_tokens', 0) > 0 or (usage.get('prompt_tokens', 0) + usage.get('completion_tokens', 0)) > 0
            llm_rows += 1
        assert llm_rows > 0
        row.update(ready=True, rollout_id=audit['rollout_id'], rollout_dir=str(rollout.relative_to(ROOT)),
                   native_reward=audit['native_reward'], audit_sha256=sha(auditfile.read_bytes()))
    return {'task': task, 'ready': not findings and all(r['ready'] for r in records),
            'formal_valid_trials': sum(r['ready'] for r in records), 'required_trials': 9,
            'blocking_findings': findings, 'runs': records, 'source_plan_sha256': sha((BATCH / 'plan.json').read_bytes()),
            'task_audit_sha256': sha(aggregate_file.read_bytes()) if aggregate_file.exists() else None,
            'stage_produced': False, 'inspection_does_not_assert_publication': True}


class Scanner:
    def __init__(self, secrets):
        self.secrets = secrets
        self.expanded = 0
        self.members = 0

    def scan(self, name, data, depth=0):
        assert depth <= 6, 'Archive nesting limit'
        assert len(data) <= MAX_MEMBER, 'Member too large for reviewed scan'
        self.expanded += len(data)
        self.members += 1
        assert self.expanded <= MAX_EXPANDED, 'Expanded scan budget exceeded'
        p = PurePosixPath(name)
        assert not p.is_absolute() and '..' not in p.parts, 'Unsafe archive member'
        assert not p.name.startswith('.env') and p.suffix not in ('.pem', '.key'), 'Credential file forbidden'
        assert not any(v in data for v in self.secrets), 'Exact credential found'
        assert not any(v.search(data) for v in HIGH_CONFIDENCE), 'Credential pattern found'
        assert not any(v.search(data) for v in SECRET_VALUES), 'Unredacted bearer/provider credential found'
        assert b'/Users/<USER>' not in data and b'/home/<USER>' not in data, 'Unmasked personal path'
        if data.startswith(b'\xfd7zXZ\x00'):
            with lzma.LZMAFile(io.BytesIO(data)) as z:
                unpacked = z.read(MAX_MEMBER + 1)
            self.scan(name.removesuffix('.xz'), unpacked, depth + 1)
        elif data.startswith(b'PK\x03\x04'):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for member in z.infolist():
                    member_path = PurePosixPath(member.filename)
                    assert not member_path.is_absolute() and '..' not in member_path.parts
                    assert member.file_size <= MAX_MEMBER and not (member.external_attr >> 16) & 0o170000 == 0o120000
                    if not member.is_dir():
                        self.scan(member.filename, z.read(member), depth + 1)
        elif name.endswith(('.tar.gz', '.tgz', '.tar')) or data[257:262] == b'ustar':
            with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as t:
                for m in t:
                    member_path = PurePosixPath(m.name)
                    assert not member_path.is_absolute() and '..' not in member_path.parts
                    assert m.isdir() or m.isfile(), 'Archive links/devices forbidden'
                    assert m.size <= MAX_MEMBER
                    if m.isfile():
                        self.scan(m.name, t.extractfile(m).read(), depth + 1)
        elif data.startswith(b'\x1f\x8b'):
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as z:
                self.scan(name.removesuffix('.gz'), z.read(MAX_MEMBER + 1), depth + 1)
        elif p.suffix.lower() in ('.7z', '.rar', '.zst', '.bz2') or data.startswith((b'7z\xbc\xaf\x27\x1c', b'Rar!\x1a', b'\x28\xb5\x2f\xfd', b'BZh')):
            raise AssertionError('Unsupported archive requires separately reviewed recursive scan')


def sanitize(raw, name, secrets):
    if b'\0' in raw or name.endswith(('.xlsx', '.jar', '.zip', '.tar.gz', '.png', '.pdf', '.gz')):
        return raw
    try:
        text = raw.decode()
    except UnicodeDecodeError:
        return raw
    for value in secrets:
        text = text.replace(value.decode(errors='strict'), '<REDACTED_SECRET>')
    text = text.replace(str(ROOT), '<WORKSPACE>').replace('/Users/<USER>', '/Users/<USER>').replace('/home/<USER>', '/home/<USER>')
    def redact(value):
        if isinstance(value, dict):
            result = {}
            for k, v in value.items():
                if SECRET_KEYS.fullmatch(k) or (k.upper().endswith(('_API_KEY', '_TOKEN', '_PASSWORD', '_SECRET'))):
                    result[k] = '<REDACTED_SECRET>'
                elif k.lower() == 'headers' and isinstance(v, dict) and any(x in value for x in ('status_code', 'url', 'method', 'body')):
                    # HTTP envelope only: do not erase spreadsheet/table headers.
                    result[k] = {h: val if h.lower() in ('content-type', 'content-length', 'date', 'user-agent') else '<REDACTED_HTTP_HEADER>' for h, val in v.items()}
                else:
                    result[k] = redact(v)
            return result
        if isinstance(value, list):
            return [redact(x) for x in value]
        return value
    if name.endswith('.json'):
        text = encoded(redact(json.loads(text))).decode()
    elif name.endswith('.jsonl'):
        text = ''.join(json.dumps(redact(json.loads(line)), ensure_ascii=False) + '\n' for line in text.splitlines() if line.strip())
    return text.encode()


def stage(task):
    check = task_readiness(task)
    assert check['ready'], 'Nine independently reviewed healthy trials are required; use --inspect'
    # Credential values never appear in reports; --inspect does not load this file.
    secrets = list(env_secrets(ROOT / '.env').values())
    final = STAGE / task
    safe_local(STAGE)
    safe_local(final, STAGE)
    assert not final.exists(), 'Preserve existing package; explicit reviewed recovery required'
    temp = STAGE / ('.preparing-' + task)
    safe_local(temp, STAGE)
    assert not temp.exists(), 'Inspect incomplete temporary package before recovery'
    temp.mkdir(parents=True)
    manifest = []
    scanner = Scanner(secrets)
    result_rel = f'{task}/result/{METHOD}'
    eval_rel = f'{task}/evaluation/results/methods/{METHOD}'

    def put(rel, raw, source=None, immutable=False, derived=None):
        assert rel.startswith((result_rel + '/', eval_rel + '/'))
        assert not PurePosixPath(rel).is_absolute() and '..' not in PurePosixPath(rel).parts
        data = raw if immutable else sanitize(raw, rel, secrets)
        scanner.scan(rel, data)
        packed = lzma.compress(data, preset=6) if rel.endswith('.jsonl') else data
        target_rel = rel + '.xz' if rel.endswith('.jsonl') else rel
        assert len(packed) < 95_000_000, 'Oversized Git blob requires separately reviewed storage'
        dest = temp / Path(target_rel).relative_to(task)
        assert not dest.exists(), 'Duplicate package target'
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(packed)
        if source and source.stat().st_mode & 0o111:
            dest.chmod(0o755)
        manifest.append({'repository_path': target_rel, 'source': source.relative_to(ROOT).as_posix() if source else None,
                         'source_sha256': sha(raw), 'sanitized_uncompressed_sha256': sha(data),
                         'published_sha256': sha(packed), 'git_blob_sha': blob(packed),
                         'redacted': data != raw, 'compression': 'xz' if packed != data else None,
                         'immutable': immutable, 'derived_from': derived})

    def copy_tree(source, dest, immutable=False):
        safe_local(source)
        for p in sorted(source.rglob('*')):
            if any(part in EXCLUDED for part in p.relative_to(source).parts):
                continue
            if p.is_symlink():
                raise AssertionError('Symlink source cannot be silently followed')
            if p.is_file():
                put(dest + '/' + p.relative_to(source).as_posix(), p.read_bytes(), safe_local(p), immutable)

    copy_tree(BATCH / 'frozen' / task / 'skills', result_rel + '/skills', True)
    first_slot = load(BATCH / 'plan.json')['tasks'][task]['slots'][0]
    runtime = safe_local(Path(first_slot['task_path']))
    runtime_files = ('Dockerfile', 'Verifier.Dockerfile', 'docker-compose.yaml',
                     'rar_xlsx_compat.py', 'rar_xlsx_compat.pth', 'check_rar_xlsx_compat.py', 'uv-linux-aarch64')
    included_runtime = {}
    for name in runtime_files:
        source = runtime / 'environment' / name
        if source.exists():
            relative = 'environment/' + name
            digest = sha(source.read_bytes())
            assert first_slot['prepared_sha256'][relative] == digest
            included_runtime[relative] = digest
            put(result_rel + '/runtime-environment/' + name, source.read_bytes(), source,
                immutable=name == 'uv-linux-aarch64')
    put(result_rel + '/runtime-environment/PREPARED_INPUT_HASHES.json', encoded({
        'representative_slot': {k: first_slot[k] for k in ('task', 'split', 'trial')},
        'runtime_configuration_source_sha256': included_runtime,
        'all_slots_prepared_sha256': [{'split': s['split'], 'trial': s['trial'], 'prepared_sha256': s['prepared_sha256']}
                                     for s in load(BATCH / 'plan.json')['tasks'][task]['slots']],
        'hidden_verifier_or_answer_bodies_copied': False,
        'task_input_data_bodies_copied': False,
        'note': 'One representative runtime environment; per-trial paths/labels and dataset hashes are in plan. Full uv binary supplied with original SHA.'}))
    copy_tree(OLD / 'methods/skillopt' / task, result_rel + '/historical-high/method')
    training = []
    for parent in ('baseline-original-skill', 'skillopt'):
        root = OLD / 'jobs' / parent
        for job in sorted(root.glob(task + '-*')):
            request = job / 'executor_request.json'
            if not request.exists():
                continue
            stage_name = load(request).get('stage', '')
            if stage_name.startswith('frozen-'):
                continue
            gate = subprocess.run([sys.executable, str(VALIDATOR), str(job), '--json'], capture_output=True, text=True)
            label = 'healthy-native-artifacts' if gate.returncode == 0 else 'quarantined-incomplete-history'
            destination = result_rel + '/historical-high/' + label + '/' + job.name
            copy_tree(job, destination)
            training.append({'rollout_id': job.name, 'stage': stage_name, 'artifact_validator_passed': gate.returncode == 0,
                             'path': destination, 'native_score_not_new_xhigh': True})
    assert training, 'No historical training rollouts found'
    rows = []
    for row in check['runs']:
        source = ROOT / row['output']
        rollout = ROOT / row['rollout_dir']
        gate = subprocess.run([sys.executable, str(VALIDATOR), str(rollout), '--json'], capture_output=True, text=True)
        assert gate.returncode == 0, 'Native trajectory hard gate failed'
        destination = eval_rel + '/' + row['split'] + f"/run_{row['trial']:02d}"
        copy_tree(source, destination)
        # Recheck independently frozen source hashes after reading all originals.
        for relative, digest in load(source / 'INDEPENDENT_AUDIT.json')['source_files_sha256'].items():
            assert sha(safe_local(source / relative, source).read_bytes()) == digest, 'Source changed while packaging'
        with tarfile.open(source / 'actual-output.tar.gz', 'r:gz') as archive:
            for member in archive:
                p = PurePosixPath(member.name)
                assert not p.is_absolute() and '..' not in p.parts and (member.isfile() or member.isdir())
                if member.isfile():
                    assert member.size <= MAX_MEMBER
                    put(destination + '/actual-output/' + p.as_posix(), archive.extractfile(member).read(),
                        immutable=True, derived=destination + '/actual-output.tar.gz#' + p.as_posix())
        accuracy = load(rollout / 'verifier/accuracy.json')
        expected_total = 43 if task == 'reserves-at-risk-calc' else 1324 if row['split'] == 'stages' else 2648
        native_total = accuracy.get('total_items')
        native_correct = accuracy.get('correct_items')
        if native_total is not None:
            assert native_total == expected_total
        rows.append({k: row[k] for k in ('split', 'trial', 'rollout_id', 'native_reward')}
                    | {'directory': destination, 'audit_sha256': row['audit_sha256'],
                       'native_correct_items': native_correct, 'native_total_items': native_total,
                       'expected_total_items': expected_total,
                       'native_item_counts_produced': native_correct is not None and native_total is not None,
                       'native_failure_class': accuracy.get('failure_class'),
                       'extra_error_items': accuracy.get('extra_error_items'),
                       'native_score_is_authoritative': True})
    for name in ('plan.json', f'AUDIT_{task}.json'):
        p = BATCH / name
        put(result_rel + '/metadata/' + name, p.read_bytes(), p)
    for p in sorted(BATCH.glob('*.json')):
        if p.name in ('plan.json', f'AUDIT_{task}.json', 'status.json'):
            continue
        if task in p.name or p.name in ('AUDIT.json', 'PROVIDER_PREFLIGHT.json', 'PRIMARY_RESOURCE_REPAIR_REVIEW.json'):
            put(result_rel + '/metadata/' + p.name, p.read_bytes(), p)
    canary_report = BATCH / f'RUNTIME_CANARY_{task}.json'
    if canary_report.exists():
        canary = safe_local(Path(load(canary_report)['directory']), BATCH / 'runtime_canaries')
        for p in sorted(canary.rglob('*')):
            if p.is_file() and p.name in ('resources.jsonl', 'resource_summary.json', 'RESOURCE_STOP.json', 'OUTPUT_EXPORT.json'):
                put(result_rel + '/metadata/non-model-runtime-canary/' + p.relative_to(canary).as_posix(), p.read_bytes(), p)
    repair = BATCH / 'startup_checks/workspace-resource-repair'
    for name in ('REPAIR_PROVENANCE.json', 'SELF_CHECK.json'):
        p = repair / name
        if p.exists():
            put(result_rel + '/metadata/workspace-resource-repair/' + name, p.read_bytes(), p)
    for p in (BATCH / 'frozen' / task).glob('*.json'):
        put(result_rel + '/metadata/' + p.name, p.read_bytes(), p)
    for name in ('package_generalization_xhigh.py', 'run_generalization_xhigh.py', 'generalization_resources.py', 'tatu_network.py',
                 'patch_generalization_runtime.py', 'check_generalization_xhigh_runtime.py', 'check_rar_xlsx_compat.py', 'runtime/rar_xlsx_compat.py'):
        p = ROOT / 'scripts' / name
        put(result_rel + '/metadata/source-code/' + name, p.read_bytes(), p)
    summary = {'task': task, 'model': 'ai360/gpt-5.2', 'test_effort': 'xhigh', 'historical_training_effort': 'high',
               'formal_valid_trials': 9, 'frozen_skill_sha256': load(BATCH / 'plan.json')['tasks'][task]['frozen_skill_sha256'],
               'score_based_retries': False, 'new_optimization_performed': False, 'runs': rows, 'groups': {}}
    for group in TASKS[task]:
        values = [r['native_reward'] for r in rows if r['split'] == group]
        summary['groups'][group] = {'scores': values, 'mean': statistics.mean(values), 'sample_std': statistics.stdev(values)}
    summary['overall_equal_group_mean'] = statistics.mean(g['mean'] for g in summary['groups'].values())
    summary['score_unit'] = 'Native verifier item accuracy in [0,1]; per-run numerator/denominator retained; no pooling across different group sizes'
    put(eval_rel + '/summary.json', encoded(summary), derived='Nine native method_result.json rewards; no filtering')
    put(eval_rel + '/run-index.json', encoded(rows), derived='Canonical plan and independent audits')
    put(result_rel + '/metadata/training-index.json', encoded(training), derived='Historical executor_request stages, excluding frozen-* tests')
    table = '\n'.join(f"| {g} | " + ', '.join(f'{v:.6f}' for v in summary['groups'][g]['scores']) + f" | {summary['groups'][g]['mean']:.6f} | {summary['groups'][g]['sample_std']:.6f} |" for g in TASKS[task])
    put(result_rel + '/README.md', f'''# SkillOpt GPT-5.2 xhigh: {task}

冻结 Skill 在 [skills/](skills/)；[历史训练及修复日志](historical-high/method/)和[选版来源](metadata/selection_provenance.json)使用 high，未用本轮测试调参。本轮仅将已冻结 Skill 在三组 held-out 测试中各独立执行三次，实际请求 reasoning_effort=xhigh。

[九次新测试](../../evaluation/results/methods/{METHOD}/README.md) · [历史训练轨迹索引](metadata/training-index.json) · [独立终审](metadata/AUDIT_{task}.json) · [计划](metadata/plan.json) · [文件来源与原件/发布副本哈希](metadata/FILES.json)

[实际运行配置及兼容补丁](runtime-environment/)；环境正文不含隐藏答案或 verifier 数据；每个测试输入/准备文件的原件 SHA 可查 PREPARED_INPUT_HASHES.json，uv 原始二进制随包提供。

历史目录中 quarantine 标记的缺失轨迹/基础设施尝试仅留作过程记录，不计入九次有效试次；历史 high held-out 测试没有混入。本次未改变训练成绩、选版或冻结 Skill。上传副本仅遮盖凭据和个人主机路径；完整 JSONL 以无损 .xz 保存，解压后为相同结构的完整轨迹。
'''.encode())
    put(eval_rel + '/README.md', f'''# {task}: GPT-5.2 xhigh 泛化测试

[完整冻结 Skill 与历史训练](../../../../result/{METHOD}/README.md) · [成绩汇总](summary.json) · [九次运行索引](run-index.json)

| 测试组 | 三次原生得分 | 均值 | 样本标准差 |
|---|---|---:|---:|
{table}

每组 run_01、run_02、run_03 各含原生 jobs/ 评分及 ACP/LLM/results.jsonl.xz、独立审计、资源日志和实际输出 actual-output.tar.gz 及可直接打开的 actual-output/。零分和正常超时按独立审查保留，不按分数挑选或重跑。冻结 Skill 和训练选版的历史 effort 为 high，本轮九次测试实际为 xhigh。

得分单位为原生 verifier 的逐项正确率（0–1）；协议题量为黄金储备每次43项，Flink scale/combined各2648项、stages1324项。每次原生 correct_items/total_items 及额外错误项保存在运行索引；若 grader 在编译等正常模型失败时未产出计数，原生计数记 null 并保留 failure_class，expected_total_items 仅标明协议题量，不补造0/总数、不重跑该0分。总体得分为三组均值等权平均 **{summary['overall_equal_group_mean']:.6f}**，不把不同组的题量混合加权。
'''.encode())
    for prefix in (result_rel, eval_rel):
        put(prefix + '/.gitattributes', b'* -text\n')
    put(result_rel + '/metadata/FILES.json', encoded({'files': manifest.copy(), 'self_excluded': True}))
    indexed_paths = {row['repository_path'] for row in manifest if row['repository_path'] != result_rel + '/metadata/FILES.json'}
    assert indexed_paths == {row['repository_path'] for row in load(temp / Path(result_rel).relative_to(task) / 'metadata/FILES.json')['files']}
    # Re-scan everything, including compressed members, after all writes.
    final_scanner = Scanner(secrets)
    expected = {}
    for p in sorted(temp.rglob('*')):
        if p.is_file():
            rel = task + '/' + p.relative_to(temp).as_posix()
            final_scanner.scan(rel, p.read_bytes())
            expected[rel] = blob(p.read_bytes())
    metadata = STATE / task
    updates = []
    for path, link in ((f'{task}/README.md', f'result/{METHOD}/README.md'),
                       (f'{task}/result/README.md', f'{METHOD}/README.md'),
                       (f'{task}/evaluation/README.md', f'results/methods/{METHOD}/README.md'),
                       (f'{task}/evaluation/results/README.md', f'methods/{METHOD}/README.md'),
                       (f'{task}/evaluation/results/methods/README.md', f'{METHOD}/README.md')):
        updates.append({'path': path, 'append_markdown': f'## SkillOpt GPT-5.2 xhigh（三组各3次）\n\n[完整结果与运行索引]({link})。历史 high 训练选版，新增九次 xhigh 冻结 Skill 泛化测试，完整轨迹、评分及实际输出均随包提供。', 'link_target': link})
    save(metadata / 'DOCUMENT_UPDATE_PLAN.json', {'updates': updates})
    save(metadata / 'FILES.json', {'files': manifest})
    save(metadata / 'expected_files.json', expected)
    scan = {'passed': True, 'credential_scan_passed': True, 'files': len(expected),
            'recursive_members_scanned': final_scanner.members, 'expanded_bytes': final_scanner.expanded,
            'exact_secret_matches': 0, 'credential_pattern_matches': 0,
            'archives_recursively_scanned': True, 'personal_path_matches': 0}
    save(metadata / 'SECURITY_SCAN.json', scan)
    temp.rename(final)
    validation = {'passed': True, 'credential_scan_passed': True, 'task': task, 'files': len(expected),
                  'formal_valid_trials': 9, 'stage_root': str(STAGE.relative_to(ROOT)),
                  'source_plan_sha256': check['source_plan_sha256'], 'task_audit_sha256': check['task_audit_sha256'],
                  'packager_sha256': sha(Path(__file__).read_bytes()), 'source_readiness': check,
                  'expected_files_sha256': sha((metadata / 'expected_files.json').read_bytes()),
                  'files_manifest_sha256': sha((metadata / 'FILES.json').read_bytes()),
                  'document_update_plan_sha256': sha((metadata / 'DOCUMENT_UPDATE_PLAN.json').read_bytes()),
                  'security_scan_sha256': sha((metadata / 'SECURITY_SCAN.json').read_bytes()),
                  'remote_writes_performed': False, 'independent_package_review_required': True}
    save(metadata / 'PACKAGE_VALIDATION.json', validation)
    print(json.dumps({'staged': True, 'task': task, 'files': len(expected)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--task', required=True, choices=TASKS)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--inspect', action='store_true')
    mode.add_argument('--stage', action='store_true')
    args = parser.parse_args()
    if args.inspect:
        inspection = task_readiness(args.task)
        save(STATE / args.task / 'PACKAGE_INSPECTION.json', inspection)
        print(json.dumps(inspection, ensure_ascii=False))
    else:
        stage(args.task)
