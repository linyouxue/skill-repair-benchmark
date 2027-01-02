#!/usr/bin/env python3
"""silence-detector

Find an initial, non-instructional opening segment (typically dead air before the
lecture begins).

This script historically used only precomputed energy values. That approach can
mis-detect quiet speech as “silence” and trim into the first spoken words.

To better protect speech (including quiet student replies), this script now
optionally supports a WebRTC VAD backend when a media file is provided.

- Default behavior is backward compatible: if no --media is provided (or VAD is
  unavailable), it falls back to the legacy energy-threshold method.
- VAD mode is intentionally conservative (biases toward keeping a bit more audio
  rather than risking cutting into speech).

Outputs JSON in the same segment format as the pause detector:
  [{"start": 0.0, "end": <seconds>, "duration": <seconds>}]
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


# ----------------------------
# Legacy API (kept for imports)
# ----------------------------

def detect_initial_silence(
    energies: List[float],
    threshold_multiplier: float = 1.5,
    initial_window: int = 60,
    smoothing_window: int = 30,
) -> Tuple[float, Dict[str, float]]:
    """Legacy energy-threshold detector.

    Kept for backward compatibility with any external code importing this
    function.

    Returns:
      silence_end_seconds (float), analysis dict
    """
    energies_arr = np.array(energies, dtype=float)

    if energies_arr.size == 0:
        return 0.0, {"initial_avg": 0.0, "threshold": 0.0}

    initial_avg = float(np.mean(energies_arr[: min(initial_window, len(energies_arr))]))
    threshold = float(initial_avg * threshold_multiplier)

    if len(energies_arr) >= smoothing_window:
        smoothed = np.convolve(
            energies_arr,
            np.ones(smoothing_window, dtype=float) / float(smoothing_window),
            mode="valid",
        )
    else:
        smoothed = energies_arr

    silence_end_idx = 0
    for i, v in enumerate(smoothed):
        if float(v) > threshold:
            silence_end_idx = i
            break

    return float(silence_end_idx), {"initial_avg": initial_avg, "threshold": threshold}


# ----------------------------
# Helpers
# ----------------------------

def _infer_energy_step_seconds(energy_data: Dict[str, Any], energies: List[float]) -> float:
    """Infer the time step between consecutive energy samples.

    Many energy extractors use 1.0s steps, but some store a finer hop.
    """
    for k in (
        "step_seconds",
        "hop_seconds",
        "frame_hop_seconds",
        "time_step_seconds",
        "energy_hop_seconds",
    ):
        if k in energy_data and energy_data[k] is not None:
            try:
                v = float(energy_data[k])
                if v > 0:
                    return v
            except (TypeError, ValueError):
                pass

    # If explicit timestamps are present, estimate hop as median delta.
    times = energy_data.get("times")
    if isinstance(times, list) and len(times) == len(energies) and len(times) >= 2:
        diffs = []
        for t1, t2 in zip(times, times[1:]):
            try:
                d = float(t2) - float(t1)
            except (TypeError, ValueError):
                continue
            if d > 0:
                diffs.append(d)
        if diffs:
            return float(np.median(np.array(diffs, dtype=float)))

    return 1.0


def _extract_pcm_s16le(
    media_path: str,
    *,
    ffmpeg_path: str = "ffmpeg",
    sample_rate_hz: int = 16000,
    channels: int = 1,
    max_duration_seconds: Optional[float] = None,
) -> bytes:
    """Extract mono 16kHz signed 16-bit PCM from media using ffmpeg."""

    cmd = [
        ffmpeg_path,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        media_path,
    ]

    if max_duration_seconds is not None:
        cmd += ["-t", f"{float(max_duration_seconds):.3f}"]

    cmd += [
        "-vn",
        "-ac",
        str(int(channels)),
        "-ar",
        str(int(sample_rate_hz)),
        "-f",
        "s16le",
        "-",
    ]

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if proc.returncode != 0:
        err = proc.stderr.decode(errors="ignore").strip()
        raise RuntimeError(f"ffmpeg audio extraction failed (code={proc.returncode}): {err}")

    return proc.stdout


# ----------------------------
# Energy backend (improved wrapper)
# ----------------------------

def detect_initial_silence_energy(
    energies: List[float],
    *,
    step_seconds: float,
    threshold_multiplier: float,
    initial_window_seconds: float,
    smoothing_window_seconds: float,
    safety_seconds: float,
    min_initial_silence_seconds: float,
) -> Tuple[float, Dict[str, Any]]:
    """Energy-based initial silence detector.

    Notes:
    - Uses the same core logic as the legacy method.
    - Converts indices to seconds using step_seconds.
    - Applies a small safety margin to reduce the chance of trimming into speech.
    """

    energies_arr = np.array(energies, dtype=float)
    if energies_arr.size == 0:
        return 0.0, {
            "backend": "energy_threshold",
            "energy_step_seconds": float(step_seconds),
            "initial_avg": 0.0,
            "threshold": 0.0,
            "silence_end_seconds": 0.0,
            "reason": "empty_energies",
        }

    step_seconds = float(step_seconds) if step_seconds and step_seconds > 0 else 1.0

    initial_frames = max(1, int(round(float(initial_window_seconds) / step_seconds)))
    smoothing_frames = max(1, int(round(float(smoothing_window_seconds) / step_seconds)))

    initial_avg = float(np.mean(energies_arr[: min(initial_frames, len(energies_arr))]))
    threshold = float(initial_avg * float(threshold_multiplier))

    if len(energies_arr) >= smoothing_frames:
        smoothed = np.convolve(
            energies_arr,
            np.ones(smoothing_frames, dtype=float) / float(smoothing_frames),
            mode="valid",
        )
    else:
        smoothed = energies_arr

    silence_end_idx = 0
    for i, v in enumerate(smoothed):
        if float(v) > threshold:
            silence_end_idx = int(i)
            break

    raw_silence_end_seconds = float(silence_end_idx) * step_seconds
    silence_end_seconds = max(0.0, raw_silence_end_seconds - float(safety_seconds))

    if silence_end_seconds < float(min_initial_silence_seconds):
        silence_end_seconds = 0.0

    analysis = {
        "backend": "energy_threshold",
        "energy_step_seconds": float(step_seconds),
        "initial_avg": float(initial_avg),
        "threshold": float(threshold),
        "initial_frames": int(initial_frames),
        "smoothing_frames": int(smoothing_frames),
        "first_exceed_index": int(silence_end_idx),
        "raw_silence_end_seconds": float(raw_silence_end_seconds),
        "safety_seconds": float(safety_seconds),
        "min_initial_silence_seconds": float(min_initial_silence_seconds),
        "silence_end_seconds": float(silence_end_seconds),
    }

    return float(silence_end_seconds), analysis


# ----------------------------
# VAD backend
# ----------------------------

def detect_initial_silence_vad(
    media_path: str,
    *,
    ffmpeg_path: str,
    aggressiveness: int,
    frame_ms: int,
    window_ms: int,
    speech_ratio: float,
    max_search_seconds: float,
    pre_roll_seconds: float,
    min_initial_silence_seconds: float,
) -> Tuple[float, Dict[str, Any]]:
    """Detect initial silence end time using WebRTC VAD.

    The end of initial silence is defined as (first sustained speech onset) - pre_roll.
    """

    try:
        import webrtcvad  # type: ignore
    except Exception as e:  # noqa: BLE001
        raise RuntimeError("webrtcvad is not available; cannot use VAD backend") from e

    if frame_ms not in (10, 20, 30):
        raise ValueError("--vad-frame-ms must be one of: 10, 20, 30")

    sample_rate_hz = 16000
    channels = 1

    audio_bytes = _extract_pcm_s16le(
        media_path,
        ffmpeg_path=ffmpeg_path,
        sample_rate_hz=sample_rate_hz,
        channels=channels,
        max_duration_seconds=max_search_seconds,
    )

    bytes_per_frame = int(sample_rate_hz * (frame_ms / 1000.0)) * 2
    if bytes_per_frame <= 0:
        raise RuntimeError("invalid frame sizing")

    n_frames = len(audio_bytes) // bytes_per_frame
    if n_frames <= 0:
        raise RuntimeError("no audio decoded (decoded PCM is empty)")

    vad = webrtcvad.Vad(int(aggressiveness))

    speech_flags: List[int] = []
    for i in range(n_frames):
        frame = audio_bytes[i * bytes_per_frame : (i + 1) * bytes_per_frame]
        try:
            speech_flags.append(1 if vad.is_speech(frame, sample_rate_hz) else 0)
        except Exception:
            # Be conservative: if VAD errors for a frame, treat as speech to avoid trimming.
            speech_flags.append(1)

    window_frames = max(1, int(math.ceil(int(window_ms) / float(frame_ms))))
    required_speech = max(1, int(math.ceil(window_frames * float(speech_ratio))))

    # Prefix sum for fast sliding-window speech counts.
    csum = [0]
    for f in speech_flags:
        csum.append(csum[-1] + int(f))

    onset_frame: Optional[int] = None
    for start in range(0, n_frames - window_frames + 1):
        speech_count = csum[start + window_frames] - csum[start]
        if speech_count >= required_speech:
            # Refine: earliest speech frame inside this qualifying window.
            for j in range(start, start + window_frames):
                if speech_flags[j]:
                    onset_frame = int(j)
                    break
            if onset_frame is None:
                onset_frame = int(start)
            break

    if onset_frame is None:
        analysis = {
            "backend": "webrtcvad",
            "reason": "no_sustained_speech_found_within_search_window",
            "sample_rate_hz": int(sample_rate_hz),
            "frame_ms": int(frame_ms),
            "aggressiveness": int(aggressiveness),
            "window_ms": int(window_ms),
            "speech_ratio": float(speech_ratio),
            "max_search_seconds": float(max_search_seconds),
            "frames_analyzed": int(n_frames),
            "speech_frames": int(sum(speech_flags)),
            "silence_end_seconds": 0.0,
        }
        return 0.0, analysis

    onset_time_seconds = float(onset_frame) * (float(frame_ms) / 1000.0)
    silence_end_seconds = max(0.0, onset_time_seconds - float(pre_roll_seconds))

    if silence_end_seconds < float(min_initial_silence_seconds):
        silence_end_seconds = 0.0

    analysis = {
        "backend": "webrtcvad",
        "sample_rate_hz": int(sample_rate_hz),
        "frame_ms": int(frame_ms),
        "aggressiveness": int(aggressiveness),
        "window_ms": int(window_ms),
        "speech_ratio": float(speech_ratio),
        "window_frames": int(window_frames),
        "required_speech_frames": int(required_speech),
        "max_search_seconds": float(max_search_seconds),
        "frames_analyzed": int(n_frames),
        "speech_frames": int(sum(speech_flags)),
        "onset_frame": int(onset_frame),
        "onset_time_seconds": float(onset_time_seconds),
        "pre_roll_seconds": float(pre_roll_seconds),
        "min_initial_silence_seconds": float(min_initial_silence_seconds),
        "silence_end_seconds": float(silence_end_seconds),
    }

    return float(silence_end_seconds), analysis


def main() -> None:
    parser = argparse.ArgumentParser(description="Detect initial silence / opening from energy data (optionally VAD)")

    # Keep legacy interface
    parser.add_argument("--energies", required=True, help="Path to energy JSON file")
    parser.add_argument("--output", required=True, help="Path to output JSON file")
    parser.add_argument("--threshold-multiplier", type=float, default=1.5, help="Energy threshold multiplier (default: 1.5)")
    parser.add_argument("--initial-window", type=float, default=60.0, help="Initial window for baseline, in seconds (default: 60)")
    parser.add_argument("--smoothing-window", type=float, default=30.0, help="Energy smoothing window, in seconds (default: 30)")

    # New options
    parser.add_argument(
        "--method",
        choices=("auto", "energy", "vad"),
        default="auto",
        help="Detection method: auto (prefer VAD if available), energy, or vad (default: auto)",
    )
    parser.add_argument(
        "--media",
        default=None,
        help="Path to source media (video/audio) for VAD-based opening detection",
    )
    parser.add_argument("--ffmpeg", default="ffmpeg", help="ffmpeg executable name/path (default: ffmpeg)")

    # VAD parameters
    parser.add_argument("--vad-aggressiveness", type=int, default=2, help="WebRTC VAD aggressiveness 0-3 (default: 2)")
    parser.add_argument("--vad-frame-ms", type=int, default=30, help="VAD frame size in ms: 10/20/30 (default: 30)")
    parser.add_argument("--vad-window-ms", type=int, default=600, help="Window size for sustained speech detection in ms (default: 600)")
    parser.add_argument("--vad-speech-ratio", type=float, default=0.6, help="Required speech ratio in window (default: 0.6)")
    parser.add_argument("--vad-max-search-sec", type=float, default=300.0, help="Max seconds to scan for speech onset (default: 300)")

    # Safety knobs (shared intent)
    parser.add_argument(
        "--pre-roll-sec",
        type=float,
        default=0.15,
        help="Keep this much audio before detected speech onset (default: 0.15)",
    )
    parser.add_argument(
        "--min-initial-silence-sec",
        type=float,
        default=0.5,
        help="Do not output a cut shorter than this (default: 0.5)",
    )
    parser.add_argument(
        "--energy-safety-sec",
        type=float,
        default=0.0,
        help="Conservative margin for energy backend: subtract from detected boundary (default: 0.0)",
    )

    args = parser.parse_args()

    print(f"Detecting initial silence from: {args.energies}")
    print(f"Requested method: {args.method}")

    # Load energy data (still required for backward compatibility / total duration)
    with open(args.energies) as f:
        energy_data = json.load(f)

    energies = energy_data.get("energies", [])
    try:
        total_seconds = float(energy_data.get("total_seconds", 0.0))
    except (TypeError, ValueError):
        total_seconds = 0.0

    step_seconds = _infer_energy_step_seconds(energy_data, energies if isinstance(energies, list) else [])

    analysis: Dict[str, Any] = {
        "requested_method": args.method,
        "total_seconds": float(total_seconds) if total_seconds else None,
    }

    silence_end_seconds: float = 0.0
    backend_used: str = "energy_threshold"

    # Prefer VAD when available
    if args.method in ("auto", "vad"):
        if not args.media:
            if args.method == "vad":
                raise SystemExit("--media is required when --method vad")
        else:
            try:
                silence_end_seconds, vad_analysis = detect_initial_silence_vad(
                    args.media,
                    ffmpeg_path=args.ffmpeg,
                    aggressiveness=args.vad_aggressiveness,
                    frame_ms=args.vad_frame_ms,
                    window_ms=args.vad_window_ms,
                    speech_ratio=args.vad_speech_ratio,
                    max_search_seconds=args.vad_max_search_sec,
                    pre_roll_seconds=args.pre_roll_sec,
                    min_initial_silence_seconds=args.min_initial_silence_sec,
                )
                backend_used = "vad_onset"
                analysis["vad"] = vad_analysis
            except Exception as e:  # noqa: BLE001
                if args.method == "vad":
                    raise
                analysis["vad_error"] = str(e)

    # Fallback to energy
    if backend_used != "vad_onset":
        silence_end_seconds, energy_analysis = detect_initial_silence_energy(
            energies if isinstance(energies, list) else [],
            step_seconds=step_seconds,
            threshold_multiplier=args.threshold_multiplier,
            initial_window_seconds=args.initial_window,
            smoothing_window_seconds=args.smoothing_window,
            safety_seconds=args.energy_safety_sec,
            min_initial_silence_seconds=args.min_initial_silence_sec,
        )
        backend_used = "energy_threshold"
        analysis["energy"] = energy_analysis

    # Build segments list (same format as pause detector)
    segments: List[Dict[str, float]] = []
    if silence_end_seconds > 0:
        segments.append(
            {
                "start": 0.0,
                "end": float(silence_end_seconds),
                "duration": float(silence_end_seconds),
            }
        )

    result = {
        "method": backend_used,
        "segments": segments,
        "total_segments": len(segments),
        "total_duration_seconds": float(silence_end_seconds) if silence_end_seconds > 0 else 0.0,
        "parameters": {
            # Legacy parameters
            "threshold_multiplier": float(args.threshold_multiplier),
            "initial_window_seconds": float(args.initial_window),
            "smoothing_window_seconds": float(args.smoothing_window),
            # Method selection
            "requested_method": args.method,
            "media": args.media,
            # Shared safety
            "pre_roll_seconds": float(args.pre_roll_sec),
            "min_initial_silence_seconds": float(args.min_initial_silence_sec),
            "energy_safety_seconds": float(args.energy_safety_sec),
            # VAD
            "vad_aggressiveness": int(args.vad_aggressiveness),
            "vad_frame_ms": int(args.vad_frame_ms),
            "vad_window_ms": int(args.vad_window_ms),
            "vad_speech_ratio": float(args.vad_speech_ratio),
            "vad_max_search_sec": float(args.vad_max_search_sec),
            "ffmpeg": args.ffmpeg,
        },
        "analysis": analysis,
    }

    with open(args.output, "w") as f:
        json.dump(result, f, indent=2)

    if silence_end_seconds > 0:
        print(f"\nInitial silence detected: {silence_end_seconds:.2f}s ({silence_end_seconds/60.0:.2f} min)")
    else:
        print("\nNo initial silence segment detected.")
    print(f"Backend used: {backend_used}")
    print(f"Results saved to: {args.output}")


if __name__ == "__main__":
    main()
