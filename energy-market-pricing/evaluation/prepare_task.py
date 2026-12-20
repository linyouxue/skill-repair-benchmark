"""Materialize one BenchFlow task. The private answer key is mounted in the verifier only."""

import argparse
import json
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluation"
SPLITS = ("train", "group_00", "group_01", "group_02", "group_03")


def prepare(split, out):
    if split not in SPLITS:
        raise ValueError(split)
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as staging:
        task = Path(staging) / "task"
        env, private = task / "environment", task / "verifier"
        shutil.copytree(ROOT / "environment", env)
        private.mkdir()
        group = "group_00" if split == "train" else split
        spec = json.loads((EVAL / "manifest.json").read_bytes())["groups"][group]
        a, b = spec["target_line"]
        prompt = (ROOT / "task.md").read_text(encoding="utf-8")
        if prompt.count("bus 64 to bus 1501") != 1 or prompt.count("service: verifier") != 1:
            raise ValueError("Unexpected training prompt")
        prompt = prompt.replace("bus 64 to bus 1501", f"bus {a} to bus {b}")
        (task / "task.md").write_text(prompt, encoding="utf-8", newline="\n")
        shutil.copyfile(EVAL / group / "inputs/network.json", env / "network.json")
        for name in ("test.sh", "score.py"):
            shutil.copyfile(ROOT / "verifier" / name, private / name)
        shutil.copyfile(EVAL / group / "verifier/reference.json", private / "reference.json")
        (private / "test.sh").chmod(0o755)
        metadata = {
            "task_id": "energy-market-pricing",
            "split": "train" if group == "group_00" else group,
            "scoring": "correct_node_prices_over_5738",
            "output": "/app/output/report.json",
        }
        (task / "EXPORT.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        task.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=SPLITS, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.split, args.output)
