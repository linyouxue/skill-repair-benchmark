"""Score one P and one S pick per waveform against the manual CEED labels."""

import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path

PHASES = {"P", "S"}
REFERENCE_RATE_HZ = 100
WINDOW_SECONDS = 120
TOLERANCE_SAMPLES = 10
FIELDS = {"file_name", "phase", "pick_idx"}


def read_labels(path):
    labels = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not FIELDS <= set(reader.fieldnames or ()):
            raise ValueError("Missing required reference columns")
        for row in reader:
            name, phase, index = row["file_name"], row["phase"], int(row["pick_idx"])
            key = name, phase
            if phase not in PHASES or key in labels or not 0 <= index < REFERENCE_RATE_HZ * WINDOW_SECONDS:
                raise ValueError(f"Invalid reference for {key}")
            labels[key] = index
    names = {name for name, _ in labels}
    if len(names) != 100 or any((name, phase) not in labels for name in names for phase in PHASES):
        raise ValueError("Expected 100 waveforms, each with one P reference and one S reference")
    return labels


def read_predictions(path, labels):
    predictions = defaultdict(list)
    try:
        with path.open(encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source, strict=True)
            if not FIELDS <= set(reader.fieldnames or ()):
                return {}
            for row in reader:
                key = (row["file_name"] or "").strip(), (row["phase"] or "").strip()
                if key not in labels:
                    continue
                try:
                    index = int(row["pick_idx"])
                except (TypeError, ValueError):
                    index = None
                predictions[key].append(index)
    except (OSError, UnicodeError, csv.Error):
        return {}
    return predictions


def score(labels, predictions, sample_rate_hz=100):
    input_samples = sample_rate_hz * WINDOW_SECONDS
    source_samples_per_input_sample = REFERENCE_RATE_HZ // sample_rate_hz
    items = []
    for (filename, phase), truth in labels.items():
        indices = predictions.get((filename, phase), [])
        if not indices:
            status = "missing"
        elif len(indices) != 1:
            status = "multiple"
        elif indices[0] is None or not 0 <= indices[0] < input_samples:
            status = "invalid"
        elif abs(indices[0] * source_samples_per_input_sample - truth) > TOLERANCE_SAMPLES:
            status = "outside_tolerance"
        else:
            status = "correct"
        items.append({"file_name": filename, "phase": phase, "status": status})
    correct = sum(item["status"] == "correct" for item in items)
    return {"correct": correct, "total": len(items), "accuracy": correct / len(items), "items": items}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--sample-rate-hz", type=int, choices=(50, 100), required=True)
    args = parser.parse_args()
    reference = read_labels(args.labels)
    print(json.dumps(score(reference, read_predictions(args.predictions, reference), args.sample_rate_hz), indent=2))
