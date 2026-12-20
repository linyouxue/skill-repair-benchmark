"""Zero-network native six-alias connection-policy proof; synthetic env only.

Run with env -i SKILLOPT_SYNTHETIC_ENV_ONLY=1 as documented in PLAN.json.
Only final HTTPX.send is synthetic. Router/Responses/OpenAI serialization is real.
"""
from __future__ import annotations

import os
assert os.environ.get("SKILLOPT_SYNTHETIC_ENV_ONLY") == "1", "Use the isolated env-i command in the candidate plan"
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
FAKE_KEY = "SYNTHETIC_CONNECTION_POLICY_KEY_NOT_REAL"
FAKE_MASTER = "SYNTHETIC_CONNECTION_POLICY_MASTER_NOT_REAL"
HEADER_REFERENCE = "SYNTHETIC_SECRET_REFERENCE_NOT_TO_BE_EXPORTED"
for name in ("AI360_API_KEY", "OPENAI_API_KEY"):
    os.environ[name] = FAKE_KEY
for name in ("AI360_BASE_URL", "OPENAI_BASE_URL"):
    os.environ[name] = "https://synthetic.invalid/v1"

import asyncio
from copy import deepcopy
from dataclasses import replace
from functools import wraps
import hashlib
import importlib.util
import json
import logging
from pathlib import Path
import socket
import ssl
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skill-repair-benchmark/src"))
OUT = Path(__file__).with_name("connection-policy-candidate")
CONNECT_ATTEMPTS = []
OTHER_HTTP = []
SECRET_FILE_ATTEMPTS = []
CAPTURES = []
SDK_OBSERVATIONS = {}
ACTIVE = {}


def credential_file_guard(event, args):
    if event != "open" or not isinstance(args[0], (str, bytes, os.PathLike)):
        return
    path = Path(os.fsdecode(args[0]))
    if path.name in {".env", "keys.env", ".netrc", "credentials", "token"} or str(path).startswith(str(ROOT / ".local")):
        SECRET_FILE_ATTEMPTS.append({"path_recorded": False})
        raise AssertionError("Real credential/private-config file access denied")


sys.addaudithook(credential_file_guard)


def deny_connect(*args, **kwargs):
    CONNECT_ATTEMPTS.append({"address_recorded": False})
    raise AssertionError("All socket connects denied")


socket.socket.connect = deny_connect
socket.socket.connect_ex = deny_connect
socket.getaddrinfo = deny_connect

import httpx
import openai


def deny_sync_send(*args, **kwargs):
    OTHER_HTTP.append({"kind": "sync", "request_recorded": False})
    raise AssertionError("No synchronous HTTP dispatch")


_actual_sdk_build = openai.AsyncOpenAI._build_request


@wraps(_actual_sdk_build)
def observe_sdk_request(self, *args, **kwargs):
    request = _actual_sdk_build(self, *args, **kwargs)
    SDK_OBSERVATIONS[id(request)] = {"max_retries": self.max_retries}
    return request


openai.AsyncOpenAI._build_request = observe_sdk_request


async def synthetic_send(self, request, *args, **kwargs):
    if request.url.host != "synthetic.invalid" or request.url.path != "/v1/chat/completions" or request.method != "POST":
        OTHER_HTTP.append({"kind": "async", "request_recorded": False})
        raise AssertionError("Only the synthetic chat endpoint can be intercepted")
    ACTIVE["boundary_stage"] = "sdk_observer"
    sdk = SDK_OBSERVATIONS[id(request)]
    assert sdk["max_retries"] == 0
    ACTIVE["boundary_stage"] = "timeout"
    assert request.extensions["timeout"] == {"read": 3600, "write": 3600, "connect": 3600, "pool": 3600}
    ACTIVE["boundary_stage"] = "tls_context"
    transport = self._transport
    pool = getattr(transport, "_pool", None)
    context = getattr(pool, "_ssl_context", None)
    if type(transport).__name__ == "LiteLLMAiohttpTransport":
        context = transport._ssl_verify
    assert isinstance(context, ssl.SSLContext), "Expected native verified TLS context"
    ACTIVE["tls_observation"] = {"transport": type(transport).__name__, "pool": type(pool).__name__,
        "context_present": context is not None, "verify_mode": int(context.verify_mode) if context is not None else None,
        "check_hostname": context.check_hostname if context is not None else None}
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    ACTIVE["boundary_stage"] = "inference_fields"
    body = json.loads(request.content)
    assert body["model"] == "gpt-5.2" and body["reasoning_effort"] == "xhigh" and body["max_completion_tokens"] == 128
    assert body.get("stream", False) is False
    # Full bytes/headers stay in memory only; never serialize secret references.
    CAPTURES.append({**ACTIVE, "body": bytes(request.content), "headers": list(request.headers.raw),
        "sdk_max_retries": sdk["max_retries"], "timeout": deepcopy(request.extensions["timeout"]),
        "tls_certificate_required": True, "tls_hostname_checked": True})
    return httpx.Response(200, request=request, headers={"content-type": "application/json"},
        json={"id": "chatcmpl-synthetic-policy", "object": "chat.completion", "created": 0, "model": "gpt-5.2",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})


httpx.Client.send = deny_sync_send
httpx.AsyncClient.send = synthetic_send

import litellm
from litellm import Router
from benchflow.providers import litellm_config, litellm_runtime
from scripts.gpt52_gateway_timeout import apply_gpt52_gateway_timeout

logging.disable(logging.CRITICAL)
litellm.suppress_debug_info = True
PROMPT = "Synthetic connection-header transport check. No external data or model service."


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def normalized_without_connection(config):
    copy = deepcopy(config)
    for item in copy["model_list"]:
        params = item["litellm_params"]
        if isinstance(params.get("extra_headers"), dict):
            headers = {k: v for k, v in params["extra_headers"].items() if k.casefold() != "connection"}
            if headers:
                params["extra_headers"] = headers
            else:
                params.pop("extra_headers", None)
    return copy


def wrapper_chain(function):
    chain = []
    while function is not None:
        assert id(function) not in chain
        chain.append(id(function))
        function = getattr(function, "__wrapped__", None)
    return chain


async def exercise(config, variant, state):
    global ACTIVE
    router = Router(model_list=deepcopy(config["model_list"]), **config["router_settings"])
    rows = []
    for item in config["model_list"]:
        alias = item["model_name"]
        bridge = alias.endswith("-responses-bridge")
        ACTIVE = {"variant": variant, "state": state, "alias": alias, "channel": "responses_bridge" if bridge else "chat"}
        count = len(CAPTURES)
        if bridge:
            response = await router.aresponses(model=alias, input=[{"role": "user", "content": PROMPT}],
                reasoning={"effort": "xhigh"}, max_output_tokens=128, stream=False)
            assert response.status == "completed" and response.output
        else:
            response = await router.acompletion(model=alias, messages=[{"role": "user", "content": PROMPT}],
                reasoning_effort="xhigh", max_completion_tokens=128, stream=False)
            assert response.choices[0].message.content == "OK"
        assert len(CAPTURES) == count + 1
        rows.append(CAPTURES[-1])
    return rows


async def main():
    OUT.mkdir(parents=True, exist_ok=True, mode=0o700)
    OUT.chmod(0o700)
    protected = [ROOT / p for p in ("scripts/gpt52_gateway_timeout.py", "scripts/run_generalization_xhigh.py",
        "scripts/generalization_resources.py", "scripts/tatu_network.py", "scripts/gateway_log_retention_candidate.py",
        "experiments/gpt52-generalization-xhigh-20261219/plan.json",
        "skill-repair-benchmark/src/benchflow/providers/litellm_config.py", "skill-repair-benchmark/src/benchflow/providers/litellm_runtime.py")]
    before_hashes = {str(p.relative_to(ROOT)): sha(p) for p in protected}
    original = litellm_config.litellm_proxy_config
    from scripts import gpt52_gateway_connection_policy as policy
    assert litellm_config.litellm_proxy_config is original and litellm_runtime.litellm_proxy_config is original
    try:
        policy.install_gpt52_gateway_connection_policy()
    except AssertionError:
        wrong_order_rejected = True
    else:
        raise AssertionError("Policy must require reviewed timeout helper")
    assert litellm_config.litellm_proxy_config is original
    litellm.callbacks = [];litellm.success_callback = [];litellm.failure_callback = [];litellm.input_callback = []
    litellm.drop_params = True
    route = litellm_config.resolve_litellm_route("ai360/gpt-5.2", {
        "AI360_API_KEY": FAKE_KEY, "AI360_BASE_URL": "https://synthetic.invalid/v1", "AI360_MODEL": "gpt-5.2"})
    custom = replace(route, litellm_params={**route.litellm_params, "extra_headers": {
        "cOnNeCtIoN": "keep-alive", "CONNECTION": "upgrade", "X-Preserved-Transport": "synthetic-fixed", "X-Reference-Transport": HEADER_REFERENCE}})
    custom_before = deepcopy(custom.litellm_params)
    bypass = replace(route, requested_model="ai360/gpt-4.1", model_alias="synthetic-nontarget")
    apply_gpt52_gateway_timeout()
    timeout_builder = litellm_config.litellm_proxy_config
    baseline_chain = wrapper_chain(timeout_builder)
    configurations = {name: timeout_builder(r, master_key=FAKE_MASTER) for name, r in (("plain", route), ("existing_headers", custom))}
    bypass_before = timeout_builder(bypass, master_key=FAKE_MASTER)
    before_results = {name: await exercise(cfg, name, "timeout_only") for name, cfg in configurations.items()}
    policy.install_gpt52_gateway_connection_policy(evidence_path=OUT / "POLICY_SAFE_EVIDENCE.json")
    composed = litellm_config.litellm_proxy_config
    assert composed is litellm_runtime.litellm_proxy_config
    assert len(wrapper_chain(composed)) == len(baseline_chain) + 1
    fixed = {name: composed(r, master_key=FAKE_MASTER) for name, r in (("plain", route), ("existing_headers", custom))}
    assert custom.litellm_params == custom_before
    assert composed(bypass, master_key=FAKE_MASTER) == bypass_before
    assert all(normalized_without_connection(configurations[name]) == normalized_without_connection(cfg) for name, cfg in fixed.items())
    after_results = {name: await exercise(cfg, name, "connection_close") for name, cfg in fixed.items()}
    original_chain = wrapper_chain(composed)
    for _ in range(3):
        apply_gpt52_gateway_timeout()
        policy.install_gpt52_gateway_connection_policy()
        assert litellm_config.litellm_proxy_config is composed is litellm_runtime.litellm_proxy_config
        assert wrapper_chain(composed) == original_chain
    assert composed(custom, master_key=FAKE_MASTER) == fixed["existing_headers"]
    rows = []
    for variant in configurations:
        for old, new in zip(before_results[variant], after_results[variant]):
            assert old["alias"] == new["alias"] and old["channel"] == new["channel"]
            assert old["body"] == new["body"]
            previous = [(k, v) for k, v in old["headers"] if k.lower() != b"connection"]
            current = [(k, v) for k, v in new["headers"] if k.lower() != b"connection"]
            assert previous == current
            connection = [v for k, v in new["headers"] if k.lower() == b"connection"]
            assert connection == [b"close"]
            rows.append({"variant": variant, "alias": new["alias"], "channel": new["channel"],
                "raw_wire_json_sha256": hashlib.sha256(new["body"]).hexdigest(), "raw_wire_json_bytes": len(new["body"]),
                "wire_json_bytes_identical": True, "nonconnection_headers_byte_identical": True,
                "other_headers_sha256": hashlib.sha256(repr(current).encode()).hexdigest(),
                "connection_header_count_after": 1, "connection_after": "close",
                "sdk_max_retries_before_after": [old["sdk_max_retries"], new["sdk_max_retries"]],
                "timeout_before_after": [old["timeout"], new["timeout"]], "normal_tls_verified": True})
    assert not CONNECT_ATTEMPTS and not OTHER_HTTP and not SECRET_FILE_ATTEMPTS
    assert before_hashes == {str(p.relative_to(ROOT)): sha(p) for p in protected}
    result = {"passed": True, "synthetic_only": True, "real_model_requests": 0, "real_network_requests": 0,
        "socket_attempts": 0, "other_http_attempts": 0, "credential_file_attempts": 0, "synthetic_httpx_interceptions": len(CAPTURES),
        "isolated_synthetic_environment": True, "default_import_no_builder_side_effect": True,
        "wrong_install_order_rejected": wrong_order_rejected, "builder_runtime_identity_same": True,
        "timeout_reapply_and_policy_install_idempotent": True, "only_one_policy_wrapper": True,
        "nontarget_route_bypassed_unchanged": True, "caller_extra_headers_unchanged": True,
        "only_connection_header_changed_in_config_and_wire": True, "credentials_or_config_or_secret_references_serialized": False,
        "cases": rows, "protected_source_sha256": before_hashes,
        "candidate_helper_sha256": sha(ROOT / "scripts/gpt52_gateway_connection_policy.py"), "test_script_sha256": sha(__file__),
        "mitigation_effect_proven": False, "formal_run_or_a04_approved": False,
        "limits": ["The real native Router/Responses bridge/OpenAI SDK is exercised; final HTTPX send is synthetic.",
                   "This proves a constructed Connection header, not actual server FIN, pool behavior or improved endurance.",
                   "Two separately approved real native probes must later verify actual connection closure; none is approved here."]}
    raw = json.dumps(result, indent=2) + "\n"
    assert all(value not in raw for value in (FAKE_KEY, FAKE_MASTER, HEADER_REFERENCE, "os.environ/"))
    evidence = (OUT / "POLICY_SAFE_EVIDENCE.json").read_text()
    assert all(value not in evidence for value in (FAKE_KEY, FAKE_MASTER, HEADER_REFERENCE, "os.environ/"))
    return result


if __name__ == "__main__":
    try:
        report = asyncio.run(main())
    except BaseException as error:
        report = {"passed": False, "error_type": type(error).__name__, "active_case": ACTIVE,
            "synthetic_httpx_interceptions": len(CAPTURES), "socket_attempts": len(CONNECT_ATTEMPTS),
            "other_http_attempts": len(OTHER_HTTP), "credential_file_attempts": len(SECRET_FILE_ATTEMPTS),
            "real_model_requests": 0, "real_network_requests": 0, "formal_run_or_a04_approved": False}
        OUT.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = OUT / "OFFLINE_INTEGRATION.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    path.chmod(0o600)
    print(json.dumps({k: report.get(k) for k in ("passed", "synthetic_httpx_interceptions", "real_model_requests", "real_network_requests", "error_type")}))
    if not report["passed"]:
        raise SystemExit(1)
