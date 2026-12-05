"""Export the original five-question task or a paired two-question evaluation split."""
import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPLITS = ("train", "group_00", "group_01", "group_02", "group_03")


def prepare(split, out):
    if out.exists():
        raise FileExistsError(out)
    env, private = out / "environment", out / "verifier"
    shutil.copytree(ROOT/"environment", env)
    prompt = (ROOT/"task.md").read_text(encoding="utf-8")
    if split == "train":
        shutil.copytree(ROOT/"verifier", private)
    else:
        group = ROOT/"evaluation"/split
        shutil.copyfile(group/"inputs/thermocouples.csv", env/"data/thermocouples.csv")
        private.mkdir()
        shutil.copyfile(ROOT/"evaluation/test.sh", private/"test.sh")
        shutil.copyfile(ROOT/"verifier/score.py", private/"score.py")
        shutil.copyfile(group/"verifier/reference.json", private/"reference.json")
        prompt = prompt.split("\nQuestion 3:", 1)[0].rstrip()
        prompt += ("\n\nSubmit one Q1 and one Q2 record per run. Use the probe with the highest eligible "
                   "preheat slope and the probe with the lowest TAL (in seconds, rounded to two decimals). "
                   "For ties choose the lexicographically smallest tc_id. Use the rounded ramp rate "
                   "to mark a violation if it exceeds the limit. Compute from all probes "
                   "and time points in the supplied thermocouples.csv.\n")
    (out/"task.md").write_text(prompt, encoding="utf-8", newline="\n")
    (private/"test.sh").chmod(0o755)
    manifest = {"task_id": "manufacturing-equipment-maintenance", "split": split,
                "scoring": "upstream_5_questions" if split == "train" else "correct_fields_over_360",
                "output": "/app/output"}
    (out/"EXPORT.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=SPLITS, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.split, args.output)
