"""Workspace-aware resource evidence for native generalization runs.

Reuse the reviewed JPG recorder's scheduling and final peak/OOM summary.
Only the sampling paths and diagnostics differ; no task or scoring code runs.
"""
from __future__ import annotations

import json
import os
from pathlib import PurePosixPath
import re
import shutil
import time

from scripts.jpg_repair_resources import ResourceRecorder as _ReviewedRecorder
from scripts.jpg_repair_resources import command


_CGROUP_FIELDS = (
    "memory.peak", "memory.current", "memory.events", "cpu.stat",
    "cpu.pressure", "memory.pressure", "io.pressure",
)


def resource_gates_passed(summary):
    """Fail closed when live peak evidence is missing or a probe failed."""
    peak = summary.get("peak_memory_bytes")
    return bool(
        summary.get("running_samples", 0) > 0
        and summary.get("peak_telemetry_present") is True
        and summary.get("required_cgroup_fields_present") is True
        and isinstance(peak, (int, float)) and not isinstance(peak, bool) and peak > 0
        and summary.get("probe_errors") == 0
        and summary.get("incomplete_running_samples") == 0
        and summary.get("ambiguous_container_samples") == 0
        and summary.get("oom_killed_observed") is False
        and summary.get("cgroup_oom_observed") is False
    )


class ResourceRecorder(_ReviewedRecorder):
    def __init__(self, directory, label_value, *, workspace, label_key="jpg.repair.run"):
        if not isinstance(workspace, str) or not PurePosixPath(workspace).is_absolute():
            raise ValueError("Resource workspace must be an absolute container path")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", label_key):
            raise ValueError("Invalid resource container label key")
        super().__init__(directory, label_value)
        self.workspace = workspace
        self.label_key = label_key

    def sample(self):
        with self.lock:
            event = {"unix_time": time.time(), "containers": [], "workspace": self.workspace,
                     "label_key": self.label_key}
            stage = "docker_capacity"
            try:
                event["docker_capacity"] = json.loads(command([
                    "docker", "info", "--format", '{"cpus":{{.NCPU}},"memory_bytes":{{.MemTotal}}}',
                ]))
                stage = "container_lookup"
                ids = command(["docker", "ps", "-aq", "--filter",
                               f"label={self.label_key}={self.label_value}"]).split()
                event["matching_containers"] = len(ids)
                for cid in ids:
                    stage = "container_inspect"
                    selected = json.loads(command([
                        "docker", "inspect", "--format",
                        '{"id":{{json .Id}},"state":{{json .State}},"memory_limit":{{.HostConfig.Memory}},"nano_cpus":{{.HostConfig.NanoCpus}}}', cid,
                    ]))
                    # Preserve identity/state even if a later live probe fails.
                    event["containers"].append(selected)
                    if selected["state"].get("Running"):
                        stage = "container_stats"
                        selected["stats"] = json.loads(command([
                            "docker", "stats", "--no-stream", "--format", "{{json .}}", cid,
                        ], timeout=20))
                        stage = "workspace_and_cgroup_probe"
                        probe = (
                            "import json,os\nfrom pathlib import Path\n"
                            f"names={_CGROUP_FIELDS!r}\n"
                            "values={}\n"
                            "for name in names:\n"
                            " p=Path('/sys/fs/cgroup')/name\n"
                            " values[name]=p.read_text() if p.exists() else None\n"
                            f"workspace={self.workspace!r}\n"
                            "space=os.statvfs(workspace)\n"
                            "print(json.dumps({'cgroup':values,'workspace_disk':{'path':workspace,"
                            "'free':space.f_bavail*space.f_frsize,'total':space.f_blocks*space.f_frsize}}))\n"
                        )
                        selected["runtime"] = json.loads(command([
                            "docker", "exec", "--user", "root", cid, "python3", "-c", probe,
                        ], timeout=10))
                stage = "host_disk"
                space = shutil.disk_usage(self.directory)
                event["host_disk"] = {"total": space.total, "used": space.used, "free": space.free}
                stage = "host_vm"
                event["host_vm_stat"] = command(["vm_stat"], timeout=5)
                event["host_load_average"] = list(os.getloadavg())
                stage = "host_process_metadata"
                rows = command(["ps", "-axo", "pid=,ppid=,%cpu=,rss=,comm="], timeout=5).splitlines()
                parsed = [r.split(None, 4) for r in rows]
                descendants = {os.getpid()}
                for _ in range(5):
                    descendants.update(int(r[0]) for r in parsed if len(r) == 5 and int(r[1]) in descendants)
                # Never log process argv or environment, which may contain keys.
                event["host_processes"] = [
                    {"pid": int(r[0]), "parent": int(r[1]), "cpu_percent": float(r[2]),
                     "rss_kib": int(r[3]), "executable": r[4]}
                    for r in parsed if len(r) == 5 and (int(r[0]) in descendants or "com.docker" in r[4])
                ]
            except Exception as exc:
                event.update(probe_error_type=type(exc).__name__, probe_error_stage=stage,
                             probe_complete=False)
            else:
                event["probe_complete"] = len(event["containers"]) == 1
                if not event["containers"]:
                    event["phase"] = "waiting_for_container"
            with (self.directory / "resources.jsonl").open("a") as handle:
                handle.write(json.dumps(event) + "\n")
            return event

    def stop(self):
        super().stop()
        summary_path = self.directory / "resource_summary.json"
        summary = json.loads(summary_path.read_text())
        events = [json.loads(line) for line in (self.directory / "resources.jsonl").read_text().splitlines()
                  if line.strip()]
        running = [c for e in events for c in e.get("containers", []) if c.get("state", {}).get("Running")]
        summary.update(
            workspace=self.workspace,
            label_key=self.label_key,
            required_cgroup_fields_present=bool(running) and all(
                all(c.get("runtime", {}).get("cgroup", {}).get(k) is not None for k in _CGROUP_FIELDS)
                for c in running
            ),
            incomplete_running_samples=sum(
                bool(any(c.get("state", {}).get("Running") for c in e.get("containers", [])))
                and not e.get("probe_complete", False) for e in events
            ),
            ambiguous_container_samples=sum(e.get("matching_containers", 0) > 1 for e in events),
        )
        summary["resource_gates_passed"] = resource_gates_passed(summary)
        summary_path.write_text(json.dumps(summary, indent=2) + "\n")
