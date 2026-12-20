"""Offline alias revalidation of the preserved recovery03 native probe.

No credential access, sockets, model calls, source edits, or raw overwrites.
The executed source identity stays distinct from the current validator identity.
"""
import ast
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / 'experiments/gpt52-generalization-xhigh-20261219'
SNAPSHOT = BATCH / 'startup_checks/before-proxy-alias-validator-fix'
PROBE = BATCH / 'provider_probes/native-d8d8d586f5b7'
CERTIFICATE = PROBE / 'OFFLINE_ALIAS_REVALIDATION.json'
CONTROLLER = ROOT / 'scripts/run_generalization_xhigh.py'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def main():
    assert not CERTIFICATE.exists(), 'Never overwrite a completed revalidation'
    original_file = SNAPSHOT / 'PROVIDER_PREFLIGHT.json'
    original = load(original_file)
    assert sha(original_file) == '71dbafd0c853eb86de46a75dc2ba527f2c005ca6d2dff2009c97bc5cb99686a0'
    assert original['passed'] is False and original['errors'] == []
    assert original['controller_sha256'] == sha(SNAPSHOT / 'run_generalization_xhigh.py')
    assert original['controller_sha256'] == '4e8eef16ed8f9185bb26e2650f60a2c2b8c589f0255f9a2114ef30c38627c69e'
    before = ast.parse((SNAPSHOT / 'run_generalization_xhigh.py').read_text())
    current = ast.parse(CONTROLLER.read_text())
    definitions = lambda tree: {n.name: ast.dump(n, include_attributes=False) for n in tree.body
                               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    olddefs, newdefs = definitions(before), definitions(current)
    unchanged = ['configure_env', 'log_observer', 'prepare', 'worker', 'InputGate', 'KeptSandbox', 'EvidencePlanes']
    assert all(olddefs[k] == newdefs[k] for k in unchanged)
    probe_function = next(n for n in current.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'probe')
    validators = [n for n in probe_function.body if isinstance(n, ast.FunctionDef)
                  and n.name in {'positive_usage', 'actual_model', 'text', 'nonempty_reply'}]
    assert len(validators) == 4
    context = {'datetime': datetime, 'route': SimpleNamespace(model_alias='benchflow-ai360-gpt-5.2')}
    exec(compile(ast.Module(body=validators, type_ignores=[]), str(CONTROLLER), 'exec'), context)
    usage_ok, model_ok, reply_ok = (context[k] for k in ('positive_usage', 'actual_model', 'nonempty_reply'))
    parsed_file = PROBE / 'llm_trajectory.parsed.sanitized.json'
    assert sha(parsed_file) == original['parsed_provider_trajectory_sha256']
    exchanges = load(parsed_file)['exchanges']
    assert len(exchanges) == len(original['checks']) == 2
    derived = deepcopy(original)
    for check in derived['checks']:
        assert check['status'] == 200 and check['nonempty_reply_or_tool_call'] is True and usage_ok(check['usage'])
        check['response_model_matches'] = model_ok(check['response_model'], check['model_alias'])
        assert check['response_model_matches']
    actual = []
    for exchange in exchanges:
        request, response = exchange['request']['body'], exchange['response']
        assert request['model'] == exchange['metadata']['provider_model'] == 'gpt-5.2'
        assert request['reasoning_effort'] == 'xhigh' and response['status_code'] == 200
        body = response['body']
        assert model_ok(body['model']) and usage_ok(body['usage']) and reply_ok(body)
        assert body['choices'][0]['message']['content'].strip() == 'OK'
        actual.append({'request_model': request['model'], 'provider_model': exchange['metadata']['provider_model'],
                       'reasoning_effort': 'xhigh', 'response_model': body['model'], 'status': 200,
                       'positive_usage': True, 'nonempty_reply_or_tool_call': True})
    config_file = BATCH / 'PROVIDER_TIMEOUT_CONFIG.json'
    mappings = load(config_file)['all_aliases_including_responses_bridge']
    assert len(mappings) == 6 and len({m['alias'] for m in mappings}) == 6
    assert all(m['upstream_model'] in {'openai/gpt-5.2', 'openai/chat_completions/gpt-5.2'}
               and m['timeout_seconds'] == 3600 for m in mappings)
    index_file = PROBE / 'gateway-logs/GATEWAY_LOG_RETENTION.json'
    index = load(index_file)
    assert index['artifact_retention_gate'] and index['installation_purpose'] == 'provider-diagnostic'
    finals = [capture for runtime in index['runtimes'] for capture in runtime['captures'] if capture['complete_final_logs']]
    assert finals
    for capture in finals:
        assert capture['proxy_process_exited']
        for file in capture['files']:
            path = PROBE / 'gateway-logs' / capture['directory'] / file['file']
            assert sha(path) == file['safe_sha256'] and path.stat().st_size == file['safe_length_bytes']
    certificate = {'passed': True, 'real_model_requests': 0, 'revalidated_at': datetime.now(timezone.utc).isoformat(),
                   'execution_controller_sha256': original['controller_sha256'],
                   'validation_controller_sha256': sha(CONTROLLER), 'revalidation_script_sha256': sha(Path(__file__)),
                   'original_false_report_sha256': sha(original_file), 'parsed_trajectory_sha256': sha(parsed_file),
                   'gateway_log_index_sha256': sha(index_file), 'native_model_mapping_sha256': sha(config_file),
                   'unchanged_native_functions_ast': unchanged,
                   'independent_alias_review_sha256': sha(BATCH / 'PROVIDER_ALIAS_FALSE_NEGATIVE_INDEPENDENT_REVIEW.json'),
                   'frontend_body_scope': 'Original frontend status/usage/model/nonempty observations retained; frontend raw bodies were not archived separately. Full parsed provider callback bodies independently rechecked.',
                   'new_model_calls_or_scores_or_raw_changes': False}
    fd = os.open(CERTIFICATE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as output:
        json.dump(certificate, output, indent=2); output.write('\n')
    derived.update(passed=True, functional_reply_gate=True, actual_trajectory_gate=True,
                   actual_provider_checks=actual, validation_controller_sha256=sha(CONTROLLER),
                   offline_revalidation_file=str(CERTIFICATE), offline_revalidation_sha256=sha(CERTIFICATE),
                   original_false_report_file=str(original_file), original_false_report_sha256=sha(original_file),
                   revalidated_at=certificate['revalidated_at'], derived_report=True)
    target = BATCH / 'PROVIDER_PREFLIGHT.json'
    temporary = target.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(derived, ensure_ascii=False, indent=2) + '\n')
    temporary.chmod(0o600); temporary.replace(target)
    print(json.dumps({'offline_revalidation_passed': True, 'real_model_requests': 0,
                      'execution_controller_sha256': original['controller_sha256'],
                      'validation_controller_sha256': sha(CONTROLLER)}))


if __name__ == '__main__':
    main()
