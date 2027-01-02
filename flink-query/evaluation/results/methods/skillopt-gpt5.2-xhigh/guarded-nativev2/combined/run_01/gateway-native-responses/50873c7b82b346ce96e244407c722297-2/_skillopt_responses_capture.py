"""Explicitly installed capture owner for a dedicated native Responses proxy.

No imports of native libraries, I/O, credentials or installation on import.
The caller must supply the independently reviewed post seam and plane guard.
All bodies stay in a private vault; no headers/environment are persisted.
"""
import asyncio
from contextvars import ContextVar
from copy import deepcopy
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import stat
import types
import uuid

ENDPOINT = 'https://maas.tatucloud.com/deployer/AIHUBMIX-default/v1/responses'

FRONT_ALIASES = frozenset({'benchflow-ai360-gpt-5.2-responses-bridge', 'gpt-5.2-responses-bridge'})
NATIVE_DEDUPE_CODE_SHA256 = '0bd1f5cc623a375e9e8f5986f4e031ed5ed9963b46a7692197c8d9b8bd379b9b'


def _code_shape(code):
    return {'code': code.co_code.hex(), 'consts': [_constant_shape(x) for x in code.co_consts],
            'names': code.co_names, 'varnames': code.co_varnames, 'freevars': code.co_freevars,
            'cellvars': code.co_cellvars, 'argcount': code.co_argcount, 'posonly': code.co_posonlyargcount,
            'kwonly': code.co_kwonlyargcount, 'flags': code.co_flags, 'nlocals': code.co_nlocals,
            'stacksize': code.co_stacksize, 'exceptiontable': code.co_exceptiontable.hex()}


def _constant_shape(value):
    if isinstance(value, types.CodeType):
        return {'nested_code': _code_shape(value)}
    if type(value) is tuple:
        return {'tuple': [_constant_shape(x) for x in value]}
    require(type(value) in (str, int, float, bool, type(None)), 'unexpected_native_helper_constant')
    return value


def native_helper_code_sha256(function):
    require(isinstance(getattr(function, '__code__', None), types.CodeType), 'native_helper_code_missing')
    return hashlib.sha256(json.dumps(_code_shape(function.__code__), sort_keys=True,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()


class _CallbackGlobalsOwner:
    """Attribute ownership view of the actual loader's globals, no module cache."""
    def __init__(self, namespace):
        object.__setattr__(self, '_namespace', namespace)

    def __getattr__(self, name):
        if name != '_dedupe_contiguous_tool_results':
            raise AttributeError(name)
        if name not in self._namespace:
            raise AttributeError(name)
        return self._namespace[name]

    def __setattr__(self, name, value):
        require(name == '_dedupe_contiguous_tool_results', 'unexpected_callback_global_hook')
        self._namespace[name] = value



class CaptureError(RuntimeError):
    pass


def require(value, reason):
    if not value:
        raise CaptureError(reason)


def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def write_new(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'wb') as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def private_directory(path):
    path = Path(path)
    require(path.is_absolute(), 'absolute_private_root_required')
    for node in (path, *path.parents):
        if node.exists() or node.is_symlink():
            value = node.lstat()
            require(stat.S_ISDIR(value.st_mode) and not stat.S_ISLNK(value.st_mode), 'unsafe_private_ancestor')
            if value.st_uid == os.geteuid():
                require(not value.st_mode & 0o022, 'writable_private_ancestor')
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(path.stat().st_uid == os.geteuid() and stat.S_IMODE(path.stat().st_mode) == 0o700,
            'private_root_must_be_owned_0700')
    return path


class ResponsesCapture:
    def __init__(self, *, private_root=None, frontend_alias=None, post_factory=None,
                 plane_guard=None, enabled=False):
        self.enabled = enabled is True
        self.private_root = Path(private_root) if private_root is not None else None
        self.frontend_alias = frontend_alias
        self.post_factory = post_factory
        self.plane_guard = plane_guard
        self.context = ContextVar('skillopt_native_responses_capture', default=None)
        self.input_scope = ContextVar('skillopt_native_responses_input_preservation', default=None)
        self.install_rollback_errors = []
        self.records = []
        self.originals = None
        self.first_failure = None

    def install(self, *, proxy_module, processing_class, logger_class, http_handler_class):
        require(self.enabled and self.originals is None, 'explicit_single_install_required')
        require(callable(self.post_factory) and self.plane_guard is not None, 'reviewed_components_required')
        require(self.frontend_alias in FRONT_ALIASES,
                'exact_frontend_alias_required')
        root = private_directory(self.private_root)
        front_root = private_directory(root / 'frontend')
        transport_root = private_directory(root / 'transport')
        old_read = proxy_module._read_request_body
        old_process = processing_class.base_process_llm_request
        old_pre = logger_class.async_pre_call_hook
        callback_globals = getattr(old_pre, '__globals__', None)
        require(type(callback_globals) is dict, 'actual_callback_globals_required')
        callback_owner = _CallbackGlobalsOwner(callback_globals)
        old_dedupe = callback_globals.get('_dedupe_contiguous_tool_results')
        require(native_helper_code_sha256(old_dedupe) == NATIVE_DEDUPE_CODE_SHA256, 'native_dedupe_provenance_changed')
        old_base = logger_class._base_record
        old_write = logger_class._write
        old_post = http_handler_class.post
        import httpx
        old_send = httpx.AsyncClient.send
        methods = (old_read, old_process, old_pre, old_base, old_write, old_post, old_send, old_dedupe)
        require(not any(getattr(fn, '_skillopt_responses_capture_owner', None) for fn in methods),
                'capture_method_already_owned')
        thin = self.post_factory(old_post, evidence_root=transport_root, enabled=True)
        owner = self

        @wraps(old_read)
        async def read(request, *args, **kwargs):
            if request.method != 'POST' or request.url.path != '/v1/responses':
                return await old_read(request, *args, **kwargs)
            raw = await request.body()
            frontend = json.loads(raw)
            require(type(frontend) is dict and frontend.get('model') == owner.frontend_alias,
                    'unexpected_frontend_model')
            require(not set(frontend).intersection({'api_key', 'headers', 'secret_fields', 'proxy_server_request'}),
                    'internal_or_credential_fields_in_frontend')
            directory = private_directory(front_root / uuid.uuid4().hex)
            record = {'capture_id': directory.name, 'directory': directory,
                      'frontend': deepcopy(frontend), 'path': request.url.path,
                      'prehook': [], 'providers': [], 'failure': None,
                      'prepared_entries_checked': 0,
                      'callback_count': 0, 'written_event': asyncio.Event()}
            write_new(directory / 'frontend.raw.json', raw)
            write_new(directory / 'frontend.parsed.json', encoded(frontend))
            request.state.skillopt_native_responses_capture = record
            owner.records.append(record)
            result = await old_read(request, *args, **kwargs)
            require(result == frontend and await request.body() == raw, 'native_parser_changed_frontend')
            return result

        @wraps(old_process)
        async def process(instance, *args, **kwargs):
            request = kwargs.get('request')
            record = getattr(getattr(request, 'state', None), 'skillopt_native_responses_capture', None)
            token = owner.context.set(record)
            try:
                return await old_process(instance, *args, **kwargs)
            finally:
                owner.context.reset(token)

        @wraps(old_dedupe)
        def dedupe(items):
            scope = owner.input_scope.get()
            record = owner.context.get()
            if (scope is not None and scope['record'] is record and items is scope['input']
                    and record['path'] == '/v1/responses' and record['frontend']['model'] == owner.frontend_alias
                    and scope['call_type'] in ('responses', 'aresponses')):
                scope['bypass_count'] += 1
                return items
            return old_dedupe(items)

        @wraps(old_pre)
        async def pre(instance, user_api_key_dict, cache, data, call_type):
            record = owner.context.get()
            if record is None:
                return await old_pre(instance, user_api_key_dict, cache, data, call_type)
            keys = set(record['frontend']) - {'metadata', 'litellm_metadata'}
            before = {key: deepcopy(data[key]) for key in keys if key in data}
            require(getattr(callback_owner, '_dedupe_contiguous_tool_results') is dedupe,
                    'native_dedupe_owner_changed')
            scoped = (record['path'] == '/v1/responses' and record['frontend']['model'] == owner.frontend_alias
                      and any(record is value for value in owner.records)
                      and call_type in ('responses', 'aresponses') and type(data.get('input')) is list)
            scope = {'record': record, 'input': data.get('input'), 'call_type': call_type, 'bypass_count': 0}
            token = owner.input_scope.set(scope if scoped else None)
            try:
                result = await old_pre(instance, user_api_key_dict, cache, data, call_type)
            finally:
                owner.input_scope.reset(token)
            updated = data if result is None else result
            after = {key: deepcopy(updated[key]) for key in keys if key in updated}
            marker = {'schema': 'native-Responses-owned-input-preservation-v2',
                      'original_dedupe_code_sha256': NATIVE_DEDUPE_CODE_SHA256,
                      'bypass_count': scope['bypass_count'],
                      'only_exact_owned_data_input_object': True}
            if scoped:
                require(scope['bypass_count'] == 1, 'native_input_helper_not_called_once')
            item = {'call_type': call_type, 'before': before, 'after': after,
                    'native_input_preservation': marker}
            record['prehook'].append(item)
            write_new(record['directory'] / ('prehook-%03d.json' % len(record['prehook'])), encoded(item))
            return result

        @wraps(old_base)
        def base(instance, kwargs, start_time, end_time):
            result = old_base(instance, kwargs, start_time, end_time)
            record = owner.context.get()
            if record is None:
                result['native_responses_protocol_epoch'] = 'native-responses-transport-candidate-v1'
                result['native_responses_capture_binding_missing'] = True
                return result
            result['native_original_request_projection'] = deepcopy(result.get('request'))
            result['request'] = {'method': 'POST', 'path': record['path'],
                                 'body': deepcopy(record['frontend'])}
            result['native_frontend_capture_id'] = record['capture_id']
            result['native_responses_input_preservation'] = [deepcopy(x['native_input_preservation']) for x in record['prehook']]
            result['native_responses_protocol_epoch'] = 'native-responses-transport-candidate-v1'
            return result

        @wraps(old_post)
        async def post(handler, url, *args, **kwargs):
            record = owner.context.get()
            # A tracked frontend may never silently escape the reviewed seam.
            if record is None:
                require(str(url) != ENDPOINT, 'target_POST_without_early_frontend_capture')
                return await thin(handler, url, *args, **kwargs)
            try:
                require(str(url) == ENDPOINT, 'tracked_POST_left_exact_provider_endpoint')
                require(owner.first_failure is None, 'prior_failed_request_blocks_further_provider_calls')
                require(len(record['prehook']) == 1, 'exactly_one_prehook_required')
                observed = record['prehook'][0]
                guard = owner.plane_guard.validate_front_to_normalized(
                    record['frontend'], observed['before'], observed['after'], kwargs.get('json'))
                record['expected_normalized'] = deepcopy(guard['expected_normalized'])
                write_new(record['directory'] / 'plane-guard.json', encoded(guard))
                result = await thin(handler, url, *args, **kwargs)
                metadata = {'transport_id': result.extensions['skillopt_native_responses_capture_id'],
                            'terminal_status': result.extensions['skillopt_native_responses_terminal_status'],
                            'response': deepcopy(result.json())}
                record['providers'].append(metadata)
                write_new(record['directory'] / 'provider-returned.json', encoded(metadata))
                return result
            except BaseException as exc:
                if record['failure'] is None:
                    record['failure'] = {'exception_class': type(exc).__name__,
                                         'transport_id': getattr(exc, 'skillopt_native_responses_capture_id', None)}
                    if owner.first_failure is not None:
                        record['failure']['blocked_by_prior_capture_id'] = owner.first_failure['capture_id']
                    else:
                        owner.first_failure = {'capture_id': record['capture_id'],
                                               'transport_id': record['failure']['transport_id']}
                    try:
                        write_new(record['directory'] / 'post-failure.json', encoded(record['failure']))
                    except Exception:
                        # Evidence failure must not replace the actual model-
                        # path exception or cause a second generation request.
                        record['failure']['evidence_write_failed'] = True
                else:
                    record['failure']['subsequent_post_refusals'] = record['failure'].get('subsequent_post_refusals', 0) + 1
                raise

        @wraps(old_send)
        async def send(client, request, *args, **kwargs):
            record = owner.context.get()
            if record is None:
                return await old_send(client, request, *args, **kwargs)
            require(request.method == 'POST' and str(request.url) == ENDPOINT,
                    'tracked_prepared_request_left_exact_provider_endpoint')
            require('expected_normalized' in record, 'prepared_request_without_normalized_guard')
            record['prepared_entries_checked'] += 1
            ordinal = record['prepared_entries_checked']
            # This checks the real prepared Request before the actual send.
            # Unlike Python dict equality, the guard distinguishes bool/int
            # and other JSON type changes. Never persist request headers.
            try:
                checked = owner.plane_guard.validate_prepared(record['expected_normalized'], json.loads(request.content))
            except BaseException as exc:
                failure = {'exception_class': type(exc).__name__, 'passed': False,
                           'prepared_body_sha256': hashlib.sha256(request.content).hexdigest(),
                           'bytes': len(request.content), 'origin_send_entered': False}
                try:
                    write_new(record['directory'] / ('prepared-guard-%03d.json' % ordinal), encoded(failure))
                except Exception:
                    pass
                raise
            write_new(record['directory'] / ('prepared-guard-%03d.json' % ordinal), encoded({
                'checked': checked, 'prepared_body_sha256': hashlib.sha256(request.content).hexdigest(),
                'bytes': len(request.content),
                'send_entry_is_not_remote_receipt_or_TCP_byte_proof': True}))
            return await old_send(client, request, *args, **kwargs)

        @wraps(old_write)
        def write(instance, payload):
            record = owner.context.get()
            if record is None:
                payload['native_responses_capture_binding_missing'] = True
                return old_write(instance, payload)
            record['callback_count'] += 1
            ordinal = record['callback_count']
            try:
                write_new(record['directory'] / ('native-original-callback-%03d.json' % ordinal), encoded(payload))
            except Exception as exc:
                # Still let native logging retain the failure. Missing private
                # evidence blocks publication; it must not erase a callback.
                payload['native_responses_capture_binding_missing'] = True
                payload['capture_evidence_write_error_class'] = type(exc).__name__
            providers = record['providers']
            if payload.get('event') == 'success' and len(providers) != 1:
                payload['native_responses_capture_binding_missing'] = True
            if len(providers) == 1:
                provider = providers[0]
                payload['provider_native_response'] = deepcopy(provider['response'])
                payload['provider_capture_id'] = provider['transport_id']
                payload['provider_terminal_status'] = provider['terminal_status']
            else:
                payload['transport_failure'] = deepcopy(record['failure'])
                payload['provider_capture_id'] = (record['failure'] or {}).get('transport_id')
            payload['native_frontend_capture_id'] = record['capture_id']
            result = old_write(instance, payload)
            try:
                write_new(record['directory'] / ('callback-written-%03d.json' % ordinal), encoded({
                    'callback_count': ordinal, 'event': payload.get('event'),
                    'native_frontend_capture_id': record['capture_id'],
                    'provider_capture_id': payload.get('provider_capture_id'),
                    'native_write_returned': True}))
            except Exception:
                # Do not signal a complete drain when its marker is missing.
                # The original native line has nevertheless been written.
                return result
            record['written_event'].set()
            return result

        replacements = ((callback_owner, '_dedupe_contiguous_tool_results', old_dedupe, dedupe),
                        (proxy_module, '_read_request_body', old_read, read),
                        (processing_class, 'base_process_llm_request', old_process, process),
                        (logger_class, 'async_pre_call_hook', old_pre, pre),
                        (logger_class, '_base_record', old_base, base),
                        (logger_class, '_write', old_write, write),
                        (http_handler_class, 'post', old_post, post),
                        (httpx.AsyncClient, 'send', old_send, send))
        applied = []
        try:
            for target, name, original, replacement in replacements:
                require(getattr(target, name) is original, 'capture_install_owner_changed')
                replacement._skillopt_responses_capture_owner = self
                setattr(target, name, replacement)
                applied.append((target, name, original, replacement))
        except BaseException as primary:
            for target, name, original, replacement in reversed(applied):
                try:
                    if getattr(target, name) is replacement:
                        setattr(target, name, original)
                    else:
                        self.install_rollback_errors.append(name)
                except BaseException:
                    self.install_rollback_errors.append(name)
            if self.install_rollback_errors:
                primary.add_note('capture installation rollback did not own all hooks')
            raise
        self.originals = replacements
        return self

    async def wait_written(self, *, expected, timeout):
        require(len(self.records) == expected, 'unexpected_frontend_capture_count')
        for record in self.records:
            await asyncio.wait_for(record['written_event'].wait(), timeout)
            require(record['callback_count'] == 1, 'duplicate_or_missing_callback')
        require(len(self.records) == expected, 'frontend_capture_count_changed_during_drain')

    def restore(self):
        require(self.originals is not None, 'capture_not_installed')
        changed = []
        for target, name, original, replacement in reversed(self.originals):
            try:
                if getattr(target, name, None) is replacement:
                    setattr(target, name, original)
                else:
                    changed.append(name)
            except Exception:
                changed.append(name)
        self.originals = None
        require(not changed, 'capture_ownership_changed')


def enrich_exchange_metadata(original):
    """Uninstalled parser adapter. Keep raw native fields plus source links."""
    @wraps(original)
    def metadata(record, *, request_body, agent_name):
        result = original(record, request_body=request_body, agent_name=agent_name)
        if record.get('native_responses_protocol_epoch') == 'native-responses-transport-candidate-v1':
            for key in ('native_frontend_capture_id', 'provider_capture_id', 'provider_native_response',
                        'provider_terminal_status', 'native_original_request_projection',
                        'native_responses_capture_binding_missing', 'transport_failure',
                        'native_responses_input_preservation'):
                if key in record:
                    result[key] = deepcopy(record[key])
            result['native_responses_protocol_epoch'] = record['native_responses_protocol_epoch']
        return result
    return metadata
