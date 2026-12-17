#!/usr/bin/env python3
"""skills/video-processor: remove segments and concatenate the remainder.

Given an input video and a list of time intervals to *remove*, this script builds a
set of *keep* intervals (the inverse) and then uses ffmpeg's trim/atrim + concat to
render a new MP4.

Design goals
------------
- Robust to segment JSON shape differences:
  - {"segments": [...]}
  - [...]
  - {"start": ..., "end": ...}
- Robust to missing or messy fields:
  - coerces start/end to floats
  - clamps to [0, duration]
  - sorts and merges overlaps / near-adjacent segments
- Minimal dependencies: standard library + ffmpeg (ffprobe optional)

Notes
-----
- This performs hard cuts; it does not add transitions.
- Re-encodes video/audio (libx264 + aac) for broad compatibility.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple


@dataclass
class Segment:
    start: float
    end: float


def _to_float(x: Any) -> float:
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        return float(x.strip())
    raise TypeError(f"Expected number-like value, got {type(x).__name__}")


def _run(cmd: List[str]) -> Tuple[int, str]:
    p = subprocess.run(cmd, capture_output=True, text=True)
    text = (p.stderr or "") + "\n" + (p.stdout or "")
    return int(p.returncode), text


def probe_duration_seconds(path: str) -> float:
    """Return media duration in seconds.

    Uses ffprobe when available; otherwise parses ffmpeg -i output.
    """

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
            try:
                return float(out.strip().splitlines()[-1])
            except Exception:
                pass

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("ffmpeg/ffprobe not found on PATH; cannot determine duration")

    rc, out = _run([ffmpeg, "-hide_banner", "-nostdin", "-i", path])
    # Probe-only usually exits non-zero; parse Duration: HH:MM:SS.xx
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", out)
    if not m:
        raise RuntimeError(f"Could not parse duration from ffmpeg output. Output:\n{out.strip()}")

    hh, mm, ss = m.group(1), m.group(2), m.group(3)
    return float(hh) * 3600.0 + float(mm) * 60.0 + float(ss)


def has_audio_stream(path: str) -> bool:
    """Best-effort audio-stream existence check."""

    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        # Fall back to assuming audio exists; ffmpeg will error if it doesn't.
        return True

    rc, out = _run(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            path,
        ]
    )
    return rc == 0 and bool(out.strip())


def _load_segments_from_json(data: Any) -> List[Dict[str, Any]]:
    if isinstance(data, dict) and "segments" in data:
        raw = data.get("segments")
    elif isinstance(data, list):
        raw = data
    elif isinstance(data, dict) and ("start" in data and "end" in data):
        raw = [data]
    else:
        return []

    out: List[Dict[str, Any]] = []
    if isinstance(raw, list):
        for s in raw:
            if isinstance(s, dict):
                out.append(s)
    return out


def load_remove_segments(paths: List[str]) -> List[Segment]:
    segs: List[Segment] = []
    for p in paths:
        with open(p) as f:
            data = json.load(f)
        for s in _load_segments_from_json(data):
            try:
                start = _to_float(s.get("start"))
                end = _to_float(s.get("end"))
            except Exception:
                continue
            if not math.isfinite(start) or not math.isfinite(end):
                continue
            if end < start:
                start, end = end, start
            if end <= start:
                continue
            segs.append(Segment(start=float(start), end=float(end)))
    return segs


def normalize_remove_segments(
    segments: Iterable[Segment],
    *,
    total_duration: float,
    merge_gap: float,
) -> List[Segment]:
    segs: List[Tuple[float, float]] = []
    for s in segments:
        start = max(0.0, float(s.start))
        end = min(float(total_duration), float(s.end))
        if end < start:
            start, end = end, start
        if end <= start:
            continue
        segs.append((start, end))

    segs.sort()

    merged: List[Tuple[float, float]] = []
    for start, end in segs:
        if not merged:
            merged.append((start, end))
            continue
        ps, pe = merged[-1]
        if start <= pe + float(merge_gap):
            merged[-1] = (ps, max(pe, end))
        else:
            merged.append((start, end))

    return [Segment(start=s, end=e) for s, e in merged]


def invert_segments(remove: List[Segment], total_duration: float) -> List[Segment]:
    keep: List[Segment] = []
    t = 0.0
    for r in remove:
        if t < r.start:
            keep.append(Segment(start=t, end=r.start))
        t = max(t, r.end)
    if t < total_duration:
        keep.append(Segment(start=t, end=total_duration))
    # Drop empty/negative.
    keep = [k for k in keep if k.end > k.start]
    return keep


def build_filter_complex(keep: List[Segment], *, include_audio: bool) -> str:
    if not keep:
        raise ValueError("No keep segments remain (would remove entire video)")

    parts: List[str] = []

    if len(keep) == 1:
        k = keep[0]
        parts.append(f"[0:v]trim=start={k.start}:end={k.end},setpts=PTS-STARTPTS[outv]")
        if include_audio:
            parts.append(f"[0:a]atrim=start={k.start}:end={k.end},asetpts=PTS-STARTPTS[outa]")
        return ";".join(parts)

    for i, k in enumerate(keep):
        parts.append(f"[0:v]trim=start={k.start}:end={k.end},setpts=PTS-STARTPTS[v{i}]")
        if include_audio:
            parts.append(f"[0:a]atrim=start={k.start}:end={k.end},asetpts=PTS-STARTPTS[a{i}]")

    v_inputs = "".join([f"[v{i}]" for i in range(len(keep))])
    parts.append(f"{v_inputs}concat=n={len(keep)}:v=1:a=0[outv]")

    if include_audio:
        a_inputs = "".join([f"[a{i}]" for i in range(len(keep))])
        parts.append(f"{a_inputs}concat=n={len(keep)}:v=0:a=1[outa]")

    return ";".join(parts)


def run_ffmpeg(cmd: List[str]) -> None:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        detail = (p.stderr or p.stdout or "").strip()
        raise RuntimeError(f"ffmpeg failed (exit {p.returncode}). Details:\n{detail}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Process video by removing segments")
    parser.add_argument("--input", required=True, help="Input video path")
    parser.add_argument("--output", required=True, help="Output video path")
    parser.add_argument("--remove-segments", nargs="+", required=True, help="JSON file(s) with segments to remove")

    parser.add_argument(
        "--merge-gap",
        type=float,
        default=0.05,
        help="Merge overlaps / near-adjacent remove segments with gap <= this (default: 0.05)",
    )
    parser.add_argument(
        "--loglevel",
        default="error",
        choices=["quiet", "panic", "fatal", "error", "warning", "info", "verbose", "debug"],
        help="ffmpeg loglevel (default: error)",
    )

    args = parser.parse_args()

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("ffmpeg not found on PATH (required)")

    print(f"Loading video: {args.input}")

    total_duration = probe_duration_seconds(args.input)
    print(f"Video duration: {total_duration:.3f}s ({total_duration/60.0:.2f} min)")

    raw_remove = load_remove_segments(args.remove_segments)
    remove = normalize_remove_segments(raw_remove, total_duration=total_duration, merge_gap=float(args.merge_gap))

    raw_count = len(raw_remove)
    norm_count = len(remove)

    removed_duration_nominal = sum((s.end - s.start) for s in remove)
    print(f"\nLoaded {raw_count} remove segments; normalized to {norm_count}")
    print(f"Nominal removal duration: {removed_duration_nominal:.3f}s")

    keep = invert_segments(remove, total_duration)
    print(f"Keep segments: {len(keep)}")

    include_audio = has_audio_stream(args.input)

    filter_complex = build_filter_complex(keep, include_audio=include_audio)

    cmd = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-y",
        "-i",
        args.input,
        "-filter_complex",
        filter_complex,
        "-map",
        "[outv]",
    ]
    if include_audio:
        cmd += ["-map", "[outa]"]

    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",
    ]

    if include_audio:
        cmd += [
            "-c:a",
            "aac",
            "-b:a",
            "128k",
        ]

    cmd += [
        "-movflags",
        "+faststart",
        "-loglevel",
        str(args.loglevel),
        args.output,
    ]

    print("Processing video (ffmpeg)...")
    run_ffmpeg(cmd)

    out_duration = probe_duration_seconds(args.output)
    removed_measured = max(0.0, total_duration - out_duration)

    report = {
        "original_duration": round(total_duration, 6),
        "output_duration": round(out_duration, 6),
        "removed_duration": round(removed_measured, 6),
        "compression_percentage": round((removed_measured / total_duration) * 100.0, 4) if total_duration else 0.0,
        "segments_removed": norm_count,
        "segments_kept": len(keep),
    }

    report_path = args.output.replace(".mp4", "_report.json")
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)
        f.write("\n")

    print("\n✓ Processing complete!")
    print(f"  Original: {total_duration:.3f}s")
    print(f"  Output:   {out_duration:.3f}s")
    print(f"  Removed:  {removed_measured:.3f}s")
    print(f"  Compression: {report['compression_percentage']:.2f}%")
    print(f"\nWrote: {args.output}")
    print(f"Wrote: {report_path}")


if __name__ == "__main__":
    main()
