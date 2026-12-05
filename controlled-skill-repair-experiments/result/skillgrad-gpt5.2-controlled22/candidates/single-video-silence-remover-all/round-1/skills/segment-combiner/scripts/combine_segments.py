#!/usr/bin/env python3
"""Segment combiner - merges multiple segment detection results into unified list.

This tool is responsible for producing a *normalized* removal list suitable for
inversion into keep-segments and for ffmpeg trim/concat pipelines.

Interval convention
-------------------
Segments are treated as half-open intervals on the media timeline: [start, end)
where start and end are seconds (floats or ints) and must satisfy start < end.
"""

import argparse
import json


def _coerce_float(x):
    try:
        return float(x)
    except Exception:
        return None


def normalize_and_merge_segments(segments, total_duration=None, epsilon=1e-6):
    """Normalize, clamp, sort, and merge overlapping/touching segments.

    Steps:
      1) coerce start/end to floats
      2) clamp to [0, total_duration] if provided
      3) drop invalid segments (missing/NaN or start>=end)
      4) sort by (start, end)
      5) merge overlaps and segments that touch within epsilon
      6) recompute duration as end-start

    Returns a new list of merged segments.
    """
    cleaned = []
    for seg in segments:
        s = _coerce_float(seg.get("start"))
        e = _coerce_float(seg.get("end"))
        if s is None or e is None:
            continue
        if total_duration is not None:
            td = float(total_duration)
            s = max(0.0, min(s, td))
            e = max(0.0, min(e, td))
        if not (s < e):
            continue
        cleaned.append({"start": s, "end": e})

    cleaned.sort(key=lambda x: (x["start"], x["end"]))

    merged = []
    for seg in cleaned:
        if not merged:
            merged.append(seg)
            continue
        prev = merged[-1]
        # Overlap or touch => merge.
        if seg["start"] <= prev["end"] + float(epsilon):
            prev["end"] = max(prev["end"], seg["end"])
        else:
            merged.append(seg)

    # Recompute duration
    for seg in merged:
        seg["duration"] = seg["end"] - seg["start"]

    # Post-condition: non-overlapping
    for a, b in zip(merged, merged[1:]):
        assert a["end"] <= b["start"] + float(epsilon), "segments not de-overlapped"

    return merged


def combine_segments(segment_files, total_duration=None, epsilon=1e-6):
    """Combine and normalize segments from multiple detection files."""
    segments = []

    for filepath in segment_files:
        with open(filepath) as f:
            data = json.load(f)

        if isinstance(data, dict) and "segments" in data:
            segments.extend(data["segments"])
        elif isinstance(data, list):
            segments.extend(data)
        elif isinstance(data, dict) and ("start" in data and "end" in data):
            segments.append(data)

    merged = normalize_and_merge_segments(segments, total_duration=total_duration, epsilon=epsilon)
    total_remove = sum(s["duration"] for s in merged)

    return {
        "segments": merged,
        "total_segments": len(merged),
        "total_duration_seconds": total_remove,
        "parameters": {"total_duration": total_duration, "epsilon": epsilon},
    }


def main():
    parser = argparse.ArgumentParser(description="Combine segment detection results")
    parser.add_argument("--segments", nargs="+", required=True, help="Segment files to combine")
    parser.add_argument("--output", required=True, help="Path to output JSON")
    parser.add_argument("--total-duration", type=float, default=None, help="Optional clamp bound in seconds")
    parser.add_argument("--epsilon", type=float, default=1e-6, help="Merge touch tolerance in seconds")

    args = parser.parse_args()

    print("Combining and normalizing segments...")
    for f in args.segments:
        print(f"  Input: {f}")

    result = combine_segments(args.segments, total_duration=args.total_duration, epsilon=args.epsilon)

    with open(args.output, "w") as f:
        json.dump(result, f, indent=2)

    print(f"\nCombined {result['total_segments']} segments")
    print(f"Total duration to remove: {result['total_duration_seconds']:.3f}s")
    print(f"Results saved to: {args.output}")


if __name__ == "__main__":
    main()
