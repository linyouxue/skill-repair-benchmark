"""One explicitly approved native long-generation diagnostic, dry by default.

Never writes canonical preflight/audit files or repeats a failed/short call.
No controller import, credentials, directory creation or network in dry mode.
"""
from __future__ import annotations

import argparse
import asyncio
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
MAX_OUTPUT = 32768
FRONT_READ = 3700
SUPERVISION = 3900


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_new(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as handle:
        handle.write(data)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def prompt():
    return (
        'Write a stand-alone Python data-cleaning course using only invented, small in-memory records. '
        'Produce all 60 numbered lessons in this one response. For every lesson include a long, clear '
        'explanation, a substantial runnable Python example, an exercise, and its complete worked answer. '
        'Use fictitious labels such as Rowan, Ada, Sora and invented CSV or dictionary rows. '
        'Cover whitespace, case, missing values, types, dates, duplicates, validation, grouping, joins, '
        'and reproducible cleaning pipelines in increasing detail. Use Python standard-library examples '
        'first and explain optional pandas alternatives. Include edge cases and discussion of common mistakes '
        'in each lesson. Do not summarize or skip the remaining lessons: continue with detailed explanations, '
        'examples, exercises and answers until the response limit. This is text generation only: do not run '
        'tools, access a network, read local files, or use any real dataset or credential.'
    )


def positive_usage(value):
    if not isinstance(value, dict) or type(value.get('total_tokens')) is not int or value['total_tokens'] <= 0:
        return False
    return all(type(value[k]) is int and value[k] >= 0
               for k in ('prompt_tokens', 'completion_tokens', 'input_tokens', 'output_tokens') if k in value)


def protected_files(batch):
    return {str(p): sha(p) for p in batch.glob('*.json')
            if p.name == 'PROVIDER_PREFLIGHT.json' or p.name.startswith(('RUNTIME_CANARY_', 'AGENT_PREFLIGHT_', 'AUDIT'))}


async def run_once(controller, out):
    """Explicit execution lane; controller provides reviewed lifecycle adapters."""
    import httpx
    from benchflow.providers import litellm_config, litellm_runtime
    from scripts.native_long_cap_observer import LongCapRuntime

    began = asyncio.get_running_loop().time()
    deadline = began + SUPERVISION
    result = {'formal_trial': False, 'task_score': None, 'content_quality_assessed': False,
              'passed': False, 'frontend_requests_submitted': 0, 'crossed900s': False,
              'successful_request_crossed900s': False, 'errors': [], 'source_sha256': sha(__file__),
              'model': 'ai360/gpt-5.2', 'reasoning_effort': 'xhigh', 'max_output_tokens': MAX_OUTPUT,
              'front_read_seconds': FRONT_READ, 'supervision_seconds': SUPERVISION,
              'upstream_timeouts_and_SDK_retries_unchanged': True}
    result['execution_controller_sha256'] = sha(controller.__file__) if getattr(controller, '__file__', None) else None
    result['execution_plan_sha256'] = sha(controller.BATCH / 'plan.json') if (controller.BATCH / 'plan.json').is_file() else None
    guarded = protected_files(controller.BATCH)
    logger = recovery = cap_observer = proxy = None
    key = 'sk-native-long-probe-' + secrets.token_hex(16)
    request_began = request_ended = None
    front_value = None

    def remember(phase, error):
        result['errors'].append({'phase': phase, 'error_class': type(error).__name__})

    def secret_values():
        values = {key}
        if logger is not None:
            for record in logger.records.values():
                values.update(record['secrets'])
        return values

    def save_safe(name, data):
        safe, categories = controller.redact(data, secret_values())
        write_new(out / name, safe)
        return {'sha256': hashlib.sha256(safe).hexdigest(), 'redactions': categories}

    try:
        for name in ('configure_env', 'log_observer', 'connection_recovery_observer', 'recovery_terminal_gate'):
            if not callable(getattr(controller, name, None)):
                raise RuntimeError('new_epoch_lifecycle_interface_missing')
        # Reserve120seconds for reviewed native stop/log capture and emergency
        # owned-process cleanup; never restart or resend the frontend call.
        async with asyncio.timeout_at(deadline - 120):
            result['network_environment'] = controller.configure_env()
            route = litellm_config.resolve_litellm_route('ai360/gpt-5.2', dict(os.environ))
            if route.requested_model != 'ai360/gpt-5.2' or route.provider_name != 'ai360':
                raise RuntimeError('unexpected_route')
            logger = controller.log_observer(out, 'provider-diagnostic')
            recovery = controller.connection_recovery_observer(out)
            cap_observer = LongCapRuntime(out).install(litellm_runtime)
            result['SDK_budget_observer_sha256'] = cap_observer.source_sha256
            proxy = await litellm_runtime._start_host_litellm(route=route, master_key=key, agent_env={},
                environment='local', session_id=out.name, agent_name='openhands')
            result['proxy_pid'] = proxy.process.pid
            result['installation_before_request'] = recovery.verify_installation(proxy_pid=proxy.process.pid)
            if result['installation_before_request'].get('installation_identity_verified') is not True:
                raise RuntimeError('actual_child_installation_not_verified')
            result['SDK_budget_startup'] = cap_observer.verify(proxy_pid=proxy.process.pid, require_request=False)
            if any(r.get('unresolved_credential_refs') for r in logger.records.values()):
                raise RuntimeError('unresolved_redaction_credentials')
            body = {'model': route.model_alias + '-responses-bridge', 'stream': False,
                    'reasoning': {'effort': 'xhigh'}, 'max_output_tokens': MAX_OUTPUT,
                    'input': [{'role': 'user', 'content': prompt()}]}
            write_new(out / 'front_request.safe.json', json_bytes({'method': 'POST', 'path': '/v1/responses', 'body': body}))
            timeout = httpx.Timeout(connect=15, read=FRONT_READ, write=30, pool=15)
            async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
                request_began = time.monotonic()
                result['frontend_requests_submitted'] = 1
                response = await client.post(proxy.endpoint.local_base_url + '/v1/responses',
                    headers={'Authorization': 'Bearer ' + key}, json=body)
                request_ended = time.monotonic()
                result['front_status'] = response.status_code
                result['front_response'] = save_safe('front_response.body.sanitized.json', response.content)
                write_new(out / 'front_response.metadata.json', json_bytes({'status': response.status_code,
                    'content_type': response.headers.get('content-type'), 'body_bytes': len(response.content)}))
                front_value = response.json()
                result['front_usage'] = front_value.get('usage') if isinstance(front_value, dict) else None
    except BaseException as error:
        remember('setup_or_single_request', error)
    finally:
        if request_began is not None:
            result['front_request_elapsed_seconds'] = (request_ended or time.monotonic()) - request_began
            result['crossed900s'] = result['front_request_elapsed_seconds'] >= 900
        if proxy is not None:
            try:
                result['SDK_budget_evidence'] = cap_observer.verify(proxy_pid=proxy.process.pid, require_request=True)
            except BaseException as error:
                remember('SDK_request_budget', error)
            try:
                async with asyncio.timeout_at(deadline - 15):
                    await proxy.stop()
            except BaseException as error:
                remember('native_stop', error)
                # This is only the exact ownedPopen returned above. Never touch
                # an original proxy/global process. Preserve all partial evidence.
                try:
                    if proxy.process.poll() is None:
                        proxy.process.kill()
                        async with asyncio.timeout_at(deadline - 5):
                            await asyncio.to_thread(proxy.process.wait, 5)
                    result['emergency_owned_proxy_exited'] = proxy.process.poll() is not None
                except BaseException as cleanup:
                    remember('owned_proxy_cleanup', cleanup)
            try:
                result['recovery_terminal_gate'] = controller.recovery_terminal_gate(
                    recovery, logger, expected_model_sends=1)
                if result['recovery_terminal_gate'].get('passed') is not True:
                    raise RuntimeError('single_actual_model_send_not_verified')
            except BaseException as error:
                remember('recovery_terminal_evidence', error)
            try:
                result['installation_after_request'] = recovery.verify_installation(proxy_pid=proxy.process.pid)
                if result['installation_after_request'].get('installation_identity_verified') is not True:
                    raise RuntimeError('terminal_child_installation_not_verified')
                if proxy.trajectory is not None:
                    parsed = proxy.trajectory.model_dump(mode='json')
                    result['native_trace'] = save_safe('llm_trajectory.parsed.sanitized.json', json_bytes(parsed))
                    exchanges = parsed.get('exchanges', [])
                    result['native_provider_exchanges'] = len(exchanges)
                    if len(exchanges) == 1:
                        x = exchanges[0]; request = x['request']['body']; response = x['response']; b = response['body']
                        choices = b.get('choices') or []
                        choice = choices[0] if len(choices) == 1 else {}
                        finish = choice.get('finish_reason')
                        content = choice.get('message', {}).get('content')
                        result.update(native_status=response['status_code'], native_usage=b.get('usage'),
                            native_finish_reason=finish, native_duration_ms=x.get('duration_ms'),
                            native_visible_text_characters=len(content) if isinstance(content, str) else 0,
                            bounded_finish_length=finish == 'length')
                        # Native callback deliberately omits max-token fields;
                        # retain the exact frontend request, never invent wire proof.
                        cap_fields = {k: request[k] for k in ('max_completion_tokens', 'max_tokens', 'max_output_tokens') if k in request}
                        result['native_callback_output_cap_fields'] = cap_fields
                        result['output_cap_evidence'] = 'frontend_request_and_one_shot_SDK_built_request; callback_may_omit_cap; not_successful_transmission_proof'
                        result['native_synthetic_input_gate'] = request.get('messages') == [{'role': 'user', 'content': prompt()}]
                        result['native_protocol_gate'] = bool(response['status_code'] == 200
                            and request.get('model') == x.get('metadata', {}).get('provider_model') == 'gpt-5.2'
                            and request.get('reasoning_effort') == 'xhigh'
                            and request.get('stream', False) is False
                            and all(type(v) is int and v == MAX_OUTPUT for v in cap_fields.values())
                            and result['native_synthetic_input_gate']
                            and positive_usage(b.get('usage')) and finish in ('stop', 'length')
                            and (finish == 'length' or (isinstance(content, str) and bool(content.strip()))))
            except BaseException as error:
                remember('native_evidence', error)
        # Restore the parentwriter BEFORE the earlier-installed log observer.
        for phase, owner in (('cap_observer_uninstall', cap_observer), ('recovery_uninstall', recovery), ('logger_uninstall', logger)):
            if owner is not None:
                try:
                    owner.uninstall()
                except BaseException as error:
                    remember(phase, error)
        try:
            index = json.loads((out / 'gateway-logs/GATEWAY_LOG_RETENTION.json').read_text())
            result['gateway_logs_retained'] = (index.get('artifact_retention_gate') is True
                and index.get('installation_purpose') == 'provider-diagnostic')
        except (OSError, ValueError):
            result['gateway_logs_retained'] = False
        result['canonical_files_unchanged'] = guarded == protected_files(controller.BATCH)
        result['front_protocol_gate'] = (result.get('front_status') == 200 and isinstance(front_value, dict)
            and front_value.get('object') == 'response' and isinstance(front_value.get('output'), list)
            and front_value.get('status') in ('completed', 'incomplete')
            and positive_usage(front_value.get('usage')))
        result['total_elapsed_seconds'] = asyncio.get_running_loop().time() - began
        result['supervision_budget_met'] = result['total_elapsed_seconds'] <= SUPERVISION
        result['passed'] = bool(result['frontend_requests_submitted'] == 1 and result['front_protocol_gate']
            and result.get('native_protocol_gate') and result['gateway_logs_retained']
            and result['canonical_files_unchanged'] and result['supervision_budget_met'] and not result['errors'])
        result['successful_request_crossed900s'] = result['passed'] and result['crossed900s']
        result['long_wait_fix_or_future_stability_proven'] = False
        write_new(out / 'RESULT.json', json_bytes(result))
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--execute-approved', action='store_true')
    p.add_argument('--reviewed-controller-sha256'); p.add_argument('--reviewed-plan-sha256')
    p.add_argument('--reviewed-observer-sha256')
    args = p.parse_args(argv)
    if not args.execute_approved:
        print(json.dumps({'dry': True, 'model_calls': 0, 'planned_frontend_calls': 1,
                          'max_output_tokens': MAX_OUTPUT, 'front_read_seconds': FRONT_READ,
                          'supervision_seconds': SUPERVISION}))
        return
    controller_path = ROOT / 'scripts/run_generalization_xhigh.py'
    if (sha(controller_path) != args.reviewed_controller_sha256 or sha(BATCH / 'plan.json') != args.reviewed_plan_sha256
            or sha(ROOT / 'scripts/native_long_cap_observer.py') != args.reviewed_observer_sha256):
        raise SystemExit('Reviewed newepoch controller/plan hashes required before credential loading')
    sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'skill-repair-benchmark/src'))
    controller = importlib.import_module('scripts.run_generalization_xhigh')
    out = BATCH / 'provider_probes' / ('native-long-' + uuid.uuid4().hex[:12])
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    result = asyncio.run(run_once(controller, out))
    print(json.dumps({k: result[k] for k in ('passed', 'frontend_requests_submitted', 'crossed900s',
                                          'successful_request_crossed900s', 'total_elapsed_seconds')}))
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__': main()
