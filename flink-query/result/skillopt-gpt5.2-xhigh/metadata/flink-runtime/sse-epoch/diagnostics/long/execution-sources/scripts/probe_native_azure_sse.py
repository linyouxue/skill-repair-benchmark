"""A single native Azure SSE diagnostic. Default mode does not read credentials.

This is not a formal task and never changes canonical plans or approvals.
The exact parent/collector sources need independent review before execution.
"""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import importlib
import json
import os
from pathlib import Path
import secrets
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / 'experiments/gpt52-generalization-xhigh-20261219'
COLLECTOR = ('experiments/gpt52-generalization-xhigh-20261219/startup_checks/'
             'flink-scale-r03-provider-fault-preparation/transport-candidate/'
             'gpt52_azure_sse_transport_candidate.py')
SOURCES = (
    'scripts/probe_native_azure_sse.py',
    'scripts/probe_native_azure_single.py',
    'scripts/gpt52_sse_injection_runtime_candidate.py', COLLECTOR,
    'scripts/run_generalization_xhigh.py', 'scripts/tatu_network.py',
    'scripts/gpt52_gateway_timeout.py', 'scripts/gpt52_gateway_connection_policy.py',
    'scripts/gpt52_azure_route_candidate.py', 'scripts/gpt52_frozen_agent_install.py',
    'scripts/gateway_log_retention_candidate.py',
    'scripts/gpt52_prebody_connect_retry_azure_candidate.py',
    'scripts/gpt52_prebody_injection_runtime_azure_candidate.py',
)
FRONT_READ = 3700
SUPERVISION = 3900


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def write_new(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(raw)


def profile_body(profile):
    body = {'model': 'benchflow-ai360-gpt-5.2-responses-bridge', 'stream': False,
            'reasoning': {'effort': 'xhigh'}, 'max_output_tokens': 32768}
    if profile == 'short':
        body.update(input=[{'role': 'user', 'content':
            'This is an invented environment check. Call record_environment_probe '
            'once with status ok. Do not read files or use any other tool.'}],
            tools=[{'type': 'function', 'name': 'record_environment_probe',
                    'description': 'Record this invented environment check.', 'strict': True,
                    'parameters': {'type': 'object', 'properties': {
                        'status': {'type': 'string', 'enum': ['ok']}},
                        'required': ['status'], 'additionalProperties': False}}],
            tool_choice={'type': 'function', 'name': 'record_environment_probe'},
            parallel_tool_calls=False)
    elif profile == 'long':
        body['input'] = [{'role': 'user', 'content':
            'Write a self-contained Python text-processing handbook using only invented '
            'in-memory records. Include 40 numbered chapters, each with a detailed '
            'explanation, complete standard-library Python example, two annotated edge '
            'cases, an exercise, and its worked answer. Cover Unicode text, whitespace, '
            'missing fields, case conventions, CSV quoting, dates, duplicate records, '
            'validation reports, stable ordering, joins, and reproducible pipelines. '
            'Use fictitious names and invented data only. Develop complete examples '
            'throughout the handbook rather than a table of contents. This is text '
            'generation only: do not call tools, read files, access the network, or '
            'use a real dataset. Continue the handbook until complete or the response '
            'limit. There is no task score and no requirement to exceed any duration.'}]
    else:
        raise ValueError('Unknown diagnostic profile')
    return body


def profile_sha(profile):
    return hashlib.sha256(encoded(profile_body(profile))).hexdigest()


def protected_files():
    names = ('plan.json', 'status.json', 'PROVIDER_PREFLIGHT.json',
             'AGENT_PREFLIGHT_flink-query.json', 'AUDIT_flink-query.json',
             'CONTEXT_COMPANIONS_flink-query.json')
    return {name: sha(BATCH / name) for name in names}


def validate_approval(path, digest, profile):
    path = Path(path)
    if path.is_symlink() or sha(path) != digest:
        raise RuntimeError('Approval identity mismatch')
    a = json.loads(path.read_bytes())
    required = {'approved': True, 'approved_by': 'root',
                'purpose': 'single-native-Azure-SSE-diagnostic',
                'profile': profile, 'profile_sha256': profile_sha(profile),
                'maximum_frontend_requests': 1,
                'upstream_stream': True, 'frontend_stream': False}
    if any(type(a.get(k)) is not type(v) or a.get(k) != v for k, v in required.items()):
        raise RuntimeError('Exact diagnostic approval required')
    expiry = datetime.fromisoformat(a['expires_at'].replace('Z', '+00:00'))
    if expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
        raise RuntimeError('Diagnostic approval expired')
    if set(a.get('source_sha256', {})) != set(SOURCES):
        raise RuntimeError('Exact diagnostic source set required')
    for rel, digest in a['source_sha256'].items():
        if (ROOT / rel).is_symlink() or sha(ROOT / rel) != digest:
            raise RuntimeError('Reviewed source changed')
    if sha(BATCH / 'plan.json') != a['plan_sha256']:
        raise RuntimeError('Diagnostic plan changed')
    return a


def response_gate(exchanges, front, profile, expected_body):
    from scripts.probe_native_azure_single import (
        positive_usage, native_function_gate, frontend_function_gate)
    if len(exchanges) != 1 or not isinstance(front, dict):
        return False
    x = exchanges[0]
    req, rsp = x.get('request', {}).get('body', {}), x.get('response', {})
    b = rsp.get('body', {})
    choices = b.get('choices') or []
    if len(choices) != 1:
        return False
    choice = choices[0]
    if not (rsp.get('status_code') == 200 and not x.get('error') and not rsp.get('error')
            and not b.get('error') and req.get('stream', False) is False
            and req.get('reasoning_effort') == 'xhigh'
            and req.get('model') == 'gpt-5.2'
            and req.get('messages') == expected_body['input']
            and b.get('model') in ('gpt-5.2', 'gpt-5.2-2025-12-11')
            and positive_usage(b.get('usage')) and positive_usage(front.get('usage'))
            and front.get('object') == 'response' and not front.get('error')
            and front.get('model') == expected_body['model']):
        return False
    native_usage, front_usage = b['usage'], front['usage']
    if any(native_usage[native] != front_usage.get(front_key) for native, front_key in (
            ('prompt_tokens', 'input_tokens'), ('completion_tokens', 'output_tokens'),
            ('total_tokens', 'total_tokens'))):
        return False
    finish = choice.get('finish_reason')
    expected_status = ('incomplete' if finish in ('length', 'content_filter', 'refusal')
                       else 'completed')
    if front.get('status') != expected_status:
        return False
    if profile == 'short':
        if not (native_function_gate(b) and frontend_function_gate(front)):
            return False
        native = choice['message']['tool_calls'][0]
        actual = next(v for v in front['output'] if v.get('type') == 'function_call')
        return (native['id'] == actual['call_id']
                and native['function']['arguments'] == actual['arguments'])
    text = choice.get('message', {}).get('content')
    front_text = ''.join(c.get('text', '') for m in front.get('output', [])
                        if m.get('type') == 'message' for c in m.get('content', [])
                        if c.get('type') == 'output_text')
    # A capped reasoning-only response is a complete transport outcome. It
    # does not prove handbook quality or a successful function invocation.
    return (choice.get('finish_reason') in ('stop', 'length')
            and (text is None or isinstance(text, str)) and (text or '') == front_text)


async def run_once(controller, out, profile):
    import httpx
    from benchflow.providers import litellm_config, litellm_runtime
    from scripts.gpt52_sse_injection_runtime_candidate import SSEInjectionRuntime
    before = None
    began = time.monotonic()
    deadline = asyncio.get_running_loop().time() + SUPERVISION
    r = {'schema': 'single-native-Azure-SSE-diagnostic-v1', 'profile': profile,
         'formal_trial': False, 'task_score': None, 'passed': False,
         'frontend_requests_submitted': 0, 'errors': [],
         'diagnostic_explicit_max_output_tokens': 32768,
         'formal_output_cap_inferred_from_diagnostic': False,
         'content_quality_assessed': False,
         'long_wait_fix_or_future_stability_proven': False}
    r.update(provider_profile='single-native-Azure-SSE-diagnostic-v1', profile_sha256=profile_sha(profile))
    logger = recovery = sse = proxy = None
    key = 'sk-sse-diagnostic-' + secrets.token_hex(20)
    front = None

    def error(stage, exc):
        r['errors'].append({'stage': stage, 'error_class': type(exc).__name__})

    def save_safe(name, raw):
        values = {key}
        if logger:
            for record in logger.records.values():
                values.update(record['secrets'])
        safe, categories = controller.redact(raw, values)
        write_new(out / name, safe)
        return {'sha256': hashlib.sha256(safe).hexdigest(), 'redactions': categories}

    try:
        r.update(execution_driver_sha256=sha(Path(__file__)),
                 execution_controller_sha256=sha(controller.__file__) if getattr(controller, '__file__', None) else None,
                 execution_plan_sha256=sha(BATCH / 'plan.json'))
        before = protected_files()
        async with asyncio.timeout_at(deadline - 120):
            r['network_environment'] = controller.configure_env()
            route = litellm_config.resolve_litellm_route('ai360/gpt-5.2', dict(os.environ))
            logger = controller.log_observer(out, 'provider-diagnostic')
            recovery = controller.connection_recovery_observer(out)
            sse = SSEInjectionRuntime(out, child_source=ROOT / COLLECTOR,
                child_sha256=sha(ROOT / COLLECTOR),
                proxy_url=r['network_environment']['host_proxy'],
                private_root=ROOT / '.local/gpt52-sse-vault' / BATCH.name / out.name,
                enabled=True).install(litellm_runtime, prebody_owner=recovery)
            proxy = await litellm_runtime._start_host_litellm(route=route, master_key=key,
                agent_env={}, environment='local', session_id=out.name, agent_name='openhands')
            r['proxy_pid'] = proxy.process.pid
            r['installation'] = sse.verify_installation(proxy_pid=proxy.process.pid)
            if any(v.get('unresolved_credential_refs') for v in logger.records.values()):
                raise RuntimeError('Unresolved credential redaction')
            body = profile_body(profile)
            write_new(out / 'FRONT_REQUEST.json', encoded(body))
            async with httpx.AsyncClient(trust_env=False,
                    timeout=httpx.Timeout(connect=15, read=FRONT_READ, write=30, pool=15)) as client:
                r['frontend_requests_submitted'] = 1
                request_began = time.monotonic()
                response = await client.post(proxy.endpoint.local_base_url + '/v1/responses',
                    headers={'Authorization': 'Bearer ' + key}, json=body)
                r['front_request_elapsed_seconds'] = time.monotonic() - request_began
                r['front_status'] = response.status_code
                r['front_response'] = save_safe('FRONT_RESPONSE.safe.json', response.content)
                front = response.json()
    except BaseException as exc:
        error('setup_or_single_request', exc)
    finally:
        if proxy is not None:
            if sse is not None:
                try:
                    r['before_stop_capture'] = sse.capture(proxy_process=proxy.process, phase='before-stop')
                except BaseException as exc:
                    error('before_stop_capture', exc)
            try:
                async with asyncio.timeout_at(deadline - 15):
                    await proxy.stop()
            except BaseException as exc:
                error('native_stop', exc)
                try:
                    if proxy.process.poll() is None:
                        proxy.process.kill()
                        await asyncio.wait_for(asyncio.to_thread(proxy.process.wait, 5), 6)
                except BaseException as cleanup:
                    error('owned_proxy_cleanup', cleanup)
            if sse is not None:
                try:
                    r['after_stop_capture'] = sse.capture(proxy_process=proxy.process, phase='after-stop')
                    r['sse_terminal_gate'] = sse.terminal_gate(proxy_process=proxy.process, expected_requests=1)
                except BaseException as exc:
                    error('SSE_terminal_evidence', exc)
            try:
                r['prebody_gate'] = controller.recovery_terminal_gate(recovery, logger, expected_model_sends=1)
                if proxy.trajectory is None:
                    raise RuntimeError('Native trajectory missing')
                trace = proxy.trajectory.model_dump(mode='json')
                r['native_trace'] = save_safe('LLM_TRAJECTORY.safe.json', encoded(trace))
                exchanges = trace.get('exchanges', [])
                r['native_provider_exchanges'] = len(exchanges)
                if sse is None:
                    raise RuntimeError('SSE callback binding owner missing')
                r['sse_callback_gate'] = sse.callback_gate(exchanges)
                r['response_gate'] = response_gate(exchanges, front, profile, profile_body(profile))
                if len(exchanges) == 1:
                    b = exchanges[0].get('response', {}).get('body', {})
                    r['actual_native_model'] = b.get('model')
                    r['actual_native_usage'] = b.get('usage')
                    r['native_finish_reason'] = (b.get('choices') or [{}])[0].get('finish_reason')
                    content = (b.get('choices') or [{}])[0].get('message', {}).get('content')
                    r['native_visible_text_characters'] = len(content) if isinstance(content, str) else 0
            except BaseException as exc:
                error('native_evidence', exc)
            r['owned_proxy_exited'] = proxy.process.poll() is not None
        for stage, owner in (('SSE_uninstall', sse), ('prebody_uninstall', recovery), ('logger_uninstall', logger)):
            if owner is not None:
                try:
                    owner.uninstall()
                except BaseException as exc:
                    error(stage, exc)
        try:
            retained = json.loads((out / 'gateway-logs/GATEWAY_LOG_RETENTION.json').read_bytes())
            r['gateway_logs_retained'] = (retained.get('artifact_retention_gate') is True
                and retained.get('installation_purpose') == 'provider-diagnostic')
        except (OSError, ValueError):
            r['gateway_logs_retained'] = False
        try:
            r['canonical_files_unchanged'] = before is not None and before == protected_files()
        except BaseException as exc:
            r['canonical_files_unchanged'] = False
            error('terminal_protected_snapshot', exc)
        r['total_elapsed_seconds'] = time.monotonic() - began
        r['crossed900s'] = r.get('front_request_elapsed_seconds', 0) >= 900
        r['passed'] = bool(r['frontend_requests_submitted'] == 1 and r.get('front_status') == 200
            and r.get('response_gate') and r.get('sse_terminal_gate', {}).get('passed')
            and r.get('sse_callback_gate', {}).get('passed')
            and r.get('prebody_gate', {}).get('passed') and r.get('owned_proxy_exited')
            and r['gateway_logs_retained'] and r['canonical_files_unchanged']
            and r['total_elapsed_seconds'] <= SUPERVISION and not r['errors'])
        try:
            write_new(out / 'RESULT.json', encoded(r))
        except BaseException as exc:
            error('terminal_result_write', exc)
            print(json.dumps({'passed': False, 'result_write_failed': True,
                              'errors': r['errors']}), file=sys.stderr)
            raise
    return r


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--execute-approved', action='store_true')
    p.add_argument('--profile', choices=('short', 'long'), default='short')
    p.add_argument('--approval')
    p.add_argument('--reviewed-approval-sha256')
    args = p.parse_args(argv)
    if not args.execute_approved:
        print(json.dumps({'dry': True, 'model_calls': 0, 'key_reads': 0, 'writes': 0,
                          'profile': args.profile, 'profile_sha256': profile_sha(args.profile)}))
        return
    if not args.approval or not args.reviewed_approval_sha256:
        raise SystemExit('Exact reviewed root diagnostic approval required')
    a = validate_approval(args.approval, args.reviewed_approval_sha256, args.profile)
    consumed = BATCH / 'startup_checks/azure-sse-diagnostic-approval-consumed'
    consumed.mkdir(mode=0o700, exist_ok=True)
    write_new(consumed / (args.reviewed_approval_sha256 + '.json'), encoded({
        'approval_sha256': args.reviewed_approval_sha256, 'claimed_before_credentials': True}))
    os.environ['LITELLM_LOCAL_MODEL_COST_MAP'] = 'True'
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / 'skill-repair-benchmark/src'))
    controller = importlib.import_module('scripts.run_generalization_xhigh')
    out = BATCH / 'provider_probes' / ('native-azure-sse-' + args.profile + '-' + uuid.uuid4().hex[:12])
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    write_new(out / 'ROOT_APPROVAL_IDENTITY.json', encoded(a))
    r = asyncio.run(run_once(controller, out, args.profile))
    print(json.dumps({'output': str(out), 'passed': r['passed'],
                      'frontend_requests_submitted': r['frontend_requests_submitted'],
                      'elapsed_seconds': r['total_elapsed_seconds'], 'formal_trial': False}))
    if not r['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
