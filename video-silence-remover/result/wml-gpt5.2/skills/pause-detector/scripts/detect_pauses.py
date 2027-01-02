#!/usr/bin/env python3
"""Pause detector - finds pauses from energy data.

This skill originally relied only on RMS-energy thresholding. For classroom and
lecture shortening, that can cause false-positive cuts:

- quiet speech (e.g., soft student replies) can be mistaken as "low energy"
- silent-but-instructional visuals (e.g., writing/revealing new material) can be
  cut if using audio-only heuristics

This script adds optional safeguards:

1) Speech safeguard (WebRTC VAD): validate candidate pauses contain *no speech*
   before emitting them, and refine pause boundaries to sub-second precision.
2) Visual-activity safeguard (motion gate): when a video is provided, reject
   pauses that contain noticeable visual motion (conservative; helps preserve
   writing/pointing/revealing content).

Both safeguards are opt-in via supplying --audio/--video (or via "audio_path"
embedded in energies.json).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import tempfile
import wave
from bisect import bisect_right
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.ndimage import uniform_filter1d

try:
    import webrtcvad  # type: ignore
except Exception:  # pragma: no cover
    webrtcvad = None


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _normalize_and_merge_segments(
    segments: Sequence[Dict[str, Any]],
    *,
    clamp_to: Optional[float] = None,
    merge_gap: float = 0.0,
    round_ndigits: Optional[int] = 3,
) -> List[Dict[str, float]]:
    """Sort, clamp, merge overlaps/near-adjacent, and recompute durations."""
    merge_gap = max(0.0, float(merge_gap))

    cleaned: List[Dict[str, float]] = []
    for seg in segments:
        try:
            s = float(seg["start"])
            e = float(seg["end"])
        except Exception:
            continue
        if not (math.isfinite(s) and math.isfinite(e)):
            continue

        if clamp_to is not None and math.isfinite(clamp_to):
            s = _clamp(s, 0.0, float(clamp_to))
            e = _clamp(e, 0.0, float(clamp_to))
        else:
            s = max(0.0, s)
            e = max(0.0, e)

        if e <= s:
            continue

        cleaned.append({"start": s, "end": e})

    cleaned.sort(key=lambda d: (d["start"], d["end"]))

    merged: List[Dict[str, float]] = []
    for seg in cleaned:
        if not merged:
            merged.append(seg)
            continue
        prev = merged[-1]
        if seg["start"] <= prev["end"] + merge_gap:
            prev["end"] = max(prev["end"], seg["end"])
        else:
            merged.append(seg)

    for seg in merged:
        if round_ndigits is not None:
            seg["start"] = round(seg["start"], round_ndigits)
            seg["end"] = round(seg["end"], round_ndigits)
        seg["duration"] = round(seg["end"] - seg["start"], round_ndigits or 6)

    return merged


def _compute_energy_thresholds(
    energies: np.ndarray,
    *,
    window_samples: int,
    threshold_ratio: float,
    adaptive_floor_quantile: Optional[float] = 0.10,
    adaptive_floor_multiplier: float = 1.0,
) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any]]:
    """Compute local-average thresholds, with an optional global floor."""
    window_samples = max(1, int(window_samples))

    local_avg = uniform_filter1d(energies, size=window_samples, mode="nearest")
    thresholds = local_avg * float(threshold_ratio)

    analysis: Dict[str, Any] = {
        "local_avg_window_samples": window_samples,
        "threshold_ratio": float(threshold_ratio),
    }

    if adaptive_floor_quantile is not None and len(energies) > 0:
        q = float(_clamp(float(adaptive_floor_quantile), 0.0, 1.0))
        floor = float(np.quantile(energies, q)) * float(adaptive_floor_multiplier)
        thresholds = np.maximum(thresholds, floor)
        analysis.update(
            {
                "adaptive_floor_quantile": q,
                "adaptive_floor_multiplier": float(adaptive_floor_multiplier),
                "adaptive_floor_energy": float(floor),
            }
        )

    return local_avg, thresholds, analysis


def detect_pauses(
    energies: Sequence[float],
    start_time: float = 0,
    threshold_ratio: float = 0.5,
    min_duration: float = 2,
    window_size: float = 30,
    *,
    window_seconds: float = 1.0,
    merge_gap: float = 0.20,
    adaptive_floor_quantile: Optional[float] = 0.10,
    adaptive_floor_multiplier: float = 1.0,
    clamp_to: Optional[float] = None,
) -> Tuple[List[Dict[str, float]], Dict[str, Any]]:
    """Detect pauses using local dynamic threshold on energy data.

    Returns (segments, analysis).

    Segments are dicts: {start, end, duration} in seconds (floats).
    """
    energies_arr = np.asarray(list(energies), dtype=float)
    if energies_arr.size == 0:
        return [], {"note": "empty energies"}

    window_seconds = float(window_seconds) if window_seconds else 1.0
    if not math.isfinite(window_seconds) or window_seconds <= 0:
        window_seconds = 1.0

    # Convert window_size from seconds -> samples
    window_samples = int(round(float(window_size) / window_seconds))
    _, thresholds, thr_analysis = _compute_energy_thresholds(
        energies_arr,
        window_samples=window_samples,
        threshold_ratio=threshold_ratio,
        adaptive_floor_quantile=adaptive_floor_quantile,
        adaptive_floor_multiplier=adaptive_floor_multiplier,
    )

    is_low_energy = energies_arr <= thresholds

    start_idx = int(math.floor(float(start_time) / window_seconds))
    start_idx = max(0, min(start_idx, len(is_low_energy)))

    segments: List[Dict[str, float]] = []
    in_segment = False
    segment_start_idx = 0

    for i in range(start_idx, len(is_low_energy)):
        if bool(is_low_energy[i]):
            if not in_segment:
                segment_start_idx = i
                in_segment = True
        else:
            if in_segment:
                seg_start = segment_start_idx * window_seconds
                seg_end = i * window_seconds
                if seg_end - seg_start >= float(min_duration):
                    segments.append({"start": seg_start, "end": seg_end})
                in_segment = False

    if in_segment:
        seg_start = segment_start_idx * window_seconds
        seg_end = len(is_low_energy) * window_seconds
        if seg_end - seg_start >= float(min_duration):
            segments.append({"start": seg_start, "end": seg_end})

    # Normalize + merge small gaps to reduce fragmentation.
    segments = _normalize_and_merge_segments(segments, clamp_to=clamp_to, merge_gap=merge_gap)

    analysis = {
        "method": "local_dynamic_threshold",
        "window_seconds": window_seconds,
        "min_duration": float(min_duration),
        "merge_gap": float(merge_gap),
        "energy_thresholding": thr_analysis,
    }

    return segments, analysis


def _prepare_audio_for_vad(audio_path: str, *, target_sample_rate: int = 16000) -> Tuple[str, Optional[str]]:
    """Ensure audio is mono PCM16 WAV at a VAD-supported sample rate.

    Returns (usable_path, temp_path_to_cleanup).
    """
    supported = {8000, 16000, 32000, 48000}

    try:
        with wave.open(audio_path, "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
        if sr in supported and ch == 1 and sw == 2:
            return audio_path, None
    except Exception:
        # Not a WAV or unreadable; we'll attempt conversion.
        pass

    tmp = tempfile.NamedTemporaryFile(prefix="wml_vad_", suffix=".wav", delete=False)
    tmp_path = tmp.name
    tmp.close()

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        audio_path,
        "-ac",
        "1",
        "-ar",
        str(int(target_sample_rate)),
        "-acodec",
        "pcm_s16le",
        tmp_path,
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return tmp_path, tmp_path


def _build_vad_speech_mask(
    audio_path: str,
    *,
    vad_mode: int = 1,
    frame_ms: int = 30,
    pad_seconds: float = 0.20,
) -> Tuple[np.ndarray, float, float, Optional[str]]:
    """Return (speech_mask, frame_duration, audio_duration, temp_path_to_cleanup)."""
    if webrtcvad is None:
        raise RuntimeError("webrtcvad is not available")

    wav_path, tmp_cleanup = _prepare_audio_for_vad(audio_path)

    with wave.open(wav_path, "rb") as wf:
        sample_rate = wf.getframerate()
        nframes = wf.getnframes()
        pcm = wf.readframes(nframes)

    audio_duration = float(nframes) / float(sample_rate) if sample_rate else 0.0

    frame_ms = int(frame_ms)
    if frame_ms not in (10, 20, 30):
        frame_ms = 30

    vad = webrtcvad.Vad(int(vad_mode))

    frame_samples = int(sample_rate * frame_ms / 1000)
    frame_bytes = frame_samples * 2

    total_frames = len(pcm) // frame_bytes
    if total_frames <= 0:
        return np.zeros((0,), dtype=bool), frame_ms / 1000.0, audio_duration, tmp_cleanup

    speech = np.zeros((total_frames,), dtype=bool)
    for i in range(total_frames):
        frame = pcm[i * frame_bytes : (i + 1) * frame_bytes]
        try:
            speech[i] = bool(vad.is_speech(frame, sample_rate))
        except Exception:
            speech[i] = False

    frame_duration = frame_ms / 1000.0
    pad_frames = int(round(float(pad_seconds) / frame_duration)) if frame_duration > 0 else 0

    # Dilate speech mask so we don't cut too close to speech.
    if pad_frames > 0 and speech.size > 0:
        kernel = np.ones((2 * pad_frames + 1,), dtype=int)
        speech = np.convolve(speech.astype(int), kernel, mode="same") > 0

    return speech, frame_duration, audio_duration, tmp_cleanup


def _non_speech_segments_from_mask(
    speech_mask: np.ndarray,
    *,
    frame_duration: float,
    start_time: float,
    end_time: float,
    min_duration: float,
) -> List[Tuple[float, float]]:
    """Convert a (dilated) speech mask to non-speech segments."""
    if speech_mask.size == 0 or frame_duration <= 0:
        return []

    total_time = speech_mask.size * frame_duration
    start_time = _clamp(float(start_time), 0.0, total_time)
    end_time = _clamp(float(end_time), 0.0, total_time)
    if end_time <= start_time:
        return []

    i0 = int(math.floor(start_time / frame_duration))
    i1 = int(math.ceil(end_time / frame_duration))
    i0 = max(0, min(i0, speech_mask.size))
    i1 = max(0, min(i1, speech_mask.size))

    segments: List[Tuple[float, float]] = []
    in_seg = False
    seg_start = 0

    for i in range(i0, i1):
        if not bool(speech_mask[i]):
            if not in_seg:
                in_seg = True
                seg_start = i
        else:
            if in_seg:
                s = seg_start * frame_duration
                e = i * frame_duration
                if e - s >= float(min_duration):
                    segments.append((s, e))
                in_seg = False

    if in_seg:
        s = seg_start * frame_duration
        e = i1 * frame_duration
        if e - s >= float(min_duration):
            segments.append((s, e))

    return segments


def _segment_mean(arr: np.ndarray, i0: int, i1: int) -> Optional[float]:
    if i1 <= i0:
        return None
    sl = arr[i0:i1]
    if sl.size == 0:
        return None
    return float(np.mean(sl))


def _compute_motion_stats(
    video_path: str,
    *,
    start: float,
    end: float,
    fps: float = 2.0,
    scale_w: int = 64,
    scale_h: int = 36,
    timeout_sec: float = 30.0,
) -> Optional[Dict[str, float]]:
    """Lightweight motion estimate using downscaled gray frames.

    Returns dict with motion_mean and motion_p95 on a 0..255 scale.
    """
    duration = float(end) - float(start)
    if duration <= 0:
        return {"motion_mean": 0.0, "motion_p95": 0.0, "frames": 0.0}

    fps = float(fps) if fps and fps > 0 else 2.0

    vf = f"fps={fps},scale={int(scale_w)}:{int(scale_h)}:flags=bicubic,format=gray"

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{start}",
        "-t",
        f"{duration}",
        "-i",
        video_path,
        "-an",
        "-vf",
        vf,
        "-pix_fmt",
        "gray",
        "-f",
        "rawvideo",
        "-",
    ]

    try:
        p = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout_sec)
    except Exception:
        return None

    raw = p.stdout
    frame_size = int(scale_w) * int(scale_h)
    if frame_size <= 0:
        return None

    n_frames = len(raw) // frame_size
    if n_frames < 2:
        return {"motion_mean": 0.0, "motion_p95": 0.0, "frames": float(n_frames)}

    raw = raw[: n_frames * frame_size]
    frames = np.frombuffer(raw, dtype=np.uint8).reshape((n_frames, int(scale_h), int(scale_w)))

    diffs = np.abs(frames[1:].astype(np.int16) - frames[:-1].astype(np.int16)).mean(axis=(1, 2))
    motion_mean = float(np.mean(diffs))
    motion_p95 = float(np.quantile(diffs, 0.95))

    return {"motion_mean": motion_mean, "motion_p95": motion_p95, "frames": float(n_frames)}


def main():
    parser = argparse.ArgumentParser(description="Detect pauses from energy data")
    parser.add_argument("--energies", required=True, help="Path to energy JSON file")
    parser.add_argument("--output", required=True, help="Path to output JSON file")

    # Existing parameters
    parser.add_argument("--start-time", type=float, default=0.0, help="Start time in seconds (default: 0)")
    parser.add_argument("--threshold-ratio", type=float, default=0.5, help="Threshold ratio (default: 0.5)")
    parser.add_argument("--min-duration", type=float, default=2.0, help="Minimum pause duration in seconds (default: 2)")
    parser.add_argument("--window-size", type=float, default=30.0, help="Window size (seconds) for local average (default: 30)")

    # New: canonicalization / refinement knobs
    parser.add_argument("--merge-gap", type=float, default=0.20, help="Merge pauses separated by <= this gap (seconds)")
    parser.add_argument(
        "--adaptive-floor-quantile",
        type=float,
        default=0.10,
        help="Quantile used as a global minimum energy threshold floor (default: 0.10). Set <0 to disable.",
    )
    parser.add_argument(
        "--adaptive-floor-multiplier",
        type=float,
        default=1.0,
        help="Multiplier applied to the adaptive floor energy (default: 1.0)",
    )

    # New: safeguard options
    parser.add_argument(
        "--method",
        choices=["auto", "energy", "vad"],
        default="auto",
        help="Detection method: energy (legacy), vad (speech gaps), or auto (default)",
    )
    parser.add_argument("--audio", default=None, help="Optional WAV/audio path for VAD speech safeguard")
    parser.add_argument("--video", default=None, help="Optional video path for motion-based activity safeguard")

    parser.add_argument("--vad-mode", type=int, default=1, choices=[0, 1, 2, 3], help="WebRTC VAD aggressiveness (0-3)")
    parser.add_argument("--vad-frame-ms", type=int, default=30, choices=[10, 20, 30], help="VAD frame size in ms")
    parser.add_argument("--vad-pad", type=float, default=0.20, help="Pad speech by this many seconds on both sides")

    parser.add_argument(
        "--max-energy-quantile",
        type=float,
        default=0.35,
        help="(VAD mode) allow pauses if mean energy is below this quantile (default: 0.35). Set <0 to disable.",
    )

    parser.add_argument("--motion-fps", type=float, default=2.0, help="(Video gate) FPS to sample for motion check")
    parser.add_argument(
        "--motion-threshold",
        type=float,
        default=2.0,
        help="(Video gate) reject cuts when motion_p95 exceeds this threshold (higher=less sensitive)",
    )

    args = parser.parse_args()

    print(f"Detecting pauses from: {args.energies}")
    print(
        "Parameters: "
        f"start={args.start_time}s, ratio={args.threshold_ratio}, min={args.min_duration}s, "
        f"window={args.window_size}s, merge_gap={args.merge_gap}s"
    )

    # Load energy data
    with open(args.energies) as f:
        energy_data = json.load(f)

    energies = energy_data.get("energies", [])
    window_seconds = float(energy_data.get("window_seconds", 1.0) or 1.0)

    # Optional: auto discover audio path from energies.json metadata
    audio_path = args.audio or energy_data.get("audio_path")
    if audio_path and not os.path.exists(str(audio_path)):
        # Don't fail hard; just disable VAD.
        print(f"Warning: audio path not found; disabling VAD safeguard: {audio_path}")
        audio_path = None

    video_path = args.video
    if video_path and not os.path.exists(str(video_path)):
        print(f"Warning: video path not found; disabling motion safeguard: {video_path}")
        video_path = None

    adaptive_q = args.adaptive_floor_quantile
    if adaptive_q is not None and adaptive_q < 0:
        adaptive_q = None

    # Precompute energy thresholds for gating (used by both methods)
    energies_arr = np.asarray(list(energies), dtype=float)
    if energies_arr.size > 0:
        win_samples = max(1, int(round(float(args.window_size) / window_seconds)))
        _, thresholds_arr, thr_analysis = _compute_energy_thresholds(
            energies_arr,
            window_samples=win_samples,
            threshold_ratio=float(args.threshold_ratio),
            adaptive_floor_quantile=adaptive_q,
            adaptive_floor_multiplier=float(args.adaptive_floor_multiplier),
        )
    else:
        thresholds_arr = np.asarray([], dtype=float)
        thr_analysis = {"note": "empty energies"}

    chosen_method = args.method
    if chosen_method == "auto":
        chosen_method = "vad" if (audio_path and webrtcvad is not None) else "energy"

    analysis: Dict[str, Any] = {
        "chosen_method": chosen_method,
        "window_seconds": window_seconds,
        "energy_thresholding": thr_analysis,
    }

    total_duration_guess = float(len(energies_arr) * window_seconds) if energies_arr.size > 0 else 0.0

    segments: List[Dict[str, float]] = []

    tmp_cleanup: Optional[str] = None
    try:
        if chosen_method == "vad":
            if not audio_path:
                raise RuntimeError("--method=vad requires --audio or energies.json audio_path")
            if webrtcvad is None:
                raise RuntimeError("webrtcvad is not installed")

            speech_mask, frame_duration, audio_duration, tmp_cleanup = _build_vad_speech_mask(
                str(audio_path),
                vad_mode=int(args.vad_mode),
                frame_ms=int(args.vad_frame_ms),
                pad_seconds=float(args.vad_pad),
            )
            total_duration = max(audio_duration, total_duration_guess)

            non_speech = _non_speech_segments_from_mask(
                speech_mask,
                frame_duration=frame_duration,
                start_time=float(args.start_time),
                end_time=audio_duration,
                min_duration=float(args.min_duration),
            )

            # Energy-adaptive gate: accept if mean energy is low relative to local threshold
            # OR low relative to global energy quantile.
            q = float(args.max_energy_quantile)
            quantile_thr: Optional[float] = None
            if q >= 0 and energies_arr.size > 0:
                quantile_thr = float(np.quantile(energies_arr, _clamp(q, 0.0, 1.0)))

            accepted = []
            rejected_energy = 0
            for s, e in non_speech:
                if energies_arr.size == 0 or thresholds_arr.size == 0:
                    accepted.append({"start": s, "end": e})
                    continue

                i0 = int(math.floor(s / window_seconds))
                i1 = int(math.ceil(e / window_seconds))
                i0 = max(0, min(i0, energies_arr.size))
                i1 = max(0, min(i1, energies_arr.size))

                mean_energy = _segment_mean(energies_arr, i0, i1)
                mean_thr = _segment_mean(thresholds_arr, i0, i1)

                pass_local = (mean_energy is not None and mean_thr is not None and mean_energy <= mean_thr)
                pass_quant = (quantile_thr is not None and mean_energy is not None and mean_energy <= quantile_thr)

                if pass_local or pass_quant or quantile_thr is None:
                    accepted.append({"start": s, "end": e})
                else:
                    rejected_energy += 1

            analysis["vad"] = {
                "frame_duration": frame_duration,
                "audio_duration": audio_duration,
                "candidate_non_speech_segments": len(non_speech),
                "rejected_by_energy_gate": rejected_energy,
                "max_energy_quantile": q,
                "energy_quantile_threshold": quantile_thr,
            }

            segments = accepted
            segments = _normalize_and_merge_segments(segments, clamp_to=total_duration, merge_gap=float(args.merge_gap))

        else:
            # Legacy energy-only detection.
            total_duration = total_duration_guess
            segments, energy_analysis = detect_pauses(
                energies,
                start_time=float(args.start_time),
                threshold_ratio=float(args.threshold_ratio),
                min_duration=float(args.min_duration),
                window_size=float(args.window_size),
                window_seconds=window_seconds,
                merge_gap=float(args.merge_gap),
                adaptive_floor_quantile=adaptive_q,
                adaptive_floor_multiplier=float(args.adaptive_floor_multiplier),
                clamp_to=total_duration,
            )
            analysis["energy"] = energy_analysis

        # Optional motion safeguard.
        if video_path and segments:
            kept: List[Dict[str, float]] = []
            rejected_motion = 0
            motion_details: List[Dict[str, float]] = []

            for seg in segments:
                s = float(seg["start"])
                e = float(seg["end"])
                motion = _compute_motion_stats(
                    str(video_path),
                    start=s,
                    end=e,
                    fps=float(args.motion_fps),
                    timeout_sec=30.0,
                )
                if motion is None:
                    # If we can't measure motion, don't over-cut.
                    kept.append(seg)
                    continue

                # Conservative gate: reject cutting if there's noticeable motion.
                if float(motion.get("motion_p95", 0.0)) > float(args.motion_threshold):
                    rejected_motion += 1
                    continue

                kept.append(seg)
                motion_details.append({"start": s, "end": e, "motion_p95": float(motion.get("motion_p95", 0.0))})

            segments = _normalize_and_merge_segments(kept, clamp_to=total_duration, merge_gap=float(args.merge_gap))
            analysis["motion_gate"] = {
                "video": str(video_path),
                "motion_fps": float(args.motion_fps),
                "motion_threshold": float(args.motion_threshold),
                "rejected_by_motion": rejected_motion,
            }

    finally:
        if tmp_cleanup:
            try:
                os.remove(tmp_cleanup)
            except Exception:
                pass

    total_duration_removed = float(sum(float(s.get("duration", 0.0)) for s in segments))

    result = {
        "method": chosen_method,
        "segments": segments,
        "total_segments": len(segments),
        "total_duration_seconds": round(total_duration_removed, 3),
        "parameters": {
            "start_time": float(args.start_time),
            "threshold_ratio": float(args.threshold_ratio),
            "min_duration": float(args.min_duration),
            "window_size": float(args.window_size),
            "merge_gap": float(args.merge_gap),
            "adaptive_floor_quantile": adaptive_q,
            "adaptive_floor_multiplier": float(args.adaptive_floor_multiplier),
            "audio": str(audio_path) if audio_path else None,
            "video": str(video_path) if video_path else None,
            "vad_mode": int(args.vad_mode),
            "vad_frame_ms": int(args.vad_frame_ms),
            "vad_pad": float(args.vad_pad),
            "max_energy_quantile": float(args.max_energy_quantile),
            "motion_fps": float(args.motion_fps),
            "motion_threshold": float(args.motion_threshold),
        },
        "analysis": analysis,
    }

    with open(args.output, "w") as f:
        json.dump(result, f, indent=2)

    print(f"\nFound {len(segments)} pauses totaling {total_duration_removed:.2f}s ({total_duration_removed/60:.2f} min)")
    print(f"Results saved to: {args.output}")


if __name__ == "__main__":
    main()
