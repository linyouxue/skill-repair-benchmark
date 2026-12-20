"""Export the unchanged original task or one CEED test group as a SkillsBench task."""

import argparse
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
GROUPS = ("group_00", "group_01", "group_02", "group_03")
OUTPUT_RULE = ("Note that it is acceptable to output more than one P (or S) picks or no P (or S) pick per file.")
PUBLIC_ENVIRONMENT = "\nenvironment:\n  network_mode: public\n"
TEST_NETWORK_MODE = "no-network"
SCORING = """Performance evaluation:
Each waveform has one P ground-truth item and one S item. Use the waveform's full filename,
including .npz, and submit a single zero-based integer sample index for each phase.
A phase receives one point if exactly one valid index is submitted and it differs from the
manual arrival by at most 0.1 seconds. A missing, duplicate,
out-of-range or inaccurate pick receives zero for that item. The group score is the number
of correct P and S items divided by 200.
"""


def prepare(split, output):
    if output.exists():
        raise FileExistsError(output)
    if split == "train":
        output.mkdir(parents=True)
        shutil.copytree(ROOT / "environment", output / "environment")
        shutil.copytree(ROOT / "verifier", output / "verifier",
                        ignore=shutil.ignore_patterns("score_accuracy.py", "test_accuracy.sh"))
        shutil.copyfile(ROOT / "task.md", output / "task.md")
        return output
    group = ROOT / "evaluation" / split
    manifest = json.loads((ROOT / "source/snapshot.json").read_text(encoding="utf-8"))
    rate = manifest["groups"][split]["sample_rate_hz"]
    samples = manifest["window_seconds"] * rate
    text = (ROOT / "task.md").read_text(encoding="utf-8")
    prompt, heading, _ = text.partition("Performance evaluation:\n")
    if not heading or OUTPUT_RULE not in prompt:
        raise ValueError("Original task prompt format changed")
    if prompt.count(PUBLIC_ENVIRONMENT) != 1:
        raise ValueError("Cannot set test network policy: original environment header changed")
    prompt = prompt.replace(PUBLIC_ENVIRONMENT, PUBLIC_ENVIRONMENT.replace("public", TEST_NETWORK_MODE), 1)
    prompt = prompt.replace("12000 samples", f"{samples} samples")
    environment = output / "environment"
    shutil.copytree(ROOT / "environment", environment, ignore=shutil.ignore_patterns("data"))
    shutil.copyfile(ROOT / "evaluation/Dockerfile", environment / "Dockerfile")
    shutil.copytree(group / "inputs/data", environment / "data")
    verifier = output / "verifier"
    verifier.mkdir()
    shutil.copyfile(group / "verifier/labels.csv", verifier / "labels.csv")
    shutil.copyfile(ROOT / "verifier/score_accuracy.py", verifier / "score_accuracy.py")
    shutil.copyfile(ROOT / "verifier/test_accuracy.sh", verifier / "test.sh")
    (verifier / "sample_rate_hz.txt").write_text(f"{rate}\n", encoding="utf-8", newline="\n")
    (verifier / "test.sh").chmod(0o755)
    (output / "task.md").write_text(prompt.replace(OUTPUT_RULE, "Submit one P index and one S index per file.")
                                    + SCORING, encoding="utf-8", newline="\n")
    export = {"task_id": "seismic-phase-picking", "split": split, "sample_rate_hz": rate,
              "window_seconds": manifest["window_seconds"], "items": manifest["groups"][split]["gt_items"],
              "network_mode": TEST_NETWORK_MODE, "output": "/root/results.csv"}
    (output / "EXPORT.json").write_text(json.dumps(export, indent=2) + "\n", encoding="utf-8")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("train", *GROUPS), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(prepare(args.split, args.output))
