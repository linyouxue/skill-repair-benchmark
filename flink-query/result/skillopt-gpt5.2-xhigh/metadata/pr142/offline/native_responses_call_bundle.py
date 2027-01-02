"""Read-only, finite native-Responses per-call evidence validator.

Import performs no I/O/native import/installation. Explicit validation reads
only declared source/anchor files and one private frontend+transport bundle.
No bodies/headers/arguments/opaque items are returned or printed. No scores,
iteration limits, training readiness, network/billing or run health are decided.
"""
from copy import deepcopy
import ast
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import types
from typing import Any

PINS = {'parent': '8651a3f64d1cc4f1ee64936dd3f8cd2b1ac08dcd9d4c77a329ee9e99092de731', 'capture': '6cf23222566ea1d6c869d99f984c93d01950f9ba88a5a3e0a01a5273fcbd7532', 'plane': 'd2b775d972bc7f578da4c6b1ab35d4a13078584d85266d4d45d4b555d45c4b19', 'post': '72b51d77c5d9d69364f950f4f7c71663410e46f3993a6f28680781b74c276d85'}
ROLE_FILES = {'parent': '_skillopt_responses_parent.py', 'capture': '_skillopt_responses_capture.py',
              'plane': '_skillopt_responses_plane.py', 'post': '_skillopt_responses_post.py'}
DRIVER = '5df71a6c40ba60aea3953f9f2a5ac8855cfe41f5cacc6ab3c11e3aedd94ad64f'
FRONT_FILES = frozenset(('frontend.raw.json', 'frontend.parsed.json', 'prehook-001.json', 'plane-guard.json',
    'prepared-guard-001.json', 'provider-returned.json', 'native-original-callback-001.json', 'callback-written-001.json'))
TRANSPORT_FILES = frozenset(('original-normalized-body.json', 'actual-prepared-body-001.json', 'terminal-response.json',
                           'upstream-decoded.sse', 'monotonic-receipts.json', 'TRANSPORT.json'))
MODELS = frozenset(('gpt-5.2', 'gpt-5.2-2025-12-11'))
ALIASES = frozenset(('benchflow-ai360-gpt-5.2-responses-bridge', 'gpt-5.2-responses-bridge'))
REDACTOR_SHA = '86554831c8a06e72e4887e4d5c974f50c08e0cae6c95e806aae205befb0824a8'
WRITER_SHA = '0812b4e8dc126b77cb0be5c0391b5cf4b6cca195f75590b3829e9b81e76ad320'


class BundleValidationError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)  # Static code only: never a private value/path.


def require(value, code):
    if not value:
        raise BundleValidationError(code)


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def same(left, right, code):
    require(encoded(left) == encoded(right), code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, 'duplicate_JSON_key')
        result[key] = value
    return result


def parsed(raw):
    try:
        return json.loads(raw, object_pairs_hook=_pairs, parse_constant=lambda value: (_ for _ in ()).throw(BundleValidationError('nonfinite_JSON')))
    except BundleValidationError:
        raise
    except Exception:
        raise BundleValidationError('invalid_JSON') from None


def absolute(path):
    path = Path(path)
    require(path.is_absolute() and '..' not in path.parts, 'absolute_path_required')
    for node in (path, *path.parents):
        require(not node.is_symlink(), 'symlink_forbidden')
    return path


def read_file(path):
    path = absolute(path)
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    with os.fdopen(fd, 'rb') as handle:
        before = os.fstat(handle.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_uid == os.geteuid() and not before.st_mode & 0o022, 'owned_nonwritable_regular_file_required')
        raw = handle.read()
        after = os.fstat(handle.fileno())
    require(before.st_size == after.st_size == len(raw) and before.st_mtime_ns == after.st_mtime_ns, 'file_changed_during_read')
    return raw


def reference(spec):
    require(type(spec) is dict and set(spec) == {'file', 'sha256'}, 'file_reference_shape')
    require(type(spec['sha256']) is str and re.fullmatch('[a-f0-9]{64}', spec['sha256']), 'file_reference_hash')
    path = absolute(spec['file'])
    raw = read_file(path)
    require(sha(raw) == spec['sha256'], 'referenced_file_hash_mismatch')
    return path, raw


def _safe_projection(projection):
    require(type(projection) is dict and projection.get('callback_reference') == 'benchflow_litellm_callback.proxy_handler_instance', 'native_callback_reference')
    require(type(projection.get('router_num_retries')) is int and projection['router_num_retries'] == 0
            and projection.get('disable_cooldowns') is True, 'native_router_policy')
    aliases = projection.get('aliases')
    expected = ALIASES | {'benchflow-ai360-gpt-5.2', 'openai/benchflow-ai360-gpt-5.2', 'gpt-5.2', 'openai/gpt-5.2'}
    require(type(aliases) is list and len(aliases) == 6, 'six_native_aliases')
    names = set()
    for entry in aliases:
        require(type(entry) is dict and entry.get('alias') in expected and entry['alias'] not in names, 'native_alias_identity')
        names.add(entry['alias'])
        require(entry.get('model') == 'openai/gpt-5.2' and entry.get('api_base') == 'https://maas.tatucloud.com/deployer/AIHUBMIX-default/v1'
                and type(entry.get('timeout')) is int and entry['timeout'] == 3600 and entry.get('connection') == 'close', 'native_alias_projection')
    require(names == expected, 'native_alias_set')


def _receipt(receipt, private_root):
    require(type(receipt) is dict and receipt.get("mode") == "formal-child", "formal_v2_profile_only")
    required = {'schema', 'mode', 'private_root', 'pid', 'sources', 'anchor', 'manifest'}
    require(type(receipt) is dict and set(receipt) in (required, required | {'bootstrap_plan', 'anchor_manifest'}), 'receipt_shape')
    require(receipt['schema'] == 'native-responses-call-bundle-receipt-v1'
            and receipt['mode'] in ('formal-child', 'inprocess-diagnostic'), 'receipt_mode')
    require(type(receipt['pid']) is int and receipt['pid'] > 0, 'source_PID_required')
    require(absolute(receipt['private_root']) == private_root, 'receipt_private_root')
    require(type(receipt['sources']) is dict and set(receipt['sources']) == set(PINS), 'four_source_roles_required')
    source_paths, plane_raw = {}, None
    names = {'parent': {'native_responses_runtime_parent.py', ROLE_FILES['parent']},
             'capture': {'native_responses_capture.py', ROLE_FILES['capture']},
             'plane': {'plane_guard.py', ROLE_FILES['plane']},
             'post': {'native_responses_post.py', ROLE_FILES['post']}}
    for role, expected in PINS.items():
        require(receipt['sources'][role]['sha256'] == expected, 'source_pin_mismatch')
        require(Path(receipt['sources'][role]['file']).name in names[role], 'source_file_role')
        path, raw = reference(receipt['sources'][role])
        source_paths[role] = path
        if role == 'plane':
            plane_raw = raw
    require(Path(receipt['anchor']['file']).name == ('RESULT.json' if receipt['mode'] == 'inprocess-diagnostic' else 'CHILD_INSTALLED.json')
            and Path(receipt['manifest']['file']).name == ('SOURCE_SNAPSHOT.json' if receipt['mode'] == 'inprocess-diagnostic' else 'SNAPSHOT.json'), 'anchor_file_names')
    anchor_path, anchor_raw = reference(receipt['anchor'])
    manifest_path, manifest_raw = reference(receipt['manifest'])
    anchor, manifest = parsed(anchor_raw), parsed(manifest_raw)
    require(type(anchor) is dict and type(manifest) is dict, 'anchor_objects')
    if receipt['mode'] == 'inprocess-diagnostic':
        require('bootstrap_plan' not in receipt and anchor_path.name == 'RESULT.json' and manifest_path.name == 'SOURCE_SNAPSHOT.json'
                and anchor_path.parent == manifest_path.parent, 'inprocess_anchor_paths')
        require(anchor.get('schema') == 'native-responses-inprocess-diagnostic-v1'
                and anchor.get('driver_sha256') == manifest.get('driver_sha256') == DRIVER
                and type(anchor.get('pid')) is int and anchor['pid'] == receipt['pid'], 'actual_inprocess_identity')
        same(anchor.get('source_files_sha256'), manifest.get('source_files_sha256'), 'inprocess_source_snapshot')
        source_map = anchor['source_files_sha256']
        for role in ('capture', 'plane', 'post'):
            require(any(Path(rel).name == source_paths[role].name and value == PINS[role] for rel, value in source_map.items()), 'executed_inprocess_component_source')
        require(type(anchor.get('private_files_sha256')) is dict, 'inprocess_private_manifest')
        return plane_raw, anchor['private_files_sha256'], private_root.parent, False
    require('bootstrap_plan' in receipt and 'anchor_manifest' in receipt and anchor_path.name == 'CHILD_INSTALLED.json' and manifest_path.name == 'SNAPSHOT.json', 'formal_anchor_paths')
    require(Path(receipt['anchor_manifest']['file']).name == 'SNAPSHOT.json'
            and (Path(receipt['bootstrap_plan']['file']).name == 'RESPONSES_BOOTSTRAP_PLAN.json'
                 or re.fullmatch('bootstrap-plan-[0-9]+\\.json', Path(receipt['bootstrap_plan']['file']).name)), 'formal_declared_file_names')
    anchor_manifest_path, anchor_manifest_raw = reference(receipt['anchor_manifest'])
    require(anchor_manifest_path.parent == anchor_path.parent, 'anchor_snapshot_directory')
    anchor_manifest = parsed(anchor_manifest_raw)
    bootstrap_path, bootstrap_raw = reference(receipt['bootstrap_plan'])
    require(bootstrap_path.is_relative_to(private_root), 'private_bootstrap_path')
    bootstrap = parsed(bootstrap_raw)
    require(anchor.get('schema') == 'native-Responses-child-installation-v2'
            and type(anchor.get('pid')) is int and anchor['pid'] == receipt['pid'], 'actual_child_identity')
    require(anchor.get('installed') is True and anchor.get('native_callback_instance_reused') is True
            and anchor.get('native_callback_resolved_from_exact_config_pair') is True
            and type(anchor.get('capture_hook_count')) is int and anchor['capture_hook_count'] == 8
            and anchor.get('exact_target_POST_no_redirect_installed') is True and anchor.get('target_redirects_followed') is False
            and anchor.get('aiohttp_environment_proxy_not_disabled') is True, 'child_installation_policy')
    require(bootstrap.get('private_capture_root') == str(private_root), 'actual_child_private_root')
    same(anchor.get('files_sha256'), bootstrap.get('files_sha256'), 'child_source_map_mismatch')
    for role, expected in PINS.items():
        require(anchor['files_sha256'].get(ROLE_FILES[role]) == expected, 'executed_parent_component_source')
    same(anchor.get('public_config_projection'), bootstrap.get('public_config_projection'), 'child_projection_mismatch')
    _safe_projection(anchor['public_config_projection'])
    require(anchor_manifest.get('files_sha256', {}).get('CHILD_INSTALLED.json') == sha(anchor_raw), 'snapshot_child_anchor_hash')
    for role, expected in PINS.items():
        require(anchor_manifest.get('files_sha256', {}).get(ROLE_FILES[role]) == expected, 'snapshot_child_source_hash')
        raw = read_file(anchor_path.parent/ROLE_FILES[role])
        require(sha(raw) == expected, 'snapshot_copied_source_hash')
    require(anchor.get('native_callback_source_sha256') == bootstrap.get('callback_source_sha256')
            == anchor_manifest.get('files_sha256', {}).get('benchflow_litellm_callback.py'), 'native_callback_source_anchor')
    require(sha(read_file(anchor_path.parent/'benchflow_litellm_callback.py')) == anchor['native_callback_source_sha256'], 'native_callback_copied_source_hash')
    require(type(manifest.get('private_files_hash_only')) is dict, 'formal_private_manifest')
    entries = manifest['private_files_hash_only']
    entry = entries.get(str(bootstrap_path.relative_to(private_root)))
    require(type(entry) is dict and entry.get('sha256') == sha(bootstrap_raw) and entry.get('bytes') == len(bootstrap_raw), 'snapshot_bootstrap_hash')
    return plane_raw, entries, private_root, True


def _official_redactor():
    """Extract the exact pinned official pure redactor, without native imports."""
    root = Path(__file__).resolve().parents[3]
    source = read_file(root/'skill-repair-benchmark/src/benchflow/trajectories/types.py')
    writer = read_file(root/'skill-repair-benchmark/src/benchflow/trajectories/_llm_capture.py')
    require(sha(source) == REDACTOR_SHA and sha(writer) == WRITER_SHA, 'official_artifact_redactor_source_changed')
    names = {'_ESCQ', '_SECVAL', '_NAME', '_REDACTION_PATTERNS', 'redact_trajectory_text', 'redact_trajectory_obj', '_redact_field'}
    selected = []
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            selected.append(node)
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in node.targets):
            selected.append(node)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in names:
            selected.append(node)
    require(len(selected) == 7, 'official_redactor_AST_scope')
    scope = {'re': re, 'json': json, 'Any': Any}
    exec(compile(ast.Module(body=selected, type_ignores=[]), '<pinned-official-redactor>', 'exec'), scope)
    return scope['redact_trajectory_obj']


def _usage(value):
    require(type(value) is dict, 'full_provider_usage_required')
    vals = [value.get(k) for k in ('input_tokens', 'output_tokens', 'total_tokens')]
    require(all(type(v) is int and v >= 0 for v in vals) and vals[2] > 0 and vals[0]+vals[1] == vals[2], 'provider_usage_arithmetic')
    safe = {k: value[k] for k in ('input_tokens', 'output_tokens', 'total_tokens')}
    for field, keys in (('input_tokens_details', ('cached_tokens',)), ('output_tokens_details', ('reasoning_tokens',))):
        details = value.get(field)
        if type(details) is dict:
            selected = {}
            for key in keys:
                if key in details and details[key] is not None:
                    require(type(details[key]) is int and details[key] >= 0, 'provider_usage_detail_type')
                    selected[key] = details[key]
            safe[field] = selected
    return safe


def _sse_terminal(raw):
    require(raw.endswith((b'\n\n', b'\r\n\r\n', b'\r\r')), 'incomplete_SSE_frame')
    try:
        text = raw.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
    except UnicodeDecodeError:
        raise BundleValidationError('invalid_SSE_UTF8') from None
    terminal, identity, count, done = None, None, 0, False
    for block in text.split('\n\n'):
        data, event_type = [], None
        for line in block.split('\n'):
            if not line or line.startswith(':'):
                continue
            field, sep, value = line.partition(':')
            if sep and value.startswith(' '):
                value = value[1:]
            if field == 'data': data.append(value)
            elif field == 'event': event_type = value
        if not data:
            continue
        payload = '\n'.join(data)
        if payload == '[DONE]':
            require(terminal is not None and not done, 'invalid_DONE_marker')
            done = True
            continue
        require(terminal is None, 'SSE_event_after_terminal')
        event = parsed(payload)
        require(type(event) is dict and type(event.get('type')) is str and event_type in (None, event['type']), 'SSE_event_shape')
        kind = event['type']
        if kind == 'keepalive':
            require(event_type == 'keepalive' and identity is not None and set(event) == {'type', 'sequence_number'}
                    and type(event['sequence_number']) is int and event['sequence_number'] >= 0, 'invalid_keepalive')
        require(kind not in ('error', 'response.error', 'response.failed') and event.get('error') is None, 'provider_error_event')
        snapshot = event.get('response')
        require(not isinstance(snapshot, dict) or (snapshot.get('error') is None and snapshot.get('status') != 'failed'), 'provider_error_response')
        rid = snapshot.get('id') if type(snapshot) is dict else event.get('response_id')
        if rid is not None:
            require(type(rid) is str and bool(rid), 'SSE_response_id')
            identity = rid if identity is None else identity
            require(rid == identity, 'SSE_response_identity_changed')
        count += 1
        if kind in ('response.completed', 'response.incomplete'):
            require(type(snapshot) is dict and snapshot.get('id') == identity
                    and snapshot.get('status') == ('completed' if kind == 'response.completed' else 'incomplete'), 'SSE_full_terminal_required')
            terminal = snapshot
    require(terminal is not None, 'SSE_terminal_missing')
    return terminal, count, done


def _timestamps(callback, exchange):
    duration = callback.get('duration_ms')
    require(type(duration) in (int, float) and math.isfinite(duration) and duration >= 0, 'callback_duration')
    require(type(exchange.get('duration_ms')) in (int, float) and math.isfinite(exchange['duration_ms'])
            and abs(exchange['duration_ms']-duration) <= 0.000001, 'native_duration_mismatch')
    try:
        start, end = datetime.fromisoformat(callback['start_time']), datetime.fromisoformat(callback['end_time'])
        estart, eend = datetime.fromisoformat(exchange['request']['timestamp']), datetime.fromisoformat(exchange['response']['timestamp'])
        require(end >= start and start == estart and end == eend, 'native_timestamp_mismatch')
    except BundleValidationError:
        raise
    except Exception:
        raise BundleValidationError('native_timestamp_shape') from None


EXECUTED_BUNDLE_SHA = 'f36fe762f5e0ef2775a2263e0ce00d46b8dad51563fd4d69cbe76829daf2c526'
MESSAGE_DTO_SHA = '007ff68b220ce26b9e8b1ff152ff1be8fb043d33544d7d1a2c78d84f01fb9b70'
MESSAGE_DTO_REL = 'skill-repair-benchmark/.venv/lib/python3.12/site-packages/openai/types/responses/response_output_message.py'


def _native_output_comparison(output):
    # Validation-only DTO projection; never mutate either recorded original.
    root = Path(__file__).resolve().parents[3]
    source = read_file(root / MESSAGE_DTO_REL)
    require(sha(source) == MESSAGE_DTO_SHA, 'message_phase_DTO_source_changed')
    classes = [n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == 'ResponseOutputMessage']
    require(len(classes) == 1, 'message_phase_DTO_class')
    fields = [n for n in classes[0].body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'phase']
    expected = ast.parse('phase: Optional[Literal["commentary", "final_answer"]] = None').body[0]
    require(len(fields) == 1 and ast.dump(fields[0], include_attributes=False) == ast.dump(expected, include_attributes=False), 'message_phase_DTO_default')
    result = deepcopy(output)
    for item in result:
        if type(item) is dict and item.get('type') == 'function_call' and 'namespace' not in item:
            item['namespace'] = None  # Existing observed DTO default.
        if type(item) is dict and item.get('type') == 'message' and 'phase' not in item:
            item['phase'] = None  # Exact pinned ResponseOutputMessage default only.
    return result



def validate_call_bundle(frontendDir, transportDir, llm_exchange, parent_child_receipt):
    """Validate one closed call; callers separately gate complete run/call sets."""
    front_dir, transport_dir = absolute(frontendDir), absolute(transportDir)
    private_root = absolute(parent_child_receipt['private_root'])
    mode = private_root.stat()
    require(stat.S_ISDIR(mode.st_mode) and mode.st_uid == os.geteuid() and stat.S_IMODE(mode.st_mode) == 0o700, 'owned0700_private_root_required')
    require(front_dir.parent == private_root/'frontend' and transport_dir.parent == private_root/'transport'
            and re.fullmatch('[a-f0-9]{32}', front_dir.name) and re.fullmatch('[a-f0-9]{32}', transport_dir.name), 'scoped_bundle_directories')
    for directory in (front_dir.parent, transport_dir.parent, front_dir, transport_dir):
        st = directory.stat()
        require(st.st_uid == os.geteuid() and stat.S_IMODE(st.st_mode) == 0o700, 'owned0700_bundle_directories')
    require({p.name for p in front_dir.iterdir()} == FRONT_FILES and {p.name for p in transport_dir.iterdir()} == TRANSPORT_FILES, 'complete_single_callback_send_file_set')
    plane_raw, manifest, manifest_root, executed_parent = _receipt(parent_child_receipt, private_root)
    raws, values, artifacts = {}, {}, {}
    for directory, names in ((front_dir, FRONT_FILES), (transport_dir, TRANSPORT_FILES)):
        for name in names:
            path = directory/name
            raw = read_file(path)
            relative = str(path.relative_to(manifest_root))
            entry = manifest.get(relative)
            expected = entry.get('sha256') if type(entry) is dict else entry
            require(sha(raw) == expected, 'bundle_manifest_hash_mismatch')
            if type(entry) is dict:
                require(type(entry.get('bytes')) is int and entry['bytes'] == len(raw), 'bundle_manifest_size_mismatch')
            raws[name] = raw
            artifacts[str(path.relative_to(private_root))] = sha(raw)
            if name.endswith('.json'):
                values[name] = parsed(raw)
    early = values['frontend.raw.json']
    same(early, values['frontend.parsed.json'], 'early_raw_parsed_mismatch')
    hook = values['prehook-001.json']
    require(type(hook) is dict and set(hook) == {'call_type', 'before', 'after', 'native_input_preservation'} and hook['call_type'] == 'aresponses', 'single_native_prehook')
    marker = hook['native_input_preservation']
    require(type(marker) is dict and set(marker) == {'schema', 'original_dedupe_code_sha256', 'bypass_count', 'only_exact_owned_data_input_object'}
            and marker['schema'] == 'native-Responses-owned-input-preservation-v2'
            and marker['original_dedupe_code_sha256'] == '0bd1f5cc623a375e9e8f5986f4e031ed5ed9963b46a7692197c8d9b8bd379b9b'
            and type(marker['bypass_count']) is int and marker['bypass_count'] == 1
            and marker['only_exact_owned_data_input_object'] is True, 'native_input_preservation_marker')
    plane = types.ModuleType('_verified_finite_plane_guard')
    exec(compile(plane_raw, '<verified-plane6e6>', 'exec'), plane.__dict__)
    try:
        guard = plane.validate_front_to_normalized(early, hook['before'], hook['after'], values['original-normalized-body.json'])
        prepared = plane.validate_prepared(guard['expected_normalized'], values['actual-prepared-body-001.json'])
    except Exception:
        raise BundleValidationError('plane_validation_rejected') from None
    same(guard, values['plane-guard.json'], 'stored_plane_report_mismatch')
    pg = values['prepared-guard-001.json']
    same(pg.get('checked'), prepared, 'stored_prepared_report_mismatch')
    require(pg.get('prepared_body_sha256') == sha(raws['actual-prepared-body-001.json'])
            and type(pg.get('bytes')) is int and pg['bytes'] == len(raws['actual-prepared-body-001.json']), 'prepared_bytes_anchor')
    transport = values['TRANSPORT.json']
    require(transport.get('schema') == 'native-responses-post-candidate-v1' and transport.get('source_sha256') == PINS['post']
            and type(transport.get('pid')) is int and transport['pid'] == parent_child_receipt['pid']
            and transport.get('request_id') == transport_dir.name, 'actual_transport_source_PID')
    require(type(transport.get('httpx_send_entry_count')) is int and transport['httpx_send_entry_count'] == 1
            and type(transport.get('upstream_status_code')) is int and transport['upstream_status_code'] == 200
            and transport.get('mime_class') == 'event-stream' and transport.get('complete') is True
            and transport.get('response_closed') is True and transport.get('failure_classes') == []
            and type(transport.get('collection_seconds')) is int and transport['collection_seconds'] == 3600
            and type(transport.get('close_seconds')) is int and transport['close_seconds'] == 10, 'closed_single_success_transport')
    expected_transport_files = TRANSPORT_FILES - {'TRANSPORT.json'}
    require(type(transport.get('files_sha256')) is dict and set(transport['files_sha256']) == expected_transport_files, 'transport_manifest_file_set')
    require(all(transport['files_sha256'][name] == sha(raws[name]) for name in expected_transport_files), 'transport_file_hash_mismatch')
    raw_terminal, count, done = _sse_terminal(raws['upstream-decoded.sse'])
    terminal = values['terminal-response.json']
    same(raw_terminal, terminal, 'raw_SSE_terminal_mismatch')
    require(type(transport.get('event_count')) is int and transport['event_count'] == count, 'SSE_event_count_mismatch')
    status = terminal.get('status')
    require(terminal.get('object') == 'response' and terminal.get('model') in MODELS
            and status in ('completed', 'incomplete') and terminal.get('error') is None
            and type(terminal.get('id')) is str and bool(terminal['id']) and type(terminal.get('output')) is list, 'provider_terminal_shape')
    details = terminal.get('incomplete_details')
    require((status == 'completed' and details is None) or (status == 'incomplete' and type(details) is dict
            and details.get('reason') in ('max_output_tokens', 'content_filter')), 'provider_terminal_status')
    require(transport.get('terminal_status') == status, 'transport_terminal_status_mismatch')
    usage = _usage(terminal.get('usage'))
    returned = values['provider-returned.json']
    require(returned.get('transport_id') == transport_dir.name and returned.get('terminal_status') == status, 'provider_return_link')
    same(returned.get('response'), terminal, 'provider_return_full_body_mismatch')
    callback = values['native-original-callback-001.json']
    written = values['callback-written-001.json']
    same(callback.get('native_responses_input_preservation'), [marker], 'private_callback_input_preservation_link')
    require(callback.get('event') == written.get('event') == 'success'
            and callback.get('call_type') == 'aresponses'
            and callback.get('native_responses_protocol_epoch') == 'native-responses-transport-candidate-v1'
            and callback.get('native_frontend_capture_id') == written.get('native_frontend_capture_id') == front_dir.name
            and written.get('provider_capture_id') == transport_dir.name
            and type(written.get('callback_count')) is int and written['callback_count'] == 1
            and written.get('native_write_returned') is True, 'single_written_native_callback_link')
    require(callback.get('request', {}).get('method') == 'POST' and callback['request'].get('path') == '/v1/responses', 'native_callback_request_path')
    same(callback['request'].get('body'), early, 'callback_early_body_mismatch')
    native_body = callback.get('response')
    require(type(native_body) is dict and native_body.get('model') == early['model']
            and type(native_body.get('id')) is str and bool(native_body['id'])
            and native_body.get('status') == status and native_body.get('error') is None, 'native_mapped_response')
    output_comparison = _native_output_comparison(terminal['output'])
    same(native_body.get('output'), output_comparison, 'native_output_changed')
    same(native_body.get('incomplete_details'), details, 'native_terminal_details_changed')
    for original_usage in (callback.get('usage'), native_body.get('usage')):
        require(type(original_usage) is dict and type(original_usage.get('total_tokens')) is int
                and original_usage['total_tokens'] == terminal['usage']['total_tokens'], 'original_native_total_usage_mismatch')
        if 'input_tokens' in original_usage or 'output_tokens' in original_usage:
            require(original_usage.get('input_tokens') == terminal['usage']['input_tokens']
                    and original_usage.get('output_tokens') == terminal['usage']['output_tokens']
                    and type(original_usage.get('input_tokens')) is int and type(original_usage.get('output_tokens')) is int,
                    'original_native_split_usage_mismatch')
    exchange = llm_exchange
    # The actual private diagnostic dump is raw. Formal public LLM JSONL is
    # emitted by the pinned official writer with redact_keys=True. This fixed
    # projection is selected by mode, never by trying alternatives on mismatch.
    project = _official_redactor() if executed_parent else deepcopy
    require(type(exchange) is dict and exchange.get('request', {}).get('method') == 'POST'
            and exchange['request'].get('path') == '/v1/responses'
            and type(exchange.get('response', {}).get('status_code')) is int and exchange['response']['status_code'] == 200, 'native_exchange_shape')
    same(exchange['request'].get('body'), project(early), 'LLM_early_body_mismatch')
    same(exchange['response'].get('body'), project(native_body), 'LLM_native_response_changed')
    metadata = exchange.get('metadata')
    require(type(metadata) is dict and metadata.get('native_frontend_capture_id') == front_dir.name
            and metadata.get('provider_capture_id') == transport_dir.name and metadata.get('provider_terminal_status') == status
            and metadata.get('native_responses_protocol_epoch') == 'native-responses-transport-candidate-v1'
            and not metadata.get('native_responses_capture_binding_missing') and not metadata.get('transport_failure'), 'LLM_capture_link')
    same(metadata.get('native_responses_input_preservation'), project([marker]), 'LLM_input_preservation_link')
    same(metadata.get('provider_native_response'), project(terminal), 'LLM_full_provider_body_changed')
    same(metadata.get('native_original_request_projection'), project(callback.get('native_original_request_projection')), 'native_original_projection_link')
    _timestamps(callback, exchange)
    receipts = values['monotonic-receipts.json']
    require(type(receipts) is list and bool(receipts), 'transport_receipts_required')
    require(all(type(item) is dict and type(item.get('seconds')) in (int, float) and math.isfinite(item['seconds']) and item['seconds'] >= 0 for item in receipts), 'receipt_time_shape')
    require(all(a['seconds'] <= b['seconds'] for a, b in zip(receipts, receipts[1:])), 'receipt_time_order')
    sends = [item for item in receipts if item.get('stage') == 'httpx_send_entered']
    headers = [item for item in receipts if item.get('stage') == 'headers']
    require(len(sends) == len(headers) == 1 and type(sends[0].get('ordinal')) is int and sends[0]['ordinal'] == 1
            and sends[0].get('body_sha256') == sha(raws['actual-prepared-body-001.json'])
            and headers[0].get('status') == 200 and headers[0].get('mime_class') == 'event-stream'
            and receipts[-1].get('stage') == 'finished' and receipts[-1].get('response_closed') is True, 'actual_send_receipts')
    require(receipts.index(sends[0]) < receipts.index(headers[0]) < len(receipts)-1, 'actual_receipt_stage_order')
    chunks = [item for item in receipts if item.get('stage') == 'decoded_chunk']
    require(all(type(item.get('bytes')) is int and item['bytes'] >= 0 for item in chunks)
            and sum(item['bytes'] for item in chunks) == len(raws['upstream-decoded.sse']), 'actual_decoded_byte_receipts')
    require(len([item for item in receipts if item.get('stage') == 'SSE_event']) == count, 'actual_SSE_event_receipts')
    return {'schema': 'native-responses-validated-call-bundle-v1', 'source_profile': 'formal-native-responses-actual171-v2',
            'validation_mode': 'posthoc-pinned-message-phase-DTO-default',
            'validation_baseline_executed_bundle_sha256': EXECUTED_BUNDLE_SHA,
            'execution_bundle_identity_requires_run_receipt': True,
            'posthoc_validator_sha256': sha(read_file(Path(__file__).resolve())),
            'message_phase_DTO_source_sha256': MESSAGE_DTO_SHA,
            'comparison_only_message_phase_absent_to_null_count': sum(type(item) is dict and item.get('type') == 'message' and 'phase' not in item for item in terminal['output']),
            'original_execution_ENV_or_score_modified': False,
            'passed': True, 'pid': parent_child_receipt['pid'],
            'mode': parent_child_receipt['mode'], 'executed_parent_verified': executed_parent,
            'parent_source_is_validation_only_for_inprocess': not executed_parent,
            'official_artifact_redaction_comparison': executed_parent,
            'official_redactor_source_sha256': REDACTOR_SHA if executed_parent else None,
            'official_writer_source_sha256': WRITER_SHA if executed_parent else None,
            'capture_id': front_dir.name, 'transport_id': transport_dir.name, 'source_sha256': dict(PINS),
            'provider_model': terminal['model'], 'terminal_status': status,
            'incomplete_reason': details.get('reason') if type(details) is dict else None,
            'usage': usage, 'full_original_provider_usage_sha256': sha(encoded(terminal['usage'])),
            'early_request_sha256': sha(raws['frontend.raw.json']), 'provider_response_id_sha256': sha(terminal['id'].encode()),
            'native_mapped_response_id_sha256': sha(native_body['id'].encode()), 'artifact_sha256': artifacts,
            'SSE_event_count': count, 'optional_DONE_observed': done, 'httpx_send_entries': 1,
            'transport_entries_not_TCP_or_billing_proof': True, 'scientific_run_health_score_training_not_decided': True}
