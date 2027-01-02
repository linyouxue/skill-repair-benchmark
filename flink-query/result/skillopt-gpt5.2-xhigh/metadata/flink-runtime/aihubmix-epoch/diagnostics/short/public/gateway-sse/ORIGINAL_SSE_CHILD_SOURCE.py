"""Uninstalled, exact AIHUBMIX GPT-5.2 SDK SSE -> native non-stream candidate.

No imports of native/client libraries or patches on import. Private decoded HTTP
application bytes are evidence, not packet/TLS bytes. No retry or experiment
approval is supplied. The parent must separately pin the six native deployments.
"""
from __future__ import annotations

import asyncio
from bisect import bisect_left
import codecs
from contextvars import ContextVar
import hashlib
import json
import os
import re
from pathlib import Path
import ssl
import time
from urllib.parse import urlsplit
import uuid

BASE = 'https://maas.tatucloud.com/deployer/AIHUBMIX-default/v1/'
ENDPOINT = BASE + 'chat/completions'
ELAPSED_SECONDS = 3600
CLOSE_SECONDS = 10
MAX_BODY_BYTES = 16 * 1024 * 1024
MAX_SSE_BYTES = 64 * 1024 * 1024
_SCOPE = ContextVar('aihubmix_sse_request', default=None)
_BUSY = False

class IncompleteSSE(RuntimeError):
    pass


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _private_directory(path, *, unique=False):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError('Absolute evidence directory required')
    for p in [path, *path.parents]:
        if p.is_symlink():
            raise ValueError('Symlink evidence path')
    if unique:
        path.mkdir(mode=0o700, exist_ok=False)
    else:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.stat().st_mode & 0o077:
        raise ValueError('Evidence directory must be private 0700')
    return path


def _write(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())


def _json(path, value):
    _write(path, (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode())


def _exact_url(value, *, base=False):
    u = urlsplit(str(value))
    return (u.scheme == 'https' and u.hostname == 'maas.tatucloud.com'
            and u.port in (None, 443) and not u.username and not u.password
            and not u.query and not u.fragment
            and u.path == ('/deployer/AIHUBMIX-default/v1/' if base
                           else '/deployer/AIHUBMIX-default/v1/chat/completions'))


def _proxy(value):
    u = urlsplit(value)
    if not (u.scheme == 'http' and u.hostname == '127.0.0.1' and u.port
            and not u.username and not u.password and u.path in ('', '/')
            and not u.query and not u.fragment):
        raise ValueError('Caller-verified unauthenticated loopback proxy required')
    return value.rstrip('/')


def _generation(data):
    body = dict(data)
    body.pop('extra_headers', None)
    body.pop('stream', None)
    options = dict(body.get('stream_options') or {})
    options.pop('include_usage', None)
    if options:
        body['stream_options'] = options
    else:
        body.pop('stream_options', None)
    return body


def eligible(client, data):
    # Non-target and already-stream operations preserve the original method.
    return (data.get('model') == 'gpt-5.2' and not data.get('stream')
            and urlsplit(str(client.base_url)).hostname == 'maas.tatucloud.com')


class Evidence:
    def __init__(self, root):
        root = _private_directory(root)
        self.rid = uuid.uuid4().hex
        self.directory = _private_directory(root / self.rid, unique=True)
        self.started = time.monotonic()
        self.receipts = []
        self.sse = bytearray()
        self.chunks = []
        self.sdk = []
        self.aiohttp = []
        self.headers_seconds = None
        self.upstream_status_code = None
        self.upstream_content_type = None
        self.filter_metadata_count = 0
        self.closed = False
        self.close_error = None
        self.decoder = codecs.getincrementaldecoder('utf-8')('strict')

    def seconds(self):
        return time.monotonic() - self.started

    def observe_response(self, response):
        self.upstream_status_code = response.status_code
        media_type = response.headers.get('content-type', '').split(';', 1)[0].strip().lower()
        self.upstream_content_type = (media_type if media_type in {'text/event-stream', 'application/json', 'text/plain'}
                                      else ('other' if media_type else None))

    def receive(self, block):
        if not isinstance(block, bytes) or len(self.sse) + len(block) > MAX_SSE_BYTES:
            raise IncompleteSSE('Invalid or oversized SSE content')
        self.sse.extend(block)
        self.receipts.append({'seconds': self.seconds(), 'bytes': len(block),
                              'offset': len(self.sse) - len(block)})
        self.decoder.decode(block, final=False)

    def finish(self, *, status, error_class, caps):
        _write(self.directory / 'upstream-decoded.sse', bytes(self.sse))
        _json(self.directory / 'chunks.json', self.chunks)
        comments = []
        offset = 0
        ends = [r['offset'] + r['bytes'] for r in self.receipts]
        for line in self.sse.splitlines(keepends=True):
            end = offset + len(line)
            if line.startswith(b':'):
                receipt = bisect_left(ends, end)
                comments.append({'offset': offset, 'bytes': len(line), 'seconds': self.receipts[receipt]['seconds'] if receipt < len(self.receipts) else None})
            offset = end
        _json(self.directory / 'timing.json', {
            'headers_received_seconds': self.headers_seconds,
            'byte_receipts': self.receipts, 'ended_seconds': self.seconds(),
            'clock': 'monotonic offsets',
            'comment_lines': len(comments), 'comment_events': comments,
            'sdk_prepared_requests': self.sdk, 'aiohttp_post_sends': self.aiohttp})
        files = {p.name: sha(p.read_bytes()) for p in self.directory.iterdir()}
        _json(self.directory / 'TRANSPORT.json', {
            'schema': 'aihubmix-gpt52-sse-candidate-v1', 'request_id': self.rid,
            'pid': os.getpid(), 'source_sha256': sha(Path(__file__).read_bytes()),
            'status': status, 'complete': status == 'completed',
            'error_class': error_class, 'close_error_class': self.close_error,
            'httpx_response_closed': self.closed,
            'actual_upstream_status_code': self.upstream_status_code,
            'safe_upstream_content_type': self.upstream_content_type,
            'content_type_is_normalized_allowlisted_media_type': True,
            'azure_prompt_filter_metadata_count': self.filter_metadata_count,
            'TCP_connection_closed_proven': False,
            'sdk_prepared_count': len(self.sdk), 'aiohttp_post_send_count': len(self.aiohttp),
            'frontend_stream': False, 'upstream_stream': True,
            'explicit_output_cap': caps or 'unspecified',
            'elapsed_collection_budget_seconds': ELAPSED_SECONDS,
            'close_budget_seconds': CLOSE_SECONDS,
            'native_retries_modified': False,
            'captured_scope': 'decoded HTTP SSE bytes, not TLS/packet or unredacted historical wire',
            'request_response_headers_or_credentials_recorded': False,
            'private_only': True, 'publication_allowed': False,
            'files_sha256': files})


class ChunkIdentity:
    """Validate provider chunk identity before SDK delta accumulation."""
    def __init__(self, data):
        self.n = data.get('n', 1)
        if type(self.n) is not int or self.n < 1:
            raise IncompleteSSE('Invalid requested choice count')
        self.identity = None
        self.filter_metadata_seen = False
        self.finished = set()
        self.tool_ids = {}
        self.usage = None

    def check(self, chunk):
        # Azure's documented prompt annotation is metadata, not an empty model
        # response. Recognize only this exact leading envelope; keep all raw
        # records and never seed SDK completion state with its empty identity.
        required = {'id', 'object', 'created', 'model', 'choices', 'prompt_filter_results'}
        if ('prompt_filter_results' in chunk and required <= set(chunk)
                and set(chunk) <= required | {'usage'}
                and all(type(chunk[k]) is str and chunk[k] == '' for k in ('id', 'object', 'model'))
                and type(chunk['created']) is int and chunk['created'] == 0
                and type(chunk['choices']) is list and chunk['choices'] == []
                and chunk.get('usage') is None):
            results = chunk['prompt_filter_results']
            if type(results) is not list or not results:
                raise IncompleteSSE('Malformed Azure prompt filter metadata')
            indexes = []
            for result in results:
                if (type(result) is not dict or set(result) != {'prompt_index', 'content_filter_results'}
                        or type(result['prompt_index']) is not int or result['prompt_index'] < 0
                        or type(result['content_filter_results']) is not dict):
                    raise IncompleteSSE('Malformed Azure prompt filter metadata')
                indexes.append(result['prompt_index'])
            if len(set(indexes)) != len(indexes) or self.identity is not None or self.filter_metadata_seen:
                raise IncompleteSSE('Repeated or non-leading Azure prompt filter metadata')
            self.filter_metadata_seen = True
            return False
        identity = (chunk.get('id'), chunk.get('model'), chunk.get('created'))
        if (not isinstance(identity[0], str) or not identity[0]
                or not isinstance(identity[1], str)
                or not re.fullmatch(r'gpt-5\.2(?:-\d{4}-\d{2}-\d{2})?', identity[1])
                or type(identity[2]) is not int or identity[2] < 0
                or chunk.get('object') != 'chat.completion.chunk'):
            raise IncompleteSSE('Invalid stream identity')
        if self.identity is None:
            self.identity = identity
        elif self.identity != identity:
            raise IncompleteSSE('Stream identity changed')
        usage = chunk.get('usage')
        if usage is not None:
            if self.usage is not None and usage != self.usage:
                raise IncompleteSSE('Conflicting provider usage')
            self.usage = usage
        seen = set()
        for choice in chunk.get('choices', []):
            index = choice.get('index')
            if type(index) is not int or not 0 <= index < self.n or index in seen:
                raise IncompleteSSE('Invalid or duplicate choice index')
            seen.add(index)
            delta = choice.get('delta') or {}
            if index in self.finished and (delta or choice.get('finish_reason') is not None):
                raise IncompleteSSE('Delta or duplicate finish after terminal choice')
            tool_seen = set()
            for tool in delta.get('tool_calls') or []:
                ti = tool.get('index')
                if type(ti) is not int or ti < 0 or ti in tool_seen:
                    raise IncompleteSSE('Invalid or duplicate tool index')
                tool_seen.add(ti)
                tid = tool.get('id')
                if tid is not None:
                    if not isinstance(tid, str) or not tid or (index, ti) in self.tool_ids:
                        raise IncompleteSSE('Invalid or repeated tool ID')
                    if tid in self.tool_ids.values():
                        raise IncompleteSSE('Conflicting tool ID')
                    self.tool_ids[index, ti] = tid
                elif (index, ti) not in self.tool_ids:
                    raise IncompleteSSE('Tool delta before tool identity')
            if choice.get('finish_reason') is not None:
                self.finished.add(index)
        return True


def _aggregate(state, chunks, data):
    from openai.types.chat import ChatCompletion
    if not chunks:
        raise IncompleteSSE('No completion chunks')
    snapshot = state.current_completion_snapshot.model_dump(exclude_unset=True)
    expected = data.get('n', 1)
    choices = snapshot.get('choices', [])
    if type(expected) is not int or expected < 1 or len(choices) != expected or sorted(
            c.get('index') for c in choices) != list(range(expected)):
        raise IncompleteSSE('Missing choices')
    if any(c.get('finish_reason') not in {'stop', 'length', 'content_filter',
                                        'tool_calls', 'function_call'} for c in choices):
        raise IncompleteSSE('Missing finish reason')
    usages = [c['usage'] for c in chunks if c.get('usage') is not None]
    if not usages:
        raise IncompleteSSE('Missing actual provider usage')
    usage = usages[-1]
    if any(type(usage.get(k)) is not int or usage[k] < 0 for k in
           ('prompt_tokens', 'completion_tokens', 'total_tokens')) or usage['total_tokens'] <= 0 or usage['total_tokens'] != usage['prompt_tokens'] + usage['completion_tokens']:
        raise IncompleteSSE('Invalid actual provider usage')
    snapshot['usage'] = usage
    # SDK internal convenience fields are not wire fields. No strict argument
    # parser is invoked: length/refusal/partial argument strings remain intact.
    for c in choices:
        c['message'].pop('parsed', None)
        for tool in c['message'].get('tool_calls') or []:
            tool.pop('index', None)  # stream-only delta index, absent from non-stream tool objects
            tool.get('function', {}).pop('parsed_arguments', None)
    return ChatCompletion.model_validate(snapshot)


async def collect_stream(*, client, data, timeout, evidence_root, expected_proxy_url):
    global _BUSY
    from aiohttp import ClientRequest
    from litellm.llms.custom_httpx.aiohttp_transport import LiteLLMAiohttpTransport
    from openai._streaming import SSEDecoder
    from openai.lib.streaming.chat import ChatCompletionStreamState
    if not eligible(client, data) or not _exact_url(client.base_url, base=True):
        raise IncompleteSSE('Exact AIHUBMIX target required')
    if data.get('reasoning_effort') != 'xhigh' or type(client.max_retries) is not int or client.max_retries != 0:
        raise IncompleteSSE('Native xhigh and zero SDK retries required')
    if {'headers', 'api_key', 'authorization', 'extra_body', 'extra_query'} & set(data):
        raise IncompleteSSE('Unsupported SDK transport overrides')
    extra = data.get('extra_headers') or {}
    if not isinstance(extra, dict) or [str(v).lower() for k, v in extra.items()
                                      if str(k).lower() == 'connection'] != ['close']:
        raise IncompleteSSE('Original Connection close required')
    http = client._client
    transport = http._transport
    if not isinstance(transport, LiteLLMAiohttpTransport):
        raise IncompleteSSE('Native aiohttp transport required')
    tls = transport._ssl_verify
    if not isinstance(tls, ssl.SSLContext) or tls.verify_mode != ssl.CERT_REQUIRED or not tls.check_hostname:
        raise IncompleteSSE('Strict native TLS required')
    expected_proxy_url = _proxy(expected_proxy_url)
    if _BUSY:
        raise IncompleteSSE('Concurrent target collection unsupported')
    trace = Evidence(evidence_root)
    caps = {k: data[k] for k in ('max_tokens', 'max_completion_tokens', 'max_output_tokens') if k in data}
    _json(trace.directory / 'original-generation-body.json', {k: v for k, v in data.items() if k != 'extra_headers'})
    upstream = dict(data)  # extra_headers object/value forwarded unchanged, never serialized to disk
    upstream['stream'] = True
    upstream['stream_options'] = {**(data.get('stream_options') or {}), 'include_usage': True}
    if _generation(upstream) != _generation(data):
        raise IncompleteSSE('Generation arguments changed')
    original_send = ClientRequest.send
    response = stream = None
    primary = None
    status = 'failed'
    token = None
    hook_added = send_added = False
    result = None

    async def observe_request(request):
        if _SCOPE.get() is not trace:
            return
        if request.method != 'POST' or not _exact_url(request.url):
            raise IncompleteSSE('Unexpected or duplicate prepared request')
        raw = request.content
        if len(raw) > MAX_BODY_BYTES:
            raise IncompleteSSE('Oversized request')
        body = json.loads(raw)
        if (_generation(body) != _generation(data) or body.get('stream') is not True
                or body.get('stream_options', {}).get('include_usage') is not True):
            raise IncompleteSSE('Prepared body changed')
        if request.headers.get('Connection', '').lower() != 'close':
            raise IncompleteSSE('Prepared Connection changed')
        t = request.extensions.get('timeout')
        if not isinstance(t, dict) or set(t) != {'connect', 'read', 'write', 'pool'} or any(
                type(x) not in (float, int) or x != 3600 for x in t.values()):
            raise IncompleteSSE('Prepared native timeout changed')
        actual_proxy = await transport._get_proxy_settings(request)
        if not isinstance(actual_proxy, str) or actual_proxy.rstrip('/') != expected_proxy_url:
            raise IncompleteSSE('Actual native proxy mismatch')
        _write(trace.directory / ('actual-sdk-request-%03d.json' % (len(trace.sdk) + 1)), raw)
        trace.sdk.append({'seconds': trace.seconds(), 'body_sha256': sha(raw), 'bytes': len(raw),
                          'request_id': trace.rid, 'pid': os.getpid(), 'endpoint': ENDPOINT,
                          'connection': 'close', 'timeout': t, 'max_retries': client.max_retries})

    async def observe_send(req, conn):
        if _SCOPE.get() is trace and str(req.method).upper() == 'POST':
            if not _exact_url(req.url) or not trace.sdk:
                raise IncompleteSSE('Unexpected or duplicate actual POST')
            payload = getattr(req.body, '_value', None)
            if not isinstance(payload, bytes):
                raise IncompleteSSE('Actual POST body is not fixed bytes')
            record = trace.sdk[-1]
            if sha(payload) != record['body_sha256'] or len(payload) != record['bytes'] or req.headers.get('Connection', '').lower() != 'close':
                raise IncompleteSSE('Actual POST differs from SDK prepared request')
            trace.aiohttp.append({'seconds': trace.seconds(), 'request_id': trace.rid,
                                  'pid': os.getpid(), 'method': 'POST', 'endpoint': ENDPOINT,
                                  'body_sha256': sha(payload), 'bytes': len(payload), 'connection': 'close',
                                  'sdk_prepared_ordinal': len(trace.sdk)})
        return await original_send(req, conn)

    try:
        _BUSY = True
        token = _SCOPE.set(trace)
        http.event_hooks['request'].append(observe_request)
        hook_added = True
        ClientRequest.send = observe_send
        send_added = True
        async with asyncio.timeout(ELAPSED_SECONDS):
            raw_response = await client.chat.completions.with_raw_response.create(**upstream, timeout=timeout)
            response = raw_response.http_response
            trace.observe_response(response)
            trace.headers_seconds = trace.seconds()
            original_bytes = response.aiter_bytes
            async def observed_bytes(*args, **kwargs):
                async for block in original_bytes(*args, **kwargs):
                    trace.receive(block)
                    yield block
                trace.decoder.decode(b'', final=True)
            response.aiter_bytes = observed_bytes
            stream = raw_response.parse()
            state = ChatCompletionStreamState()
            identity = ChunkIdentity(data)
            async for chunk in stream:
                if len(trace.chunks) >= 100000:
                    raise IncompleteSSE('Too many chunks')
                chunk_data = chunk.model_dump(exclude_unset=True)
                trace.chunks.append(chunk_data)
                if identity.check(chunk_data):
                    state.handle_chunk(chunk)
                else:
                    trace.filter_metadata_count += 1
            trace.decoder.decode(b'', final=True)
            events = list(SSEDecoder().iter_bytes(iter([bytes(trace.sse)])))
            if not events or events[-1].data != '[DONE]' or sum(x.data == '[DONE]' for x in events) != 1:
                raise IncompleteSSE('Missing or duplicate final DONE')
            raw_chunks = [json.loads(event.data) for event in events[:-1] if event.data]
            raw_identity = ChunkIdentity(data)
            for raw_chunk in raw_chunks:
                raw_identity.check(raw_chunk)
            raw_usages = [c['usage'] for c in raw_chunks if c.get('usage') is not None]
            if not raw_usages or any(type(raw_usages[-1].get(k)) is not int or raw_usages[-1][k] < 0 for k in ('prompt_tokens', 'completion_tokens', 'total_tokens')) or raw_usages[-1]['total_tokens'] <= 0:
                raise IncompleteSSE('Raw provider usage invalid')
            if raw_usages[-1] != [c['usage'] for c in trace.chunks if c.get('usage') is not None][-1]:
                raise IncompleteSSE('SDK changed provider usage')
            if len(trace.sdk) != 1 or len(trace.aiohttp) != 1:
                raise IncompleteSSE('SDK and actual POST counts must both be one')
            completed = _aggregate(state, trace.chunks, data)
            _json(trace.directory / 'aggregate-response.json', completed.model_dump(exclude_unset=True))
            _json(trace.directory / 'provider-usage.json', completed.usage.model_dump(exclude_unset=True))
            result = (dict(raw_response.headers), completed)  # kept in memory only
            status = 'completed'
    except BaseException as exc:
        primary = exc
        error_response = getattr(exc, 'response', None)
        if error_response is not None:
            trace.observe_response(error_response)
        if error_response is not None and getattr(error_response, 'is_stream_consumed', False):
            try:
                error_bytes = error_response.content
                if len(error_bytes) <= MAX_SSE_BYTES:
                    _write(trace.directory / 'upstream-error-body.bin', error_bytes)
            except BaseException as evidence_error:
                primary.add_note('error_body_evidence_error_class=' + type(evidence_error).__name__)
        status = 'cancelled' if isinstance(exc, asyncio.CancelledError) else 'failed'
    finally:
        try:
            async with asyncio.timeout(CLOSE_SECONDS):
                if stream is not None:
                    await stream.close()
                elif response is not None:
                    await response.aclose()
            trace.closed = response is not None and response.is_closed
            if response is not None and not trace.closed:
                raise IncompleteSSE('HTTP response remained open')
        except BaseException as exc:
            trace.close_error = type(exc).__name__
            status = 'failed'
            if primary is None:
                primary = exc
        finally:
            cleanup_errors = []
            try:
                if hook_added:
                    http.event_hooks['request'].remove(observe_request)
            except BaseException as exc:
                cleanup_errors.append(exc)
            try:
                if send_added:
                    if ClientRequest.send is observe_send:
                        ClientRequest.send = original_send
                    else:
                        raise IncompleteSSE('Observer ownership changed')
            except BaseException as exc:
                cleanup_errors.append(exc)
            try:
                if token is not None:
                    _SCOPE.reset(token)
            except BaseException as exc:
                cleanup_errors.append(exc)
            _BUSY = False
            if cleanup_errors:
                status = 'failed'
                if primary is None:
                    primary = cleanup_errors[0]
                else:
                    primary.add_note('cleanup_error_classes=' + ','.join(type(e).__name__ for e in cleanup_errors))
            try:
                trace.finish(status=status, error_class=type(primary).__name__ if primary else None, caps=caps)
            except BaseException as exc:
                if primary is None:
                    primary = exc
                else:
                    primary.add_note('evidence_write_error_class=' + type(exc).__name__)
    if primary is not None:
        raise primary
    return result


def make_wrapper(original, *, evidence_root: Path, expected_proxy_url: str, enabled=False):
    """Return an uninstalled method wrapper; disabled is exact original passthrough."""
    if type(enabled) is not bool:
        raise TypeError('enabled must be bool')
    if enabled:
        _proxy(expected_proxy_url)
        from litellm.litellm_core_utils.logging_utils import track_llm_api_timing
        @track_llm_api_timing()
        async def target(self, *, openai_aclient, data, timeout, logging_obj):
            return await collect_stream(client=openai_aclient, data=data, timeout=timeout,
                                        evidence_root=evidence_root, expected_proxy_url=expected_proxy_url)
    async def wrapped(self, openai_aclient, data, timeout, logging_obj):
        if not enabled or not eligible(openai_aclient, data):
            return await original(self, openai_aclient=openai_aclient, data=data,
                                  timeout=timeout, logging_obj=logging_obj)
        return await target(self, openai_aclient=openai_aclient, data=data,
                            timeout=timeout, logging_obj=logging_obj)
    return wrapped
