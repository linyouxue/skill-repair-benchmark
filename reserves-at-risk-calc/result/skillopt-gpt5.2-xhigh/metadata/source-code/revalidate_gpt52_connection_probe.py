"""Fixed-probe offline body-correlation certificate; never adopts canonical.

Preserves original false result and all raw journals. Empty setup-consistent
observations remain method-unknown; only exact SDK-body-correlated sends count.
No credentials, network, model requests, runtime/source changes or score edits.
"""
from __future__ import annotations

import ast
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / 'experiments/gpt52-generalization-xhigh-20261219'
PROBE = BATCH / 'provider_probes/native-04cf6df97014'
OUT = BATCH / 'startup_checks/connection-probe-offline-revalidation-20261219'
EXECUTION_SHA = '145dd112305c713733a9f97b5191d8f5f7666e9594a34c848a0b5a03c255f911'
PLAN_SHA = '52ef862e2253058f0858be62fe829a61da5988969a20ddc4c4ca424f5196980d'
ORIGINAL_SHA = 'ee7b93333817d17e9632ddd8c301f9efaa3c8dd7c48bc69d091fc1ad018d262b'
JOURNAL_SHA = 'e3dfb16678c026183ebcac33b47f2a781493ba0ed528b56226993394626cb575'
CHILD_SHA = 'b65c220bc6a981a34bf65968c7809f44e3a66ad1698ae5c3e574d6e2224933fa'
PID = 51427


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def write_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.parent.chmod(0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(value, stream, indent=2);stream.write('\n')


def correlate(events, review):
    assert len(events) == 11
    assert review['captured_before_parent_shutdown'] is True
    assert review['expected_proxy_pid'] == review['observed_child_pid'] == PID
    cutoff = review['cutoff_unix_time']
    assert all(e['pid'] == PID and e['synthetic'] is False and e['unix_time'] <= cutoff for e in events)
    assert all(a['unix_time'] <= b['unix_time'] and a['monotonic'] <= b['monotonic'] for a,b in zip(events,events[1:]))
    by_kind = {kind:[e for e in events if e['kind']==kind] for kind in
        ('observer_installed','sdk_prepared','aiohttp_outbound','aiohttp_released','aiohttp_connection_lost')}
    assert sum(map(len,by_kind.values())) == len(events)
    assert [len(by_kind[k]) for k in by_kind] == [1,2,4,2,2]
    installed = by_kind['observer_installed'][0]
    assert installed['source_sha256'] == CHILD_SHA and installed['purpose'] == 'provider-diagnostic' and installed['maximum_requests'] == 2
    sdks = by_kind['sdk_prepared']
    assert [e['request_id'] for e in sdks] == ['request-1','request-2']
    assert len({e['connection_id'] for e in by_kind['aiohttp_outbound']}) == 4
    checked = []
    for sdk in sdks:
        rid = sdk['request_id']
        assert sdk['connection'] == ['close'] and type(sdk['sdk_max_retries']) is int and sdk['sdk_max_retries'] == 0
        assert sdk['timeout'] == {'connect':3600,'read':3600,'write':3600,'pool':3600}
        assert isinstance(sdk['body_sha256'],str) and len(sdk['body_sha256'])==64 and type(sdk['body_bytes']) is int and sdk['body_bytes']>0
        candidates = [e for e in by_kind['aiohttp_outbound'] if e['request_id']==rid]
        assert len(candidates)==2
        matches = [e for e in candidates if e['body_sha256']==sdk['body_sha256'] and e['body_bytes']==sdk['body_bytes'] and e['connection']==['close']]
        assert len(matches)==1
        model = matches[0]
        extras = [e for e in candidates if e is not model]
        assert len(extras)==1
        setup = extras[0]
        assert setup['connection']==[] and setup['body_sha256'] is None and setup['body_bytes'] is None
        assert sdk['unix_time'] <= setup['unix_time'] < model['unix_time']
        assert sdk['monotonic'] <= setup['monotonic'] < model['monotonic']
        release = [e for e in by_kind['aiohttp_released'] if e['connection_id']==model['connection_id']]
        lost = [e for e in by_kind['aiohttp_connection_lost'] if e['connection_id']==model['connection_id']]
        assert len(release)==len(lost)==1
        release,lost = release[0],lost[0]
        assert release['request_ids']==lost['request_ids']==[rid]
        assert release['pool_retained'] is False and lost['error_type'] is None
        assert model['unix_time']<=release['unix_time']<=lost['unix_time']<=cutoff
        assert model['monotonic']<=release['monotonic']<=lost['monotonic']
        checked.append({'request_id':rid,'sdk_body_sha256':sdk['body_sha256'],'sdk_body_bytes':sdk['body_bytes'],
            'model_connection_id':model['connection_id'],'setup_consistent_connection_id':setup['connection_id'],
            'model_connection_close':True,'model_connection_not_pooled':True,'model_connection_clean_lost_before_cutoff':True,
            'setup_method_observed':False,'setup_classification':'bodyless transport setup-consistent; historical method unknown'})
    assert len({r['model_connection_id'] for r in checked})==2
    return checked


def validate():
    controller=ROOT/'scripts/run_generalization_xhigh.py'
    assert sha(controller)==EXECUTION_SHA and sha(BATCH/'plan.json')==PLAN_SHA
    original_file=PROBE/'PROVIDER_PREFLIGHT.json';original=load(original_file)
    assert sha(original_file)==ORIGINAL_SHA and original['controller_sha256']==EXECUTION_SHA
    assert original['passed'] is False and original['errors']==[] and original['upstream_connection_gate'] is False
    assert all(original[k] is True for k in ('functional_reply_gate','actual_trajectory_gate','gateway_logs_retained'))
    plan=load(BATCH/'plan.json')
    assert original['network_environment']==plan['network_environment'] and original['network_environment']['target_tls_verification_enabled'] is True
    mapping={'controller_sha256':'scripts/run_generalization_xhigh.py','network_helper_sha256':'scripts/tatu_network.py',
        'resource_collector_sha256':'scripts/generalization_resources.py','runtime_check_script_sha256':'scripts/check_generalization_xhigh_runtime.py',
        'gateway_timeout_helper_sha256':'scripts/gpt52_gateway_timeout.py','gateway_log_retention_helper_sha256':'scripts/gateway_log_retention_candidate.py',
        'gateway_connection_policy_helper_sha256':'scripts/gpt52_gateway_connection_policy.py'}
    assert all(plan[k]==sha(ROOT/p) for k,p in mapping.items())
    diagnostic=plan['provider_diagnostic_observer']
    assert diagnostic['child_helper_sha256']==CHILD_SHA==sha(ROOT/'scripts/gpt52_probe_connection_observer.py')
    assert diagnostic['parent_helper_sha256']==sha(ROOT/'scripts/gpt52_probe_observer_runtime.py')
    approval=load(BATCH/'startup_checks/A04_DUAL_NATIVE_DIAGNOSTIC_ROOT_APPROVAL.json')
    assert approval['root_approved_diagnostic_only'] and approval['native_api_requests_authorized']==2
    assert approval['controller_sha256']==EXECUTION_SHA and approval['plan_sha256']==PLAN_SHA
    review_file=PROBE/'upstream-connection/PRE_SHUTDOWN_REVIEW.json';review=load(review_file)
    journal=PROBE/'upstream-connection/PRE_SHUTDOWN_EVENTS.jsonl'
    assert sha(journal)==JOURNAL_SHA==review['journal_sha256']
    assert review==original['upstream_connection_observation'] and review['child_source_sha256']==CHILD_SHA
    assert review['child_installation_identity_matches'] and review['writer_calls']==1
    assert review['parent_helper_sha256']==diagnostic['parent_helper_sha256']
    events=[json.loads(line) for line in journal.read_text().splitlines()]
    selected=correlate(events,review)
    live=PROBE/'upstream-connection/UPSTREAM_CONNECTION_EVENTS.jsonl'
    assert sha(live)==JOURNAL_SHA, 'This fixed historical live journal must equal its immutable pre-stop bytes'
    probe=next(n for n in ast.parse(controller.read_text()).body if isinstance(n,ast.AsyncFunctionDef) and n.name=='probe')
    helpers=[n for n in probe.body if isinstance(n,ast.FunctionDef) and n.name in {'positive_usage','actual_model','text','nonempty_reply'}]
    assert len(helpers)==4
    scope={'datetime':datetime,'route':SimpleNamespace(model_alias='benchflow-ai360-gpt-5.2')}
    exec(compile(ast.Module(body=helpers,type_ignores=[]),str(controller),'exec'),scope)
    parsed_file=PROBE/'llm_trajectory.parsed.sanitized.json'
    assert sha(parsed_file)==original['parsed_provider_trajectory_sha256']
    exchanges=load(parsed_file)['exchanges'];assert len(exchanges)==len(original['checks'])==original['provider_exchanges']==2
    for i,(front,exchange) in enumerate(zip(original['checks'],exchanges)):
        assert front['endpoint']==('/v1/chat/completions' if i==0 else '/v1/responses')
        assert front['status']==200 and front['positive_usage'] and front['response_model_matches'] and front['nonempty_reply_or_tool_call']
        assert scope['positive_usage'](front['usage']) and scope['actual_model'](front['response_model'],front['model_alias'])
        request,response=exchange['request']['body'],exchange['response']
        assert request['model']==exchange['metadata']['provider_model']=='gpt-5.2' and request['reasoning_effort']=='xhigh'
        assert response['status_code']==200 and scope['actual_model'](response['body']['model'])
        assert scope['positive_usage'](response['body']['usage']) and scope['nonempty_reply'](response['body'])
        assert response['body']['choices'][0]['message']['content'].strip()=='OK'
        assert response['body']['usage']['total_tokens']==front['usage']['total_tokens']==(32 if i==0 else 111)
    index_file=PROBE/'gateway-logs/GATEWAY_LOG_RETENTION.json';index=load(index_file)
    assert index['artifact_retention_gate'] and index['installation_purpose']=='provider-diagnostic' and index['errors']==[]
    assert index['all_registered_runtimes_have_final_logs'] and index['all_registered_credential_refs_resolved']
    originals={original_file,parsed_file,review_file,journal,live,index_file}
    final=[]
    for runtime in index['runtimes']:
        for capture in runtime['captures']:
            relative=PurePosixPath(capture['directory']);assert not relative.is_absolute() and '..' not in relative.parts
            directory=PROBE/'gateway-logs'/relative
            originals.add(directory/'LOG_SNAPSHOT.json')
            for record in capture['files']:
                assert record['file'] in ('stdout.log','stderr.log')
                path=directory/record['file'];assert sha(path)==record['safe_sha256'] and path.stat().st_size==record['safe_length_bytes']
                originals.add(path)
            if capture['complete_final_logs']:
                assert capture['proxy_process_exited'];final.append(capture)
            else:
                assert not capture['proxy_process_exited'] and capture['unix_time']>review['cutoff_unix_time']
    assert final and len(originals)==12
    construction=PROBE/'INDEPENDENT_PROXY_CONSTRUCTION_REVIEW.json'
    assert sha(construction)=='f46324b2e484cb6b7a36b2b17f6b8118a944a310a249d9cde8af3dcec873ffde'
    assert load(construction)['offline_body_correlated_revalidation_eligible'] is True
    mappings_file=BATCH/'PROVIDER_TIMEOUT_CONFIG.json';mappings=load(mappings_file)['all_aliases_including_responses_bridge']
    assert len(mappings)==6 and len({m['alias'] for m in mappings})==6
    assert all(m['timeout_seconds']==3600 and m['upstream_model'] in {'openai/gpt-5.2','openai/chat_completions/gpt-5.2'} for m in mappings)
    policy_file=BATCH/'PROVIDER_CONNECTION_POLICY.json';policy=load(policy_file)
    assert policy['helper_sha256']==plan['gateway_connection_policy_helper_sha256'] and policy['connection_header']=='close' and policy['target_deployments']==6
    return original,selected,originals,{'original_false_report_sha256':sha(original_file),'parsed_trajectory_sha256':sha(parsed_file),
        'gateway_log_index_sha256':sha(index_file),'native_model_mapping_sha256':sha(mappings_file),
        'connection_policy_evidence_sha256':sha(policy_file),'immutable_pre_shutdown_journal_sha256':sha(journal),
        'original_pre_shutdown_review_sha256':sha(review_file),'source_plan_sha256':PLAN_SHA,
        'independent_proxy_construction_review_sha256':sha(construction)}


def main():
    assert not OUT.exists(), 'Preserve prior candidates; never overwrite'
    original,selected,originals,bindings=validate()
    before={p.relative_to(PROBE).as_posix():sha(p) for p in sorted(originals)}
    certificate={'passed':True,'real_model_requests':0,'real_network_requests':0,'revalidated_at':datetime.now(timezone.utc).isoformat(),
        'execution_controller_sha256':EXECUTION_SHA,'validation_controller_sha256':EXECUTION_SHA,
        'revalidation_script_sha256':sha(Path(__file__)),'parser_identity_is_separate_from_execution':True,**bindings,
        'original_12_files_sha256':before,'selected_model_transports':selected,'all_12_originals_unchanged':True,
        'actual_client_connection_lifecycle_observed':True,'original_total_aiohttp_observations':4,
        'body_correlated_model_sends':2,'setup_consistent_method_unknown_events':2,
        'setup_method_was_not_recorded_and_is_not_retroactively_claimed':True,
        'scope':'Two model-body-correlated client-side TLS-over-proxy connections; no remote-pool/TCP-FIN/long-wait root-cause claim',
        'new_model_calls_scores_or_raw_changes':False,'formal_resume_approved':False,'canonical_adoption_approved':False}
    cert=OUT/'OFFLINE_CONNECTION_REVALIDATION.json';write_new(cert,certificate)
    derived=deepcopy(original)
    observed=deepcopy(original['upstream_connection_observation'])
    observed.update(observability_contract_passed=True,actual_client_connection_lifecycle_observed=True,
        distinct_connection_ids=2,selected_model_transport_sends=2,setup_consistent_method_unknown_events=2,
        selection_rule='Unique exact SDK bodySHA/bytes and Connectionclose per requestID; extra bodyless observations preserved, method unknown',
        derived_parser=True,original_aiohttp_sends=4)
    derived.update(passed=True,upstream_connection_gate=True,upstream_connection_observation=observed,
        derived_report=True,validation_controller_sha256=EXECUTION_SHA,
        offline_revalidation_file=str(cert),offline_revalidation_sha256=sha(cert),
        original_false_report_file=str(PROBE/'PROVIDER_PREFLIGHT.json'),original_false_report_sha256=ORIGINAL_SHA,
        revalidation_script_sha256=sha(Path(__file__)),formal_resume_approved=False,canonical_adoption_approved=False)
    write_new(OUT/'PROVIDER_PREFLIGHT.derived.candidate.json',derived)
    assert before=={p.relative_to(PROBE).as_posix():sha(p) for p in sorted(originals)}
    assert sha(ROOT/'scripts/run_generalization_xhigh.py')==EXECUTION_SHA and sha(BATCH/'plan.json')==PLAN_SHA
    print(json.dumps({'candidate_generated':True,'passed':True,'real_model_requests':0,'canonical_modified':False,
        'certificate_sha256':sha(cert),'candidate_sha256':sha(OUT/'PROVIDER_PREFLIGHT.derived.candidate.json')}))


if __name__=='__main__':
    main()
