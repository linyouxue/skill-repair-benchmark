"""Explicit fresh-cache control provenance. Never read a runtime cache payload."""

from pathlib import Path, PurePosixPath
import hashlib
import json
import re

A06_ISSUER = "bc2dbd99cd03a3b1ac169062cc1682b100d7b888cf3ba9415c21b18f8a981402"
ISSUER = "65107f3cb92a0e73585ddfc3be0f70ac083f0f454eddd58650aa4df48c901fc1"
SCANNER = "68801acb4278d63f59df6d761d2c02ec964b64e967f71465a8e760254d2f346a"
UTILITY = "185cfeab833cf88bef283e892445d90df9ca68ce8b6d05285ce6cc0a22b4050f"
VALIDATION = "2e7439fbdcbf18a7c9589550f561b77e16c8666afe045b645ba35b5c4661a217"
EXECUTION_PLAN = "9e89ba71c85f95dde58a73320e50f4e43f3d571c5c1905f1a4addc22940714af"
DRIVER = "e3aa0c2ef5e852d8174a38b4a8ee647bdb649801f6ef756c680d0a34901f8918"
CONTROL = "install_canaries/flink-query/cache-validation-20261220-a01"
PREP = "startup_checks/flink-cache-install-control-preparation-20261220"
SCAN = "startup_checks/flink-uv-cache-full-integrity-preparation-20261220"
FAULT = "startup_checks/flink-scale-r03-provider-fault-preparation"
TOP = {
    "REPORT.json",
    "IMPORT_root.json",
    "IMPORT_agent.json",
    "CACHE_BEFORE.json",
    "CACHE_AFTER.json",
    "ARTIFACT_MANIFEST.json",
    "RESOURCE_STOP.json",
    "resources.jsonl",
    "resource_summary.json",
    "CONTROL_COPY_PROVENANCE.json",
}
PROOFS = {
    "INDEPENDENT_TERMINAL_REVIEW.json": "44839bc6fb145bc917212c9a7ce3a01fc92c8991f1a8fb7361d5840b2a567721",
    "SOURCE_HASHES.json": "50a74a386b45db2ecfc8e9b7f7bf5e47489a3a3c18f8876ddbf7432ef7f2969b",
    "EXECUTION_SOURCE_SNAPSHOTS_ADDENDUM.json": "82d02dc9fbe9c5cc185c233eacdc0286ccb1fb8cec38c2de3530064e41a9312c",
    "ROOT_ACTUAL_FRESH_CACHE_CONTROL_ADOPTION.json": "569a0d67f5630c5251c0cd73a31deebe48483b91e53065cfefd5cbadacf39568",
}


def control_public_path(name):
    """31 named metadata/log files; not the45 task files or native config."""
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts:
        return False
    return (
        name in TOP
        or name == "exec-logs/INDEX.json"
        or re.fullmatch(r"exec-logs/exec_00[1-9]\.(stdout|stderr)\.txt", name)
        is not None
        or name
        in {
            "install-only-rollout/agent/FROZEN_AGENT_INSTALL.json",
            "install-only-rollout/agent/install-stdout.txt",
        }
    )


def fresh_cache_publication_evidence(root, batch, plan, env, add):
    """Verify original77 hashes; select only a named safe subset and14 sources."""
    root, batch = Path(root), Path(batch)
    control = batch / CONTROL
    review_root = batch / PREP / "actual-control-a01-independent-review"
    stage = batch / FAULT / "install-cache-a04-recovery"
    target = "metadata/flink-runtime/sse-epoch/fresh-cache-epoch/"

    def safe(path, within=root):
        path = Path(path)
        assert (
            path.is_absolute()
            and ".." not in path.parts
            and path.is_relative_to(within)
        )
        assert path.resolve().is_relative_to(within.resolve())
        assert not any(
            n.is_symlink() for n in (path, *path.parents) if n.is_relative_to(root)
        )
        assert not any(
            n.startswith(".env") or n in {".local", "runtime_uv_caches", "uv_cache"}
            for n in path.parts
        )
        return path

    def sha(path):
        return hashlib.sha256(safe(path).read_bytes()).hexdigest()

    def item(
        path,
        name,
        pin=None,
        role="Fresh independent-cache zero-model installation/control provenance; not a formal trial",
    ):
        return add(
            safe(path),
            target + name,
            pin,
            role,
        )

    proofs = {
        name: item(review_root / name, "actual-control/review/" + name, pin)
        for name, pin in PROOFS.items()
    }
    if not all(proofs.values()):
        return None
    review = proofs["INDEPENDENT_TERMINAL_REVIEW.json"]
    ledger = proofs["SOURCE_HASHES.json"]
    adoption = proofs["ROOT_ACTUAL_FRESH_CACHE_CONTROL_ADOPTION.json"]
    snapshots = proofs["EXECUTION_SOURCE_SNAPSHOTS_ADDENDUM.json"]["snapshots"]
    assert (
        review["review_complete"]
        is review["passed"]
        is review["eligible_for_fresh_cache_environment_evidence"]
        is True
    )
    assert review["blocking_findings"] == [] and review["reviewer_is_author"] is False
    assert (
        review["reviewed_driver_sha256"] == DRIVER
        and review["reviewed_scanner_sha256"] == SCANNER
    )
    assert (
        adoption["root_adopted"] is True
        and adoption["actual77_artifact_set_and_bytes_verified"] is True
    )
    assert (
        adoption["independent_terminal_review_sha256"]
        == PROOFS["INDEPENDENT_TERMINAL_REVIEW.json"]
    )
    assert adoption["actual_source_ledger_sha256"] == PROOFS["SOURCE_HASHES.json"]
    assert (
        adoption["execution_driver_sha256"] == DRIVER
        and adoption["execution_plan_sha256"] == EXECUTION_PLAN
    )
    assert (
        adoption["execution_utility_controller_sha256"] == UTILITY
        and adoption["validation_candidate_controller_sha256"] == VALIDATION
    )
    assert adoption["model_calls"] == 0 and type(adoption["model_calls"]) is int
    mapping = ledger["source_files_sha256"]
    assert (
        ledger["source_file_count"] == len(mapping) == 77
        and ledger["two_complete_hash_snapshots_equal"] is True
    )
    actual = {
        p.relative_to(control).as_posix()
        for p in safe(control).rglob("*")
        if p.is_file()
    }
    assert not any(p.is_symlink() for p in control.rglob("*")) and actual == set(
        mapping
    )
    for rel, digest in mapping.items():
        p = PurePosixPath(rel)
        assert not p.is_absolute() and ".." not in p.parts
        source = safe(control / rel, control)
        assert sha(source) == digest, "Original fresh-control artifact changed"
        if control_public_path(rel):
            item(source, "actual-control/public/" + rel, digest)
    assert sum(control_public_path(rel) for rel in mapping) == 31
    report = json.loads((control / "REPORT.json").read_bytes())
    assert (
        sha(control / "REPORT.json")
        == adoption["actual_control_report_sha256"]
        == review["actual_report_sha256"]
    )
    assert (
        report["passed"]
        is report["exact171_installed"]
        is report["cleanup_passed"]
        is report["protected_unchanged"]
        is True
    )
    assert (
        report["model_calls"] == 0
        and report["connect_prompt_grade_or_oracle_execution"] is False
    )
    assert report["actual_control_plan_sha256"] == EXECUTION_PLAN
    assert report["actual_environment_utility_controller_sha256"] == UTILITY
    assert report["formal_validation_candidate_controller_sha256"] == VALIDATION
    assert (
        report["old_shared_cache_used_or_copied"]
        is report["native_UV_LINK_MODE_changed"]
        is False
    )
    assert (
        report["fresh_cache_record_scan"]["archive_count"]
        == report["fresh_cache_record_scan"]["complete_archives"]
        == 177
    )
    assert report["fresh_cache_record_scan"]["complete"] is True
    expected_sources = {
        (batch / PREP / "run_install_only.py").relative_to(root).as_posix(),
        (
            batch
            / "startup_checks/flink-amd64-install-preparation/entrypoint_import_probe.py"
        )
        .relative_to(root)
        .as_posix(),
        "scripts/gpt52_frozen_agent_install.py",
        "scripts/run_generalization_xhigh.py",
        "scripts/generalization_resources.py",
        "scripts/certify_flink_native_canary.py",
        "scripts/run_generalization_xhigh_sse_candidate.py",
        "scripts/inspect_uv_cache_integrity.py",
        "experiments/stable-runtime-20261219/frozen-agent-install/R1_CONSTRAINTS_CANDIDATE.json",
        "experiments/stable-runtime-20261219/frozen-agent-install/run_install_canary.py",
        (batch / "plan.json").relative_to(root).as_posix(),
        (batch / "RUNTIME_CANARY_flink-query.json").relative_to(root).as_posix(),
        (batch / SCAN / "ROOT_FRESH_CACHE_STRATEGY_ADOPTION.json")
        .relative_to(root)
        .as_posix(),
        (batch / SCAN / "FULL_CACHE_SCAN.json").relative_to(root).as_posix(),
    }
    assert set(snapshots) == expected_sources and len(snapshots) == 14
    for rel, row in snapshots.items():
        assert row["sha256"] == report["protected_sha256_before"][rel]
        source = safe(
            root / row["snapshot_file"], review_root / "execution-source-snapshots"
        )
        assert (
            source.relative_to(review_root / "execution-source-snapshots").as_posix()
            == rel
        )
        item(source, "actual-control/execution-sources/" + rel, row["sha256"])
    assert (
        snapshots[(batch / "plan.json").relative_to(root).as_posix()]["sha256"]
        == EXECUTION_PLAN
    )
    assert snapshots["scripts/run_generalization_xhigh.py"]["sha256"] == UTILITY
    assert snapshots["scripts/inspect_uv_cache_integrity.py"]["sha256"] == SCANNER
    scan_proofs = (
        (
            "FULL_CACHE_SCAN.json",
            "9ee54270e0b5f5d9babf9d7c2300a4c97bc371219a145d214aca99ef41685a1f",
        ),
        (
            "ROOT_FRESH_CACHE_STRATEGY_ADOPTION.json",
            "de0768d89fcc63a72b37c18578cf161b7bdeee5730992b6a5567aec0dd2c9f7e",
        ),
        (
            "ROOT_SCANNER_CODE_ADOPTION.json",
            "ae0a2f7c68f881f2472c899e3c9c73e025feff8ec9b20552da1e819dabf312f5",
        ),
        (
            "scanner-independent-review-final/INDEPENDENT_SCANNER_CODE_REVIEW_FINAL.json",
            "8ed9ababc3e9980e5a169bba0267432eb04bcd802c4b59d34ef337791b409696",
        ),
    )
    for name, pin in scan_proofs:
        item(batch / SCAN / name, "cache-observation-and-policy/" + name, pin)
    item(
        root / "scripts/inspect_uv_cache_integrity.py",
        "source/inspect_uv_cache_integrity.py",
        SCANNER,
    )
    for name in (
        "FRESH_CACHE_EPOCH_FINAL_REQUIREMENTS.json",
        "TASK_CLONE_HASHES.json",
        "ROOT_TERMINAL_FAULT_REVIEW_ADOPTION.json",
    ):
        item(stage / name, "epoch/" + name)
    empty = item(
        stage / "ROOT_SEVEN_FRESH_CACHE_PREPARATION.json",
        "epoch/ROOT_SEVEN_FRESH_CACHE_PREPARATION.json",
        "2a8404745413d66f9f630372ce763de4733db4699b59f5ba8560212294cdb2a0",
    )
    if empty:
        assert (
            empty["candidate_plan_sha256"]
            == "6a3084614924eb436b3363a11e82c9a2dd0626d0336ab1cf6352f2dc3e2b112a"
        )
        assert (
            empty["cache_payload_copied_or_reused"]
            is empty["native_UV_LINK_MODE_changed"]
            is False
        )
        assert empty["unique_host_directories_and_inodes"] == len(empty["caches"]) == 7
        rows = {(x["split"], x["trial"]): x for x in empty["caches"]}
        assert len(rows) == 7
        for slot in plan["fresh_uv_cache_epoch"]["per_slot"]:
            row = rows[(slot["split"], slot["trial"])]
            historical_cache = (
                str(
                    batch
                    / "runtime_uv_caches/flink-query/formal-epoch01/scale/run_03_attempt_05"
                )
                if env["certificate_issuer_sha256"] == A06_ISSUER
                and (slot["split"], slot["trial"]) == ("scale", 3)
                else slot["host_cache"]
            )
            assert row["host_cache"] == historical_cache and row["mode"] == "0755"
            assert (
                row["empty_at_preparation"]
                is row["created_new_not_copied_or_hardlinked"]
                is True
            )
        assert (
            len({x["host_cache"] for x in rows.values()})
            == len({x["inode"] for x in rows.values()})
            == 7
        )
    assert env["certificate_issuer_sha256"] in (ISSUER, A06_ISSUER)
    if env["certificate_issuer_sha256"] == A06_ISSUER:
        _a06_evidence(root, batch, plan, env, item, safe, sha)
    else:
        assert empty and empty["candidate_plan_sha256"] == sha(batch / "plan.json")
    assert env["fresh_cache_control"]["actual_report_sha256"] == sha(
        control / "REPORT.json"
    )
    assert env["fresh_cache_control"]["execution_plan_sha256"] == EXECUTION_PLAN
    assert env["fresh_cache_control"]["execution_driver_sha256"] == DRIVER
    assert env["fresh_cache_control"]["execution_utility_controller_sha256"] == UTILITY
    return {
        "actual_control_files_verified": 77,
        "safe_control_files_selected": 31,
        "execution_source_snapshots": 14,
        "execution_driver_sha256": DRIVER,
        "execution_utility_controller_sha256": UTILITY,
        "execution_plan_sha256": EXECUTION_PLAN,
        "validation_controller_sha256": VALIDATION,
        "model_calls": 0,
        "private_cache_payload_copied": False,
        "formal_trials": False,
    }


def _a06_evidence(root, batch, plan, env, item, safe, sha):
    """Named actual A06 authorities; never load failed raw or a runtime cache."""
    stage = batch / FAULT / "fresh-uv-a06-recovery-preparation"
    pref = json.loads((batch / "AGENT_PREFLIGHT_flink-query.json").read_bytes())
    cache_file = stage / "ROOT_ACTUAL_A06_AND_SIX_CACHE_PREPARATION.json"
    selected = Path(pref["reviewed_current7_cache_preparation_file"])
    assert (selected if selected.is_absolute() else root / selected) == cache_file
    assert (
        pref["reviewed_current7_cache_preparation_sha256"]
        == "ed833bdb00704229abeadfe5acf496f0dceffc781b3c65004638eaf8ff3091b9"
    )
    role = "A06 same-profile recovery source/control; not a new execution or a healthy trial"
    pins = {
        "ROOT_ACTUAL_A06_AND_SIX_CACHE_PREPARATION.json": "ed833bdb00704229abeadfe5acf496f0dceffc781b3c65004638eaf8ff3091b9",
        "ROOT_PRE_CREATION_SEVEN_CACHE_BASELINE.json": "672c76dcb371a0c39ec4fd3e2012be69574b637e2cc1eb74a061542c648eb385",
        "ROOT_A06_PLAN_AND_Q13_ADOPTION.json": "5d010ad45ea51570938d0503b68e9a61fd0b0567443cc7c3f7aefa68ec9a33c2",
        "ROOT_A06_PROVIDER_AND_ENVIRONMENT_ADOPTION.json": "aaa38eda4d5823fe9d96c128aca714d7af7ba5f919c64e6826908adcd7779ef8",
        "ROOT_CONDITIONAL_SAME_PROFILE_RECOVERY_DECISION.json": "e796e641517e6a3c81b3912b0d89b9cde68d0f8982e398144eff53e9542d963f",
        "REQUIREMENTS_AND_RETRY_POLICY.json": "9d7994efab70b8a7fd82adfbeebe3c84f376bbc8296aca0dc5d4995bc99361bb",
        "RETRY_PUBLICATION_PRIVACY_SCOPE_ADDENDUM.json": "1a5e66fcf5561a942ec0ddcd653a6ff6165a38541dba6cc579c6f1beb77f99df",
        "ROOT_PREPARATION_RESOURCE_OBSERVATION.json": "eec535ed47ba6ef464ec2ab5ef3c36e4cd49837748200642634bbd2245b6798c",
        "INDEPENDENT_PROVIDER_ENV_METADATA_REVIEW.json": "509b944b4e3be036726ec3ef534700c8886aaed3ee144d73951e38d1ddd2e2de",
        "ACTUAL_A06_ENVIRONMENT_REUSE_CERTIFICATE.json": "4f94dba2004d255ab015e985740fbb832ff3b221c5735c1c204badbe7842c448",
    }
    records = {
        name: item(stage / name, "a06-current/" + name, pin, role)
        for name, pin in pins.items()
    }
    if not all(records.values()):
        return
    adoption = records["ROOT_A06_PLAN_AND_Q13_ADOPTION.json"]
    provider = records["ROOT_A06_PROVIDER_AND_ENVIRONMENT_ADOPTION.json"]
    empty = records["ROOT_ACTUAL_A06_AND_SIX_CACHE_PREPARATION.json"]
    baseline = records["ROOT_PRE_CREATION_SEVEN_CACHE_BASELINE.json"]
    actual_env = records["ACTUAL_A06_ENVIRONMENT_REUSE_CERTIFICATE.json"]
    assert adoption["root_adopted"] is provider["root_adopted"] is True
    assert (
        adoption["plan_sha256"] == provider["plan_sha256"] == sha(batch / "plan.json")
    )
    assert (
        adoption["actual7_cache_preparation_sha256"]
        == pins["ROOT_ACTUAL_A06_AND_SIX_CACHE_PREPARATION.json"]
    )
    assert (
        provider["root_plan_q13_adoption_sha256"]
        == pins["ROOT_A06_PLAN_AND_Q13_ADOPTION.json"]
    )
    assert provider["canonical_env_copy_exact_actual_issuer_output"] is True
    assert (
        provider["actual_environment_certificate_sha256"]
        == sha(batch / "startup_checks/FLINK_SSE_ENVIRONMENT_REUSE_CERTIFICATE.json")
        == pins["ACTUAL_A06_ENVIRONMENT_REUSE_CERTIFICATE.json"]
    )
    assert actual_env == env and actual_env["certificate_issuer_sha256"] == A06_ISSUER
    assert (
        empty["all7_owned_empty0755_independent"]
        is empty["other6_original_inodes_retained"]
        is True
    )
    assert (
        empty["cache_payload_copied_or_seeded_or_crosslinked"]
        is empty["native_cache_cleanup_or_UV_LINK_MODE_modified"]
        is False
    )
    rows = {(x["split"], x["trial"]): x for x in empty["facts"]}
    before = {(x["split"], x["trial"]): x for x in baseline["facts"]}
    assert len(rows) == len(before) == 7
    assert (
        len({x["host_cache"] for x in rows.values()})
        == len({(x["device"], x["inode"]) for x in rows.values()})
        == 7
    )
    for slot in plan["fresh_uv_cache_epoch"]["per_slot"]:
        key = (slot["split"], slot["trial"])
        row = rows[key]
        assert (
            row["host_cache"] == slot["host_cache"]
            and row["mode"] == "0755"
            and row["entries"] == 0
        )
        assert type(row["uid"]) is int and row["uid"] == 501
        if key == ("scale", 3):
            assert (
                before[key]["state"] == "absent"
                and empty["cache_newly_created_only"] == row["host_cache"]
            )
        else:
            assert before[key]["state"] == "empty-mode0755"
            assert all(
                before[key][name] == row[name]
                for name in ("host_cache", "uid", "device", "inode")
            )
    # Bind all original history hashes; publish only named source/epoch records,
    # excluding status/global-task audits from this historical source namespace.
    manifest = item(
        stage / "HISTORY_MANIFEST.json",
        "history-before-a06/HISTORY_MANIFEST.json",
        "7f2dd76b8712716e36e94964a3c2192095acb177c3854f32eb158f66998e0d2f",
        role,
    )
    selected_history = {
        "scripts/certify_flink_fresh_cache_environment_reuse_candidate.py",
        "tests/test_flink_fresh_cache_environment_reuse_candidate.py",
        *(
            str(batch.relative_to(root) / name)
            for name in (
                "plan.json",
                "PROVIDER_PREFLIGHT.json",
                "AGENT_PREFLIGHT_flink-query.json",
                "startup_checks/FLINK_SSE_ENVIRONMENT_REUSE_CERTIFICATE.json",
                "startup_checks/FLINK_SSE_PROVIDER_COMPATIBILITY_CERTIFICATE.json",
            )
        ),
        *(
            str((batch / FAULT / "install-cache-a04-recovery" / name).relative_to(root))
            for name in (
                "ROOT_ISSUER_CODE_ADOPTION.json",
                "ROOT_PLAN_AND_QUARANTINE_ADOPTION.json",
                "ROOT_PROVIDER_COMPATIBILITY_ADOPTION.json",
                "independent-fresh-issuer-review/INDEPENDENT_CODE_AND_METADATA_REVIEW.json",
            )
        ),
    }
    if manifest:
        assert len(manifest["files"]) == 14
        assert selected_history <= {x["source"] for x in manifest["files"]}
        for row in manifest["files"]:
            path = safe(root / row["snapshot"], stage / "history")
            assert sha(path) == row["sha256"]
            if row["source"] in selected_history:
                item(path, "history-before-a06/" + row["source"], row["sha256"], role)
    fault = batch / FAULT / "fresh-uv-a05-incomplete-sse-fault-preparation"
    for name, pin in (
        (
            "INDEPENDENT_TERMINAL_REVIEW.json",
            "a8e73b42a3c2644baf8135892459a15cf35246522d089cc9c1b5eef6660bf163",
        ),
        (
            "SOURCE_EOF_AND_TIMEOUT_CAUSALITY_ADDENDUM.json",
            "0c7d660c3b7c1550c0758f3e7e651491e687d107a67422eade0f55680cdbed1f",
        ),
        (
            "FAILED_RUN_SOURCE_HASHES.json",
            "c0d62e386fa36e11f53edddda9f88c2b4fd4f117d1a599ddc2430fef6154894b",
        ),
    ):
        item(
            fault / name,
            "q13-failure-attribution/" + name,
            pin,
            role="Failed A05 formal attempt attribution and original SHA ledger; failed raw stays local",
        )
    assert (
        adoption["q13_exact5_registered"]
        is adoption["failed73_private256_gateway4_local_only"]
        is True
    )
    assert adoption["q13_failed_score"] is None
