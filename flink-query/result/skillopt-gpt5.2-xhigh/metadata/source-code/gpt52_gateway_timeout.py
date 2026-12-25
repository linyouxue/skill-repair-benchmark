"""Restore the intended GPT-5.2 transport timeout on every native deployment.

LiteLLM's Responses passthrough otherwise uses its separate 600-second default.
This process-local patch changes client transport only, not inference parameters.
"""
from __future__ import annotations

from functools import wraps
import hashlib
import json
from pathlib import Path

TIMEOUT_SECONDS = 3600
_evidence_path: Path | None = None


def apply_gpt52_gateway_timeout(*, evidence_path: Path | None = None):
    global _evidence_path
    if evidence_path is not None:
        _evidence_path = Path(evidence_path)
    from benchflow.providers import litellm_config, litellm_runtime

    original = litellm_config.litellm_proxy_config
    if getattr(original, "_skillopt_explicit_gpt52_timeout", False):
        assert litellm_runtime.litellm_proxy_config is original
        return
    assert litellm_runtime.litellm_proxy_config is original, "Unexpected config-builder patch; review before composing"

    @wraps(original)
    def build(route, **kwargs):
        config = original(route, **kwargs)
        if route.requested_model != "ai360/gpt-5.2":
            return config
        assert route.provider_name == "ai360", "Wrong GPT-5.2 route provider"
        entries = config["model_list"]
        assert entries and any("responses-bridge" in item["model_name"] for item in entries)
        evidence = []
        for item in entries:
            params = item["litellm_params"]
            assert params.get("timeout") in (None, TIMEOUT_SECONDS), "Unexpected preexisting timeout"
            params["timeout"] = TIMEOUT_SECONDS
            evidence.append({"alias": item["model_name"], "upstream_model": params["model"],
                             "timeout_seconds": params["timeout"]})
        if _evidence_path is not None:
            # Do not serialize the generated config: it includes provider keys.
            report = {"requested_model": route.requested_model, "explicit_deployment_timeout_seconds": TIMEOUT_SECONDS,
                      "all_aliases_including_responses_bridge": evidence, "only_transport_timeout_modified": True,
                      "helper_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                      "native_config_builder_sha256": hashlib.sha256(Path(litellm_config.__file__).read_bytes()).hexdigest(),
                      "credentials_or_full_config_included": False}
            _evidence_path.parent.mkdir(parents=True, exist_ok=True)
            temp = _evidence_path.with_suffix(_evidence_path.suffix + ".tmp")
            temp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
            temp.replace(_evidence_path)
        return config

    build._skillopt_explicit_gpt52_timeout = True
    litellm_config.litellm_proxy_config = build
    litellm_runtime.litellm_proxy_config = build
