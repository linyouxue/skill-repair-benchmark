#!/usr/bin/env python3
"""
Pause detector - finds pauses using local dynamic threshold on energy data.
"""

import argparse
import json

import numpy as np
from scipy.ndimage import uniform_filter1d


def detect_pauses(energies, start_time=0, threshold_ratio=0.5, min_duration=2, window_size=30, window_seconds=1):
    """Detect pauses using local dynamic threshold."""

    if window_seconds <= 0:
        raise ValueError("window_seconds must be positive")
    energies = np.asarray(energies, dtype=float)

    # Calculate local average using sliding window
    local_avg = uniform_filter1d(energies, size=max(1,round(window_size/window_seconds)), mode="nearest")

    # The energy calculator may have used subsecond frames.
    is_low_energy = energies < (local_avg * threshold_ratio)

    bounds = np.flatnonzero(np.diff(np.r_[0,is_low_energy,0]))
    segments=[]
    for first,stop in bounds.reshape(-1,2):
        a=max(float(start_time),float(first)*window_seconds)
        b=float(stop)*window_seconds
        if b-a>=min_duration:
            segments.append(dict(start=round(a,6),end=round(b,6),duration=round(b-a,6)))
    return segments


def main():
    parser = argparse.ArgumentParser(description="Detect pauses from energy data")
    parser.add_argument("--energies", required=True, help="Path to energy JSON file")
    parser.add_argument("--output", required=True, help="Path to output JSON file")
    parser.add_argument("--start-time", type=int, default=0, help="Start time in seconds (default: 0)")
    parser.add_argument("--threshold-ratio", type=float, default=0.5, help="Threshold ratio (default: 0.5)")
    parser.add_argument("--min-duration", type=int, default=2, help="Minimum pause duration (default: 2)")
    parser.add_argument("--window-size", type=int, default=30, help="Window size for local average (default: 30)")

    args = parser.parse_args()

    print(f"Detecting pauses from: {args.energies}")
    print(f"Parameters: start={args.start_time}s, ratio={args.threshold_ratio}, min={args.min_duration}s, window={args.window_size}s")

    # Load energy data
    with open(args.energies) as f:
        energy_data = json.load(f)

    energies = energy_data["energies"]

    # Detect pauses
    segments = detect_pauses(energies, args.start_time, args.threshold_ratio, args.min_duration, args.window_size, energy_data.get("window_seconds",1))

    total_duration = sum(s["duration"] for s in segments)

    # Save result
    result = {
        "method": "local_dynamic_threshold",
        "segments": segments,
        "total_segments": len(segments),
        "total_duration_seconds": total_duration,
        "parameters": {
            "threshold_ratio": args.threshold_ratio,
            "window_size": args.window_size,
            "min_duration": args.min_duration,
            "start_time": args.start_time,
        },
    }

    with open(args.output, "w") as f:
        json.dump(result, f, indent=2)

    print(f"\nFound {len(segments)} pauses totaling {total_duration}s ({total_duration/60:.2f} min)")
    print(f"Results saved to: {args.output}")


if __name__ == "__main__":
    main()
