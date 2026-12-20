#!/usr/bin/env python3
"""skills/audio-extractor: extract mono WAV audio from a video.

This is intentionally simple and relies on ffmpeg (no Python audio deps).

Key properties for downstream analysis:
- PCM 16-bit signed WAV
- mono channel
- configurable sample rate (default 16kHz)

Notes for SkillHone / terminal-tool environments:
- Prefer a single command invocation; avoid multi-command heredocs unless chained.
- ffmpeg output is suppressed unless an error occurs.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from typing import Optional


def extract_audio(video_path: str, output_path: str, sample_rate: int = 16000, duration: Optional[float] = None) -> str:
    """Extract audio from video to WAV format."""

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError(
            "ffmpeg not found on PATH. This skill requires ffmpeg to extract audio; "
            "if ffmpeg is unavailable, use the pause-detector energy mode only when you already have WAV audio."
        )

    cmd = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-y",
        "-i",
        video_path,
        "-vn",  # no video
        "-acodec",
        "pcm_s16le",  # 16-bit PCM
        "-ar",
        str(sample_rate),
        "-ac",
        "1",  # mono
        "-loglevel",
        "error",
    ]

    if duration is not None:
        cmd.extend(["-t", str(duration)])

    cmd.append(output_path)

    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as e:
        detail = (e.stderr or e.stdout or "").strip()
        raise RuntimeError(f"ffmpeg failed to extract audio. Details:\n{detail}") from e

    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract audio from video")
    parser.add_argument("--video", required=True, help="Path to input video")
    parser.add_argument("--output", required=True, help="Path to output WAV file")
    parser.add_argument("--sample-rate", type=int, default=16000, help="Sample rate in Hz (default: 16000)")
    parser.add_argument("--duration", type=float, default=None, help="Optional duration limit in seconds")

    args = parser.parse_args()

    print(f"Extracting audio from: {args.video}")
    print(f"Sample rate: {args.sample_rate} Hz")
    if args.duration is not None:
        print(f"Duration limit: {args.duration}s")

    extract_audio(args.video, args.output, args.sample_rate, args.duration)

    size_mb = os.path.getsize(args.output) / (1024 * 1024)
    print(f"\nAudio extracted to: {args.output}")
    print(f"File size: {size_mb:.2f} MB")


if __name__ == "__main__":
    main()
