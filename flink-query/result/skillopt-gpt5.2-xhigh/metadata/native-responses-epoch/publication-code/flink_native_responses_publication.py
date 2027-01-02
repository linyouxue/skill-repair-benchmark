"""Flink-only, explicit read-only publication contract. Import performs no I/O.

Historical Chat context metadata is preserved outside the primary cohort. Native Responses companions
require a separately frozen/reviewed/adopted V7 runtime loader, never the pure
projection core alone. Full private transport payloads are never inventory inputs.
"""
import csv
import ast
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import types

HERE = Path(__file__).absolute().parent
ROOT = HERE.parents[5]
BATCH_REL = 'experiments/gpt52-generalization-xhigh-20261219'
EPOCH_REL = BATCH_REL + '/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation'
OLD_CONTROLLER = '185cfeab833cf88bef283e892445d90df9ca68ce8b6d05285ce6cc0a22b4050f'
OLD_PLAN = 'c1418f9aabb6e97205a4bf16f813f215161633aa4dfd5f3b04dd848a44f90640'
HISTORICAL_INVENTORY_SHA = '2bcd94290286e0ebb91fdd135f66e65be3573ee020a353c60c67a44b9318d782'
OLD_CONTEXT_ROWS_SHA = 'dedd62a2458acd3b4d943981d2d95ef05011d16d5f1499bf49dac59e311cefc4'
PROFILES = {'C3-first': {'controller_file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/formal-native-responses-v2-lifecycle-controller-candidate/run_generalization_native_responses_candidate.py', 'controller_sha256': 'b6f308f209c452449dcfa23ca4053c4ec36709aae66890ad58b582c0291dff6d', 'plan_sha256': '964037e6afbeffe2696c09240cb5806e45304efc540d001f18ff84be54df9270', 'converter_file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/full-context-v7-posthoc-runtime-wrapper-candidate/derive_full_context_training_v7_runtime.py', 'converter_sha256': 'ef241fe16b1daff1eefdb7ce232bc923c8cd0c38758f7b05ea1264a48fb210b3', 'core_file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/full-context-v7-preparation/derive_full_context_training_v7.py', 'core_sha256': 'b3f83ac7d5eb69755cc8dfb2175400d4a37bcdc1d04da9a1e705734c45f26467', 'review_file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/full-context-v7-posthoc-runtime-wrapper-candidate/INDEPENDENT_CODE_REVIEW.json', 'review_sha256': '15a07aa47baed4c72ba7a4848bfca93c8f2e2ebe0792d56e25c012050c72a51e', 'root_adoption_file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/full-context-v7-posthoc-runtime-wrapper-candidate/ROOT_CONVERTER_CODE_ADOPTION.json', 'root_adoption_sha256': '00f86adf505a7a9e7f80005948991e03a3574eb26f502a8c56a091d241bc9874', 'pins': {'core': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/full-context-v7-preparation/derive_full_context_training_v7.py', 'sha256': 'b3f83ac7d5eb69755cc8dfb2175400d4a37bcdc1d04da9a1e705734c45f26467'}, 'controller': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/formal-native-responses-v2-lifecycle-controller-candidate/run_generalization_native_responses_candidate.py', 'sha256': 'b6f308f209c452449dcfa23ca4053c4ec36709aae66890ad58b582c0291dff6d'}, 'gate': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/formal-native-responses-v2-controller-candidate/native_responses_formal_gate.py', 'sha256': '7a96558dc9c8d5f7e3c6243c4753536a581836465e48a6a95e114bf4be31f13b'}, 'bundle': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-runtime-v2-lifecycle-candidate/native_responses_call_bundle.py', 'sha256': 'f36fe762f5e0ef2775a2263e0ce00d46b8dad51563fd4d69cbe76829daf2c526'}, 'validator': {'file': 'skill-repair-benchmark/.agents/skills/benchflow-experiment-review/scripts/validate_run_artifacts.py', 'sha256': '3b04e627f6dc3c5bfc47825f0c7cc838f3fbf4cb8ed03afc4e42358e5c609215'}, 'task_digest_source': {'file': 'skill-repair-benchmark/src/benchflow/_utils/task_authoring/__init__.py', 'sha256': '6eb569b103fa449dec9ad4a93816e9258d216a3806e1ba5b18ba0ca5eb92d864'}, 'parent': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-runtime-v2-lifecycle-candidate/native_responses_runtime_parent.py', 'sha256': '5a9527de4a62f75da85576e1151defc7f8d5003219e2dd7a8d1e5c443a8ab8e0'}, 'capture': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-runtime-v2-candidate/native_responses_capture.py', 'sha256': '6cf23222566ea1d6c869d99f984c93d01950f9ba88a5a3e0a01a5273fcbd7532'}, 'plane': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-plane-guard-v2-candidate/plane_guard.py', 'sha256': 'd2b775d972bc7f578da4c6b1ab35d4a13078584d85266d4d45d4b555d45c4b19'}, 'post': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-owned-retry-lifecycle-candidate/native_responses_post.py', 'sha256': 'f1b9e1a8702f2e8f43c81f9c5688a3b2a680db8fa9d75fe7d8f3deae91043686'}}}, 'C4-checker': {'controller_file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/formal-native-responses-v2-dto-checker-controller-candidate/run_generalization_native_responses_candidate.py', 'controller_sha256': '4d59e194774e86d17eb0329bad024e69927719605146ac2654ada97eb865feee', 'plan_sha256': '27a63d5e672b95eb15bf52de59eccf213ce1042f0ca9320f376ae29345c09ad9', 'converter_file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/full-context-v7-dto-checker-runtime-wrapper-candidate/derive_full_context_training_v7_runtime.py', 'converter_sha256': '12fda2c0977e665cd1748b9fab2311baf21d2fd93d867be2249f951f495a7737', 'core_file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/full-context-v7-preparation/derive_full_context_training_v7.py', 'core_sha256': 'b3f83ac7d5eb69755cc8dfb2175400d4a37bcdc1d04da9a1e705734c45f26467', 'review_file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/full-context-v7-dto-checker-runtime-wrapper-candidate/INDEPENDENT_CODE_REVIEW.json', 'review_sha256': '4282e5577ccaab6a42905b8fb4d4dd87aaba416111d1b0fbc0a31ad1db96cc44', 'root_adoption_file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/full-context-v7-dto-checker-runtime-wrapper-candidate/ROOT_CONVERTER_CODE_ADOPTION.json', 'root_adoption_sha256': '5fe84869753a11a7cc8c2120742c68ae9d5a3054a17395392c8ec2f6ec1936bb', 'pins': {'core': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/full-context-v7-preparation/derive_full_context_training_v7.py', 'sha256': 'b3f83ac7d5eb69755cc8dfb2175400d4a37bcdc1d04da9a1e705734c45f26467'}, 'controller': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/formal-native-responses-v2-dto-checker-controller-candidate/run_generalization_native_responses_candidate.py', 'sha256': '4d59e194774e86d17eb0329bad024e69927719605146ac2654ada97eb865feee'}, 'gate': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/formal-native-responses-v2-controller-candidate/native_responses_formal_gate.py', 'sha256': '7a96558dc9c8d5f7e3c6243c4753536a581836465e48a6a95e114bf4be31f13b'}, 'bundle': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-message-phase-posthoc-validator-candidate/native_responses_call_bundle.py', 'sha256': 'a21a98dcbdfae9c066b4a838505de9339f1405cd7a1b8edb1810a0c75c404101'}, 'validator': {'file': 'skill-repair-benchmark/.agents/skills/benchflow-experiment-review/scripts/validate_run_artifacts.py', 'sha256': '3b04e627f6dc3c5bfc47825f0c7cc838f3fbf4cb8ed03afc4e42358e5c609215'}, 'task_digest_source': {'file': 'skill-repair-benchmark/src/benchflow/_utils/task_authoring/__init__.py', 'sha256': '6eb569b103fa449dec9ad4a93816e9258d216a3806e1ba5b18ba0ca5eb92d864'}, 'parent': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-runtime-v2-lifecycle-candidate/native_responses_runtime_parent.py', 'sha256': '5a9527de4a62f75da85576e1151defc7f8d5003219e2dd7a8d1e5c443a8ab8e0'}, 'capture': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-runtime-v2-candidate/native_responses_capture.py', 'sha256': '6cf23222566ea1d6c869d99f984c93d01950f9ba88a5a3e0a01a5273fcbd7532'}, 'plane': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-plane-guard-v2-candidate/plane_guard.py', 'sha256': 'd2b775d972bc7f578da4c6b1ab35d4a13078584d85266d4d45d4b555d45c4b19'}, 'post': {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-owned-retry-lifecycle-candidate/native_responses_post.py', 'sha256': 'f1b9e1a8702f2e8f43c81f9c5688a3b2a680db8fa9d75fe7d8f3deae91043686'}}}}
FIRST = {'output': 'experiments/gpt52-generalization-xhigh-20261219/runs/flink-query/scale/run_01_attempt_03', 'audit_sha256': '8253ca0a40bb1cad2533697369821a3932440530fb8ae5a0dba54c64d30bfcaa', 'certificate_file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-message-phase-posthoc-validator-candidate/ROOT_SCALE_R01_A03_POSTHOC_COMPATIBILITY.json', 'certificate_sha256': 'f4321cfd7059f78a07eda38458cc384b23306b3db14efcc39bf54fa51837f079', 'validator_sha256': 'a21a98dcbdfae9c066b4a838505de9339f1405cd7a1b8edb1810a0c75c404101', 'context_manifest_sha256': 'e330d480bc0e23ea4f7a7b9cd4820e6f44fd3c47a3e9ef67f7a3af861dea57bb', 'context_review_sha256': 'ab867b05aea51747b8c8b26e68c366d2a1c0e481216f3286912af813255e2166', 'context_adoption_sha256': 'd154a94e81a4c4485f001766e9c77ad89f4f75a9ecaff2e4cef4cdeb04d531c9'}
CONTROLLER = PROFILES['C4-checker']['controller_sha256']
CONTROLLER_REL = PROFILES['C4-checker']['controller_file']
V7_BINDING = PROFILES['C4-checker']
NEW_PUBLIC_SOURCES_SHA = '568e2a3c0ed3c05ebb5f5400bffea63530af64101163e427cc890f0611158ada'
MONITORS = {'C3-first': [{'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/lifecycle-one-slot/run_one_trial.py', 'sha256': '3f96aca5aa50f27e51b987c727350f8aebe516152a1e61722b5dca586bab59ea'}], 'C4-checker': [{'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/lifecycle-one-slot/run_one_trial_dto.py', 'sha256': '2c247ee53f2fd44ebdf1c3b36fd591b53eee2051d6a5301debdbe21a71ca0320'}, {'file': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/lifecycle-one-slot/run_one_trial_dto_default_slots.py', 'sha256': 'f7fb3301e58ea7746f46e45ce76a8e8f1cbc915d01fe099fbf43a35a3c84e0c0'}]}
TASK = 'flink-query'
METHOD = 'skillopt-gpt5.2-xhigh'
NATIVE_PROTOCOL = 'NativeV2'
PRIMARY_REGISTRY = 'CONTEXT_COMPANIONS_flink-query_native_v2.json'
PRIMARY_MATRIX = 'RUNTIME_VERSION_MATRIX_flink-query_native_v2.json'
ALIASES = {'benchflow-ai360-gpt-5.2-responses-bridge', 'gpt-5.2-responses-bridge'}
MUTABLE_HISTORICAL = {BATCH_REL + '/' + name for name in (
    'plan.json', 'AGENT_PREFLIGHT_flink-query.json', 'PROVIDER_PREFLIGHT.json',
    'AUDIT_flink-query.json')}
OLD_SLOTS = {('scale', 1), ('scale', 2)}
OLD_AUDITS = {('scale', 1): 'bf3c276bcab1a91da2cdfba823daf845bb7a7ed5dd6ddc2b33b3250594a337d4',
              ('scale', 2): 'f6d5527d1ad3e6de4a3a950bc359109c7d6aa6cce7a1ac6863211ea40c8e3fe4'}
DISCLOSURE = ('The pre-fixed primary cohort consists of all nine independent NativeV2 trials (three groups by three), '
    'not a mixture of two Chat and seven Responses trials. Historical high training selected the frozen Skill using training data only. '
    'Two earlier Chat-bridge runs retain their original native rewards, audits and V3/V4 contexts as historical metadata references. '
    'Their generic tool-error headers were omitted by the Chat-oriented native prehook, while the detailed outputs were retained; '
    'the causal effect on scores is unknown. They were not relabeled as model-zero/infrastructure failures or discarded by score. '
    'NativeV2 uses a different API and effective context path, preserves both same-call-ID error-output items and opaque values, '
    'and has eight owned capture hooks with source-bound preservation markers. This is not an isolated effort or transport-only effect estimate. '
    'Original absent/null caps stay unspecified; no diagnostic cap is inferred. Synthetic functionality does not prove the 900-second boundary, '
    'permanent stability or a remote root-cause repair. All valid low/zero scores and normal parent-budget terminations remain. '
    'Full native ACP/LLM/results, actual Java/build outputs and audited source/resource evidence remain in each primary run. '
    'V7 per-call companions preserve full logged typed request/frontend/provider data and original usage, not an invented flat episode. '
    'Official Prime projections can merge same-call-ID tool messages and omit typed reasoning; they remain linked lossy artifacts, '
    'never a substitute for native JSON/V7 or a direct-SFT-ready claim. First C3 execution retains its original false local ENV/transport gates; only its exact root-certified offline DTO phase:null comparison and separate native/context audits establish acceptance. The other eight C4 runs use the corrected offline checker at execution. This validation difference is disclosed, not rewritten as a request-protocol change. Monitor C4 retains a legacy C3 human label; actual worker argv, controller SHA and receipt determine execution. Private SSE/full gateway bodies, failed raw, cache payloads and credentials stay local.')


def require(value, code):
    if not value:
        raise AssertionError(code)


def v7_ready():
    return all(all(type(binding.get(role+'_sha256')) is str and re.fullmatch('[0-9a-f]{64}',binding[role+'_sha256'])
        for role in ('controller','converter','core','review','root_adoption')) for binding in PROFILES.values())



def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def safe(root, value):
    root = Path(root).absolute()
    path = Path(value)
    path = path if path.is_absolute() else root/path
    require(path.is_relative_to(root), 'source_outside_workspace')
    parts = path.relative_to(root).parts
    require('..' not in parts and not any(x in {'.local', '.aws', 'runtime_uv_caches', 'uv_cache'} or x.startswith('.env') for x in parts), 'private_or_cache_source')
    require(not any(x.is_symlink() for x in (path, *path.parents) if x.is_relative_to(root)), 'source_symlink')
    require(path.resolve().is_relative_to(root.resolve()), 'resolved_source_escape')
    return path


def document(root, value, pin=None):
    path = safe(root, value)
    require(path.is_file(), 'required_public_evidence_missing')
    require(pin is None or sha(path) == pin, 'public_evidence_hash_changed')
    return json.loads(path.read_bytes())


def controller(root, profile='C4-checker'):
    binding=PROFILES[profile];path=safe(root,binding['controller_file'])
    require(sha(path)==binding['controller_sha256'],'controller_source_changed')
    module=types.ModuleType('reviewed_native_responses_publication_'+profile.replace('-','_'));module.__file__=str(path)
    exec(compile(path.read_bytes(),str(path),'exec'),module.__dict__)
    return module


def execution_profile(audit):
    matches=[name for name,binding in PROFILES.items() if binding['controller_sha256']==audit.get('execution_controller_sha256')]
    require(len(matches)==1,'non_NativeV2_primary_execution')
    name=matches[0]
    if name=='C3-first':
        require(audit.get('split')=='scale' and audit.get('trial')==1 and audit.get('attempt')==3,'C3_only_exact_first')
    else:
        require((audit.get('split'),audit.get('trial'))!=('scale',1),'C4_cannot_replace_retained_C3_first')
    return name


def posthoc_first(source,audit,*,root=ROOT):
    require(execution_profile(audit)=='C3-first','posthoc_first_only')
    require(safe(root,source)==safe(root,FIRST['output']) and sha(safe(root,source)/'INDEPENDENT_AUDIT.json')==FIRST['audit_sha256'],'posthoc_exact_native_audit')
    require(audit.get('healthy') is True and audit.get('review_complete') is True and audit.get('blocking_findings')==[],'posthoc_requires_full_native_audit')
    certificate=document(root,FIRST['certificate_file'],FIRST['certificate_sha256'])
    require(certificate['root_adopted'] is certificate['passed'] is certificate['posthoc_transport_validation_passed'] is True,'posthoc_root_validation')
    require(certificate['whole_run_healthy_decided'] is False,'posthoc_not_a_native_audit')
    require(safe(root,certificate['run_root'])==safe(root,source) and certificate['rollout_id']==audit['rollout_id'],'posthoc_run_identity')
    require(certificate['executed_controller_sha256']==PROFILES['C3-first']['controller_sha256'] and certificate['executed_plan_sha256']==audit['execution_plan_sha256']==PROFILES['C3-first']['plan_sha256'],'posthoc_executed_identity')
    require(certificate['executed_bundle_sha256']==PROFILES['C3-first']['pins']['bundle']['sha256'],'posthoc_original_bundle')
    return certificate


def local_gate(source,audit,name,passed):
    if passed is True:return True
    require(name=='ENVIRONMENT_ACCEPTANCE.json','input_or_output_failure_not_waived')
    cert=posthoc_first(source,audit)
    original=cert['original_environment_acceptance']
    require(cert['original_environment_passed'] is False and sha(Path(source)/name)==original['sha256'],'posthoc_original_ENV_unchanged')
    return True



def profile_gate(event,audit):
    name=execution_profile(audit)
    result=controller(ROOT,name).load_native_component('gate').callback_gate([event])
    require(result['passed'] is True,'native_callback_profile')
    return True


def native_epoch_fields(source,audit,*,root=ROOT):
    source=safe(root,source);name=execution_profile(audit);binding=PROFILES[name];c=controller(root,name)
    audited=audit['source_files_sha256']
    plan=document(root,source/'EXECUTION_PLAN.json',audited['EXECUTION_PLAN.json'])
    receipt=document(root,source/'EXECUTION_RECEIPT.json',audited['EXECUTION_RECEIPT.json'])
    gate=document(root,source/'NATIVE_RESPONSES_TRANSPORT_GATE.json',audited['NATIVE_RESPONSES_TRANSPORT_GATE.json'])
    require(sha(source/'EXECUTION_PLAN.json')==audit['execution_plan_sha256']==receipt['execution_plan_sha256']==binding['plan_sha256'],'execution_plan_binding')
    require(plan['controller_sha256']==receipt['controller_sha256']==binding['controller_sha256'],'execution_not_validation')
    require(receipt['actual_execution_not_validation_relabel'] is True,'execution_relabel')
    require(plan['native_responses_transport']==receipt['native_responses_transport']==c.sse_transport_contract(),'native_transport_contract')
    expected={key:sha(safe(root,rel)) for key,rel in c.SOURCE_FILES.items()}
    require(len(expected)==14 and receipt['source_sha256']==expected,'execution_source14')
    if name=='C3-first':
        cert=posthoc_first(source,audit,root=root)
        require(cert['executed_source_sha256']==expected,'posthoc_execution_source14')
        original=cert['original_transport_gate']
        require(gate['passed'] is cert['original_environment_passed'] is False and sha(source/'NATIVE_RESPONSES_TRANSPORT_GATE.json')==original['sha256'],'posthoc_original_false_gate')
        require(gate['failure_classes']==['native_Responses_terminal_evidence_invalid'],'posthoc_only_observed_failure')
        count=cert['validated_call_count'];require(type(count)is int and count==2,'posthoc_exact_two_calls')
        # Full native audit and actual context review separately establish overall health.
        # The original compact false gate is never rewritten to contain missing fields.
        pid=None
    else:
        require(audit['execution_source_sha256']==expected,'audited_execution_source14')
        require(gate['passed'] is True and gate['runtime_lifecycle_gate']['passed'] is True and gate['failure_classes']==[],'native_terminal_gate')
        require(type(gate['callbacks'])is int and gate['callbacks']>0 and gate['callbacks']==gate['httpx_send_entries']==len(gate['requests']),'per_call_count')
        require(all(x.get('passed')is True for x in gate['requests']),'per_call_bundle')
        require(gate['old_Chat_prebody_or_SSE_helpers_installed'] is False,'legacy_helper_installed')
        count=gate['callbacks'];pid=gate['actual_proxy_pid'];require(type(pid)is int and pid>0,'actual_proxy_pid')
    monitor=document(root,source/'OUTER_MONITOR_EXECUTION.json',audited['OUTER_MONITOR_EXECUTION.json'])
    require(monitor['worker_controller_sha256']==binding['controller_sha256'] and monitor['plan_sha256']==binding['plan_sha256'],'monitor_actual_identity')
    argv=monitor['worker_argv'];require(type(argv)is list and str(safe(root,binding['controller_file'])) in argv and '--worker' in argv,'monitor_actual_argv')
    allowed=[entry for entry in MONITORS[name] if safe(root,entry['file'])==safe(root,monitor['monitor_source']) and entry['sha256']==monitor['monitor_sha256']]
    require(len(allowed)==1,'monitor_source')
    monitor_pin=allowed[0]['sha256']
    require(sha(safe(root,allowed[0]['file']))==monitor_pin,'monitor_source')
    require(monitor['automatic_next_trial'] is False and type(monitor['signals_sent'])is int and monitor['signals_sent']==0,'one_slot_no_automatic_next_or_signal')
    return {'execution_controller_sha256':binding['controller_sha256'],'execution_plan_sha256':audit['execution_plan_sha256'],
        'execution_source_sha256':expected,'transport_epoch':plan['native_responses_transport']['epoch'],'primary_protocol':NATIVE_PROTOCOL,'API_protocol':'native-Responses',
        'effective_context_epoch':'NativeV2-full-input-preserved-V7','frontend_stream':False,'upstream_stream':True,
        'execution_plan_snapshot':'EXECUTION_PLAN.json','execution_receipt':'EXECUTION_RECEIPT.json','per_call_evidence':'NATIVE_RESPONSES_TRANSPORT_GATE.json',
        'execution_checker_sha256':expected['native_responses_bundle_sha256'],'offline_posthoc_validation':name=='C3-first','original_transport_gate_passed':gate['passed'],
        'actual_proxy_pid':pid,'validated_provider_exchanges':count,'outer_monitor_sha256':monitor_pin,'outer_actual_entrypoint_human_label':monitor['actual_entrypoint'],
        'outer_execution_identity_authority':'worker_argv/controller SHA/receipt and archived plan; legacy human label is not execution identity',
        'formal_output_cap':{'state':'no-effective-numeric-cap','absent_or_null_preserved':True,'formal_cap_inferred_from_probe':False},
        'raw_SSE_private_local_only':True,'origin_evidence_is_HTTPX_entry_not_TCP_receipt':True}



def effective_slot_output(root,batch,slot):
    # Same finite default as the exact C4.runpath: omission only. Explicit
    # None/invalid values are never silently converted to a default.
    require(slot['split'] in ('scale','stages','combined') and type(slot['trial'])is int and slot['trial'] in (1,2,3),'slot_identity')
    default=Path(batch)/'runs'/TASK/slot['split']/('run_%02d'%slot['trial'])
    value=slot.get('output_path',str(default))
    require(type(value)is str and bool(value),'explicit_output_path_type')
    selected=Path(value)
    require(selected.is_absolute(),'slot_output_must_be_absolute')
    require(selected.resolve().is_relative_to(Path(batch).resolve()),'slot_output_outside_batch')
    return safe(root,selected)


def matrix_complete(root, batch, matrix):
    if not (matrix.get('review_complete') is True and matrix.get('matrix_review_complete') is True):
        return False
    require(matrix['primary_protocol'] == NATIVE_PROTOCOL and matrix['task'] == TASK and matrix['expected_trials'] == matrix['observed_trials'] == matrix['healthy_trials'] == 9 and matrix['missing_or_unreviewed_trials'] == 0, 'matrix_counts')
    plan = document(root, Path(batch)/'plan.json')
    slots = {(r['split'], r['trial']): r for r in plan['tasks'][TASK]['slots']}
    rows = {(r['split'], r['trial']): r for r in matrix['runs']}
    require(len(rows) == len(matrix['runs']) == len(slots) == 9 and set(rows) == set(slots), 'matrix_slots')
    registry=document(root,Path(batch)/PRIMARY_REGISTRY)
    contexts={(r['split'],r['trial']):r for r in registry['runs']}
    require(len(contexts)==len(registry['runs'])==9 and set(contexts)==set(slots),'matrix_contexts_nine')
    counts = {b['controller_sha256']: 0 for b in PROFILES.values()}
    for key, row in rows.items():
        slot = slots[key]; out = effective_slot_output(root,batch,slot)
        audit = document(root, out/'INDEPENDENT_AUDIT.json', row['audit_sha256'])
        require(safe(root, row['output']) == out and row['attempt'] == slot.get('attempt', 1), 'matrix_selected_attempt')
        fields = native_epoch_fields(out, audit, root=root)
        require(row['execution_controller_sha256'] == fields['execution_controller_sha256'] and row['execution_plan_sha256'] == fields['execution_plan_sha256'], 'matrix_execution_identity')
        require(row['primary_protocol'] == NATIVE_PROTOCOL and row['API_protocol'] == fields['API_protocol'] and row['effective_context_epoch'] == fields['effective_context_epoch'], 'matrix_protocol_disclosure')
        for field in ('execution_checker_sha256','offline_posthoc_validation','original_transport_gate_passed','outer_monitor_sha256'):
            require(type(row[field]) is type(fields[field]) and row[field]==fields[field],'matrix_checker_or_monitor_binding')
        record=contexts[key]
        require(row['context_manifest_sha256']==record['manifest_sha256'] and row['context_audit_sha256']==record['context_audit_sha256'] and row['context_root_adoption_sha256']==record['root_adoption_sha256'],'matrix_context_binding')
        counts[fields['execution_controller_sha256']] += 1
    require(counts == {PROFILES['C3-first']['controller_sha256']:1,PROFILES['C4-checker']['controller_sha256']:8}, 'matrix_one_C3_eight_C4_native_v2')
    return True



def not_training(adoption,audit):
    name=execution_profile(audit)
    if name=='C3-first':
        require(adoption['direct_training_approved'] is False,'C3_not_training')
    else:
        require(adoption['direct_training_authorized_or_validated'] is False,'C4_not_training')
    return True


def context_adoption(record,manifest,review,adoption,audit,candidate,views,*,root=ROOT):
    name=execution_profile(audit)
    require(sha(safe(root,candidate)/'MANIFEST.json')==record['manifest_sha256'] and sha(safe(root,views))==record['context_views_sha256'],'context_actual_artifact_hashes')
    if name=='C3-first':
        require(record['manifest_sha256']==FIRST['context_manifest_sha256'] and record['context_audit_sha256']==FIRST['context_review_sha256'] and record['root_adoption_sha256']==FIRST['context_adoption_sha256'],'C3_exact_adopted_context')
        require(safe(root,adoption['run_output'])==safe(root,FIRST['output']) and adoption['rollout_id']==audit['rollout_id'],'C3_context_adoption_run')
        require(adoption['execution_controller_sha256']==audit['execution_controller_sha256'] and adoption['execution_plan_sha256']==audit['execution_plan_sha256'] and adoption['native_audit_sha256']==record['native_audit_sha256']==FIRST['audit_sha256'],'C3_context_adoption_execution')
        require(adoption['executed_bundle_sha256']==PROFILES['C3-first']['pins']['bundle']['sha256'] and adoption['validation_only_checker_sha256']==FIRST['validator_sha256'] and adoption['posthoc_compatibility_sha256']==FIRST['certificate_sha256'],'C3_context_posthoc_binding')
        require(adoption['original_ENVfalse_retained'] is adoption['original_transportfalse_retained'] is True,'C3_original_gates_preserved')
        require(review['native_audit_sha256']==FIRST['audit_sha256'] and safe(root,review['run_output'])==safe(root,FIRST['output']) and review['rollout_id']==audit['rollout_id'],'C3_context_review_execution')
    else:
        require(safe(root,adoption['candidate_directory'])==safe(root,candidate),'C4_context_candidate_directory')
        require(adoption['context_views_sha256']==record['context_views_sha256'] and adoption['converter_sha256']==record['converter_sha256'],'C4_context_artifact_bindings')
    require(adoption['manifest_sha256']==record['manifest_sha256'] and adoption['independent_review_sha256']==record['context_audit_sha256'],'context_adoption_review')
    require(adoption['exchange_views']==manifest['exchange_view_count'] and not_training(adoption,audit),'context_count_and_no_SFT')
    return True


def aggregate_entry(aggregate,indexed,split,trial,auditfile,audit,out,*,root=ROOT):
    if aggregate.get('review_complete') is not True:
        # Inspection can count independently audited new runs while a historical
        # partial index remains intact. Pending aggregate always blocks stage.
        return True
    require(aggregate.get('primary_protocol')==NATIVE_PROTOCOL and aggregate.get('historical_Chat_reference_count')==2,'complete_task_primary_protocol')
    ar=indexed.get((split,trial))
    require(ar and ar['audit_sha256']==sha(auditfile),'complete_task_audit_index')
    require(safe(root,ar['audit_file'])==safe(root,auditfile) and safe(root,ar['output'])==safe(root,out),'complete_task_index_paths')
    require(ar['rollout_id']==audit['rollout_id'] and ar['native_reward']==audit['native_reward'] and ar['healthy'] is True,'complete_task_index_native_result')
    return True

def verify_context_converter(record,manifest,adoption,audit,*,root=ROOT):
    name=execution_profile(audit);binding=PROFILES[name];converter=safe(root,record['converter_file'])
    require(v7_ready(),'V7_runtime_source_review_and_adoption_pending')
    require(converter==safe(root,binding['converter_file']) and sha(converter)==binding['converter_sha256'],'V7_exact_converter')
    require(manifest['schema']=='private-full-native-responses-context-evidence-candidate-v7-runtime-v2','V7_runtime_manifest')
    require(manifest['primary_protocol']==NATIVE_PROTOCOL and manifest['primary_cohort_size']==9,'V7_primary_uniform9')
    require(manifest['pure_core_sha256']==binding['core_sha256'],'V7_core')
    review=document(root,binding['review_file'],binding['review_sha256']);adopted=document(root,binding['root_adoption_file'],binding['root_adoption_sha256'])
    require(review['review_complete'] is review['code_ready'] is True and review['blocking_findings']==[] and review['reviewed_wrapper_sha256']==binding['converter_sha256'],'V7_code_review')
    require(adopted['root_adopted'] is adopted['review_complete'] is adopted['code_ready'] is True and adopted['blocking_findings']==[],'V7_code_adoption')
    require(adopted['wrapper_source_sha256']==binding['converter_sha256'] and adopted['independent_review_sha256']==binding['review_sha256'] and safe(root,adopted['independent_review_file'])==safe(root,binding['review_file']),'V7_code_adoption_binding')
    require(manifest['episode_flatten_ready'] is False and manifest['training_ready'] is False and not_training(adoption,audit),'V7_not_direct_training')
    require(manifest['registry_target']==PRIMARY_REGISTRY and all(manifest[k] is False for k in ('adopted','publication_allowed','flat_SFT_ready','opaque_decoded_or_replay_ready')),'V7_original_false_flags')
    epoch=manifest['execution_epoch_evidence']
    require(epoch['execution_controller_sha256']==binding['controller_sha256'] and epoch['execution_plan_sha256']==audit['execution_plan_sha256'] and epoch['selected_attempt']==audit['attempt'] and epoch['receipt_is_actual_execution'] is True and epoch['canonical_plan_read'] is False,'V7_actual_perrun_epoch')
    tree=ast.parse(converter.read_bytes());pins=ast.literal_eval(next(node.value for node in tree.body if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id=='PINS'))
    require(pins==binding['pins'],'V7_exact_library_dependencies')
    declared={spec['file']:spec['sha256']for spec in pins.values()}
    require(manifest['source_helper_versions_sha256']==declared,'V7_source_versions')
    for relative,digest in declared.items():require(sha(safe(root,relative))==digest,'V7_source_version_changed')
    if name=='C3-first':
        posthoc_first(safe(root,FIRST['output']),audit,root=root)
        require(record['manifest_sha256']==FIRST['context_manifest_sha256'] and record['context_audit_sha256']==FIRST['context_review_sha256'] and record['root_adoption_sha256']==FIRST['context_adoption_sha256'],'posthoc_exact_context_review')
        require(manifest['posthoc_compatibility_evidence']['certificate']['sha256']==FIRST['certificate_sha256'],'posthoc_context_certificate')
    else:
        require(not manifest.get('posthoc_compatibility_evidence'),'C4_no_posthoc_falsegate_waiver')
    return converter



MAINTENANCE_INDEX_SHA = '91e18cf4b63c4c7ba4fc36335f509c89628daa15699748f2bd8dbcd13635edb0'
MAINTENANCE_FUTURE_SHA = 'ce0f509c90ea4e4b1d78f2f2b16e91e85645f7ca0407db42c18231c8c59ebf32'
MAINTENANCE_ROLES = ('maintenance_authority','maintenance_result','maintenance_postreview','root_maintenance_adoption','start_authority','root_start_adoption','actual_start_capacity','actual_run_monitor_receipt','execution_AUTHORITY_CONSUMED.json','execution_EXECUTION.json','execution_TERMINAL.json')
MAINTENANCE_SCOPE = ('Scoped maintenance records only: retired targets are never reused; three DNS configuration fields are observed by type/hash and literal comparison in private evidence, not published as values. This does not establish DNS equivalence, rm causality, whole target configuration or storage/filesystem identity, override prior strict false reports, or authorize automatic next trials.')


def maintenance_public_document(root,ref):
    path=safe(root,ref['file'])
    require('.private' not in path.parts and path.suffix=='.json','maintenance_private_or_nonmetadata_source')
    value=document(root,path,ref.get('sha256'))
    def check(node):
        if isinstance(node,dict):
            require(not set(node).intersection({'Env','Config.Env','Dns','DnsOptions','DnsSearch','Authorization','authorization','api_key','cookies','headers','before_value','after_value','raw_DNS_values','raw_network_snapshot'}),'maintenance_embedded_private_payload')
            for child in node.values():check(child)
        elif isinstance(node,list):
            for child in node:check(child)
    check(value)  # inspect values only; never open a JSON-embedded reference
    return value


def scoped_maintenance_plan(root,batch):
    root,batch=Path(root),Path(batch)
    index=document(root,HERE/'MAINTENANCE_PUBLIC_PROVENANCE_INPUT_INDEX.json',MAINTENANCE_INDEX_SHA)
    future=document(root,HERE/'FINITE_FUTURE_MAINTENANCE_PROFILES.json',MAINTENANCE_FUTURE_SHA)
    require(index['private_DNS_network_Env_payloads_included'] is False,'maintenance_index_privacy')
    require(set(index['code'])=={'empty_network.py','INDEPENDENT_CODE_REVIEW.json','ROOT_CODE_ADOPTION.json'},'maintenance_code_roles')
    records=[];missing=[];completed=[]
    def add(role,ref,destination):
        path=safe(root,ref['file']);require('.private'not in path.parts,'maintenance_private_inventory')
        digest=sha(path);require(ref.get('sha256',digest)==digest,'maintenance_source_hash')
        records.append({'source':path.relative_to(root).as_posix(),'destination':'scoped-maintenance/'+destination,'source_sha256':digest,'role':role+'; '+MAINTENANCE_SCOPE})
    code=index['code'];caretaker=code['empty_network.py']['sha256']
    for name,ref in code.items():
        require(sha(safe(root,ref['file']))==ref['sha256'],'maintenance_code_source_hash')
        add('Actual scoped maintenance code evidence',ref,'code/'+name)
    peer=maintenance_public_document(root,code['INDEPENDENT_CODE_REVIEW.json']);adopt=maintenance_public_document(root,code['ROOT_CODE_ADOPTION.json'])
    require(peer['review_complete'] is peer['code_ready'] is True and peer['blocking_findings']==[] and peer['reviewed_caretaker_sha256']==caretaker,'maintenance_code_review')
    require(adopt['root_adopted'] is adopt['review_complete'] is adopt['code_ready'] is True and adopt['blocking_findings']==[] and adopt['reviewed_caretaker_sha256']==caretaker and adopt['independent_review_sha256']==code['INDEPENDENT_CODE_REVIEW.json']['sha256'],'maintenance_code_adoption')
    add('Fixed current actual public input index',{'file':str(HERE/'MAINTENANCE_PUBLIC_PROVENANCE_INPUT_INDEX.json'),'sha256':MAINTENANCE_INDEX_SHA},'INPUT_INDEX.json')
    add('Finite future names only; no execution claim',{'file':str(HERE/'FINITE_FUTURE_MAINTENANCE_PROFILES.json'),'sha256':MAINTENANCE_FUTURE_SHA},'FUTURE_PROFILE_NAMES.json')
    profiles=index['profiles']+future['profiles']
    require([tuple(x['slot'])for x in profiles]==[('scale',3,9),('stages',1,1),('stages',2,1),('stages',3,1),('combined',1,1),('combined',2,1),('combined',3,1)],'maintenance_finite_slots')
    hrel=BATCH_REL+'/startup_checks/lifecycle-one-slot'
    for profile in profiles:
        split,trial,attempt=profile['slot'];tag=split+'-r%02d-a%02d'%(trial,attempt)
        if 'files'in profile:
            refs=profile['files'];require(set(refs)==set(MAINTENANCE_ROLES),'maintenance_named_roles')
        else:
            require(set(profile)=={'slot','maintenance_authority','maintenance_postreview','root_maintenance_adoption','start_authority','root_start_adoption','actual_start_capacity','actual_run_monitor_receipt'},'maintenance_future_profile_fields')
            refs={k:{'file':v}for k,v in profile.items()if k!='slot'}
        absent=[role for role in refs if not safe(root,refs[role]['file']).is_file()]
        if absent:
            missing.extend('maintenance/'+tag+'/'+role for role in absent);continue
        start=maintenance_public_document(root,refs['start_authority']);authority=maintenance_public_document(root,refs['maintenance_authority'])
        sn,mn=start.get('nonce'),authority.get('nonce')
        require(type(sn)is str and re.fullmatch('[0-9a-f]{32}',sn) and type(mn)is str and re.fullmatch('[0-9a-f]{32}',mn),'maintenance_nonces')
        derived={'maintenance_result':hrel+'/terminal-empty-reclaim-retired-dns-candidate/synthetic-or-root-executions/'+mn+'/RESULT.json',**{'execution_'+n+'.json':hrel+'/executions/'+sn+'/'+n+'.json'for n in ('AUTHORITY_CONSUMED','EXECUTION','TERMINAL')}}
        if 'files'in profile:
            require(sn==profile['start_nonce'] and mn==profile['maintenance_nonce'],'maintenance_actual_index_nonce')
            require(all(safe(root,refs[k]['file'])==safe(root,v)for k,v in derived.items()),'maintenance_actual_named_execution_paths')
        else:
            refs.update({k:{'file':v}for k,v in derived.items()})
        absent=[role for role in refs if not safe(root,refs[role]['file']).is_file()]
        if absent:
            missing.extend('maintenance/'+tag+'/'+role for role in absent);continue
        docs={k:maintenance_public_document(root,v)for k,v in refs.items()}
        source=safe(root,refs['actual_run_monitor_receipt']['file']).parent
        audit=document(root,source/'INDEPENDENT_AUDIT.json');fields=native_epoch_fields(source,audit,root=root)
        require((audit['split'],audit['trial'],audit['attempt'])==(split,trial,attempt),'maintenance_actual_slot')
        require(audit['source_files_sha256']['OUTER_MONITOR_EXECUTION.json']==sha(source/'OUTER_MONITOR_EXECUTION.json'),'maintenance_audited_monitor')
        mon=docs['actual_run_monitor_receipt'];initial=docs['execution_EXECUTION.json'];terminal=docs['execution_TERMINAL.json'];claim=docs['execution_AUTHORITY_CONSUMED.json']
        require(mon==terminal and all(terminal.get(k)==v for k,v in initial.items()),'maintenance_original_start_terminal_chain')
        require(start['root_approved'] is True and start['mode']=='one-trial-monitor' and start['slot']==[split,trial,attempt],'maintenance_start_authority')
        require(safe(root,claim['authority_file'])==safe(root,refs['start_authority']['file']) and claim['authority_sha256']==sha(safe(root,refs['start_authority']['file'])) and claim['monitor_pid']==initial['monitor_pid'],'maintenance_consumed_start_authority')
        for key in ('plan_sha256','provider_sha256','preflight_sha256','capacity_result_sha256','monitor_sha256'):
            require(start[key]==mon[key],'maintenance_start_'+key)
        require(start['controller_sha256']==mon['worker_controller_sha256']==fields['execution_controller_sha256'],'maintenance_worker_identity')
        cap=docs['actual_start_capacity'];rootstart=docs['root_start_adoption']
        require(safe(root,start['capacity_result_file'])==safe(root,refs['actual_start_capacity']['file']) and sha(safe(root,refs['actual_start_capacity']['file']))==start['capacity_result_sha256'],'maintenance_start_capacity_file')
        require(cap['root_adopted'] is cap['passed'] is True and cap['mode']=='capacity' and cap['formal_execution_approved'] is False,'maintenance_limited_start_capacity')
        require(safe(root,start['root_actual_production_assertion_file'])==safe(root,refs['root_start_adoption']['file']) and start['root_actual_production_assertion_sha256']==sha(safe(root,refs['root_start_adoption']['file'])),'maintenance_root_start_file')
        require(rootstart['root_adopted'] is rootstart['actual_unmodified_canonical_assert_execution_approval_passed'] is True and rootstart['canonical_pref_sha256']==mon['preflight_sha256'] and rootstart['canonical_plan_sha256']==mon['plan_sha256'] and rootstart['canonical_provider_sha256']==mon['provider_sha256'],'maintenance_root_start_binding')
        result=docs['maintenance_result'];post=docs['maintenance_postreview'];rootpost=docs['root_maintenance_adoption']
        require(authority['root_approved'] is True and authority['mode']=='terminal-retired-target-dns-observed-v1' and authority['caretaker_sha256']==caretaker,'maintenance_authority_scope')
        require(authority['target_retired'] is authority['target_never_reused'] is authority['next_trial_requires_fresh_container'] is True,'maintenance_retired_never_reuse')
        require(safe(root,authority['run_output'])==source and authority['split']==split and authority['trial']==trial and authority['rollout_id']==audit['rollout_id'] and authority['terminal_review_sha256']==sha(source/'INDEPENDENT_AUDIT.json'),'maintenance_native_audit_binding')
        require(authority['capacity_certificate_sha256']==mon['capacity_result_sha256'] and safe(root,authority['capacity_certificate_file'])==safe(root,refs['actual_start_capacity']['file']),'maintenance_own_historical_start_capacity')
        require(authority['monitor_source_sha256']==mon['monitor_sha256'] and authority['worker_pid']==mon['worker_pid'] and authority['proxy_pid']==fields['actual_proxy_pid'],'maintenance_actual_runtime_pids')
        require(authority['code_review_sha256']==code['INDEPENDENT_CODE_REVIEW.json']['sha256'] and authority['code_adoption_sha256']==code['ROOT_CODE_ADOPTION.json']['sha256'],'maintenance_authority_code_binding')
        require(result['passed'] is True and result['mode']=='reclaim-retired-target-DNS-observed' and result['errors']==result['guard_codes']==[] and result['caretaker_sha256']==caretaker and result['authority_sha256']==sha(safe(root,refs['maintenance_authority']['file'])),'maintenance_actual_result')
        require(result['exact_target_remove_attempted'] is result['exact_target_remove_returned_success'] is result['run_originals_unchanged'] is True and result['container_mutations_requested']==result['old_network_mutations_requested']==result['model_calls']==0,'maintenance_exact_operation')
        require(result['container_id']==authority['container_id'] and result['target_network_id']==authority['network_id'] and safe(root,result['run_output'])==source and result['rollout_id']==audit['rollout_id'],'maintenance_actual_target')
        for key in ('future_container_reuse_authorized','DNS_semantic_equivalence_or_rm_causality_claimed','retired_target_full_configuration_unchanged_claimed','old_optional_storage_or_filesystem_identity_claimed','original_failed_capacity_reports_overridden'):
            require(result[key] is False,'maintenance_unclaimed_'+key)
        paths=['/HostConfig/Dns','/HostConfig/DnsOptions','/HostConfig/DnsSearch']
        require(result['retired_target_DNS_observed_configuration_fields']==paths and result['raw_network_snapshots_private_only'] is True,'maintenance_DNS_literal_scope')
        observations=result['retired_target_DNS_observations'];require(len(observations)==3 and [x['path']for x in observations]==paths,'maintenance_DNS_three_observations')
        require(all(set(x)=={'path','before_sha256','after_sha256','before_type','after_type','changed'} and type(x['changed'])is bool and all(type(x[k])is str and re.fullmatch('[0-9a-f]{64}',x[k])for k in ('before_sha256','after_sha256'))for x in observations),'maintenance_DNS_hash_types_only')
        require(post['review_complete'] is post['passed'] is True and post['blocking_findings']==[] and post['actual_result_sha256']==sha(safe(root,refs['maintenance_result']['file'])) and post['actual_authority_sha256']==sha(safe(root,refs['maintenance_authority']['file'])) and post['actual_caretaker_sha256']==caretaker and post['actual_nonce']==mn and post['old_R2_strict_false_preserved'] is True,'maintenance_independent_actual_review')
        require(rootpost['root_adopted'] is rootpost['review_complete'] is rootpost['scoped_maintenance_passed'] is True and rootpost['actual_result_sha256']==post['actual_result_sha256'] and rootpost['independent_review_sha256']==sha(safe(root,refs['maintenance_postreview']['file'])),'maintenance_root_actual_adoption')
        require(rootpost['retired_target_never_reuse'] is rootpost['retired_target_DNS_only_literal_observed'] is rootpost['old_R2_strict_false_preserved'] is True,'maintenance_root_limited_scope')
        for key in ('target_full_configuration_unchanged_claimed','DNS_semantic_equivalence_or_rm_causality_claimed','private_DNS_or_Env_publication_authorized','future_execution_or_cleanup_approved'):
            require(rootpost[key] is False,'maintenance_root_unclaimed_'+key)
        for role,ref in refs.items():add('Actual '+role,ref,tag+'/'+role+(''if role.endswith('.json')else'.json'))
        completed.append({'slot':[split,trial,attempt],'actual_start_nonce':sn,'actual_maintenance_nonce':mn,'actual_start_capacity_sha256':mon['capacity_result_sha256'],'actual_maintenance_result_sha256':post['actual_result_sha256'],'scope':MAINTENANCE_SCOPE})
    return {'files':records,'missing_required_sources':missing,'ready':not missing,'completed_actual_profiles':completed,'scope':MAINTENANCE_SCOPE,'private_payloads_read_or_selected':False}


def evidence_plan(root, batch):
    """Fixed reviewed historical whitelist + exact new public sources; never a raw-directory glob."""
    root, batch = Path(root), Path(batch)
    seed = document(root, HERE/'HISTORICAL_PUBLIC_INVENTORY.json', HISTORICAL_INVENTORY_SHA)
    document(root, seed['source'], seed['source_sha256'])
    files, missing, destinations = [], [], set()
    def add(path, destination, pin=None, role='Native Responses public source/control; not a formal trial'):
        path = safe(root, path)
        target = PurePosixPath(destination)
        require(not target.is_absolute() and '..' not in target.parts and target.parts[0] == 'metadata', 'destination_scope')
        require(destination not in destinations, 'duplicate_metadata_destination')
        destinations.add(destination)
        if not path.is_file():
            missing.append(path.relative_to(root).as_posix()); return
        digest = sha(path)
        require(pin is None or digest == pin, 'public_whitelist_source_changed')
        files.append({'source': path.relative_to(root).as_posix(), 'destination': destination, 'source_sha256': digest, 'role': role})
    for row in seed['records']:
        current = row['source'] in MUTABLE_HISTORICAL
        destination = ('metadata/historical-Chat-references/PRE_NATIVE_RUNTIME_MATRIX.json'
            if row['source'] == BATCH_REL+'/RUNTIME_VERSION_MATRIX_flink-query.json' else row['destination'])
        add(row['source'], destination, None if current else row['source_sha256'],
            'Current selected protocol/task record; historical hash retained in fixed inventory' if current else row['role'])
    c = controller(root)
    plan = document(root, batch/'plan.json'); provider = document(root, batch/'PROVIDER_PREFLIGHT.json')
    c.validate_infrastructure_plan(plan); c.validate_provider_compatibility(provider, plan)
    prefix = 'metadata/native-responses-epoch/'
    for profile_name in PROFILES:
        library=controller(root,profile_name)
        for key,relative in library.SOURCE_FILES.items():
            add(relative,prefix+'source/'+profile_name+'/'+key+'/'+Path(relative).name,
                sha(safe(root,relative)))
    # Full102 overlay is verified above; retain its catalog, not cache payloads.
    add(c.V2_SOURCE_MANIFEST, prefix+'host-source/SOURCE_PINS_102.json', plan['native_responses_source_manifest']['sha256'])
    proof = plan['native_responses_v2_provider_evidence']
    identity = proof['actual_execution_identity']
    add(c.V2_DIAGNOSTIC_DRIVER, prefix+'functional-two-call/EXECUTED_DRIVER.py', identity['execution_driver_sha256'])
    for role in ('result', 'review', 'source_ledger', 'root_adoption'):
        add(proof[role+'_file'], prefix+'functional-two-call/'+role+'.json', proof[role+'_sha256'])
    add(c.V2_RUNTIME_REVIEW, prefix+'runtime/ROOT_CODE_REVIEW_AND_ADOPTION.json', plan['native_responses_v2_runtime_review']['sha256'])
    add(provider['compatibility_certificate_file'], prefix+'provider/COMPATIBILITY_CERTIFICATE.json', provider['compatibility_certificate_sha256'])
    fixed=document(root,HERE/'EXPLICIT_NEW_PUBLIC_SOURCES.json',NEW_PUBLIC_SOURCES_SHA)
    for row in fixed['files']:
        add(row['source'],prefix+row['destination'],row['sha256'],row['role'])
    historical_chat_references(root, batch, add)
    # Current authority/env links have to be explicit pinned fields, not arbitrary sibling discovery.
    pref = document(root, batch/'AGENT_PREFLIGHT_flink-query.json')
    for field in ('reviewed_root_provider_adoption', 'reviewed_root_plan_adoption', 'reviewed_environment_reuse_issuer',
                  'reviewed_environment_reuse_issuer_review', 'reviewed_environment_reuse_issuer_adoption'):
        file_key, sha_key = field+'_file', field+'_sha256'
        if not pref.get(file_key) or not pref.get(sha_key):
            missing.append(file_key); continue
        add(pref[file_key], prefix+'authority/'+field+Path(pref[file_key]).suffix, pref[sha_key])
    if pref.get('runtime_canary_compatibility_certificate_file'):
        add(pref['runtime_canary_compatibility_certificate_file'], prefix+'environment/ACTUAL_ENVIRONMENT_REUSE_CERTIFICATE.json', pref['reviewed_canary_compatibility_certificate_sha256'])
    else:
        missing.append('Current environment reuse certificate pointer missing')
    for name,binding in PROFILES.items():
        for role in ('converter','core','review','root_adoption'):
            add(binding[role+'_file'],prefix+'context-code/'+name+'/'+role+Path(binding[role+'_file']).suffix,binding[role+'_sha256'])
    for name in ('flink_native_responses_publication.py', 'package_flink_native_responses_candidate.py', 'HISTORICAL_PUBLIC_INVENTORY.json', 'OLD_CHAT_CONTEXT_REGISTRATIONS.json','EXPLICIT_NEW_PUBLIC_SOURCES.json'):
        add(HERE/name, prefix+'publication-code/'+name)
    maintenance=scoped_maintenance_plan(root,batch)
    for row in maintenance['files']:
        add(row['source'],prefix+row['destination'],row['source_sha256'],row['role'])
    missing.extend(maintenance['missing_required_sources'])
    aggregate = document(root, batch/'AUDIT_flink-query.json') if (batch/'AUDIT_flink-query.json').is_file() else {}
    if not (aggregate.get('review_complete') is aggregate.get('ready_for_publication') is True and aggregate.get('healthy_trials') == 9 and aggregate.get('primary_protocol') == NATIVE_PROTOCOL and aggregate.get('blocking_findings') == []):
        missing.append('Final nine-trial independent task audit is pending')
    matrix = document(root, batch/PRIMARY_MATRIX) if (batch/PRIMARY_MATRIX).is_file() else {}
    if matrix:
        add(batch/PRIMARY_MATRIX, 'metadata/'+PRIMARY_MATRIX)
    if not matrix_complete(root, batch, matrix):
        missing.append('Final independently reviewed uniform9 NativeV2 runtime matrix is pending')
    return {'task': TASK, 'ready': not missing, 'missing_required_sources': missing, 'files': files,
        'provider_identity': {'executed_controller_sha256': None,
            'execution_driver_sha256': identity['execution_driver_sha256'],
            'validation_controller_sha256': CONTROLLER, 'derived_report': True,
            'actual_execution_identity': identity, 'scope': 'Current v2 two-call diagnostic only; no scientific task/controller/171 agent executed'},
        'historical_provider_identities': {'retained_two_Chat': {'execution_controller_sha256': OLD_CONTROLLER,
            'execution_plan_sha256': OLD_PLAN, 'historical_reference_trials': 2, 'included_in_primary_cohort': False, 'raw_or_context_rewritten': False}},
        'source_json_path_policy': 'Only generated INDEX links name packaged files; local paths and excluded-ledger entries are provenance, not remote links.',
        'excluded_payloads': ['private SSE/full gateway bodies/config/key/auth catalog',
            'failed native raw trajectories', 'all UV cache payloads', 'hidden verifier inputs or answer data',
            'Reserves/JPG/paper/root evaluation output'],
        'protocol_disclosure': DISCLOSURE, 'private_raw_exported': False,
        'scoped_maintenance_provenance': {'scope':maintenance['scope'],'completed_actual_profiles':maintenance['completed_actual_profiles'],'all_required_profiles_ready':maintenance['ready'],'private_payloads_read_or_selected':False}}


def historical_chat_references(root, batch, add):
    original = document(root, HERE/'OLD_CHAT_CONTEXT_REGISTRATIONS.json', OLD_CONTEXT_ROWS_SHA)
    registry = Path(batch)/'CONTEXT_COMPANIONS_flink-query.json'
    require(sha(registry) == original['source_registry_sha256'], 'historical_Chat_registry_changed')
    base = 'metadata/historical-Chat-references/'
    add(registry, base+'ORIGINAL_CONTEXT_REGISTRATION.json', original['source_registry_sha256'], 'Historical two Chat contexts; not primary NativeV2')
    for row in original['runs']:
        key = (row['split'],row['trial']);require(key in OLD_SLOTS, 'historical_Chat_slot')
        run = safe(root, row['source_output'])
        audit = document(root,run/'INDEPENDENT_AUDIT.json',OLD_AUDITS[key])
        require(audit['execution_controller_sha256'] == OLD_CONTROLLER and audit['execution_plan_sha256'] == OLD_PLAN, 'historical_Chat_identity')
        require(row['native_audit_sha256'] == OLD_AUDITS[key], 'historical_audit_changed')
        prefix = base+row['split']+('/run_%02d/'%row['trial'])
        for name in ('INDEPENDENT_AUDIT.json','method_result.json'):
            add(run/name,prefix+name,OLD_AUDITS[key] if name=='INDEPENDENT_AUDIT.json' else audit['source_files_sha256'][name], 'Historical native score/audit; not primary or quarantine')
        for role,target in (('context_audit','ORIGINAL_CONTEXT_AUDIT.json'),('root_adoption','ORIGINAL_CONTEXT_ADOPTION.json')):
            add(row[role+'_file'],prefix+target,row[role+'_sha256'], 'Historical context metadata only; original views remain unmodified')
        candidate = safe(root,row['candidate_directory'])
        add(candidate/'MANIFEST.json',prefix+'ORIGINAL_CONTEXT_MANIFEST.json',row['manifest_sha256'], 'Historical per-call context metadata, not a new V7 export')


def put_primary_matrix(put, eval_rel, *, root=ROOT):
    source = Path(root)/BATCH_REL/PRIMARY_MATRIX
    matrix = document(root,source)
    require(matrix_complete(root,Path(root)/BATCH_REL,matrix), 'primary_matrix_pending')
    put(eval_rel+'/runtime_version_matrix.json',source.read_bytes(),source)


def runtime_readme(delivery, links):
    return '# Flink recovery and execution provenance\n\n'+DISCLOSURE+'\n\nThe fixed historical inventory retains earlier failed attempts and historical canary/install identities. Only safe quarantine controls are published; failed native raw files stay local. New Responses functionality was demonstrated by two synthetic calls, not a new 171-install or scientific grade. The original capacity v1/v2 reports remain false; only the separately reviewed limited one-bridge operational certificate is adopted, with its stated unproven properties. This does not certify nine simultaneous projects. Formal installation remains 7200 seconds; the independent zero-model cache control used 900 seconds.\n\n| Evidence | Packaged file |\n|---|---|\n'+links+'\n'


def put_runs_csv(put, eval_rel, rows):
    fields = ('split', 'trial', 'attempt', 'rollout_id', 'native_reward', 'native_correct_items', 'native_total_items',
        'expected_total_items', 'extra_error_items', 'primary_protocol', 'API_protocol', 'effective_context_epoch', 'transport_epoch',
        'execution_controller_sha256', 'execution_plan_sha256', 'execution_checker_sha256', 'offline_posthoc_validation', 'original_transport_gate_passed', 'outer_monitor_sha256', 'directory', 'audit_sha256')
    out = io.StringIO(newline=''); writer = csv.DictWriter(out, fieldnames=fields, extrasaction='ignore')
    writer.writeheader(); writer.writerows(rows)
    put(eval_rel+'/runs.csv', out.getvalue().encode(), derived='All nine selected native results; no score selection or pooling')


def put_context_original(put, destination, companion, *, root=ROOT):
    if companion.get('API_protocol') != 'native-Responses':
        return
    source = safe(root, companion['native_results_original_source'])
    require(sha(source) == companion['native_results_original_sha256'], 'V7_native_results_copy_changed')
    put(destination+'/derived-context/native-results.original.jsonl', source.read_bytes(), source)


def validate_staged_links(temp, task):
    require(task == TASK, 'Flink_only')
    temp = Path(temp)
    for path in temp.rglob('*.md'):
        # Validate generated method READMEs and metadata recovery README only, not immutable historic prose.
        relative = path.relative_to(temp).as_posix()
        if relative not in {f'result/{METHOD}/README.md', f'evaluation/results/methods/{METHOD}/README.md', f'result/{METHOD}/metadata/recovery/README.md'}:
            continue
        for link in re.findall(r'\[[^\]]*\]\(([^)]+)\)', path.read_text()):
            target = link.split('#', 1)[0]
            if not target or '://' in target:
                continue
            resolved = (path.parent/target).resolve()
            require(resolved.is_relative_to(temp.resolve()) and resolved.exists(), 'generated_relative_link_missing')


def context_metadata_prefix(result_rel,row):
    require(row['split'] in ('scale','stages','combined') and type(row['trial'])is int and row['trial'] in (1,2,3),'context_metadata_slot')
    return result_rel+'/metadata/context-companions/'+row['split']+'/run_%02d/'%row['trial']
