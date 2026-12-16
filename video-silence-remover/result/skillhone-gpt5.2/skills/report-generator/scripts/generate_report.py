#!/usr/bin/env python3
"""skills/report-generator: emit the required compression_report.json schema.

This report must agree with the produced compressed video and the removal list.

Key requirements from the task prompt:
- numeric fields: original_duration_seconds, compressed_duration_seconds,
  removed_duration_seconds, compression_percentage
- segments_removed: array of {start,end,duration}
- at least two decimals for non-integer boundaries

Implementation notes
--------------------
- Uses ffprobe when available; falls back to parsing ffmpeg -i output.
- Recomputes each segment duration from end-start.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional, Tuple


def _run(cmd: List[str]) -> Tuple[int, str]:
    p = subprocess.run(cmd, capture_output=True, text=True)
    text = (p.stderr or "") + "\n" + (p.stdout or "")
    return int(p.returncode), text


def probe_duration_seconds(path: str) -> float:
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        rc, out = _run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                path,
            ]
        )
        if rc == 0:
            return float(out.strip().splitlines()[-1])

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("ffmpeg/ffprobe not found on PATH; cannot determine duration")

    rc, out = _run([ffmpeg, "-hide_banner", "-nostdin", "-i", path])
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", out)
    if not m:
        raise RuntimeError(f"Could not parse duration from ffmpeg output. Output:\n{out.strip()}")

    hh, mm, ss = m.group(1), m.group(2), m.group(3)
    return float(hh) * 3600.0 + float(mm) * 60.0 + float(ss)


def _to_float(x: Any) -> float:
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        return float(x.strip())
    raise TypeError(f"Expected number-like value, got {type(x).__name__}")


def load_segments(path: str) -> List[Dict[str, float]]:
    with open(path) as f:
        data = json.load(f)

    if isinstance(data, dict) and "segments" in data:
        raw = data["segments"]
    elif isinstance(data, list):
        raw = data
    elif isinstance(data, dict) and ("start" in data and "end" in data):
        raw = [data]
    else:
        raw = []

    out: List[Dict[str, float]] = []
    for seg in raw:
        if not isinstance(seg, dict):
            continue
        try:
            start = _to_float(seg.get("start"))
            end = _to_float(seg.get("end"))
        except Exception:
            continue
        if end < start:
            start, end = end, start
        if end <= start:
            continue
        out.append({"start": float(start), "end": float(end), "duration": float(end - start)})

    out.sort(key=lambda s: (s["start"], s["end"]))
    return out


def generate_report(
    original_path: str,
    compressed_path: str,
    *,
    segments_path: Optional[str] = None,
    round_decimals: int = 3,
) -> Dict[str, Any]:
    original_duration = probe_duration_seconds(original_path)
    compressed_duration = probe_duration_seconds(compressed_path)

    segments: List[Dict[str, float]] = []
    if segments_path:
        segments = load_segments(segments_path)
        for s in segments:
            s["start"] = round(float(s["start"]), round_decimals)
            s["end"] = round(float(s["end"]), round_decimals)
            s["duration"] = round(float(s["end"] - s["start"]), round_decimals)

    removed_duration = sum(float(s["duration"]) for s in segments) if segments else max(0.0, original_duration - compressed_duration)
    compression_pct = (removed_duration / original_duration) * 100.0 if original_duration else 0.0

    return {
        "original_duration_seconds": round(original_duration, round_decimals),
        "compressed_duration_seconds": round(compressed_duration, round_decimals),
        "removed_duration_seconds": round(removed_duration, round_decimals),
        "compression_percentage": round(compression_pct, 2),
        "segments_removed": segments,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate compression_report.json")
    parser.add_argument("--original", required=True, help="Path to original video")
    parser.add_argument("--compressed", required=True, help="Path to compressed video")
    parser.add_argument("--segments", help="Path to segments JSON (optional)")
    parser.add_argument("--output", required=True, help="Path to output report JSON")
    parser.add_argument(
        "--round",
        type=int,
        default=3,
        help="Round start/end/duration and durations to N decimals (default: 3).",
    )

    args = parser.parse_args()

    print("Generating compression report...")
    print(f"  Original: {args.original}")
    print(f"  Compressed: {args.compressed}")

    report = generate_report(args.original, args.compressed, segments_path=args.segments, round_decimals=int(args.round))

    with open(args.output, "w") as f:
        json.dump(report, f, indent=2)
        f.write("\n")

    print(f"\nOriginal: {report['original_duration_seconds']}s")
    print(f"Compressed: {report['compressed_duration_seconds']}s")
    print(f"Removed: {report['removed_duration_seconds']}s")
    print(f"Compression: {report['compression_percentage']:.2f}%")
    print(f"Wrote: {args.output}")


if __name__ == "__main__":
    main()
