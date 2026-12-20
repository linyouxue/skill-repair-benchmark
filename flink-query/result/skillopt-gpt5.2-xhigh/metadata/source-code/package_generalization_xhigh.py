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
import posixpath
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


def recovery_evidence_plan(task):
    """Select safe recovery provenance, never private configs or failed raw.

    Destinations are relative to the method result root. Original JSON paths
    remain labelled local provenance; INDEX/README provide real package links.
    This inventory may run offline before nine trials and creates no package.
    """
    if task == 'flink-query':
        from flink_publication_evidence import flink_evidence_plan
        return flink_evidence_plan(ROOT, BATCH)
    entries, missing, destinations, provider_identity = [], [], set(), {}

    def add(source, destination, *, required=True, role='recovery provenance'):
        source = safe_local(source)
        assert (source.is_relative_to(BATCH) or source.is_relative_to(ROOT / 'scripts')
                or source == ROOT / 'tests/check_gpt52_recovery05_observer.py'
                or source.is_relative_to(ROOT / 'experiments/stable-runtime-20261219/frozen-agent-install')
                or source.is_relative_to(ROOT / 'experiments/stable-runtime-20261219/docker-network-pool-recovery'))
        assert '.local' not in source.relative_to(ROOT).parts
        assert not source.name.startswith('.env') and source.name not in ('config.yaml', 'callback.jsonl')
        name = PurePosixPath(destination)
        assert not name.is_absolute() and '..' not in name.parts
        assert destination.startswith('metadata/') and destination not in destinations
        destinations.add(destination)
        if not source.is_file():
            if required:
                missing.append(source.relative_to(ROOT).as_posix())
            return
        entries.append({'source': source.relative_to(ROOT).as_posix(), 'destination': destination,
                        'source_sha256': sha(source.read_bytes()), 'role': role})

    def add_probe_logs(probe, base, *, expected_index_sha256=None):
        logs = safe_local(probe / 'gateway-logs', probe)
        indexpath = logs / 'GATEWAY_LOG_RETENTION.json'
        add(indexpath, base + '/gateway-logs/GATEWAY_LOG_RETENTION.json', role='safe log ledger; private vault excluded')
        if not indexpath.exists():
            return
        if expected_index_sha256 is not None:
            assert sha(indexpath.read_bytes()) == expected_index_sha256
        index = load(indexpath)
        assert index['artifact_retention_gate'] and index['installation_purpose'] == 'provider-diagnostic'
        approved = {'GATEWAY_LOG_RETENTION.json'}
        for runtime in index['runtimes']:
            for capture in runtime['captures']:
                rel = PurePosixPath(capture['directory'])
                assert not rel.is_absolute() and '..' not in rel.parts
                approved.add(str(rel / 'LOG_SNAPSHOT.json'))
                add(logs / rel / 'LOG_SNAPSHOT.json', base + '/gateway-logs/' + str(rel / 'LOG_SNAPSHOT.json'))
                for record in capture['files']:
                    assert record['file'] in ('stdout.log', 'stderr.log')
                    name = str(rel / record['file'])
                    approved.add(name)
                    source = safe_local(logs / name, logs)
                    assert sha(source.read_bytes()) == record['safe_sha256']
                    add(source, base + '/gateway-logs/' + name, role='redacted full native stdout/stderr; raw vault local-only')
        actual = {p.relative_to(logs).as_posix() for p in logs.rglob('*') if p.is_file()}
        assert actual == approved, 'Unindexed or missing gateway log payload'

    for name in ('gateway_log_retention_candidate.py', 'revalidate_gpt52_native_probe.py',
                 'gpt52_gateway_connection_policy.py', 'gpt52_probe_observer_runtime.py',
                 'gpt52_probe_connection_observer.py', 'revalidate_gpt52_connection_probe.py',
                 'certify_generalization_canary_reuse.py', 'gpt52_probe_connection_observer_v2.py',
                 'gpt52_recovery05_probe_profiles.py'):
        add(ROOT / 'scripts' / name, 'metadata/source-code/' + name, role='executed logging or offline validation source')
    for name in ('plan.json', f'AGENT_PREFLIGHT_{task}.json', f'AUDIT_{task}.json', f'RUNTIME_CANARY_{task}.json'):
        add(BATCH / name, 'metadata/' + name, role='current task protocol, independent review or zero-model control')
    canary_file = BATCH / f'RUNTIME_CANARY_{task}.json'
    if canary_file.exists():
        canary = load(canary_file)
        assert canary['passed'] is True and canary['model_calls'] == 0
        directory = safe_local(Path(canary['directory']), BATCH / 'runtime_canaries')
        if task == 'reserves-at-risk-calc':
            selected = next(s for s in load(BATCH / 'plan.json')['tasks'][task]['slots'] if s['split'] == 'group_01' and s['trial'] == 2)
            reuse_name = ('RECOVERY09_RUNTIME_CANARY_COMPATIBILITY_CERTIFICATE.json' if load(BATCH / 'plan.json').get('recovery09') else
                          'RECOVERY08_RUNTIME_CANARY_COMPATIBILITY_CERTIFICATE.json' if load(BATCH / 'plan.json').get('provider_route') else
                          'A07_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE.json' if selected.get('attempt', 1) >= 7 else
                          'RECOVERY06_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE.json'
                          if load(BATCH / 'plan.json').get('recovery06') else
                          'RECOVERY05_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE.json'
                          if load(BATCH / 'plan.json').get('recovery05') else
                          'A04_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE_v2.json')
            reuse_path = BATCH / 'startup_checks' / reuse_name
            if reuse_path.exists():
                reuse = load(reuse_path)
                assert reuse['canary_reusable'] and reuse['new_model_calls'] == reuse['new_docker_or_native_or_canary_runs'] == 0
                assert reuse['original_report_sha256'] == sha(canary_file.read_bytes())
                assert reuse['execution_controller_sha256'] == canary['controller_sha256']
                assert reuse['validation_controller_sha256'] == load(BATCH / 'plan.json')['controller_sha256']
                assert reuse['checker_sha256'] == canary['check_script_sha256']
                assert reuse['resource_collector_sha256'] == canary['resource_collector_sha256']
                assert reuse['script_sha256'] == sha((ROOT / 'scripts/certify_generalization_canary_reuse.py').read_bytes())
                if selected.get('attempt', 1) >= 7:
                    assert reuse['current_plan_sha256_at_validation'] == sha((BATCH / 'plan.json').read_bytes())
            for phase in ('positive_existing_prediction', 'negative_no_prediction'):
                for name in ('accuracy.json', 'reward.txt'):
                    add(directory / phase / 'verifier' / name,
                        'metadata/recovery/non-model-controls/' + phase + '/verifier/' + name,
                        role='zero-model verifier positive/negative control; not a formal model score')
    root_controls = ('RECOVERY03_PROTOCOL_INDEPENDENT_REVIEW.json', 'RECOVERY03_PROVIDER_CANARY_FINAL_REVIEW.json',
                     'PROVIDER_ALIAS_FALSE_NEGATIVE_INDEPENDENT_REVIEW.json', 'PROVIDER_TIMEOUT_CONFIG.json',
                     'GATEWAY_LOG_RETENTION_CANDIDATE_PLAN.json', 'TRANSPORT900_NETWORK_REVIEW.json',
                     'PROVIDER_CONNECTION_POLICY.json', 'RECOVERY04_PROVIDER_CANARY_FINAL_REVIEW.json')
    for name in root_controls:
        add(BATCH / name, 'metadata/recovery/controls/' + name)
    startup_controls = ('RECOVERY03_PREPARED_PROTOCOL.json', 'RECOVERY03_FINAL_CODE_PROTOCOL.json',
                        'RECOVERY03_NATIVE_DIAGNOSTICS_APPROVAL.json', 'HY2_ROUTE_ADOPTION_FOR_NATIVE_VALIDATION.json',
                        'CONTROLLER_ALIAS_REVALIDATION_FINAL_INDEPENDENT_REVIEW.json',
                        'GATEWAY_LOG_RETENTION_INDEPENDENT_REVIEW.json',
                        'A03_ACTUAL_3600_READ_TIMEOUT_FINDING.json', 'A03_TERMINAL_ARTIFACT_INDEPENDENT_REVIEW.json',
                        'A03_TIMEOUT_BUDGET_SEMANTICS_REVIEW.json', 'CONNECTION_CLOSE_RECOVERY_REQUIREMENTS_INDEPENDENT_REVIEW.json',
                        'A04_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE.json', 'A04_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE_v2.json',
                        'GATEWAY_CONNECTION_POLICY_INDEPENDENT_REVIEW.json', 'GATEWAY_DIAGNOSTIC_OBSERVER_INDEPENDENT_REVIEW.json',
                        'A04_DUAL_NATIVE_DIAGNOSTIC_ROOT_APPROVAL.json', 'A04_NATIVE_PROBE_BODY_CORRELATION_INDEPENDENT_REVIEW.json',
                        'A04_CONNECTION_OFFLINE_CANONICAL_ADOPTION_INDEPENDENT_REVIEW.json', 'A04_OFFLINE_PROVIDER_ROOT_ADOPTION.json',
                        'RECOVERY05_REQUIREMENTS_INDEPENDENT_REVIEW.json', 'RECOVERY05_CODE_DIAGNOSTIC_INDEPENDENT_REVIEW.json',
                        'RECOVERY05_ROOT_OFFLINE_SOURCE_CHECK.json', 'RECOVERY05_ROOT_ROUTE_AND_TWO_CALL_APPROVAL.json',
                        'RECOVERY05_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE.json')
    for name in startup_controls:
        add(BATCH / 'startup_checks' / name, 'metadata/recovery/reviews/' + name)
    for name in ('run_generalization_xhigh.py', 'plan.json', 'MANIFEST.json'):
        add(BATCH / 'startup_checks/before-attempt03-timeout-stop' / name,
            'metadata/recovery/protocol-history/before-attempt03-timeout-stop/' + name,
            role='Actual attempt03 execution identity; failed45 originals remain local')
    for name in ('ADMINISTRATIVE_STOP_REQUEST.json', 'ORIGINAL_STATUS_ROW.json', 'ORIGINAL_PLAN_SLOT.json', 'PRESERVED_FILES.json'):
        add(BATCH / 'quarantines/provider-timeout3600-group01-r02-attempt03' / name,
            'metadata/quarantines/provider-timeout3600-group01-r02-attempt03/' + name,
            role='Third excluded infrastructure attempt controls/hashes, not a formal valid score')
        add(BATCH / 'quarantines/provider-readtimeout3600-group01-r02-attempt04' / name,
            'metadata/quarantines/provider-readtimeout3600-group01-r02-attempt04/' + name,
            role='Fourth excluded infrastructure attempt controls/hashes; native0of43 remains excluded')
    add(BATCH / 'RECOVERY05_PROVIDER_CANARY_FINAL_REVIEW.json',
        'metadata/recovery/controls/RECOVERY05_PROVIDER_CANARY_FINAL_REVIEW.json',
        role='Independent recovery05 actual two-protocol probe/canary review; required before publication')
    for name in ('PROPOSED_PLAN.json', 'PROPOSED_SLOT.json', 'INPUT_PROVENANCE.json'):
        add(BATCH / 'startup_checks/attempt05-preparation' / name,
            'metadata/recovery/protocol-history/attempt05-preparation/' + name,
            role='Proposed and subsequently reviewed attempt05 input/protocol identity')
    for name in ('PLAN.json', 'OFFLINE_SELF_CHECK.json'):
        add(BATCH / 'startup_checks/recovery05-observer-candidate' / name,
            'metadata/recovery/recovery05-observer-candidate/' + name,
            role='Zero-network POST-only observer/80KiB profile validation')
    add(ROOT / 'tests/check_gpt52_recovery05_observer.py',
        'metadata/source-code/check_gpt52_recovery05_observer.py',
        role='Offline native Router/SDK/aiohttp reproduction source')
    for folder, names in (
        ('connection-policy-candidate', ('PLAN.json', 'OFFLINE_INTEGRATION.json', 'POLICY_SAFE_EVIDENCE.json')),
        ('connection-observer-candidate', ('UPSTREAM_OBSERVATION_PLAN.json', 'OFFLINE_OBSERVER_CHECKS.json')),
    ):
        for name in names:
            add(BATCH / 'startup_checks' / folder / name,
                'metadata/recovery/' + folder + '/' + name, role='Zero-network policy/observer validation; not an actual provider request')
    for name in ('check_gpt52_connection_policy.py', 'check_gpt52_probe_connection_observer.py', 'check_gpt52_connection_revalidator_offline.py'):
        add(BATCH / 'startup_checks' / name, 'metadata/source-code/' + name, role='Offline diagnostic reproduction source')
    for dirname, allowed in {
        'before-connection900-recovery': {'PROVIDER_TIMEOUT_CONFIG.json', 'AUDIT.json', 'plan.json',
            'RUNTIME_CANARY_reserves-at-risk-calc.json', 'MANIFEST.json', 'PROVIDER_PREFLIGHT.json',
            'AGENT_PREFLIGHT_reserves-at-risk-calc.json', 'status.json', 'run_generalization_xhigh.py'},
        'before-proxy-alias-validator-fix': {'plan.json', 'RUNTIME_CANARY_reserves-at-risk-calc.json',
            'test_generalization_xhigh_probe_failclosed.py', 'MANIFEST.json', 'PROVIDER_PREFLIGHT.json',
            'run_generalization_xhigh.py'},
    }.items():
        directory = BATCH / 'startup_checks' / dirname
        if directory.exists():
            assert all(p.is_file() and p.name in allowed for p in directory.iterdir()), 'Unexpected protocol snapshot payload'
        for name in sorted(allowed):
            add(directory / name, 'metadata/recovery/protocol-history/' + dirname + '/' + name,
                role='historical execution identity, not a current model trial')
    for dirname in ('streaming-diagnostic', 'streaming-diagnostic-hy2-96aad-pair01'):
        # Conclusions only: failed/capped diagnostic bodies remain local.
        for name in ('INDEPENDENT_RESULT_REVIEW.json', 'SUMMARY.json', 'PRIMARY_CODE_REVIEW.json'):
            add(BATCH / 'startup_checks' / dirname / name,
                'metadata/recovery/diagnostic-conclusions/' + dirname + '/' + name,
                role='diagnostic conclusion only; original SSE bodies not exported')
    # Recovery03 is fixed historical evidence, even after canonical switches.
    historical = BATCH / 'provider_probes/native-d8d8d586f5b7'
    historical_base = 'metadata/recovery/native-provider/native-d8d8d586f5b7'
    for name, target in (('PROVIDER_PREFLIGHT.json', 'PROVIDER_PREFLIGHT.original.json'),
                         ('llm_trajectory.parsed.sanitized.json', 'llm_trajectory.parsed.sanitized.json'),
                         ('OFFLINE_ALIAS_REVALIDATION.json', 'OFFLINE_ALIAS_REVALIDATION.json'),
                         ('INDEPENDENT_ALIAS_REVALIDATION.json', 'INDEPENDENT_ALIAS_REVALIDATION.json')):
        add(historical / name, historical_base + '/' + target, role='Historical4e8-to8cd alias validation; not current probe or formal trial')
    historical_certificate = historical / 'OFFLINE_ALIAS_REVALIDATION.json'
    if historical_certificate.exists():
        old = load(historical_certificate)
        assert old['passed'] and old['real_model_requests'] == 0
        assert sha((historical / 'PROVIDER_PREFLIGHT.json').read_bytes()) == old['original_false_report_sha256']
        assert sha((historical / 'llm_trajectory.parsed.sanitized.json').read_bytes()) == old['parsed_trajectory_sha256']
        assert sha((BATCH / 'startup_checks/before-connection900-recovery/PROVIDER_TIMEOUT_CONFIG.json').read_bytes()) == old['native_model_mapping_sha256']
    add_probe_logs(historical, historical_base, expected_index_sha256=old['gateway_log_index_sha256'] if historical_certificate.exists() else None)
    historical_provider_identities = {}
    def add_provider_evidence(provider_file, destination, *, protocol_file=None):
        add(provider_file, destination, role='provider validation with truthful executed/validator identities')
        identity = {}
        if provider_file.exists():
            provider = load(provider_file)
            assert provider.get('passed') is True and provider.get('functional_reply_gate') is True
            assert provider.get('actual_trajectory_gate') is True and provider.get('gateway_logs_retained') is True
            identity = {'executed_controller_sha256': provider['controller_sha256'],
                                 'validation_controller_sha256': provider.get('validation_controller_sha256', provider['controller_sha256']),
                                 'derived_report': provider.get('derived_report', False),
                                 'canonical_report_sha256': sha(provider_file.read_bytes())}
            probe = safe_local(Path(provider['directory']), BATCH / 'provider_probes')
            base = 'metadata/recovery/native-provider/' + probe.name
            add(probe / 'PROVIDER_PREFLIGHT.json', base + '/PROVIDER_PREFLIGHT.original.json', role='original probe judgment, never overwritten')
            parsed = probe / 'llm_trajectory.parsed.sanitized.json'
            add(parsed, base + '/' + parsed.name, role='healthy two-protocol synthetic provider trace; not one of nine trials')
            if parsed.exists():
                assert sha(parsed.read_bytes()) == provider['parsed_provider_trajectory_sha256']
            if provider.get('derived_report'):
                body_correlation = Path(provider['offline_revalidation_file']).name == 'OFFLINE_CONNECTION_REVALIDATION.json'
                certificate_root = BATCH / 'startup_checks/connection-probe-offline-revalidation-20261219' if body_correlation else probe
                certificate = safe_local(Path(provider['offline_revalidation_file']), certificate_root)
                assert sha(certificate.read_bytes()) == provider['offline_revalidation_sha256']
                certified = load(certificate)
                assert certified['passed'] and certified['real_model_requests'] == 0
                assert certified['execution_controller_sha256'] == provider['controller_sha256']
                assert certified['validation_controller_sha256'] == provider['validation_controller_sha256']
                assert certified['parsed_trajectory_sha256'] == provider['parsed_provider_trajectory_sha256']
                assert sha((probe / 'PROVIDER_PREFLIGHT.json').read_bytes()) == certified['original_false_report_sha256']
                add(certificate, base + '/' + certificate.name, role='offline-only certificate; no new model request')
                if body_correlation:
                    assert probe == BATCH / 'provider_probes/native-04cf6df97014'
                    assert provider['upstream_connection_gate'] is True and provider['canonical_adoption_approved'] is True
                    assert certified['actual_client_connection_lifecycle_observed'] is True
                    assert certified['body_correlated_model_sends'] == certified['setup_consistent_method_unknown_events'] == 2
                    assert certified['original_total_aiohttp_observations'] == 4
                    assert certified['setup_method_was_not_recorded_and_is_not_retroactively_claimed'] is True
                    assert certified['revalidation_script_sha256'] == sha((ROOT / 'scripts/revalidate_gpt52_connection_probe.py').read_bytes())
                    assert provider['revalidation_script_sha256'] == certified['revalidation_script_sha256']
                    adoption_file = safe_local(Path(provider['root_canonical_adoption_record']), BATCH / 'startup_checks')
                    assert adoption_file == BATCH / 'startup_checks/A04_OFFLINE_PROVIDER_ROOT_ADOPTION.json'
                    adoption = load(adoption_file)
                    assert adoption['root_adopted'] and adoption['new_model_requests'] == 0
                    assert adoption['canonical_provider_sha256'] == sha(provider_file.read_bytes())
                    assert adoption['certificate_sha256'] == sha(certificate.read_bytes())
                    assert adoption['parser_sha256'] == certified['revalidation_script_sha256']
                    assert adoption['controller_sha256'] == certified['execution_controller_sha256']
                    assert adoption['plan_sha256'] == certified['source_plan_sha256']
                    candidate_file = certificate_root / 'PROVIDER_PREFLIGHT.derived.candidate.json'
                    assert sha(candidate_file.read_bytes()) == adoption['candidate_sha256']
                    authority_removed = dict(provider)
                    authority_removed.pop('root_canonical_adoption_record')
                    authority_removed['canonical_adoption_approved'] = False
                    assert authority_removed == load(candidate_file), 'Only root authority metadata may differ from reviewed candidate'
                    add(candidate_file, base + '/' + candidate_file.name, role='Reviewed body-correlation candidate before root authority-only adoption')
                    for rel, digest in certified['original_12_files_sha256'].items():
                        assert sha(safe_local(probe / rel, probe).read_bytes()) == digest
                    for name in ('PRE_SHUTDOWN_EVENTS.jsonl', 'UPSTREAM_CONNECTION_EVENTS.jsonl', 'PRE_SHUTDOWN_REVIEW.json'):
                        add(probe / 'upstream-connection' / name, base + '/upstream-connection/' + name,
                            role='Safe upstream header/hash/lifecycle metadata; setup method was not recorded')
                    assert sha((probe / 'upstream-connection/PRE_SHUTDOWN_EVENTS.jsonl').read_bytes()) == certified['immutable_pre_shutdown_journal_sha256']
                    assert sha((probe / 'upstream-connection/PRE_SHUTDOWN_REVIEW.json').read_bytes()) == certified['original_pre_shutdown_review_sha256']
                    construction = probe / 'INDEPENDENT_PROXY_CONSTRUCTION_REVIEW.json'
                    assert sha(construction.read_bytes()) == certified['independent_proxy_construction_review_sha256']
                    add(construction, base + '/' + construction.name, role='Independent offline construction check; historical extra methods remain unknown')
                    identity.update(revalidation_kind='offline-sdk-body-correlation', original_aiohttp_observations=4,
                        selected_model_transport_sends=2, setup_consistent_method_unknown_events=2,
                        long_wait_fix_proven=False, parser_sha256=certified['revalidation_script_sha256'])
                else:
                    identity['revalidation_kind'] = 'historical-offline-alias-validation'
            if provider.get('diagnostic_profile') == 'recovery05-short-chat-large-responses-80k':
                assert provider['upstream_connection_gate'] is True and provider['large_wire_and_post_scope_gate'] is True
                protocol_file = protocol_file or BATCH / 'plan.json'
                plan = load(protocol_file)
                assert provider['controller_sha256'] == plan['controller_sha256']
                assert provider['network_environment'] == plan['network_environment']
                if not plan.get('recovery06'):
                    assert provider['network_environment']['host_proxy'] == 'http://127.0.0.1:54150'
                else:
                    assert provider['prebody_recovery_gate']['passed'] is True
                    assert provider['prebody_recovery_gate']['model_sends'] == 2
                assert not provider.get('derived_report')
                assert sha((probe / 'PROVIDER_PREFLIGHT.json').read_bytes()) == sha(provider_file.read_bytes())
                observation = load(probe / 'upstream-connection/PRE_SHUTDOWN_REVIEW.json')
                assert observation == provider['upstream_connection_observation']
                assert observation['actual_client_connection_lifecycle_observed'] is True
                assert observation['child_installation_identity_matches'] is True
                assert observation['child_source_sha256'] == plan['provider_diagnostic_observer']['child_helper_sha256']
                child = ROOT / plan['provider_diagnostic_observer']['child_helper_path']
                assert child == ROOT / 'scripts/gpt52_probe_connection_observer_v2.py'
                assert sha(child.read_bytes()) == observation['child_source_sha256']
                journal = probe / 'upstream-connection/PRE_SHUTDOWN_EVENTS.jsonl'
                assert sha(journal.read_bytes()) == observation['journal_sha256']
                events = [json.loads(line) for line in journal.read_text().splitlines()]
                prepared = [e for e in events if e['kind'] == 'sdk_prepared']
                sent = [e for e in events if e['kind'] == 'aiohttp_outbound']
                assert len(prepared) == len(sent) == 2
                assert all(e.get('method') == 'POST' for e in prepared + sent)
                for p in prepared:
                    matches = [e for e in sent if e['request_id'] == p['request_id']]
                    assert len(matches) == 1
                    assert matches[0]['body_sha256'] == p['body_sha256'] and matches[0]['body_bytes'] == p['body_bytes']
                assert prepared[1]['body_bytes'] > 65536
                for name in ('PRE_SHUTDOWN_EVENTS.jsonl', 'UPSTREAM_CONNECTION_EVENTS.jsonl', 'PRE_SHUTDOWN_REVIEW.json'):
                    add(probe / 'upstream-connection' / name, base + '/upstream-connection/' + name,
                        role='Actual recovery05 POST-only metadata; pre-stop lifecycle and80KiB synthetic transport evidence')
                final_file = BATCH / 'RECOVERY05_PROVIDER_CANARY_FINAL_REVIEW.json'
                if final_file.exists() and not plan.get('recovery06'):
                    final = load(final_file)
                    assert final['preflight_review_complete'] is True and final['ready_for_formal_execution'] is True
                    assert final['blocking_findings'] == []
                    assert final['reviewed_provider_preflight_sha256'] == sha(provider_file.read_bytes())
                    assert final['reviewed_plan_sha256'] == sha(protocol_file.read_bytes())
                    assert final['root_two_call_approval_sha256'] == sha((BATCH / 'startup_checks/RECOVERY05_ROOT_ROUTE_AND_TWO_CALL_APPROVAL.json').read_bytes())
                    assert final['reviewed_canary_compatibility_certificate_sha256'] == sha((BATCH / 'startup_checks/RECOVERY05_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE.json').read_bytes())
                    for rel, digest in final['actual_probe_source_files_sha256'].items():
                        assert sha(safe_local(probe / rel, probe).read_bytes()) == digest
                    assert final['reviewed_diagnostic_source_sha256']['gpt52_probe_connection_observer_v2.py'] == sha(child.read_bytes())
                    assert final['reviewed_diagnostic_source_sha256']['gpt52_probe_observer_runtime.py'] == sha((ROOT / 'scripts/gpt52_probe_observer_runtime.py').read_bytes())
                    assert final['reviewed_diagnostic_source_sha256']['gpt52_recovery05_probe_profiles.py'] == sha((ROOT / 'scripts/gpt52_recovery05_probe_profiles.py').read_bytes())
                identity.update(revalidation_kind='native-post-short-large-diagnostic',
                                selected_model_transport_sends=2, large_wire_bytes=prepared[1]['body_bytes'],
                                installed_child_source_sha256=observation['child_source_sha256'],
                                runtime_child_file_independently_archived=False, long_wait_fix_proven=False)
            add(probe / 'INDEPENDENT_ALIAS_REVALIDATION.json', base + '/INDEPENDENT_ALIAS_REVALIDATION.json', required=False)
            indexpath = probe / 'gateway-logs/GATEWAY_LOG_RETENTION.json'
            if indexpath.exists():
                if provider.get('derived_report'):
                    assert sha(indexpath.read_bytes()) == certified['gateway_log_index_sha256']
                    assert sha((BATCH / 'PROVIDER_TIMEOUT_CONFIG.json').read_bytes()) == certified['native_model_mapping_sha256']
            add_probe_logs(probe, base)
        return identity

    snapshot = BATCH / 'startup_checks/before-recovery05-integration'
    if snapshot.exists():
        registry = load(snapshot / 'MANIFEST.json')
        allowed = {'plan.json', 'status.json', 'AUDIT.json', 'AGENT_PREFLIGHT_reserves-at-risk-calc.json',
                   'PROVIDER_PREFLIGHT.json', 'RUNTIME_CANARY_reserves-at-risk-calc.json',
                   'run_generalization_xhigh.py', 'generalization_resources.py',
                   'check_generalization_xhigh_runtime.py', 'tatu_network.py', 'gpt52_gateway_timeout.py',
                   'gateway_log_retention_candidate.py', 'gpt52_gateway_connection_policy.py',
                   'gpt52_probe_observer_runtime.py', 'gpt52_probe_connection_observer.py'}
        assert set(registry['files']) == allowed
        assert {p.name for p in snapshot.iterdir()} == allowed | {'MANIFEST.json'}, 'Unexpected recovery04 snapshot payload'
        for name in sorted(allowed):
            source = safe_local(snapshot / name, snapshot)
            assert sha(source.read_bytes()) == registry['files'][name]['sha256'], 'Historical recovery04 snapshot changed'
            if name != 'PROVIDER_PREFLIGHT.json':
                add(source, 'metadata/recovery/protocol-history/before-recovery05-integration/' + name,
                    role='Archived actual recovery04 145/52ef identity; never replaced by current canonical')
        add(snapshot / 'MANIFEST.json', 'metadata/recovery/protocol-history/before-recovery05-integration/MANIFEST.json')
        assert sha((snapshot / 'plan.json').read_bytes()) == '52ef862e2253058f0858be62fe829a61da5988969a20ddc4c4ca424f5196980d'
        assert sha((snapshot / 'run_generalization_xhigh.py').read_bytes()) == '145dd112305c713733a9f97b5191d8f5f7666e9594a34c848a0b5a03c255f911'
        assert sha((snapshot / 'PROVIDER_PREFLIGHT.json').read_bytes()) == '401d479c83eb535fdf71b53048be0aab23a8d7977de5723aff88d5c5dc91cbf6'
        if task == 'reserves-at-risk-calc':
            old_reuse = load(BATCH / 'startup_checks/A04_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE_v2.json')
            old_canary = load(snapshot / 'RUNTIME_CANARY_reserves-at-risk-calc.json')
            assert old_reuse['original_report_sha256'] == sha((snapshot / 'RUNTIME_CANARY_reserves-at-risk-calc.json').read_bytes())
            assert old_reuse['execution_controller_sha256'] == old_canary['controller_sha256']
            assert old_reuse['validation_controller_sha256'] == load(snapshot / 'plan.json')['controller_sha256']
            assert old_reuse['script_sha256'] == sha((ROOT / 'scripts/certify_generalization_canary_reuse.py').read_bytes())
        historical_provider_identities['recovery04'] = add_provider_evidence(snapshot / 'PROVIDER_PREFLIGHT.json',
            'metadata/recovery/protocol-history/before-recovery05-integration/PROVIDER_PREFLIGHT.json')
    snapshot06 = BATCH / 'startup_checks/before-recovery06-integration'
    if load(BATCH / 'plan.json').get('recovery06'):
        registry = load(snapshot06 / 'MANIFEST.json')
        assert sha((snapshot06 / 'plan.json').read_bytes()) == 'b9f148785d5f4505ca24b03f2109560920ee3b96c8288ba220d970c9b01b37ce'
        assert sha((snapshot06 / 'run_generalization_xhigh.py').read_bytes()) == '39374e968cf0379bb8313e5ed429f2a4439bb8380f085cee781765f0b4354735'
        assert sha((snapshot06 / 'PROVIDER_PREFLIGHT.json').read_bytes()) == '2ec5fb6ed87d82f7d224fcc94ab4f3f575b582959494f738c380e318638e312e'
        assert {p.name for p in snapshot06.iterdir()} == set(registry['files']) | {'MANIFEST.json'}
        for name, record in registry['files'].items():
            assert name in {'run_generalization_xhigh.py', 'generalization_resources.py', 'check_generalization_xhigh_runtime.py',
                'tatu_network.py', 'gpt52_gateway_timeout.py', 'gateway_log_retention_candidate.py',
                'gpt52_gateway_connection_policy.py', 'gpt52_probe_observer_runtime.py', 'gpt52_probe_connection_observer.py',
                'gpt52_probe_connection_observer_v2.py', 'gpt52_recovery05_probe_profiles.py', 'gpt52_frozen_agent_install.py',
                'gpt52_prebody_connect_retry_candidate.py', 'gpt52_prebody_injection_runtime_candidate.py', 'plan.json',
                'status.json', 'AUDIT.json', 'AGENT_PREFLIGHT_reserves-at-risk-calc.json', 'AGENT_PREFLIGHT_flink-query.json',
                'PROVIDER_PREFLIGHT.json', 'RUNTIME_CANARY_reserves-at-risk-calc.json'}
            assert sha(safe_local(snapshot06 / name, snapshot06).read_bytes()) == record['sha256']
            if name != 'PROVIDER_PREFLIGHT.json':
                add(snapshot06 / name, 'metadata/recovery/protocol-history/before-recovery06-integration/' + name,
                    role='Archived actual recovery05 39374/b9/2ec identity; not the new canonical')
        add(snapshot06 / 'MANIFEST.json', 'metadata/recovery/protocol-history/before-recovery06-integration/MANIFEST.json')
        historical_provider_identities['recovery05'] = add_provider_evidence(snapshot06 / 'PROVIDER_PREFLIGHT.json',
            'metadata/recovery/protocol-history/before-recovery06-integration/PROVIDER_PREFLIGHT.json', protocol_file=snapshot06 / 'plan.json')
    current_provider = load(BATCH / 'PROVIDER_PREFLIGHT.json')
    if current_provider.get('provider_profile') == 'single-native-Azure-forced-function-80k-v1':
        history08 = BATCH / 'startup_checks/attempt08-preparation/history'
        historical_provider_identities['recovery06'] = add_provider_evidence(history08 / 'PROVIDER_PREFLIGHT.json',
            'metadata/recovery/protocol-history/attempt08-preparation/history/PROVIDER_PREFLIGHT.json',
            protocol_file=history08 / 'plan.json')
        add(BATCH / 'PROVIDER_PREFLIGHT.json', 'metadata/PROVIDER_PREFLIGHT.json', role='Current controlled Azure single-function provider compatibility wrapper')
        provider_identity = {'executed_controller_sha256': current_provider['controller_sha256'],
            'validation_controller_sha256': current_provider['validation_controller_sha256'],
            'execution_driver_sha256': current_provider['execution_driver_sha256'],
            'execution_plan_sha256': current_provider['execution_plan_sha256'],
            'validation_plan_sha256': current_provider['validation_plan_sha256'],
            'derived_report': True, 'revalidation_kind': 'controlled-Azure-single-function-actual-proof-compatibility',
            'canonical_report_sha256': sha((BATCH / 'PROVIDER_PREFLIGHT.json').read_bytes()),
            'selected_model_transport_sends': 1, 'large_wire_bytes': 82543,
            'requested_backend': 'AZUREOPENAI-default', 'long_wait_fix_proven': False}
    elif snapshot.exists() and load(BATCH / 'PROVIDER_PREFLIGHT.json').get('directory') == load(snapshot / 'PROVIDER_PREFLIGHT.json').get('directory'):
        add(BATCH / 'PROVIDER_PREFLIGHT.json', 'metadata/PROVIDER_PREFLIGHT.json', role='current provider entry; archived chain remains separately indexed')
        provider_identity = dict(historical_provider_identities['recovery04'])
        provider_identity['canonical_report_sha256'] = sha((BATCH / 'PROVIDER_PREFLIGHT.json').read_bytes())
    else:
        provider_identity = add_provider_evidence(BATCH / 'PROVIDER_PREFLIGHT.json', 'metadata/PROVIDER_PREFLIGHT.json')
    if load(BATCH / 'plan.json').get('recovery06'):
        extra = recovery06_metadata_plan(task)
        for entry in extra['files']:
            if not any(e['source'] == entry['source'] and e['destination'] == entry['destination'] for e in entries):
                add(ROOT / entry['source'], entry['destination'], role=entry['role'])
        missing.extend(extra['missing_required_sources'])
    if load(BATCH / 'plan.json').get('provider_route'):
        extra08 = recovery08_metadata_plan(task)
        for entry in extra08['files']:
            if not any(e['source'] == entry['source'] and e['destination'] == entry['destination'] for e in entries):
                add(ROOT / entry['source'], entry['destination'], role=entry['role'])
        missing.extend(extra08['missing_required_sources'])
    if load(BATCH / 'plan.json').get('recovery09'):
        extra09 = recovery09_metadata_plan(task)
        for entry in extra09['files']:
            add(ROOT / entry['source'], entry['destination'], role=entry['role'])
        missing.extend(extra09['missing_required_sources'])
    return {'task': task, 'files': entries, 'missing_required_sources': missing,
            'ready': not missing, 'package_created': False,
            'provider_identity': provider_identity, 'historical_provider_identities': historical_provider_identities,
            'excluded_payloads': ['.local private gateway vault and node/config/key files',
                                  'quarantined partial raw trials', 'failed or capped synthetic SSE diagnostic bodies'],
            'source_json_path_policy': 'Original JSON paths are local-source provenance, not remote links; use generated package INDEX/README.'}


def recovery06_metadata_plan(task):
    """Explicit R06 controls and independently indexed safe evidence; no latest glob."""
    files, missing = [], []
    stable = ROOT / 'experiments/stable-runtime-20261219/frozen-agent-install'
    network_repair = ROOT / 'experiments/stable-runtime-20261219/docker-network-pool-recovery'
    def add(path, destination, role):
        path = safe_local(path)
        assert (path.is_relative_to(BATCH / 'startup_checks') or path.is_relative_to(ROOT / 'scripts')
                or path.is_relative_to(stable) or path.is_relative_to(BATCH / 'provider_probes')
                or path.is_relative_to(network_repair)
                or path in (BATCH / 'plan.json', BATCH / 'PROVIDER_PREFLIGHT.json', BATCH / 'A07_PROVIDER_CANARY_FINAL_REVIEW.json'))
        rel = path.relative_to(ROOT).as_posix()
        assert '.local' not in Path(rel).parts and not path.name.startswith('.env')
        assert path.name not in ('config.yaml', 'runtime.json', 'run.log')
        if not path.is_file(): missing.append(rel); return
        entry = {'source': rel, 'destination': destination, 'source_sha256': sha(path.read_bytes()), 'role': role}
        prior = next((r for r in files if r['destination'] == destination), None)
        if prior: assert prior == entry
        else: files.append(entry)
    def indexed_review(name, field, *, allowed_roots):
        path = BATCH / 'startup_checks' / name
        add(path, 'metadata/recovery/recovery06/reviews/' + name, 'Independent R06 evidence review; no formal score')
        if not path.exists(): return
        review = load(path)
        assert review.get('actual_evidence_review_passed') is True or review.get('actual_dual_diagnostic_review_passed') is True
        for rel, digest in review[field].items():
            source = safe_local(ROOT / rel)
            archived_plan = (source == BATCH / 'plan.json'
                and digest == 'b1a745e24b48e743f74a0b5efa3daf6e585a61ab9ef1ac23b2f317bc34a36452'
                and sha(source.read_bytes()) != digest)
            if archived_plan:
                source = safe_local(BATCH / 'startup_checks/before-attempt07-network-pool-recovery/plan.json')
            archived_provider = (source == BATCH / 'PROVIDER_PREFLIGHT.json'
                and digest == '9086407aa5a78a694adc3b8da685d4fdf77a95b09e806ba7b5c8b4366e00e9b4'
                and sha(source.read_bytes()) != digest)
            if archived_provider:
                source = safe_local(BATCH / 'startup_checks/attempt08-preparation/history/PROVIDER_PREFLIGHT.json')
            elif not archived_plan:
                assert any(source.is_relative_to(root) for root in allowed_roots), 'Review source outside explicit safe roots'
            assert sha(source.read_bytes()) == digest, 'Independently reviewed R06 source changed'
            add(source, 'metadata/recovery/recovery06/evidence/' + rel,
                'Archived actual R06 execution plan b1; current canonical plan is separately in metadata/plan.json' if archived_plan
                else 'Archived R06 original two-protocol provider9086; current Azure provider is separately in metadata/PROVIDER_PREFLIGHT.json' if archived_provider
                else 'Explicitly hash-indexed safe R06 evidence; not a formal model trial')
    for name in ('gpt52_frozen_agent_install.py', 'gpt52_prebody_connect_retry_candidate.py',
                 'gpt52_prebody_injection_runtime_candidate.py', 'probe_prebody_connection_recovery.py',
                 'probe_injected_prebody_recovery.py', 'probe_native_long_synthetic.py', 'native_long_cap_observer.py'):
        add(ROOT / 'scripts' / name, 'metadata/source-code/' + name, 'R06 executed setup/diagnostic source; no automatic execution')
    protocol_file = (BATCH / 'startup_checks/attempt08-preparation/history/plan.json'
                     if load(BATCH / 'plan.json').get('provider_route') else BATCH / 'plan.json')
    historical_provider_file = (BATCH / 'startup_checks/attempt08-preparation/history/PROVIDER_PREFLIGHT.json'
                                if load(BATCH / 'plan.json').get('provider_route') else BATCH / 'PROVIDER_PREFLIGHT.json')
    plan = load(protocol_file)
    assert not load(BATCH / 'plan.json').get('provider_route') or sha(protocol_file.read_bytes()) == '27a54b285a00b0871474729716d60b81611fa6be63a21227f5557edc3675b40c'
    selected = next(s for s in plan['tasks']['reserves-at-risk-calc']['slots'] if s['split'] == 'group_01' and s['trial'] == 2)
    if selected.get('attempt', 1) >= 7:
        snapshot = BATCH / 'startup_checks/before-attempt07-network-pool-recovery'
        snapshot_manifest = load(snapshot / 'MANIFEST.json')
        allowed = {'plan.json', 'status.json', 'AUDIT.json', 'AGENT_PREFLIGHT_reserves-at-risk-calc.json',
            'RECOVERY06_PROVIDER_CANARY_FINAL_REVIEW.json', 'RECOVERY06_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE.json'}
        assert set(snapshot_manifest['files_sha256']) == allowed
        assert {p.name for p in snapshot.iterdir()} == allowed | {'MANIFEST.json'}
        assert snapshot_manifest['files_sha256']['plan.json'] == 'b1a745e24b48e743f74a0b5efa3daf6e585a61ab9ef1ac23b2f317bc34a36452'
        for name, digest in snapshot_manifest['files_sha256'].items():
            assert sha((snapshot / name).read_bytes()) == digest
            add(snapshot / name, 'metadata/recovery/protocol-history/before-attempt07-network-pool-recovery/' + name,
                'Actual pre-A07 R06 plan/status/review; never relabelled as current execution')
        add(snapshot / 'MANIFEST.json', 'metadata/recovery/protocol-history/before-attempt07-network-pool-recovery/MANIFEST.json', 'Pre-A07 historical snapshot SHA ledger')
        add(BATCH / 'startup_checks/A07_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE.json',
            'metadata/recovery/recovery06/reviews/A07_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE.json',
            'Zero-model A07 canary reuse certificate; original execution identity retained')
        final_path = BATCH / 'A07_PROVIDER_CANARY_FINAL_REVIEW.json'
        add(final_path, 'metadata/recovery/recovery06/reviews/A07_PROVIDER_CANARY_FINAL_REVIEW.json',
            'A07 independent start approval; historical R06 command string retained verbatim, current launch is separate')
        assert sha(final_path.read_bytes()) == 'a95ec05477d7c1611e7e27b8f30222a6cb980d2e9648adc91e4e66377f53df90'
        final = load(final_path)
        assert final['ready_for_formal_execution'] is True
        assert final['reviewed_plan_sha256'] == sha(protocol_file.read_bytes())
        assert final['reviewed_provider_preflight_sha256'] == sha(historical_provider_file.read_bytes())
        terminal_name = Path(final['a06_terminal_review'])
        terminal = safe_local(BATCH / terminal_name if not terminal_name.is_absolute()
                              and terminal_name.parts[0] == 'startup_checks' else terminal_name, BATCH / 'startup_checks')
        assert sha(terminal.read_bytes()) == final['a06_terminal_review_sha256']
        add(terminal, 'metadata/recovery/recovery06/reviews/' + terminal.name,
            'Attempt06 Docker pre-model failure attribution; score and model call absent')
        launch = BATCH / 'startup_checks/A07_ROOT_FORMAL_LAUNCH_APPROVAL.json'
        assert sha(launch.read_bytes()) == 'ac0e4c9059fc4f546e929740495e4aa396f4d49b14b96fba0aca1fdd958ca314'
        add(launch, 'metadata/recovery/recovery06/reviews/A07_ROOT_FORMAL_LAUNCH_APPROVAL.json',
            'Actual A07 launch command/log identity; original R06 review text not rewritten')
        for name in ('BEFORE_NETWORK_INVENTORY.json', 'AFTER_FIRST_CLEANUP_HALT_STATE.json', 'INDEPENDENT_ACTUAL_REPAIR_REVIEW.json',
                     'REAL_NETWORK_CREATE_DELETE_PROOF.json', 'PROPOSED_STOPPED_REFERENCE_DETACH_INDEPENDENT_REVIEW.json',
                     'INDEPENDENT_POST_REPAIR_OBSERVATION.json', 'ROOT_SCOPED_CLEANUP_PLAN_V2.json', 'SCOPED_CLEANUP_RESULT.json',
                     'SCOPED_CONTAINER_REFERENCE_CHECK.json', 'FIRST_STOPPED_CANARY_DETACH_RESULT.json',
                     'ROOT_SCOPED_CLEANUP_PLAN.json', 'BEFORE_STOPPED_CONTAINER_NETWORK_STATE.json'):
            add(network_repair / name, 'metadata/recovery/recovery06/docker-network-pool-recovery/' + name,
                'Scoped stopped-network reference repair preserving containers; real create/delete control; zero model calls')
        assert sha((network_repair / 'INDEPENDENT_ACTUAL_REPAIR_REVIEW.json').read_bytes()) == '0f5476b5e6dfd8c3e6746b378a62e384d92acc883efdaa6fe19556f5fa5fd5c8'
        repair = load(network_repair / 'INDEPENDENT_ACTUAL_REPAIR_REVIEW.json')
        assert repair['repair_verified'] is True and repair['create_delete_capability_proof_verified'] is True
        for name, digest in repair['source_files_sha256'].items():
            assert name == Path(name).name
            assert sha(safe_local(network_repair / name, network_repair).read_bytes()) == digest
    for field, path in (('child_helper_sha256', ROOT / 'scripts/gpt52_prebody_connect_retry_candidate.py'),
                        ('parent_helper_sha256', ROOT / 'scripts/gpt52_prebody_injection_runtime_candidate.py')):
        assert sha(path.read_bytes()) == plan['prebody_connection_recovery'][field]
    assert sha((ROOT / 'scripts/gpt52_frozen_agent_install.py').read_bytes()) == plan['frozen_agent_install']['helper_sha256']
    for rel in ('R1_CONSTRAINTS_CANDIDATE.json', 'ROOT_CODE_REVIEW.json', 'ROOT_INSTALL_ONLY_CANARY_APPROVAL.json',
                'run_install_canary.py', 'canaries/install-r01/REPORT.json', 'canaries/install-r01/INDEPENDENT_INSTALL_AUDIT.json',
                'canaries/install-r01/install-only-rollout/agent/FROZEN_AGENT_INSTALL.json'):
        add(stable / rel, 'metadata/recovery/recovery06/frozen-install/' + rel, 'Exact171 frozen installation evidence; model/grade calls zero')
    assert sha((stable / 'R1_CONSTRAINTS_CANDIDATE.json').read_bytes()) == plan['frozen_agent_install']['manifest_sha256']
    assert sha((stable / 'canaries/install-r01/REPORT.json').read_bytes()) == plan['frozen_agent_install']['real_install_only_report_sha256']
    assert sha((stable / 'canaries/install-r01/INDEPENDENT_INSTALL_AUDIT.json').read_bytes()) == plan['frozen_agent_install']['independent_install_only_audit_sha256']
    install = load(stable / 'canaries/install-r01/REPORT.json')
    assert install['passed'] is True and install['actual_packages'] == 171 and install['model_calls'] == 0
    for name in ('RECOVERY06_CONTROLLER_INDEPENDENT_CODE_REVIEW_7b80.json', 'RECOVERY06_ROOT_ROUTE_AND_TWO_CALL_APPROVAL.json',
                 'RECOVERY06_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE.json', 'RECOVERY06_PREBODY_CONNECTION_ONLY_ROOT_APPROVAL.json',
                 'RECOVERY06_ARTIFICIAL_PREBODY_RECOVERY_ROOT_APPROVAL.json', 'RECOVERY06_ACTUAL_COLD_TLS_INDEPENDENT_REVIEW.json',
                 'RECOVERY06_SINGLE_LONG_LOCAL_OBSERVER_FAILURE_INDEPENDENT_REVIEW.json', 'RECOVERY06_SINGLE_LONG_REQUEST_ROOT_APPROVAL.json',
                 'RECOVERY06_SINGLE_LONG_REQUEST_ATTEMPT02_ROOT_APPROVAL.json'):
        add(BATCH / 'startup_checks' / name, 'metadata/recovery/recovery06/reviews/' + name, 'Historical R06 diagnosis/approval, not automatic formal approval')
    for directory, names in {
        'prebody-connect-recovery-candidate': ('PLAN.json', 'SOURCE_PROOF.json', 'INDEPENDENT_FINAL_CODE_REVIEW_6b73.json', 'PARENT_INDEPENDENT_CODE_REVIEW_3c1b.json'),
        'prebody-injection-runtime-candidate': ('PLAN.json', 'OFFLINE_SELF_CHECK.json'),
        'native-long-synthetic-candidate': ('PLAN.json', 'SELF_CHECK.json', 'NATIVE_BUILD_SELF_CHECK.json',
            'INDEPENDENT_CODE_REVIEW_c206_f0e9.json', 'INDEPENDENT_FLOAT_FIX_REVIEW_1c83.json'),
        'native-long-synthetic-candidate/before-native-float-timeout-fix': ('native_long_cap_observer.py', 'PLAN.json', 'SELF_CHECK.json'),
    }.items():
        for name in names:
            add(BATCH / 'startup_checks' / directory / name,
                'metadata/recovery/recovery06/code-reviews/' + directory + '/' + name,
                'Frozen helper/code review; original f0 local failure preserved without failed raw')
    indexed_review('RECOVERY06_PREBODY_CONNECTION_ONLY_ACTUAL_INDEPENDENT_REVIEW.json', 'source_files_sha256',
        allowed_roots=(BATCH / 'startup_checks/recovery06-prebody-connection-only-actual', ROOT / 'scripts',
            BATCH / 'startup_checks/RECOVERY06_PREBODY_CONNECTION_ONLY_ROOT_APPROVAL.json',
            BATCH / 'startup_checks/prebody-connect-recovery-candidate/INDEPENDENT_FINAL_CODE_REVIEW_6b73.json'))
    indexed_review('RECOVERY06_ARTIFICIAL_PREBODY_ACTUAL_INDEPENDENT_REVIEW.json', 'sources_sha256',
        allowed_roots=(BATCH / 'startup_checks/recovery06-artificial-prebody-recovery-actual', ROOT / 'scripts',
            BATCH / 'startup_checks/RECOVERY06_ARTIFICIAL_PREBODY_RECOVERY_ROOT_APPROVAL.json',
            BATCH / 'startup_checks/RECOVERY06_PREBODY_CONNECTION_ONLY_ACTUAL_INDEPENDENT_REVIEW.json'))
    indexed_review('RECOVERY06_ACTUAL_DUAL_PROBE_CANARY_INDEPENDENT_REVIEW.json', 'source_sha256',
        allowed_roots=(BATCH / 'provider_probes/native-171a56810812', BATCH / 'plan.json', BATCH / 'PROVIDER_PREFLIGHT.json',
            BATCH / 'startup_checks/RECOVERY06_EXISTING_CANARY_COMPATIBILITY_CERTIFICATE.json', ROOT / 'scripts'))
    # This separate root registration selects the reviewed long evidence. Never
    # scan provider_probes for a newer or higher-scoring/passing diagnostic.
    marker = BATCH / 'startup_checks/RECOVERY06_LONG_DIAGNOSTIC_PUBLICATION_REGISTRATION.json'
    add(marker, 'metadata/recovery/recovery06/LONG_DIAGNOSTIC_REGISTRATION.json', 'Root-selected long synthetic diagnostic; no score-based selection')
    if marker.exists():
        registration = load(marker)
        assert registration['schema'] == 'native-long-diagnostic-publication-registration-v1'
        assert registration['root_review_complete'] is True and registration['approved_for_context_evidence'] is True
        assert registration['formal_trial'] is False and registration['root_adoption_scope'] == 'single synthetic long diagnostic evidence only'
        directory = safe_local(Path(registration['directory']), BATCH / 'provider_probes')
        assert directory.parent == BATCH / 'provider_probes' and directory.name.startswith('native-long-')
        review = safe_local(Path(registration['independent_review_file']), BATCH / 'startup_checks')
        assert sha(review.read_bytes()) == registration['independent_review_sha256']
        add(review, 'metadata/recovery/recovery06/long-diagnostic/INDEPENDENT_REVIEW.json', 'Independent review selected by root, not inferred from status')
        required = {'RESULT.json', 'front_request.safe.json', 'front_response.body.sanitized.json', 'front_response.metadata.json',
            'llm_trajectory.parsed.sanitized.json', 'single-long-budget/SDK_REQUEST_BUDGET.json', 'single-long-budget/INSTALLED.json',
            'single-long-budget/OBSERVER_SOURCE.py', 'gateway-logs/GATEWAY_LOG_RETENTION.json'}
        required.update('prebody-connect/' + name for name in (
            'BOOTSTRAP_SOURCE.py','EVIDENCE_INDEX.json','EXPECTED_INSTALLATION.json','ORIGINAL_CHILD_SOURCE.py',
            'CHILD_INSTALLED.json','ORIGINAL_PARENT_SOURCE.py','CONNECTION_ATTEMPTS.jsonl'))
        assert required <= set(registration['source_files_sha256'])
        assert {p.relative_to(directory).as_posix() for p in directory.rglob('*') if p.is_file()} == set(registration['source_files_sha256'])
        assert load(directory / 'RESULT.json')['passed'] is True, 'Failed diagnostic raw stays local; root selection never waives healthy export'
        for rel, digest in registration['source_files_sha256'].items():
            name = PurePosixPath(rel)
            assert not name.is_absolute() and '..' not in name.parts
            assert (rel in required or (rel.startswith('prebody-connect/') and name.name in {
                'BOOTSTRAP_SOURCE.py','EVIDENCE_INDEX.json','EXPECTED_INSTALLATION.json','ORIGINAL_CHILD_SOURCE.py',
                'CHILD_INSTALLED.json','ORIGINAL_PARENT_SOURCE.py','CONNECTION_ATTEMPTS.jsonl'}) or
                (rel.startswith('gateway-logs/') and name.name in {'LOG_SNAPSHOT.json','stdout.log','stderr.log'}))
            source = safe_local(directory / rel, directory)
            assert sha(source.read_bytes()) == digest
            add(source, 'metadata/recovery/recovery06/long-diagnostic/' + rel, 'Root-registered safe long diagnostic; no benchmark score or stability guarantee')
    return {'files': files, 'missing_required_sources': missing, 'ready': not missing}


def recovery08_metadata_plan(task):
    """Explicit Azure proof/compatibility lineage; no catalogs, private config or research JS."""
    files, missing = [], []
    def add(path, destination, role):
        path = safe_local(path)
        assert path.is_relative_to(BATCH) or path.is_relative_to(ROOT / 'scripts')
        assert '.local' not in path.relative_to(ROOT).parts and not path.name.startswith('.env')
        assert path.suffix not in ('.js', '.html') and path.name not in ('config.yaml', 'runtime.json', 'run.log')
        assert destination.startswith('metadata/') and '..' not in PurePosixPath(destination).parts
        if not path.is_file(): missing.append(path.relative_to(ROOT).as_posix()); return
        entry = {'source': path.relative_to(ROOT).as_posix(), 'destination': destination,
                 'source_sha256': sha(path.read_bytes()), 'role': role}
        prior = next((r for r in files if r['destination'] == destination), None)
        if prior: assert prior == entry
        else: files.append(entry)
    current_plan = load(BATCH / 'plan.json')
    history09 = BATCH / 'startup_checks/attempt09-preparation/history'
    historical09 = bool(current_plan.get('recovery09'))
    planfile = history09 / 'plan.json' if historical09 else BATCH / 'plan.json'
    provider_file = history09 / 'PROVIDER_PREFLIGHT.json' if historical09 else BATCH / 'PROVIDER_PREFLIGHT.json'
    if historical09:
        assert sha(planfile.read_bytes()) == '10955766ea8926645dfefe5a9f4777aac1a53f7673f025b9a27057e781bb8d3e'
        assert sha(provider_file.read_bytes()) == 'd4b05ec99cfe28c8e3c03fef4a04187a60e108aac4c6d19c3885a5a9271b7749'
    plan, provider = load(planfile), load(provider_file)
    route = plan['provider_route']
    assert route['base_url'] == 'https://maas.tatucloud.com/deployer/AZUREOPENAI-default/v1'
    assert route['requested_backend'] == 'AZUREOPENAI-default' and route['upstream_model'] == 'gpt-5.2'
    assert route['actual_execution_controller_sha256'] == '7b80246b99403aca570fec64036242a0281b1745f014ef481415957eedf7d5c4'
    assert route['actual_execution_driver_sha256'] == 'b751365ea36353a892a5f8f9de1767b8daccda39c07e822f09a447de9c8b8f19'
    assert route['actual_execution_plan_sha256'] == '27a54b285a00b0871474729716d60b81611fa6be63a21227f5557edc3675b40c'
    assert provider['passed'] is provider['root_adopted'] is True
    assert provider['functional_reply_gate'] is provider['actual_trajectory_gate'] is provider['gateway_logs_retained'] is True
    assert provider['prebody_recovery_gate']['passed'] is True and provider['prebody_recovery_gate']['model_sends'] == 1
    assert provider['provider_profile'] == route['actual_profile'] == 'single-native-Azure-forced-function-80k-v1'
    assert provider['functional_reply_kind'] == 'one forced function call, not legacy two OK probes'
    assert provider['backend_route'] == route
    assert provider['validation_controller_sha256'] == plan['controller_sha256'] == sha((ROOT / 'scripts/run_generalization_xhigh.py').read_bytes())
    assert provider['validation_plan_sha256'] == sha(planfile.read_bytes())
    for key, field in (('controller_sha256', 'actual_execution_controller_sha256'),
                       ('execution_driver_sha256', 'actual_execution_driver_sha256'), ('execution_plan_sha256', 'actual_execution_plan_sha256')):
        assert provider[key] == route[field]
    certfile = safe_local(Path(provider['compatibility_certificate_file']), BATCH / 'startup_checks')
    assert certfile == BATCH / 'startup_checks/RECOVERY08_PROVIDER_COMPATIBILITY_CERTIFICATE.json'
    if historical09:
        certfile = safe_local(history09 / certfile.name, history09)
        assert sha(certfile.read_bytes()) == '6d2a0f0e571a5a9abf489639e57a9be9282cb72f7348766ea8c578de69943493'
    assert sha(certfile.read_bytes()) == provider['compatibility_certificate_sha256']
    cert = load(certfile)
    assert cert['schema'] == 'single-Azure-native-provider-compatibility-v1'
    assert cert['passed'] is cert['root_adopted'] is True and cert['real_model_requests'] == 0
    assert cert['backend_route'] == route and cert['validation_plan_sha256'] == provider['validation_plan_sha256']
    assert cert['validation_controller_sha256'] == provider['validation_controller_sha256']
    assert cert['execution_controller_sha256'] == provider['controller_sha256']
    assert cert['execution_driver_sha256'] == provider['execution_driver_sha256'] and cert['execution_plan_sha256'] == provider['execution_plan_sha256']
    add(certfile, 'metadata/recovery/recovery08/RECOVERY08_PROVIDER_COMPATIBILITY_CERTIFICATE.json', 'Offline root-adopted compatibility; actual exec7b/driverb751/plan27, separate validation185/109')
    reviewfile = safe_local(Path(route['actual_review_file']), BATCH / 'startup_checks')
    ledgerfile = safe_local(Path(route['actual_source_ledger_file']), BATCH / 'startup_checks')
    assert sha(reviewfile.read_bytes()) == route['actual_review_sha256'] == cert['actual_review_sha256']
    assert sha(ledgerfile.read_bytes()) == route['actual_source_ledger_sha256'] == cert['actual_source_ledger_sha256']
    review, ledger = load(reviewfile), load(ledgerfile)
    assert review['terminal_evidence_review_passed'] is True and review['controlled_route_functional_diagnostic_passed'] is True
    assert review['blocking_findings'] == [] and review['source_ledger_sha256'] == route['actual_source_ledger_sha256']
    assert review['profile_sha256'] == route['actual_profile_sha256']
    assert ledger['raw_private_vault_included'] is False and ledger['diagnostic_raw_safe_files'] == 23
    for source in (reviewfile, ledgerfile):
        add(source, 'metadata/recovery/recovery08/' + source.name, 'Independent actual one-function native API review and immutable safe-source ledger')
    probe = safe_local(Path(provider['directory']), BATCH / 'provider_probes')
    assert probe == BATCH / 'provider_probes/native-azure-single-d9163038b288'
    indexed_raw = set()
    for rel, digest in ledger['source_files_sha256'].items():
        source = safe_local(ROOT / rel)
        if source.is_relative_to(probe):
            target = source.relative_to(probe).as_posix(); indexed_raw.add(target)
            destination = 'metadata/recovery/recovery08/actual-single-native/' + target
        else:
            assert source in (BATCH / 'startup_checks/RECOVERY08_SINGLE_AZURE_API_ROOT_APPROVAL.json',
                BATCH / 'startup_checks/azure-one-call-approval-consumed/9e7f5ac6f76a5a8a009922256e62c267bbc3747abe50b881690b6abbae0f7d09.json')
            destination = 'metadata/recovery/recovery08/actual-approval/' + source.name
        assert sha(source.read_bytes()) == digest
        add(source, destination, 'Complete independently indexed safe actual Azure diagnostic; not a formal trial')
    assert len(indexed_raw) == 23
    assert indexed_raw == {p.relative_to(probe).as_posix() for p in probe.rglob('*') if p.is_file()}
    result = load(probe / 'RESULT.json')
    assert sha((probe / 'RESULT.json').read_bytes()) == route['actual_result_sha256'] == cert['actual_result_sha256']
    assert result['passed'] is True and result['native_response_model'] == 'gpt-5.2-2025-12-11'
    assert result['native_function_gate'] is True and result['native_front_function_identity_matches'] is True
    assert result['upstream_connection_gate']['sdk_requests'] == result['upstream_connection_gate']['aiohttp_sends'] == 1
    assert result['recovery_terminal_gate']['model_sends'] == 1 and result['gateway_logs_retained'] is True
    # Only this one known execution-controller path is archived after adoption.
    for rel, digest in ledger['approved_source_sha256'].items():
        source = safe_local(ROOT / rel)
        if rel == 'scripts/run_generalization_xhigh.py':
            assert digest == route['actual_execution_controller_sha256']
            source = safe_local(Path(route['execution_controller_archive']), BATCH / 'startup_checks/attempt08-preparation/history')
            assert source == BATCH / 'startup_checks/attempt08-preparation/history/run_generalization_xhigh.py'
        assert source.is_relative_to(ROOT / 'scripts') or source == BATCH / 'startup_checks/attempt08-preparation/history/run_generalization_xhigh.py'
        assert sha(source.read_bytes()) == digest
        add(source, 'metadata/recovery/recovery08/approved-execution-sources/' + rel,
            'Actual diagnostic approved source; original7b archived rather than relabelled as new controller')
    archiveplan = safe_local(Path(route['execution_plan_archive']), BATCH / 'startup_checks/attempt08-preparation/history')
    assert archiveplan == BATCH / 'startup_checks/attempt08-preparation/history/plan.json'
    assert sha(archiveplan.read_bytes()) == route['actual_execution_plan_sha256']
    history = BATCH / 'startup_checks/attempt08-preparation/history'
    manifest = load(history / 'MANIFEST.json')
    assert set(manifest['files_sha256']) == {'run_generalization_xhigh.py','plan.json','status.json','PROVIDER_PREFLIGHT.json',
        'AGENT_PREFLIGHT_reserves-at-risk-calc.json','AUDIT.json','RUNTIME_CANARY_reserves-at-risk-calc.json','A07_PROVIDER_CANARY_FINAL_REVIEW.json'}
    assert {p.name for p in history.iterdir()} == set(manifest['files_sha256']) | {'MANIFEST.json'}
    for name, digest in manifest['files_sha256'].items():
        source = safe_local(history / name, history); assert sha(source.read_bytes()) == digest
        add(source, 'metadata/recovery/protocol-history/attempt08-preparation/history/' + name, 'Original pre-R08 controller7b/plan27 and canonical state; local execution identity retained')
    add(history / 'MANIFEST.json', 'metadata/recovery/protocol-history/attempt08-preparation/history/MANIFEST.json', 'Pre-R08 snapshot ledger')
    snapshot = BATCH / 'startup_checks/before-attempt08-root-adoption'; captured = load(snapshot / 'MANIFEST.json')
    assert set(captured) == {'AUDIT.json','plan.json','PROVIDER_PREFLIGHT.json','AGENT_PREFLIGHT_reserves-at-risk-calc.json','status.json','run_generalization_xhigh.py'}
    assert {p.name for p in snapshot.iterdir()} == set(captured) | {'MANIFEST.json'}
    for name, digest in captured.items():
        source = safe_local(snapshot / name, snapshot); assert sha(source.read_bytes()) == digest
        add(source, 'metadata/recovery/protocol-history/before-attempt08-root-adoption/' + name, 'Immediate pre-adoption canonical snapshot; not a new API run')
    add(snapshot / 'MANIFEST.json', 'metadata/recovery/protocol-history/before-attempt08-root-adoption/MANIFEST.json', 'Immediate pre-adoption SHA ledger')
    for name in ('gpt52_azure_route_candidate.py','gpt52_prebody_connect_retry_azure_candidate.py',
                 'gpt52_prebody_injection_runtime_azure_candidate.py','gpt52_azure_single_probe_observer.py','probe_native_azure_single.py'):
        add(ROOT / 'scripts' / name, 'metadata/source-code/' + name, 'Reviewed Azure route/formal recovery or isolated diagnostic reproduction source; no formal diagnostic observer installed')
    adoption = history09 / 'RECOVERY08_ROOT_CONTROLLER_PROVIDER_ADOPTION.json' if historical09 else BATCH / 'startup_checks/RECOVERY08_ROOT_CONTROLLER_PROVIDER_ADOPTION.json'
    if historical09:
        assert sha(adoption.read_bytes()) == '60bb33ae3dfb73ad22a8c4ba2093fef0ef7da97dd1ad5e4d694d1706f22b23f0'
    authority = load(adoption)
    assert authority['root_adopted'] is True and authority['new_model_requests'] == 0
    assert authority['controller_sha256'] == plan['controller_sha256'] and authority['plan_sha256'] == sha(planfile.read_bytes())
    assert authority['certificate_sha256'] == provider['compatibility_certificate_sha256'] and authority['provider_sha256'] == sha(provider_file.read_bytes())
    historical_canary = history09 / 'RECOVERY08_RUNTIME_CANARY_COMPATIBILITY_CERTIFICATE.json' if historical09 else BATCH / 'startup_checks/RECOVERY08_RUNTIME_CANARY_COMPATIBILITY_CERTIFICATE.json'
    if historical09:
        assert sha(historical_canary.read_bytes()) == 'a0bd39a393790c437c333a86a69c056d479a8448004aeea42b1826b63cbe21e7'
    for path in (adoption, historical_canary,
                 BATCH / 'startup_checks/RECOVERY08_AZURE_CONTROLLER_INDEPENDENT_CODE_REVIEW.json',
                 BATCH / 'startup_checks/recovery08-azure-route-independent-review/INDEPENDENT_CORE_HELPERS_CODE_REVIEW.json',
                 BATCH / 'startup_checks/recovery08-single-observer-independent-review/INDEPENDENT_OBSERVER_REVIEW_551049.json',
                 BATCH / 'startup_checks/recovery08-single-native-independent-review/INDEPENDENT_DRIVER_CODE_REVIEW.json'):
        add(path, 'metadata/recovery/recovery08/reviews/' + path.name, 'Reviewed code/root compatibility adoption, not a new runtime/benchmark score')
    final = BATCH / 'RECOVERY08_PROVIDER_CANARY_FINAL_REVIEW.json'
    assert sha(final.read_bytes()) == '8f0c2ab2e5fdd590eaad667cdcfcb58ed9bb45de2302695c0c03e48f0bbfa8c3'
    add(final, 'metadata/recovery/recovery08/reviews/' + final.name, 'Final task preflight under the actual adopted source and plan; task terminal audit still separate')
    for name in ('RECOVERY08_ROOT_EXECUTION_GUARD.json', 'RECOVERY08_LAUNCH_ROOT_EVIDENCE.json',
                 'RECOVERY08_ROOT_RESOURCE_PRESTART.json'):
        add(BATCH / 'startup_checks' / name, 'metadata/recovery/recovery08/reviews/' + name,
            'Explicit root execution/launch/resource controls; not a new paid diagnostic or completed trial')
    return {'files': files, 'missing_required_sources': missing, 'ready': not missing}


def recovery09_metadata_plan(task):
    """Exact R09 slot-only recovery provenance; old Azure execution stays R08 history."""
    files, missing = [], []
    def add(path, destination, role):
        path = safe_local(path)
        assert path.is_relative_to(BATCH / 'startup_checks')
        assert '.local' not in path.parts and not path.name.startswith('.env')
        assert path.suffix == '.json' and destination.startswith('metadata/recovery/recovery09/')
        assert '..' not in PurePosixPath(destination).parts
        if not path.is_file(): missing.append(path.relative_to(ROOT).as_posix()); return
        assert not any(e['destination'] == destination for e in files)
        files.append({'source': path.relative_to(ROOT).as_posix(), 'destination': destination,
                      'source_sha256': sha(path.read_bytes()), 'role': role})
    def record(path, role='R09 recovery control; no new model request or score'):
        add(path, 'metadata/recovery/recovery09/' + path.name, role)
    planfile, providerfile = BATCH / 'plan.json', BATCH / 'PROVIDER_PREFLIGHT.json'
    plan, provider = load(planfile), load(providerfile)
    recovery = plan['recovery09']
    history = BATCH / 'startup_checks/attempt09-preparation/history'
    expected = {'plan.json': '10955766ea8926645dfefe5a9f4777aac1a53f7673f025b9a27057e781bb8d3e',
                'PROVIDER_PREFLIGHT.json': 'd4b05ec99cfe28c8e3c03fef4a04187a60e108aac4c6d19c3885a5a9271b7749',
                'RECOVERY08_PROVIDER_COMPATIBILITY_CERTIFICATE.json': '6d2a0f0e571a5a9abf489639e57a9be9282cb72f7348766ea8c578de69943493',
                'RECOVERY08_ROOT_CONTROLLER_PROVIDER_ADOPTION.json': '60bb33ae3dfb73ad22a8c4ba2093fef0ef7da97dd1ad5e4d694d1706f22b23f0'}
    manifestfile = history.parent / 'HISTORY_SNAPSHOT_MANIFEST.json'
    manifest = load(manifestfile)
    assert len(manifest['files_sha256']) == 11
    assert set(manifest['files_sha256']) == {p.name for p in history.iterdir() if p.is_file()}
    for name, digest in manifest['files_sha256'].items():
        source = safe_local(history / name, history)
        assert sha(source.read_bytes()) == digest
        if name in expected: assert digest == expected[name]
        # Only the already public controller source uses .py; no private runtime/config.
        if name == 'run_generalization_xhigh.py':
            assert digest == plan['controller_sha256'] == '185cfeab833cf88bef283e892445d90df9ca68ce8b6d05285ce6cc0a22b4050f'
            files.append({'source': source.relative_to(ROOT).as_posix(),
                          'destination': 'metadata/recovery/recovery09/history/' + name,
                          'source_sha256': digest, 'role': 'Unchanged actual formal controller185, archived before slot-only R09 recovery'})
        else:
            add(source, 'metadata/recovery/recovery09/history/' + name,
                'Exact pre-R09 point-in-time history; authorized and revoked preflights labelled separately')
    record(manifestfile, 'Exact 11-file pre-R09 snapshot; historical R08 authority is not rewritten')
    assert recovery['prior_plan_sha256'] == expected['plan.json']
    assert recovery['prior_provider_sha256'] == expected['PROVIDER_PREFLIGHT.json']
    assert recovery['prior_provider_compatibility_certificate_sha256'] == expected['RECOVERY08_PROVIDER_COMPATIBILITY_CERTIFICATE.json']
    prior = load(history / 'plan.json')
    changed = []
    for task_id in prior['tasks']:
        for a, z in zip(prior['tasks'][task_id]['slots'], plan['tasks'][task_id]['slots'], strict=True):
            if a != z:
                assert (a['task'], a['split'], a['trial']) == (z['task'], z['split'], z['trial']) == ('reserves-at-risk-calc', 'group_02', 2)
                assert z['attempt'] == 2 and z['core_sha256'] == a['core_sha256']
                assert len(z['prepared_sha256']) == len(a['prepared_sha256']) == 18
                assert [k for k in a['prepared_sha256'] if a['prepared_sha256'][k] != z['prepared_sha256'][k]] == ['environment/docker-compose.yaml']
                assert len(z['quarantined_attempt_history']) == 1
                assert z['quarantined_attempt_history'][0]['attempt'] == 1
                changed.append(z)
    assert len(changed) == 1
    assert {k: v for k, v in prior.items() if k != 'tasks'} == {k: v for k, v in plan.items() if k not in ('tasks', 'recovery09')}
    authorityfile = BATCH / 'startup_checks/RECOVERY09_ROOT_PROVIDER_PLAN_ADOPTION.json'
    canaryfile = BATCH / 'startup_checks/RECOVERY09_RUNTIME_CANARY_COMPATIBILITY_CERTIFICATE.json'
    terminal = BATCH / 'startup_checks/GROUP02_R02_TERMINAL_ARTIFACT_INDEPENDENT_REVIEW.json'
    ledger = BATCH / 'startup_checks/GROUP02_R02_TERMINAL_SOURCE_HASHES.json'
    precheck = BATCH / 'startup_checks/GROUP02_R02_NETWORK_RECLAIM_PRECHECK.json'
    cleanup = BATCH / 'startup_checks/GROUP02_R02_NETWORK_RECLAIM_RESULT.json'
    independent = BATCH / 'startup_checks/GROUP02_R02_NETWORK_RECLAIM_INDEPENDENT_REVIEW.json'
    for path in (authorityfile, canaryfile, terminal, ledger, precheck, cleanup, independent): record(path)
    assert sha(terminal.read_bytes()) == recovery['terminal_review_sha256'] == '0aa712725a4ccf0a5e1ba09c537acbf78d3bfacbd819cb59a0843bb25aaaf524'
    assert sha(ledger.read_bytes()) == recovery['terminal_source_ledger_sha256'] == 'a3ad5e4c3bc0a2c0437356642291ef7d9fff5472db00932f24f0eb79f2d661ac'
    assert sha(precheck.read_bytes()) == '0d3b3a6f71e907f3ff960f1be09c95fd0f53a9642aaec4c49462d12bd132a5d6'
    assert sha(cleanup.read_bytes()) == '0dd467795cf0f8c9bd041633fec7bbc7340a14d1c96fba3e0f608bea81d7e069'
    result = load(cleanup)
    assert result['only_one_stopped_owned_container_detached'] is result['only_target_network_removed'] is True
    assert result['raw37_files_unchanged'] is result['actual_fresh_bridge_create_inspect_delete_passed'] is True
    assert result['actual_model_or_provider_requests'] == 0 and result['provider503_cause_fixed_by_network_cleanup'] is False
    if missing: return {'files': files, 'missing_required_sources': missing, 'ready': False}
    assert sha(independent.read_bytes()) == 'dafb418f46db4a156a32c061ba470fea069286613c1a95e50acd23873171f221'
    authority = load(authorityfile)
    assert authority['root_adopted'] is True and authority['new_model_requests'] == 0
    metadata_review_file = safe_local(Path(authority['independent_metadata_review_file']), history.parent)
    assert metadata_review_file == history.parent / 'INDEPENDENT_METADATA_REVIEW.json'
    assert sha(metadata_review_file.read_bytes()) == authority['independent_metadata_review_sha256']
    metadata_review = load(metadata_review_file)
    assert metadata_review['review_complete'] is metadata_review['eligible_for_root_adoption'] is True
    assert metadata_review['root_adoption_performed'] is metadata_review['formal_execution_approved'] is False
    assert metadata_review['blocking_findings'] == []
    assert metadata_review['proposed_plan_sha256'] == sha(planfile.read_bytes())
    add(metadata_review_file, 'metadata/recovery/recovery09/reviews/INDEPENDENT_METADATA_REVIEW.json',
        'Independent metadata proposal review bound by root authority; review itself did not adopt or approve formal execution')
    assert authority['controller_sha256'] == plan['controller_sha256']
    assert authority['plan_sha256'] == provider['validation_plan_sha256'] == sha(planfile.read_bytes())
    assert authority['provider_sha256'] == sha(providerfile.read_bytes())
    assert authority['prior_plan_sha256'] == expected['plan.json']
    assert authority['prior_provider_sha256'] == expected['PROVIDER_PREFLIGHT.json']
    assert authority['prior_certificate_sha256'] == expected['RECOVERY08_PROVIDER_COMPATIBILITY_CERTIFICATE.json']
    certificate = safe_local(Path(provider['compatibility_certificate_file']), BATCH / 'startup_checks')
    assert certificate == BATCH / 'startup_checks/RECOVERY08_PROVIDER_COMPATIBILITY_CERTIFICATE.json'
    assert sha(certificate.read_bytes()) == provider['compatibility_certificate_sha256'] == authority['certificate_sha256']
    certified = load(certificate)
    assert provider['passed'] is provider['root_adopted'] is certified['passed'] is certified['root_adopted'] is True
    assert certified['real_model_requests'] == 0
    for key in ('execution_driver_sha256', 'execution_plan_sha256', 'validation_controller_sha256', 'validation_plan_sha256'):
        assert certified[key] == provider[key]
    assert certified['execution_controller_sha256'] == provider['controller_sha256'] == prior['provider_route']['actual_execution_controller_sha256']
    assert provider['execution_driver_sha256'] == prior['provider_route']['actual_execution_driver_sha256']
    assert provider['execution_plan_sha256'] == prior['provider_route']['actual_execution_plan_sha256']
    assert provider['backend_route'] == certified['backend_route'] == prior['provider_route'] == plan['provider_route']
    for key in ('actual_result_sha256', 'actual_review_sha256', 'actual_source_ledger_sha256'):
        assert certified[key] == prior['provider_route'][key]
    assert provider['functional_reply_gate'] is provider['actual_trajectory_gate'] is provider['gateway_logs_retained'] is True
    assert provider['prebody_recovery_gate']['passed'] is True and provider['prebody_recovery_gate']['model_sends'] == 1
    assert authority['canary_compatibility_certificate_file'] == str(canaryfile)
    assert authority['canary_compatibility_certificate_sha256'] == sha(canaryfile.read_bytes())
    canary = load(canaryfile)
    assert canary['canary_reusable'] is True and canary['new_model_calls'] == canary['new_docker_or_native_or_canary_runs'] == 0
    assert canary['current_plan_sha256_at_validation'] == sha(planfile.read_bytes())
    record(certificate, 'Current R09 offline compatibility; actual API7b/b751/27 remains unchanged')
    return {'files': files, 'missing_required_sources': missing, 'ready': True}


def context_companion_plan(task, runs, *, registration_file=None):
    """Consume only explicit reviewed companions; never run a converter or select a latest candidate."""
    registration_file = safe_local(registration_file or BATCH / f'CONTEXT_COMPANIONS_{task}.json', BATCH)
    findings, companions = [], []
    if not registration_file.is_file():
        return {'ready': False, 'blocking_findings': ['Explicit root context-companion registration missing'], 'companions': [],
                'registration_file': str(registration_file.relative_to(ROOT)), 'registration_sha256': None}
    registry = load(registration_file)
    assert registry['schema'] == 'skillopt-context-companion-registration-v1' and registry['task'] == task
    assert registry['root_review_complete'] is True and registry['companion_registration_approved'] is True
    expected = {(r['split'], r['trial']): r for r in runs}
    indexed = {}
    for record in registry['runs']:
        key = (record['split'], record['trial'])
        assert key in expected and key not in indexed, 'Unknown or duplicate context registration slot'
        indexed[key] = record
    for key, row in expected.items():
        if key not in indexed:
            findings.append(f'{key[0]}/run_{key[1]:02d}: independently adopted context companion missing; score unaffected; do not rerun by score')
            continue
        record = indexed[key]
        source_run = safe_local(Path(record['source_output']), BATCH / 'runs' / task)
        assert source_run == safe_local(Path(row['output'])) and record['attempt'] == row['attempt']
        audit_file = source_run / 'INDEPENDENT_AUDIT.json'
        assert sha(audit_file.read_bytes()) == row['audit_sha256'] == record['native_audit_sha256']
        audit = load(audit_file)
        candidate = safe_local(Path(record['candidate_directory']), BATCH / 'derived-training-candidates')
        manifest_file = candidate / 'MANIFEST.json'; views = candidate / 'full-context-exchanges.candidate.jsonl'
        assert sha(manifest_file.read_bytes()) == record['manifest_sha256']
        assert sha(views.read_bytes()) == record['context_views_sha256']
        manifest = load(manifest_file)
        assert safe_local(Path(manifest['source_run'])) == source_run and manifest['rollout_id'] == row['rollout_id']
        assert manifest['experiment_count'] == 1 and manifest['native_trial_reward'] == row['native_reward']
        assert manifest['per_exchange_format_valid'] is True and manifest['per_exchange_actual_context_complete'] is True
        assert manifest['all_provider_exchanges_accounted_for'] is True
        assert manifest['source_files_sha256'] == {**audit['source_files_sha256'], 'INDEPENDENT_AUDIT.json': row['audit_sha256']}
        for rel, digest in manifest['source_files_sha256'].items():
            assert sha(safe_local(source_run / rel, source_run).read_bytes()) == digest
        review_file = safe_local(Path(record['context_audit_file']), BATCH / 'startup_checks')
        assert sha(review_file.read_bytes()) == record['context_audit_sha256']
        review = load(review_file)
        assert review['review_complete'] is True and review['ready_for_context_evidence'] is True
        assert review['blocking_findings'] == [] and review['reviewed_manifest_sha256'] == record['manifest_sha256']
        adoption_file = safe_local(Path(record['root_adoption_file']), BATCH / 'startup_checks')
        assert sha(adoption_file.read_bytes()) == record['root_adoption_sha256']
        adoption = load(adoption_file)
        assert adoption['root_adopted_for_benchmark_context_evidence'] is True and adoption['complete_per_call_context_verified'] is True
        assert safe_local(Path(adoption['candidate_directory'])) == candidate
        assert adoption['manifest_sha256'] == record['manifest_sha256'] and adoption['context_views_sha256'] == record['context_views_sha256']
        assert adoption['independent_review_sha256'] == record['context_audit_sha256']
        converter = safe_local(Path(record['converter_file']))
        if not converter.is_relative_to(ROOT / 'scripts'):
            assert task == 'flink-query', 'Out-of-scripts converter is Flink-only'
            from scripts.flink_aihubmix_publication_evidence import verify_v6_code
            exact, _, _ = verify_v6_code(ROOT, BATCH)
            assert converter == exact, 'Only exact independently adopted V6 source permitted'
        else:
            converter = safe_local(converter, ROOT / 'scripts')
        assert sha(converter.read_bytes()) == record['converter_sha256'] == manifest['converter_sha256'] == adoption['converter_sha256']
        count = sum(bool(line.strip()) for line in views.read_bytes().splitlines())
        assert type(manifest['exchange_view_count']) is int and count == manifest['exchange_view_count'] == adoption['exchange_views']
        native_llm = safe_local(Path(row['rollout_dir']), source_run) / 'trajectory/llm_trajectory.jsonl'
        assert count == sum(bool(line.strip()) for line in native_llm.read_bytes().splitlines()), 'Every native provider exchange needs its reviewed context view'
        assert adoption['direct_training_authorized_or_validated'] is False
        companions.append({'split': key[0], 'trial': key[1], 'source_output': str(source_run.relative_to(ROOT)),
            'candidate_directory': str(candidate.relative_to(ROOT)), 'manifest_source': str(manifest_file.relative_to(ROOT)),
            'views_source': str(views.relative_to(ROOT)), 'context_audit_source': str(review_file.relative_to(ROOT)),
            'root_adoption_source': str(adoption_file.relative_to(ROOT)), 'converter_source': str(converter.relative_to(ROOT)),
            'source_sha256': {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in (manifest_file, views, review_file, adoption_file, converter)},
            'exchange_view_count': count, 'experiment_count': 1, 'context_fidelity_verified': True,
            'flat_episode_available': manifest['episode_flatten_ready'], 'ready_for_direct_training': False,
            'target_trainer_compatibility': 'not_evaluated', 'native_training_ready_is_structural_not_full_context_claim': True})
    return {'ready': not findings and len(companions) == len(runs), 'blocking_findings': findings, 'companions': companions,
            'registration_file': str(registration_file.relative_to(ROOT)), 'registration_sha256': sha(registration_file.read_bytes())}


def quarantine_records(task, spec, status):
    """Bind every excluded attempt to its preserved controls, including chains.

    The latest slot can point at only its immediate predecessor. The status
    ledger and all preserved control directories must agree so an earlier
    failure cannot disappear when another replacement is prepared.
    """
    slots = {(s['split'], s['trial']): s for s in spec['slots']}
    assert len(slots) == len(spec['slots']), 'Duplicate selected logical slot'
    selected_outputs = {safe_local(Path(s.get('output_path', str(BATCH / 'runs' / task / s['split'] / f"run_{s['trial']:02d}"))), BATCH)
                        for s in spec['slots']}
    assert len(selected_outputs) == len(slots), 'Duplicate selected output path'
    excluded = {}
    failed_outputs = set()
    for record in status.get('quarantined_attempts', []):
        if record['task'] != task:
            continue
        identity = (record['split'], record['trial'], record['attempt'])
        assert identity not in excluded, 'Duplicate quarantine attempt identity'
        assert identity[:2] in slots, 'Quarantine has no logical slot'
        selected = slots[identity[:2]]
        assert 1 <= record['attempt'] < selected.get('attempt', 1), 'Quarantine is not an earlier attempt'
        failed = safe_local(Path(record['output']), BATCH)
        assert failed not in selected_outputs, 'Selected valid output cannot be quarantined'
        assert failed not in failed_outputs, 'Different quarantine attempts share an output path'
        failed_outputs.add(failed)
        excluded[identity] = (record, selected, failed)
    controls_by_identity = {}
    directory = BATCH / 'quarantines'
    if directory.exists():
        for child in sorted(directory.iterdir()):
            controls = safe_local(child, directory)
            assert controls.is_dir(), 'Unexpected file in quarantine registry'
            row = load(controls / 'ORIGINAL_STATUS_ROW.json')
            if row['task'] != task:
                continue
            identity = (row['split'], row['trial'], row.get('attempt', 1))
            assert identity in excluded, 'Preserved quarantine absent from status ledger'
            assert identity not in controls_by_identity, 'Duplicate quarantine controls'
            record, selected, failed = excluded[identity]
            assert safe_local(Path(row['output']), BATCH) == failed, 'Quarantine status path mismatch'
            preserved = load(controls / 'PRESERVED_FILES.json')
            assert safe_local(Path(preserved['original_output']), BATCH) == failed, 'Quarantine preservation path mismatch'
            controls_by_identity[identity] = {'record': record, 'slot': selected,
                                              'failed': failed, 'controls': controls}
    assert set(controls_by_identity) == set(excluded), 'Quarantine preservation controls missing'
    for slot in spec['slots']:
        prior = slot.get('replaces_quarantined_attempt')
        if prior:
            identity = (slot['split'], slot['trial'], prior['attempt'])
            assert identity in controls_by_identity, 'Slot predecessor absent from quarantine ledger'
            linked = controls_by_identity[identity]
            assert safe_local(Path(prior['quarantine_record']), directory) == linked['controls']
            assert safe_local(Path(prior['output']), BATCH) == linked['failed']
    return [controls_by_identity[k] for k in sorted(controls_by_identity)]


def quarantine_native_facts(failed, controls, record, preserved):
    """Describe an excluded run honestly; never choose exclusion by its score."""
    failed, controls = safe_local(failed, BATCH), safe_local(controls, BATCH / 'quarantines')
    status = load(controls / 'ORIGINAL_STATUS_ROW.json')
    path = failed / 'method_result.json'
    listed = preserved['files_sha256'].get('method_result.json')
    assert path.is_file() == (listed is not None), 'Native result presence differs from preserved ledger'
    result = {}
    if listed is not None:
        assert sha(safe_local(path, failed).read_bytes()) == listed, 'Excluded native result changed'
        result = load(path)
    reward = result.get('reward')
    if reward is not None:
        assert type(reward) in (int, float) and math.isfinite(reward), 'Invalid excluded native reward'
    produced = reward is not None
    stop_path = controls / 'ADMINISTRATIVE_STOP_REQUEST.json'
    stop = load(safe_local(stop_path, controls)) if stop_path.is_file() else {}
    no_admin = stop.get('NO_ADMINISTRATIVE_SIGNAL') is True
    if no_admin:
        assert stop.get('administrative_stop_requested') is False and stop.get('native_natural_exit') is True
        assert type(stop.get('signal_count')) is int and stop['signal_count'] == 0
        assert stop.get('signal') == 'NONE', 'Natural failure must not claim an administrative signal'
    placeholder = None
    if no_admin:
        names = [name for name in preserved['files_sha256']
                 if len(PurePosixPath(name).parts) == 4 and PurePosixPath(name).parts[:2] == ('jobs','skillopt')
                 and PurePosixPath(name).name == 'results.jsonl']
        assert len(names) <= 1, 'Ambiguous native error-row source'
        if names:
            original = safe_local(failed / names[0], failed)
            assert original.stat().st_size <= MAX_MEMBER
            raw = original.read_bytes()
            assert sha(raw) == preserved['files_sha256'][names[0]]
            lines = raw.splitlines()
            assert len(lines) == 1
            row = json.loads(lines[0])
            if row.get('error') is not None and row.get('is_completed') is False and row.get('info',{}).get('training_ready') is False:
                placeholder = {'reward':row.get('reward'),'score':row.get('score'),'training_ready':False,
                               'is_completed':False,'error_present':True,'source_file':names[0],
                               'source_sha256':sha(raw),'not_a_native_graded_score':True}
    for original in (record, status):
        flag = original.get('native_score_produced')
        if flag is not None:
            assert type(flag) is bool and flag == produced, 'Native score-produced flag contradicts preserved result'
        claim = original.get('native_reward')
        if claim is not None:
            assert type(claim) in (int, float) and math.isfinite(claim)
            assert produced and claim == reward, 'Native reward claim contradicts preserved result'
    return {'native_score_produced': produced, 'excluded_native_reward': reward,
            'native_score_not_produced_for_administratively_stopped_attempt': not produced and not no_admin,
            'native_score_not_produced_for_natural_failure': not produced and no_admin,
            'explicit_no_administrative_signal': no_admin,
            'administrative_stop_requested': stop.get('administrative_stop_requested'),
            'native_natural_exit': stop.get('native_natural_exit'),
            'administrative_signal_count': stop.get('signal_count'),
            'native_trainer_error_row_placeholder': placeholder,
            'native_execution_ok': result.get('execution_ok'), 'native_comparable': result.get('comparable'),
            'native_error_category': result.get('error_category'),
            'native_verifier_error_category': result.get('verifier_error_category'),
            'native_termination_reason': result.get('termination_reason'),
            'native_trajectory_complete': result.get('trajectory_complete'),
            'native_result_source_local_only': {'relative_file': 'method_result.json', 'sha256': listed} if listed else None,
            'score_is_not_a_formal_or_training_result': True,
            'exclusion_reason_unchanged': record['reason']}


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
        out = safe_local(Path(slot.get('output_path', str(BATCH / 'runs' / task / split / f'run_{trial:02d}'))), BATCH)
        auditfile = out / 'INDEPENDENT_AUDIT.json'
        row = {'split': split, 'trial': trial, 'attempt': slot.get('attempt', 1),
               'output': str(out.relative_to(ROOT)), 'ready': False}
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


def validate_flink_native_counts(accuracy, base_items, native_reward):
    """Check the native scorer's denominator without rewriting its evidence."""
    correct, total = accuracy.get('correct_items'), accuracy.get('total_items')
    extra = accuracy.get('extra_error_items')
    assert type(base_items) is int and base_items > 0
    for value in (native_reward, accuracy.get('score'), accuracy.get('accuracy')):
        assert type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1
    if correct is None or total is None:
        assert correct is None and total is None and extra is None
        assert accuracy.get('failure_class') in ('candidate_compile_error', 'candidate_runtime_error_or_timeout')
        assert native_reward == accuracy['score'] == accuracy['accuracy'] == 0
        return
    assert all(type(value) is int and value >= 0 for value in (correct, total, extra))
    assert total == base_items + extra and correct <= base_items <= total
    expected_score = correct / total
    assert all(abs(value - expected_score) <= 1e-12 for value in (native_reward, accuracy['score'], accuracy['accuracy']))


def package_paths(task):
    # Flink never writes inside the already published reserves package or state.
    if task == 'flink-query':
        return (ROOT / 'upload/skillopt-flink-xhigh-20261220',
                ROOT / 'upload/skillopt-flink-xhigh-package-state-20261220')
    assert task == 'reserves-at-risk-calc'
    return STAGE, STATE


def stage(task):
    STAGE, STATE = package_paths(task)
    check = task_readiness(task)
    assert check['ready'], 'Nine independently reviewed healthy trials are required; use --inspect'
    contexts = context_companion_plan(task, check['runs'])
    assert contexts['ready'], 'All selected runs need explicitly reviewed/adopted context companions; no model rerun is implied'
    delivery = recovery_evidence_plan(task)
    assert delivery['ready'], 'Required recovery provenance is missing'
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
    runtime_files = (('Dockerfile', 'Verifier.Dockerfile', 'docker-compose.yaml', 'prepare_maven.py')
                     if task == 'flink-query' else
                     ('Dockerfile', 'Verifier.Dockerfile', 'docker-compose.yaml',
                      'rar_xlsx_compat.py', 'rar_xlsx_compat.pth', 'check_rar_xlsx_compat.py', 'uv-linux-aarch64'))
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
        'note': ('One representative Flink environment, including its prepared offline Maven helper. Per-trial paths/labels and input hashes remain in plan; actual amd64 tool versions are in the native canary, frozen-install proof and selected-run matrix.'
                 if task == 'flink-query' else
                 'One representative runtime environment; per-trial paths/labels and dataset hashes are in plan. Full uv binary supplied with original SHA.')}))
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
    context_index = []
    for row in check['runs']:
        source = ROOT / row['output']
        rollout = ROOT / row['rollout_dir']
        gate = subprocess.run([sys.executable, str(VALIDATOR), str(rollout), '--json'], capture_output=True, text=True)
        assert gate.returncode == 0, 'Native trajectory hard gate failed'
        destination = eval_rel + '/' + row['split'] + f"/run_{row['trial']:02d}"
        copy_tree(source, destination)
        companion = next(c for c in contexts['companions'] if (c['split'], c['trial']) == (row['split'], row['trial']))
        for rel, digest in companion['source_sha256'].items():
            assert sha(safe_local(ROOT / rel).read_bytes()) == digest, 'Reviewed companion source changed'
        for key, target in (('views_source', 'full-context-exchanges.jsonl'), ('manifest_source', 'MANIFEST.json'),
                            ('context_audit_source', 'CONTEXT_AUDIT.json')):
            p = safe_local(ROOT / companion[key])
            put(destination + '/derived-context/' + target, p.read_bytes(), p)
        for key in ('root_adoption_source', 'converter_source'):
            p = safe_local(ROOT / companion[key])
            target = result_rel + '/metadata/context-companions/' + p.name
            if not any(item['repository_path'] == target for item in manifest):
                put(target, p.read_bytes(), p)
            else:
                assert next(item for item in manifest if item['repository_path'] == target)['source_sha256'] == sha(p.read_bytes())
        native_results = destination + '/' + (rollout / 'results.jsonl').relative_to(source).as_posix() + '.xz'
        context_index.append({**companion, 'directory': destination + '/derived-context',
            'context_views_file': destination + '/derived-context/full-context-exchanges.jsonl.xz',
            'manifest_file': destination + '/derived-context/MANIFEST.json',
            'context_audit_file': destination + '/derived-context/CONTEXT_AUDIT.json',
            'native_results_original_file': native_results,
            'root_adoption_file': result_rel + '/metadata/context-companions/' + Path(companion['root_adoption_source']).name,
            'converter_file': result_rel + '/metadata/context-companions/' + Path(companion['converter_source']).name})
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
        if task == 'flink-query':
            validate_flink_native_counts(accuracy, expected_total, row['native_reward'])
        elif native_total is not None:
            assert native_total == expected_total
        rows.append({k: row[k] for k in ('split', 'trial', 'attempt', 'rollout_id', 'native_reward')}
                    | {'directory': destination, 'audit_sha256': row['audit_sha256'],
                       'network_environment_file': destination + '/NETWORK_ENVIRONMENT.json' if (source / 'NETWORK_ENVIRONMENT.json').exists() else None,
                       'gateway_log_index': destination + '/gateway-logs/GATEWAY_LOG_RETENTION.json' if (source / 'gateway-logs/GATEWAY_LOG_RETENTION.json').exists() else None,
                       'independent_run_review': destination + '/INDEPENDENT_AUDIT.json',
                       'derived_context_directory': destination + '/derived-context',
                       'context_fidelity_verified': companion['context_fidelity_verified'],
                       'context_exchange_views': companion['exchange_view_count'],
                       'context_views_are_one_experiment': True,
                       'flat_episode_available': companion['flat_episode_available'],
                       'native_training_ready_is_structural_not_full_context_claim': True,
                       'ready_for_direct_training': False, 'target_trainer_compatibility': 'not_evaluated',
                       'native_correct_items': native_correct, 'native_total_items': native_total,
                       'expected_total_items': expected_total,
                       'native_item_counts_produced': native_correct is not None and native_total is not None,
                       'native_failure_class': accuracy.get('failure_class'),
                       'extra_error_items': accuracy.get('extra_error_items'),
                       'native_score_is_authoritative': True})
        if task == 'flink-query':
            from flink_sse_publication_evidence import flink_run_epoch_fields
            rows[-1].update(flink_run_epoch_fields(source, load(source / 'INDEPENDENT_AUDIT.json')))
    for name in ('plan.json', f'AUDIT_{task}.json'):
        p = BATCH / name
        put(result_rel + '/metadata/' + name, p.read_bytes(), p)
    for p in sorted(BATCH.glob('*.json')):
        if p.name in ('plan.json', f'AUDIT_{task}.json', 'status.json'):
            continue
        if task in p.name or p.name in ('AUDIT.json', 'PROVIDER_PREFLIGHT.json', 'PRIMARY_RESOURCE_REPAIR_REVIEW.json'):
            put(result_rel + '/metadata/' + p.name, p.read_bytes(), p)
    canary_report = BATCH / f'RUNTIME_CANARY_{task}.json'
    if task == 'reserves-at-risk-calc' and canary_report.exists():
        canary = safe_local(Path(load(canary_report)['directory']), BATCH / 'runtime_canaries')
        for p in sorted(canary.rglob('*')):
            if p.is_file() and p.name in ('resources.jsonl', 'resource_summary.json', 'RESOURCE_STOP.json', 'OUTPUT_EXPORT.json'):
                put(result_rel + '/metadata/non-model-runtime-canary/' + p.relative_to(canary).as_posix(), p.read_bytes(), p)
    repair = BATCH / 'startup_checks/workspace-resource-repair'
    for name in (('REPAIR_PROVENANCE.json', 'SELF_CHECK.json') if task == 'reserves-at-risk-calc' else ()):
        p = repair / name
        if p.exists():
            put(result_rel + '/metadata/workspace-resource-repair/' + name, p.read_bytes(), p)
    protocol_history = BATCH / 'startup_checks/before-timeout-transport-fix'
    if task == 'reserves-at-risk-calc' and protocol_history.exists():
        copy_tree(protocol_history, result_rel + '/metadata/protocol-before-timeout-transport-fix')
    exclusions = quarantine_records(task, load(BATCH / 'plan.json')['tasks'][task], load(BATCH / 'status.json'))
    for exclusion in exclusions:
        prior, slot = exclusion['record'], exclusion['slot']
        controls, failed = exclusion['controls'], exclusion['failed']
        preserved = load(controls / 'PRESERVED_FILES.json')
        assert preserved['excluded_from_valid_trials'] and preserved['original_directory_not_moved']
        assert preserved['original_output'] == str(failed)
        actual = {p.relative_to(failed).as_posix() for p in failed.rglob('*') if p.is_file()}
        assert actual == set(preserved['files_sha256']), 'Quarantined original file set changed'
        for rel, digest in preserved['files_sha256'].items():
            assert sha(safe_local(failed / rel, failed).read_bytes()) == digest, 'Quarantined original changed'
        destination = result_rel + '/metadata/quarantines/' + controls.name
        # Publish exclusion/provenance records, never the unhealthy partial raw
        # trajectory as one of the valid or training-ready model rollouts.
        allowed_controls = {'ADMINISTRATIVE_STOP_REQUEST.json', 'PRESERVED_FILES.json',
                            'ORIGINAL_STATUS_ROW.json', 'ORIGINAL_PLAN_SLOT.json', 'INDEPENDENT_QUARANTINE_REVIEW.json'}
        control_files = [p for p in controls.rglob('*') if p.is_file()]
        assert all(p.parent == controls and p.name in allowed_controls for p in control_files), 'Unexpected quarantine payload requires review'
        for p in sorted(control_files):
            put(destination + '/' + p.name, p.read_bytes(), safe_local(p, controls))
        put(destination + '/INDEX.json', encoded({
            'task': task, 'split': slot['split'], 'trial': slot['trial'], 'excluded_attempt': prior['attempt'],
            'selected_attempt': slot.get('attempt', 1), 'excluded_from_valid_trials': True,
            'raw_trajectories_local_only': True, 'raw_original_files': len(actual),
            'all_local_original_hashes_verified': True, 'remote_raw_trajectory_directory': None,
            **quarantine_native_facts(failed, controls, prior, preserved),
            'reason': prior['reason'], 'local_original_path': str(failed),
            'published_records_are_provenance_only_not_training_ready_rollouts': True}))
    for p in (BATCH / 'frozen' / task).glob('*.json'):
        put(result_rel + '/metadata/' + p.name, p.read_bytes(), p)
    source_names = ('package_generalization_xhigh.py', 'run_generalization_xhigh.py', 'generalization_resources.py', 'tatu_network.py', 'gpt52_gateway_timeout.py',
                    'patch_generalization_runtime.py', 'check_generalization_xhigh_runtime.py')
    if task == 'reserves-at-risk-calc':
        source_names += ('check_rar_xlsx_compat.py', 'runtime/rar_xlsx_compat.py')
    else:
        source_names += ('flink_publication_evidence.py', 'flink_sse_publication_evidence.py', 'flink_fresh_cache_publication_evidence.py')
    for name in source_names:
        p = ROOT / 'scripts' / name
        put(result_rel + '/metadata/source-code/' + name, p.read_bytes(), p)
    recovery_index = []
    for entry in delivery['files']:
        source = safe_local(ROOT / entry['source'])
        assert sha(source.read_bytes()) == entry['source_sha256'], 'Recovery provenance changed after inspection'
        target = result_rel + '/' + entry['destination']
        published_target = target + '.xz' if target.endswith('.jsonl') else target
        existing = next((item for item in manifest if item['repository_path'] == published_target), None)
        if existing:
            assert existing['source_sha256'] == entry['source_sha256'] and existing['source'] == entry['source']
        else:
            put(target, source.read_bytes(), source)
        published = temp / Path(published_target).relative_to(task)
        assert published.is_file(), 'Recovery link must point to an actually packaged file'
        recovery_index.append({**entry, 'logical_repository_path': target,
                               'published_repository_path': published_target,
                               'compression': 'xz' if target.endswith('.jsonl') else None,
                               'link_from_recovery_readme': posixpath.relpath(published_target, result_rel + '/metadata/recovery')})
    put(result_rel + '/metadata/recovery/INDEX.json', encoded({
        'schema': 'skillopt-xhigh-recovery-evidence-index-v1', 'files': recovery_index,
        'provider_identity': delivery['provider_identity'],
        'historical_provider_identities': delivery['historical_provider_identities'],
        'source_json_path_policy': delivery['source_json_path_policy'],
        'excluded_payloads': delivery['excluded_payloads'],
        'all_listed_remote_files_actually_packaged': True,
        'diagnostic_records_not_in_nine_formal_trial_count': True}))
    links = '\n'.join(f"| {entry['role']} | [{Path(entry['published_repository_path']).name}]({entry['link_from_recovery_readme']}) |" for entry in recovery_index)
    flink_runtime_readme = f'''# Flink 运行环境与非模型控制证据

[逐文件来源、SHA 与仓库路径](INDEX.json)。下表链接到本包实际收录的证据。

原生正负对照、amd64 冻结依赖安装控制和正式九次模型运行分别记录。非模型对照使用重构的历史实际预测，正控复现1917/2648及tuple多重集，负控为预期编译失败，原生计数为null。这些控制得分不参与九次测试的均值。

首次原生控制在空stderr日志记录处失败；安装控制中的不支持配置参数及Popen类型探针问题也各自保留原件和独立归因。它们均未发模型请求，不是正式测试的0分或按成绩替换的试次。修复后的执行源码、实际镜像、完整Java/JAR/Maven/Flink输出、原生评分及资源停止记录见下表。

171项依赖及root/agent入口导入由同一已验收amd64镜像的独立新容器验证，真实安装与独立审查均在包内。Flink发行版为1.20.3，项目POM依赖为1.18.0，Java为17，CPU与内存为4核/4096MiB。原准备输入、原生评分器和冻结Skill按来源哈希保留。

本轮保留两次非流式运行（185控制器/C141计划）；后续七次SSE按逐run独审、原始归档计划和回执标注。当前新epoch使用882控制器与AIHUBMIX-default；旧2e/Azure诊断和失败attempt按历史保存，不重标新后端。所有有效运行均使用已冻结Skill和xhigh；不得将旧两次重标为新SSE。新的host gateway只将上游stream和include_usage改为true，前端仍为非流式；原生60轮、idle/request3600秒、wall21600秒、4核/4096MiB、171项容器依赖和评分器不变。SSE原始spool只在本地私有vault保留，仓库随每次有效运行提供完整official ACP/LLM/results、资源/停止记录和实际输出。

共享Azure前置单次诊断的实际身份为7b/27/b751；历史Azure SSE短工具和长合成诊断的实际身份均为185/C141/766，记录验证身份为2e/当时归档计划；当前AIHUB短长诊断的实际身份为utility185/driver5b1/sourceDef4/记录validation2e，后续正式882与新验证计划另列。它们各是一次合成模型调用，不计正式九次。此前当前密钥也用一次真实xhigh合成调用检查，均不是非模型对照。初次4f诊断因Azure前导prompt_filter_results元事件的本地解析限制失败，后续e7窄修保留这些事件且不补造usage或完成标记。失败原件本地保留，只发布安全归因与原件哈希；短/长诊断实际结束情况、usage与边界以独立报告为准，不据此宣称900秒边界或未来长等待已根治。

旧两次的日志未记录显式输出cap，因此实际cap记unknown。新SSE不注入cap，仅保留原请求字段和值；索引只采用逐run独立安全审查确认的实际值或absence，否则仍unknown。诊断显式32768不能推作正式cap。host gateway的openai2.38/litellm1.91/httpx0.28.1/aiohttp3.14.3与容器冻结171项中的openai3.74.1/litellm1.114.2/httpx0.29/aiohttp3.14.5分层记录，不混作同一运行环境。

本批第9条隔离仅对应Flink scale/run_03的原attempt01：请求发出后约901秒断连，60份原件本地保全、最终分数为null而非0；仓库只收5个控制记录与哈希，不上传失败raw，不按成绩挑选替代。实际selected attempt和后续隔离以独立run索引为准。 本批第11条另为attempt03在任何模型调用前的自然安装失败：原生uv已解析171项，但hatchling构建缓存缺WHEEL而退出；没有SIGINT或行政停止。原生最终评分为null，errored results.jsonl中的0.0是training_ready=false的错误占位，不是grader的0分。三项精确hatchling缓存条目曾可逆隔离，原件不删除；attempt04随后在零模型调用时因另一tomlkit缓存缺WHEEL自然安装失败，原生评分仍为null，错误行0.0仍只是占位。旧共享缓存原样保留，成因未证。后续七次各使用独立、初始为空的UV缓存，彼此及旧共享/控制缓存之间不复制、不硬链接；只改变compose的host缓存绑定和独立替代标签，容器内/root/.cache/uv、171版本、正式运行7200秒安装预算（独立fresh-cache安装控制为900秒）、模型/xhigh/60轮/3600/21600与评分不变。单独fresh-cache控制真实执行e3aa/utility185/plan9e89，完成171项及root/agent入口导入、177个归档RECORD完整性与资源停止验收，模型调用为0，不计正式九次；初次独立fresh-cache环境证书由651发行；后续a06使用另存的bc2 issuer与新计划验证，实际控制仍为e3aa/185/9e89，旧145/75、旧651和旧计划执行均保留历史，不能重标。每次正式运行仍须在沙箱凭据写入、proxy/connect与模型prompt前通过790实际171项映射。有效0分及正常预算到限仍保留。第13次隔离的attempt05已通过171安装，但上游HTTP200的SSE在3122个完整事件后缺少finish、usage与DONE而结束，不能补造尾部或分数；本地表现为IncompleteSSE，后续一次SIGINT只中断未完成的第33次请求。73份原生原件、256份私有SSE与4份完整gateway日志只在本地保全，远程仅安全五控制、排除说明和哈希。新a06为同参数独立attempt，约292秒耗时不能证明300秒配置限制，也未证明远端哪一跳故障或本地代码已修复。公开材料仅选安全控制/完整文件哈希/安装日志/执行源码，不包含UV缓存payload、HTTP缓存内容、私有SSE或失败raw。第14次隔离的attempt06在约901秒等待headers后断连，原生评分仍为null，后续独立合成短长成功不抵消该失败、不证明根因根治。新AIHUB实际诊断执行utility185/driver5b1/sourceDef4/记录validation2e，后续正式882验证计划另列；新环境issuer7665复用的实际fresh-cache控制仍为e3aa/185/9e89与历史validation2e。新诊断仅发布安全元数据、完整hash及必要公开源码，request/response正文、认证catalog、私有raw留本地；正式有效运行完整ACP/LLM/results与输出照常提供。历史high训练的原effort标签null及实际39次high来源、train-only选择与两次修复均回退如实保留，不把历史high heldout混入本轮。

| 材料用途 | 实际文件 |
|---|---|
{links}
'''
    put(result_rel + '/metadata/recovery/README.md', (flink_runtime_readme if task == 'flink-query' else f'''# 运行恢复与证据定位

[逐文件来源、SHA 与仓库路径](INDEX.json)。下表只链接到本包实际收录的文件。原始 JSON 中的工作区路径保留为本地来源说明，不是 GitHub 可打开的链接。

600秒客户端限制、约900秒断连以及第三、第四次真实3600秒socket-read超时分别登记。第三次27/43、第四次未产最终工作簿而为0/43；两次虽有同body后续200，原执行仍partial/comparable=false，按已证实外因隔离，分数不用于挑选重跑。恢复05采用旧HTTP54150与Connection:close，短/80KiB合成请求成功不证明长等待根治。未启用SSE或减少正式预算。首条健康运行保留原协议来源；恢复后的每次运行保存NETWORK_ENVIRONMENT、gateway-logs和独立审查，未采集的新证据字段为null，不补造历史日志。

当前canonical探针执行源码SHA为`{delivery['provider_identity']['executed_controller_sha256']}`，验证源码SHA为`{delivery['provider_identity']['validation_controller_sha256']}`，derived为`{delivery['provider_identity']['derived_report']}`。历史4e8→8cd别名链与恢复04的145→145离线body关联链分别保留。恢复04的145/52ef/401另见before-recovery05-integration快照；原false、证书与安全日志不被新canonical覆盖。恢复04另2条bodyless观察方法未知，不追认为CONNECT。恢复05另有两次真实合成请求、POST-only观察和完整安全日志，第二次实际请求82205字节；交付源码9fe与installed journal SHA一致，但临时runtime的copied-child文件未另行归档。历史离线复验没有新增API，恢复05诊断不计正式测试。canary复用证书保留旧执行与新验证身份，不冒称新跑canary。

第五次尝试另有实际建连故障，第六次在Docker网络创建时因地址池耗尽失败，零模型调用且无评分；两次分别隔离。控制登记动态核对所有失败尝试，不将失败原轨迹装作有效九条。恢复06将依赖约束为首条健康运行的171项版本，并仅在同route、模型正文发出前做最多三次连接建立、共享原3600秒预算；证书/取消/超时/HTTP/读阶段不因此重试。12次冷连接与两个人工故障的证明范围分别保留，不冒称自然或长等待已根治。新长诊断只按独立终审后root明确登记收录，不取最新目录或按passed筛选。R06实际双探针执行计划b1保存在before-attempt07-network-pool-recovery快照，原R06证据链接仍指该执行字节；metadata/plan.json另展示当前执行计划。A07只清理八个已停止容器的旧网络引用并保留容器，实际网络创建/删除控制与独立核验随包提供，没有新模型探针。第七次另遇发出模型请求后约901秒断连，37份原件本地保全并独立隔离。恢复08明确请求AZUREOPENAI-default路径，实际单次82543字节合成工具调用成功；执行仍为旧7b控制器/b751诊断驱动/27计划，185控制器/109计划只作为离线兼容验证与后续正式运行来源，不能冒称重新诊断。23份完整安全诊断原件、独立终审、原始源哈希、显式旧源码快照与root采纳/启动控制随包提供。短调用不证明长等待稳定；R1旧默认部署方仍未知，43/43原件不改。未上传公开研究JS、整份模型目录或账户价格/折扣数据。

reserves-at-risk-calc 的 R09 记录另对应本批第8条隔离：group_02/run_02 的原 attempt01 在 callback24 收到真实上游 HTTP503 `all_endpoints_unavailable`；后续同 body 的200不抵消此前故障。该次行政中断，没有原生最终评分，reward/correct_items/total_items 均为 null，不能记作0分；37份原件在本地完整保留，远程仅提供控制登记与原件哈希。仅新建独立 attempt02 替代该逻辑槽，其他已健康运行不因成绩重跑。

该 R09 记录中控制器仍为185；R08诊断实际执行身份仍是7b控制器/b751驱动/27计划，R08离线兼容验证身份为185控制器/109计划。R09采用的计划为c141、provider登记为a359，均不改写R08的实际执行与原验证记录。R09没有新增付费探针，只将既有实际短合成工具调用证明离线绑定到新计划；不能据此宣称503根因或长等待稳定性已解决。原生GPT-5.2模型、xhigh、冻结Skill、评分器及60轮/idle3600秒/wall21600秒预算不变。详见[R09独立终态审查](recovery09/GROUP02_R02_TERMINAL_ARTIFACT_INDEPENDENT_REVIEW.json)、[R09采纳与执行/验证身份](recovery09/RECOVERY09_ROOT_PROVIDER_PLAN_ADOPTION.json)和[第8条隔离控制索引](../quarantines/provider503-all-endpoints-unavailable-group02-r02-attempt01/INDEX.json)。这些R09身份只描述黄金储备任务的恢复记录。

所有被隔离的失败原轨迹、首个本地观察器失败的长诊断正文以及未收录的 SSE 诊断正文仅在本地保留；远程只提供相应控制登记、原件哈希和诊断结论。私有日志 vault、节点配置和密钥文件不上传。

| 材料用途 | 实际文件 |
|---|---|
{links}
''').encode())
    summary = {'task': task, 'model': 'ai360/gpt-5.2', 'test_effort': 'xhigh', 'historical_training_effort': 'high',
               'formal_valid_trials': 9, 'frozen_skill_sha256': load(BATCH / 'plan.json')['tasks'][task]['frozen_skill_sha256'],
               'score_based_retries': False, 'new_optimization_performed': False, 'runs': rows, 'groups': {}}
    summary['quarantined_attempt_count'] = len(exclusions)
    if task == 'flink-query':
        summary['transport_epoch_counts'] = {epoch: sum(r['transport_epoch'] == epoch for r in rows)
                                             for epoch in ('retained-nonstream', 'fixed-Azure-SSE', 'fixed-AIHUBMIX-SSE')}
        summary['formal_output_cap_policy'] = 'Actual independently reviewed per-run scalar or unknown; diagnostic32768 is not a formal cap'
    timeout_note = ('本任务group_01第2次前四次尝试分别遇到600秒客户端限制、约900秒断连、第三和第四次真实3600秒socket-read超时。第三次27/43、第四次0/43均保留，但partial/comparable=false且有已证实外因，仍隔离而不纳入九条有效成绩；不合并故障或按分数筛选重跑。第五次另有建连故障并隔离。所有失败原轨迹完整留在本地，远程仅附控制登记、真实分数排除说明与原件哈希；本PR九条测试均为有效运行，首条健康运行保留。恢复05旧HTTP54150与Connection:close的短/80KiB合成探针不是长等待已根治的证明，最终传输环境及残余限制见独立终审和逐次配置。'
                    if task == 'reserves-at-risk-calc' else
                    '本任务显式采用xhigh及3600秒请求配置；Flink专属原生正负对照、amd64冻结安装和独立验收见运行证据索引。共享Azure历史及AIHUB短长合成诊断只作为前置传输来源，不计本任务成绩，也不保证未来长等待稳定。')
    for group in TASKS[task]:
        values = [r['native_reward'] for r in rows if r['split'] == group]
        summary['groups'][group] = {'scores': values, 'mean': statistics.mean(values), 'sample_std': statistics.stdev(values)}
    summary['overall_equal_group_mean'] = statistics.mean(g['mean'] for g in summary['groups'].values())
    summary['score_unit'] = 'Native verifier item accuracy in [0,1]; per-run numerator/denominator retained; no pooling across different group sizes'
    put(eval_rel + '/summary.json', encoded(summary), derived='Nine native method_result.json rewards; no filtering')
    put(eval_rel + '/run-index.json', encoded(rows), derived='Canonical plan and independent audits')
    registration_source = ROOT / contexts['registration_file']
    assert sha(registration_source.read_bytes()) == contexts['registration_sha256']
    put(result_rel + '/metadata/context-companions/REGISTRATION.json', registration_source.read_bytes(), registration_source)
    put(result_rel + '/metadata/context-companions/INDEX.json', encoded({
        'files': context_index, 'native_results_permanently_preserved': True,
        'companion_generated_during_packaging': False, 'ready_for_direct_training': False,
        'target_trainer_compatibility': 'not_evaluated', 'experiment_count': len(rows)}))
    put(result_rel + '/metadata/training-index.json', encoded(training), derived='Historical executor_request stages, excluding frozen-* tests')
    table = '\n'.join(f"| {g} | " + ', '.join(f'{v:.6f}' for v in summary['groups'][g]['scores']) + f" | {summary['groups'][g]['mean']:.6f} | {summary['groups'][g]['sample_std']:.6f} |" for g in TASKS[task])
    runtime_note = ('Flink执行使用4核/4096MiB、Linux amd64、Java17和Flink1.20.3，项目POM依赖为1.18.0；离线Maven准备脚本随包提供。真实uv/Python及171项安装证明见[依赖与环境索引](metadata/recovery/INDEX.json)。'
                    if task == 'flink-query' else
                    '环境正文不含隐藏答案或verifier数据；每个测试输入/准备文件的原件SHA可查PREPARED_INPUT_HASHES.json，uv原始二进制随包提供。')
    flink_epoch_note = ('本任务保留两次185/C141非流式结果，后续七次按逐run归档计划与回执标明SSE后端，当前新epoch为882固定AIHUBMIX SSE；旧2e/Azure证据保留为历史；实际执行源码、逐run归档计划/回执、host与容器版本和独立cap可见性分行记录。旧两次cap为unknown，新SSE仅保留原请求cap；诊断32768不作正式cap推断。SSE raw私有，本包仍提供完整official ACP/LLM/results与实际输出。'
                        if task == 'flink-query' else '')
    flink_evaluation_note = ('\n' + flink_epoch_note + ' 逐run执行身份、cap与版本对照见[完整结果与metadata](../../../../result/' + METHOD + '/README.md)。\n'
                             if task == 'flink-query' else '')
    put(result_rel + '/README.md', f'''# SkillOpt GPT-5.2 xhigh: {task}

冻结 Skill 在 [skills/](skills/)；[历史训练及修复日志](historical-high/method/)和[选版来源](metadata/selection_provenance.json)使用 high，未用本轮测试调参。本轮仅将已冻结 Skill 在三组 held-out 测试中各独立执行三次，实际请求 reasoning_effort=xhigh。

[九次新测试](../../evaluation/results/methods/{METHOD}/README.md) · [历史训练轨迹索引](metadata/training-index.json) · [独立终审](metadata/AUDIT_{task}.json) · [计划](metadata/plan.json) · [文件来源与原件/发布副本哈希](metadata/FILES.json)

[恢复协议、原执行与离线验证身份、公开日志及诊断结论](metadata/recovery/README.md) · [实际包内证据索引](metadata/recovery/INDEX.json) · [逐run上下文伴随索引](metadata/context-companions/INDEX.json)

[逐次运行版本对照](metadata/RUNTIME_VERSION_MATRIX_{task}.json)：按已独立终审的运行更新；未满9条时仍为 partial，以表内完整性与已审数量标记为准。
{flink_epoch_note}
[实际运行配置及兼容补丁](runtime-environment/)；{runtime_note}

历史目录中 quarantine 标记的缺失轨迹/基础设施尝试仅留作过程记录，不计入九次有效试次；历史 high held-out 测试没有混入。本次未改变训练成绩、选版或冻结 Skill。上传副本仅遮盖凭据和个人主机路径；完整 JSONL 以无损 .xz 保存，解压后为相同结构的完整轨迹。

原 Responses 通道另有600秒透传默认值，现恢复为原计划的显式3600秒。{timeout_note}逐次环境/依赖版本与传输修复记录见独立终审及 metadata，跨批分差不能单独归因于 effort。
'''.encode())
    put(eval_rel + '/README.md', f'''# {task}: GPT-5.2 xhigh 泛化测试

[完整冻结 Skill 与历史训练](../../../../result/{METHOD}/README.md) · [成绩汇总](summary.json) · [九次运行索引](run-index.json)

| 测试组 | 三次原生得分 | 均值 | 样本标准差 |
|---|---|---:|---:|
{table}

每组 run_01、run_02、run_03 各含原生 jobs/ 评分及 ACP/LLM/results.jsonl.xz、独立审计、资源日志和实际输出 actual-output.tar.gz 及可直接打开的 actual-output/。每个run的 derived-context/ 另附完整逐call上下文、原始MANIFEST和独立CONTEXT_AUDIT，原生compact结果永久保留且不改其标志。逐call视图仍只是一套实验；flat episode是否可合并单独列明，未评估目标训练器兼容性，不能据此宣称直接可训练。零分和正常超时按独立审查保留，不按分数挑选或重跑。冻结 Skill 和训练选版的历史 effort 为 high，本轮九次测试实际为 xhigh。
{flink_evaluation_note}
得分单位为原生 verifier 的逐项正确率（0–1）；协议题量为黄金储备每次43项，Flink scale/combined基础2648项、stages基础1324项。Flink 的未知输出ID及无效记录会增加原生分母，total_items 等于基础题量加 extra_error_items；原生得分及分母原样保留。每次原生 correct_items/total_items 及额外错误项保存在运行索引；若 grader 在编译等正常模型失败时未产出计数，原生计数记 null 并保留 failure_class，expected_total_items 仅标明协议基础题量，不补造0/总数、不重跑该0分。总体得分为三组均值等权平均 **{summary['overall_equal_group_mean']:.6f}**，不把不同组的题量混合加权。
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
        inspection['context_companions'] = context_companion_plan(args.task, inspection['runs'])
        inspection['publication_preparation_ready'] = inspection['ready'] and inspection['context_companions']['ready']
        save(package_paths(args.task)[1] / args.task / 'PACKAGE_INSPECTION.json', inspection)
        print(json.dumps(inspection, ensure_ascii=False))
    else:
        stage(args.task)
