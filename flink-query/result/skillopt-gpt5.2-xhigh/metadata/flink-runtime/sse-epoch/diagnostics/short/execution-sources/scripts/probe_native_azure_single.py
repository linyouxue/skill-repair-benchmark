"""One separately approved Azure-route native functional diagnostic, dry by default.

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


PADDING_ASCII_BYTES = 81920
EXPECTED_RESPONSE_MODEL = "gpt-5.2-2025-12-11"
AZURE_PATH = "/deployer/AZUREOPENAI-default/v1/chat/completions"


def prompt():
    prefix = "Synthetic Python course; invented records only. This inert ASCII note is not a task or data source. "
    padding = (prefix * (PADDING_ASCII_BYTES // len(prefix) + 1))[:PADDING_ASCII_BYTES]
    return padding + "\nCall record_environment_probe exactly once with status ok. No files, network or other actions."


def profile_body(model):
    return {"model": model, "stream": False, "reasoning": {"effort": "xhigh"},
        "max_output_tokens": MAX_OUTPUT, "input": [{"role": "user", "content": prompt()}],
        "tools": [{"type": "function", "name": "record_environment_probe",
            "description": "Record the status of this synthetic environment probe.", "strict": True,
            "parameters": {"type": "object", "properties": {"status": {"type": "string", "enum": ["ok"]}},
                "required": ["status"], "additionalProperties": False}}],
        "tool_choice": {"type": "function", "name": "record_environment_probe"},
        "parallel_tool_calls": False}


def profile_sha256():
    return hashlib.sha256(json_bytes(profile_body("benchflow-ai360-gpt-5.2-responses-bridge"))).hexdigest()


def valid_function_arguments(raw):
    if not isinstance(raw, str): return False
    def no_duplicates(pairs):
        value = {}
        for key, item in pairs:
            if key in value: raise ValueError("duplicate_function_argument")
            value[key] = item
        return value
    try: return json.loads(raw, object_pairs_hook=no_duplicates) == {"status": "ok"}
    except (ValueError, TypeError): return False


def native_function_gate(body):
    try:
        choices = body["choices"]
        calls = choices[0]["message"]["tool_calls"]
        call = calls[0]
        return (len(choices) == len(calls) == 1 and choices[0]["finish_reason"] == "tool_calls"
            and call["type"] == "function" and isinstance(call.get("id"), str) and bool(call["id"])
            and call["function"]["name"] == "record_environment_probe"
            and valid_function_arguments(call["function"]["arguments"]))
    except (KeyError, IndexError, TypeError): return False


def frontend_function_gate(body):
    try:
        if not isinstance(body, dict) or not isinstance(body.get("output"), list): return False
        if not all(isinstance(x, dict) for x in body["output"]): return False
        calls = [x for x in body["output"] if x.get("type") == "function_call"]
        return (len(calls) == 1 and calls[0]["name"] == "record_environment_probe"
            and isinstance(calls[0].get("call_id"), str) and bool(calls[0]["call_id"])
            and valid_function_arguments(calls[0]["arguments"]))
    except (KeyError, IndexError, TypeError): return False


def positive_usage(value):
    if not isinstance(value, dict) or type(value.get('total_tokens')) is not int or value['total_tokens'] <= 0:
        return False
    pairs = (('prompt_tokens', 'completion_tokens'), ('input_tokens', 'output_tokens'))
    complete = any(all(k in value for k in pair) for pair in pairs)
    return complete and all(type(value[k]) is int and value[k] >= 0
               for k in ('prompt_tokens', 'completion_tokens', 'input_tokens', 'output_tokens') if k in value)


def protected_files(batch):
    values = {str(p): sha(p) for p in batch.glob('*.json')
            if p.name in {'PROVIDER_PREFLIGHT.json', 'plan.json'} or p.name.startswith(('RUNTIME_CANARY_', 'AGENT_PREFLIGHT_', 'AUDIT'))}
    values.update({relative: sha(ROOT / relative) for relative in SOURCE_PATHS})
    return values


async def run_once(controller, out):
    """Explicit execution lane; controller provides reviewed lifecycle adapters."""
    import httpx
    from benchflow.providers import litellm_config, litellm_runtime
    from scripts.gpt52_azure_route_candidate import apply_gpt52_azure_route
    from scripts.gpt52_prebody_injection_runtime_azure_candidate import PrebodyInjectionRuntime
    from scripts.gpt52_azure_single_probe_observer import evaluate_events

    began = asyncio.get_running_loop().time()
    deadline = began + SUPERVISION
    result = {'formal_trial': False, 'task_score': None, 'content_quality_assessed': False,
              'passed': False, 'frontend_requests_submitted': 0, 'crossed900s': False,
              'successful_request_crossed900s': False, 'errors': [], 'source_sha256': sha(__file__),
              'opaque_backend_internal_reasoning_strength_proven': False, 'model': 'ai360/gpt-5.2', 'reasoning_effort': 'xhigh', 'max_output_tokens': MAX_OUTPUT,
              'front_read_seconds': FRONT_READ, 'supervision_seconds': SUPERVISION,
              'upstream_timeouts_and_SDK_retries_unchanged': True}
    result['execution_controller_sha256'] = sha(controller.__file__) if getattr(controller, '__file__', None) else None
    result['execution_plan_sha256'] = sha(controller.BATCH / 'plan.json') if (controller.BATCH / 'plan.json').is_file() else None
    guarded = protected_files(controller.BATCH)
    logger = recovery = observer = proxy = None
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
            result['route_selection'] = apply_gpt52_azure_route(approved=True, requested_model='ai360/gpt-5.2')
            route = litellm_config.resolve_litellm_route('ai360/gpt-5.2', dict(os.environ))
            if (route.requested_model != 'ai360/gpt-5.2' or route.provider_name != 'ai360'
                    or route.model_alias != 'benchflow-ai360-gpt-5.2'):
                raise RuntimeError('unexpected_route')
            logger = controller.log_observer(out, 'provider-diagnostic')
            child = ROOT / 'scripts/gpt52_prebody_connect_retry_azure_candidate.py'
            recovery = PrebodyInjectionRuntime(out, child_source=child, child_sha256=sha(child),
                proxy_url=result['network_environment']['host_proxy']).install(litellm_runtime)
            source = ROOT / 'scripts/gpt52_azure_single_probe_observer.py'
            observer = SingleObserverRuntime(out, purpose='provider-diagnostic', child_source=source,
                child_sha256=sha(source)).install(litellm_runtime)
            proxy = await litellm_runtime._start_host_litellm(route=route, master_key=key, agent_env={},
                environment='local', session_id=out.name, agent_name='openhands')
            result['proxy_pid'] = proxy.process.pid
            result['installation_before_request'] = recovery.verify_installation(proxy_pid=proxy.process.pid)
            if result['installation_before_request'].get('installation_identity_verified') is not True:
                raise RuntimeError('actual_child_installation_not_verified')
            result['single_observer_startup'] = observer.verify_startup(proxy_pid=proxy.process.pid)
            if any(r.get('unresolved_credential_refs') for r in logger.records.values()):
                raise RuntimeError('unresolved_redaction_credentials')
            body = profile_body(route.model_alias + '-responses-bridge')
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
                result['upstream_connection_gate'] = await observer.capture_before_shutdown(
                    expected_proxy_pid=proxy.process.pid)
                if not result['upstream_connection_gate'].get('actual_client_connection_lifecycle_observed'):
                    raise RuntimeError('one_actual_Azure_request_not_verified')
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
                        result['native_tools_present'] = bool(request.get('tools'))
                        result['native_protocol_gate'] = bool(response['status_code'] == 200
                            and not (x.get('error') or response.get('error') or b.get('error'))
                            and type(b.get('created')) is int and b['created'] > 0
                            and request.get('model') == x.get('metadata', {}).get('provider_model') == 'gpt-5.2'
                            and request.get('reasoning_effort') == 'xhigh'
                            and request.get('stream', False) is False
                            and all(type(v) is int and v == MAX_OUTPUT for v in cap_fields.values())
                            and result['native_synthetic_input_gate']
                            and positive_usage(b.get('usage')) and finish in ('stop', 'length', 'tool_calls')
                            and b.get('model') == EXPECTED_RESPONSE_MODEL)
                        result['native_function_gate'] = native_function_gate(b)
                        result['native_front_function_identity_matches'] = bool(
                            result['native_function_gate'] and isinstance(front_value, dict)
                            and frontend_function_gate(front_value)
                            and b['choices'][0]['message']['tool_calls'][0]['id'] ==
                                [v for v in front_value['output'] if v.get('type') == 'function_call'][0]['call_id']
                            and b['choices'][0]['message']['tool_calls'][0]['function']['arguments'] ==
                                [v for v in front_value['output'] if v.get('type') == 'function_call'][0]['arguments'])
                        result['native_response_model'] = b.get('model')
                        result['native_created'] = b.get('created')
            except BaseException as error:
                remember('native_evidence', error)
        if proxy is not None:
            result['owned_proxy_exited'] = proxy.process.poll() is not None
        # Restore the parentwriter BEFORE the earlier-installed log observer.
        for phase, owner in (('single_observer_uninstall', observer), ('recovery_uninstall', recovery), ('logger_uninstall', logger)):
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
            and not front_value.get('error') and front_value.get('status') in ('completed', 'incomplete')
            and positive_usage(front_value.get('usage')))
        result['total_elapsed_seconds'] = asyncio.get_running_loop().time() - began
        result['supervision_budget_met'] = result['total_elapsed_seconds'] <= SUPERVISION
        result['passed'] = bool(result['frontend_requests_submitted'] == 1 and result['front_protocol_gate']
            and result.get('native_protocol_gate') and result.get('native_function_gate')
            and frontend_function_gate(front_value) and result.get('native_front_function_identity_matches')
            and result['gateway_logs_retained']
            and result.get('upstream_connection_gate', {}).get('actual_client_connection_lifecycle_observed')
            and result.get('recovery_terminal_gate', {}).get('passed')
            and result.get('owned_proxy_exited') is True
            and result['canonical_files_unchanged'] and result['supervision_budget_met'] and not result['errors'])
        result['successful_request_crossed900s'] = result['passed'] and result['crossed900s']
        result['wire_xhigh_and_plain_model_API_contract_verified'] = bool(
            result.get('native_protocol_gate') and result.get('upstream_connection_gate', {}).get('actual_client_connection_lifecycle_observed'))
        result['xhigh_interpretation'] = 'Requested xhigh on actual wire + official plain GPT5.2 contract + accepted expected dated response; no claim of opaque internal reasoning introspection.'
        result['long_wait_fix_or_future_stability_proven'] = False
        write_new(out / 'RESULT.json', json_bytes(result))
    return result


# Parent writer11fb stays unchanged; only its hard-coded two-request evaluator
# is replaced in this diagnostic subclass. No global/module monkeypatch is used.
def observer_runtime_class():
    from scripts.gpt52_probe_observer_runtime import DiagnosticObserverRuntime
    from scripts.gpt52_azure_single_probe_observer import evaluate_events

    class SingleObserverRuntime(DiagnosticObserverRuntime):
        def verify_startup(self, *, proxy_pid):
            events = [json.loads(x) for x in (self.evidence / 'UPSTREAM_CONNECTION_EVENTS.jsonl').read_text().splitlines()]
            installed = [e for e in events if e.get('kind') == 'observer_installed']
            if not (self.writer_calls == 1 and len(installed) == 1
                    and installed[0].get('pid') == proxy_pid
                    and installed[0].get('source_sha256') == self.child_sha256
                    and installed[0].get('purpose') == 'provider-diagnostic'
                    and installed[0].get('maximum_requests') == 1
                    and not any(e.get('kind') in ('sdk_prepared', 'aiohttp_outbound') for e in events)):
                raise RuntimeError('single_Azure_observer_startup_not_verified')
            return {'actual_child_pid': proxy_pid, 'source_sha256': self.child_sha256,
                    'maximum_requests': 1, 'installed_before_model_send': True}

        async def capture_before_shutdown(self, *, expected_proxy_pid, wait_seconds=5):
            if type(expected_proxy_pid) is not int or expected_proxy_pid <= 0 or not 0 <= wait_seconds <= 5:
                raise RuntimeError('invalid_capture_bounds')
            deadline = time.monotonic() + wait_seconds
            path = self.evidence / 'UPSTREAM_CONNECTION_EVENTS.jsonl'
            while True:
                cutoff = time.time()
                raw = path.read_bytes() if path.is_file() else b''
                events = [json.loads(line) for line in raw.decode('utf-8', errors='strict').splitlines() if line]
                result = evaluate_events(events, cutoff_unix_time=cutoff)
                if result['actual_client_connection_lifecycle_observed'] or time.monotonic() >= deadline:
                    break
                await asyncio.sleep(0.1)
            installed = [e for e in events if e.get('kind') == 'observer_installed']
            identity = (self.writer_calls == 1 and len(installed) == 1
                and installed[0].get('pid') == expected_proxy_pid
                and installed[0].get('source_sha256') == self.child_sha256)
            result.update(captured_before_parent_shutdown=True, cutoff_unix_time=cutoff,
                child_source_sha256=self.child_sha256, writer_calls=self.writer_calls,
                parent_helper_sha256=sha(ROOT / 'scripts/gpt52_probe_observer_runtime.py'),
                diagnostic_driver_sha256=sha(__file__), journal_sha256=hashlib.sha256(raw).hexdigest(),
                immutable_pre_shutdown_journal='PRE_SHUTDOWN_EVENTS.jsonl',
                child_installation_identity_matches=bool(identity), expected_proxy_pid=expected_proxy_pid,
                credentials_or_full_headers_or_config_recorded=False)
            if not identity:
                result['actual_client_connection_lifecycle_observed'] = False
            write_new(self.evidence / 'PRE_SHUTDOWN_EVENTS.jsonl', raw)
            write_new(self.evidence / 'PRE_SHUTDOWN_REVIEW.json', json_bytes(result))
            return result
    return SingleObserverRuntime


SOURCE_PATHS = (
    'scripts/probe_native_azure_single.py', 'scripts/gpt52_azure_single_probe_observer.py',
    'scripts/gpt52_azure_route_candidate.py',
    'scripts/gpt52_prebody_connect_retry_azure_candidate.py',
    'scripts/gpt52_prebody_injection_runtime_azure_candidate.py',
    'scripts/gpt52_probe_observer_runtime.py', 'scripts/run_generalization_xhigh.py',
    'scripts/gpt52_gateway_timeout.py', 'scripts/gpt52_gateway_connection_policy.py',
    'scripts/gateway_log_retention_candidate.py', 'scripts/tatu_network.py',
)


def validate_approval(path, expected_sha256):
    """No controller import, credentials, subprocesses, directory writes or sockets."""
    from datetime import datetime, timezone
    path = Path(path)
    if path.is_symlink() or sha(path) != expected_sha256:
        raise RuntimeError('approval_file_identity_mismatch')
    value = json.loads(path.read_bytes())
    required = {'approved': True, 'approved_by': 'root',
        'purpose': 'single-Azure-native-synthetic-diagnostic',
        'maximum_frontend_requests': 1, 'maximum_origin_model_sends': 1,
        'profile_sha256': profile_sha256(), 'base_url': 'https://maas.tatucloud.com/deployer/AZUREOPENAI-default/v1',
        'model': 'gpt-5.2', 'max_output_tokens': 32768, 'reasoning_effort': 'xhigh', 'stream': False}
    if any(type(value.get(k)) is not type(v) or value.get(k) != v for k, v in required.items()):
        raise RuntimeError('exact_single_call_approval_required')
    expiry = datetime.fromisoformat(value['expires_at'].replace('Z', '+00:00'))
    if expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
        raise RuntimeError('approval_expired')
    pins = value.get('source_sha256')
    if not isinstance(pins, dict) or set(pins) != set(SOURCE_PATHS):
        raise RuntimeError('exact_source_set_required')
    for relative in SOURCE_PATHS:
        file = ROOT / relative
        if file.is_symlink() or sha(file) != pins[relative]:
            raise RuntimeError('approved_source_changed')
    if sha(BATCH / 'plan.json') != value.get('plan_sha256'):
        raise RuntimeError('approved_plan_changed')
    plan = json.loads((BATCH / 'plan.json').read_bytes())
    if plan['network_environment']['runtime_sha256'] != value.get('runtime_sha256'):
        raise RuntimeError('approved_network_epoch_changed')
    return value


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--execute-approved', action='store_true')
    p.add_argument('--approval'); p.add_argument('--reviewed-approval-sha256')
    args = p.parse_args(argv)
    if not args.execute_approved:
        print(json.dumps({'dry': True, 'network_calls': 0, 'model_calls': 0,
            'planned_frontend_calls': 1, 'profile_sha256': profile_sha256(),
            'padding_ASCII_bytes': PADDING_ASCII_BYTES, 'max_output_tokens': MAX_OUTPUT,
            'front_read_seconds': FRONT_READ, 'supervision_seconds': SUPERVISION}))
        return
    if not args.approval or not args.reviewed_approval_sha256:
        raise SystemExit('Fresh exact one-call root approval required before credentials')
    approval = validate_approval(args.approval, args.reviewed_approval_sha256)
    # One immutable consumption marker per approval, even if setup later fails.
    # No diagnostic may silently reuse a failed/capped/short-call approval.
    consumed = BATCH / 'startup_checks/azure-one-call-approval-consumed'
    consumed.mkdir(mode=0o700, exist_ok=True)
    write_new(consumed / (args.reviewed_approval_sha256 + '.json'),
        json_bytes({'approval_sha256': args.reviewed_approval_sha256,
            'profile_sha256': profile_sha256(), 'claimed_before_credentials': True}))
    os.environ['LITELLM_LOCAL_MODEL_COST_MAP'] = 'True'
    sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'skill-repair-benchmark/src'))
    controller = importlib.import_module('scripts.run_generalization_xhigh')
    globals()['SingleObserverRuntime'] = observer_runtime_class()
    out = BATCH / 'provider_probes' / ('native-azure-single-' + uuid.uuid4().hex[:12])
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    write_new(out / 'ROOT_APPROVAL_IDENTITY.json', json_bytes({
        'approval_sha256': args.reviewed_approval_sha256, 'profile_sha256': profile_sha256(),
        'source_sha256': approval['source_sha256'], 'plan_sha256': approval['plan_sha256'],
        'runtime_sha256': approval['runtime_sha256'], 'maximum_frontend_requests': 1,
        'maximum_origin_model_sends': 1}))
    result = asyncio.run(run_once(controller, out))
    print(json.dumps({k: result[k] for k in ('passed', 'frontend_requests_submitted',
        'total_elapsed_seconds', 'long_wait_fix_or_future_stability_proven')}))
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__': main()
