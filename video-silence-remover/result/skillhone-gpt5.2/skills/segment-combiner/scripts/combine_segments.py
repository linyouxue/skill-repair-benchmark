#!/usr/bin/env python3
"""skills/segment-combiner: combine + normalize segment lists.

This script is intentionally tolerant of segment JSON formats produced by different
steps in a video-editing pipeline:

- {"segments": [ ... ]}
- [ ... ]
- {"start": ..., "end": ...} (single segment)

It will:
- coerce start/end/duration to floats
- clamp/repair obvious issues (end < start)
- sort segments
- merge overlaps and near-adjacent segments
- recompute durations from start/end

The output format is always:

{
  "segments": [ {"start": ..., "end": ..., "duration": ...}, ... ],
  "total_segments": <int>,
  "total_duration_seconds": <float>
}
"""

from __future__ import annotations

import argparse
import json
import math
from typing import Any, Dict, Iterable, List, Optional


def _to_float(x: Any) -> float:
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        return float(x.strip())
    raise TypeError(f"Expected number-like value, got {type(x).__name__}")


def load_segments(path: str) -> List[Dict[str, float]]:
    """Load a list of {start,end,duration} dicts from a JSON file."""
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

        # Repair common authoring mistake.
        if end < start:
            start, end = end, start

        # Ignore empty / negative segments.
        if end <= start:
            continue

        out.append({"start": start, "end": end, "duration": end - start})

    return out


def normalize_segments(
    segments: Iterable[Dict[str, float]],
    *,
    merge_gap: float = 0.05,
    min_duration: float = 0.0,
    clamp_start: Optional[float] = None,
    clamp_end: Optional[float] = None,
    round_decimals: Optional[int] = 3,
) -> List[Dict[str, float]]:
    """Sort, clamp, merge, and duration-normalize segments."""
    segs: List[Dict[str, float]] = []

    for s in segments:
        start = float(s["start"])
        end = float(s["end"])

        if clamp_start is not None:
            start = max(start, clamp_start)
        if clamp_end is not None:
            end = min(end, clamp_end)

        if end <= start:
            continue

        segs.append({"start": start, "end": end})

    segs.sort(key=lambda x: (x["start"], x["end"]))

    merged: List[Dict[str, float]] = []
    for seg in segs:
        if not merged:
            merged.append(seg)
            continue

        prev = merged[-1]
        if seg["start"] <= prev["end"] + merge_gap:
            prev["end"] = max(prev["end"], seg["end"])
        else:
            merged.append(seg)

    out: List[Dict[str, float]] = []
    for seg in merged:
        start = seg["start"]
        end = seg["end"]
        dur = end - start

        # For lecture trimming tasks, callers typically want strictly greater than
        # the threshold ("longer than 2 seconds"). Keep the strictness here too.
        if dur <= min_duration:
            continue

        if round_decimals is not None:
            start = round(start, round_decimals)
            end = round(end, round_decimals)
            dur = round(end - start, round_decimals)

        out.append({"start": start, "end": end, "duration": dur})

    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Combine segment detection results")
    parser.add_argument("--segments", nargs="+", required=True, help="Segment JSON files to combine")
    parser.add_argument("--output", required=True, help="Path to output JSON")

    parser.add_argument(
        "--merge-gap",
        type=float,
        default=0.05,
        help="Merge segments whose gap is <= this many seconds (default: 0.05)",
    )
    parser.add_argument(
        "--min-duration",
        type=float,
        default=0.0,
        help="Drop segments with duration <= this many seconds (default: 0)",
    )
    parser.add_argument("--clamp-start", type=float, default=None, help="Clamp starts to be >= this")
    parser.add_argument("--clamp-end", type=float, default=None, help="Clamp ends to be <= this")
    parser.add_argument(
        "--round",
        type=int,
        default=3,
        help="Round start/end/duration to N decimals (default: 3). Use --no-round to disable.",
    )
    parser.add_argument("--no-round", action="store_true", help="Disable rounding")

    args = parser.parse_args()

    print("Combining segments...")
    for f in args.segments:
        print(f"  Input: {f}")

    all_segments: List[Dict[str, float]] = []
    for path in args.segments:
        all_segments.extend(load_segments(path))

    round_decimals = None if args.no_round else args.round
    segments = normalize_segments(
        all_segments,
        merge_gap=args.merge_gap,
        min_duration=args.min_duration,
        clamp_start=args.clamp_start,
        clamp_end=args.clamp_end,
        round_decimals=round_decimals,
    )

    total_duration = float(sum(s["duration"] for s in segments))

    result = {
        "segments": segments,
        "total_segments": len(segments),
        "total_duration_seconds": round(total_duration, 3 if round_decimals is None else round_decimals),
    }

    with open(args.output, "w") as f:
        json.dump(result, f, indent=2)
        f.write("\n")

    print(f"\nCombined {result['total_segments']} segments")
    print(f"Total duration to remove: {result['total_duration_seconds']}s")
    print(f"Results saved to: {args.output}")


if __name__ == "__main__":
    main()
