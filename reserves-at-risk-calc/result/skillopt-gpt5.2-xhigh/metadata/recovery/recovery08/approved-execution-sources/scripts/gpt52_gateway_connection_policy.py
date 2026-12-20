"""Explicit, process-local GPT-5.2 Connection: close candidate.

Install only after the reviewed timeout helper. This changes an HTTP request
header, not inference or retry settings. It is an unvalidated mitigation for
connection reuse, not proof of the previous failure's cause or a formal permit.
Importing this module does not import/patch native builders or read credentials.
"""
from __future__ import annotations

from collections.abc import Mapping
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import tempfile

_evidence_path: Path | None = None


def _safe_evidence(replaced_headers):
    if _evidence_path is None:
        return
    record = {"policy": "gpt52-upstream-connection-close-candidate-v1",
        "requested_model": "ai360/gpt-5.2", "target_deployments": 6,
        "connection_header": "close", "replaced_connection_items": replaced_headers,
        "existing_timeout_seconds": 3600, "only_connection_header_modified": True,
        "credentials_config_or_secret_references_included": False,
        "mitigation_effect_proven": False, "formal_run_approved": False,
        "helper_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    _evidence_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".gpt52-connection-policy-", dir=_evidence_path.parent)
    temporary = Path(temporary)
    try:
        with os.fdopen(descriptor, "w") as stream:
            json.dump(record, stream, indent=2)
            stream.write("\n")
        os.chmod(temporary, 0o600)
        os.replace(temporary, _evidence_path)
    finally:
        temporary.unlink(missing_ok=True)


def install_gpt52_gateway_connection_policy(*, evidence_path: Path | None = None):
    """Wrap both native builder references once; never enable at import time."""
    global _evidence_path
    from benchflow.providers import litellm_config, litellm_runtime

    original = litellm_config.litellm_proxy_config
    assert litellm_runtime.litellm_proxy_config is original, "Builder references diverged; review composition"
    assert getattr(original, "_skillopt_explicit_gpt52_timeout", False), "Install reviewed timeout helper first"
    if evidence_path is not None:
        _evidence_path = Path(evidence_path)
    if getattr(original, "_skillopt_gpt52_connection_close_candidate", False):
        return

    # wraps preserves the existing timeout marker, so applying that helper
    # again returns this same composed function instead of adding/dropping layers.
    @wraps(original)
    def build(route, **kwargs):
        config = original(route, **kwargs)
        if route.requested_model != "ai360/gpt-5.2":
            return config
        assert route.provider_name == "ai360"
        entries = config["model_list"]
        assert len(entries) == 6
        assert sum(item["model_name"].endswith("-responses-bridge") for item in entries) == 2
        replaced = 0
        for item in entries:
            params = item["litellm_params"]
            assert params.get("timeout") == 3600
            headers = params.get("extra_headers")
            assert headers is None or isinstance(headers, Mapping), "Unexpected extra_headers shape"
            headers = {} if headers is None else headers
            assert all(isinstance(name, str) for name in headers), "HTTP header names must be strings"
            replaced += sum(name.casefold() == "connection" for name in headers)
            params["extra_headers"] = {name: value for name, value in headers.items() if name.casefold() != "connection"}
            params["extra_headers"]["Connection"] = "close"
        _safe_evidence(replaced)
        return config

    build._skillopt_gpt52_connection_close_candidate = True
    litellm_config.litellm_proxy_config = build
    litellm_runtime.litellm_proxy_config = build
