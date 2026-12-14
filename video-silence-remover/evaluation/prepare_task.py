"""Export just one independent classroom task with its private verifier."""
import argparse
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
TASK_ID = "video-silence-remover"


def prepare(split, output, case=None):
    items = json.loads((ROOT / "source/snapshot.json").read_text(encoding="utf-8"))["clips"]
    candidates = [r for r in items if r["split"] == split]
    if split == "train" and case:
        raise ValueError("train already identifies exactly one clip")
    if split != "train":
        candidates = [r for r in candidates if r["case"] == case]
    if len(candidates) != 1:
        raise ValueError(f"Choose one held-out case for {split}. See evaluation/README.md.")
    clip = candidates[0]
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new task directory: {output}")
    env = output / "environment"
    verifier = output / "verifier"
    (env / "data").mkdir(parents=True)
    verifier.mkdir()
    shutil.copyfile(ROOT / clip["input"], env / "data/input_video.mp4")
    shutil.copyfile(ROOT / "environment/Dockerfile", env / "Dockerfile")
    shutil.copytree(ROOT / "environment/skills", env / "skills")
    shutil.copyfile(ROOT / clip["expected_output"], verifier / "expected_output.json")
    for name in ("test.sh", "score_accuracy.py"):
        shutil.copyfile(ROOT / "verifier" / name, verifier / name)
    (verifier / "test.sh").chmod(0o755)
    prompt = (ROOT / "task.md").read_text(encoding="utf-8")
    prompt = prompt.replace("approximately 10 minutes", f"approximately {clip['nominal_minutes']} minutes")
    (output / "task.md").write_text(prompt, encoding="utf-8", newline="\n")
    metadata = {"task_id": TASK_ID, "split": split, "case": clip["case"],
                "nominal_minutes": clip["nominal_minutes"], "items": clip["gt_count"],
                "output": ["/root/compressed_video.mp4", "/root/compression_report.json"]}
    (output / "EXPORT.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", required=True, choices=["train", "group_00", "group_01", "group_02", "group_03"])
    parser.add_argument("--case", choices=["case_01", "case_02", "case_03"])
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(prepare(args.split, args.output, args.case))
