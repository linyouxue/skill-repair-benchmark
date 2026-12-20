"""Uninstalled observer for exactly one Azure-route native diagnostic request.

Records only target POST method, Connection/body hashes and aiohttp lifecycle.
CONNECT/setup and all other methods are passed through without observation.
Combines a read-only SDK32768 cap with one actual POST/lifecycle proof.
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

TARGET_PATH = "/deployer/AZUREOPENAI-default/v1/chat/completions"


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
        self.sent_ids = set()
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
        if getattr(request, "method", None) != "POST":
            return
        if request.url.host != "maas.tatucloud.com":
            return
        raw = request.content
        body = json.loads(raw)
        if body.get("model") != "gpt-5.2":
            return
        if (request.url.scheme != "https" or request.url.port not in (None, 443)
                or request.url.path != TARGET_PATH):
            raise RuntimeError("unexpected_Azure_diagnostic_endpoint")
        if self.requests:
            raise RuntimeError("second_diagnostic_model_build_forbidden")
        caps = {k: body[k] for k in ("max_tokens", "max_completion_tokens", "max_output_tokens") if k in body}
        timeout = request.extensions.get("timeout")
        if not (body.get("reasoning_effort") == "xhigh" and body.get("stream", False) is False
                and "deployer" not in body and len(caps) == 1
                and all(type(v) is int and v == 32768 for v in caps.values())
                and type(max_retries) is int and max_retries == 0
                and isinstance(timeout, dict) and set(timeout) == {"connect", "read", "write", "pool"}
                and all(type(v) in (int, float) and v == 3600 for v in timeout.values())
                and _connection_values(request.headers) == ["close"]):
            raise RuntimeError("unexpected_Azure_diagnostic_budget_or_selector")
        rid = "request-1"
        self.current.set(rid)
        self.requests[rid] = hashlib.sha256(raw).hexdigest()
        self.record("sdk_prepared", method="POST", path=TARGET_PATH, request_id=rid,
            connection=_connection_values(request.headers), body_sha256=self.requests[rid],
            body_bytes=len(raw), sdk_max_retries=max_retries, timeout=timeout,
            model="gpt-5.2", reasoning_effort="xhigh", stream=False,
            output_cap_fields=caps)

    def aiohttp_outbound(self, request, connection):
        rid = self.current.get()
        # CONNECT/setup and unrelated methods are never origin model sends.
        if getattr(request, "method", None) != "POST" or rid not in self.requests:
            return
        # A tracked POST cannot evade the one-send fence through a redirect.
        if rid in self.sent_ids:
            raise RuntimeError("second_actual_Azure_model_send_forbidden")
        if (request.url.scheme != "https" or request.url.host != "maas.tatucloud.com"
                or request.url.port not in (None, 443) or request.url.path != TARGET_PATH):
            raise RuntimeError("unexpected_actual_Azure_endpoint")
        payload = getattr(request.body, "_value", None)
        prepared = next(e for e in self.events if e["kind"] == "sdk_prepared" and e["request_id"] == rid)
        if (not isinstance(payload, bytes) or hashlib.sha256(payload).hexdigest() != self.requests[rid]
                or len(payload) != prepared["body_bytes"]
                or _connection_values(request.headers) != prepared["connection"]):
            raise RuntimeError("actual_Azure_request_changed_before_send")
        self.sent_ids.add(rid)
        protocol = connection.protocol
        entry = self.protocols.get(protocol)
        if entry is None:
            self.connection_count += 1
            entry = {"id": "connection-" + str(self.connection_count), "requests": []}
            self.protocols[protocol] = entry
        if rid not in entry["requests"]:
            entry["requests"].append(rid)
        self.record("aiohttp_outbound", method="POST", path=TARGET_PATH, request_id=rid,
            connection_id=entry["id"], connection=_connection_values(request.headers),
            body_sha256=hashlib.sha256(payload).hexdigest(), body_bytes=len(payload))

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
        try:
            return self._install()
        except BaseException:
            raise SystemExit(86) from None

    def _install(self):
        import openai
        from aiohttp.client_reqrep import ClientRequest
        from aiohttp.connector import BaseConnector
        from aiohttp.client_proto import ResponseHandler

        methods = (openai.AsyncOpenAI._build_request, ClientRequest.send, BaseConnector._release, ResponseHandler.connection_lost)
        assert not any(any(getattr(method, mark, False) for mark in ("_skillopt_one_azure_probe_observer", "_skillopt_two_probe_observer", "_skillopt_long_cap_observer")) for method in methods), "Observer already installed"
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
            method._skillopt_one_azure_probe_observer = True
        openai.AsyncOpenAI._build_request = sdk
        ClientRequest.send = send
        BaseConnector._release = release
        ResponseHandler.connection_lost = lost
        self.patches = ((openai.AsyncOpenAI, "_build_request", original_sdk, sdk),
            (ClientRequest, "send", original_send, send), (BaseConnector, "_release", original_release, release),
            (ResponseHandler, "connection_lost", original_lost, lost))
        self.record("observer_installed", purpose="provider-diagnostic", maximum_requests=1,
            source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        return self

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
    passed = len(installed) == 1 and len(sdk) == len(sent) == 1
    passed = passed and all(e.get("method") == "POST" and e.get("path") == TARGET_PATH for e in sdk + sent)
    passed = passed and all(e.get("maximum_requests") == 1 for e in installed)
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
        passed = passed and prepared.get("model") == "gpt-5.2" and prepared.get("reasoning_effort") == "xhigh"
        passed = passed and prepared.get("stream") is False and len(prepared.get("output_cap_fields", {})) == 1
        passed = passed and all(type(v) is int and v == 32768 for v in prepared.get("output_cap_fields", {}).values())
        passed = passed and prepared["timeout"] == {"connect": 3600, "read": 3600, "write": 3600, "pool": 3600}
        passed = passed and any(e["connection_id"] == cid and e["pool_retained"] is False for e in released)
        passed = passed and any(e["connection_id"] == cid and len(e["request_ids"]) == 1 for e in lost)
    passed = bool(passed and len(set(connection_ids)) == 1)
    synthetic = any(e.get("synthetic") for e in events)
    return {"observability_contract_passed": passed, "actual_client_connection_lifecycle_observed": passed and not synthetic,
        "synthetic": synthetic, "sdk_requests": len(sdk), "aiohttp_sends": len(sent),
        "distinct_connection_ids": len(set(connection_ids)), "scope": "client-side TLS-over-proxy connection lifecycle only",
        "root_cause_or_long_wait_fix_proven": False, "formal_resume_approved": False}
