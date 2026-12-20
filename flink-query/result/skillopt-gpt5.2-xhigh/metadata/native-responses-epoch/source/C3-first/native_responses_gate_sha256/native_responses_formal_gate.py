"""Offline validation of retained native Responses planes; no installation or I/O on import.

Callers supply an already stopped owned runtime and the pinned pure plane module.
Returned reports contain identifiers/counts/hash provenance only, never payloads.
"""
from copy import deepcopy
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
import stat
import os

ALIASES = {'benchflow-ai360-gpt-5.2-responses-bridge', 'gpt-5.2-responses-bridge'}
ENDPOINT = 'https://maas.tatucloud.com/deployer/AIHUBMIX-default/v1/responses'
POST_SHA = 'efc230f1a402b71fb830ec8a87546b704d7cfb89719660892219a413ce285f82'


def require(value, code):
    if not value:
        raise ValueError(code)


def same(a, b):
    return json.dumps(a, sort_keys=True, ensure_ascii=False, allow_nan=False) == json.dumps(b, sort_keys=True, ensure_ascii=False, allow_nan=False)


def model(value):
    if value == 'gpt-5.2':
        return True
    if type(value) is not str:
        return False
    try:
        return datetime.strptime(value, 'gpt-5.2-%Y-%m-%d').strftime('gpt-5.2-%Y-%m-%d') == value
    except ValueError:
        return False


def provider_usage(value):
    require(type(value) is dict, 'provider_usage_missing')
    values = [value.get(k) for k in ('input_tokens', 'output_tokens', 'total_tokens')]
    require(all(type(n) is int and n >= 0 for n in values) and values[2] > 0 and sum(values[:2]) == values[2], 'provider_usage_invalid')
    return values


def callback_gate(exchanges):
    failures, fronts, transports, responses = [], set(), set(), set()
    if type(exchanges) is not list or not exchanges:
        return {'passed': False, 'callbacks': 0, 'failure_classes': ['missing_native_callbacks']}
    for ordinal, exchange in enumerate(exchanges, 1):
        try:
            request, response, meta = exchange['request']['body'], exchange['response'], exchange['metadata']
            native, provider = response['body'], meta['provider_native_response']
            require(type(response['status_code']) is int and response['status_code'] == 200, 'provider_non200')
            require(all(v is None for v in (exchange.get('error'), response.get('error'), native.get('error'), provider.get('error'), meta.get('transport_failure'))), 'provider_error')
            require(meta.get('native_responses_capture_binding_missing') in (None, False), 'capture_binding_missing')
            require(meta.get('native_responses_protocol_epoch') == 'native-responses-transport-candidate-v1' and meta.get('call_type') in ('responses', 'aresponses'), 'native_protocol')
            require(request.get('model') in ALIASES and request.get('reasoning') == {'effort': 'xhigh'} and ('reasoning_effort' not in request or request['reasoning_effort'] == 'xhigh'), 'frontend_model_effort')
            require(type(request.get('temperature')) is float and request['temperature'] == 1.0 and request.get('store') is False and ('stream' not in request or request['stream'] is False), 'frontend_generation')
            require(('prompt_cache_key' in request) == ('prompt_cache_retention' in request) and ('prompt_cache_key' not in request or (type(request['prompt_cache_key']) is str and type(request['prompt_cache_retention']) is str and request['prompt_cache_retention'] == '24h')), 'frontend_cache_pair')
            require('max_output_tokens' not in request or request['max_output_tokens'] is None, 'formal_cap_injected')
            require(provider.get('object') == 'response' and model(provider.get('model')), 'provider_model')
            require(provider.get('status') in ('completed', 'incomplete') and provider['status'] == meta.get('provider_terminal_status'), 'provider_terminal')
            if provider['status'] == 'incomplete':
                require(type(provider.get('incomplete_details')) is dict and provider['incomplete_details'].get('reason') in ('max_output_tokens', 'content_filter'), 'incomplete_details')
            else:
                require(provider.get('incomplete_details') is None, 'completed_details')
            require(type(provider.get('output')) is list, 'provider_output')
            provider_usage(provider.get('usage'))
            require(native.get('model') in ALIASES or model(native.get('model')), 'native_model')
            usage = native.get('usage')
            require(type(usage) is dict and bool(usage), 'native_usage_missing')
            for key in ('input_tokens', 'output_tokens', 'total_tokens', 'prompt_tokens', 'completion_tokens'):
                if key in usage:
                    mapped = {'prompt_tokens': 'input_tokens', 'completion_tokens': 'output_tokens'}.get(key, key)
                    require(type(usage[key]) is int and usage[key] >= 0 and usage[key] == provider['usage'][mapped], 'native_usage_disagrees')
            require('total_tokens' in usage and usage['total_tokens'] == provider['usage']['total_tokens'], 'native_total_usage')
            ids = (meta.get('native_frontend_capture_id'), meta.get('provider_capture_id'), provider.get('id'))
            for value in ids[:2]:
                require(type(value) is str and bool(re.fullmatch('[0-9a-f]{32}', value)), 'capture_identity')
            require(type(ids[2]) is str and bool(ids[2]), 'provider_response_id')
            require(ids[0] not in fronts and ids[1] not in transports and ids[2] not in responses, 'duplicate_response_identity')
            fronts.add(ids[0]); transports.add(ids[1]); responses.add(ids[2])
            duration = exchange.get('duration_ms')
            require(type(duration) in (int, float) and math.isfinite(duration) and duration >= 0, 'callback_duration')
            stamps = [datetime.fromisoformat(exchange[side]['timestamp'].replace('Z', '+00:00')) for side in ('request', 'response')]
            require((stamps[0].tzinfo is None) == (stamps[1].tzinfo is None) and stamps[1] >= stamps[0], 'callback_time_order')
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            failures.append({'ordinal': ordinal, 'class': 'native_Responses_callback_invalid'})
    return {'passed': not failures, 'callbacks': len(exchanges), 'failures': failures,
            'failure_classes': ['native_Responses_callback_invalid'] if failures else []}



def request_gate(owner, exchanges, bundle_validator, *, component_sources):
    """Whole-runtime count/source ledger gate; per-call parsing is delegated."""
    callback = callback_gate(exchanges)
    require(callback['passed'], 'callbacks_invalid')
    require(len(owner.records) == 1 and not owner.errors, 'single_owned_runtime')
    row = next(iter(owner.records.values()))
    process = row.get('process')
    require(process is not None and process.poll() is not None and process.pid == row['process_pid'], 'owned_proxy_not_stopped')
    root = Path(row['private_capture_root'])
    require('.local' in root.parts and root.is_absolute() and not root.is_symlink() and root.stat().st_uid == os.geteuid() and stat.S_IMODE(root.stat().st_mode) == 0o700, 'private_capture_root')
    ledger = row['captures'][-1]['private_files_hash_only']
    actual = {}
    for path in root.rglob('*'):
        require(not path.is_symlink(), 'private_tree_symlink')
        if path.is_file():
            value = path.stat()
            require(value.st_uid == os.geteuid() and stat.S_ISREG(value.st_mode) and not value.st_mode & 0o022, 'private_member_owner_or_writable')
            actual[str(path.relative_to(root))] = {'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'bytes': value.st_size}
    require(same(actual, ledger), 'private_full_ledger_changed')
    front_ids = {x['metadata']['native_frontend_capture_id'] for x in exchanges}
    transport_ids = {x['metadata']['provider_capture_id'] for x in exchanges}
    for name, wanted in (('frontend', front_ids), ('transport', transport_ids)):
        branch = root / name
        require(branch.is_dir() and not branch.is_symlink() and {p.name for p in branch.iterdir()} == wanted and all(p.is_dir() and not p.is_symlink() for p in branch.iterdir()), 'orphan_or_missing_capture')
    def link(path):
        require(path.is_file() and not path.is_symlink(), 'retained_anchor_missing')
        return {'file': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    anchors = [i for i, capture in enumerate(row['captures'], 1) if 'CHILD_INSTALLED.json' in capture['files_sha256']]
    require(bool(anchors), 'child_installation_anchor_missing')
    snapshot = owner.public_root / (row['id']+'-'+str(len(row['captures']))) / 'SNAPSHOT.json'
    anchor = owner.public_root / (row['id']+'-'+str(anchors[-1])) / 'CHILD_INSTALLED.json'
    bootstraps = sorted(root.glob('bootstrap-plan-*.json'))
    require(bool(bootstraps), 'bootstrap_plan_missing')
    receipt = {'schema': 'native-responses-call-bundle-receipt-v1', 'mode': 'formal-child',
               'private_root': str(root), 'pid': process.pid, 'sources': component_sources,
               'anchor': link(anchor), 'anchor_manifest': link(anchor.parent/'SNAPSHOT.json'),
               'manifest': link(snapshot), 'bootstrap_plan': link(bootstraps[-1])}
    evidence = []
    for exchange in exchanges:
        meta = exchange['metadata']; fid, tid = meta['native_frontend_capture_id'], meta['provider_capture_id']
        report = bundle_validator.validate_call_bundle(root/'frontend'/fid, root/'transport'/tid, exchange, receipt)
        require(report['passed'] is True, 'call_bundle_invalid')
        evidence.append(report)
    return {'passed': True, 'callbacks': len(exchanges), 'httpx_send_entries': len(exchanges),
            'actual_proxy_pid': process.pid, 'requests': evidence, 'failure_classes': [],
            'origin_evidence_is_HTTPX_entry_not_remote_receipt': True,
            'old_Chat_prebody_or_SSE_helpers_installed': False}
