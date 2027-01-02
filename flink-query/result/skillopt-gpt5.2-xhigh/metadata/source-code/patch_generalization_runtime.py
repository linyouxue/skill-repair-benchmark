#!/usr/bin/env python3
"""Apply documented infrastructure-only fixes to an exported task image."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "experiments" / "gpt52-generalization-20261211" / "shared_uv_cache"
OFFICIAL_FLINK = "https://archive.apache.org/dist/flink/flink-1.20.3/flink-1.20.3-bin-scala_2.12.tgz"
OLD_FLINK = "https://mirrors.tuna.tsinghua.edu.cn/apache/flink/flink-1.20.3/flink-1.20.3-bin-scala_2.12.tgz"
FAST_FLINK = "https://repo.huaweicloud.com/repository/apache/flink/flink-1.20.3/flink-1.20.3-bin-scala_2.12.tgz"
UV_BINARY = ROOT / "experiments" / "gpt52-generalization-20261211" / "infra_bin" / "uv-linux-aarch64"
UV_SHA256 = "224846bc327b2df84b999b767b38029499b22f645cf62483e2486c1d1936ad50"


def patch(task: str, task_root: Path) -> None:
    dockerfile = task_root / "environment" / "Dockerfile"
    text = dockerfile.read_text(encoding="utf-8")
    changes = []
    if task == "flink-query":
        if OLD_FLINK in text or OFFICIAL_FLINK in text:
            text = text.replace(OLD_FLINK, FAST_FLINK).replace(OFFICIAL_FLINK, FAST_FLINK)
            changes.append("Use reachable mirror for the same Flink 1.20.3 binary; original SHA-512 check is unchanged.")
        elif FAST_FLINK not in text:
            raise ValueError("Unexpected Flink download URL")
    elif task == "reserves-at-risk-calc":
        old = "python3 python3-openpyxl libreoffice-calc curl \\\n"
        new = "python3 python3-openpyxl libreoffice-calc curl ca-certificates \\\n"
        if old in text:
            text = text.replace(old, new)
            changes.append("Install CA certificates needed by the benchmark agent installer.")
        elif new not in text:
            raise ValueError("Unexpected reserves package list")
    elif task == "paper-anonymizer":
        if hashlib.sha256(UV_BINARY.read_bytes()).hexdigest() != UV_SHA256:
            raise ValueError("Preinstalled uv binary does not match the verified SHA-256")
        target = task_root / "environment" / "uv-linux-aarch64"
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != UV_SHA256:
            shutil.copy2(UV_BINARY, target)
        uv_layer = 'COPY --chmod=0755 uv-linux-aarch64 /root/.local/bin/uv\nENV PATH="/root/.local/bin:${PATH}"\n'
        if uv_layer not in text:
            if not text.startswith("FROM ubuntu:24.04\n"):
                raise ValueError("Unexpected paper Dockerfile base image")
            text = text.replace("FROM ubuntu:24.04\n", "FROM ubuntu:24.04\n" + uv_layer, 1)
            changes.append("Preinstall a SHA-256-verified aarch64 uv binary to avoid corrupted network wheel downloads during agent setup.")
    else:
        raise ValueError(task)
    cache = CACHE if task == "paper-anonymizer" else CACHE.parent / "uv_cache" / task
    cache.mkdir(parents=True, exist_ok=True)
    compose = task_root / "environment" / "docker-compose.yaml"
    mount = f"      - {cache}:/root/.cache/uv\n"
    if compose.exists():
        compose_text = compose.read_text(encoding="utf-8")
        marker = "services:\n  main:\n    volumes:\n"
        if marker not in compose_text:
            raise ValueError(f"Unexpected compose layout: {compose}")
        if task != "paper-anonymizer":
            compose_text = compose_text.replace(f"      - {CACHE}:/root/.cache/uv\n", "")
        if mount not in compose_text:
            compose.write_text(compose_text.replace(marker, marker + mount, 1), encoding="utf-8")
            changes.append("Reuse the uv package cache within this task; separate task caches prevent parallel installer lock conflicts.")
    else:
        compose.write_text("services:\n  main:\n    volumes:\n" + mount, encoding="utf-8")
        changes.append("Share only the uv package cache between runs; task inputs and outputs stay isolated.")
    if changes:
        dockerfile.write_text(text, encoding="utf-8")
    (task_root / "INFRA_PATCH.json").write_text(json.dumps({
        "task_id": task, "changes": changes,
        "data_and_verifier_unchanged": True,
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", required=True)
    parser.add_argument("--task-root", type=Path, required=True)
    args = parser.parse_args()
    patch(args.task, args.task_root)
