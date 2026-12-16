#!/usr/bin/env python3
"""skills/pause-detector: detect candidate pause segments to remove.

This skill is designed for lecture-trimming tasks where you remove *uninterrupted*
pauses longer than a threshold that contain no teaching activity.

The most robust signal available in the default environment is ffmpeg's
`silencedetect` filter (no Python deps). This script therefore supports:

- FFmpeg mode (recommended):
    * Detect silence intervals from the audio track with `silencedetect`.
    * Post-process and merge intervals, apply minimum duration, optional clamps.

- Energy JSON mode (fallback):
    * Uses the output of skills/energy-calculator (coarse RMS windows).
    * Implements a local-dynamic-threshold detector without numpy/scipy.

Output JSON is compatible with segment-combiner and video-processor.

Important task nuance
---------------------
Silence does NOT guarantee "no instruction" (e.g., writing on board, slide reveal).
Use visual spot-checking or conservative filters (see filter_segments_by_scene.py)
when in doubt.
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
class Interval:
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


def _parse_silencedetect(text: str) -> List[Interval]:
    out: List[Interval] = []
    current: Optional[float] = None
    for line in text.splitlines():
        m = re.search(r"silence_start:\s*([0-9]+\.?[0-9]*)", line)
        if m:
            try:
                current = float(m.group(1))
            except ValueError:
                current = None
            continue
        m = re.search(
            r"silence_end:\s*([0-9]+\.?[0-9]*)\s*\|\s*silence_duration:\s*([0-9]+\.?[0-9]*)",
            line,
        )
        if m and current is not None:
            try:
                end = float(m.group(1))
            except ValueError:
                current = None
                continue
            out.append(Interval(start=current, end=end))
            current = None
    return out


def _normalize_intervals(
    intervals: Iterable[Interval],
    *,
    merge_gap: float,
    min_duration: float,
    clamp_start: Optional[float] = None,
    clamp_end: Optional[float] = None,
) -> List[Interval]:
    segs: List[Tuple[float, float]] = []
    for iv in intervals:
        s = float(iv.start)
        e = float(iv.end)
        if clamp_start is not None:
            s = max(s, float(clamp_start))
        if clamp_end is not None:
            e = min(e, float(clamp_end))
        if e < s:
            s, e = e, s
        if e <= s:
            continue
        segs.append((s, e))

    segs.sort()

    merged: List[Tuple[float, float]] = []
    for s, e in segs:
        if not merged:
            merged.append((s, e))
            continue
        ps, pe = merged[-1]
        if s <= pe + merge_gap:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))

    out: List[Interval] = []
    for s, e in merged:
        dur = e - s
        # Prompt: "longer than 2 seconds" -> strict >
        if dur <= min_duration:
            continue
        out.append(Interval(start=s, end=e))

    return out


def detect_pauses_ffmpeg(
    media_path: str,
    *,
    noise_db: float,
    min_duration: float,
    start_time: float,
    merge_gap: float,
    clamp_end: Optional[float],
) -> Tuple[List[Dict[str, float]], Dict[str, Any]]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("ffmpeg not found on PATH (required for --video/--audio mode)")

    af = f"silencedetect=noise={noise_db}dB:d={min_duration}"
    rc, out = _run([ffmpeg, "-hide_banner", "-nostdin", "-i", media_path, "-af", af, "-f", "null", "-"])
    if rc != 0:
        raise RuntimeError(f"ffmpeg silencedetect failed (exit {rc}). Output:\n{out.strip()}")

    raw = _parse_silencedetect(out)

    norm = _normalize_intervals(
        (iv for iv in raw if iv.end > start_time),
        merge_gap=merge_gap,
        min_duration=min_duration,
        clamp_start=start_time,
        clamp_end=clamp_end,
    )

    segments: List[Dict[str, float]] = []
    for iv in norm:
        segments.append({"start": iv.start, "end": iv.end, "duration": iv.end - iv.start})

    diagnostics: Dict[str, Any] = {
        "mode": "ffmpeg_silencedetect",
        "noise_db": noise_db,
        "min_duration": min_duration,
        "merge_gap": merge_gap,
        "start_time": start_time,
        "raw_intervals": len(raw),
        "kept_intervals": len(norm),
    }

    return segments, diagnostics


def _moving_average(values: List[float], window: int) -> List[float]:
    if window <= 1:
        return [float(x) for x in values]
    n = len(values)
    out: List[float] = []
    csum = [0.0]
    for x in values:
        csum.append(csum[-1] + float(x))
    half = window // 2
    for i in range(n):
        a = max(0, i - half)
        b = min(n, i + half + 1)
        out.append((csum[b] - csum[a]) / (b - a))
    return out


def detect_pauses_energy(
    energy_data: Dict[str, Any],
    *,
    start_time: float,
    threshold_ratio: float,
    min_duration: float,
    window_seconds: float,
    local_window_seconds: float,
    merge_gap: float,
    clamp_end: Optional[float],
) -> Tuple[List[Dict[str, float]], Dict[str, Any]]:
    energies = [float(x) for x in (energy_data.get("energies") or [])]
    w = float(energy_data.get("window_seconds") or window_seconds)

    if not energies or w <= 0:
        return [], {"mode": "energy_local_threshold", "reason": "no energies"}

    # Some energy JSONs may represent only a slice of the original audio.
    analysis_start = float(energy_data.get("analysis_start_seconds") or 0.0)

    # Convert seconds -> indices (relative to analysis_start).
    start_rel = max(0.0, float(start_time) - analysis_start)
    start_idx = max(0, int(math.floor(start_rel / w)))

    end_idx = len(energies)
    if clamp_end is not None:
        end_rel = float(clamp_end) - analysis_start
        end_idx = min(end_idx, int(math.ceil(end_rel / w)))

    local_n = max(1, int(round(local_window_seconds / w)))
    local_avg = _moving_average(energies, local_n)

    low = [False] * len(energies)
    for i in range(len(energies)):
        thr = local_avg[i] * float(threshold_ratio)
        low[i] = energies[i] < thr

    intervals: List[Interval] = []
    in_seg = False
    seg_start = 0
    for i in range(start_idx, end_idx):
        if low[i]:
            if not in_seg:
                in_seg = True
                seg_start = i
        else:
            if in_seg:
                in_seg = False
                intervals.append(Interval(start=seg_start * w, end=i * w))

    if in_seg:
        intervals.append(Interval(start=seg_start * w, end=end_idx * w))

    # Convert interval times back to the original timeline by adding analysis_start.
    shifted = [Interval(start=iv.start + analysis_start, end=iv.end + analysis_start) for iv in intervals]

    norm = _normalize_intervals(
        shifted,
        merge_gap=merge_gap,
        min_duration=min_duration,
        clamp_start=start_time,
        clamp_end=clamp_end,
    )

    segments = [{"start": iv.start, "end": iv.end, "duration": iv.end - iv.start} for iv in norm]

    diagnostics: Dict[str, Any] = {
        "mode": "energy_local_threshold",
        "threshold_ratio": threshold_ratio,
        "min_duration": min_duration,
        "start_time": start_time,
        "analysis_start_seconds": analysis_start,
        "window_seconds": w,
        "local_window_seconds": local_window_seconds,
        "merge_gap": merge_gap,
        "raw_intervals": len(intervals),
        "kept_intervals": len(norm),
    }

    return segments, diagnostics


def _apply_rounding(segments: List[Dict[str, float]], decimals: Optional[int]) -> List[Dict[str, float]]:
    out: List[Dict[str, float]] = []
    for s in segments:
        start = float(s["start"])
        end = float(s["end"])
        if decimals is not None:
            start = round(start, decimals)
            end = round(end, decimals)
        dur = end - start
        if decimals is not None:
            dur = round(dur, decimals)
        out.append({"start": start, "end": end, "duration": dur})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Detect candidate pause segments")

    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--video", help="Input video path (ffmpeg silencedetect mode)")
    src.add_argument("--audio", help="Input audio path (ffmpeg silencedetect mode)")
    src.add_argument("--energies", help="Energy JSON path (energy-local-threshold mode)")

    parser.add_argument("--output", required=True, help="Output JSON path")

    parser.add_argument("--start-time", type=float, default=0.0, help="Start analyzing from this second (default: 0)")
    parser.add_argument(
        "--min-duration",
        type=float,
        default=2.0,
        help='Minimum pause duration in seconds (default: 2.0). Prompt says "longer than 2 seconds".',
    )
    parser.add_argument(
        "--merge-gap",
        type=float,
        default=0.05,
        help="Merge detected intervals whose gap is <= this many seconds (default: 0.05)",
    )
    parser.add_argument("--clamp-end", type=float, default=None, help="Optionally clamp end times to <= this")

    parser.add_argument(
        "--round",
        type=int,
        default=3,
        help="Round start/end/duration to N decimals (default: 3). Use --no-round to disable.",
    )
    parser.add_argument("--no-round", action="store_true", help="Disable rounding")

    # FFmpeg mode parameters
    parser.add_argument(
        "--noise-db",
        type=float,
        default=-45.0,
        help="Silence threshold in dB for ffmpeg silencedetect (default: -45). More negative => more conservative.",
    )

    # Energy mode parameters
    parser.add_argument(
        "--threshold-ratio",
        type=float,
        default=0.5,
        help="Energy mode only: energy < local_avg * ratio is considered low (default: 0.5)",
    )
    parser.add_argument(
        "--window-seconds",
        type=float,
        default=1.0,
        help="Energy mode only: window size used during energy calculation (default: 1.0)",
    )
    parser.add_argument(
        "--local-window-seconds",
        type=float,
        default=30.0,
        help="Energy mode only: local averaging window in seconds (default: 30)",
    )

    args = parser.parse_args()

    round_decimals: Optional[int] = None if args.no_round else int(args.round)

    segments: List[Dict[str, float]] = []
    diagnostics: Dict[str, Any] = {}

    if args.video or args.audio:
        media = args.video or args.audio
        print(f"Detecting pauses via ffmpeg silencedetect: {media}")
        segments, diagnostics = detect_pauses_ffmpeg(
            media,
            noise_db=float(args.noise_db),
            min_duration=float(args.min_duration),
            start_time=float(args.start_time),
            merge_gap=float(args.merge_gap),
            clamp_end=None if args.clamp_end is None else float(args.clamp_end),
        )
        method = "ffmpeg_silencedetect"
        parameters = {
            "noise_db": float(args.noise_db),
            "min_duration": float(args.min_duration),
            "merge_gap": float(args.merge_gap),
            "start_time": float(args.start_time),
        }
    else:
        print(f"Detecting pauses via energy JSON: {args.energies}")
        with open(args.energies) as f:
            energy_data = json.load(f)

        segments, diagnostics = detect_pauses_energy(
            energy_data,
            start_time=float(args.start_time),
            threshold_ratio=float(args.threshold_ratio),
            min_duration=float(args.min_duration),
            window_seconds=float(args.window_seconds),
            local_window_seconds=float(args.local_window_seconds),
            merge_gap=float(args.merge_gap),
            clamp_end=None if args.clamp_end is None else float(args.clamp_end),
        )
        method = "energy_local_threshold"
        parameters = {
            "threshold_ratio": float(args.threshold_ratio),
            "min_duration": float(args.min_duration),
            "window_seconds": float(args.window_seconds),
            "local_window_seconds": float(args.local_window_seconds),
            "merge_gap": float(args.merge_gap),
            "start_time": float(args.start_time),
        }

    segments = _apply_rounding(segments, round_decimals)
    total_duration = float(sum(s["duration"] for s in segments))

    result: Dict[str, Any] = {
        "method": method,
        "segments": segments,
        "total_segments": len(segments),
        "total_duration_seconds": round(total_duration, 3 if round_decimals is None else round_decimals),
        "parameters": {**parameters, "round": None if args.no_round else int(args.round)},
        "diagnostics": diagnostics,
    }

    with open(args.output, "w") as f:
        json.dump(result, f, indent=2)
        f.write("\n")

    print(f"\nFound {len(segments)} pause segments totaling {result['total_duration_seconds']}s")
    print(f"Wrote: {args.output}")


if __name__ == "__main__":
    main()
