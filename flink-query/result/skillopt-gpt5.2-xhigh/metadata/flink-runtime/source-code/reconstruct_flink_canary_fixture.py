"""Offline trace-to-source fixture reconstruction, never a historical snapshot.

No Docker, model, Maven, Flink, scorer, expected answer or solver is executed.
Only recorded successful native file_editor creates/replacements are replayed.
The resulting fixture is for an isolated non-model runtime control ONLY.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OLD = ROOT / "experiments/gpt52-generalization-20261211"
RUN_ID = "flink-query-skillopt-20261212T143858Z"
RUN = OLD / "jobs/skillopt" / RUN_ID
ORIGINAL = OLD / "generalization_tasks/flink-query/scale/flink-query/environment/workspace"
DEST = HERE / "flink_canary_fixture_reconstructed_from_trace"
ALLOWED_EDIT_PATHS = {
    "/app/workspace/src/main/java/clusterdata/datatypes/TaskEvent.java",
    "/app/workspace/src/main/java/clusterdata/datatypes/JobEvent.java",
    "/app/workspace/src/main/java/clusterdata/query/LongestSessionPerJob.java",
}


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    assert not DEST.exists(), "Do not overwrite a reconstructed control fixture"
    acp_path = RUN / "trajectory/acp_trajectory.jsonl"
    llm_path = RUN / "trajectory/llm_trajectory.jsonl"
    acp = {row["tool_call_id"]: (n, row)
           for n, line in enumerate(acp_path.open(), 1)
           if (row := json.loads(line)).get("type") == "tool_call"}
    DEST.mkdir()
    shutil.copytree(ORIGINAL / "src", DEST / "workspace/src")
    shutil.copy2(ORIGINAL / "pom.xml", DEST / "workspace/pom.xml")
    replay = []
    seen = set()
    for exchange, line in enumerate(llm_path.open(), 1):
        record = json.loads(line)
        body = record.get("response", {}).get("body", {})
        if not isinstance(body, dict):
            continue
        for choice in body.get("choices", []):
            for call in choice.get("message", {}).get("tool_calls", []) or []:
                function = call.get("function", {})
                if function.get("name") != "file_editor":
                    continue
                args = json.loads(function["arguments"])
                if args.get("command") not in {"create", "str_replace"}:
                    continue
                path = args.get("path", "")
                assert path in ALLOWED_EDIT_PATHS, path
                assert call["id"] not in seen
                seen.add(call["id"])
                event_line, event = acp[call["id"]]
                text = "\n".join(item.get("content", {}).get("text", "") for item in event.get("content", []))
                edited = re.search(r"\[File " + re.escape(path) + r" edited with ([1-9][0-9]*) changes\.\]", text)
                successful = edited is not None
                target = DEST / "workspace" / path.removeprefix("/app/workspace/")
                log = {"tool_call_id": call["id"], "exchange": exchange, "acp_line_1based": event_line,
                       "path": str(target.relative_to(DEST)), "operation": args["command"],
                       "recorded_success": successful,
                       "before_sha256": sha(target) if target.exists() else None,
                       "native_diff_hunks": int(edited[1]) if edited else 0}
                if not successful:
                    assert "[Errno 2] No such file or directory" in text
                    log["decision"] = "not_replayed_recorded_create_failed"
                    replay.append(log)
                    continue
                if args["command"] == "create":
                    assert not target.exists(), target
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(args["file_text"], encoding="utf-8")
                else:
                    original_text = target.read_text(encoding="utf-8")
                    assert args["old_str"] and original_text.count(args["old_str"]) == 1, call["id"]
                    target.write_text(original_text.replace(args["old_str"], args["new_str"], 1), encoding="utf-8")
                log.update(decision="replayed_exact_recorded_success", post_sha256=sha(target))
                replay.append(log)
    assert sum(e["recorded_success"] for e in replay) == 7
    assert len(replay) == 8
    predicted = RUN / "verifier/actual-flink.txt"
    # Copy the unmodified actual prediction only. No hidden expected values read.
    shutil.copy2(predicted, DEST / "historical-actual-flink.txt")
    result = json.loads((RUN / "benchmark_result.json").read_text())
    provenance = {
        "type": "offline_reconstruction_from_recorded_tool_calls",
        "not_an_original_exported_workspace": True, "reconstructed_not_archived": True,
        "historical_source_run": RUN_ID,
        "purpose": "isolated non-model runtime/scoring control, excluded from every formal input/Skill/training/test slot",
        "historical_model": result["model"], "historical_reward": result["reward"],
        "historical_expected_correct_count": 1917, "historical_expected_total": 2648,
        "trace_sha256": {"acp": sha(acp_path), "llm": sha(llm_path)},
        "replay": replay,
        "files": {str(p.relative_to(DEST)): {"sha256": sha(p), "bytes": p.stat().st_size}
                  for p in sorted(DEST.rglob("*")) if p.is_file()},
        "limits": ["No final historical workspace/JAR snapshot was archived.",
                   "Reconstructed source hashes prove deterministic replay, not comparison against a missing final original snapshot.",
                   "No compiler or runtime was executed in this preparation, so compilation/Flink output equivalence remains unverified.",
                   "Preserved program may be algorithmically wrong; never fix it to increase its control score.",
                   "Native grading must reproduce the historical partial score; a positive runtime control does not mean task pass."],
        "model_calls": 0, "docker_invocations": 0, "compiler_invocations": 0,
        "scorer_invocations": 0, "hidden_gt_values_read": False,
    }
    (DEST / "PROVENANCE.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"directory": str(DEST), "successful_edits_replayed": 7,
                      "failed_edits_skipped": 1, "java_files": len(list((DEST / 'workspace').rglob('*.java'))),
                      "historical_reward": result["reward"], "runtime_validated": False}))


if __name__ == "__main__":
    main()
