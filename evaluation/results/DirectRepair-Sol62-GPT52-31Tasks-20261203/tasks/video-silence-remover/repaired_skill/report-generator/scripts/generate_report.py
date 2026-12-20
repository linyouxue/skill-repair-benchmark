#!/usr/bin/env python3
"""Create the task report from the rendered video and actual source-time cuts."""

import argparse
import json
import math
import subprocess


def get_duration(video_path):
    output = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", video_path,
    ], text=True)
    duration = float(output.strip())
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f"Invalid media duration for {video_path}: {duration}")
    return duration


def generate_report(original_path, compressed_path, segments_path=None):
    original = get_duration(original_path)
    compressed = get_duration(compressed_path)
    segments = []
    removed = original - compressed
    if segments_path is not None:
        with open(segments_path) as f:
            cursor = 0
            for segment in json.load(f)["segments"]:
                start, end = float(segment["start"]), float(segment["end"])
                if not 0 <= cursor <= start < end <= original:
                    raise ValueError(f"Cut is out of bounds, overlapping, or unsorted: {segment}")
                segments.append({"start": start, "end": end, "duration": round(end - start, 6)})
                cursor = end
        planned = math.fsum(segment["duration"] for segment in segments)
        # Allow small audio/container and frame rounding, but reject a mismatched edit.
        if not math.isclose(removed, planned, abs_tol=0.1):
            raise ValueError(f"Encoded removal ({removed:.3f}s) does not match cuts ({planned:.3f}s)")
        removed = planned
    return {
        "original_duration_seconds": round(original, 6),
        "compressed_duration_seconds": round(compressed, 6),
        "removed_duration_seconds": round(removed, 6),
        "compression_percentage": round(removed / original * 100, 4),
        "segments_removed": segments,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", required=True)
    parser.add_argument("--compressed", required=True)
    parser.add_argument("--segments", help="JSON with the actual cuts in its segments array")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        report = generate_report(args.original, args.compressed, args.segments)
        with open(args.output, "w") as f:
            json.dump(report, f, indent=2, allow_nan=False)
            f.write("\n")
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Could not write compression report: {exc}\n")
    print(f"Verified: {report['original_duration_seconds']:.3f}s → "
          f"{report['compressed_duration_seconds']:.3f}s ({report['compression_percentage']:.2f}% removed)")


if __name__ == "__main__":
    main()
