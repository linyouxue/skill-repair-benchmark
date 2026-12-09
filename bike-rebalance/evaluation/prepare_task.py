"""Export one bike-rebalance instance with its scorer isolated from the agent."""
import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPLITS = json.loads((ROOT / "evaluation/splits.json").read_text(encoding="utf-8"))
TRAIN = SPLITS["training_group"]
UPSTREAM = SPLITS["upstream_split"]


def prepare(split, case, out):
    out = Path(out)
    if out.exists():
        raise FileExistsError(out)
    if split == UPSTREAM:
        if case is not None:
            raise ValueError("Omit --case for the single historical SkillsBench task.")
        original = ROOT / "result/upstream"
        public = original / "inputs/data.json"
        template = original / "task.md"
    else:
        if split in ("train", TRAIN):
            group = ROOT / "source" / TRAIN
            case = case or SPLITS["diagnosis_case"]
        elif split in SPLITS["test_groups"]:
            group = ROOT / "evaluation" / split
        else:
            raise ValueError(f"Unknown split: {split}")
        refs = json.loads((group / "verifier/reference.json").read_text(encoding="utf-8"))
        if case not in refs:
            raise ValueError(f"Supply --case from {min(refs)} to {max(refs)}.")
        public = group / "inputs" / case / "data.json"
        template = ROOT / "task.md"

    out.mkdir(parents=True)
    env = out / "environment"
    env.mkdir()
    shutil.copytree(ROOT / "environment/skills", env / "skills")
    shutil.copyfile(ROOT / "environment/Dockerfile", env / "Dockerfile")
    shutil.copyfile(public, env / "data.json")
    shutil.copyfile(template, out / "task.md")
    private = out / "verifier"
    if split == UPSTREAM:
        shutil.copytree(original / "verifier", private)
    else:
        private.mkdir()
        shutil.copyfile(public, private / "data.json")
        (private / "reference.json").write_text(json.dumps(refs[case]), encoding="utf-8")
        for filename in ("score.py", "test.sh"):
            shutil.copyfile(ROOT / "verifier" / filename, private / filename)
    (private / "test.sh").chmod(0o755)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("train", TRAIN, *SPLITS["test_groups"], UPSTREAM), required=True)
    parser.add_argument("--case")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.split, args.case, args.output)

