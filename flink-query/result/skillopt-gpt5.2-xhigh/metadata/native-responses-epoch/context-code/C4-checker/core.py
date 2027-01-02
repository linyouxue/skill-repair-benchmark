"""Pure in-memory native Responses companion candidate. No runtime issuer.

Preserves supplied logged JSON, not a reconstructed transcript. Runtime source,
health, privacy and full-context certificates are deliberately unavailable until
the new execution/serializer/transport profile is independently frozen.
Import and default CLI do not read files, environment, credentials or network.
"""
from copy import deepcopy
import hashlib
import json
import math
import re
import sys


class Rejected(ValueError):
    pass


class RuntimeAnchorsPending(Rejected):
    pass


def require(ok, reason):
    if not ok:
        raise Rejected(reason)


def _json_value(value):
    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is float:
        require(math.isfinite(value), "nonfinite JSON")
        return
    if type(value) is list:
        for item in value:
            _json_value(item)
        return
    require(type(value) is dict, "non-JSON value")
    require(all(type(key) is str for key in value), "non-string JSON key")
    for item in value.values():
        _json_value(item)


def encoded(value):
    _json_value(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def object_json(blob):
    """Strict pure parser; it never opens a path."""
    require(type(blob) in (str, bytes), "JSON source must be text or bytes")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "duplicate JSON object key")
            result[key] = value
        return result

    def nonfinite(_):
        raise Rejected("nonfinite JSON")

    value = json.loads(blob, object_pairs_hook=unique, parse_constant=nonfinite)
    _json_value(value)
    return value


def _text(value, reason):
    require(type(value) is str and bool(value), reason)


def _hash(value, reason):
    require(type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None,
            reason)


def _hash_map(value, reason):
    require(type(value) is dict and bool(value), reason)
    for key, item in value.items():
        _text(key, reason)
        _hash(item, reason)


def _usage(provider):
    usage = provider.get("usage")
    require(type(usage) is dict, "actual provider terminal usage missing")
    keys = ("input_tokens", "output_tokens", "total_tokens")
    require(all(type(usage.get(key)) is int and usage[key] >= 0 for key in keys),
            "provider usage requires actual nonboolean split and total")
    require(usage["total_tokens"] > 0 and
            usage["total_tokens"] == usage["input_tokens"] + usage["output_tokens"],
            "provider usage sum mismatch")
    return usage


def _response_shape(response, label):
    require(type(response) is dict and response.get("object") == "response",
            label + " is not a native Responses object")
    _text(response.get("id"), label + " ID missing")
    _text(response.get("model"), label + " model missing")
    require(type(response.get("output")) is list, label + " output missing")
    require(response.get("error") is None, label + " error")
    require(response.get("status") in ("completed", "incomplete"),
            label + " has no supported terminal status")
    if response["status"] == "incomplete":
        details = response.get("incomplete_details")
        require(type(details) is dict and details.get("reason") == "max_output_tokens",
                label + " unsupported incomplete reason")
    else:
        require(response.get("incomplete_details") is None,
                label + " completed/incomplete details conflict")


def project_exchange(exchange, provider_terminal, links, *, native_trial_metadata=None):
    """Validate content links and deepcopy every supplied body field.

    Source artifact hashes are declared provenance, not verified filesystem or
    runtime certificates. The future loader must validate them against the
    independently audited per-run ledger. No fallback guesses provider usage.
    """
    require(type(exchange) is dict and type(links) is dict, "exchange/link object")
    _json_value(exchange)
    _json_value(links)
    _json_value(native_trial_metadata)
    request, response = exchange.get("request"), exchange.get("response")
    require(type(request) is dict and type(response) is dict, "request/response missing")
    require(type(request.get("body")) is dict, "complete early frontend body missing")
    require(response.get("status_code") == 200, "non200 native response")
    require(exchange.get("error") is None and response.get("error") is None,
            "exchange response error")
    body, mapped = request["body"], response.get("body")
    require("input" in body, "authoritative Responses input missing")
    require(type(provider_terminal) is dict, "actual provider terminal body required")
    _json_value(provider_terminal)
    _response_shape(provider_terminal, "provider terminal")
    _response_shape(mapped, "native frontend response")
    require(mapped["status"] == provider_terminal["status"] and
            mapped.get("incomplete_details") == provider_terminal.get("incomplete_details"),
            "native/provider terminal disagreement")
    usage = _usage(provider_terminal)
    native_usage = mapped.get("usage")
    require(native_usage is None or type(native_usage) is dict, "native usage shape")
    if type(native_usage) is dict:
        for key in ("input_tokens", "output_tokens", "total_tokens"):
            if key in native_usage:
                require(type(native_usage[key]) is int and native_usage[key] >= 0 and
                        native_usage[key] == usage[key], "native/provider usage conflict")
    metadata = exchange.get("metadata")
    require(type(metadata) is dict and metadata.get("call_type") in ("aresponses", "responses"),
            "typed native Responses metadata missing")
    require(type(metadata.get("provider_native_response")) is dict and
            encoded(metadata["provider_native_response"]) == encoded(provider_terminal),
            "linked original provider body absent or inconsistent")
    if "provider_usage_native" in metadata:
        require(encoded(metadata["provider_usage_native"]) == encoded(usage),
                "linked provider usage conflict")
    require(type(links.get("exchange_index")) is int and links["exchange_index"] >= 0,
            "exchange index missing")
    for key in ("capture_id", "transport_id", "provider_response_id", "frontend_response_id"):
        _text(links.get(key), "link identity missing: " + key)
    require(metadata.get("provider_capture_id") == links["transport_id"],
            "provider transport identity mismatch")
    if "native_frontend_capture_id" in metadata:
        require(metadata["native_frontend_capture_id"] == links["capture_id"],
                "early capture identity mismatch")
    require(links["provider_response_id"] == provider_terminal["id"] and
            links["frontend_response_id"] == mapped["id"], "raw/mapped response identity mismatch")
    for key, value in (("request_body_sha256", body), ("native_response_sha256", mapped),
                       ("provider_terminal_sha256", provider_terminal),
                       ("exchange_canonical_sha256", exchange)):
        _hash(links.get(key), "content hash missing: " + key)
        require(links[key] == digest(value), "content hash disagreement: " + key)
    _hash_map(links.get("source_sha256"), "declared source hashes missing")
    _hash_map(links.get("artifact_sha256"), "declared artifact hashes missing")
    duration = exchange.get("duration_ms")
    require(type(duration) in (int, float) and math.isfinite(duration) and duration >= 0,
            "native duration missing")
    _text(request.get("timestamp"), "request timestamp missing")
    _text(response.get("timestamp"), "response timestamp missing")
    return {
        "schema": "native-responses-full-logged-exchange-candidate-v7",
        "request_body": deepcopy(body),
        "native_response_body": deepcopy(mapped),
        "native_request_metadata": {key: deepcopy(value) for key, value in request.items()
                                    if key not in ("body", "headers")},
        "native_response_metadata": {key: deepcopy(value) for key, value in response.items()
                                     if key not in ("body", "headers")},
        "provider_terminal_response": deepcopy(provider_terminal),
        "provider_usage_native": deepcopy(usage),
        "native_exchange_metadata": deepcopy(metadata),
        "native_trial_metadata": deepcopy(native_trial_metadata),
        "timing": {"request_timestamp": request["timestamp"],
                   "response_timestamp": response["timestamp"], "duration_ms": duration},
        "source": deepcopy(links),
        "info": {"all_supplied_logged_body_fields_preserved": True,
                 "context_fidelity_plane": "supplied official native Responses JSON, not wire bytes",
                 "runtime_epoch_or_context_completeness_certified": False,
                 "artifact_hashes_verified_against_files": False,
                 "transport_headers_are_not_context_and_are_not_copied": True,
                 "actual_scientific_grade_or_171_install_proven": False,
                 "training_ready": False, "episode_flatten_ready": False,
                 "model_or_training_calls": 0},
    }


def derive_native_views(exchanges, provider_terminals, linkages, *, native_trial_metadata=None):
    """Pure collection projection; no prefix comparison, repair or episode."""
    require(type(exchanges) is list and type(provider_terminals) is list and
            type(linkages) is list and len(exchanges) == len(provider_terminals) == len(linkages)
            and bool(exchanges), "exchange/provider/link coverage mismatch")
    views = []
    identities = {key: set() for key in ("capture_id", "transport_id", "provider_response_id",
                                        "frontend_response_id")}
    for index, (exchange, provider, links) in enumerate(zip(exchanges, provider_terminals, linkages)):
        require(type(links) is dict and links.get("exchange_index") == index,
                "exchange ordering mismatch")
        view = project_exchange(exchange, provider, links,
                                native_trial_metadata=native_trial_metadata)
        for key, seen in identities.items():
            require(links[key] not in seen, "duplicate exchange identity: " + key)
            seen.add(links[key])
        views.append(view)
    return {"schema": "native-responses-logged-context-candidate-v7", "views": views,
            "source_exchange_count": len(views), "episode": None,
            "episode_flatten_ready": False, "training_ready": False,
            "runtime_anchors_pending": True, "actual_experiments_certified": 0,
            "native_trial_metadata": deepcopy(native_trial_metadata),
            "source_run_or_grade_selected_by_score": False}


def link_chat_projection(native_view, projection_reference):
    """Reference a separate lossy Chat/Prime artifact, never manufacture it."""
    require(type(native_view) is dict and
            native_view.get("schema") == "native-responses-full-logged-exchange-candidate-v7",
            "native view required")
    require(type(projection_reference) is dict, "projection reference missing")
    _json_value(projection_reference)
    _hash(projection_reference.get("artifact_sha256"), "Chat projection artifact hash missing")
    source = native_view.get("source")
    require(type(source) is dict and type(source.get("exchange_index")) is int,
            "native view source identity missing")
    require(type(projection_reference.get("exchange_index")) is int and
            projection_reference["exchange_index"] == source["exchange_index"],
            "Chat projection exchange mismatch")
    return {"schema": "lossy-chat-projection-reference-v7",
            "projection_reference": deepcopy(projection_reference),
            "full_native_view_sha256": digest(native_view),
            "full_native_source": deepcopy(native_view["source"]),
            "native_opaque_fields_may_be_omitted_from_Chat_projection": True,
            "Chat_projection_is_lossless_native_context": False,
            "training_ready": False, "episode_flatten_ready": False}


def load_run(*args, **kwargs):
    raise RuntimeAnchorsPending("Actual-run loader disabled: reviewed runtime anchors are pending")


def validate_runtime_epoch(*args, **kwargs):
    raise RuntimeAnchorsPending("No runtime, health, grade or context certificate can be issued")


def write_candidate(*args, **kwargs):
    raise RuntimeAnchorsPending("Actual candidate writing disabled: reviewed runtime anchors are pending")


def main(argv=()):
    if argv:
        raise RuntimeAnchorsPending("No actual-run CLI arguments are supported yet")
    print(json.dumps({"candidate": "V7 pure native Responses projection core",
                      "dry_run": True, "files_read_or_written": False,
                      "environment_or_network_access": False,
                      "runtime_anchors_pending": True, "actual_run_derivation": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
