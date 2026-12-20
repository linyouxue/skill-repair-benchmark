"""Score archived outputs of completed three-device sessions. Standard library only."""
import argparse
import json
import subprocess
import sys
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def summarize(dataset, runs):
    groups = [f"group_{n:02}" for n in range(4)]
    denominators = dict(zip(groups, (105, 129, 105, 129)))
    score = dataset / "evaluation/verifier/score.py"
    seen_sessions = set()
    conditions = set()
    output = {}
    for group in groups:
        questions = (dataset / "evaluation" / group / "inputs").glob("*.json")
        devices = {p.stem for p in questions}
        if len(devices) != 3:
            raise ValueError(f"{group}: expected three device inputs")
        records = []
        for repeat in (1, 2, 3):
            slot = runs / group / f"rep_{repeat:02}"
            meta = read(slot / "session.json")
            sid = meta["session_id"]
            if (meta["group"], meta["repeat"]) != (group, repeat):
                raise ValueError(f"{slot}: metadata does not match this slot")
            if not isinstance(sid, str) or not sid.strip() or sid in seen_sessions:
                raise ValueError(f"{slot}: empty or reused session ID")
            if meta["execution_unit"] != "joint_session" or meta["status"] != "finished":
                raise ValueError(f"{slot}: expected a finished joint session")
            if len(meta["initial_devices"]) != 3 or set(meta["initial_devices"]) != devices:
                raise ValueError(f"{slot}: initial question must cover the three devices")
            if not isinstance(meta["condition"], str) or not meta["condition"].strip():
                raise ValueError(f"{slot}: missing experiment condition")
            seen_sessions.add(sid)
            conditions.add(meta["condition"])
            if len(conditions) != 1:
                raise ValueError("More than one experiment condition in this collection")
            answers = slot / "answers"
            if not answers.is_dir():
                raise ValueError(f"{slot}: answers archive is missing")
            raw = subprocess.check_output(
                [sys.executable, "-B", str(score), "--group", group, "--answers", str(answers)],
                text=True, encoding="utf-8")
            grade = json.loads(raw)
            if grade["total"] != denominators[group] or set(grade["devices"]) != devices:
                raise ValueError(f"{slot}: unexpected devices or denominator")
            records.append({"repeat": repeat, "session_id": sid, "correct": grade["correct"],
                            "total": grade["total"], "accuracy": grade["accuracy"]})
        correct = sum(r["correct"] for r in records)
        total = sum(r["total"] for r in records)
        output[group] = {"repeats": records, "correct": correct, "total": total,
                         "accuracy": correct / total}
    test_correct = sum(output[g]["correct"] for g in groups[1:])
    test_total = sum(output[g]["total"] for g in groups[1:])
    return {"condition": next(iter(conditions)), "groups": output,
            "generalization": {"correct": test_correct, "total": test_total,
                               "accuracy": test_correct / test_total}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--runs", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.dataset.resolve(), args.runs.resolve()), indent=2))
