#!/usr/bin/env python3
"""Silence detector - finds initial silence segment using energy data.

Detects low-energy periods at the start of audio (e.g., title slides, setup
 time).

Timestamp convention
--------------------
The input `energies` array is assumed to be sampled on a 1-second grid where
index i corresponds to the interval [i, i+1) seconds.

When smoothing, this script keeps the smoothed series aligned to the original
index grid (same length) so any detected boundary index can be interpreted as
an absolute second on the original timeline.
"""

import argparse
import json

import numpy as np


def detect_initial_silence(energies, threshold_multiplier=1.5, initial_window=60, smoothing_window=30):
    """Detect initial silence using an energy threshold method.

    Returns:
      silence_end_sec: int, the second at which initial silence ends. The
        implied silence segment is [0, silence_end_sec).
      analysis: dict with diagnostic values.
    """

    energies = np.asarray(energies, dtype=float)
    n = len(energies)
    if n == 0:
        return 0, {"initial_avg": 0.0, "threshold": 0.0}

    # Calculate initial average (baseline from likely-silent period)
    baseline_n = min(int(initial_window), n)
    initial_avg = float(np.mean(energies[:baseline_n]))

    # Calculate threshold
    threshold = initial_avg * float(threshold_multiplier)

    # Apply moving average smoothing aligned to original index grid.
    w = max(1, int(smoothing_window))
    if n >= w and w > 1:
        kernel = np.ones(w, dtype=float) / w
        # mode="same" keeps indices aligned to the original second grid.
        smoothed = np.convolve(energies, kernel, mode="same")
    else:
        smoothed = energies

    # Find first second where smoothed energy exceeds threshold.
    silence_end = 0
    for i, val in enumerate(smoothed):
        if val > threshold:
            silence_end = int(i)
            break

    # Clamp to valid bounds.
    silence_end = max(0, min(silence_end, n))

    return silence_end, {
        "initial_avg": initial_avg,
        "threshold": float(threshold),
        "smoothing_window": int(smoothing_window),
        "aligned_mode": "same",
    }


def main():
    parser = argparse.ArgumentParser(description="Detect initial silence from energy data")
    parser.add_argument("--energies", required=True, help="Path to energy JSON file")
    parser.add_argument("--output", required=True, help="Path to output JSON file")
    parser.add_argument("--threshold-multiplier", type=float, default=1.5, help="Threshold multiplier (default: 1.5)")
    parser.add_argument("--initial-window", type=int, default=60, help="Initial window for baseline (default: 60)")
    parser.add_argument("--smoothing-window", type=int, default=30, help="Smoothing window in seconds (default: 30)")

    args = parser.parse_args()

    print(f"Detecting initial silence from: {args.energies}")
    print(f"Parameters: multiplier={args.threshold_multiplier}, initial={args.initial_window}s, smoothing={args.smoothing_window}s")

    # Load energy data
    with open(args.energies) as f:
        energy_data = json.load(f)

    energies = energy_data["energies"]

    # Detect initial silence
    silence_end, analysis = detect_initial_silence(energies, args.threshold_multiplier, args.initial_window, args.smoothing_window)

    # Build segments list (half-open [start, end) on the 1-second grid)
    segments = []
    if silence_end > 0:
        segments.append({"start": 0, "end": silence_end, "duration": silence_end})

    # Save result
    result = {
        "method": "energy_threshold",
        "segments": segments,
        "total_segments": len(segments),
        "total_duration_seconds": silence_end if silence_end > 0 else 0,
        "parameters": {
            "threshold_multiplier": args.threshold_multiplier,
            "initial_window": args.initial_window,
            "smoothing_window": args.smoothing_window,
        },
        "analysis": analysis,
    }

    with open(args.output, "w") as f:
        json.dump(result, f, indent=2)

    print(f"\nInitial silence detected: {silence_end}s ({silence_end/60:.2f} min)")
    print(f"Results saved to: {args.output}")


if __name__ == "__main__":
    main()
