#!/usr/bin/env python3
"""Download only the pinned public task fixtures needed for generalization."""
from __future__ import annotations

import hashlib
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


COMMIT = "527c39b348bb8f032d43fd200f8b1faa7cb35b99"
REPO = "linyouxue/skill-repair-benchmark"
ROOT = Path(__file__).resolve().parents[1] / "generalization-source"
TASK_TREES = {
    "flink-query": "c637927f913b989e9444edb6988994a2dbcd274b",
    "paper-anonymizer": "397c6f7ab9e25250536f4affd780a2d76e550d6f",
    "reserves-at-risk-calc": "e0c26714ee2f6cadf0c0c370bd8ba85b5f030928",
}
PREFIXES = (
    "diagnosis/", "environment/", "verifier/",
    "evaluation/scale/", "evaluation/stages/", "evaluation/combined/",
    "evaluation/group_01/", "evaluation/group_02/", "evaluation/group_03/",
    "evaluation/group_04/",
)


def fetch(url: str) -> bytes:
    last = None
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SkillOpt-generalization-fetch"})
            with urllib.request.urlopen(req, timeout=90) as response:
                return response.read()
        except Exception as exc:
            last = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"download failed: {url}: {last}")


def download(task: str, item: dict) -> str:
    rel = item["path"]
    target = ROOT / task / rel
    if target.is_file():
        body = target.read_bytes()
    else:
        url = f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/{urllib.parse.quote(task + '/' + rel)}"
        body = fetch(url)
    digest = hashlib.sha1(b"blob " + str(len(body)).encode() + b"\0" + body).hexdigest()
    if digest != item["sha"]:
        raise ValueError(f"Git blob checksum mismatch: {task}/{rel}")
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
    return f"{task}/{rel}"


def main() -> None:
    selected = []
    for task, sha in TASK_TREES.items():
        url = f"https://api.github.com/repos/{REPO}/git/trees/{sha}?recursive=1"
        tree = json.loads(fetch(url))
        if tree.get("truncated"):
            raise RuntimeError(f"truncated tree for {task}")
        for item in tree["tree"]:
            path = item["path"]
            if item["type"] == "blob" and (path in {"task.md", "evaluation/prepare_task.py"} or path.startswith(PREFIXES)):
                selected.append((task, item))
    print(f"Selected {len(selected)} files, {sum(i.get('size', 0) for _, i in selected) / 1048576:.1f} MiB", flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(download, task, item) for task, item in selected]
        for idx, future in enumerate(as_completed(futures), 1):
            name = future.result()
            if idx % 10 == 0 or idx == len(futures):
                print(f"Verified {idx}/{len(futures)} ({name})", flush=True)
    (ROOT / "SOURCE_COMMIT").write_text(COMMIT + "\n", encoding="ascii")


if __name__ == "__main__":
    main()
