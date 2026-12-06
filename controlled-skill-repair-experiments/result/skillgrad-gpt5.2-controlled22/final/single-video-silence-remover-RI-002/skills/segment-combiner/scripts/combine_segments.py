#!/usr/bin/env python3
"""Segment combiner.

Merges multiple segment detection results into a unified, *normalized* list.
Normalization means:
- numeric start/end in seconds
- clamp to [0, clamp_max] when provided
- drop empty/invalid segments
- sort by (start, end)
- merge overlaps and (optionally) touching segments using an epsilon
- recompute duration as end-start

This prevents downstream video processing from producing zero/negative keep
intervals or invalid ffmpeg trim windows.
"""

import argparse
import json
from typing import Any, Dict, List, Optional


def _as_float(x: Any) -> float:
    return float(x)


def normalize_segments(
    segments: List[Dict[str, Any]],
    *,
    clamp_max: Optional[float] = None,
    epsilon: float = 1e-6,
) -> List[Dict[str, float]]:
    """Return a sorted, merged, non-overlapping list with recomputed durations."""
    cleaned: List[Dict[str, float]] = []

    for seg in segments:
        if "start" not in seg or "end" not in seg:
            continue
        try:
            start = _as_float(seg["start"])
            end = _as_float(seg["end"])
        except (TypeError, ValueError):
            continue

        if clamp_max is not None:
            start = max(0.0, min(start, clamp_max))
            end = max(0.0, min(end, clamp_max))

        if not (start < end):
            continue

        cleaned.append({"start": start, "end": end})

    cleaned.sort(key=lambda s: (s["start"], s["end"]))

    merged: List[Dict[str, float]] = []
    for seg in cleaned:
        if not merged:
            merged.append(seg)
            continue

        cur = merged[-1]
        if seg["start"] <= cur["end"] + epsilon:
            cur["end"] = max(cur["end"], seg["end"])
        else:
            merged.append(seg)

    for seg in merged:
        seg["duration"] = seg["end"] - seg["start"]

    return merged


def combine_segments(segment_files: List[str], *, clamp_max: Optional[float], epsilon: float) -> Dict[str, Any]:
    segments: List[Dict[str, Any]] = []

    for filepath in segment_files:
        with open(filepath) as f:
            data = json.load(f)

        if isinstance(data, dict) and "segments" in data:
            segments.extend(data["segments"])
        elif isinstance(data, list):
            segments.extend(data)
        elif isinstance(data, dict):
            segments.append(data)

    normalized = normalize_segments(segments, clamp_max=clamp_max, epsilon=epsilon)
    total_duration = sum(s["duration"] for s in normalized)

    return {
        "segments": normalized,
        "total_segments": len(normalized),
        "total_duration_seconds": total_duration,
        "parameters": {"clamp_max": clamp_max, "epsilon": epsilon},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Combine segment detection results (normalized)")
    parser.add_argument("--segments", nargs="+", required=True, help="Segment JSON files to combine")
    parser.add_argument("--output", required=True, help="Path to output JSON")
    parser.add_argument(
        "--clamp-max",
        type=float,
        default=None,
        help="Optional max timeline bound (seconds) to clamp segments into [0, clamp_max]",
    )
    parser.add_argument(
        "--epsilon",
        type=float,
        default=1e-6,
        help="Merge touching segments when next.start <= current.end + epsilon",
    )

    args = parser.parse_args()

    print("Combining segments (with normalization)...")
    for f in args.segments:
        print(f"  Input: {f}")

    result = combine_segments(args.segments, clamp_max=args.clamp_max, epsilon=args.epsilon)

    with open(args.output, "w") as f:
        json.dump(result, f, indent=2)

    print(f"\nCombined {result['total_segments']} segments")
    print(f"Total duration to remove: {result['total_duration_seconds']:.6f}s")
    print(f"Results saved to: {args.output}")


if __name__ == "__main__":
    main()
