"""Apply a verified, host-process-only Tatu transport proxy.

No system proxy changes, provider URL rewrites, credentials or TLS bypass.
The separate local proxy forwards only Tatu domains via the user's node.
"""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".local/tatu-network/runtime.json"


def apply_tatu_proxy():
    if not RUNTIME.exists():
        return {"enabled": False}
    runtime = json.loads(RUNTIME.read_text())
    url = runtime["proxy_url"]
    parsed = urlsplit(url)
    if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or not parsed.port
            or parsed.username is not None or parsed.password is not None or parsed.path not in ("", "/")):
        raise RuntimeError("Experiment proxy must be an unauthenticated loopback listener")
    if runtime.get("target_tls_verification_enabled") is not True:
        raise RuntimeError("Experiment proxy requires end-to-end certificate verification")
    # Only this worker and its host LiteLLM child inherit these values. They
    # are never used as BENCHFLOW_PROVIDER_BASE_URL in agent containers.
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        os.environ[name] = url
    local = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}
    previous = os.environ.get("NO_PROXY", "") + "," + os.environ.get("no_proxy", "")
    local.update(part.strip() for part in previous.split(",") if part.strip())
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = ",".join(sorted(local))
    return {"enabled": True, "host_proxy": url, "target_tls_verification_enabled": True}
