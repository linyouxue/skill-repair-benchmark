"""Named, read-only Flink SSE delivery provenance; no private-spool export."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import re

CONTROLLER = '2e7439fbdcbf18a7c9589550f561b77e16c8666afe045b645ba35b5c4661a217'
PARENT = 'c0e5973cabecf3a8c39c814128f8448b9652bbc00a47ae707f6032ed5d8efe06'
CHILD = 'e7c5dd9200f5d688212a9fe00e0a2a5dcf2586a5cd14832710b34f8b75e8f980'
CONVERTER = '533cad085aced721bd865c97ed94e1965e9ff07b3c0938bc0469a727334a8d54'
AIHUB_CONTROLLER = '882c94d7d4f2c83dd7bd5b11d95833511b58061a10070588b19e8b8b644bf91c'
OLD_CONTROLLER = '185cfeab833cf88bef283e892445d90df9ca68ce8b6d05285ce6cc0a22b4050f'
OLD_PLAN = 'c1418f9aabb6e97205a4bf16f813f215161633aa4dfd5f3b04dd848a44f90640'
FAULT = 'startup_checks/flink-scale-r03-provider-fault-preparation'
TOP = {'FRONT_REQUEST.json', 'FRONT_RESPONSE.safe.json', 'LLM_TRAJECTORY.safe.json', 'RESULT.json', 'ROOT_APPROVAL_IDENTITY.json'}
SSE = {'BOOTSTRAP_SOURCE.py', 'CHILD_INSTALLED.json', 'EXPECTED_INSTALLATION.json',
       'ORIGINAL_SSE_CHILD_SOURCE.py', 'ORIGINAL_SSE_PARENT_SOURCE.py', 'SSE_CALLBACK_GATE.json', 'SSE_TERMINAL_GATE.json',
       'SNAPSHOT_0001_before-stop.json', 'SNAPSHOT_0002_before-stop.json',
       'SNAPSHOT_0003_after-stop.json', 'SNAPSHOT_0004_after-stop.json', 'SNAPSHOT_0005_terminal.json'}
PREBODY = {'BOOTSTRAP_SOURCE.py', 'CHILD_INSTALLED.json', 'CONNECTION_ATTEMPTS.jsonl', 'EVIDENCE_INDEX.json',
           'EXPECTED_INSTALLATION.json', 'ORIGINAL_CHILD_SOURCE.py', 'ORIGINAL_PARENT_SOURCE.py'}
SCRIPTS = {'probe_native_azure_sse.py', 'probe_native_azure_single.py', 'gpt52_sse_injection_runtime_candidate.py',
           'run_generalization_xhigh.py', 'tatu_network.py', 'gpt52_gateway_timeout.py',
           'gpt52_gateway_connection_policy.py', 'gpt52_azure_route_candidate.py', 'gpt52_frozen_agent_install.py',
           'gateway_log_retention_candidate.py', 'gpt52_prebody_connect_retry_azure_candidate.py',
           'gpt52_prebody_injection_runtime_azure_candidate.py'}


def probe_public_path(name):
    """A fixed synthetic-probe public schema, never a generic recursive tree."""
    p = PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts:
        return False
    if len(p.parts) == 1:
        return name in TOP
    if len(p.parts) == 2 and p.parts[0] == 'gateway-sse':
        return p.name in SSE
    if len(p.parts) == 2 and p.parts[0] == 'prebody-connect':
        return p.name in PREBODY
    return (name == 'gateway-logs/GATEWAY_LOG_RETENTION.json' or
            len(p.parts) == 4 and p.parts[0] == 'gateway-logs' and re.fullmatch('[0-9a-f]{32}', p.parts[1])
            and p.parts[2] in ('capture_001', 'capture_002') and p.name in ('LOG_SNAPSHOT.json', 'stderr.log', 'stdout.log'))


def sse_publication_evidence(root, batch, provider, add):
    """Append explicit safe sources through the caller's guarded add callback."""
    root, batch = Path(root), Path(batch)
    f = batch / FAULT
    base = 'metadata/flink-runtime/sse-epoch/'
    def sha(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()
    def item(p, destination, pin=None, role='Flink SSE source or control; not a formal trial'):
        return add(p, base + destination, pin, role)
    plan = json.loads((batch / 'plan.json').read_bytes())
    assert provider['schema'] == 'Flink-native-SSE-provider-preflight-v1'
    assert provider['passed'] is provider['root_adopted'] is True and provider['proposal_only'] is False
    assert provider['functional_reply_gate'] is provider['actual_trajectory_gate'] is provider['gateway_logs_retained'] is True
    assert provider['sse_terminal_gate']['passed'] is provider['sse_callback_gate']['passed'] is True
    assert provider['prebody_recovery_gate']['passed'] is True
    assert provider['validation_controller_sha256'] == plan['controller_sha256'] == CONTROLLER
    assert provider['validation_plan_sha256'] == sha(batch / 'plan.json')
    assert provider['execution_controller_sha256'] == OLD_CONTROLLER and provider['execution_plan_sha256'] == OLD_PLAN
    assert provider['sse_transport'] == plan['sse_transport']
    assert plan['sse_parent_sha256'] == plan['sse_transport']['parent_sha256'] == PARENT
    assert plan['sse_child_sha256'] == plan['sse_transport']['child_sha256'] == CHILD
    sources = [('scripts/run_generalization_xhigh_sse_candidate.py', CONTROLLER),
               ('scripts/gpt52_sse_injection_runtime_candidate.py', PARENT),
               (str((f / 'transport-candidate/gpt52_azure_sse_transport_candidate.py').relative_to(root)), CHILD),
               ('scripts/derive_full_context_training_v5.py', CONVERTER),
               ('scripts/probe_native_azure_sse.py', '76615bc27ecee3ef65167bf60f2baf1bbc88b23a128bfc399e23b70f38890448'),
               ('scripts/certify_flink_sse_environment_reuse_candidate.py', '951cb674631215d8c8a07f9bf5776bee5dea8995fdaf1adab71bef3bc3730cc3')]
    for name, pin in sources:
        item(root / name, 'source/' + Path(name).name, pin)
    reviews = [
        (f / 'controller-integration-candidate/INDEPENDENT_CONTROLLER_CODE_REVIEW_FINAL.json', 'controller/INDEPENDENT_REVIEW.json'),
        (f / 'controller-integration-candidate/ROOT_CONTROLLER_CODE_ADOPTION.json', 'controller/ROOT_CODE_ADOPTION.json'),
        (f / 'transport-parent-candidate/INDEPENDENT_PARENT_CODE_REVIEW_FINAL.json', 'parent/INDEPENDENT_REVIEW.json'),
        (f / 'transport-parent-candidate/ROOT_PARENT_CODE_ADOPTION.json', 'parent/ROOT_CODE_ADOPTION.json'),
        (f / 'azure-filter-preamble-repair/INDEPENDENT_INCREMENTAL_CODE_REVIEW_FINAL.json', 'child/INDEPENDENT_REVIEW.json'),
        (f / 'azure-filter-preamble-repair/ROOT_CODE_ADOPTION.json', 'child/ROOT_CODE_ADOPTION.json'),
        (f / 'transport-design/driver-final-independent-review/INDEPENDENT_DRIVER_CODE_REVIEW_FINAL.json', 'probe/INDEPENDENT_REVIEW.json'),
        (f / 'transport-design/ROOT_DIAGNOSTIC_DRIVER_CODE_ADOPTION.json', 'probe/ROOT_CODE_ADOPTION.json'),
        (f / 'environment-reuse-candidate/INDEPENDENT_CODE_REVIEW_FINAL.json', 'environment/INDEPENDENT_ISSUER_REVIEW.json'),
        (f / 'environment-reuse-candidate/ROOT_ISSUER_CODE_ADOPTION.json', 'environment/ROOT_ISSUER_ADOPTION.json'),
        (batch / 'startup_checks/full-context-v5-sse-epoch-preparation/INDEPENDENT_CODE_REVIEW_FINAL.json', 'context/INDEPENDENT_REVIEW.json'),
        (batch / 'startup_checks/full-context-v5-sse-epoch-preparation/ROOT_CODE_ADOPTION.json', 'context/ROOT_CODE_ADOPTION.json')]
    reviewed = {}
    for p, destination in reviews:
        reviewed[destination] = item(p, destination)
    for namespace, field, review_field, pin in (
        ('controller','controller_sha256','independent_review_sha256',CONTROLLER),
        ('parent','parent_sha256','review_sha256',PARENT),
        ('child','child_sha256','independent_review_sha256',CHILD),
        ('probe','driver_sha256','review_sha256','76615bc27ecee3ef65167bf60f2baf1bbc88b23a128bfc399e23b70f38890448'),
        ('context','source_sha256','review_sha256',CONVERTER)):
        adoption = reviewed.get(namespace + '/ROOT_CODE_ADOPTION.json')
        review_path = next(p for p,d in reviews if d == namespace + '/INDEPENDENT_REVIEW.json')
        review = reviewed.get(namespace + '/INDEPENDENT_REVIEW.json')
        if adoption and review:
            assert adoption['code_adopted'] is True and adoption[field] == pin
            assert adoption[review_field] == sha(review_path)
            assert review['review_complete'] is review['code_ready'] is True and review['blocking_findings'] == []
    cert = item(batch / 'startup_checks/FLINK_SSE_PROVIDER_COMPATIBILITY_CERTIFICATE.json',
                'provider/COMPATIBILITY_CERTIFICATE.json', provider['compatibility_certificate_sha256'])
    env = item(batch / 'startup_checks/FLINK_SSE_ENVIRONMENT_REUSE_CERTIFICATE.json', 'environment/COMPATIBILITY_CERTIFICATE.json')
    pref = json.loads((batch / 'AGENT_PREFLIGHT_flink-query.json').read_bytes())
    issuer_name = pref.get('reviewed_environment_reuse_issuer_file', 'scripts/certify_flink_sse_environment_reuse_candidate.py')
    issuer = Path(issuer_name)
    issuer = issuer if issuer.is_absolute() else root/issuer
    original_issuer = root/'scripts/certify_flink_sse_environment_reuse_candidate.py'
    assert issuer in (original_issuer,root/'scripts/certify_flink_sse_environment_reuse_attempt03.py',
                      root/'scripts/certify_flink_sse_environment_reuse_attempt04.py',
                      root/'scripts/certify_flink_fresh_cache_environment_reuse_candidate.py',
                      f/'fresh-uv-a06-recovery-preparation/certify_flink_fresh_cache_environment_reuse_attempt06_candidate.py')
    issuer_sha = pref.get('reviewed_environment_reuse_issuer_sha256','951cb674631215d8c8a07f9bf5776bee5dea8995fdaf1adab71bef3bc3730cc3')
    assert isinstance(issuer_sha,str) and re.fullmatch('[0-9a-f]{64}',issuer_sha)
    if issuer.name == 'certify_flink_sse_environment_reuse_attempt04.py':
        assert issuer_sha == '19cde37582b27988b97f99248341e872b13ff61b409cee5dbaa96e978cf68db3'
    if issuer.name == 'certify_flink_fresh_cache_environment_reuse_candidate.py':
        assert issuer_sha == '65107f3cb92a0e73585ddfc3be0f70ac083f0f454eddd58650aa4df48c901fc1'
        assert plan['fresh_uv_cache_epoch']['pending_count'] == 7
    is_a06 = issuer == f/'fresh-uv-a06-recovery-preparation/certify_flink_fresh_cache_environment_reuse_attempt06_candidate.py'
    if is_a06:
        assert issuer_sha == 'bc2dbd99cd03a3b1ac169062cc1682b100d7b888cf3ba9415c21b18f8a981402'
    item(issuer,'environment/current-issuer/' + issuer.name,issuer_sha,
         role='Actual selected environment-certificate issuer; original951 history remains separate')
    if issuer != original_issuer:
        selected = {}
        for kind in ('review','adoption'):
            field = 'reviewed_environment_reuse_issuer_' + kind
            name = Path(pref[field + '_file'])
            name = name if name.is_absolute() else root/name
            assert name.resolve().is_relative_to(f.resolve()) and name.suffix == '.json'
            assert ('REVIEW' in name.name if kind == 'review' else name.name.startswith('ROOT_') and 'ADOPTION' in name.name)
            selected[kind] = item(name,'environment/current-issuer/' + kind.upper() + '.json',pref[field + '_sha256'])
        if selected['review'] and selected['adoption']:
            assert selected['review']['review_complete'] is selected['review']['code_ready'] is True
            assert selected['review']['blocking_findings'] == []
            if is_a06:
                assert selected['adoption']['schema'] == 'Root-A06-pure-issuer-code-adoption-v1'
                assert selected['adoption']['root_adopted'] is True
                assert selected['adoption']['independent_code_input_review_sha256'] == pref['reviewed_environment_reuse_issuer_review_sha256']
            else:
                assert selected['adoption']['code_adopted'] is True
                assert selected['adoption']['independent_review_sha256'] == pref['reviewed_environment_reuse_issuer_review_sha256']
            assert selected['adoption']['issuer_sha256'] == issuer_sha
    def admission_authority(kind, basename, destination):
        field = 'reviewed_root_' + kind + '_adoption_file'
        pointer = pref.get(field)
        source = Path(pointer) if pointer else f / 'transport-activation-preparation' / basename
        if not source.is_absolute():
            source = root / source
        allowed = {f / 'transport-activation-preparation' / basename,
                   f / 'provider503-a02-recovery' / basename,
                   f / 'install-cache-a03-recovery' / basename,
                   f / 'install-cache-a04-recovery' / basename,
                   f / 'fresh-uv-a06-recovery-preparation' / ('ROOT_A06_PROVIDER_AND_ENVIRONMENT_ADOPTION.json' if kind == 'provider' else 'ROOT_A06_PLAN_AND_Q13_ADOPTION.json')}
        assert source in allowed and source.resolve().is_relative_to(f.resolve())
        assert not any(p.is_symlink() for p in (source,*source.parents) if p.is_relative_to(root))
        pin = pref.get('reviewed_root_' + kind + '_adoption_sha256')
        if pointer:
            assert isinstance(pin,str) and re.fullmatch('[0-9a-f]{64}',pin)
        value = item(source,destination,pin)
        if value and pointer:
            assert value.get('root_adopted') is True, 'New explicitly selected root authority is not adopted'
        return value
    authority = admission_authority('provider','ROOT_PROVIDER_COMPATIBILITY_ADOPTION.json','provider/ROOT_ADOPTION.json')
    plan_authority = admission_authority('plan','ROOT_PLAN_AND_QUARANTINE_ADOPTION.json','protocol/ROOT_PLAN_QUARANTINE_ADOPTION.json')
    if plan_authority:
        assert plan_authority['plan_sha256'] == provider['validation_plan_sha256']
    # Keep the initial epoch's authority files even after a later replacement adopts a new plan.
    for name in ('ROOT_PROVIDER_COMPATIBILITY_ADOPTION.json','ROOT_PLAN_AND_QUARANTINE_ADOPTION.json'):
        item(f / 'transport-activation-preparation' / name,'history-initial-SSE/' + name,
             role='Original initial SSE adoption history, not a current replacement-plan authority')
    item(root/'scripts/certify_flink_sse_environment_reuse_attempt03.py',
         'environment/history-attempt03/certify_flink_sse_environment_reuse_attempt03.py',
         '900845081b2df8155ed7532bde2755954985c2a80249e229b5b91190df8b3301',
         role='Original attempt03 issuer source; not the selected attempt04 issuer')
    for name in ('ROOT_PROVIDER_COMPATIBILITY_ADOPTION.json','ROOT_PLAN_AND_QUARANTINE_ADOPTION.json',
                 'INDEPENDENT_ISSUER_CODE_REVIEW.json','ROOT_ISSUER_CODE_ADOPTION.json'):
        item(f/'provider503-a02-recovery'/name,'history-attempt03/' + name,
             role='Original attempt03 root/source authority history, not current recovery approval')
    cache = batch/'startup_checks/flink-hatchling-cache-preparation-20261220'
    cache_records = {}
    for name in ('CACHE_INSPECTION.json','ROOT_EXACT_CACHE_REPAIR_APPROVAL.json','ROOT_EXACT_CACHE_REPAIR_RESULT.json',
                 'INDEPENDENT_POST_REPAIR_REVIEW.json','REPAIR_SCOPE_CAUSALITY_AND_INLINE_PREFLIGHT.json'):
        cache_records[name] = item(cache/name,'cache-isolation/' + name,
             role='Safe exact-cache isolation control/hash evidence; cache payload and HTTP metadata are not exported')
    cache_adoption_file = f/'install-cache-a03-recovery/ROOT_CACHE_REPAIR_ADOPTION.json'
    cache_adoption = item(cache_adoption_file,'cache-isolation/ROOT_CACHE_REPAIR_ADOPTION.json')
    if cache_adoption and all(cache_records.values()):
        assert cache_adoption['root_adopted'] is True and cache_adoption['versions_model_Skill_scorer_changed'] is False
        assert cache_adoption['independent_review_sha256'] == sha(cache/'INDEPENDENT_POST_REPAIR_REVIEW.json')
        assert cache_adoption['actual_repair_result_sha256'] == sha(cache/'ROOT_EXACT_CACHE_REPAIR_RESULT.json')
        assert cache_records['INDEPENDENT_POST_REPAIR_REVIEW.json']['review_complete'] is True
        assert cache_records['INDEPENDENT_POST_REPAIR_REVIEW.json']['cache_isolation_verified'] is True
        assert cache_records['INDEPENDENT_POST_REPAIR_REVIEW.json']['blocking_findings'] == []
        assert cache_records['ROOT_EXACT_CACHE_REPAIR_RESULT.json']['completed'] is True
        assert cache_records['ROOT_EXACT_CACHE_REPAIR_RESULT.json']['root_approval_sha256'] == sha(cache/'ROOT_EXACT_CACHE_REPAIR_APPROVAL.json')
    item(f/'install-cache-a03-fault-preparation/A04_INLINE_INSTALL_ACCEPTANCE_ADDENDUM.json',
         'cache-isolation/A04_INLINE_INSTALL_ACCEPTANCE_ADDENDUM.json',
         role='Existing fail-closed native171 inline acceptance, not a new installation execution')
    final_review = pref.get('independent_final_review_file')
    if final_review:
        path = Path(final_review)
        path = path if path.is_absolute() else root/path
        assert path.parent in (f/'transport-activation-preparation',f/'provider503-a02-recovery',
                               f/'install-cache-a03-recovery',f/'install-cache-a04-recovery',f/'fresh-uv-a06-recovery-preparation')
        assert re.fullmatch(r'[A-Z0-9_]*PREFLIGHT[A-Z0-9_]*REVIEW\.json',path.name)
        item(path,'protocol/CURRENT_INDEPENDENT_TASK_PREFLIGHT.json',pref['independent_final_review_sha256'],
             role='Current selected epoch preflight; not evidence nine formal trials completed')
    for name in ('ROOT_CONTROLLED_RECOVERY_DECISION.json', 'FLINK_SSE_FINAL_TASK_PREFLIGHT_REVIEW.json',
                 'ROOT_FORMAL_SSE_START_APPROVAL.json', 'PRE_FORMAL_HOST_OBSERVATION.json',
                 'FLINK_SSE_FINAL_PRODUCTION_GUARD_CHECK.json'):
        item(f / 'transport-activation-preparation' / name, 'protocol/' + name,
             role='Original SSE epoch admission/risk/start control; not proof all nine trials completed')
    if cert and authority:
        assert cert['passed'] is cert['root_adopted'] is True and cert['proposal_only'] is False
        assert cert['validation_controller_sha256'] == CONTROLLER and cert['validation_plan_sha256'] == provider['validation_plan_sha256']
        assert cert['actual_review_sha256'] == provider['actual_short_review_sha256'] == '044e94dc9bba95246ec3f726133f250da7bbfebe8a48dca7d0c6f56a12ab3691'
        assert cert['actual_source_ledger_sha256'] == provider['actual_short_source_ledger_sha256']
        assert authority['provider_preflight_sha256'] == sha(batch / 'PROVIDER_PREFLIGHT.json')
        if is_a06:
            assert authority['schema'] == 'Root-A06-provider-and-actual-environment-adoption-v1'
            assert authority['provider_compatibility_certificate_sha256'] == provider['compatibility_certificate_sha256']
            assert authority['controller_sha256'] == CONTROLLER
            assert authority['actual_provider_execution_identity_retained'] == {
                'execution_controller_sha256':OLD_CONTROLLER,'execution_driver_sha256':provider['execution_driver_sha256'],'execution_plan_sha256':OLD_PLAN}
        else:
            assert authority['compatibility_certificate_sha256'] == provider['compatibility_certificate_sha256']
            assert authority['validation_controller_sha256'] == CONTROLLER and authority['validation_plan_sha256'] == provider['validation_plan_sha256']
        assert authority['plan_sha256'] == provider['validation_plan_sha256']
    if env:
        assert env['environment_compatible'] is env['canary_reusable'] is True
        assert env['certificate_issuer_sha256'] == issuer_sha
        assert env['new_model_calls'] == env['new_docker_or_native_or_canary_runs'] == 0
        assert env['validation_controller_sha256'] == CONTROLLER and env['current_plan_sha256_at_validation'] == provider['validation_plan_sha256']
        assert env['execution_controller_sha256'] == OLD_CONTROLLER and env['original_execution_plan_sha256'] == OLD_PLAN
        assert authority and authority['actual_environment_certificate_sha256' if is_a06 else 'environment_reuse_certificate_sha256'] == sha(batch / 'startup_checks/FLINK_SSE_ENVIRONMENT_REUSE_CERTIFICATE.json')
    fresh_identity = None
    if 'fresh_uv_cache_epoch' in plan:
        assert issuer.name == 'certify_flink_fresh_cache_environment_reuse_candidate.py' or is_a06
        for kind, expected in (
            ('review', f/'fresh-uv-a06-recovery-preparation/independent-code-input-review/INDEPENDENT_CODE_AND_INPUT_REVIEW.json' if is_a06 else f/'install-cache-a04-recovery/independent-fresh-issuer-review/INDEPENDENT_CODE_AND_METADATA_REVIEW.json'),
            ('adoption', f/'fresh-uv-a06-recovery-preparation/ROOT_A06_ISSUER_CODE_ADOPTION.json' if is_a06 else f/'install-cache-a04-recovery/ROOT_ISSUER_CODE_ADOPTION.json')):
            pointer = Path(pref['reviewed_environment_reuse_issuer_' + kind + '_file'])
            assert (pointer if pointer.is_absolute() else root/pointer) == expected
        if is_a06:
            item(root/'scripts/certify_flink_fresh_cache_environment_reuse_candidate.py',
                 'environment/current-issuer/certify_flink_fresh_cache_environment_reuse_candidate.py',
                 '65107f3cb92a0e73585ddfc3be0f70ac083f0f454eddd58650aa4df48c901fc1',
                 role='Historical initial fresh-cache issuer651, not current A06 issuerbc2')
        if __package__:
            from .flink_fresh_cache_publication_evidence import fresh_cache_publication_evidence
        else:
            from flink_fresh_cache_publication_evidence import fresh_cache_publication_evidence
        if env:
            fresh_identity = fresh_cache_publication_evidence(root,batch,plan,env,add)
        # Retain the formerly selected A04 source/destination as explicit history.
        item(root/'scripts/certify_flink_sse_environment_reuse_attempt04.py',
             'environment/current-issuer/certify_flink_sse_environment_reuse_attempt04.py',
             '19cde37582b27988b97f99248341e872b13ff61b409cee5dbaa96e978cf68db3',
             role='Historical A04 inline-install issuer source, not the fresh-cache epoch issuer')
        for name in ('ROOT_PROVIDER_COMPATIBILITY_ADOPTION.json','ROOT_PLAN_AND_QUARANTINE_ADOPTION.json',
                     'INDEPENDENT_ISSUER_CODE_REVIEW.json','ROOT_ISSUER_CODE_ADOPTION.json'):
            item(f/'install-cache-a03-recovery'/name,'history-attempt04/' + name,
                 role='Historical A04 inline-install/source authority; not current fresh-cache approval')
    history = batch / 'startup_checks/flink-before-SSE-epoch-adoption-20261220'
    old = item(history / 'PRESERVED_CONTROL_SOURCES.json', 'history185-C141/PRESERVED_CONTROL_SOURCES.json')
    if old:
        for name in ('run_generalization_xhigh.py', 'plan.json', 'PROVIDER_PREFLIGHT.json'):
            item(history / name, 'history185-C141/' + name, old[name], role='Original nonstream185/C141 execution/protocol history, never relabelled SSE')
        assert old['run_generalization_xhigh.py'] == OLD_CONTROLLER and old['plan.json'] == OLD_PLAN
    diagnostic_identities = {}
    for profile, dirname, probe_name, review_name, review_pin, adoption_name in (
        ('short','short-probe-bac58b9b69b5-independent-review','native-azure-sse-short-bac58b9b69b5','INDEPENDENT_ACTUAL_SHORT_REVIEW.json','044e94dc9bba95246ec3f726133f250da7bbfebe8a48dca7d0c6f56a12ab3691','ROOT_SHORT_EVIDENCE_ADOPTION.json'),
        ('long','long-probe-140bab26db0e-independent-review','native-azure-sse-long-140bab26db0e','INDEPENDENT_ACTUAL_LONG_REVIEW.json','aae2b585f764b379043dd421de324648a4836a19103475867f9fbd4ac99880e7','ROOT_LONG_EVIDENCE_ADOPTION.json')):
        control = f / 'transport-activation-preparation' / dirname
        review = item(control / review_name, 'diagnostics/' + profile + '/' + review_name, review_pin)
        adopted = item(control / adoption_name, 'diagnostics/' + profile + '/' + adoption_name)
        if cert and adopted:
            expected = cert['actual_short_functional_evidence_root_adoption_sha256'] if profile == 'short' else cert['long_evidence_root_adoption_sha256']
            assert sha(control / adoption_name) == expected
        if not review:
            continue
        assert review['review_complete'] is review['diagnostic_passed'] is review['eligible_for_formal_transport_evidence'] is True
        assert review['blocking_findings'] == [] and review['execution_controller_sha256'] == OLD_CONTROLLER and review['execution_plan_sha256'] == OLD_PLAN
        ledger = item(control / 'ACTUAL_SOURCE_LEDGER.json', 'diagnostics/' + profile + '/ACTUAL_SOURCE_LEDGER.json', review['source_ledger_sha256'])
        item(control / ('ACTUAL_' + profile.upper() + '_EVIDENCE.json'), 'diagnostics/' + profile + '/ACTUAL_EVIDENCE.json', review['evidence_sha256'])
        if not ledger:
            continue
        probe = batch / 'provider_probes' / probe_name
        for rel, digest in ledger['source_files_sha256'].items():
            source = root / rel
            if source.is_relative_to(probe):
                sub = source.relative_to(probe).as_posix()
                assert probe_public_path(sub), 'Unknown synthetic probe public payload'
                target = 'diagnostics/' + profile + '/public/' + sub
            elif source == control / 'EXECUTION_PLAN.json':
                assert digest == OLD_PLAN
                target = 'diagnostics/' + profile + '/EXECUTION_PLAN.json'
            else:
                copied = control / 'execution-sources'
                assert source.is_relative_to(copied), 'Source outside exact diagnostic public roots'
                sub = source.relative_to(copied)
                assert (len(sub.parts) == 2 and sub.parts[0] == 'scripts' and sub.name in SCRIPTS
                        or sub.as_posix() == (batch.relative_to(root) / FAULT / 'transport-candidate/gpt52_azure_sse_transport_candidate.py').as_posix())
                target = 'diagnostics/' + profile + '/execution-sources/' + sub.as_posix()
            item(source, target, digest, role='One independently reviewed synthetic SSE call safe artifact; excluded from formal nine')
        result = json.loads((probe / 'RESULT.json').read_bytes())
        assert result['passed'] is True and result['frontend_requests_submitted'] == 1 and result['formal_trial'] is False
        assert sha(probe / 'RESULT.json') == review['actual_result_sha256']
        diagnostic_identities[profile] = {'result_sha256':review['actual_result_sha256'], 'review_sha256':review_pin,
                                       'executed_controller_sha256':OLD_CONTROLLER,'execution_plan_sha256':OLD_PLAN,'formal_trial':False}
    # Failed4f evidence is an attributed failure/control only; never export its model raw or failed tree.
    failure = f / 'transport-activation-preparation/short-probe-28bf4167dff0-independent-review'
    for name in ('INDEPENDENT_ACTUAL_SHORT_FAILURE_REVIEW.json','ACTUAL_SOURCE_LEDGER.json'):
        item(failure / name, 'failed4f-controls/' + name, role='First4f parser failure attribution/hash ledger; failed raw stays local')
    item(f / 'azure-filter-preamble-repair/REQUIREMENTS.json', 'failed4f-controls/REPAIR_REQUIREMENTS.json')
    identity = {'executed_controller_sha256':provider['execution_controller_sha256'],
                'validation_controller_sha256':CONTROLLER,'execution_driver_sha256':provider['execution_driver_sha256'],
                'execution_plan_sha256':OLD_PLAN,'validation_plan_sha256':provider['validation_plan_sha256'],
                'canonical_report_sha256':sha(batch / 'PROVIDER_PREFLIGHT.json'),'derived_report':True,
                'scope':'Shared provider prerequisite, not Flink outcomes','transport_epoch':plan['sse_transport']['epoch'],
                'requested_backend':'AZUREOPENAI-default','long_wait_fix_proven':False,
                'environment_issuer_file':str(issuer.relative_to(root)),'environment_issuer_sha256':issuer_sha,
                'short_and_long_synthetic_diagnostics':diagnostic_identities,
                'fresh_cache_control':fresh_identity}
    return identity


def flink_runtime_matrix_complete(root, batch, matrix):
    """A matrix is its own reviewed nine-row evidence, not package approval."""
    if not (matrix.get('review_complete') is True and matrix.get('matrix_review_complete') is True):
        return False
    assert matrix['task'] == 'flink-query'
    assert matrix['expected_trials'] == matrix['observed_trials'] == matrix['healthy_trials'] == 9
    assert matrix['missing_or_unreviewed_trials'] == 0
    plan = json.loads((batch / 'plan.json').read_bytes())
    slots = {(s['split'],s['trial']):s for s in plan['tasks']['flink-query']['slots']}
    assert len(matrix['runs']) == len(slots) == 9
    indexed = {(r['split'],r['trial']):r for r in matrix['runs']}
    assert len(indexed) == 9 and set(indexed) == set(slots)
    current_controller = plan['controller_sha256']
    assert current_controller in (CONTROLLER,AIHUB_CONTROLLER)
    controllers = []
    for key, slot in slots.items():
        row = indexed[key]
        output = Path(slot.get('output_path', str(batch / 'runs/flink-query' / slot['split'] / f"run_{slot['trial']:02d}")))
        assert output.resolve().is_relative_to((batch/'runs/flink-query').resolve())
        assert not any(p.is_symlink() for p in (output,*output.parents) if p.is_relative_to(root))
        audit_file = output / 'INDEPENDENT_AUDIT.json'
        audit = json.loads(audit_file.read_bytes())
        assert (Path(row['output']) if Path(row['output']).is_absolute() else root/row['output']).resolve() == output.resolve()
        assert row['attempt'] == slot.get('attempt',1) and row['audit_sha256'] == hashlib.sha256(audit_file.read_bytes()).hexdigest()
        assert row['execution_controller_sha256'] == audit['execution_controller_sha256']
        assert row['execution_plan_sha256'] == audit['execution_plan_sha256']
        assert row['execution_controller_sha256'] in (OLD_CONTROLLER,current_controller)
        controllers.append(row['execution_controller_sha256'])
    assert controllers.count(OLD_CONTROLLER) == 2 and controllers.count(current_controller) == 7
    return True


def flink_run_epoch_fields(source, audit):
    """Expose only audited epoch identity and an optional safe cap scalar review."""
    controller = audit['execution_controller_sha256']
    assert controller in (OLD_CONTROLLER,CONTROLLER,AIHUB_CONTROLLER)
    sse = controller != OLD_CONTROLLER
    if sse:
        for name in ('EXECUTION_PLAN.json','EXECUTION_RECEIPT.json','SSE_TRANSPORT_GATE.json'):
            assert hashlib.sha256((source/name).read_bytes()).hexdigest() == audit['source_files_sha256'][name]
        receipt = json.loads((source/'EXECUTION_RECEIPT.json').read_bytes())
        archived_raw = (source/'EXECUTION_PLAN.json').read_bytes()
        archived = json.loads(archived_raw)
        assert hashlib.sha256(archived_raw).hexdigest() == audit['execution_plan_sha256']
        assert archived['controller_sha256'] == controller
        assert receipt['controller_sha256'] == controller and receipt['execution_plan_sha256'] == audit['execution_plan_sha256']
        assert receipt['actual_execution_not_validation_relabel'] is True
        if controller == AIHUB_CONTROLLER:
            assert archived['provider_route']['requested_backend'] == 'AIHUBMIX-default'
            assert archived['sse_transport']['epoch'] == receipt['sse_transport']['epoch'] == 'flink-fixed-AIHUBMIX-SSE-v1'
            assert archived['sse_transport']['child_sha256'] == '3cc0f2f2007fcdd8d7f2ab977c7b153fc61b48254f06fea17453e7b6c701efe1'
            assert archived['sse_transport']['parent_sha256'] == 'f7b147f2643f0d7565336169a54277bafbb5cad098ebdfb729641feef0fedb49'
    else:
        assert audit['execution_plan_sha256'] == OLD_PLAN
    cap = audit.get('provider_evidence',{}).get('actual_sdk_output_cap')
    safe_cap = {'state':'unknown','formal_cap_inferred_from_probe':False}
    if cap is not None:
        assert isinstance(cap,dict) and cap.get('state') in ('present','absent','unknown')
        assert set(cap) <= {'state','field','value','source_sha256'}
        if cap['state'] == 'present':
            assert cap['field'] in ('max_tokens','max_completion_tokens','max_output_tokens')
            assert type(cap['value']) is int and cap['value'] > 0
        else:
            assert cap.get('field') is None and cap.get('value') is None
        assert isinstance(cap.get('source_sha256'),str) and re.fullmatch('[0-9a-f]{64}',cap['source_sha256'])
        safe_cap.update(cap)
    return {'execution_controller_sha256':controller,'execution_plan_sha256':audit['execution_plan_sha256'],
            'transport_epoch':('fixed-AIHUBMIX-SSE' if controller==AIHUB_CONTROLLER else 'fixed-Azure-SSE') if sse else 'retained-nonstream',
            'frontend_stream':False,'upstream_stream':sse,
            'execution_plan_snapshot':'EXECUTION_PLAN.json' if sse else None,
            'execution_receipt':'EXECUTION_RECEIPT.json' if sse else None,
            'formal_output_cap':safe_cap,'raw_SSE_private_local_only':True}
