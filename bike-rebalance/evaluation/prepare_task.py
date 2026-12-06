"""Export the original SkillsBench task or a single paired test instance."""
import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GROUPS = ("group_00", "group_01", "group_02", "group_03")


def prepare(split, case, out):
    if out.exists():
        raise FileExistsError(out)
    if split != "train":
        group = ROOT / "evaluation" / split
        refs = json.loads((group/"verifier/reference.json").read_text(encoding="utf-8"))
        if case not in refs:
            raise ValueError(f"Supply a case identifier from {min(refs)} to {max(refs)}")
    out.mkdir(parents=True)
    env = out / "environment"
    shutil.copytree(ROOT / "environment", env)
    prompt = (ROOT/"task.md").read_text(encoding="utf-8")
    private = out / "verifier"
    if split == "train":
        shutil.copytree(ROOT/"verifier", private)
    else:
        private.mkdir()
        public = group/"inputs"/case/"data.json"
        shutil.copyfile(public, env/"data.json")
        shutil.copyfile(public, private/"data.json")
        (private/"reference.json").write_text(json.dumps(refs[case]), encoding="utf-8")
        shutil.copyfile(ROOT/"evaluation/score.py", private/"score.py")
        shutil.copyfile(ROOT/"evaluation/test.sh", private/"test.sh")
        prompt += ("\nFor this instance, minimize the stated objective. Each of the 15 station entries "
                   "earns one point for its optimal net quantity supported by your feasible route and "
                   "consistent station totals. One point is awarded for achieving the optimal cost "
                   "with a consistent summary. Report distance and objective to at least six decimals.\n")
    (out/"task.md").write_text(prompt, encoding="utf-8", newline="\n")
    (private/"test.sh").chmod(0o755)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("train", *GROUPS), required=True)
    parser.add_argument("--case")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.split, args.case, args.output)
