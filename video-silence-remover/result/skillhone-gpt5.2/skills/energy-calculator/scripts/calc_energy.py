#!/usr/bin/env python3
"""skills/energy-calculator: compute windowed RMS energy from WAV audio.

Why this exists
---------------
Some lecture-trimming workflows benefit from a coarse energy profile to:
- estimate a noise floor
- find low-energy candidate pause regions
- sanity-check ffmpeg silencedetect results

Design constraints
------------------
- No third-party Python dependencies (network / pip may be unavailable).
- Works on PCM WAV produced by the audio-extractor skill.

Output JSON schema (stable)
---------------------------
{
  "sample_rate": 16000,
  "channels": 1,
  "sample_width_bytes": 2,
  "window_seconds": 1.0,
  "total_windows": 601,
  "audio_duration_seconds": 600.12,
  "total_seconds": 601.0,
  "energies": [ ... ],
  "stats": {"min":..., "max":..., "mean":..., "std":...}
}

Notes
-----
- Energies are RMS amplitude in *sample units* (0..32767 for 16-bit audio).
- The final window may be shorter than window_seconds; it is still included.
"""

from __future__ import annotations

import argparse
import audioop
import json
import math
import statistics
import wave
from typing import Any, Dict, List, Optional


def calculate_energy(
    audio_path: str,
    window_seconds: float = 1.0,
    *,
    start_time: float = 0.0,
    end_time: Optional[float] = None,
) -> Dict[str, Any]:
    if window_seconds <= 0:
        raise ValueError("window_seconds must be > 0")

    if start_time < 0:
        start_time = 0.0

    energies: List[float] = []

    with wave.open(audio_path, "rb") as wav_file:
        sample_rate = int(wav_file.getframerate())
        channels = int(wav_file.getnchannels())
        sample_width = int(wav_file.getsampwidth())
        nframes = int(wav_file.getnframes())

        audio_duration = nframes / float(sample_rate) if sample_rate else 0.0

        # Clamp requested window to audio duration.
        end_time_clamped = audio_duration if end_time is None else min(float(end_time), float(audio_duration))
        start_time_clamped = min(float(start_time), float(end_time_clamped))

        start_frame = int(round(start_time_clamped * sample_rate))
        end_frame = int(round(end_time_clamped * sample_rate))
        if end_frame < start_frame:
            end_frame = start_frame

        try:
            wav_file.setpos(start_frame)
        except Exception:
            # Some WAV readers may reject setpos; fall back to reading from start.
            start_frame = 0
            end_frame = int(round(end_time_clamped * sample_rate))
            wav_file.rewind()

        frames_per_window = max(1, int(round(sample_rate * float(window_seconds))))
        frames_left = max(0, end_frame - start_frame)

        while frames_left > 0:
            to_read = min(frames_per_window, frames_left)
            frames = wav_file.readframes(to_read)
            if not frames:
                break
            frames_left -= to_read

            # audioop.rms works on interleaved samples too; since we typically
            # extract mono, this is usually 1-channel anyway.
            rms = audioop.rms(frames, sample_width)
            energies.append(float(rms))

    if energies:
        mean = float(statistics.fmean(energies))
        # population std (matches numpy std default ddof=0)
        variance = float(statistics.fmean([(x - mean) ** 2 for x in energies]))
        std = math.sqrt(variance)
        stats = {
            "min": float(min(energies)),
            "max": float(max(energies)),
            "mean": mean,
            "std": float(std),
        }
    else:
        stats = {"min": 0.0, "max": 0.0, "mean": 0.0, "std": 0.0}

    analyzed_duration = len(energies) * float(window_seconds)

    return {
        "sample_rate": sample_rate,
        "channels": channels,
        "sample_width_bytes": sample_width,
        "window_seconds": float(window_seconds),
        "total_windows": len(energies),
        "audio_duration_seconds": round(audio_duration, 6),
        # Range of audio actually analyzed (so downstream can map indices back to time).
        "analysis_start_seconds": round(float(start_time_clamped), 6),
        "analysis_end_seconds": round(float(end_time_clamped), 6),
        # Kept for backward compatibility with earlier versions.
        "total_seconds": round(analyzed_duration, 6),
        "energies": energies,
        "stats": stats,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Calculate windowed RMS energy from WAV audio")
    parser.add_argument("--audio", required=True, help="Path to input WAV file")
    parser.add_argument("--output", required=True, help="Path to output JSON file")
    parser.add_argument(
        "--window-seconds",
        type=float,
        default=1.0,
        help="Window size in seconds (default: 1.0). Smaller => finer time resolution.",
    )
    parser.add_argument(
        "--start-time",
        type=float,
        default=0.0,
        help="Start analyzing at this time (seconds, default: 0).",
    )
    parser.add_argument(
        "--end-time",
        type=float,
        default=None,
        help="Stop analyzing at this time (seconds). Default: end of file.",
    )

    args = parser.parse_args()

    print(f"Calculating energy from: {args.audio}")
    print(f"Window size: {args.window_seconds}s")
    if args.start_time:
        print(f"Start time: {args.start_time}s")
    if args.end_time is not None:
        print(f"End time: {args.end_time}s")

    result = calculate_energy(args.audio, args.window_seconds, start_time=float(args.start_time), end_time=args.end_time)

    with open(args.output, "w") as f:
        json.dump(result, f, indent=2)
        f.write("\n")

    print(f"\nEnergy calculated for {result['total_seconds']}s across {result['total_windows']} windows")
    print(f"Energy range: {result['stats']['min']:.1f} - {result['stats']['max']:.1f}")
    print(f"Mean energy: {result['stats']['mean']:.1f}")
    print(f"Results saved to: {args.output}")


if __name__ == "__main__":
    main()
