"""Export the training records, a three-device question set, or a historical device case."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluation"
GROUPS = tuple(f"group_{i:02}" for i in range(4))


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def import_repair(checkout, target):
    origin = load(ROOT / "source/repair.json")
    git = ["git", "-C", str(checkout)]
    tree = subprocess.check_output(git + ["rev-parse", origin["commit"] + ":" + origin["path"]], text=True).strip()
    if tree != origin["tree"]:
        raise ValueError("Unexpected upstream task tree")
    for name, blob in origin["files"].items():
        if name.startswith("environment/"):
            data = subprocess.check_output(git + ["cat-file", "blob", blob])
        else:
            data = (ROOT / name).read_bytes()
        if hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != blob:
            raise ValueError(f"Upstream file differs from the frozen revision: {name}")
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def export_case(group, device, target):
    shared = EVAL / "shared"
    question = load(EVAL / group / "inputs" / (device + ".json"))
    source = shared / "environment"
    env = target / "environment"
    data = env / "data"
    shutil.copytree(source / "include", data / "include")
    guide, = (source / "guides").glob(device + ".*")
    shutil.copyfile(guide, data / "device-guide.txt")
    shutil.copytree(source / "numbers", data / "numbers")
    evidence = source / "evidence" / device
    if evidence.is_dir() and any(evidence.iterdir()):
        shutil.copytree(evidence, data / "evidence")
    shutil.copyfile(shared / "Dockerfile", env / "Dockerfile")
    for folder in (data, target / "verifier"):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "question.json").write_text(json.dumps(question, indent=2)+"\n", encoding="utf-8")
    prompt = (shared / "task.md").read_text(encoding="utf-8").replace("{device}", device)
    (target / "task.md").write_text(prompt, encoding="utf-8", newline="\n")
    private = target / "verifier"
    for name in ("score.py", "read_submission.py", "test.sh"):
        shutil.copyfile(EVAL / "verifier" / name, private / name)
    scoped = load(EVAL / group / "verifier/expected_output.json")[device]
    (private / "reference.json").write_text(json.dumps(scoped, indent=2)+"\n", encoding="utf-8")


def export_group_questions(group, target):
    source = EVAL / group / "inputs"
    inputs = sorted(source.glob("*.json"))
    if len(inputs) != 3:
        raise ValueError(f"{group} must contain three device questions")
    questions = target / "questions"
    questions.mkdir()
    devices = []
    for path in inputs:
        question = load(path)
        if question["group"] != group or question["device"] != path.stem:
            raise ValueError(f"Question identity differs from its input path: {path.name}")
        shutil.copyfile(path, questions / path.name)
        devices.append({"device": path.stem, "question": f"questions/{path.name}"})
    index = {"group": group, "unit": "three_device_group", "devices": devices}
    (target / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")


def prepare(split, output, device=None, checkout=None):
    if split == "train":
        split = "repair"
    output = Path(output).resolve()
    if output.is_relative_to(ROOT) or output.exists():
        raise ValueError("Choose a new output directory outside the dataset")
    if split == "repair":
        if device is not None:
            raise ValueError("The repair pack includes all three devices in the training group")
    elif split not in GROUPS:
        raise ValueError("Unknown evaluation group")
    elif device is not None and device not in {p.stem for p in (EVAL / split / "inputs").glob("*.json")}:
        raise ValueError("Select a device listed in this group's inputs directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        task = Path(staging) / "task"
        task.mkdir()
        if split == "repair":
            shutil.copytree(ROOT / "diagnosis", task, dirs_exist_ok=True)
        elif device is None:
            export_group_questions(split, task)
        else:
            export_case(split, device, task)
            (task / "verifier/test.sh").chmod(0o755)
        task.rename(output)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("train", "repair", *GROUPS), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--device", help="Device listed in this group's inputs directory")
    parser.add_argument("--skillsbench", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    print(prepare(args.split, args.output, args.device, args.skillsbench))
