"""Offline compatibility certificate for the *existing* reserves non-model canary.

Never imports the controller/checker, loads credentials, invokes Docker, or calls
an API. A certificate permits reuse of canary evidence, not formal execution.
The historical controller identity remains distinct from the validation source.
"""
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / "experiments/gpt52-generalization-xhigh-20261219"
EXECUTION_SHA = "4e8eef16ed8f9185bb26e2650f60a2c2b8c589f0255f9a2114ef30c38627c69e"
CANARY_SHA = "1d2cbbaee508ed996529644097162dc4662622ab3d855f95d9e72f212c79cf6e"
CHECKER_SHA = "28659b5bdc123a49dc5528ad725f92222c24d12199d077b8d341f0747c76baa4"
RESOURCES_SHA = "6bf98f52530388c5dc74a1e90aad22516a44316ec845a67f0f737f079f337237"
PROVIDER_RUNTIME_SHA = "7177a2a41ea1d805e2dff4497448bc9141b722254ee4baf6a77e928c32a6308d"
PRIOR_REVIEW_SHA = "d55528267f2eb726b6682027f2f34f3cc9ab4abade50a9967f635a97ac0af34f"
UNCHANGED_DEFINITIONS = ("taskpath", "KeptSandbox", "EvidencePlanes")
UNCHANGED_CONSTANTS = ("ROOT", "OLD", "BATCH")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def top_level_ast(path):
    definitions, constants = {}, {}
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            definitions[node.name] = ast.dump(node, include_attributes=False)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    constants[target.id] = ast.dump(node.value, include_attributes=False)
    return definitions, constants


def compare_canary_ast(original, current):
    before, old_constants = top_level_ast(original)
    after, constants = top_level_ast(current)
    for name in UNCHANGED_DEFINITIONS:
        assert before[name] == after[name], f"Canary native definition changed: {name}"
    for name in UNCHANGED_CONSTANTS:
        assert old_constants[name] == constants[name], f"Canary path constant changed: {name}"
    return {name: hashlib.sha256(before[name].encode()).hexdigest()
            for name in UNCHANGED_DEFINITIONS}


def verify_file_map(directory, mapping):
    for rel, digest in mapping.items():
        path = directory / rel
        assert not path.is_symlink() and path.is_file(), f"Missing or symlink: {rel}"
        assert sha(path) == digest, f"Source SHA mismatch: {rel}"


def verify_report(report):
    assert report["model_calls"] == 0 and report["formal_test_run"] is False
    assert report["controller_sha256"] == EXECUTION_SHA
    assert report["check_script_sha256"] == CHECKER_SHA
    assert report["resource_collector_sha256"] == RESOURCES_SHA
    assert report["passed"] and report["native_lifecycle_passed"]
    assert report["positive_existing_prediction"]["native_reward"]["reward"] == 1.0
    assert report["negative_no_prediction"]["native_reward"]["reward"] == 0.0
    for phase in ("positive_existing_prediction", "negative_no_prediction"):
        assert report[phase]["native_verifier_error"] is None
        assert report[phase]["actual_output_export_passed"] is True
    assert report["source_prediction_unchanged"] is True
    resource = report["resources"]
    assert resource["resource_gates_passed"] and resource["running_samples"] == 8
    assert resource["probe_errors"] == resource["incomplete_running_samples"] == 0
    assert not resource["oom_killed_observed"] and not resource["cgroup_oom_observed"]
    stopped = report["resource_sampler_stop"]
    assert report["resource_stop_gate_passed"]
    assert stopped["background_thread_stopped_before_container_stop"]
    assert stopped["final_live_probe_complete"] and stopped["final_live_containers"] == 1


def certificate(controller):
    snapshot = BATCH / "startup_checks/before-proxy-alias-validator-fix"
    executed_controller = snapshot / "run_generalization_xhigh.py"
    assert sha(executed_controller) == EXECUTION_SHA
    original_report = snapshot / "RUNTIME_CANARY_reserves-at-risk-calc.json"
    canonical_report = BATCH / "RUNTIME_CANARY_reserves-at-risk-calc.json"
    assert sha(original_report) == sha(canonical_report) == CANARY_SHA
    report = load(original_report)
    verify_report(report)
    checker = ROOT / "scripts/check_generalization_xhigh_runtime.py"
    resources = ROOT / "scripts/generalization_resources.py"
    assert sha(checker) == CHECKER_SHA and sha(resources) == RESOURCES_SHA
    native_runtime = ROOT / "skill-repair-benchmark/src/benchflow/providers/litellm_runtime.py"
    assert sha(native_runtime) == PROVIDER_RUNTIME_SHA
    prior_review = BATCH / "startup_checks/CONTROLLER_ALIAS_REVALIDATION_FINAL_INDEPENDENT_REVIEW.json"
    assert sha(prior_review) == PRIOR_REVIEW_SHA and load(prior_review)["canary_reusable"]
    ast_hashes = compare_canary_ast(executed_controller, controller)
    directory = Path(report["directory"])
    assert directory.resolve().is_relative_to((BATCH / "runtime_canaries").resolve())
    assert sha(directory / "report.json") == CANARY_SHA
    original_plan_file = snapshot / "plan.json"
    original_plan = load(original_plan_file)
    current_plan_file = BATCH / "plan.json"
    current_plan = load(current_plan_file)
    original_task = original_plan["tasks"]["reserves-at-risk-calc"]
    current_task = current_plan["tasks"]["reserves-at-risk-calc"]
    old_slot = next(s for s in original_task["slots"] if s["split"] == "group_01" and s["trial"] == 1)
    slot = next(s for s in current_task["slots"] if s["split"] == "group_01" and s["trial"] == 1)
    assert slot == old_slot, "Canary source slot must remain untouched"
    task = Path(slot["task_path"])
    verify_file_map(task, slot["prepared_sha256"])
    verify_file_map(task, slot["core_sha256"])
    copied = directory / "tasks/reserves-at-risk-calc"
    verify_file_map(copied, slot["core_sha256"])
    for rel, digest in slot["prepared_sha256"].items():
        if rel == "environment/docker-compose.yaml":
            expected = (task / rel).read_text().replace(slot["label"], directory.name)
            assert (copied / rel).read_text() == expected, "Unexpected canary compose difference"
        else:
            assert sha(copied / rel) == digest, f"Canary prepared file changed: {rel}"
    for phase, reward in (("positive_existing_prediction", 1.0), ("negative_no_prediction", 0.0)):
        path = directory / phase
        export = load(path / "OUTPUT_EXPORT.json")
        assert export["passed"] and sha(path / "actual-output.tar.gz") == export["sha256"]
        assert (path / "actual-output.tar.gz").stat().st_size == export["bytes"]
        # Native published aggregate fields only; never open hidden oracle answers.
        assert float((path / "verifier/reward.txt").read_text()) == reward
        assert load(path / "verifier/accuracy.json")["accuracy"] == reward
    assert load(directory / "resource_summary.json") == report["resources"]
    assert load(directory / "RESOURCE_STOP.json") == report["resource_sampler_stop"]
    files = {p.relative_to(directory).as_posix(): sha(p)
             for p in sorted(directory.rglob("*")) if p.is_file()}
    assert not any(p.is_symlink() for p in directory.rglob("*"))
    return {
        "schema": "existing-reserves-nonmodel-canary-compatibility-certificate-v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "canary_reusable": True, "formal_execution_approved": False,
        "task": "reserves-at-risk-calc", "new_model_calls": 0,
        "new_docker_or_native_or_canary_runs": 0,
        "execution_controller_sha256": EXECUTION_SHA,
        "validation_controller_sha256": sha(controller),
        "original_report_sha256": CANARY_SHA,
        "checker_sha256": CHECKER_SHA, "resource_collector_sha256": RESOURCES_SHA,
        "native_provider_runtime_sha256": PROVIDER_RUNTIME_SHA,
        "previous_independent_review_sha256": PRIOR_REVIEW_SHA,
        "original_execution_plan_sha256": sha(original_plan_file),
        "current_plan_sha256_at_validation": sha(current_plan_file),
        "script_sha256": sha(Path(__file__)),
        "unchanged_called_controller_definitions_ast_sha256": ast_hashes,
        "unchanged_path_constants": list(UNCHANGED_CONSTANTS),
        "prepared_files_verified": len(slot["prepared_sha256"]),
        "core_files_verified": len(slot["core_sha256"]),
        "canary_directory": str(directory.relative_to(BATCH)),
        "canary_source_files_sha256": files,
        "original_positive_reward": 1.0, "original_negative_reward": 0.0,
        "resource_gates_passed": True, "stop_and_export_gates_passed": True,
        "historical_high_training_frozen_skill_sha256": current_task["frozen_skill_sha256"],
        "frozen_skill_identity_matches_historical_plan": current_task["frozen_skill_sha256"] == original_task["frozen_skill_sha256"],
        "scope": "Original oracle/no-skill setup, installation, compatibility, positive/negative grading, output export and resource stop. No new execution implied.",
        "not_covered": [
            "Host transport headers, provider response/connection reliability or paid-model readiness",
            "InputGate/paid-worker prompt-budget/Skill deployment: these require separate formal preflight",
            "Original no-skill canary did not deploy the frozen Skill",
            "This certificate does not re-establish an archived Docker image identity; prepared image recipe/runtime source and original controls remain the evidence"
        ],
        "native_source_equivalence_basis": "Unchanged checker/resource whole-file SHA and all controller definitions actually called by the no-model canary, unchanged prepared source/core files and historically pinned provider-runtime source; previous independent native compatibility review remains linked.",
        "root_cause_fixed": False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--controller", type=Path, default=ROOT / "scripts/run_generalization_xhigh.py")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = certificate(args.controller)
    assert result["frozen_skill_identity_matches_historical_plan"]
    assert args.output.resolve().is_relative_to((BATCH / "startup_checks").resolve())
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({"canary_reusable": True, "formal_execution_approved": False,
                      "execution_controller_sha256": EXECUTION_SHA,
                      "validation_controller_sha256": result["validation_controller_sha256"],
                      "certificate_sha256": sha(args.output)}))


if __name__ == "__main__":
    main()
