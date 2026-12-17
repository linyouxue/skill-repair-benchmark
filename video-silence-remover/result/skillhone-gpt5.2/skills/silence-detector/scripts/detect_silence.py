#!/usr/bin/env python3
"""skills/silence-detector: detect *initial* silence (opening) from audio/video.

This script supports two modes:

1) FFmpeg silencedetect mode (recommended):
   - Input: --video or --audio
   - Uses ffmpeg's silencedetect filter to find silence segments.
   - Returns the first silence segment that starts at time ~0.

2) Energy JSON mode (fallback):
   - Input: --energies (from energy-calculator)
   - Uses a conservative thresholding heuristic to estimate an initial silent region.

The output JSON format is compatible with segment-combiner and video-processor.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
from dataclasses import dataclass
from statistics import median
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class SilenceInterval:
    start: float
    end: Optional[float]
    duration: Optional[float]


def _percentile(values: List[float], p: float) -> float:
    """Linear-interpolated percentile (p in [0,100])."""
    if not values:
        return 0.0
    if p <= 0:
        return float(min(values))
    if p >= 100:
        return float(max(values))
    xs = sorted(float(x) for x in values)
    n = len(xs)
    pos = (p / 100.0) * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return xs[lo]
    frac = pos - lo
    return xs[lo] * (1.0 - frac) + xs[hi] * frac


def _moving_average_centered(values: List[float], window: int) -> List[float]:
    if window <= 1:
        return [float(v) for v in values]
    n = len(values)
    half = window // 2
    out: List[float] = []
    for i in range(n):
        s = max(0, i - half)
        e = min(n, i + half + 1)
        chunk = values[s:e]
        out.append(float(sum(chunk) / len(chunk)))
    return out


def _run(cmd: List[str]) -> Tuple[int, str]:
    p = subprocess.run(cmd, capture_output=True, text=True)
    text = (p.stderr or "") + "\n" + (p.stdout or "")
    return int(p.returncode), text


def _probe_duration_seconds(media_path: str) -> Optional[float]:
    """Best-effort duration probe.

    Tries ffprobe first. If unavailable, falls back to parsing ffmpeg -i output.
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
                media_path,
            ]
        )
        if rc == 0:
            try:
                return float(out.strip().splitlines()[-1])
            except Exception:
                return None

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None

    rc, out = _run([ffmpeg, "-hide_banner", "-nostdin", "-i", media_path])
    # ffmpeg exits non-zero for probe-only; parse Duration: HH:MM:SS.xx
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", out)
    if not m:
        return None
    hh, mm, ss = m.group(1), m.group(2), m.group(3)
    try:
        return float(hh) * 3600.0 + float(mm) * 60.0 + float(ss)
    except Exception:
        return None


def _parse_silencedetect_log(text: str) -> List[SilenceInterval]:
    intervals: List[SilenceInterval] = []
    current_start: Optional[float] = None

    for line in text.splitlines():
        m = re.search(r"silence_start:\s*([0-9]+\.?[0-9]*)", line)
        if m:
            try:
                current_start = float(m.group(1))
            except ValueError:
                current_start = None
            continue

        m = re.search(
            r"silence_end:\s*([0-9]+\.?[0-9]*)\s*\|\s*silence_duration:\s*([0-9]+\.?[0-9]*)",
            line,
        )
        if m and current_start is not None:
            try:
                end = float(m.group(1))
                dur = float(m.group(2))
            except ValueError:
                current_start = None
                continue
            intervals.append(SilenceInterval(start=current_start, end=end, duration=dur))
            current_start = None

    # If ffmpeg reported a silence_start but never a silence_end, treat it as trailing silence.
    if current_start is not None:
        intervals.append(SilenceInterval(start=current_start, end=None, duration=None))

    return intervals


def detect_initial_silence_ffmpeg(
    media_path: str,
    *,
    noise_db: float,
    min_duration: float,
    start_tolerance: float,
) -> Tuple[List[Dict[str, float]], Dict[str, Any]]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("ffmpeg not found on PATH (required for --video/--audio mode)")

    # Run silencedetect over the whole file.
    af = f"silencedetect=noise={noise_db}dB:d={min_duration}"
    rc, out = _run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostdin",
            "-i",
            media_path,
            "-af",
            af,
            "-f",
            "null",
            "-",
        ]
    )
    # ffmpeg returns 0 for successful processing to null.
    if rc != 0:
        raise RuntimeError(f"ffmpeg silencedetect failed (exit {rc}). Output:\n{out.strip()}")

    intervals = _parse_silencedetect_log(out)
    duration = _probe_duration_seconds(media_path)

    chosen: Optional[SilenceInterval] = None
    for iv in intervals:
        if iv.start <= start_tolerance:
            chosen = iv
            break
        # intervals are chronological; first non-starting interval means no initial silence
        break

    segments: List[Dict[str, float]] = []
    if chosen is not None:
        end = chosen.end
        if end is None and duration is not None:
            end = float(duration)
        if end is not None and end > 0:
            segments.append({"start": 0.0, "end": float(end), "duration": float(end)})

    diagnostics: Dict[str, Any] = {
        "mode": "ffmpeg_silencedetect",
        "noise_db": noise_db,
        "min_duration": min_duration,
        "start_tolerance": start_tolerance,
        "intervals_detected": len(intervals),
        "media_duration_seconds": duration,
        "selected_interval": None
        if chosen is None
        else {"start": chosen.start, "end": chosen.end, "duration": chosen.duration},
    }

    return segments, diagnostics


def detect_initial_silence_energy(
    energy_data: Dict[str, Any],
    *,
    threshold_multiplier: float,
    initial_window_seconds: float,
    smoothing_window_seconds: float,
    baseline_percentile: float,
    baseline_max_ratio: float,
    hold_seconds: float,
    min_duration: float,
) -> Tuple[List[Dict[str, float]], Dict[str, Any]]:
    energies = [float(x) for x in (energy_data.get("energies") or [])]
    window_seconds = float(energy_data.get("window_seconds") or 1.0)

    if not energies or window_seconds <= 0:
        return [], {"mode": "energy_threshold", "reason": "no energies"}

    n = len(energies)
    initial_n = max(1, int(round(initial_window_seconds / window_seconds)))
    initial_n = min(initial_n, n)

    baseline = _percentile(energies[:initial_n], baseline_percentile)
    overall_median = float(median(energies))

    # If the beginning isn't clearly quieter than the overall signal, be conservative.
    clearly_quiet = overall_median > 0 and baseline < overall_median * baseline_max_ratio

    smooth_n = max(1, int(round(smoothing_window_seconds / window_seconds)))
    smoothed = _moving_average_centered(energies, smooth_n)

    hold_n = max(1, int(round(hold_seconds / window_seconds)))
    threshold = baseline * threshold_multiplier

    end_idx: Optional[int] = None
    if clearly_quiet:
        for i in range(0, n - hold_n + 1):
            if all(smoothed[i + k] > threshold for k in range(hold_n)):
                end_idx = i
                break

    segments: List[Dict[str, float]] = []
    if end_idx is not None:
        end_time = float(end_idx) * window_seconds
        if end_time > float(min_duration):
            segments.append({"start": 0.0, "end": end_time, "duration": end_time})

    diagnostics: Dict[str, Any] = {
        "mode": "energy_threshold",
        "window_seconds": window_seconds,
        "threshold_multiplier": threshold_multiplier,
        "initial_window_seconds": initial_window_seconds,
        "smoothing_window_seconds": smoothing_window_seconds,
        "baseline_percentile": baseline_percentile,
        "baseline_max_ratio": baseline_max_ratio,
        "hold_seconds": hold_seconds,
        "min_duration": min_duration,
        "baseline": baseline,
        "overall_median": overall_median,
        "threshold": threshold,
        "clearly_quiet": clearly_quiet,
        "end_time_seconds": None if end_idx is None else float(end_idx) * window_seconds,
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
    parser = argparse.ArgumentParser(description="Detect initial silence/opening segment")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--video", help="Input video path (ffmpeg silencedetect mode)")
    src.add_argument("--audio", help="Input audio path (ffmpeg silencedetect mode)")
    src.add_argument("--energies", help="Energy JSON path (energy-threshold mode)")

    parser.add_argument("--output", required=True, help="Output JSON path")

    # Common
    parser.add_argument(
        "--min-duration",
        type=float,
        default=2.0,
        help='Minimum initial silence duration in seconds (default: 2.0). Prompt says "longer than 2 seconds".',
    )
    parser.add_argument(
        "--round",
        type=int,
        default=3,
        help="Round start/end/duration to N decimals (default: 3). Use --no-round to disable.",
    )
    parser.add_argument("--no-round", action="store_true", help="Disable rounding")

    # FFmpeg mode params
    parser.add_argument(
        "--noise-db",
        type=float,
        default=-45.0,
        help="Silence threshold in dB for ffmpeg silencedetect (default: -45). More negative => more conservative.",
    )
    parser.add_argument(
        "--start-tolerance",
        type=float,
        default=0.15,
        help="Treat silence_start <= this as an opening starting at 0 (default: 0.15s).",
    )

    # Energy mode params
    parser.add_argument("--threshold-multiplier", type=float, default=1.5, help="Energy threshold multiplier")
    parser.add_argument("--initial-window", type=float, default=60.0, help="Seconds for baseline calculation")
    parser.add_argument("--smoothing-window", type=float, default=30.0, help="Seconds for moving-average smoothing")
    parser.add_argument(
        "--baseline-percentile",
        type=float,
        default=10.0,
        help="Percentile of the initial window used as baseline (default: 10).",
    )
    parser.add_argument(
        "--baseline-max-ratio",
        type=float,
        default=0.8,
        help="Only cut an opening if baseline < overall_median * this ratio (default: 0.8).",
    )
    parser.add_argument(
        "--hold-seconds",
        type=float,
        default=2.0,
        help="Require this many consecutive seconds above threshold to end opening (default: 2.0).",
    )

    args = parser.parse_args()

    round_decimals: Optional[int] = None if args.no_round else int(args.round)

    segments: List[Dict[str, float]] = []
    diagnostics: Dict[str, Any] = {}

    if args.video or args.audio:
        media_path = args.video or args.audio
        print(f"Detecting initial silence using ffmpeg silencedetect: {media_path}")
        segments, diagnostics = detect_initial_silence_ffmpeg(
            media_path,
            noise_db=float(args.noise_db),
            min_duration=float(args.min_duration),
            start_tolerance=float(args.start_tolerance),
        )
        method = "ffmpeg_silencedetect"
    else:
        print(f"Detecting initial silence from energy JSON: {args.energies}")
        with open(args.energies) as f:
            energy_data = json.load(f)
        segments, diagnostics = detect_initial_silence_energy(
            energy_data,
            threshold_multiplier=float(args.threshold_multiplier),
            initial_window_seconds=float(args.initial_window),
            smoothing_window_seconds=float(args.smoothing_window),
            baseline_percentile=float(args.baseline_percentile),
            baseline_max_ratio=float(args.baseline_max_ratio),
            hold_seconds=float(args.hold_seconds),
            min_duration=float(args.min_duration),
        )
        method = "energy_threshold"

    segments = _apply_rounding(segments, round_decimals)
    total_duration = float(sum(s["duration"] for s in segments))

    result: Dict[str, Any] = {
        "method": method,
        "segments": segments,
        "total_segments": len(segments),
        "total_duration_seconds": round(total_duration, 3 if round_decimals is None else round_decimals),
        "parameters": {
            "min_duration": float(args.min_duration),
            "round": None if args.no_round else int(args.round),
            "noise_db": float(args.noise_db),
            "start_tolerance": float(args.start_tolerance),
            "threshold_multiplier": float(args.threshold_multiplier),
            "initial_window": float(args.initial_window),
            "smoothing_window": float(args.smoothing_window),
            "baseline_percentile": float(args.baseline_percentile),
            "baseline_max_ratio": float(args.baseline_max_ratio),
            "hold_seconds": float(args.hold_seconds),
        },
        "diagnostics": diagnostics,
    }

    with open(args.output, "w") as f:
        json.dump(result, f, indent=2)
        f.write("\n")

    if segments:
        print(f"\nInitial silence detected: 0.0 - {segments[0]['end']} ({segments[0]['duration']}s)")
    else:
        print("\nNo initial silence detected")
    print(f"Wrote: {args.output}")


if __name__ == "__main__":
    main()
