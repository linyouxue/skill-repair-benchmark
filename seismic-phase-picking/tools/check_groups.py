"""Check all frozen waveform and reference files, and exercise the task verifier."""

from collections import Counter
import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

from build_groups import ARCHIVES, GROUPS, REVISION, SAMPLE_RATES, close_pairs, read_train

ROOT = Path(__file__).resolve().parents[1]
EVALUATION = ROOT / "evaluation"
SCORER = runpy.run_path(str(ROOT / "verifier/score_accuracy.py"))


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def main():
    manifest = json.loads((ROOT / "source/snapshot.json").read_text(encoding="utf-8"))
    assert manifest["revision"] == REVISION and set(manifest["groups"]) == set(GROUPS)
    provenance = read_csv(ROOT / "source/provenance.csv")
    assert len(provenance) == 400 and len({row["event_id"] for row in provenance}) == 400
    events = {archive: {row["event_id"]: (datetime.fromisoformat(row["event_time"]),
              float(row["event_latitude"]), float(row["event_longitude"]))
              for row in provenance if row["archive"] == archive} for archive in ARCHIVES}
    assert not list(close_pairs(events["ncedc"], events["scedc"]))
    train = read_train(ROOT)
    assert all(not list(close_pairs(archive, train)) for archive in events.values())
    strata = []
    waveforms = set()
    report = {"unique_event_ids": 400, "cross_archive_duplicate_pairs": 0, "train_event_overlap": 0,
              "groups": {}}
    for group in GROUPS:
        folder = EVALUATION / group
        rate = manifest["groups"][group]["sample_rate_hz"]
        assert rate == SAMPLE_RATES[group]
        stride = 100 // rate
        input_samples = manifest["window_seconds"] * rate
        records = {row["file_name"]: row for row in provenance if row["group"] == group}
        paths = sorted((folder / "inputs/data").glob("*.npz"))
        assert len(records) == len(paths) == 100 and set(records) == {path.name for path in paths}
        labels = SCORER["read_labels"](folder / "verifier/labels.csv")
        assert len(labels) == 200
        histogram = Counter()
        for path in paths:
            source = records[path.name]
            assert source["archive"] == manifest["groups"][group]["archive"]
            histogram[(int(np.digitize(float(source["distance_km"]), (15, 30, 50))),
                       int(np.digitize(float(source["snr"]), (6, 12, 25))))] += 1
            with np.load(path, allow_pickle=False) as record:
                assert set(record.files) == {"data", "dt", "channels", "unit"}
                data = record["data"]
                assert data.dtype == np.float32 and data.shape == (input_samples, 3) and np.isfinite(data).all()
                assert np.ptp(data, axis=0).all() and float(record["dt"]) == 1 / rate
                assert str(record["unit"]) == "m/s"
                assert tuple(x[-1] for x in str(record["channels"]).split(",")) == tuple("ENZ")
                waveforms.add(sha256(data.tobytes()).digest())
            for phase in ("P", "S"):
                assert source[f"{phase.lower()}_phase_evaluation_mode"] == "manual"
                assert labels[path.name, phase] == int(source[f"{phase.lower()}_phase_index"])
        strata.append(histogram)
        full = {key: [value // stride] for key, value in labels.items()}
        assert SCORER["score"](labels, full, rate)["correct"] == 200
        assert SCORER["score"](labels, {}, rate)["correct"] == 0
        edge = next(key for key, value in labels.items() if value % stride == 0)
        outside, duplicate, invalid, missing = [key for key in labels if key != edge][:4]
        full[edge][0] += 10 // stride
        full[outside][0] = (labels[outside] + 10) // stride + 1
        full[duplicate].append(full[duplicate][0])
        full[invalid] = [input_samples]
        del full[missing]
        partial = SCORER["score"](labels, full, rate)
        assert (partial["correct"], partial["total"]) == (196, 200)
        statuses = {(item["file_name"], item["phase"]): item["status"] for item in partial["items"]}
        assert [statuses[key] for key in (edge, outside, duplicate, invalid, missing)] == [
            "correct", "outside_tolerance", "multiple", "invalid", "missing"]
        report["groups"][group] = {"waveforms": 100, "manual_arrivals": 200, "sample_rate_hz": rate,
                                   "reference_score": "200/200", "boundary_and_invalid_score": "196/200"}
    assert all(bins == strata[0] for bins in strata)
    assert len(waveforms) == 400
    report["distance_snr_strata_match"] = True
    report["distinct_waveform_arrays"] = len(waveforms)
    with TemporaryDirectory(prefix="seismic-export-") as temp:
        prepare = str(EVALUATION / "prepare_task.py")
        training = Path(temp) / "train"
        subprocess.run([sys.executable, prepare, "--split", "train", "--output", str(training)], check=True)
        assert (training / "task.md").read_bytes() == (ROOT / "task.md").read_bytes()
        assert (training / "environment/Dockerfile").read_bytes() == (ROOT / "environment/Dockerfile").read_bytes()
        for group in GROUPS:
            task = Path(temp) / group
            subprocess.run([sys.executable, prepare, "--split", group,
                            "--output", str(task)], check=True)
            assert "\nenvironment:\n  network_mode: no-network\n" in (task / "task.md").read_text(encoding="utf-8")
            assert (task / "environment/Dockerfile").read_bytes() == (EVALUATION / "Dockerfile").read_bytes()
            input_files = {path.name for path in (task / "environment/data").iterdir()}
            reference = task / "verifier/labels.csv"
            reference_labels = SCORER["read_labels"](reference)
            assert input_files == {name for name, _ in reference_labels}
            rate = SAMPLE_RATES[group]
            assert int((task / "verifier/sample_rate_hz.txt").read_text()) == rate
            predicted = task / "results.csv"
            with predicted.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(("file_name", "phase", "pick_idx"))
                for (name, phase), index in reference_labels.items():
                    writer.writerow((name, phase, index * rate // 100))
            result = json.loads(subprocess.check_output([sys.executable, str(task / "verifier/score_accuracy.py"),
                                "--labels", str(reference), "--predictions", str(predicted),
                                "--sample-rate-hz", str(rate)]))
            assert (result["correct"], result["total"]) == (200, 200)
    report["test_task_exports_verified"] = 4
    report["test_network_mode"] = "no-network"
    (ROOT / "tools/validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
