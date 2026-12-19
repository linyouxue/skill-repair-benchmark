#!/usr/bin/env python3
"""Resume the saved paper repair gate, then run all frozen paper groups."""
from pathlib import Path
import subprocess
import argparse

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / "skill-repair-benchmark" / ".venv" / "bin" / "python"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", default="paper-anonymizer", choices=("paper-anonymizer", "reserves-at-risk-calc", "flink-query"))
    task = parser.parse_args().task
    rc = subprocess.run([str(PYTHON), str(ROOT / "scripts" / "recover_generalization_paper_gate.py"), "--task", task], cwd=ROOT).returncode
    if rc:
        return rc
    return subprocess.run([
        str(PYTHON), str(ROOT / "scripts" / "run_generalization_pipeline.py"),
        "--task", task,
    ], cwd=ROOT).returncode


if __name__ == "__main__":
    raise SystemExit(main())
