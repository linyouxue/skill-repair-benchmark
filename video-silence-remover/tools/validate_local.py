"""Offline checks for the published splits and historical training submission."""
import csv
import json
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from statistics import mean
from filecmp import cmp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from prepare_task import prepare


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_baseline(data, index):
    results = ROOT / "evaluation/results"
    summary = read(results / "summary.json")
    assert summary["diagnosis_run"] == index["run_id"]
    assert summary["dataset"] == data["train"] == "group_00"
    baseline = summary["methods"]["baseline"]
    splits = {"train", "group_01", "group_02", "group_03"}
    assert set(summary["splits"]) == splits and "group_00" not in baseline
    with (results / "runs.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    runs = {}
    for row in rows:
        directory = ROOT / row["path"]
        rec = read(directory / "run.json")
        key = row["split"], row["case"], int(row["trial"])
        assert key == (rec["split"], rec["case"], rec["trial"]) and key not in runs
        assert rec["run_id"] == row["run_id"]
        assert rec["original_group"] == ("group_00" if key[0] == "train" else key[0])
        assert (directory / rec["skills"]).resolve() == ROOT / "environment/skills"
        scores = read(directory / "verifier/intervals.json")
        assert scores["items"][0]["task"] == f"{rec['original_group']}/{rec['case']}"
        hit, miss, extra = (scores[k] for k in ("hit", "miss", "extra"))
        for k, v in dict(correct_items=hit, miss=miss, extra=extra, total_items=hit + miss + extra).items():
            assert rec[k] == int(row[k]) == v
        assert rec["accuracy"] == float(row["accuracy"]) == hit / (hit + miss + extra)
        runs[key] = rec
    assert len(runs) == len({r["run_id"] for r in runs.values()}) == 36
    assert runs["train", "case_03", 3]["run_id"] == index["run_id"]
    for split in splits:
        clips = [clip for clip in data["clips"] if clip["split"] == split]
        cases = [clip["case"] for clip in clips]
        assert summary["splits"][split]["cases"] == cases == ["case_01", "case_02", "case_03"]
        gt = sum(clip["gt_count"] for clip in clips)
        assert summary["splits"][split]["gt_count"] == gt
        trials = baseline[split]["trials"]
        assert [t["trial"] for t in trials] == [1, 2, 3]
        for trial in trials:
            batch = [runs[split, case, trial["trial"]] for case in cases]
            assert trial["run_ids"] == [r["run_id"] for r in batch]
            for k in ("correct_items", "miss", "extra", "total_items"):
                assert trial[k] == sum(r[k] for r in batch)
            assert trial["hit"] == trial["correct_items"] == gt - trial["miss"]
            assert trial["accuracy"] == trial["hit"] / trial["total_items"]
        assert baseline[split]["mean_accuracy"] == mean(t["accuracy"] for t in trials)
    test_mean = mean(baseline[s]["mean_accuracy"] for s in splits - {"train"})
    assert baseline["mean_group_01_to_03"] == baseline["mean_all_held_out_groups"] == test_mean


def validate():
    data = read(ROOT / "source/snapshot.json")
    diagnosis = ROOT / "diagnosis"
    index = read(diagnosis / "index.json")
    run = read(diagnosis / index["run_record"])
    assert index["run_id"] == data["diagnosis_run"] == run["run_id"]
    assert index["run_id"] == "vf-g00-c03-r03-retry1"
    assert run["split"] == index["training_split"] == "train"
    assert run["case"] == index["data"]["case"] == "case_03"
    assert run["trial"] == index["data"]["trial"] == 3
    check_baseline(data, index)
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
            group = data["train"] if split == "train" else split
            assert row["task"] == f"{group}/{case}"
            out = prepare(split, work / split / case / data["task_id"], case)
            meta = read(out / "EXPORT.json")
            assert (meta["split"], meta["case"]) == (split, case)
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
            if split == "train" and case == run["case"]:
                assert cmp(env / "data/input_video.mp4", diagnosis / index["inputs"], shallow=False)
                assert gt == read(ROOT / "verifier/expected_output.json")
                logs = work / "replay"
                subprocess.run([sys.executable, "-B", str(out / "verifier/score_accuracy.py"),
                                "--input", str(env / "data/input_video.mp4"),
                                "--submission", str(diagnosis / "outputs"), "--logs", str(logs)], check=True)
                feedback = read(logs / "accuracy.json")
                assert feedback == read(diagnosis / "outputs/allowed_feedback.json")
                assert (feedback["correct_items"], feedback["total_items"]) == (8, 21)
                assert abs(float((logs / "reward.txt").read_text("ascii")) - run["accuracy"]) < 1e-12
        alias = prepare("group_00", work / "alias", "case_03")
        assert read(alias / "EXPORT.json") == read(work / "train/case_03" / data["task_id"] / "EXPORT.json")
        try:
            prepare("train", work / "missing-case")
        except ValueError:
            pass
        else:
            raise AssertionError("A training export must identify one of the three cases")
        assert len(windows) == 6 and all(len(w) == 2 for w in windows.values())
        assert counts == {"train": 21, "group_01": 23, "group_02": 48, "group_03": 55}
        assert sum(counts.values()) == data["independent_intervals"] == 147
        assert counts["train"] == data["training_intervals"] == 21
        assert data["held_out_intervals"] == sum(counts.values()) - counts["train"] == 126
    print("12 clips, no overlap, 21 training + 126 test intervals, 36 runs, diagnosis replay 8/21.")


if __name__ == "__main__":
    validate()
