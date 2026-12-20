"""Install the two-request observer only in a native diagnostic proxy child.

Does not send requests, alter configuration, or close network connections.
The parent must capture evidence BEFORE initiating proxy shutdown.
"""
from __future__ import annotations

import asyncio
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import time

from scripts.gpt52_probe_connection_observer import evaluate_events


def _write_new(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


class DiagnosticObserverRuntime:
    def __init__(self, directory, *, purpose, child_source, child_sha256):
        assert purpose == "provider-diagnostic"
        self.directory = Path(directory)
        assert self.directory.is_dir() and not self.directory.is_symlink()
        self.source = Path(child_source).read_bytes()
        assert hashlib.sha256(self.source).hexdigest() == child_sha256
        self.child_sha256 = child_sha256
        self.evidence = self.directory / "upstream-connection"
        self.evidence.mkdir(mode=0o700, exist_ok=False)
        self.module = self.original = self.wrapper = None
        self.writer_calls = 0
        self.injection_cleanup_errors = []

    def install(self, module):
        assert self.module is None
        original = module._write_runtime_files
        assert not getattr(original, "_skillopt_probe_observer_runtime", False)
        owner = self

        @wraps(original)
        def writer(runtime_dir, *, config):
            # Config remains in memory and goes to the unmodified native writer.
            entries = config.get("model_list", [])
            assert len(entries) == 6 and all(
                item["litellm_params"].get("extra_headers", {}).get("Connection") == "close"
                and item["litellm_params"].get("model") in {"openai/gpt-5.2", "openai/chat_completions/gpt-5.2"}
                for item in entries
            ), "Diagnostic observer requires the reviewed GPT-only policy"
            assert owner.writer_calls == 0, "Only one diagnostic proxy is allowed"
            result = original(runtime_dir, config=config)
            owner.writer_calls += 1
            runtime_dir = Path(runtime_dir)
            try:
                source = runtime_dir / "_skillopt_probe_connection_observer.py"
                _write_new(source, owner.source)
                site = runtime_dir / "sitecustomize.py"
                assert site.is_file() and not site.is_symlink()
                with site.open("a") as stream:
                    stream.write("\nfrom _skillopt_probe_connection_observer import ProbeConnectionObserver\n")
                    stream.write("_skillopt_probe_observer = ProbeConnectionObserver(" + repr(str(owner.evidence))
                                 + ", purpose='provider-diagnostic')\n_skillopt_probe_observer.install()\n")
            except BaseException as primary:
                # Native startup's own cleanup try begins after its writer call.
                # Use the installed log-retention facade, without copying config.
                try:
                    module.shutil.rmtree(runtime_dir)
                except BaseException as cleanup:
                    owner.injection_cleanup_errors.append(type(cleanup).__name__)
                    primary.add_note("Diagnostic runtime cleanup failed: " + type(cleanup).__name__)
                raise
            return result

        writer._skillopt_probe_observer_runtime = True
        module._write_runtime_files = writer
        self.module, self.original, self.wrapper = module, original, writer
        return self

    def uninstall(self):
        if self.module is not None:
            assert self.module._write_runtime_files is self.wrapper, "Unexpected diagnostic writer owner"
            self.module._write_runtime_files = self.original
            self.module = None

    async def capture_before_shutdown(self, *, expected_proxy_pid, wait_seconds=5):
        assert type(expected_proxy_pid) is int and expected_proxy_pid > 0
        assert 0 <= wait_seconds <= 5
        deadline = time.monotonic() + wait_seconds
        while True:
            cutoff = time.time()
            path = self.evidence / "UPSTREAM_CONNECTION_EVENTS.jsonl"
            try:
                raw = path.read_bytes()
                events = [json.loads(line) for line in raw.decode().splitlines() if line]
            except FileNotFoundError:
                raw = b""
                events = []
            result = evaluate_events(events, cutoff_unix_time=cutoff)
            if result["actual_client_connection_lifecycle_observed"] or time.monotonic() >= deadline:
                break
            await asyncio.sleep(0.1)
        result.update(captured_before_parent_shutdown=True, cutoff_unix_time=cutoff,
                      child_source_sha256=self.child_sha256, writer_calls=self.writer_calls,
                      parent_helper_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                      journal_sha256=hashlib.sha256(raw).hexdigest() if path.exists() else None,
                      immutable_pre_shutdown_journal="PRE_SHUTDOWN_EVENTS.jsonl",
                      credentials_or_full_headers_or_config_recorded=False)
        installed = [event for event in events if event["kind"] == "observer_installed"]
        result["child_installation_identity_matches"] = (
            len(installed) == 1 and installed[0].get("source_sha256") == self.child_sha256
            and installed[0].get("purpose") == "provider-diagnostic"
            and installed[0].get("pid") == expected_proxy_pid
        )
        result["expected_proxy_pid"] = expected_proxy_pid
        result["observed_child_pid"] = installed[0].get("pid") if len(installed) == 1 else None
        assert self.writer_calls <= 1
        if self.writer_calls != 1 or not result["child_installation_identity_matches"]:
            result["actual_client_connection_lifecycle_observed"] = False
        # The live journal may acquire extra events at native shutdown. Preserve
        # exactly the bytes judged before it, and never use those later events.
        _write_new(self.evidence / "PRE_SHUTDOWN_EVENTS.jsonl", raw)
        _write_new(self.evidence / "PRE_SHUTDOWN_REVIEW.json",
                   (json.dumps(result, indent=2) + "\n").encode())
        return result
