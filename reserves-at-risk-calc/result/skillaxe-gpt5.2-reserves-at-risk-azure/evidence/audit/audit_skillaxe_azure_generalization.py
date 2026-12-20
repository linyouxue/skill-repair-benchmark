"""Verify the Azure SkillAxe rollout and replay its preserved artifact."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

MODEL = "gpt-5.2@AZUREOPENAI-default"


def read(path):
    return json.loads(path.read_text())


def events(path):
    with path.open() as stream:
        return [json.loads(line) for line in stream if line.strip()]


def digest(path):
    with path.open("rb") as stream:
        checksum = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def audit(run, frozen, verifier, replay, docker, rar_image):
    raw = read(run / "result.json")
    result = read(run / "benchmark_result.json")
    llm = events(run / "trajectory/llm_trajectory.jsonl")
    acp = events(run / "trajectory/acp_trajectory.jsonl")
    calls = {row["tool_call_id"]: row for row in acp if row.get("tool_call_id")}
    assert llm and acp
    assert all(result.get(key) is True for key in (
        "execution_ok", "trajectory_complete", "iteration_accounting_complete",
        "skill_exposure_verified", "protocol_evidence_valid"))
    assert result["model"] == "vllm/" + MODEL and result["termination_reason"] == "end_turn"
    assert all(not result.get(key) for key in ("error", "error_category", "verifier_error", "export_error"))
    assert not raw.get("partial_trajectory")
    assert raw["executor"]["max_parent_iterations_per_step"] == 60
    assert all(row["response"]["status_code"] == 200 and row["metadata"]["provider_model"] == MODEL
               for row in llm)
    assert all(row["status"] in ("completed", "failed", "cancelled", "canceled") for row in calls.values())
    for index, row in enumerate(llm):
        for item in (row["response"].get("body") or {}).get("output", []):
            if item.get("type") == "function_call":
                if item.get("name") == "finish" and index == len(llm) - 1:
                    continue
                assert calls.get(item.get("call_id"), {}).get("content"), item.get("name")
    assert any(item.get("name") == "finish" for item in llm[-1]["response"]["body"]["output"])
    skills = run / "inputs/skills"
    assert {p.relative_to(skills).as_posix(): digest(p) for p in skills.rglob("*") if p.is_file()} == read(frozen)
    original = read(run / "verifier/accuracy.json")
    reward = float((run / "verifier/reward.txt").read_text())
    assert reward == original["accuracy"] == result["reward"]
    replay.mkdir(parents=True, exist_ok=False)
    if rar_image:
        output = run / "artifacts/task-output/rar_result.xlsx"
        assert output.stat().st_size and original["total_items"] == 43
        command = [docker, "run", "--rm", "--network", "none",
                   "-v", f"{output}:/root/output/rar_result.xlsx:ro",
                   "-v", f"{verifier}:/verifier:ro", "-v", f"{replay}:/logs/verifier",
                   rar_image, "bash", "/verifier/test.sh"]
    else:
        output = run / "verifier/actual-flink.txt"
        assert output.stat().st_size
        command = ["python3", str(verifier / "score_flink.py"), "--actual", str(output),
                   "--expected", str(verifier / "expected.json"), "--negative-ids",
                   str(verifier / "negative_ids.json"), "--report", str(replay / "accuracy.json")]
    log = replay / "replay.log"
    with log.open("xb") as stream:
        subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, check=True)
    scored = read(replay / "accuracy.json")
    assert all(scored.get(key) == original.get(key) for key in ("accuracy", "correct_items", "total_items"))
    if rar_image:
        assert scored == original and float((replay / "reward.txt").read_text()) == reward
        assert read(replay / "ctrf.json")["results"]["tests"] == read(run / "verifier/ctrf.json")["results"]["tests"]
    record = {"attempt": run.name, "model": MODEL, "accuracy": reward,
              "correct": scored["correct_items"], "total": scored["total_items"],
              "command": command, "llm_exchanges": len(llm), "acp_events": len(acp),
              "output_sha256": digest(output), "log_sha256": digest(log)}
    (replay / "audit.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("run", "frozen", "verifier", "replay"):
        parser.add_argument(arg, type=lambda value: Path(value).resolve())
    parser.add_argument("--docker", default="docker")
    parser.add_argument("--rar-image")
    audit(**vars(parser.parse_args()))
