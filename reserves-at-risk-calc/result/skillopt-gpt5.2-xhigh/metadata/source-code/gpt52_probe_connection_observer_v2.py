"""Uninstalled observer for exactly two native provider-diagnostic requests.

Records only target POST method, Connection/body hashes and aiohttp lifecycle.
CONNECT/setup and all other methods are passed through without observation.
Never use in a formal worker. Install inside the actual LiteLLM proxy child,
not only in its parent. This module never sends requests or closes connections.
"""
from __future__ import annotations

from contextvars import ContextVar
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import time
from weakref import WeakKeyDictionary


def _connection_values(headers):
    values = list(headers.getall("Connection", [])) if hasattr(headers, "getall") else headers.get_list("connection")
    return [value if value.lower() in ("close", "keep-alive") else "<nonstandard>" for value in values]


class ProbeConnectionObserver:
    def __init__(self, directory, *, purpose, synthetic=False):
        assert purpose == "provider-diagnostic", "Not authorized for formal workers"
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.directory.chmod(0o700)
        self.file = os.fdopen(os.open(self.directory / "UPSTREAM_CONNECTION_EVENTS.jsonl", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w")
        self.synthetic = bool(synthetic)
        self.events = []
        self.errors = []
        self.requests = {}
        self.protocols = WeakKeyDictionary()
        self.connection_count = 0
        self.current = ContextVar("skillopt_provider_diagnostic_request", default=None)
        self.patches = None

    def record(self, kind, **fields):
        event = {"kind": kind, "unix_time": time.time(), "monotonic": time.monotonic(), "pid": os.getpid(), "synthetic": self.synthetic, **fields}
        self.events.append(event)
        try:
            self.file.write(json.dumps(event) + "\n")
            self.file.flush()
        except OSError as error:
            self.errors.append(type(error).__name__)

    def sdk_prepared(self, request, max_retries):
        if getattr(request, "method", None) != "POST" or request.url.host != "maas.tatucloud.com" or request.url.path != "/v1/chat/completions":
            return
        body = request.content
        if json.loads(body).get("model") != "gpt-5.2":
            return
        assert len(self.requests) < 2, "Diagnostic upstream request cap exceeded before send"
        rid = "request-" + str(len(self.requests) + 1)
        self.current.set(rid)
        self.requests[rid] = hashlib.sha256(body).hexdigest()
        self.record("sdk_prepared", method="POST", request_id=rid, connection=_connection_values(request.headers),
            body_sha256=self.requests[rid], body_bytes=len(body), sdk_max_retries=max_retries,
            timeout=request.extensions.get("timeout"))

    def aiohttp_outbound(self, request, connection):
        rid = self.current.get()
        if getattr(request, "method", None) != "POST" or rid not in self.requests or request.url.host != "maas.tatucloud.com" or request.url.path != "/v1/chat/completions":
            return
        protocol = connection.protocol
        entry = self.protocols.get(protocol)
        if entry is None:
            self.connection_count += 1
            entry = {"id": "connection-" + str(self.connection_count), "requests": []}
            self.protocols[protocol] = entry
        if rid not in entry["requests"]:
            entry["requests"].append(rid)
        payload = getattr(request.body, "_value", None)
        digest = hashlib.sha256(payload).hexdigest() if isinstance(payload, bytes) else None
        self.record("aiohttp_outbound", method="POST", request_id=rid, connection_id=entry["id"], connection=_connection_values(request.headers),
            body_sha256=digest, body_bytes=len(payload) if isinstance(payload, bytes) else None)

    def released(self, connector, protocol):
        entry = self.protocols.get(protocol)
        if entry is None:
            return
        retained = any(proto is protocol for queue in connector._conns.values() for proto, _ in queue)
        self.record("aiohttp_released", connection_id=entry["id"], request_ids=list(entry["requests"]), pool_retained=retained)

    def connection_lost(self, protocol, error):
        entry = self.protocols.get(protocol)
        if entry:
            self.record("aiohttp_connection_lost", connection_id=entry["id"], request_ids=list(entry["requests"]), error_type=type(error).__name__ if error else None)

    def install(self):
        import openai
        from aiohttp.client_reqrep import ClientRequest
        from aiohttp.connector import BaseConnector
        from aiohttp.client_proto import ResponseHandler

        methods = (openai.AsyncOpenAI._build_request, ClientRequest.send, BaseConnector._release, ResponseHandler.connection_lost)
        assert not any(getattr(method, "_skillopt_two_probe_observer", False) for method in methods), "Observer already installed"
        original_sdk, original_send, original_release, original_lost = methods
        observer = self

        @wraps(original_sdk)
        def sdk(client, *args, **kwargs):
            request = original_sdk(client, *args, **kwargs)
            observer.sdk_prepared(request, client.max_retries)
            return request

        @wraps(original_send)
        async def send(request, connection):
            observer.aiohttp_outbound(request, connection)
            return await original_send(request, connection)

        @wraps(original_release)
        def release(connector, key, protocol, *, should_close=False):
            result = original_release(connector, key, protocol, should_close=should_close)
            observer.released(connector, protocol)
            return result

        @wraps(original_lost)
        def lost(protocol, error):
            try:
                return original_lost(protocol, error)
            finally:
                observer.connection_lost(protocol, error)

        for method in (sdk, send, release, lost):
            method._skillopt_two_probe_observer = True
        openai.AsyncOpenAI._build_request = sdk
        ClientRequest.send = send
        BaseConnector._release = release
        ResponseHandler.connection_lost = lost
        self.patches = ((openai.AsyncOpenAI, "_build_request", original_sdk, sdk),
            (ClientRequest, "send", original_send, send), (BaseConnector, "_release", original_release, release),
            (ResponseHandler, "connection_lost", original_lost, lost))
        self.record("observer_installed", purpose="provider-diagnostic", maximum_requests=2,
            source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())

    def uninstall(self):
        if self.patches is not None:
            assert all(getattr(owner, name) is wrapper for owner, name, original, wrapper in self.patches), "Observer chain changed; do not overwrite other patches"
            for owner, name, original, wrapper in self.patches:
                setattr(owner, name, original)
            self.patches = None
        self.close()

    def close(self):
        self.file.close()  # Does not close or change any network connection.


def evaluate_events(events, *, cutoff_unix_time):
    """Evaluate before parent initiates proxy shutdown; no packet/FIN claim."""
    events = [event for event in events if event["unix_time"] <= cutoff_unix_time]
    sdk = [e for e in events if e["kind"] == "sdk_prepared"]
    sent = [e for e in events if e["kind"] == "aiohttp_outbound"]
    released = [e for e in events if e["kind"] == "aiohttp_released"]
    lost = [e for e in events if e["kind"] == "aiohttp_connection_lost" and e["error_type"] is None]
    installed = [e for e in events if e["kind"] == "observer_installed"]
    passed = len(installed) == 1 and len(sdk) == len(sent) == 2
    passed = passed and all(e.get("method") == "POST" for e in sdk + sent)
    if installed:
        passed = passed and all(e["pid"] == installed[0]["pid"] for e in events)
    connection_ids = []
    for prepared in sdk:
        matching = [e for e in sent if e["request_id"] == prepared["request_id"]]
        if len(matching) != 1:
            passed = False
            continue
        actual = matching[0]
        cid = actual["connection_id"]
        connection_ids.append(cid)
        passed = passed and prepared["connection"] == actual["connection"] == ["close"]
        passed = passed and prepared["body_sha256"] == actual["body_sha256"] and prepared["body_bytes"] == actual["body_bytes"]
        passed = passed and prepared["sdk_max_retries"] == 0
        passed = passed and prepared["timeout"] == {"connect": 3600, "read": 3600, "write": 3600, "pool": 3600}
        passed = passed and any(e["connection_id"] == cid and e["pool_retained"] is False for e in released)
        passed = passed and any(e["connection_id"] == cid and len(e["request_ids"]) == 1 for e in lost)
    passed = bool(passed and len(set(connection_ids)) == 2)
    synthetic = any(e.get("synthetic") for e in events)
    return {"observability_contract_passed": passed, "actual_client_connection_lifecycle_observed": passed and not synthetic,
        "synthetic": synthetic, "sdk_requests": len(sdk), "aiohttp_sends": len(sent),
        "distinct_connection_ids": len(set(connection_ids)), "scope": "client-side TLS-over-proxy connection lifecycle only",
        "root_cause_or_long_wait_fix_proven": False, "formal_resume_approved": False}
