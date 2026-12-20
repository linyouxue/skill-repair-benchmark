"""Uninstalled, process-local retention for native host LiteLLM gateway logs.

Importing this module does not patch anything or import the SSE candidate.
Explicit install() changes only the supplied runtime module's aliases/methods.
No request/config/model/response, process signals, retry or budget is changed.
"""

from __future__ import annotations

from contextvars import ContextVar
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time
from typing import Any
from urllib.parse import quote
import uuid


EXPECTED_NATIVE_RUNTIME_SHA256 = (
    "7177a2a41ea1d805e2dff4497448bc9141b722254ee4baf6a77e928c32a6308d"
)


_SECRET_FIELDS = {
    "api_key",
    "master_key",
    "access_token",
    "auth_token",
    "password",
    "secret_key",
    "aws_secret_access_key",
    "aws_session_token",
}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _json(data: Any) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def _secrets(config: Any, environment: dict | None = None) -> set[str]:
    """Read already-in-memory config values solely for redaction; never serialize."""
    found = set()
    if isinstance(config, dict):
        for key, value in config.items():
            if str(key).lower() in _SECRET_FIELDS and isinstance(value, str) and value:
                if value.startswith("os.environ/"):
                    name = value[len("os.environ/") :]
                    resolved = (environment or {}).get(name, os.environ.get(name))
                    if resolved:
                        found.add(resolved)
                else:
                    found.add(value)
            else:
                found.update(_secrets(value, environment))
    elif isinstance(config, (list, tuple)):
        for value in config:
            found.update(_secrets(value, environment))
    return found


def _credential_refs(config: Any) -> set[str]:
    names = set()
    if isinstance(config, dict):
        for key, value in config.items():
            if (
                str(key).lower() in _SECRET_FIELDS
                and isinstance(value, str)
                and value.startswith("os.environ/")
            ):
                names.add(value[len("os.environ/") :])
            else:
                names.update(_credential_refs(value))
    elif isinstance(config, (list, tuple)):
        for value in config:
            names.update(_credential_refs(value))
    return names


def redact(raw: bytes, known_secrets: set[str]) -> tuple[bytes, dict[str, int]]:
    text = raw.decode("utf-8", errors="replace")
    counts: dict[str, int] = {}
    for secret in sorted(known_secrets, key=len, reverse=True):
        for form in {secret, quote(secret, safe=""), json.dumps(secret)[1:-1]}:
            n = text.count(form)
            if n:
                text = text.replace(form, "[REDACTED]")
                counts["known_credential_value"] = (
                    counts.get("known_credential_value", 0) + n
                )
    patterns = {
        "authorization_value": r"""(?i)(["']?authorization["']?\s*[:=]\s*["']?(?:bearer|basic)\s+)(?!\[REDACTED\])[^\s"',}\]]+""",
        "bearer_value": r"""(?i)(\bbearer\s+)(?!\[REDACTED\])[^\s"',}\]]+""",
        "named_secret_value": r"""(?i)(["']?(?:api[_-]?key|master[_-]?key|access[_-]?token|auth[_-]?token|password|secret[_-]?key|aws_secret_access_key|aws_session_token)["']?\s*[:=]\s*["']?)(?!\[REDACTED\])[^\s"',}&\]]+""",
        "provider_key_pattern": r"\bsk-[A-Za-z0-9_-]+",
        "url_userinfo": r"(?i)(https?://)[^/@\s]+@",
    }
    for name, pattern in patterns.items():
        replacement = (
            "[REDACTED]"
            if name == "provider_key_pattern"
            else r"\1[REDACTED]" + ("@" if name == "url_userinfo" else "")
        )
        text, count = re.subn(pattern, replacement, text)
        if count:
            counts[name] = count
    safe = text.encode()
    for secret in known_secrets:
        for form in {secret, quote(secret, safe=""), json.dumps(secret)[1:-1]}:
            if form.encode() in safe:
                raise RuntimeError("Known credential survived redaction")
    return safe, counts


class _ShutilFacade:
    """Delegate module alias; never monkeypatch the standard-library module."""

    def __init__(self, original, owner):
        self.original, self.owner = original, owner

    def __getattr__(self, name):
        return getattr(self.original, name)

    def rmtree(self, path, *args, **kwargs):
        # Original args/result/error semantics remain unchanged. Capture failure
        # must not prevent native credential-config cleanup; the evidence gate
        # then stays failed and no healthy/publication claim can be made.
        try:
            try:
                key = str(Path(path).resolve())
            except (TypeError, ValueError):
                key = None
            if key in self.owner.records:
                self.owner.capture_safe(key, "immediately_before_native_rmtree")
        finally:
            result = self.original.rmtree(path, *args, **kwargs)
        return result


class GatewayLogRetention:
    def __init__(
        self,
        *,
        private_root: Path,
        public_root: Path,
        requested_model: str = "ai360/gpt-5.2",
        installation_purpose: str = "candidate-validation",
    ):
        if installation_purpose not in {"candidate-validation", "provider-diagnostic", "formal-trial"}:
            raise ValueError("Unknown log-retention installation purpose")
        self.installation_purpose = installation_purpose
        self.private_root, self.public_root = Path(private_root), Path(public_root)
        if ".local" not in self.private_root.resolve().parts:
            raise ValueError("Raw log vault must be under a .local directory")
        a, b = self.private_root.resolve(), self.public_root.resolve()
        if a.is_relative_to(b) or b.is_relative_to(a):
            raise ValueError("Raw vault and public evidence must be disjoint")
        self.requested_model = requested_model
        self.records: dict[str, dict] = {}
        self.errors: list[dict] = []
        self.scope = ContextVar("gateway_log_retention_start_scope", default=None)
        self.module = None
        self.originals = None

    def _index(self):
        self.public_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        value = {
            "candidate_only": self.installation_purpose == "candidate-validation",
            "installation_purpose": self.installation_purpose,
            "requested_model": self.requested_model,
            "raw_logs_private_local_only": True,
            "config_or_key_files_copied": False,
            "responses_requests_models_and_budgets_changed": False,
            "native_runtime_sha256": EXPECTED_NATIVE_RUNTIME_SHA256,
            "retention_helper_sha256": _sha(Path(__file__).read_bytes()),
            "errors": self.errors,
            "runtimes": [],
        }
        for record in self.records.values():
            value["runtimes"].append(
                {
                    "id": record["id"],
                    "session_id": record["session_id"],
                    "captures": record["captures"],
                    "native_start_returned": record.get("native_start_returned", False),
                }
            )
        value["all_registered_runtimes_have_final_logs"] = bool(self.records) and all(
            any(c["complete_final_logs"] for c in r["captures"])
            for r in self.records.values()
        )
        value["all_registered_credential_refs_resolved"] = bool(self.records) and all(
            not r.get("unresolved_credential_refs") for r in self.records.values()
        )
        value["artifact_retention_gate"] = (
            value["all_registered_runtimes_have_final_logs"]
            and value["all_registered_credential_refs_resolved"]
            and not self.errors
        )
        value["publication_ready"] = False
        value["independent_credential_scan_required"] = True
        path = self.public_root / "GATEWAY_LOG_RETENTION.json"
        temp = path.with_suffix(".tmp")
        temp.write_bytes(_json(value))
        temp.chmod(0o600)
        temp.replace(path)

    def _capture(self, key: str, phase: str):
        record = self.records[key]
        root = Path(key)
        count = record.get("capture_attempts", 0) + 1
        record["capture_attempts"] = count
        label = f"capture_{count:03d}"
        private = self.private_root / record["id"] / label
        public = self.public_root / record["id"] / label
        for directory in (
            self.private_root,
            self.private_root / record["id"],
            private,
            self.public_root,
            self.public_root / record["id"],
            public,
        ):
            directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            directory.chmod(0o700)
        process = record.get("process")
        process_exited = process is not None and process.poll() is not None
        files, complete = [], True
        for name in ("stdout.log", "stderr.log"):
            path = root / name
            if not path.exists():
                files.append({"file": name, "present": False})
                complete = False
                continue
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            with os.fdopen(fd, "rb") as handle:
                before = os.fstat(handle.fileno())
                if not stat.S_ISREG(before.st_mode):
                    raise RuntimeError("Native log is not a regular file")
                raw = handle.read()
                after = os.fstat(handle.fileno())
            stable = before.st_size == after.st_size == len(raw)
            safe, categories = redact(raw, record["secrets"])
            _write(private / name, raw)
            _write(public / name, safe)
            files.append(
                {
                    "file": name,
                    "present": True,
                    "raw_sha256": _sha(raw),
                    "raw_length_bytes": len(raw),
                    "safe_sha256": _sha(safe),
                    "safe_length_bytes": len(safe),
                    "redactions_by_category": categories,
                    "source_size_stable_during_copy": stable,
                }
            )
            complete = complete and stable
        capture = {
            "phase": phase,
            "directory": f"{record['id']}/{label}",
            "unix_time": time.time(),
            "proxy_process_exited": process_exited,
            "complete_final_logs": complete and process_exited,
            "raw_logs_may_contain_secrets": True,
            "raw_vault_included_in_public_output": False,
            "raw_files_are_full_bytes_available_at_capture": True,
            "files": files,
        }
        _write(public / "LOG_SNAPSHOT.json", _json(capture))
        record["captures"].append(capture)
        self._index()

    def capture_safe(self, key: str, phase: str):
        try:
            self._capture(key, phase)
        except Exception as exc:
            self.errors.append(
                {
                    "runtime_id": self.records[key]["id"],
                    "phase": phase,
                    "error_type": type(exc).__name__,
                }
            )
            # Never serialize exception strings (they can contain credentials).
            try:
                self._index()
            except Exception:
                pass

    def install(self, module):
        if (
            self.module is not None
            or getattr(module, "_skillopt_log_retention_owner", None) is not None
        ):
            raise RuntimeError("Log retention is already installed")
        native_sha = _sha(Path(module.__file__).read_bytes())
        if native_sha != EXPECTED_NATIVE_RUNTIME_SHA256:
            raise RuntimeError(
                "Native gateway lifecycle source changed; review before installing observer"
            )
        self.module = module
        original_start = module._start_host_litellm
        original_write = module._write_runtime_files
        original_health = module._poll_host_health
        original_stop = module.HostLiteLLMProcess.stop
        self.originals = (
            original_start,
            original_write,
            original_health,
            original_stop,
            module.shutil,
        )
        owner = self

        @wraps(original_write)
        def write_runtime_files(runtime_dir, *, config):
            context = owner.scope.get()
            if context is not None:
                key = str(Path(runtime_dir).resolve())
                owner.records.setdefault(
                    key,
                    {
                        "id": uuid.uuid4().hex,
                        "session_id": context["session_id"],
                        "captures": [],
                        "process": None,
                        "secrets": _secrets(config, context["environment"])
                        | context["secrets"],
                        "unresolved_credential_refs": [
                            name
                            for name in _credential_refs(config)
                            if not context["environment"].get(
                                name, os.environ.get(name)
                            )
                        ],
                    },
                )
                context["keys"].add(key)
            return original_write(runtime_dir, config=config)

        @wraps(original_health)
        async def poll_host_health(process, *args, **kwargs):
            key = str(process.runtime_dir.resolve())
            if key in owner.records:
                owner.records[key]["process"] = process.process
            return await original_health(process, *args, **kwargs)

        @wraps(original_start)
        async def start_host(*args, **kwargs):
            route = kwargs.get("route")
            if getattr(route, "requested_model", None) != owner.requested_model:
                return await original_start(*args, **kwargs)
            context = {
                "session_id": kwargs["session_id"],
                "keys": set(),
                "secrets": {kwargs["master_key"]},
                "environment": dict(kwargs.get("agent_env") or {}),
            }
            token = owner.scope.set(context)
            try:
                result = await original_start(*args, **kwargs)
                key = str(result.runtime_dir.resolve())
                if key in owner.records:
                    owner.records[key]["process"] = result.process
                    owner.records[key]["native_start_returned"] = True
                return result
            finally:
                for key in context["keys"]:
                    # Native startup cleanup removes tempdir inside its except
                    # block. The module-local rmtree facade captures BEFORE it.
                    # This fallback covers failures before native cleanup exists.
                    if Path(key).exists() and not owner.records[key].get(
                        "native_start_returned"
                    ):
                        owner.capture_safe(
                            key, "startup_exception_before_native_cleanup_or_return"
                        )
                owner.scope.reset(token)

        @wraps(original_stop)
        async def stop(process):
            key = str(process.runtime_dir.resolve())
            if key in owner.records and Path(key).exists():
                owner.capture_safe(key, "before_native_stop_live_checkpoint")
            try:
                return await original_stop(process)
            finally:
                # Never move cleanup earlier or send an extra process signal.
                # A native stop failure/cancellation leaves an honest checkpoint;
                # complete_final_logs remains false if proxy is still running.
                if key in owner.records and Path(key).exists():
                    owner.capture_safe(
                        key, "native_stop_exception_or_cleanup_incomplete"
                    )

        module._start_host_litellm = start_host
        module._write_runtime_files = write_runtime_files
        module._poll_host_health = poll_host_health
        module.HostLiteLLMProcess.stop = stop
        module.shutil = _ShutilFacade(module.shutil, owner)
        module._skillopt_log_retention_owner = owner
        return self

    def uninstall(self):
        if self.module is None:
            return
        module = self.module
        if getattr(module, "_skillopt_log_retention_owner", None) is not self:
            raise RuntimeError("Unexpected log-retention patch owner")
        start, write, health, stop, shutil = self.originals
        module._start_host_litellm = start
        module._write_runtime_files = write
        module._poll_host_health = health
        module.HostLiteLLMProcess.stop = stop
        module.shutil = shutil
        del module._skillopt_log_retention_owner
        self.module = None
