"""Opt-in, dedicated GPT5.2 child-only connection establishment recovery.

Never retries an HTTP request: only the pinned native TCPConnector connection
factory, before it returns to ClientRequest.send. No patches at import time.
Three connection-factory calls share one original3600s envelope; cancellation,
timeouts, certificate/HTTP errors and anything after model send propagate.
"""
from __future__ import annotations

import asyncio
from contextvars import ContextVar
import errno
from functools import wraps
import hashlib
import json
import math
import os
from pathlib import Path
import ssl
import time
from urllib.parse import urlsplit

MAX_ATTEMPTS = 3
HARD_MAX_CONNECT_SECONDS = 3600.0
PINS = {
    'aiohttp/connector.py': 'd226165168e173ccc363059df89e26b5f863a23cc645171b9d06e7bb063e9e35',
    'aiohttp/client.py': 'a5467752c13ae51bf5731a8e3997d5f8b44ab1c0c54b11a906e878ff3cc31701',
    'aiohttp/client_reqrep.py': '456c97cee222d0d11335eb8d00331b58f19dfa6c5ca552ec550334379f36a54f',
    'aiohttp/client_exceptions.py': '5ef279ee9a58b3622e6dc63779f054912a4f125c100eab7749653fcacb2f8f22',
    'aiohttp/helpers.py': 'b7be09d3a4541df3745ac42e0a4ea33dc160f31327d13fe06c679c162cb80d7e',
    'uvloop/loop.pyx': '111d8a3ed7c50174c6072239d05bdd5907b12ae04e90741cdba2ff248127d3aa',
    'uvloop/loop.cpython-312-darwin.so': '4cda94fa238105d94ceeb52812a4dc1026c7dc6f34fc74ff79cda5fefcb7e7b0',
}


class PrebodyInvariantError(RuntimeError):
    pass


def require(value, message):
    if not value:
        raise PrebodyInvariantError(message)


def _target(req):
    target = (getattr(req, 'method', None) == 'POST' and req.url.scheme == 'https'
            and req.url.host == 'maas.tatucloud.com' and req.url.port == 443
            and req.url.path == '/deployer/AZUREOPENAI-default/v1/chat/completions')
    if target:
        try:
            body = json.loads(_payload(req))
        except (TypeError, ValueError):
            raise PrebodyInvariantError('buffered_native_json_required') from None
        require(isinstance(body, dict) and body.get('model') == 'gpt-5.2'
                and 'deployer' not in body, 'plain_gpt52_without_body_selector_required')
    return target


def _payload(req):
    value = getattr(getattr(req, 'body', None), '_value', None)
    return value if isinstance(value, bytes) else None


def _gpt_payload(req):
    value = _payload(req)
    if value is None:
        return False
    try:
        return json.loads(value).get('model') == 'gpt-5.2'
    except (ValueError, AttributeError):
        return False


def _signature(req):
    # In-memory equality only. Never put these values/hashes in the journal.
    return (req.method, str(req.url), str(req.proxy), req.proxy_auth,
            tuple(req.headers.items()), _payload(req), req.ssl, req.server_hostname)


def recoverable_prebody(error):
    from aiohttp import client_exceptions as ex
    pending, chain, seen = [error], [], set()
    while pending:
        value = pending.pop()
        if not isinstance(value, BaseException) or id(value) in seen:
            continue
        seen.add(id(value)); chain.append(value)
        require(len(chain) <= 12, 'exception_chain_unreviewed')
        pending.extend([value.__cause__, value.__context__, getattr(value, 'os_error', None),
                        getattr(value, 'certificate_error', None)])
    forbidden = (asyncio.CancelledError, TimeoutError, ssl.SSLCertVerificationError,
                 ex.ClientConnectorCertificateError, ex.ServerFingerprintMismatch,
                 ex.ClientResponseError, ex.ServerTimeoutError)
    if any(isinstance(value, forbidden) for value in chain):
        return False
    if any(isinstance(value, ssl.SSLError) and not isinstance(value, (ssl.SSLEOFError, ex.ClientConnectorSSLError)) for value in chain):
        return False
    return any(isinstance(value, (ssl.SSLEOFError, ConnectionResetError, ex.ServerDisconnectedError))
               or (isinstance(value, OSError) and value.errno == errno.ECONNRESET)
               for value in chain)


class PrebodyConnectRecovery:
    def __init__(self, *, config, proxy_url, journal, approved=False):
        require(approved is True, 'explicit_dedicated_child_approval_required')
        entries = config.get('model_list', [])
        require(len(entries) == 6 and len({e['model_name'] for e in entries}) == 6, 'six_deployments_required')
        require(sum(e['model_name'].endswith('-responses-bridge') for e in entries) == 2, 'two_bridges_required')
        require(config.get('router_settings', {}).get('num_retries') == 0, 'native_retry_config_changed')
        for entry in entries:
            params = entry['litellm_params']
            require(params.get('model') in ('openai/gpt-5.2', 'openai/chat_completions/gpt-5.2')
                    and params.get('timeout') == 3600, 'not_dedicated_gpt52_timeout3600')
            url = urlsplit(params.get('api_base', ''))
            require(url.scheme == 'https' and url.hostname == 'maas.tatucloud.com'
                    and url.port in (None, 443)
                    and url.path in ('/deployer/AZUREOPENAI-default/v1', '/deployer/AZUREOPENAI-default/v1/') and not url.username and not url.password
                    and not url.query and not url.fragment, 'unreviewed_provider_endpoint')
        proxy = urlsplit(proxy_url)
        require(proxy.scheme == 'http' and proxy.hostname == '127.0.0.1' and proxy.port
                and proxy.path in ('', '/') and not proxy.username and not proxy.password
                and not proxy.query and not proxy.fragment, 'reviewed_loopback_proxy_required')
        self.proxy_url = proxy_url
        self.path = Path(journal)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        require(not self.path.parent.is_symlink() and self.path.parent.stat().st_uid == os.getuid()
                and not self.path.parent.stat().st_mode & 0o077, 'private_journal_directory_required')
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        self.file = os.fdopen(fd, 'w')
        self.current = ContextVar('gpt52_prebody_connect_scope', default=None)
        self.count = 0; self.patches = None

    def record(self, event, *, request=0, attempt=0, budget=0, began=None, error=None):
        loop = asyncio.get_running_loop()
        value = {'event': event, 'pid': os.getpid(), 'monotonic': loop.time(), 'unix_time': time.time(),
                 'request_ordinal': request, 'attempt': attempt, 'original_connect_budget_seconds': budget,
                 'elapsed_seconds': loop.time() - began if began is not None else 0,
                 'error_class': type(error).__name__ if error is not None else None}
        try:
            self.file.write(json.dumps(value) + '\n'); self.file.flush()
        except OSError:
            raise PrebodyInvariantError('connection_evidence_write_failed') from None

    def install(self):
        import aiohttp
        from aiohttp.connector import TCPConnector
        from aiohttp.client_reqrep import ClientRequest
        root = Path(aiohttp.__file__).parent.parent
        for name, expected in PINS.items():
            require(hashlib.sha256((root / name).read_bytes()).hexdigest() == expected, 'native_source_version_changed')
        original_connect, original_send = TCPConnector._create_connection, ClientRequest.send
        require(not any(getattr(f, '_skillopt_prebody_recovery', False) for f in (original_connect, original_send)), 'already_installed')
        owner = self

        @wraps(original_send)
        async def send(req, connection):
            state = owner.current.get()
            if state is not None and getattr(req, 'method', None) == 'CONNECT':
                body = getattr(req, 'body', None)
                require(body is None or body == b'' or getattr(body, '_value', None) == b'', 'nonempty_or_unknown_connect_body')
            if state is not None and _target(req):
                state['premature_post_blocked'] = True
                raise PrebodyInvariantError('model_post_send_inside_connection_factory')
            if _target(req) and str(req.proxy) == owner.proxy_url and _gpt_payload(req):
                req._skillopt_model_send_started = True
                owner.record('model_send_entered', request=getattr(req, '_skillopt_prebody_ordinal', 0), budget=3600)
            return await original_send(req, connection)

        @wraps(original_connect)
        async def connect(connector, req, traces, timeout):
            if not (_target(req) and str(req.proxy) == owner.proxy_url and _gpt_payload(req)
                    and not getattr(req, '_skillopt_model_send_started', False)):
                return await original_connect(connector, req, traces, timeout)
            budget = timeout.connect
            require(type(budget) in (int, float) and math.isfinite(budget) and budget == 3600
                    and timeout.sock_connect == 3600, 'original_shared_connect_budget_required')
            context = connector._get_ssl_context(req)
            require(isinstance(context, ssl.SSLContext) and context.verify_mode == ssl.CERT_REQUIRED
                    and context.check_hostname and req.server_hostname in (None, 'maas.tatucloud.com'), 'verified_target_tls_required')
            owner.count += 1; ordinal = owner.count
            req._skillopt_prebody_ordinal = ordinal
            began = asyncio.get_running_loop().time()
            deadline = began + min(float(budget), HARD_MAX_CONNECT_SECONDS)
            signature = _signature(req)
            state = {'premature_post_blocked': False}
            # One envelope, not three per-attempt timeout contexts. The native
            # BaseConnector.connect outer pool/connect timer remains unchanged.
            async with asyncio.timeout_at(deadline):
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    require(_signature(req) == signature, 'request_or_route_mutated')
                    owner.record('connect_begin', request=ordinal, attempt=attempt, budget=budget, began=began)
                    token = owner.current.set(state)
                    try:
                        protocol = await original_connect(connector, req, traces, timeout)
                    except BaseException as error:
                        owner.record('connect_failed', request=ordinal, attempt=attempt, budget=budget, began=began, error=error)
                        if (not isinstance(error, Exception) or state['premature_post_blocked']
                                or getattr(req, '_skillopt_model_send_started', False)
                                or not recoverable_prebody(error) or attempt == MAX_ATTEMPTS):
                            raise
                    else:
                        try:
                            owner.record('connect_returned', request=ordinal, attempt=attempt, budget=budget, began=began)
                        except BaseException:
                            protocol.close()
                            raise
                        return protocol
                    finally:
                        owner.current.reset(token)

        connect._skillopt_prebody_recovery = send._skillopt_prebody_recovery = True
        TCPConnector._create_connection, ClientRequest.send = connect, send
        self.patches = ((TCPConnector, '_create_connection', original_connect, connect),
                        (ClientRequest, 'send', original_send, send))
        return self

    def uninstall(self):
        if self.patches is not None:
            require(all(getattr(cls, name) is wrapped for cls, name, original, wrapped in self.patches), 'wrapper_owner_changed')
            for cls, name, original, wrapped in self.patches:
                setattr(cls, name, original)
            self.patches = None
        self.file.close()
