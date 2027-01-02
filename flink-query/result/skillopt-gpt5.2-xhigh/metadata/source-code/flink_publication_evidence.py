"""Read-only Flink delivery whitelist. No credentials, execution or staging.

The complete local ledgers are verified; only named control evidence is selected.
Failed raw tasks and all hidden verifier/data payloads remain local. Nine formal
native/context/package gates in the caller remain independently mandatory.
"""
import hashlib
import json
import re
from pathlib import Path, PurePosixPath

CANARY = 'runtime_canaries/flink-query/nonmodel-full-20261220-a02'
INSTALL_REVIEW = 'startup_checks/FLINK_AMD64_INSTALL_A05_INDEPENDENT_REVIEW.json'
JAVA = ('datatypes/JobEvent.java', 'datatypes/TaskEvent.java',
        'query/LongestSessionPerJob.java', 'utils/AppBase.java')
CANARY_TOP = {'AGENT_PREFLIGHT.json', 'ARTIFACT_MANIFEST.json', 'EXECUTION_HELPER_SOURCE.py',
              'PLAN.json', 'REPORT.json', 'RESOURCE_STOP.json', 'RUN_STARTED.json',
              'resource_summary.json', 'resources.jsonl'}
PHASE_FILES = {'NATIVE_VERIFY_RETURN.json', 'OUTPUT_EXPORT.json', 'PHASE_PASSED.json',
               'actual-output.tar.gz', 'native-verifier-built.jar', 'preverify-new-canary.jar',
               'invalid-LongestSessionPerJob.java'}
GRADE_FILES = {'accuracy.json', 'ctrf.json', 'reward.txt', 'stage_feedback.json',
               'test-stdout.txt', 'actual-flink.txt', 'flink.stdout', 'flink.stderr',
               'maven.stdout', 'maven.stderr'}
COMMANDS = {'toolchain', 'input_hashes', 'agent_offline_synthetic_dependencies',
            'reconstructed_source_hashes', 'candidate_build', 'data_hashes_after_positive',
            'native_verifier_hashes', 'clear_positive_target', 'negative_source_hash',
            'data_hashes_after_negative'}


def _canary_payload(name):
    p = PurePosixPath(name)
    if name in CANARY_TOP:
        return True
    if p.name in {c + ext for c in COMMANDS for ext in ('.stdout', '.stderr', '.meta.json')}:
        return len(p.parts) in (1, 2) and (len(p.parts) == 1 or p.parts[0] in
            {'positive_reconstructed_prediction', 'negative_candidate_compile_error'})
    if re.fullmatch(r'mkdir_[0-9a-f]{8}\.(stdout|stderr|meta\.json)', name):
        return True
    if p.parts[0] not in {'positive_reconstructed_prediction', 'negative_candidate_compile_error'}:
        return False
    tail = p.relative_to(p.parts[0]).as_posix()
    return (tail in PHASE_FILES or (tail.startswith('verifier/') and p.name in GRADE_FILES
            and len(p.parts) == 3) or tail == 'preverify-workspace/pom.xml'
            or tail in {'preverify-workspace/src/main/java/clusterdata/' + j for j in JAVA}
            or tail == 'preverify-workspace/src/main/resources/log4j.properties')


def flink_evidence_plan(root, batch):
    """Return source/hash/destination records; absent or unfinished proof is not ready."""
    root, batch = Path(root).absolute(), Path(batch).absolute()
    assert batch == root / 'experiments/gpt52-generalization-xhigh-20261219'
    files, missing, destinations = [], [], set()
    prefix = 'metadata/flink-runtime/'

    def safe(path):
        path = Path(path).absolute()
        assert path.is_relative_to(root) and path.resolve().is_relative_to(root.resolve())
        assert not any(n.is_symlink() for n in (path, *path.parents) if n.is_relative_to(root))
        assert not any(n.startswith('.env') or n == '.local' for n in path.relative_to(root).parts)
        return path

    def sha(path):
        return hashlib.sha256(safe(path).read_bytes()).hexdigest()

    def add(path, target, pin=None, role='Flink zero-model runtime provenance'):
        path = safe(path)
        target = 'metadata/' + target if not target.startswith('metadata/') else target
        assert '..' not in PurePosixPath(target).parts and not PurePosixPath(target).is_absolute()
        assert target not in destinations
        destinations.add(target)
        if not path.is_file():
            missing.append(path.relative_to(root).as_posix())
            return None
        actual = sha(path)
        assert pin is None or actual == pin, 'Flink evidence source hash changed'
        files.append({'source': path.relative_to(root).as_posix(), 'destination': target,
                      'source_sha256': actual, 'role': role})
        return json.loads(path.read_bytes()) if path.suffix == '.json' else None

    def controls(names, namespace='requirements-and-code', role='Flink zero-model runtime provenance'):
        for name in names:
            add(batch / 'startup_checks' / name, prefix + namespace + '/' + name, role=role)

    def ledger(directory, mapping):
        directory = safe(directory)
        actual = {p.relative_to(directory).as_posix(): sha(p)
                  for p in directory.rglob('*') if p.is_file()}
        assert actual == mapping, 'Local control original set/hash changed'

    controls(('FLINK_PUBLICATION_REQUIREMENTS_INDEPENDENT_REVIEW.json',
              'FLINK_OFFLINE_REQUIREMENTS_20261220.json',
              'FLINK_TASK_PREFLIGHT_DRAFT_INDEPENDENT_20261220.json',
              'FLINK_NONE_STREAM_FIX_INDEPENDENT_REVIEW.json',
              'FLINK_NATIVE_CANARY_A02_START_INDEPENDENT_PREFLIGHT.json',
              'FLINK_CANARY_A02_ACTUAL_ARTIFACT_CHECKS.json'))
    for name in ('plan.json', 'AGENT_PREFLIGHT_flink-query.json', 'AUDIT_flink-query.json',
                 'RUNTIME_VERSION_MATRIX_flink-query.json'):
        value = add(batch / name, 'metadata/' + name, role='Current Flink protocol or independent formal-trial audit')
        if name.startswith('RUNTIME_VERSION_MATRIX_') and value is not None:
            if __package__:
                from .flink_sse_publication_evidence import flink_runtime_matrix_complete
            else:
                from flink_sse_publication_evidence import flink_runtime_matrix_complete
            if not flink_runtime_matrix_complete(root, batch, value):
                missing.append('Final independently reviewed Flink nine-row runtime matrix is not complete')
        if name.startswith('AUDIT_') and value is not None:
            if not (value.get('task', value.get('task_id')) == 'flink-query'
                    and value.get('review_complete') is True and value.get('ready_for_publication') is True
                    and value.get('expected_trials') == value.get('healthy_trials') == 9
                    and value.get('missing_trials') == value.get('unhealthy_trials') == 0
                    and value.get('blocking_findings') == []):
                missing.append('Final independent Flink nine-trial audit is not complete')

    # Exactly the approved full-native a02, never latest/passed-directory selection.
    canonical = add(batch / 'RUNTIME_CANARY_flink-query.json', 'metadata/RUNTIME_CANARY_flink-query.json',
                    '497cac18011953023270043b594cec619b1c58cfff95484936c94ecc3f52abee')
    review = add(batch / 'startup_checks/FLINK_CANARY_A02_INDEPENDENT_REVIEW.json',
                 prefix + 'native-canary-a02/INDEPENDENT_REVIEW.json',
                 'e8ea0e4fcd7111646e5ed39d519eb2095530a109332917449dbda281227e8764')
    directory = batch / CANARY
    canary_source_pins = {}
    if canonical and review:
        assert canonical['passed'] is review['native_canary_passed'] is review['review_complete'] is True
        assert review['blocking_findings'] == [] and Path(canonical['directory']) == directory
        assert canonical['report_sha256'] == review['actual_native_REPORT_sha256'] == sha(directory / 'REPORT.json')
        manifest = json.loads(safe(directory / 'ARTIFACT_MANIFEST.json').read_bytes())
        assert sha(directory / 'ARTIFACT_MANIFEST.json') == review['actual_manifest_sha256']
        ledger(directory, {**manifest, 'ARTIFACT_MANIFEST.json': sha(directory / 'ARTIFACT_MANIFEST.json')})
        canary_source_pins = json.loads(safe(directory / 'PLAN.json').read_bytes())['input_snapshot']['protected_sha256']
        for name, digest in sorted(manifest.items()):
            if _canary_payload(name):
                add(directory / name, prefix + 'native-canary-a02/' + name, digest)
        add(directory / 'ARTIFACT_MANIFEST.json', prefix + 'native-canary-a02/ARTIFACT_MANIFEST.json',
            review['actual_manifest_sha256'])
    add(batch / 'startup_checks/FLINK_RUNTIME_CANARY_COMPATIBILITY_CERTIFICATE.json',
        prefix + 'native-canary-a02/COMPATIBILITY_CERTIFICATE.json',
        'b00faed0f34d174b04dc944f5a445ed6a5b80555b9cbef84334bbc740fce7d85')

    # a01 and failed install attempts are excluded controls with source ledgers, not model outcomes.
    failed = add(batch / 'startup_checks/FLINK_CANARY_A01_FAILURE_INDEPENDENT_REVIEW.json',
                 prefix + 'canary-a01-excluded/INDEPENDENT_REVIEW.json')
    if failed:
        old = batch / 'runtime_canaries/flink-query/nonmodel-full-20261220-a01'
        ledger(old, failed['manifest_preservation']['all_original_files_sha256'])
        for name in ('PLAN.json', 'REPORT.json', 'RUN_FAILURE.json', 'ARTIFACT_MANIFEST.json',
                     'EXECUTION_HELPER_SOURCE.py'):
            add(old / name, prefix + 'canary-a01-excluded/' + name,
                failed['manifest_preservation']['all_original_files_sha256'][name])
    controls(('FLINK_171_A01_PRENATIVE_FAILURE_INDEPENDENT_REVIEW.json',
              'FLINK_171_A02_FAILURE_INDEPENDENT_REVIEW.json',
              'FLINK_171_A03_FAILURE_INDEPENDENT_REVIEW.json',
              'FLINK_171_A04_FAILURE_INDEPENDENT_REVIEW.json'), 'excluded-install-controls')
    for name in ('EXECUTED_DRIVER_79be.py', 'PROBE_b740.py', 'ROOT_APPROVAL_e578_original.json'):
        add(batch / 'startup_checks/flink-amd64-install-a01-failure-review' / name,
            prefix + 'excluded-install-controls/a01-source/' + name)
    for attempt in range(1, 5):
        old = batch / ('install_canaries/flink-query/exact171-20261220-a%02d' % attempt)
        names = ('CONTROL_COPY_PROVENANCE.json',) if attempt == 1 else (
            'CONTROL_COPY_PROVENANCE.json', 'REPORT.json', 'ARTIFACT_MANIFEST.json')
        for name in names:
            add(old / name, prefix + 'excluded-install-controls/a%02d/' % attempt + name,
                role='Excluded zero-model install control; failed raw local-only; no formal score')

    # Current root approval is the sole selector for the full AMD64 installation.
    approval = add(batch / 'startup_checks/ROOT_FLINK_AMD64_INSTALL_APPROVAL.json',
                   prefix + 'amd64-frozen-install/ROOT_APPROVAL.json')
    install = add(batch / INSTALL_REVIEW, prefix + 'amd64-frozen-install/INDEPENDENT_REVIEW.json',
                  'fd982190cc4be91fc11e56a6a0e69377f347b281b91b4e0ea001b6f962f089c6')
    source_ledger = add(batch / 'startup_checks/FLINK_AMD64_INSTALL_A05_SOURCE_HASHES.json',
                        prefix + 'amd64-frozen-install/SOURCE_HASHES.json',
                        '772e2b2a9d5fdaae6bd8369263ace29dd1911d2391f5c4b76aa71ec9c74e0381')
    if approval and install and source_ledger:
        target = safe(Path(approval['output']))
        assert target == batch / 'install_canaries/flink-query/exact171-20261220-a05'
        assert Path(install['actual_source_dir']) == Path(source_ledger['output']) == target
        assert install['review_complete'] is install['installation_control_healthy'] is install['actual_x86_exact171_install_proved'] is True
        assert install['blocking_findings'] == []
        assert install['reviewed_root_approval_sha256'] == sha(batch / 'startup_checks/ROOT_FLINK_AMD64_INSTALL_APPROVAL.json')
        ledger(target, source_ledger['source_files_sha256'])
        result = json.loads(safe(target / 'REPORT.json').read_bytes())
        assert result['passed'] is True and result['model_calls'] == 0
        assert sha(target / 'REPORT.json') == install['reviewed_REPORT_sha256']
        for name, digest in sorted(source_ledger['source_files_sha256'].items()):
            p = PurePosixPath(name)
            if (len(p.parts) == 1 or (p.parts[0] == 'exec-logs' and
                    (p.name == 'INDEX.json' or re.fullmatch(r'exec_\d{3}\.(stdout|stderr)\.txt', p.name)))
                    or name in {'install-only-rollout/agent/FROZEN_AGENT_INSTALL.json',
                                'install-only-rollout/agent/install-stdout.txt'}):
                add(target / name, prefix + 'amd64-frozen-install/' + name, digest)
        for key, filename in (('reviewed_driver_sha256', 'run_install_only.py'),
                              ('reviewed_import_probe_sha256', 'entrypoint_import_probe.py')):
            add(batch / 'startup_checks/flink-amd64-install-preparation' / filename,
                prefix + 'amd64-frozen-install/source/' + filename, install[key])
    controls(tuple('flink-amd64-install-preparation/' + n for n in (
        'REQUIREMENTS_AND_EXECUTION_PLAN.json', 'NATIVE_CONFIG_API_DELTA_INDEPENDENT_REVIEW.json',
        'POPEN_GUARD_TYPE_COMPATIBILITY_INDEPENDENT_REVIEW.json',
        'SDK_BANNER_ENV_DELTA_INDEPENDENT_REVIEW.json', 'PUBLIC_PROBE_MODE_FIX_INDEPENDENT_REVIEW.json')))

    external = root / 'experiments/new-generalization-preflight-20261219'
    for name, pin in (
        ('flink_native_canary.py', 'f30d7fe8a2278d1028962fb12404d9dc06fdbb894c869542d5969b220074061d'),
        ('reconstruct_flink_canary_fixture.py', '070acae11946abaca348acf3c9296ea3dcf8142ef87b85f092c7ad7a92205590')):
        add(external / name, prefix + 'source-code/' + name, pin)
    fixture = external / 'flink_canary_fixture_reconstructed_from_trace'
    for name in ('PROVENANCE.json', 'workspace/pom.xml', *('workspace/src/main/java/clusterdata/' + j for j in JAVA)):
        add(fixture / name, prefix + 'reconstructed-control-fixture/' + name,
            canary_source_pins.get((fixture / name).relative_to(root).as_posix()),
            role='Reconstructed nonmodel control only; not an archived historical workspace or formal input')
    for name in ('certify_flink_native_canary.py', 'gpt52_frozen_agent_install.py',
                 'gpt52_azure_route_candidate.py', 'gpt52_prebody_connect_retry_azure_candidate.py',
                 'gpt52_prebody_injection_runtime_azure_candidate.py'):
        add(root / 'scripts' / name, prefix + 'source-code/' + name)
    add(root / 'experiments/stable-runtime-20261219/frozen-agent-install/R1_CONSTRAINTS_CANDIDATE.json',
        prefix + 'amd64-frozen-install/EXACT171_CONSTRAINTS.json')
    add(batch / 'frozen/flink-query/selection_provenance.json',
        prefix + 'historical-training/selection_provenance.json',
        role='Historical high train-only baseline selection; both candidate repairs reverted')
    add(root / 'experiments/gpt52-generalization-20261211/methods/skillopt/flink-query/method_result.json',
        prefix + 'historical-training/method_result.json',
        role='Original null effort label unchanged; actual39high disclosed in task review; not nine xhigh trials')

    # Capacity controls: explicit safe operator/receipt, no container payload export.
    controls(('FLINK_FIVE_CONTROL_FRESH_SCOPE_INDEPENDENT_REVIEW.json',
              'FLINK_FIVE_CONTROL_OPERATOR_INDEPENDENT_REVIEW.json',
              'ROOT_FIVE_CONTROL_EXACT_EXECUTION_APPROVAL.json'), 'capacity')
    post = add(batch / 'startup_checks/FLINK_FIVE_CONTROL_POSTOP_INDEPENDENT_REVIEW.json',
               prefix + 'capacity/POSTOP_INDEPENDENT_REVIEW.json',
               'f818fe66944d9ac28b0fbd033a7c6ef7583f1389f7512f9e828185ed4638f54c')
    if post:
        assert post['review_complete'] is post['cleanup_healthy'] is True and post['blocking_findings'] == []
        receipt = batch / 'startup_checks/flink-five-control-execution-20261220-a01'
        for rel, digest in post['source_and_receipt_hashes'].items():
            path = root / rel
            if path.parent == receipt:
                assert path.name in {'run_exact.py', 'FINAL.json', 'ORIGINAL_415_BEFORE.json',
                                     'ORIGINAL_415_AFTER.json', 'PROTECTED_75_BEFORE.json',
                                     'PROTECTED_75_AFTER.json'} or re.fullmatch(r'SNAPSHOT_(000|0[1-5])_(before|disconnected|removed)\.json', path.name)
            else:
                assert path == batch / 'startup_checks/FLINK_FIVE_CONTROL_POSTOP_LIVE_OBSERVATION.json'
            add(path, prefix + 'capacity/' + path.name, digest)

    # Shared Azure proof and fresh-key liveness are predecessor prerequisites only.
    provider = add(batch / 'PROVIDER_PREFLIGHT.json', 'metadata/PROVIDER_PREFLIGHT.json',
                   role='Shared provider prerequisite; actual route separately indexed, not a Flink outcome')
    provider_cert = add(batch / 'startup_checks/RECOVERY08_PROVIDER_COMPATIBILITY_CERTIFICATE.json',
                        prefix + 'provider-prerequisite/COMPATIBILITY_CERTIFICATE.json',
                        role='Offline compatibility certificate; zero additional model calls')
    for name, pin in (
        ('run_generalization_xhigh.py', '7b80246b99403aca570fec64036242a0281b1745f014ef481415957eedf7d5c4'),
        ('plan.json', '27a54b285a00b0871474729716d60b81611fa6be63a21227f5557edc3675b40c')):
        add(batch / 'startup_checks/attempt08-preparation/history' / name,
            prefix + 'provider-prerequisite/actual-execution-history/' + name, pin,
            role='Shared diagnostic actual execution identity, distinct from Flink validation epoch')
    add(root / 'scripts/probe_native_azure_single.py', prefix + 'provider-prerequisite/probe_native_azure_single.py',
        'b751365ea36353a892a5f8f9de1767b8daccda39c07e822f09a447de9c8b8f19',
        role='Shared historical Azure one-call diagnostic source; not a Flink formal trial')
    controls(('RECOVERY08_ACTUAL_SINGLE_AZURE_DIAGNOSTIC_INDEPENDENT_REVIEW.json',
              'RECOVERY08_ACTUAL_SINGLE_AZURE_DIAGNOSTIC_SOURCE_HASHES.json'), 'provider-prerequisite',
              role='Shared historical Azure one-model-call prerequisite evidence; excluded from nine Flink trials')
    fresh = add(batch / 'startup_checks/FLINK_FRESH_KEY_ACTUAL_INDEPENDENT_REVIEW.json',
                prefix + 'provider-prerequisite/FLINK_FRESH_KEY_ACTUAL_INDEPENDENT_REVIEW.json',
                '9e09f0aaa8f966307428f00c6e4f5ead520ef814340c60cc04e8e9695685053a',
                role='Current-key one real synthetic xhigh model call; liveness only, not a formal trial')
    for rel, digest in (fresh or {}).get('safe_publication_sources_sha256', {}).items():
        assert rel in {
            str(batch.relative_to(root)) + '/provider_probes/flink-current-key-20261220-a01/' + n
            for n in ('REQUEST.json', 'REPORT.json')
        } | {'scripts/probe_flink_provider_key.py', *(str(batch.relative_to(root)) + '/startup_checks/' + n
             for n in ('ROOT_FRESH_KEY_SINGLE_CALL_APPROVAL.json', 'FLINK_FRESH_KEY_PROBE_CODE_INDEPENDENT_REVIEW.json'))}
        add(root / rel, prefix + 'provider-prerequisite/current-key/' + Path(rel).name, digest,
            role='Safe current-key liveness record; full response local-only; not a formal trial')
    identity = {}
    if provider and provider.get('provider_profile') == 'native-AIHUBMIX-SSE-short-and-long-diagnostics-v1':
        if __package__:
            from .flink_aihubmix_publication_evidence import aihubmix_publication_evidence
        else:
            from flink_aihubmix_publication_evidence import aihubmix_publication_evidence
        identity = aihubmix_publication_evidence(root, batch, provider, add)
        missing.extend(identity.pop('missing_required_sources'))
    elif provider and provider.get('schema') == 'Flink-native-SSE-provider-preflight-v1':
        if __package__:
            from .flink_sse_publication_evidence import sse_publication_evidence
        else:
            from flink_sse_publication_evidence import sse_publication_evidence
        identity = sse_publication_evidence(root, batch, provider, add)
    elif provider:
        assert provider['passed'] is True and provider['backend_route']['requested_backend'] == 'AZUREOPENAI-default'
        assert provider['functional_reply_gate'] is provider['actual_trajectory_gate'] is provider['gateway_logs_retained'] is True
        assert provider['validation_plan_sha256'] == sha(batch / 'plan.json')
        assert provider['validation_controller_sha256'] == sha(root / 'scripts/run_generalization_xhigh.py')
        if provider_cert:
            assert provider_cert['passed'] is provider_cert['root_adopted'] is True
            assert provider['compatibility_certificate_sha256'] == sha(batch / 'startup_checks/RECOVERY08_PROVIDER_COMPATIBILITY_CERTIFICATE.json')
        identity = {'executed_controller_sha256': provider['controller_sha256'],
                    'validation_controller_sha256': provider['validation_controller_sha256'],
                    'execution_driver_sha256': provider['execution_driver_sha256'],
                    'execution_plan_sha256': provider['execution_plan_sha256'],
                    'validation_plan_sha256': provider['validation_plan_sha256'],
                    'canonical_report_sha256': sha(batch / 'PROVIDER_PREFLIGHT.json'),
                    'derived_report': True, 'scope': 'Shared provider prerequisite, not Flink outcomes',
                    'requested_backend': 'AZUREOPENAI-default', 'long_wait_fix_proven': False}
    return {'task': 'flink-query', 'ready': not missing, 'files': files,
            'missing_required_sources': missing, 'package_created': False,
            'provider_identity': identity,
            'historical_provider_identities': {
                'shared_Azure_predecessor': {'executed_controller_sha256':'7b80246b99403aca570fec64036242a0281b1745f014ef481415957eedf7d5c4',
                    'execution_plan_sha256':'27a54b285a00b0871474729716d60b81611fa6be63a21227f5557edc3675b40c',
                    'execution_driver_sha256':'b751365ea36353a892a5f8f9de1767b8daccda39c07e822f09a447de9c8b8f19',
                    'scope':'Shared historical nonstream Azure prerequisite, not current SSE proof or Flink outcomes'},
                'retained_two_nonstream': {'execution_controller_sha256':'185cfeab833cf88bef283e892445d90df9ca68ce8b6d05285ce6cc0a22b4050f',
                    'execution_plan_sha256':'c1418f9aabb6e97205a4bf16f813f215161633aa4dfd5f3b04dd848a44f90640',
                    'formal_trials':2,'raw_or_context_rewritten':False}},
            'source_json_path_policy': 'JSON source paths and full-ledger excluded entries are local provenance; generated INDEX links name only actually packaged files.',
            'excluded_payloads': ['all canary/install tasks, hidden verifier inputs and data bodies',
                                  'failed control raw (full local originals and SHA ledgers retained)',
                                  'fresh-key RESPONSE_LOCAL_ONLY.bin/json, private config and credentials',
                                  'reserves R1 scores/quarantines, ARM proof as x86 substitution',
                                  'historical high is train-only; selected baseline and both reverts remain unchanged']}
