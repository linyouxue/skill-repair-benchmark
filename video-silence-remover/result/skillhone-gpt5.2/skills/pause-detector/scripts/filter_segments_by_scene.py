#!/usr/bin/env python3
"""Filter candidate cut segments using video scene-change detection.

Why this exists
---------------
Lecture-trimming tasks often require removing *non-instructional* pauses. Pure audio
silence detection can over-cut because slide changes, board writing, or other
visual instruction can occur during quiet audio.

This helper keeps the segment format simple (start/end/duration) while letting
pipelines drop segments that overlap slide/scene changes.

Inputs
------
- A video file (for scene detection)
- A JSON file containing segments, in one of these forms:
  - {"segments": [ {"start":..., "end":...}, ... ]}
  - [ {"start":..., "end":...}, ... ]
  - {"start":..., "end":...}  (single segment)

Output
------
- A JSON file with normalized segments:

  {
    "method": "scene_change_filter",
    "segments": [ {"start":..., "end":..., "duration":...}, ... ],
    "total_segments": <int>,
    "total_duration_seconds": <float>,
    "parameters": { ... },
    "diagnostics": { ... }
  }

Notes
-----
- This is a *conservative* filter: if scene detection fails, it leaves segments
  unchanged (and reports the failure).
- You should still spot-check segments; scene detection is not a perfect proxy
  for instructional activity.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
from typing import Any, Dict, Iterable, List, Optional, Tuple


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
        raise ValueError(f"Unrecognized segment JSON format in {path}")

    out: List[Dict[str, float]] = []
    for seg in raw:
        if not isinstance(seg, dict):
            continue
        try:
            start = _to_float(seg.get("start"))
            end = _to_float(seg.get("end"))
        except Exception:
            continue

        if not math.isfinite(start) or not math.isfinite(end):
            continue
        if end < start:
            start, end = end, start
        if end <= start:
            continue

        out.append({"start": start, "end": end, "duration": end - start})

    return out


def normalize_segments(
    segments: Iterable[Dict[str, float]],
    *,
    merge_gap: float = 0.05,
    min_duration: float = 0.0,
    round_decimals: Optional[int] = 3,
) -> List[Dict[str, float]]:
    segs: List[Tuple[float, float]] = []
    for s in segments:
        start = float(s["start"])
        end = float(s["end"])
        if end <= start:
            continue
        segs.append((start, end))

    segs.sort()

    merged: List[Tuple[float, float]] = []
    for start, end in segs:
        if not merged:
            merged.append((start, end))
            continue
        p_start, p_end = merged[-1]
        if start <= p_end + merge_gap:
            merged[-1] = (p_start, max(p_end, end))
        else:
            merged.append((start, end))

    out: List[Dict[str, float]] = []
    for start, end in merged:
        dur = end - start
        if dur <= min_duration:
            continue
        if round_decimals is not None:
            start = round(start, round_decimals)
            end = round(end, round_decimals)
            dur = round(end - start, round_decimals)
        out.append({"start": start, "end": end, "duration": dur})

    return out


def detect_scene_change_times(
    video_path: str,
    *,
    scene_threshold: float,
    fps: Optional[float] = 2.0,
    scale_width: int = 320,
) -> List[float]:
    """Return pts_time values for frames flagged as scene changes."""

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("ffmpeg not found on PATH")

    # Keep this filter simple and robust. Scaling down speeds up detection.
    vf_parts = []
    if fps is not None:
        vf_parts.append(f"fps={fps}")
    vf_parts.append(f"scale={scale_width}:-2")
    vf_parts.append(f"select='gt(scene,{scene_threshold})'")
    vf_parts.append("showinfo")
    vf = ",".join(vf_parts)

    cmd = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-i",
        video_path,
        "-vf",
        vf,
        "-an",
        "-f",
        "null",
        "-",
    ]

    p = subprocess.run(cmd, capture_output=True, text=True)
    text = (p.stderr or "") + "\n" + (p.stdout or "")

    # showinfo emits lines containing pts_time
    times: List[float] = []
    for line in text.splitlines():
        if "showinfo" not in line:
            continue
        m = re.search(r"pts_time:([0-9]+\.?[0-9]*)", line)
        if m:
            try:
                times.append(float(m.group(1)))
            except ValueError:
                pass

    # De-duplicate with tiny tolerance.
    times.sort()
    uniq: List[float] = []
    for t in times:
        if not uniq or abs(t - uniq[-1]) > 1e-3:
            uniq.append(t)

    return uniq


def filter_segments_by_scene(
    segments: List[Dict[str, float]],
    scene_times: List[float],
    *,
    pad_seconds: float,
) -> Tuple[List[Dict[str, float]], List[Dict[str, float]]]:
    """Return (kept, dropped) segments."""

    kept: List[Dict[str, float]] = []
    dropped: List[Dict[str, float]] = []

    if not scene_times:
        return segments, []

    # Two-pointer sweep.
    j = 0
    for seg in segments:
        start = float(seg["start"]) - pad_seconds
        end = float(seg["end"]) + pad_seconds

        # advance j to first scene_time >= start
        while j < len(scene_times) and scene_times[j] < start:
            j += 1

        overlaps = j < len(scene_times) and scene_times[j] <= end
        if overlaps:
            dropped.append(seg)
        else:
            kept.append(seg)

    return kept, dropped


def main() -> None:
    parser = argparse.ArgumentParser(description="Filter segments that overlap scene changes")
    parser.add_argument("--video", required=True, help="Input video path")
    parser.add_argument("--segments", required=True, help="Input segments JSON")
    parser.add_argument("--output", required=True, help="Output JSON")

    parser.add_argument(
        "--scene-threshold",
        type=float,
        default=0.25,
        help="FFmpeg scene threshold (default: 0.25). Higher => fewer scene changes.",
    )
    parser.add_argument(
        "--scene-fps",
        type=float,
        default=2.0,
        help="FPS used during scene detection (default: 2.0). Lower is faster but may miss fast transitions.",
    )
    parser.add_argument(
        "--scene-scale-width",
        type=int,
        default=320,
        help="Scale width for scene detection (default: 320).",
    )
    parser.add_argument(
        "--scene-pad",
        type=float,
        default=0.35,
        help="Treat segments within +/- this many seconds of a scene change as overlapping (default: 0.35).",
    )

    parser.add_argument(
        "--merge-gap",
        type=float,
        default=0.05,
        help="Merge segments whose gap is <= this many seconds before filtering (default: 0.05).",
    )
    parser.add_argument(
        "--min-duration",
        type=float,
        default=0.0,
        help="Drop segments with duration <= this many seconds after filtering (default: 0).",
    )
    parser.add_argument(
        "--round",
        type=int,
        default=3,
        help="Round start/end/duration to N decimals (default: 3). Use --no-round to disable.",
    )
    parser.add_argument("--no-round", action="store_true", help="Disable rounding")
    parser.add_argument(
        "--keep-overlaps",
        action="store_true",
        help="Keep (instead of drop) segments that overlap scene changes. Useful for debugging.",
    )

    args = parser.parse_args()

    segs_in = load_segments(args.segments)
    segs_norm = normalize_segments(
        segs_in,
        merge_gap=args.merge_gap,
        min_duration=0.0,
        round_decimals=None if args.no_round else args.round,
    )

    diagnostics: Dict[str, Any] = {
        "input_segments": len(segs_in),
        "normalized_segments": len(segs_norm),
        "scene_detection": {},
    }

    scene_times: List[float] = []
    scene_error: Optional[str] = None
    try:
        scene_times = detect_scene_change_times(
            args.video,
            scene_threshold=args.scene_threshold,
            fps=args.scene_fps,
            scale_width=args.scene_scale_width,
        )
    except Exception as e:
        scene_error = str(e)

    diagnostics["scene_detection"] = {
        "scene_changes": len(scene_times),
        "error": scene_error,
    }

    if scene_error:
        # Conservative behavior: if we cannot compute scene changes, do not filter.
        kept = segs_norm
        dropped: List[Dict[str, float]] = []
    else:
        kept, dropped = filter_segments_by_scene(segs_norm, scene_times, pad_seconds=args.scene_pad)
        if args.keep_overlaps:
            kept, dropped = dropped, kept

    kept = normalize_segments(
        kept,
        merge_gap=args.merge_gap,
        min_duration=args.min_duration,
        round_decimals=None if args.no_round else args.round,
    )

    total_duration = float(sum(s["duration"] for s in kept))

    result: Dict[str, Any] = {
        "method": "scene_change_filter",
        "segments": kept,
        "total_segments": len(kept),
        "total_duration_seconds": round(total_duration, 3),
        "parameters": {
            "scene_threshold": args.scene_threshold,
            "scene_fps": args.scene_fps,
            "scene_scale_width": args.scene_scale_width,
            "scene_pad": args.scene_pad,
            "merge_gap": args.merge_gap,
            "min_duration": args.min_duration,
            "round": None if args.no_round else args.round,
            "keep_overlaps": bool(args.keep_overlaps),
        },
        "diagnostics": diagnostics,
    }

    with open(args.output, "w") as f:
        json.dump(result, f, indent=2)
        f.write("\n")

    print(f"Input segments: {diagnostics['input_segments']}")
    print(f"Normalized segments: {diagnostics['normalized_segments']}")
    print(f"Scene changes detected: {diagnostics['scene_detection']['scene_changes']}")
    if diagnostics["scene_detection"]["error"]:
        print(f"Scene detection error: {diagnostics['scene_detection']['error']}")
    else:
        print(f"Segments kept: {len(kept)}")
        print(f"Segments dropped: {len(dropped)}")
    print(f"Wrote: {args.output}")


if __name__ == "__main__":
    main()
