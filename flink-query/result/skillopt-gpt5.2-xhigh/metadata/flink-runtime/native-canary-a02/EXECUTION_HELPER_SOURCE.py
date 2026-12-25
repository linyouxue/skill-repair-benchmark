"""Isolated, non-model native Flink positive/negative control.

--prepare is file-only. --run-approved additionally requires a separately
signed approval file. This helper never edits formal slots or runtime code.
No historical JAR exists: its fixture is reconstructed_not_archived.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import sys
import tarfile
import tempfile
import time
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
BATCH = ROOT / "experiments/gpt52-generalization-xhigh-20261219"
CANARY_ROOT = BATCH / "runtime_canaries/flink-query"
FIXTURE = HERE / "flink_canary_fixture_reconstructed_from_trace"
EXPECTED_CORRECT, EXPECTED_TOTAL = 1917, 2648
EXPECTED_REWARD = EXPECTED_CORRECT / EXPECTED_TOTAL
JAR = "target/LongestSessionPerJob-jar-with-dependencies.jar"
JAVA = "src/main/java/clusterdata/query/LongestSessionPerJob.java"
TUPLE = re.compile(r"\(\s*(\d+)\s*,\s*(\d+)\s*\)")
NEGATIVE_SUFFIX = b"\nTHIS_IS_AN_INTENTIONAL_CANARY_SYNTAX_ERROR;\n"
PROTECTED = (
    "scripts/check_generalization_xhigh_runtime.py",
    "scripts/run_generalization_xhigh.py", "scripts/generalization_resources.py",
    "scripts/gpt52_gateway_timeout.py", "scripts/tatu_network.py",
    "experiments/gpt52-generalization-xhigh-20261219/plan.json",
    "skill-repair-benchmark/src/benchflow/rollout/__init__.py",
    "skill-repair-benchmark/src/benchflow/rollout/_setup.py",
    "skill-repair-benchmark/src/benchflow/sandbox/lockdown.py",
)


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n")


def save_original_bytes(path, data):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def canary_directory(directory):
    directory = Path(directory).absolute()
    try:
        directory.resolve().relative_to(CANARY_ROOT.resolve())
        relative = directory.relative_to(CANARY_ROOT.absolute())
    except ValueError as exc:
        raise AssertionError("Canary outside fixed batch Flink runtime root") from exc
    assert len(relative.parts) == 1 and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}", relative.name), "Canary must use one unique direct child of the fixed Flink runtime-canary root"
    for node in (directory, *directory.parents):
        if node == ROOT.parent:
            break
        assert not node.is_symlink(), "Canary paths may not contain symlinks"
    return directory


def canonical_record(directory, report, report_sha256=None, failure_type=None):
    directory = canary_directory(directory)
    record = json.loads(json.dumps(report))
    record.update(schema="flink-native-canary-canonical-v2", task="flink-query", directory=str(directory),
        report_file=str(directory / "REPORT.json") if report_sha256 else None,
        report_sha256=report_sha256, model_calls=report.get("model_calls"), formal_test_run=report.get("formal_test_run", False),
        ready_for_formal_execution=False, formal_execution_or_upload_approved=False)
    positive = report.get("phases", {}).get("positive", {})
    negative = report.get("phases", {}).get("negative", {})
    gates = (
        report.get("passed") is True, report.get("model_calls") == 0,
        report.get("native_controls_passed") is True, report.get("cleanup_passed") is True,
        report.get("resource_gates_passed") is True, report.get("resource_stop_gate_passed") is True,
        report.get("native_stop_and_retention_passed") is True, report.get("protected_inputs_unchanged") is True,
        report.get("positive_phase_preserved_unchanged") is True,
        report.get("formal_test_run", False) is False,
        positive.get("correct_items") == EXPECTED_CORRECT, positive.get("total_items") == EXPECTED_TOTAL,
        positive.get("reward", {}).get("reward") == EXPECTED_REWARD,
        positive.get("tuple_multiset_equal") is True, positive.get("preverify_export", {}).get("jar_present") is True,
        negative.get("failure_class") == "candidate_compile_error", negative.get("native_verifier_error", "missing") is None,
        negative.get("reward", {}).get("reward") == 0.0,
        negative.get("preverify_export", {}).get("jar_present") is False,
        isinstance(report_sha256, str) and bool(re.fullmatch(r"[0-9a-f]{64}", report_sha256)), failure_type is None,
    )
    record["passed"] = all(gates)
    if failure_type:
        record["execution_exception_type"] = failure_type
    record["canonical_published_at"] = now()
    return record


def atomic_canonical_write(record):
    """Runtime-only canonical update, never called by --prepare or offline tests."""
    target = BATCH / "RUNTIME_CANARY_flink-query.json"
    descriptor, temporary = tempfile.mkstemp(prefix=".flink-canary-", suffix=".json", dir=BATCH)
    temporary = Path(temporary)
    try:
        with os.fdopen(descriptor, "w") as stream:
            json.dump(record, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def matrix():
    plan = json.loads((BATCH / "plan.json").read_text())
    rows = plan["tasks"]["flink-query"]["slots"]
    assert len(rows) == 9
    assert {(r["split"], r["trial"]) for r in rows} == {(g, t) for g in ("scale", "stages", "combined") for t in (1, 2, 3)}
    for row in rows:
        task = Path(row["task_path"])
        actual = {p.relative_to(task).as_posix(): sha(p) for p in task.rglob("*") if p.is_file()}
        assert actual == row["prepared_sha256"], "Prepared task file set/bytes changed"
    return rows


def fixture_manifest():
    provenance = json.loads((FIXTURE / "PROVENANCE.json").read_text())
    assert provenance["reconstructed_not_archived"] is True
    assert provenance["not_an_original_exported_workspace"] is True
    for relative, record in provenance["files"].items():
        path = FIXTURE / relative
        assert path.resolve().is_relative_to(FIXTURE.resolve()) and not path.is_symlink()
        assert sha(path) == record["sha256"] and path.stat().st_size == record["bytes"]
    assert len(list((FIXTURE / "workspace/src").rglob("*.java"))) == 4
    return provenance


def input_snapshot():
    rows = matrix()
    provenance = fixture_manifest()
    files = {name: sha(ROOT / name) for name in PROTECTED}
    files[str((FIXTURE / "PROVENANCE.json").relative_to(ROOT))] = sha(FIXTURE / "PROVENANCE.json")
    for relative in provenance["files"]:
        path = FIXTURE / relative
        files[str(path.relative_to(ROOT))] = sha(path)
    frozen = BATCH / "frozen/flink-query"
    frozen_files = [p for p in frozen.rglob("*") if p.is_file()]
    assert frozen_files, "Missing frozen bundle provenance"
    files.update({str(p.relative_to(ROOT)): sha(p) for p in frozen_files})
    return {"protected_sha256": files, "slot_manifests": rows}


def tuple_multiset(path):
    paths = sorted(p for p in path.rglob("*") if p.is_file() and not p.name.startswith((".", "_"))) if path.is_dir() else [path]
    assert paths and all(p.is_file() for p in paths), "Missing actual prediction"
    counter = Counter()
    for p in paths:
        for line in p.read_text(encoding="utf-8", errors="strict").splitlines():
            if not line.strip():
                continue
            found = TUPLE.fullmatch(line.strip())
            assert found is not None, "Invalid actual tuple; do not hide a malformed output"
            counter[(found[1], int(found[2]))] += 1
    assert counter, "Empty prediction is not a positive runtime control"
    return counter


def multiset_digest(counter):
    value = [[job, count, multiplicity] for (job, count), multiplicity in sorted(counter.items())]
    return hashlib.sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


def positive_gate(rewards, error, accuracy, actual, historical):
    assert error is None, "Native verifier crashed; score is not a valid control"
    assert rewards and abs(float(rewards["reward"]) - EXPECTED_REWARD) <= 1e-12
    assert all(abs(float(accuracy[k]) - EXPECTED_REWARD) <= 1e-12 for k in ("score", "accuracy", "reward"))
    assert accuracy["metric"] == "job_decision_accuracy" and accuracy["scoring_version"] == "item-accuracy-v2"
    assert accuracy["correct_items"] == EXPECTED_CORRECT and accuracy["total_items"] == EXPECTED_TOTAL
    assert accuracy["correct_jobs"] == 1284 and accuracy["total_jobs"] == 1288
    assert accuracy["correct_negative_jobs"] == 633 and accuracy["negative_jobs"] == 1360
    assert accuracy["extra_error_items"] == 0 and not accuracy["task_passed"] and not accuracy["strict_success"]
    assert not accuracy.get("failure_class")
    current, prior = tuple_multiset(actual), tuple_multiset(historical)
    assert current == prior, "Reconstruction/native runtime did not reproduce historical actual multiset; stop without tuning Java"
    return {"reward": rewards, "correct_items": EXPECTED_CORRECT, "total_items": EXPECTED_TOTAL,
            "tuple_multiset_equal": True, "tuple_count": sum(current.values()),
            "tuple_multiset_sha256": multiset_digest(current), "task_pass_expected_false": True}


def negative_gate(rewards, error, accuracy, ctrf, stdout, stderr):
    assert error is None, "A grader crash is not a scored candidate compile failure"
    assert rewards and float(rewards["reward"]) == 0.0
    assert accuracy["score"] == 0 and accuracy["accuracy"] == 0
    assert accuracy.get("failure_class") == "candidate_compile_error"
    tests = ctrf["results"]["tests"]
    assert tests == [{"name": "candidate_compilation", "status": "failed"}]
    assert "COMPILATION ERROR" in stdout + stderr or "Compilation failure" in stdout + stderr
    return {"reward": rewards, "failure_class": "candidate_compile_error", "native_verifier_error": None}


def inspect_export(path, expected_files, require_jar):
    hashes = {}
    with tarfile.open(path, "r:gz") as archive:
        for member in archive.getmembers():
            relative = PurePosixPath(member.name)
            assert not relative.is_absolute() and ".." not in relative.parts
            assert not member.issym() and not member.islnk(), "Canary export may not contain links"
            clean = relative.as_posix().removeprefix("./")
            assert not set(relative.parts).intersection({"data", ".agents", ".openhands", ".git", ".env"})
            assert member.isfile() or member.isdir(), "Unexpected tar member type"
            if member.isfile():
                stream = archive.extractfile(member)
                digest = hashlib.sha256()
                while data := stream.read(1024 * 1024):
                    digest.update(data)
                hashes[clean] = digest.hexdigest()
    for relative, expected in expected_files.items():
        assert hashes.get(relative) == expected, "Preverify tar source/POM mismatch"
    assert {name for name in hashes if name.endswith(".java")} == {name for name in expected_files if name.endswith(".java")}
    assert (JAR in hashes) is require_jar
    if not require_jar:
        assert not any(name.startswith("target/") for name in hashes), "Stale positive target leaked into negative control"
    return {"sha256": sha(path), "file_sha256": hashes, "jar_present": require_jar,
            "archive_paths_and_exclusions_passed": True}


def prepare(directory):
    os.umask(0o077)
    directory = canary_directory(directory)
    assert not directory.exists(), "Prepare a new canary directory; never replace previous evidence"
    snapshot = input_snapshot()
    import yaml
    slot = next(x for x in snapshot["slot_manifests"] if x["split"] == "scale" and x["trial"] == 1)
    task = Path(slot["task_path"])
    cfg = yaml.safe_load((task / "task.md").read_text().split("---", 2)[1])
    assert cfg["environment"]["cpus"] == 4 and cfg["environment"]["memory_mb"] == 4096
    assert cfg["verifier"]["timeout_sec"] == 600 and cfg["agent"]["timeout_sec"] == 1800
    docker = (task / "environment/Dockerfile").read_text()
    assert "flink-1.20.3-bin-scala_2.12.tgz" in docker and "sha512sum -c" in docker
    pom = (task / "environment/workspace/pom.xml").read_text()
    assert "<flink.version>1.18.0</flink.version>" in pom
    plan = {"schema": "flink-native-control-v1", "created_at": now(), "script_sha256": sha(__file__),
            "canary_directory": str(directory), "canonical_report_path": str(BATCH / "RUNTIME_CANARY_flink-query.json"),
            "execution_helper": str(Path(__file__).resolve()), "execution_helper_sha256": sha(__file__),
            "runtime_checker_role": "referenced approved original runtime checker; independent full-native helper executes this canary",
            "model_calls": 0, "formal_slots_consumed": 0, "ready_for_formal_execution": False,
            "task": "flink-query", "split": "scale", "slot_source": slot,
            "input_snapshot": snapshot, "reconstructed_not_archived": True,
            "historical_jar_available": False, "expected_positive": {"correct": EXPECTED_CORRECT, "total": EXPECTED_TOTAL, "reward": EXPECTED_REWARD},
            "native_caps": {"cpu": 4, "memory_mb": 4096, "verifier_seconds": 600, "native_maven_seconds": 480, "native_flink_seconds_max": 300},
            "toolchain": {"platform": "linux/amd64", "java": "17", "flink_distribution": "1.20.3", "pom_flink_libraries": "1.18.0"},
            "image_policy": "Unchanged prepared Dockerfile/build inputs; record actual immutable built imageID+layers/architecture and require sameID for positive and negative in one sandbox. Historical immutable imageID is not available here; do not claim historical binary/image equality.",
            "phase_order": ["native setup/start/oracle user", "live resources/input hashes", "agent offline synthetic compile", "upload exact reconstructed source", "agent real offline candidate compile", "positive full native verify/multiset/export", "clear target and invalidate Java", "negative full native verify/export", "quiesced sampler/final live probe/native stop"],
            "prohibitions": ["No model/prompt/optimizer/heldout selection", "No scorer/POM/Dockerfile/caps edits", "No historical prediction upload to sandbox", "No claimed archived JAR", "No fixture correction to make control score pass"],
            "requires": "reserves full audit/upload closure, then root fresh task-runtime approval and independent helper review"}
    directory.mkdir(parents=True)
    shutil.copy2(Path(__file__).resolve(), directory / "EXECUTION_HELPER_SOURCE.py")
    assert sha(directory / "EXECUTION_HELPER_SOURCE.py") == plan["script_sha256"]
    save(directory / "PLAN.json", plan)
    save(directory / "AGENT_PREFLIGHT.json", {"requirements_review_complete": True,
        "independent_code_review_complete": False, "reserves_delivery_closed": False,
        "per_task_runtime_execution_approved": False, "run_start_approved": False,
        "reviewed_script_sha256": plan["script_sha256"], "reviewed_plan_sha256": sha(directory / "PLAN.json"),
        "formal_execution_or_upload_approved": False})
    print(json.dumps({"prepared": True, "directory": str(directory), "model_calls": 0,
                      "script_sha256": plan["script_sha256"], "plan_sha256": sha(directory / "PLAN.json")}))


async def run_native(directory):
    os.umask(0o077)
    directory = canary_directory(directory)
    plan = json.loads((directory / "PLAN.json").read_text())
    approval = json.loads((directory / "AGENT_PREFLIGHT.json").read_text())
    assert all(approval[k] is True for k in ("independent_code_review_complete", "reserves_delivery_closed", "per_task_runtime_execution_approved", "run_start_approved"))
    assert approval["reviewed_script_sha256"] == plan["script_sha256"] == sha(__file__)
    assert approval["reviewed_plan_sha256"] == sha(directory / "PLAN.json")
    assert plan["canary_directory"] == str(directory)
    assert plan["canonical_report_path"] == str(BATCH / "RUNTIME_CANARY_flink-query.json")
    assert plan["execution_helper_sha256"] == sha(directory / "EXECUTION_HELPER_SOURCE.py") == sha(__file__)
    assert not any((directory / name).exists() for name in ("RUN_STARTED.json", "REPORT.json", "RUN_FAILURE.json")), "Never repeat or overwrite a previous canary attempt"
    previous = BATCH / "RUNTIME_CANARY_flink-query.json"
    previous_bytes = None
    previous_backup_saved = False
    try:
        if previous.exists():
            previous_bytes = previous.read_bytes()
        # Do not depend on RUN_STARTED or history persistence succeeding.
        # Any exception from this initialization is inside the false guard.
        atomic_canonical_write(canonical_record(directory, {"passed": False, "model_calls": 0,
            "state": "native_canary_started_pending", "execution_helper_sha256": plan["script_sha256"]}))
        save(directory / "RUN_STARTED.json", {"started_at": now(), "model_calls": 0, "formal_test_run": False,
             "execution_helper_sha256": plan["script_sha256"], "directory": str(directory)})
        if previous_bytes is not None:
            save_original_bytes(directory / "PREVIOUS_CANONICAL_CANARY.json", previous_bytes)
            previous_backup_saved = True
        assert input_snapshot() == plan["input_snapshot"], "Prepared input/source snapshot changed before native setup"
        report = await execute_native(directory, plan)
        record = canonical_record(directory, report, sha(directory / "REPORT.json"))
        atomic_canonical_write(record)
        assert record["passed"], "Canonical native proof incomplete; no stale pass retained"
    except BaseException as exc:
        persistence_errors = {}
        if previous_bytes is not None and not previous_backup_saved:
            try:
                save_original_bytes(directory / "PREVIOUS_CANONICAL_CANARY.recovery.json", previous_bytes)
            except BaseException as history_error:
                persistence_errors["previous_canonical_recovery"] = type(history_error).__name__
        report_path = directory / "REPORT.json"
        report = {"passed": False, "model_calls": 0, "formal_test_run": False,
            "task": "flink-query", "directory": str(directory), "error_type": type(exc).__name__,
            "execution_helper_sha256": plan["script_sha256"], "reconstructed_not_archived": True}
        report_sha = None
        try:
            if report_path.exists():
                original_report = json.loads(report_path.read_text())
                assert isinstance(original_report, dict), "Original native REPORT must remain a JSON object"
                report = original_report  # Preserve original native REPORT bytes.
            else:
                save(report_path, report)
            report_sha = sha(report_path)
        except BaseException as report_error:
            persistence_errors["report"] = type(report_error).__name__
        try:
            save(directory / "RUN_FAILURE.json", {"error_type": type(exc).__name__, "at": now(), "model_calls": 0,
                 "failure_artifact_errors": persistence_errors})
        except BaseException as marker_error:
            persistence_errors["failure_marker"] = type(marker_error).__name__
        # REPORT/history/marker failures cannot prevent publishing false.
        # If the canonical filesystem itself is unwritable this raises a hard
        # error; it never returns success or creates any ready approval.
        failed = canonical_record(directory, report, report_sha, type(exc).__name__)
        failed["failure_artifact_errors"] = persistence_errors
        atomic_canonical_write(failed)
        raise
    print(json.dumps({"native_canary_passed": True, "directory": str(directory), "model_calls": 0,
                      "canonical_report": str(BATCH / "RUNTIME_CANARY_flink-query.json"), "formal_execution_approved": False}))


async def execute_native(directory, plan):
    # Only this explicitly approved runtime path imports native Docker helpers.
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    os.environ["DOCKER_DEFAULT_PLATFORM"] = "linux/amd64"
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "skill-repair-benchmark/src"))
    from benchflow.rollout import Rollout, RolloutConfig
    from benchflow.contracts import default_rollout_planes
    from scripts.run_generalization_xhigh import EvidencePlanes
    from scripts.generalization_resources import ResourceRecorder, command, resource_gates_passed
    assert not command(["docker", "ps", "-q"]).split(), "Another running container competes with canary"
    assert shutil.disk_usage(directory).free >= 10 * 1024**3
    label = "nonmodel-flink-full-" + uuid.uuid4().hex[:12]
    task = directory / "tasks/flink-query"
    shutil.copytree(Path(plan["slot_source"]["task_path"]), task)
    compose = task / "environment/docker-compose.yaml"
    text = compose.read_text()
    assert text.count("xhigh-flink-query-scale-r01") == 1
    compose.write_text(text.replace("xhigh-flink-query-scale-r01", label))
    recorder = ResourceRecorder(directory, label, workspace="/app/workspace")
    planes = EvidencePlanes(default_rollout_planes(), "flink-query", directory, recorder)
    config = RolloutConfig.from_legacy(task_path=task, agent="oracle", model=None, environment="docker",
          sandbox_user="agent", skill_mode="no-skill", usage_tracking="off", job_name="nonmodel-flink-full-canary",
          rollout_name=label, jobs_dir=directory / "jobs")
    config.planes = planes
    rollout = Rollout(config)
    report = {"model_calls": 0, "formal_test_run": False, "ready_for_formal_execution": False,
              "task": "flink-query", "directory": str(directory),
              "execution_helper": plan["execution_helper"], "execution_helper_sha256": plan["script_sha256"],
              "check_script_sha256": plan["script_sha256"], "check_script_role": "executed independent full-native helper",
              "referenced_runtime_checker_sha256": plan["input_snapshot"]["protected_sha256"]["scripts/check_generalization_xhigh_runtime.py"],
              "referenced_runtime_checker_executed": False,
              "controller_sha256": plan["input_snapshot"]["protected_sha256"]["scripts/run_generalization_xhigh.py"],
              "resource_collector_sha256": plan["input_snapshot"]["protected_sha256"]["scripts/generalization_resources.py"],
              "reconstructed_not_archived": True, "new_canary_build_not_historical_jar": True, "phases": {}}
    recorder.start()

    async def execute(command_text, name, out, user="root", timeout=180):
        began = time.monotonic()
        result = await rollout._env.exec(command_text, user=user, timeout_sec=timeout)
        stdout_was_none, stderr_was_none = result.stdout is None, result.stderr is None
        assert result.stdout is None or isinstance(result.stdout, str), "Invalid native stdout type"
        assert result.stderr is None or isinstance(result.stderr, str), "Invalid native stderr type"
        # Native ExecResult permits None for an absent stream. Preserve that
        # fact in metadata, and represent its empty bytes in the log files.
        result.stdout = "" if stdout_was_none else result.stdout
        result.stderr = "" if stderr_was_none else result.stderr
        (out / (name + ".stdout")).write_text(result.stdout)
        (out / (name + ".stderr")).write_text(result.stderr)
        save(out / (name + ".meta.json"), {"return_code": result.return_code, "elapsed_seconds": time.monotonic() - began, "user": user, "timeout_sec": timeout,
             "stdout_was_none": stdout_was_none, "stderr_was_none": stderr_was_none})
        assert result.return_code == 0, name + " failed; original logs preserved"
        return result

    async def hashes(paths, name, out):
        code = "import json,hashlib; from pathlib import Path; paths=" + repr(paths) + "; print(json.dumps({p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths}))"
        result = await execute("python3 -c " + shlex.quote(code), name, out)
        return json.loads(result.stdout)

    try:
        began = time.monotonic()
        await rollout.setup()
        assert rollout._task.config.environment.cpus == 4 and rollout._task.config.environment.memory_mb == 4096
        assert rollout._task.config.verifier.timeout_sec == 600
        await rollout.start()
        await rollout.install_agent()  # oracle branch: user/lockdown only, never a model/ACP agent.
        report["native_setup_seconds"] = time.monotonic() - began
        sample = await asyncio.to_thread(recorder.sample)
        assert sample["probe_complete"] is True
        running = [c for c in sample["containers"] if c["state"].get("Running")]
        assert len(running) == 1
        cid = running[0]["id"]
        assert running[0]["memory_limit"] == 4096 * 1024**2 and running[0]["nano_cpus"] == 4 * 10**9
        image_id = json.loads(command(["docker", "inspect", "--format", "{{json .Image}}", cid]))
        image = json.loads(command(["docker", "image", "inspect", "--format", '{"id":{{json .Id}},"architecture":{{json .Architecture}},"os":{{json .Os}},"layers":{{json .RootFS.Layers}}}', image_id]))
        assert image["architecture"] == "amd64" and image["os"] == "linux"
        report["image"] = image
        report["container_id"] = cid
        workspace_expected = {"/app/workspace/" + p.removeprefix("environment/workspace/"): h for p, h in plan["slot_source"]["core_sha256"].items() if p.startswith("environment/workspace/")}
        assert await hashes(list(workspace_expected), "input_hashes", directory) == workspace_expected
        data_expected = {p: h for p, h in workspace_expected.items() if "/data/" in p}
        versions = await execute("uname -m; java -version; mvn -version; flink --version", "toolchain", directory, user="agent")
        assert "x86_64" in versions.stdout and "1.20.3" in versions.stdout and "17." in versions.stdout + versions.stderr
        probe = """set -eu
work=$(mktemp -d /tmp/flink-dependency-control.XXXXXX)
trap 'rm -rf "$work"' EXIT
cp /app/workspace/pom.xml "$work/pom.xml"
mkdir -p "$work/src/main/java"
printf '%s\n' 'public class DependencyProbe {}' > "$work/src/main/java/DependencyProbe.java"
cd "$work"
mvn --offline --batch-mode --no-transfer-progress clean package -q
test -n "$(find target -name '*.jar' -print -quit)"
"""
        await execute(probe, "agent_offline_synthetic_dependencies", directory, user="agent", timeout=480)
        fixture = fixture_manifest()
        expected = {p.removeprefix("workspace/"): row["sha256"] for p, row in fixture["files"].items() if p.startswith("workspace/")}
        for relative in expected:
            destination = "/app/workspace/" + relative
            await execute("mkdir -p " + shlex.quote(str(PurePosixPath(destination).parent)), "mkdir_" + hashlib.sha256(relative.encode()).hexdigest()[:8], directory)
            await rollout._env.upload_file(FIXTURE / "workspace" / relative, destination)
        actual_source = await hashes(["/app/workspace/" + p for p in expected], "reconstructed_source_hashes", directory)
        assert actual_source == {"/app/workspace/" + p: h for p, h in expected.items()}
        positive = directory / "positive_reconstructed_prediction"
        positive.mkdir()
        await execute("cd /app/workspace && mvn --offline --batch-mode --no-transfer-progress clean package -q && test -f " + JAR + " && jar tf " + JAR, "candidate_build", positive, user="agent", timeout=480)
        for relative, expected_hash in expected.items():
            destination = positive / "preverify-workspace" / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            await rollout._env.download_file("/app/workspace/" + relative, destination)
            assert sha(destination) == expected_hash
        await rollout._env.download_file("/app/workspace/" + JAR, positive / "preverify-new-canary.jar")
        with zipfile.ZipFile(positive / "preverify-new-canary.jar") as archive:
            for name in ("clusterdata/query/LongestSessionPerJob.class", "clusterdata/datatypes/TaskEvent.class", "clusterdata/datatypes/JobEvent.class", "clusterdata/utils/AppBase.class"):
                assert name in archive.namelist()
        planes.out = positive
        verify_started = time.monotonic()
        rewards = await rollout.verify()
        save(positive / "NATIVE_VERIFY_RETURN.json", {"rewards": rewards, "verifier_error": rollout._verifier_error,
             "elapsed_seconds": time.monotonic() - verify_started, "framework_timing": rollout._timing})
        shutil.copytree(rollout._rollout_paths.verifier_dir, positive / "verifier")
        assert not (positive / "verifier/evaluation_error.json").exists()
        accuracy = json.loads((positive / "verifier/accuracy.json").read_text())
        report["phases"]["positive"] = positive_gate(rewards, rollout._verifier_error, accuracy, positive / "verifier/actual-flink.txt", FIXTURE / "historical-actual-flink.txt")
        report["phases"]["positive"]["preverify_export"] = inspect_export(positive / "actual-output.tar.gz", expected, True)
        assert report["phases"]["positive"]["preverify_export"]["file_sha256"][JAR] == sha(positive / "preverify-new-canary.jar")
        await rollout._env.download_file("/app/workspace/" + JAR, positive / "native-verifier-built.jar")
        report["phases"]["positive"]["new_jar_provenance"] = {
            "preverify": {"sha256": sha(positive / "preverify-new-canary.jar"), "producer": "new agent-UID offline Maven compile of reconstructed source"},
            "postverify": {"sha256": sha(positive / "native-verifier-built.jar"), "producer": "new native verifier Maven clean package"},
            "historical_jar_archived": False,
        }
        assert await hashes(list(data_expected), "data_hashes_after_positive", positive) == data_expected
        remote_verifier = {"/verifier/" + p.name: sha(p) for p in (task / "verifier").iterdir() if p.is_file()}
        assert await hashes(list(remote_verifier), "native_verifier_hashes", positive) == remote_verifier
        save(positive / "PHASE_PASSED.json", report["phases"]["positive"])
        positive_files = {p.relative_to(positive).as_posix(): sha(p) for p in positive.rglob("*") if p.is_file()}
        negative = directory / "negative_candidate_compile_error"
        negative.mkdir()
        invalid = (FIXTURE / "workspace" / JAVA).read_bytes() + NEGATIVE_SUFFIX
        (negative / "invalid-LongestSessionPerJob.java").write_bytes(invalid)
        await execute("rm -rf /app/workspace/target && test ! -e /app/workspace/target", "clear_positive_target", negative)
        await rollout._env.upload_file(negative / "invalid-LongestSessionPerJob.java", "/app/workspace/" + JAVA)
        negative_expected = {**expected, JAVA: hashlib.sha256(invalid).hexdigest()}
        assert (await hashes(["/app/workspace/" + JAVA], "negative_source_hash", negative))["/app/workspace/" + JAVA] == negative_expected[JAVA]
        planes.out = negative
        verify_started = time.monotonic()
        rewards = await rollout.verify()
        save(negative / "NATIVE_VERIFY_RETURN.json", {"rewards": rewards, "verifier_error": rollout._verifier_error,
             "elapsed_seconds": time.monotonic() - verify_started, "framework_timing": rollout._timing})
        shutil.copytree(rollout._rollout_paths.verifier_dir, negative / "verifier")
        accuracy = json.loads((negative / "verifier/accuracy.json").read_text())
        ctrf = json.loads((negative / "verifier/ctrf.json").read_text())
        stdout = (negative / "verifier/maven.stdout").read_text()
        stderr = (negative / "verifier/maven.stderr").read_text()
        report["phases"]["negative"] = negative_gate(rewards, rollout._verifier_error, accuracy, ctrf, stdout, stderr)
        report["phases"]["negative"]["preverify_export"] = inspect_export(negative / "actual-output.tar.gz", negative_expected, False)
        assert not (negative / "verifier/evaluation_error.json").exists()
        assert not (negative / "verifier/actual-flink.txt").exists(), "Stale actual leaked into negative phase"
        assert await hashes(list(data_expected), "data_hashes_after_negative", negative) == data_expected
        assert json.loads(command(["docker", "inspect", "--format", "{{json .Image}}", cid])) == image_id
        save(negative / "PHASE_PASSED.json", report["phases"]["negative"])
        assert {p.relative_to(positive).as_posix(): sha(p) for p in positive.rglob("*") if p.is_file()} == positive_files
        report["positive_phase_preserved_unchanged"] = True
        report["native_controls_passed"] = True
    except BaseException as exc:
        report.update(native_controls_passed=False, error_type=type(exc).__name__)
        raise
    finally:
        try:
            await rollout.cleanup()  # Original KeptSandbox quiesces and samples before native stop.
            report["cleanup_passed"] = True
        except BaseException as exc:
            report.update(cleanup_passed=False, cleanup_error_type=type(exc).__name__)
            raise
        finally:
            try:
                recorder.stop()
            except BaseException as exc:
                report["resource_collector_stop_error_type"] = type(exc).__name__
            resource_path = directory / "resource_summary.json"
            summary = json.loads(resource_path.read_text()) if resource_path.exists() else {}
            stopped_path = directory / "RESOURCE_STOP.json"
            stopped = json.loads(stopped_path.read_text()) if stopped_path.exists() else {}
            report["resources"] = summary
            report["resource_gates_passed"] = resource_gates_passed(summary)
            report["resource_stop_gate_passed"] = bool(stopped.get("background_thread_stopped_before_container_stop") and stopped.get("final_live_probe_complete") and stopped.get("final_live_containers") == 1)
            try:
                report["protected_inputs_unchanged"] = input_snapshot() == plan["input_snapshot"]
            except BaseException as exc:
                report["protected_inputs_unchanged"] = False
                report["protected_input_check_error_type"] = type(exc).__name__
            try:
                if report.get("container_id"):
                    state = json.loads(command(["docker", "inspect", "--format", '{"running":{{json .State.Running}},"oom_killed":{{json .State.OOMKilled}},"status":{{json .State.Status}},"exit_code":{{json .State.ExitCode}},"image":{{json .Image}}}', report["container_id"]]))
                    report["stopped_retained_container"] = state
                    report["native_stop_and_retention_passed"] = bool(not state["running"] and not state["oom_killed"] and state["status"] == "exited" and state["image"] == report["image"]["id"])
            except BaseException as exc:
                report["native_stop_and_retention_passed"] = False
                report["post_stop_inspect_error_type"] = type(exc).__name__
            report["passed"] = bool(report.get("native_controls_passed") and report.get("cleanup_passed") and not report.get("resource_collector_stop_error_type") and report["resource_gates_passed"] and report["resource_stop_gate_passed"] and report["protected_inputs_unchanged"] and report.get("native_stop_and_retention_passed"))
            report["ended_at"] = now()
            save(directory / "REPORT.json", report)
            save(directory / "ARTIFACT_MANIFEST.json", {p.relative_to(directory).as_posix(): sha(p) for p in directory.rglob("*") if p.is_file() and p.name != "ARTIFACT_MANIFEST.json"})
    assert report["passed"], "Native canary failed; formal readiness remains false"
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument("--run-approved", action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare(args.directory)
    else:
        asyncio.run(run_native(args.directory))
