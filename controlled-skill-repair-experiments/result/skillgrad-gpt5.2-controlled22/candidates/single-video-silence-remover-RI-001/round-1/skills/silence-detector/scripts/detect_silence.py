#!/usr/bin/env python3
"""Silence detector - finds initial silence segment using energy data.

Detects low-energy periods at the start of audio (e.g., title slides, setup time).

Timebase contract:
- The input `energies` is a per-second series where index `t` corresponds to the
  interval [t, t+1) seconds of the original audio/video.
- The returned `silence_end` is in the SAME coordinate system (original seconds).

Smoothing contract:
- `smoothing_window` is in seconds over the per-second energy series.
- Smoothing is *length-preserving* and uses a centered moving average (window
  aligned to the original index), so smoothed index `t` still refers to second `t`.
"""

import argparse
import json

import numpy as np


def _centered_moving_average(x: np.ndarray, window: int) -> np.ndarray:
    """Length-preserving centered moving average.

    Uses edge padding so output length equals input length and output index `t`
    remains aligned to original second `t`.
    """

    if window <= 1 or len(x) == 0:
        return x
    if window > len(x):
        # Fall back to global mean repeated; still length-preserving and aligned.
        return np.full_like(x, fill_value=float(np.mean(x)), dtype=float)

    kernel = np.ones(window, dtype=float) / float(window)
    pad = window // 2
    # If window is even, centered alignment is ambiguous by 0.5s; define semantics
    # by using a slightly right-biased padding (pad_left=window//2, pad_right=window-1-pad_left)
    pad_left = pad
    pad_right = window - 1 - pad_left
    x_pad = np.pad(x.astype(float), (pad_left, pad_right), mode="edge")
    return np.convolve(x_pad, kernel, mode="valid")


def detect_initial_silence(energies, threshold_multiplier=1.5, initial_window=60, smoothing_window=30):
    """Detect initial silence using an energy threshold method.

    Returns:
      silence_end_seconds (int): end of initial silence in original seconds.
      analysis (dict): baseline/threshold info.
    """

    energies = np.asarray(energies, dtype=float)

    # Calculate initial average (baseline from likely-silent period)
    initial_slice = energies[: min(initial_window, len(energies))]
    initial_avg = float(np.mean(initial_slice)) if len(initial_slice) else 0.0

    # Calculate threshold
    threshold = initial_avg * float(threshold_multiplier)

    # Apply length-preserving smoothing aligned to original seconds
    smoothed = _centered_moving_average(energies, int(smoothing_window))

    # Find where smoothed energy exceeds threshold (end of silence)
    silence_end = 0
    for t in range(len(smoothed)):
        if smoothed[t] > threshold:
            silence_end = int(t)
            break

    return silence_end, {"initial_avg": initial_avg, "threshold": float(threshold)}


def main():
    parser = argparse.ArgumentParser(description="Detect initial silence from energy data")
    parser.add_argument("--energies", required=True, help="Path to energy JSON file")
    parser.add_argument("--output", required=True, help="Path to output JSON file")
    parser.add_argument("--threshold-multiplier", type=float, default=1.5, help="Threshold multiplier (default: 1.5)")
    parser.add_argument("--initial-window", type=int, default=60, help="Initial window for baseline (default: 60)")
    parser.add_argument("--smoothing-window", type=int, default=30, help="Smoothing window in seconds (default: 30)")

    args = parser.parse_args()

    print(f"Detecting initial silence from: {args.energies}")
    print(
        "Parameters: "
        f"multiplier={args.threshold_multiplier}, initial={args.initial_window}s, smoothing={args.smoothing_window}s"
    )

    # Load energy data
    with open(args.energies) as f:
        energy_data = json.load(f)

    energies = energy_data["energies"]

    # Detect initial silence
    silence_end, analysis = detect_initial_silence(
        energies, args.threshold_multiplier, args.initial_window, args.smoothing_window
    )

    # Build segments list (same format as pause detector)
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
