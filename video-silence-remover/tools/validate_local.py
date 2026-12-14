"""Offline checks for the published splits and historical training submission."""
import json
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from filecmp import cmp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from prepare_task import prepare


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def validate():
    data = read(ROOT / "source/snapshot.json")
    diagnosis = ROOT / "diagnosis"
    index = read(diagnosis / "index.json")
    run = read(diagnosis / index["run_record"])
    assert index["run_id"] == data["diagnosis_run"] == run["run_id"]
    assert run["split"] == "train" and run["trial"] == 3
    assert cmp(ROOT / "task.md", diagnosis / "task_prompt.md", shallow=False)
    assert cmp(ROOT / "environment/data/input_video.mp4", diagnosis / index["inputs"], shallow=False)
    assert len(read(diagnosis / index["records"]["atif"])["steps"]) > 0
    for record in ["llm", "acp"]:
        with (diagnosis / index["records"][record]).open(encoding="utf-8") as stream:
            events = [json.loads(line) for line in stream]
        assert events
        if record == "llm":
            assert len(events) == run["provider_requests"]
        else:
            assert events[-1]["iterations_used"] == run["agent_iterations"]
    windows = defaultdict(list)
    counts = defaultdict(int)
    with tempfile.TemporaryDirectory() as path:
        work = Path(path)
        for row in data["clips"]:
            split, case = row["split"], row["case"]
            out = prepare(split, work / split / case / data["task_id"], None if split == "train" else case)
            env = out / "environment"
            assert {f.name for f in out.iterdir()} == {"task.md", "environment", "verifier", "EXPORT.json"}
            assert {f.name for f in env.iterdir()} == {"data", "Dockerfile", "skills"}
            assert len(list((env / "skills").glob("*/SKILL.md"))) == 7
            assert [f.name for f in (env / "data").iterdir()] == ["input_video.mp4"]
            assert not list(env.rglob("expected_output.json"))
            assert f"approximately {row['nominal_minutes']} minutes" in (out / "task.md").read_text("utf-8")
            gt = read(out / "verifier/expected_output.json")
            assert gt["task"] == row["task"] and len(gt["segments"]) == row["gt_count"]
            duration = float(subprocess.check_output([
                "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                str(env / "data/input_video.mp4")]))
            assert abs(duration - gt["duration"]) < .01
            start = row["offset_seconds"]
            end = start + duration
            assert abs(end - row["end_seconds"]) < .01
            w = windows[row["lecture"]]
            assert all(end <= a or start >= b for a, b in w)
            w.append((start, end))
            counts[split] += len(gt["segments"])
            last = 0
            for interval in gt["segments"]:
                assert last <= interval["start"] and interval["end"] - interval["start"] > 2
                last = interval["end"]
                assert last <= duration
            if split == "train":
                assert gt["task"] == data["train"]
                logs = work / "replay"
                subprocess.run([sys.executable, "-B", str(out / "verifier/score_accuracy.py"),
                                "--input", str(env / "data/input_video.mp4"),
                                "--submission", str(diagnosis / "outputs"), "--logs", str(logs)], check=True)
                feedback = read(logs / "accuracy.json")
                assert feedback == read(diagnosis / "outputs/allowed_feedback.json")
                assert (feedback["correct_items"], feedback["total_items"]) == (8, 21)
                assert abs(float((logs / "reward.txt").read_text("ascii")) - run["accuracy"]) < 1e-12
            else:
                assert row["task"] != data["train"]
        try:
            prepare("group_00", work / "leak", "case_03")
        except ValueError:
            pass
        else:
            raise AssertionError("Training clip exported as a test case")
        assert len(windows) == 6 and all(len(w) == 2 for w in windows.values())
        assert counts == {"train": 11, "group_00": 10, "group_01": 23, "group_02": 48, "group_03": 55}
    print("12 exports, no overlap, 11 training + 136 held-out intervals, diagnosis replay 8/21.")


if __name__ == "__main__":
    validate()
