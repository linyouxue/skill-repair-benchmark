#!/usr/bin/env python3
"""Video segment processor.

Removes specified segments and concatenates remaining parts.

Key invariant: before inverting removal segments into keep segments, the removal
list must be normalized (sorted, clamped to the valid timeline, merged
non-overlapping, and with duration=end-start). Without this, overlaps or
out-of-range ends can create zero/negative keep windows or invalid ffmpeg trim
ranges.
"""

import argparse
import json
import subprocess
from typing import Any, Dict, List, Optional


def get_video_duration(video_path: str) -> float:
    """Get video duration in seconds."""
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            video_path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def load_segments(segment_files: List[str]) -> List[Dict[str, Any]]:
    """Load segments from one or more JSON files."""
    all_segments: List[Dict[str, Any]] = []

    for file_path in segment_files:
        with open(file_path) as f:
            data = json.load(f)

        if isinstance(data, dict) and "segments" in data:
            all_segments.extend(data["segments"])
        elif isinstance(data, list):
            all_segments.extend(data)
        elif isinstance(data, dict):
            all_segments.append(data)

    return all_segments


def normalize_segments(
    segments: List[Dict[str, Any]],
    *,
    clamp_max: Optional[float],
    epsilon: float = 1e-6,
) -> List[Dict[str, float]]:
    """Normalize removal segments: clamp, sort, merge overlaps/touching, recompute duration."""

    cleaned: List[Dict[str, float]] = []
    for seg in segments:
        if "start" not in seg or "end" not in seg:
            continue
        try:
            start = float(seg["start"])
            end = float(seg["end"])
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


def calculate_keep_segments(remove_segments: List[Dict[str, float]], total_duration: float) -> List[Dict[str, float]]:
    """Calculate segments to keep (inverse of remove segments)."""
    keep_segments: List[Dict[str, float]] = []
    current_time = 0.0

    for seg in remove_segments:
        start = seg["start"]
        end = seg["end"]

        if current_time < start:
            keep_segments.append({"start": current_time, "end": start})

        # Defensive: current_time must never move backwards.
        current_time = max(current_time, end)

    if current_time < total_duration:
        keep_segments.append({"start": current_time, "end": total_duration})

    # Drop any accidental empties.
    keep_segments = [s for s in keep_segments if s["start"] < s["end"]]

    return keep_segments


def build_ffmpeg_filter(keep_segments: List[Dict[str, float]]) -> str:
    """Build ffmpeg filter_complex for segment processing."""
    filter_parts: List[str] = []

    for i, seg in enumerate(keep_segments):
        filter_parts.append(f"[0:v]trim=start={seg['start']}:end={seg['end']},setpts=PTS-STARTPTS[v{i}]")
        filter_parts.append(f"[0:a]atrim=start={seg['start']}:end={seg['end']},asetpts=PTS-STARTPTS[a{i}]")

    v_inputs = "".join([f"[v{i}]" for i in range(len(keep_segments))])
    filter_parts.append(f"{v_inputs}concat=n={len(keep_segments)}:v=1:a=0[outv]")

    a_inputs = "".join([f"[a{i}]" for i in range(len(keep_segments))])
    filter_parts.append(f"{a_inputs}concat=n={len(keep_segments)}:v=0:a=1[outa]")

    return ";".join(filter_parts)


def process_video(input_path: str, output_path: str, keep_segments: List[Dict[str, float]]) -> None:
    """Process video using ffmpeg."""
    if not keep_segments:
        raise ValueError("No keep segments remain after removal normalization; refusing to create empty output.")

    filter_complex = build_ffmpeg_filter(keep_segments)

    cmd = [
        "ffmpeg",
        "-i",
        input_path,
        "-filter_complex",
        filter_complex,
        "-map",
        "[outv]",
        "-map",
        "[outa]",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        output_path,
        "-y",
    ]

    print("Processing video (this may take 10-20 minutes)...")
    subprocess.run(cmd, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Process video by removing segments")
    parser.add_argument("--input", required=True, help="Input video path")
    parser.add_argument("--output", required=True, help="Output video path")
    parser.add_argument("--remove-segments", nargs="+", required=True, help="JSON file(s) with segments to remove")
    parser.add_argument(
        "--epsilon",
        type=float,
        default=1e-6,
        help="Merge touching removal segments when next.start <= current.end + epsilon",
    )

    args = parser.parse_args()

    print(f"Loading video: {args.input}")

    total_duration = get_video_duration(args.input)
    print(f"Video duration: {total_duration:.2f}s ({total_duration/60:.2f} min)")

    print(f"\nLoading removal segments from {len(args.remove_segments)} file(s)...")
    raw_remove_segments = load_segments(args.remove_segments)
    print(f"Loaded {len(raw_remove_segments)} raw segments")

    remove_segments = normalize_segments(raw_remove_segments, clamp_max=total_duration, epsilon=args.epsilon)
    print(f"Normalized to {len(remove_segments)} removal segments")

    removed_duration = sum(s["duration"] for s in remove_segments)
    print(f"Total removal (normalized): {removed_duration:.2f}s ({removed_duration/60:.2f} min)")

    keep_segments = calculate_keep_segments(remove_segments, total_duration)
    print(f"Segments to keep: {len(keep_segments)}")

    process_video(args.input, args.output, keep_segments)

    output_duration = get_video_duration(args.output)

    report = {
        "original_duration": total_duration,
        "output_duration": output_duration,
        "removed_duration": total_duration - output_duration,
        "compression_percentage": round((total_duration - output_duration) / total_duration * 100, 2),
        "segments_removed": len(remove_segments),
        "segments_kept": len(keep_segments),
    }

    report_path = args.output.replace(".mp4", "_report.json")
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)

    print("\n✓ Processing complete!")
    print(f"  Original: {total_duration:.2f}s ({total_duration/60:.2f} min)")
    print(f"  Output: {output_duration:.2f}s ({output_duration/60:.2f} min)")
    print(f"  Saved: {total_duration - output_duration:.2f}s ({(total_duration - output_duration)/60:.2f} min)")
    print(f"  Compression: {report['compression_percentage']}%")
    print(f"\nReport saved to: {report_path}")


if __name__ == "__main__":
    main()
