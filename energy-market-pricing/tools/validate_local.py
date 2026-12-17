"""Replay the baseline and validate the training-only diagnosis against the same report."""
import csv
import json
import lzma
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluation"
RESULTS = EVAL / "results"
DIAG = ROOT / "diagnosis"
sys.path.insert(0, str(ROOT / "verifier"))
from score import CASES, TOLERANCE, load, score


def read(p):
    return json.loads(p.read_bytes())


def validate():
    assert __debug__
    manifest = read(EVAL / "manifest.json")
    assert manifest["training_group"] == "group_00"
    assert manifest["test_groups"] == ["group_01", "group_02", "group_03"]
    summary = read(RESULTS / "summary.json")
    base = summary["methods"]["baseline"]
    index = read(DIAG / "index.json")
    assert index["run_id"] == summary["diagnosis_run"] == "energy-flex-group-00-r02"
    assert index["training_split"] == "train" and index["data"]["trial"] == 1
    assert summary["dataset"] == index["data"]["original_group"] == "group_00"
    assert "group_00" not in base
    for dest, src in (("task_prompt.md", "task.md"), ("inputs/network.json", "environment/network.json"),
                      ("inputs/Dockerfile", "environment/Dockerfile")):
        assert (ROOT / src).read_bytes() == (DIAG / dest).read_bytes()
    assert set(p.relative_to(DIAG).as_posix() for p in DIAG.rglob("*") if p.is_file()) == {
        "README.md", "index.json", "task_prompt.md", "inputs/Dockerfile", "inputs/network.json",
        "outputs/allowed_feedback.json", "outputs/report.json", "records/atif.json",
        "records/llm_trajectory.jsonl", "records/acp_trajectory.jsonl",
    }
    with (RESULTS / "runs.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len({r["run_id"] for r in rows}) == 12
    splits = ["train"] + manifest["test_groups"]
    assert set(summary["splits"]) == set(splits)
    scores = {}
    submitted = 0
    for row in rows:
        split, trial = row["split"], int(row["trial"])
        group = summary["splits"][split]["group"]
        assert group == ("group_00" if split == "train" else split)
        path = ROOT / row["path"]
        assert path.is_relative_to(ROOT / "result/baseline/evidence/train" if split == "train" else RESULTS / "baseline")
        run = read(path / "run.json")
        assert run["split"] == split and run["trial"] == trial and run["original_group"] == group
        assert run["run_id"] == row["run_id"] and (path / run["skills"]).samefile(ROOT / "environment/skills")
        assert run["n_skill_invocations"] == int(row["n_skill_invocations"]) == 0
        assert run["preloaded_skill_count"] == 4 and run["skill_context_preloaded"]
        assert read(path / "benchmark_result.json")["rollout_id"] == run["run_id"]
        gt = load(EVAL / group / "verifier/reference.json")
        report = path / "report.json"
        assert report.exists() == run["all_deliverables_archived"]
        submitted += int(report.exists())
        data = load(report) if report.exists() else {}
        result = score(gt, data)
        assert result == read(path / "verifier/accuracy.json")
        assert result["correct"] == run["correct_items"] == int(row["correct_items"])
        assert result["total"] == run["total_items"] == int(row["total_items"]) == 5738
        assert result["accuracy"] == float(row["accuracy"]) == run["accuracy"]
        assert run["case_hits"] == {k: score(gt, {k: data.get(k)})["correct"] for k in CASES}
        saved = base[split]["trials"][trial - 1]
        assert saved["run_ids"] == [run["run_id"]] and saved["accuracy"] == run["accuracy"]
        assert (split, trial) not in scores
        scores[split, trial] = result["accuracy"]
        traces = path / "trajectory"
        assert read(traces / "atif.json")["steps"]
        assert (traces / "acp_trajectory.jsonl").stat().st_size
        with lzma.open(traces / "llm_trajectory.jsonl.xz") as raw:
            assert sum(1 for line in raw if line.strip()) == run["provider_requests"]
        if run["run_id"] == index["run_id"]:
            assert (DIAG / index["run_record"]).samefile(path / "run.json")
            assert (split, trial) == ("train", 1) and result["correct"] == 2976
            assert report.read_bytes() == (DIAG / index["outputs"]["report"]).read_bytes()
            for key, name in index["records"].items():
                p = DIAG / name
                f = traces / p.name
                body = lzma.decompress(Path(str(f) + ".xz").read_bytes()) if key == "llm" else f.read_bytes()
                assert p.read_bytes() == body
            tests = []
            for case in CASES:
                for item in data[case]["lmp_by_bus"]:
                    bus = str(item["bus"])
                    ok = abs(gt[case][bus] - item["lmp_dollars_per_MWh"]) <= TOLERANCE
                    tests.append({"name": f"{case}/bus_{bus}", "status": "passed" if ok else "failed"})
            assert len({t["name"] for t in tests}) == 5738
            assert read(DIAG / index["outputs"]["allowed_feedback"]) == dict(
                correct_items=2976, total_items=5738, accuracy=2976 / 5738, tests=tests)
    assert submitted == 9
    for split in splits:
        assert base[split]["mean_accuracy"] == mean(scores[split, i] for i in range(1, 4))
    held_out = mean(base[split]["mean_accuracy"] for split in manifest["test_groups"])
    assert base["mean_group_01_to_03"] == base["mean_all_held_out_groups"] == held_out
    print(f"12 runs, 9 reports, diagnosis 2976/5738. Train {base['train']['mean_accuracy']:.2%}, held out {held_out:.2%}.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Validation requires assertions enabled.")
    validate()
