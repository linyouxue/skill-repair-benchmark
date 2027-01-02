"""Opt-in, process-local OpenHands install freeze; never installs on import.

The native installer still owns installation, retries, timeout and launch. Only
its OpenHands uv-tool invocation receives an explicit constraints file. A read
of the resulting tool environment must pass before native install returns to
credential setup / ACP connection / the first model prompt.
"""
from __future__ import annotations

import base64
from dataclasses import is_dataclass, replace
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import re
import shlex

from packaging.version import InvalidVersion, Version

ROOT = Path(__file__).resolve().parents[1]
BASELINE_RELATIVE = "experiments/gpt52-generalization-xhigh-20261219/runs/reserves-at-risk-calc/group_01/run_01/INDEPENDENT_RUNTIME_VERSIONS.json"
BASELINE_SHA256 = "e84819d69bbc6ed0732aa100395cb2cba603dcbfee86b37d44a30beb19004157"
CONSTRAINTS_SHA256 = "68b1feaafe6aedbc97d012f3896cf1a16345ebd9230d0b3ac1336456b4ba7397"
CONSTRAINTS_PATH = "/tmp/skillopt-openhands-r1-constraints.txt"
TOOL_PYTHON = "/root/.local/share/uv/tools/openhands/bin/python"
EVIDENCE_NAME = "FROZEN_AGENT_INSTALL.json"
NATIVE_SHA256 = {
    "registry": "25c269b86978f39b4afe72aee2ba96d72f072bd5b5b34b5dfb052844dd259606",
    "installer": "f7cdd226e61f140c7ea89f0329fd69d0281593ca179d4457770b9777cb118017",
    "planes": "f1f8507c5d4718bf7d8707bc9190791939b1a56002668f17f47b83096d3e6515",
}
INSTALL_NEEDLE = "uv tool install --force --refresh "


class FrozenInstallError(RuntimeError):
    pass


def require(value, message):
    if not value:
        raise FrozenInstallError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalized_versions(pairs) -> dict[str, str]:
    require(isinstance(pairs, list), "Distribution metadata must be a list")
    result = {}
    for pair in pairs:
        require(isinstance(pair, (list, tuple)) and len(pair) == 2, "Bad distribution pair")
        name, version = pair
        require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name), "Bad package name")
        require(isinstance(version, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.!+_-]*", version), "Bad package version")
        try:
            Version(version)
        except InvalidVersion:
            raise FrozenInstallError("Invalid package version") from None
        name = re.sub(r"[-_.]+", "-", name).lower()
        require(name not in result, "Duplicate normalized package name")
        result[name] = version
    return dict(sorted(result.items()))


def constraints_text(versions: dict[str, str]) -> str:
    return "".join(f"{name}=={version}\n" for name, version in sorted(versions.items()))


def load_manifest(path: Path) -> tuple[dict, dict, str]:
    manifest = json.loads(Path(path).read_text())
    require(manifest.get("baseline_evidence") == BASELINE_RELATIVE, "Wrong baseline source")
    require(manifest.get("baseline_evidence_sha256") == BASELINE_SHA256, "Wrong baseline digest")
    baseline = ROOT / BASELINE_RELATIVE
    require(sha(baseline.read_bytes()) == BASELINE_SHA256, "Baseline source changed")
    original = json.loads(baseline.read_text())["installed_agent_environment_packages"]
    expected = normalized_versions(list(original.items()))
    claimed = normalized_versions(list(manifest["expected_versions"].items()))
    require(len(expected) == 171 and claimed == expected, "Expected map differs from original 171 packages")
    text = constraints_text(expected)
    require(sha(text.encode()) == CONSTRAINTS_SHA256, "Constraints differ from baseline")
    require(manifest.get("constraints_sha256") == CONSTRAINTS_SHA256, "Wrong constraints digest")
    require(manifest.get("constraints_text") == text, "Wrong constraints content")
    require(manifest.get("target_constraints_path") == CONSTRAINTS_PATH, "Unapproved constraint destination")
    require(manifest.get("target_tool_python") == TOOL_PYTHON, "Unapproved tool Python path")
    require(manifest.get("native_source_sha256") == NATIVE_SHA256, "Native sources not pinned")
    return manifest, expected, text


def constrained_command(original: str, text: str) -> str:
    require(original.count(INSTALL_NEEDLE) == 1, "Native uv tool install seam is not unique")
    require("--constraints" not in original and "UV_CONSTRAINT" not in original, "Installer already constrained")
    require(sha(text.encode()) == CONSTRAINTS_SHA256, "Wrong lock content")
    target = shlex.quote(CONSTRAINTS_PATH)
    encoded = shlex.quote(base64.b64encode(text.encode()).decode())
    checksum = shlex.quote(CONSTRAINTS_SHA256 + "  " + CONSTRAINTS_PATH)
    # An install retry may reuse the same verified file. Do not change the
    # native install's umask, ambient uv policy, or future task pip commands.
    prefix = (
        'test -z "${UV_CONSTRAINT-}" && '
        f"( if [ -e {target} ] || [ -L {target} ]; then "
        f"test -f {target} && test ! -L {target}; else "
        f"( umask 077; set -C; printf '%s' {encoded} | base64 -d > {target} ); fi ) && "
        f"printf '%s\\n' {checksum} | sha256sum -c - && chmod 0444 {target} && "
    )
    modified = original.replace(INSTALL_NEEDLE, INSTALL_NEEDLE + f"--constraints {target} ", 1)
    return prefix + modified


def metadata_probe_command() -> str:
    code = (
        "import hashlib,importlib.metadata,json,platform,sys\nfrom pathlib import Path\n"
        "pairs=[[d.metadata['Name'],d.version] for d in importlib.metadata.distributions()]\n"
        f"lock=Path({CONSTRAINTS_PATH!r}).read_bytes()\n"
        "print(json.dumps({'distributions':pairs,'python':list(sys.version_info[:3]),"
        "'executable':sys.executable,'platform':sys.platform,'machine':platform.machine(),"
        "'constraints_sha256':hashlib.sha256(lock).hexdigest()}))\n"
    )
    return shlex.quote(TOOL_PYTHON) + " -I -c " + shlex.quote(code)


class FrozenAgentInstall:
    """Explicit installation/rollback for one future primary OpenHands lane."""

    def __init__(self, manifest_path: Path):
        self.manifest_path = Path(manifest_path)
        self.manifest, self.expected, self.text = load_manifest(self.manifest_path)
        self.state = None

    def install(self, *, registry=None, installer=None, planes=None):
        if self.state is not None:
            self._assert_owner()
            return self
        if registry is None and installer is None and planes is None:
            from benchflow.agents import registry, install as installer
            from benchflow import rollout_planes as planes
        require(all(module is not None for module in (registry, installer, planes)), "Supply all native modules or none")
        for name, module in (("registry", registry), ("installer", installer), ("planes", planes)):
            require(sha(Path(module.__file__).read_bytes()) == NATIVE_SHA256[name], "Native source changed: " + name)
        require(installer.AGENTS is registry.AGENTS and planes.AGENTS is registry.AGENTS, "AGENTS aliases diverged")
        require(installer.AGENT_INSTALLERS is registry.AGENT_INSTALLERS, "Installer map aliases diverged")
        require(planes.AGENT_LAUNCH is registry.AGENT_LAUNCH, "Launch map aliases diverged")
        old_config = registry.AGENTS["openhands"]
        old_command = registry.AGENT_INSTALLERS["openhands"]
        require(is_dataclass(old_config) and old_config.name == "openhands", "Wrong OpenHands config")
        require(old_config.install_cmd == old_command, "Native install config/map mismatch")
        require(registry.AGENT_LAUNCH["openhands"] == old_config.launch_cmd, "Native launch differs")
        original = installer.install_agent
        require(planes.install_agent is original, "Native installer function aliases diverged")
        require(not getattr(original, "_skillopt_frozen_install", False), "Another freeze helper is installed")
        new_command = constrained_command(old_command, self.text)
        new_config = replace(old_config, install_cmd=new_command)
        owner = self

        @wraps(original)
        async def frozen_install(env, agent, rollout_dir, sandbox_setup_timeout=120):
            target = agent.split()[0] == "openhands"
            if target:
                # Never reuse or append metadata to an existing raw trial.
                path = Path(rollout_dir)
                require(not any((path / rel).exists() for rel in (
                    "agent/install-stdout.txt", "trajectory/llm_trajectory.jsonl", "results.jsonl",
                    "agent/" + EVIDENCE_NAME,
                )), "Refuse to modify an existing installed rollout")
            result = await original(env, agent, rollout_dir, sandbox_setup_timeout=sandbox_setup_timeout)
            if target:
                await owner._verify_after_install(env, Path(rollout_dir))
            return result

        frozen_install._skillopt_frozen_install = True
        self.state = (registry, installer, planes, old_config, old_command, original, new_config, new_command, frozen_install)
        registry.AGENTS["openhands"] = new_config
        registry.AGENT_INSTALLERS["openhands"] = new_command
        installer.install_agent = planes.install_agent = frozen_install
        return self

    def _assert_owner(self):
        registry, installer, planes, _, _, _, config, command, wrapper = self.state
        require(registry.AGENTS["openhands"] is config and registry.AGENT_INSTALLERS["openhands"] == command,
                "Frozen installer registry ownership changed")
        require(installer.install_agent is wrapper and planes.install_agent is wrapper, "Installer wrapper ownership changed")

    async def _verify_after_install(self, env, rollout_dir):
        report = {
            "passed": False, "timing": "after native install success; before credentials, ACP connect and model prompt",
            "baseline_source_sha256": BASELINE_SHA256, "expected_packages": 171,
            "constraints_sha256": CONSTRAINTS_SHA256,
            "manifest_sha256": sha(self.manifest_path.read_bytes()), "helper_sha256": sha(Path(__file__).read_bytes()),
            "native_source_sha256": NATIVE_SHA256, "global_UV_CONSTRAINT_set_by_helper": False,
            "model_requests": 0, "task_input_or_output_opened": False,
        }
        try:
            probe = await env.exec(metadata_probe_command(), timeout_sec=60)
            report["probe_exit_code"] = probe.return_code
            require(probe.return_code == 0, "Tool environment metadata probe failed")
            metadata = json.loads(probe.stdout)
            require(metadata.get("constraints_sha256") == CONSTRAINTS_SHA256, "Sandbox constraint file changed")
            python = metadata.get("python")
            require(isinstance(python, list) and len(python) == 3 and all(type(v) is int for v in python)
                    and python[:2] == [3, 12], "Tool Python must match native 3.12 selection")
            require(metadata.get("platform") == "linux" and metadata.get("machine") in ("aarch64", "x86_64"),
                    "Unsupported native target platform")
            actual = normalized_versions(metadata.get("distributions"))
            missing = sorted(self.expected.keys() - actual.keys())
            extra = sorted(actual.keys() - self.expected.keys())
            changed = {name: {"expected": self.expected[name], "actual": actual[name]}
                       for name in self.expected.keys() & actual.keys() if self.expected[name] != actual[name]}
            report.update(actual_packages=len(actual), missing=missing, extra=extra, changed=changed,
                          python=python, platform=metadata["platform"], machine=metadata["machine"],
                          actual_versions=actual)
            require(not missing and not extra and not changed, "Installed package map differs from frozen R1")
            report["passed"] = True
        except Exception as exc:
            report["failure_category"] = type(exc).__name__
            raise
        finally:
            folder = rollout_dir / "agent"
            require(not folder.is_symlink(), "Evidence parent cannot be a symlink")
            folder.mkdir(parents=True, exist_ok=True)
            fd = os.open(folder / EVIDENCE_NAME, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as handle:
                json.dump(report, handle, ensure_ascii=False, indent=2)
                handle.write("\n")

    def uninstall(self):
        if self.state is None:
            return
        self._assert_owner()
        registry, installer, planes, config, command, original, _, _, _ = self.state
        registry.AGENTS["openhands"] = config
        registry.AGENT_INSTALLERS["openhands"] = command
        installer.install_agent = planes.install_agent = original
        self.state = None
