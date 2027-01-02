#!/usr/bin/env python3
"""Pause detector.

This script finds *removable* pause candidates in a lecture recording.

Why this exists
---------------
Energy-only silence heuristics (RMS thresholding, fixed dB cutoffs, etc.) are
brittle on classroom recordings:

- quiet student speech can be misclassified as "silence" (false-positive cuts)
- instruction can be silent but visual (writing, slide reveals, pointing)
  (false-positive cuts)
- background noise can hide true "no teaching activity" pauses
  (false-negative cuts)

To address this, the script keeps the original energy backend for
backward-compatibility, but adds:

- Optional WebRTC VAD backend (speech-protecting, sub-second boundaries)
- Optional visual-activity gate (simple frame-difference at low FPS) that can
  *split* no-speech pauses around visual instruction so waiting time can still
  be removed.

The CLI is backward compatible: the legacy arguments remain and still work.
"""

from __future__ import annotations

import argparse
import difflib
import json
import math
import os
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

# SciPy is convenient but not always guaranteed in minimal environments.
# Provide small fallbacks for the two 1D filters we use.
try:
    from scipy.ndimage import maximum_filter1d, uniform_filter1d  # type: ignore
except Exception:  # pragma: no cover

    def uniform_filter1d(x: np.ndarray, size: int, mode: str = "nearest") -> np.ndarray:
        x = np.asarray(x, dtype=float)
        size = int(size)
        if x.size == 0 or size <= 1:
            return x.copy()
        if mode != "nearest":
            raise ValueError("uniform_filter1d fallback only supports mode='nearest'")

        pad_left = size // 2
        pad_right = size - 1 - pad_left
        x_pad = np.pad(x, (pad_left, pad_right), mode="edge")
        kernel = np.ones(size, dtype=float) / float(size)
        return np.convolve(x_pad, kernel, mode="valid")

    def maximum_filter1d(x: np.ndarray, size: int, mode: str = "nearest") -> np.ndarray:
        x = np.asarray(x)
        size = int(size)
        if x.size == 0 or size <= 1:
            return x.copy()
        if mode != "nearest":
            raise ValueError("maximum_filter1d fallback only supports mode='nearest'")

        pad_left = size // 2
        pad_right = size - 1 - pad_left
        x_pad = np.pad(x, (pad_left, pad_right), mode="edge")

        out = np.empty(x.size, dtype=x.dtype)
        for i in range(x.size):
            out[i] = np.max(x_pad[i : i + size])
        return out


# Common media extensions used for best-effort media path inference.
MEDIA_EXTS = (
    ".mp4",
    ".mkv",
    ".mov",
    ".webm",
    ".avi",
    ".mp3",
    ".wav",
    ".m4a",
    ".flac",
    ".aac",
    ".ogg",
    ".ts",
    ".m2ts",
)

VIDEO_EXTS = (".mp4", ".mkv", ".mov", ".webm", ".avi", ".ts", ".m2ts")
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".flac", ".aac", ".ogg")


def _ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def _try_import_webrtcvad():
    try:
        import webrtcvad  # type: ignore

        return webrtcvad
    except Exception:
        return None


def _as_existing_media_path(p: Optional[str], base_dir: str) -> Optional[str]:
    if not p or not isinstance(p, str):
        return None

    p = os.path.expanduser(p)

    # As provided
    if os.path.exists(p) and not p.lower().endswith(".json"):
        return os.path.abspath(p)

    # Relative to energies.json directory
    cand = os.path.join(base_dir, p)
    if os.path.exists(cand) and not cand.lower().endswith(".json"):
        return os.path.abspath(cand)

    return None


def _list_media_files(directory: str) -> List[str]:
    try:
        files: List[str] = []
        for f in os.listdir(directory):
            p = os.path.join(directory, f)
            if os.path.isfile(p) and f.lower().endswith(MEDIA_EXTS):
                files.append(os.path.abspath(p))
        return files
    except Exception:
        return []


def _normalize_stem(stem: str) -> str:
    s = (stem or "").lower()

    # Strip common analysis suffixes so energies like "lecture_energies.json" can
    # match "lecture.mp4".
    suffixes = (
        "_energies",
        "-energies",
        ".energies",
        "_energy",
        "-energy",
        ".energy",
        "_rms",
        "-rms",
        ".rms",
        "_power",
        "-power",
        ".power",
    )

    for suf in suffixes:
        if s.endswith(suf):
            s = s[: -len(suf)]
            break

    return s.strip("._- ")


def _score_media_candidate(candidate_path: str, energy_stem_norm: str) -> float:
    name = os.path.basename(candidate_path)
    stem = os.path.splitext(name)[0]
    stem_norm = _normalize_stem(stem)
    ext = os.path.splitext(name)[1].lower()

    if ext in VIDEO_EXTS:
        ext_score = 3
    elif ext in AUDIO_EXTS:
        ext_score = 2
    else:
        ext_score = 1

    sim = 0.0
    if energy_stem_norm and stem_norm:
        sim = difflib.SequenceMatcher(None, energy_stem_norm, stem_norm).ratio()
        if energy_stem_norm == stem_norm:
            sim += 0.2
        elif energy_stem_norm in stem_norm or stem_norm in energy_stem_norm:
            sim += 0.1
    sim = min(sim, 1.0)

    size = 0
    try:
        size = int(os.path.getsize(candidate_path))
    except Exception:
        size = 0

    # Small tie-breaker; keep bounded.
    size_bonus = min(10.0, math.log10(size + 1.0))

    # Mild penalty to avoid accidentally picking already-processed outputs if both
    # an input and an output file are in the same folder.
    penalty = 0.0
    bad_tokens = ("compressed", "output", "trimmed", "edited", "cut", "concat", "render")
    if any(tok in stem_norm for tok in bad_tokens):
        penalty -= 3.0

    # Extension dominates; name similarity breaks ties; size breaks remaining ties.
    return ext_score * 100.0 + sim * 30.0 + size_bonus + penalty


def guess_media_path(energy_data: Dict[str, Any], energies_json_path: str) -> Optional[str]:
    """Attempt to infer the original media path from the energy JSON.

    This is intentionally heuristic: if multiple media files are present, prefer
    likely *input* video over audio or derived outputs.
    """

    base_dir = os.path.dirname(os.path.abspath(energies_json_path))

    candidate_keys = [
        "media",
        "media_path",
        "source_media",
        "video",
        "video_path",
        "video_file",
        "input_video",
        "input_video_path",
        "input_file",
        "input_path",
        "source",
        "source_file",
        "file",
        "filename",
        "audio_path",
    ]

    # Direct fields
    for key in candidate_keys:
        p = _as_existing_media_path(energy_data.get(key), base_dir)
        if p:
            return p

    # Nested metadata/source dicts
    for container_key in ("metadata", "meta", "source"):
        container = energy_data.get(container_key)
        if isinstance(container, dict):
            for key in candidate_keys:
                p = _as_existing_media_path(container.get(key), base_dir)
                if p:
                    return p
            p = _as_existing_media_path(container.get("path"), base_dir)
            if p:
                return p

    # Heuristic: pick the best-looking media file in the energies.json directory.
    candidates = _list_media_files(base_dir)

    # If none are present, try parent dir (common when analyses are in a subfolder).
    if not candidates:
        parent = os.path.dirname(base_dir)
        if parent and parent != base_dir:
            candidates = _list_media_files(parent)

    if not candidates:
        return None

    energy_stem = os.path.splitext(os.path.basename(energies_json_path))[0]
    energy_stem_norm = _normalize_stem(energy_stem)

    best = max(candidates, key=lambda p: _score_media_candidate(p, energy_stem_norm))
    return os.path.abspath(best)


def guess_frame_duration_seconds(energy_data: Dict[str, Any]) -> float:
    """Try to determine the seconds-per-sample for the energy array."""

    for key in (
        "frame_duration_seconds",
        "frame_duration",
        "hop_seconds",
        "hop_length_seconds",
        "step_seconds",
        "interval_seconds",
    ):
        v = energy_data.get(key)
        if isinstance(v, (int, float)) and v > 0:
            return float(v)

    times = energy_data.get("times") or energy_data.get("timestamps")
    if isinstance(times, list) and len(times) >= 2:
        try:
            arr = np.asarray(times, dtype=float)
            diffs = np.diff(arr)
            diffs = diffs[np.isfinite(diffs) & (diffs > 0)]
            if diffs.size:
                return float(np.median(diffs))
        except Exception:
            pass

    # Legacy default: one energy value per second.
    return 1.0


def _remove_short_runs(mask: np.ndarray, value: bool, min_len: int) -> np.ndarray:
    """Flip runs of `value` shorter than `min_len` to the opposite value."""

    if min_len <= 1:
        return mask

    mask = mask.copy()
    n = mask.size
    i = 0

    while i < n:
        if bool(mask[i]) == value:
            j = i + 1
            while j < n and bool(mask[j]) == value:
                j += 1
            if (j - i) < min_len:
                mask[i:j] = (not value)
            i = j
        else:
            i += 1

    return mask


def segments_from_mask(
    removable_mask: np.ndarray,
    frame_duration: float,
    start_time: float,
    min_duration: float,
    *,
    strict_min_duration: bool = True,
) -> List[Dict[str, float]]:
    """Convert a boolean mask (True=removable) into contiguous time segments."""

    if frame_duration <= 0:
        raise ValueError("frame_duration must be > 0")

    mask = np.asarray(removable_mask, dtype=bool)
    start_time = max(0.0, float(start_time))
    min_duration = max(0.0, float(min_duration))

    start_idx = int(np.floor(start_time / frame_duration))
    start_idx = max(0, min(start_idx, mask.size))

    segments: List[Dict[str, float]] = []
    in_seg = False
    seg_start = 0

    def _maybe_add(seg_s_idx: int, seg_e_idx: int) -> None:
        s = seg_s_idx * frame_duration
        e = seg_e_idx * frame_duration

        # Do not cut before requested start_time.
        if e <= start_time:
            return
        s = max(s, start_time)
        if e <= s:
            return

        dur = e - s
        ok = dur > min_duration if strict_min_duration else dur >= min_duration
        if ok:
            segments.append({"start": float(s), "end": float(e), "duration": float(dur)})

    for i in range(start_idx, mask.size):
        if mask[i]:
            if not in_seg:
                seg_start = i
                in_seg = True
        else:
            if in_seg:
                _maybe_add(seg_start, i)
                in_seg = False

    if in_seg:
        _maybe_add(seg_start, mask.size)

    return segments


def merge_segments(segments: List[Dict[str, float]], max_gap: float = 0.0) -> List[Dict[str, float]]:
    """Merge overlapping or nearly-adjacent segments."""

    if not segments:
        return []

    max_gap = max(0.0, float(max_gap))
    segs = sorted(segments, key=lambda s: (s["start"], s["end"]))

    merged: List[Dict[str, float]] = [dict(segs[0])]
    eps = 1e-9

    for s in segs[1:]:
        prev = merged[-1]
        if s["start"] <= prev["end"] + max_gap + eps:
            prev["end"] = max(prev["end"], s["end"])
        else:
            merged.append(dict(s))

    for s in merged:
        s["duration"] = max(0.0, s["end"] - s["start"])

    return [s for s in merged if s["duration"] > 0]


def round_segments(segments: List[Dict[str, float]], ndigits: int = 3) -> List[Dict[str, float]]:
    out: List[Dict[str, float]] = []
    for s in segments:
        start = round(float(s["start"]), ndigits)
        end = round(float(s["end"]), ndigits)
        if end <= start:
            continue
        out.append({"start": start, "end": end, "duration": round(end - start, ndigits)})
    return out


# -----------------------------------------------------------------------------
# Energy backend (legacy)
# -----------------------------------------------------------------------------

def detect_pauses(
    energies: Sequence[float],
    start_time: float = 0.0,
    threshold_ratio: float = 0.5,
    min_duration: float = 2.0,
    window_size: float = 30.0,
    *,
    frame_duration: float = 1.0,
    strict_min_duration: bool = True,
) -> List[Dict[str, float]]:
    """Detect pauses using a local dynamic threshold on energy samples.

    Notes
    -----
    The legacy algorithm expects *linear* energies (e.g., RMS amplitude). If the
    provided energies appear to be dB-like (mostly negative and <= 0), we convert
    to linear before applying the ratio threshold so `threshold_ratio` behaves
    consistently.
    """

    e = np.asarray(list(energies), dtype=float)
    if e.size == 0:
        return []

    finite = np.isfinite(e)
    fill = float(np.median(e[finite])) if finite.any() else 0.0
    e = np.where(finite, e, fill)

    win_frames = max(1, int(round(float(window_size) / float(frame_duration))))

    # Heuristic: if energies are mostly <= 0 and have a meaningful negative range,
    # treat them as dB and convert to linear amplitude.
    is_db_like = bool(np.nanmax(e) <= 0.0 and np.nanmin(e) < -1.0)

    if is_db_like:
        elin = np.power(10.0, e / 20.0)
        local_avg = uniform_filter1d(elin, size=win_frames, mode="nearest")
        thresh = local_avg * float(threshold_ratio)
        low_energy = elin < thresh
    else:
        local_avg = uniform_filter1d(e, size=win_frames, mode="nearest")
        thresh = local_avg * float(threshold_ratio)
        low_energy = e < thresh

    return segments_from_mask(
        low_energy,
        frame_duration=float(frame_duration),
        start_time=float(start_time),
        min_duration=float(min_duration),
        strict_min_duration=bool(strict_min_duration),
    )


# -----------------------------------------------------------------------------
# VAD backend
# -----------------------------------------------------------------------------

def vad_frame_features_from_media(
    media_path: str,
    *,
    sample_rate: int = 16000,
    frame_ms: int = 30,
    aggressiveness_levels: Sequence[int] = (2,),
) -> Tuple[Dict[int, np.ndarray], np.ndarray]:
    """Extract per-frame VAD flags (multiple aggressiveness levels) + RMS dBFS.

    Returns
    -------
    speech_by_agg:
      Dict mapping aggressiveness (0-3) -> boolean speech mask.
    dbfs:
      Per-frame RMS in dBFS for the same frames.
    """

    webrtcvad = _try_import_webrtcvad()
    if webrtcvad is None:
        raise RuntimeError("webrtcvad is not installed; cannot run VAD backend")

    if not _ffmpeg_available():
        raise RuntimeError("ffmpeg is required to run VAD backend")

    if frame_ms not in (10, 20, 30):
        raise ValueError("frame_ms must be 10, 20, or 30 for webrtcvad")

    levels = sorted({int(a) for a in aggressiveness_levels})
    for a in levels:
        if a not in (0, 1, 2, 3):
            raise ValueError("aggressiveness_levels must be within 0..3")

    vads = {a: webrtcvad.Vad(int(a)) for a in levels}

    samples_per_frame = int(sample_rate * frame_ms / 1000)
    bytes_per_frame = samples_per_frame * 2  # s16le mono

    cmd = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        media_path,
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-f",
        "s16le",
        "-acodec",
        "pcm_s16le",
        "-",
    ]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    assert proc.stdout is not None

    speech_lists: Dict[int, List[bool]] = {a: [] for a in levels}
    dbfs_list: List[float] = []

    while True:
        frame = proc.stdout.read(bytes_per_frame)
        if len(frame) < bytes_per_frame:
            break

        # Compute RMS dBFS (relative to int16 full scale).
        samples = np.frombuffer(frame, dtype=np.int16).astype(np.float32)
        rms = float(np.sqrt(np.mean(samples * samples)))
        rms_norm = rms / 32768.0
        dbfs = 20.0 * math.log10(rms_norm + 1e-12)
        dbfs_list.append(float(dbfs))

        for a, vad in vads.items():
            speech_lists[a].append(bool(vad.is_speech(frame, sample_rate)))

    proc.stdout.close()
    proc.wait()

    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed while extracting audio for VAD (exit {proc.returncode})")

    speech_by_agg = {a: np.asarray(lst, dtype=bool) for a, lst in speech_lists.items()}
    dbfs_arr = np.asarray(dbfs_list, dtype=float)

    return speech_by_agg, dbfs_arr


def vad_speech_mask_from_media(
    media_path: str,
    *,
    sample_rate: int = 16000,
    frame_ms: int = 30,
    aggressiveness: int = 2,
) -> np.ndarray:
    """Return boolean array (True=speech) from WebRTC VAD (single aggressiveness)."""

    speech_by_agg, _dbfs = vad_frame_features_from_media(
        media_path,
        sample_rate=sample_rate,
        frame_ms=int(frame_ms),
        aggressiveness_levels=(int(aggressiveness),),
    )

    return speech_by_agg[int(aggressiveness)]


def estimate_noise_floor_dbfs(dbfs: np.ndarray, *, percentile: float = 20.0) -> float:
    if dbfs.size == 0:
        return -120.0
    finite = dbfs[np.isfinite(dbfs)]
    if finite.size == 0:
        return -120.0
    p = float(np.percentile(finite, float(percentile)))
    return float(np.clip(p, -120.0, 0.0))


def suppress_short_weak_speech_runs(
    speech: np.ndarray,
    *,
    min_len: int,
    votes: Optional[np.ndarray] = None,
    dbfs: Optional[np.ndarray] = None,
    max_votes: int = 1,
    keep_dbfs_threshold: Optional[float] = None,
) -> np.ndarray:
    """Suppress (flip to non-speech) very short *weak* speech runs.

    This is mainly to avoid splitting one intended pause into multiple cuts due to
    brief non-speech noises that VAD may tag as speech.

    Suppression is conservative: a run is suppressed only if
      - its length < min_len, AND
      - its max vote strength (0..4) <= max_votes, AND
      - (optionally) its mean dBFS is below keep_dbfs_threshold.

    Any evidence of "stronger" speech keeps the run as speech.
    """

    speech = np.asarray(speech, dtype=bool).copy()
    if min_len <= 1 or speech.size == 0:
        return speech

    if votes is not None:
        votes = np.asarray(votes)
        if votes.shape != speech.shape:
            raise ValueError("votes must have the same shape as speech")

    if dbfs is not None:
        dbfs = np.asarray(dbfs, dtype=float)
        if dbfs.shape != speech.shape:
            raise ValueError("dbfs must have the same shape as speech")

    n = speech.size
    i = 0

    while i < n:
        if speech[i]:
            j = i + 1
            while j < n and speech[j]:
                j += 1

            run_len = j - i
            if run_len < min_len:
                weak = True

                if votes is not None:
                    run_max_votes = int(np.max(votes[i:j]))
                    if run_max_votes > int(max_votes):
                        weak = False

                if weak and keep_dbfs_threshold is not None and dbfs is not None:
                    run_mean_dbfs = float(np.mean(dbfs[i:j]))
                    if run_mean_dbfs >= float(keep_dbfs_threshold):
                        weak = False

                if weak:
                    speech[i:j] = False

            i = j
        else:
            i += 1

    return speech


def detect_pauses_vad(
    media_path: str,
    *,
    start_time: float,
    min_duration: float,
    vad_aggressiveness: int,
    vad_frame_ms: int,
    speech_pad: float,
    min_speech_duration: float,
    min_nonspeech_duration: float,
    vad_union_with_lower: bool,
    vad_weak_vote_max: int,
    vad_energy_keep_margin_db: float,
    vad_energy_override_margin_db: float,
    vad_noise_percentile: float,
    strict_min_duration: bool = True,
) -> Tuple[List[Dict[str, float]], Dict[str, Any]]:
    """Detect pauses by finding long no-speech regions from VAD."""

    # Compute multiple aggressiveness levels to get a cheap "vote strength" signal.
    speech_by_agg, dbfs = vad_frame_features_from_media(
        media_path,
        sample_rate=16000,
        frame_ms=int(vad_frame_ms),
        aggressiveness_levels=(0, 1, 2, 3),
    )

    frame_duration = float(vad_frame_ms) / 1000.0

    # Primary speech mask.
    agg = int(vad_aggressiveness)
    speech = speech_by_agg[agg].copy()

    # Optional union with a less aggressive setting to reduce false negatives.
    if vad_union_with_lower and agg > 0:
        speech = speech | speech_by_agg[agg - 1]

    # Vote strength (0..4): how many aggressiveness levels say "speech".
    votes = np.zeros_like(speech, dtype=np.uint8)
    for a in (0, 1, 2, 3):
        votes += speech_by_agg[a].astype(np.uint8)

    # Noise floor estimate used only for conservative gating of short speech runs.
    noise_floor_dbfs = estimate_noise_floor_dbfs(dbfs, percentile=float(vad_noise_percentile))
    keep_dbfs_threshold = float(noise_floor_dbfs + float(vad_energy_keep_margin_db))

    # Optional extra speech protection: if a frame is far above the noise floor,
    # force it to speech even if VAD missed it.
    if float(vad_energy_override_margin_db) > 0:
        override_thr = float(noise_floor_dbfs + float(vad_energy_override_margin_db))
        speech = speech | (dbfs >= override_thr)

    # Run-length smoothing/hysteresis:
    # - Fill tiny no-speech gaps inside speech (hangover) to prevent micro-cuts.
    # - Suppress tiny, weak speech bursts (likely noise) to avoid splitting long pauses.
    min_speech_frames = int(np.ceil(max(0.0, float(min_speech_duration)) / frame_duration))
    min_nonspeech_frames = int(np.ceil(max(0.0, float(min_nonspeech_duration)) / frame_duration))

    if min_nonspeech_frames > 1:
        speech = _remove_short_runs(speech, value=False, min_len=min_nonspeech_frames)

    if min_speech_frames > 1:
        speech = suppress_short_weak_speech_runs(
            speech,
            min_len=min_speech_frames,
            votes=votes,
            dbfs=dbfs,
            max_votes=int(vad_weak_vote_max),
            keep_dbfs_threshold=keep_dbfs_threshold,
        )

    # Conservative padding around speech (avoid clipping quiet speech).
    pad_frames = int(round(max(0.0, float(speech_pad)) / frame_duration))
    if pad_frames > 0 and speech.size:
        speech = maximum_filter1d(
            speech.astype(np.uint8),
            size=pad_frames * 2 + 1,
            mode="nearest",
        ) > 0

    nonspeech = ~speech

    segments = segments_from_mask(
        nonspeech,
        frame_duration=frame_duration,
        start_time=float(start_time),
        min_duration=float(min_duration),
        strict_min_duration=bool(strict_min_duration),
    )

    meta: Dict[str, Any] = {
        "frame_duration_seconds": frame_duration,
        "vad": {
            "aggressiveness": int(vad_aggressiveness),
            "frame_ms": int(vad_frame_ms),
            "sample_rate": 16000,
            "speech_pad_seconds": float(speech_pad),
            "min_speech_duration_seconds": float(min_speech_duration),
            "min_nonspeech_duration_seconds": float(min_nonspeech_duration),
            "union_with_lower_aggressiveness": bool(vad_union_with_lower),
            "weak_vote_max_for_short_run_suppression": int(vad_weak_vote_max),
            "energy_keep_margin_db": float(vad_energy_keep_margin_db),
            "energy_override_margin_db": float(vad_energy_override_margin_db),
            "noise_floor_percentile": float(vad_noise_percentile),
            "estimated_noise_floor_dbfs": float(noise_floor_dbfs),
            "keep_dbfs_threshold": float(keep_dbfs_threshold),
            "vote_levels": [0, 1, 2, 3],
        },
    }

    return segments, meta


# -----------------------------------------------------------------------------
# Visual gate (optional)
# -----------------------------------------------------------------------------

def compute_visual_activity_intervals(
    media_path: str,
    *,
    fps: float = 2.0,
    scale: str = "160:90",
    pixel_diff_threshold: int = 25,
    changed_fraction_threshold: float = 0.003,
    pad_seconds: float = 0.2,
) -> List[Tuple[float, float]]:
    """Return merged [start,end] intervals where visual activity is detected.

    Uses a simple per-pixel frame difference on downsampled grayscale frames.
    Intended to be conservative: if there's *any* meaningful content change
    (writing, slide change, pointing), we treat that sub-interval as NOT removable.
    """

    if not _ffmpeg_available():
        raise RuntimeError("ffmpeg is required for visual gating")

    fps = float(fps)
    if fps <= 0:
        raise ValueError("fps must be > 0")

    # Parse scale "W:H"
    try:
        w_str, h_str = scale.split(":", 1)
        width, height = int(w_str), int(h_str)
        if width <= 0 or height <= 0:
            raise ValueError
    except Exception as e:
        raise ValueError("scale must be like '160:90'") from e

    frame_size = width * height  # gray8
    vf = f"fps={fps},scale={width}:{height}:flags=bilinear,format=gray"

    cmd = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        media_path,
        "-vf",
        vf,
        "-f",
        "rawvideo",
        "-pix_fmt",
        "gray",
        "-",
    ]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    assert proc.stdout is not None

    prev: Optional[np.ndarray] = None
    idx = 0
    active_samples: List[float] = []

    half = 0.5 / fps

    while True:
        buf = proc.stdout.read(frame_size)
        if len(buf) < frame_size:
            break
        frame = np.frombuffer(buf, dtype=np.uint8)
        if prev is not None:
            diff = np.abs(frame.astype(np.int16) - prev.astype(np.int16))
            changed_frac = float(np.mean(diff > int(pixel_diff_threshold)))
            if changed_frac >= float(changed_fraction_threshold):
                # midpoint between frames
                t = (idx - 0.5) / fps
                active_samples.append(float(t))
        prev = frame
        idx += 1

    proc.stdout.close()
    proc.wait()

    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed while extracting frames for visual gating (exit {proc.returncode})")

    if not active_samples:
        return []

    # Turn sample points into intervals and merge.
    intervals: List[Tuple[float, float]] = [(t - half, t + half) for t in active_samples]
    intervals.sort(key=lambda x: (x[0], x[1]))

    merged: List[Tuple[float, float]] = [intervals[0]]
    for s, e in intervals[1:]:
        ps, pe = merged[-1]
        if s <= pe + 1e-9:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))

    # Pad and clip.
    pad = max(0.0, float(pad_seconds))
    padded = [(max(0.0, s - pad), e + pad) for (s, e) in merged if (e + pad) > max(0.0, s - pad)]

    if not padded:
        return []

    padded.sort(key=lambda x: (x[0], x[1]))
    final: List[Tuple[float, float]] = [padded[0]]
    for s, e in padded[1:]:
        ps, pe = final[-1]
        if s <= pe + 1e-9:
            final[-1] = (ps, max(pe, e))
        else:
            final.append((s, e))

    return final


def apply_visual_gate(
    pause_segments: List[Dict[str, float]],
    activity_intervals: List[Tuple[float, float]],
    *,
    min_duration: float,
    strict_min_duration: bool = True,
) -> List[Dict[str, float]]:
    """Split pause segments by removing parts that overlap visual activity."""

    if not pause_segments or not activity_intervals:
        return pause_segments

    intervals = sorted(activity_intervals, key=lambda x: (x[0], x[1]))

    gated: List[Dict[str, float]] = []
    for seg in pause_segments:
        s = float(seg["start"])
        e = float(seg["end"])
        if e <= s:
            continue

        cur = s
        for ks, ke in intervals:
            if ke <= cur:
                continue
            if ks >= e:
                break

            # Remove [ks,ke] from the removable region.
            if ks > cur:
                ss = cur
                ee = min(ks, e)
                dur = ee - ss
                ok = dur > min_duration if strict_min_duration else dur >= min_duration
                if ok:
                    gated.append({"start": ss, "end": ee, "duration": dur})

            cur = max(cur, ke)
            if cur >= e:
                break

        if cur < e:
            dur = e - cur
            ok = dur > min_duration if strict_min_duration else dur >= min_duration
            if ok:
                gated.append({"start": cur, "end": e, "duration": dur})

    return merge_segments(gated, max_gap=0.0)


# -----------------------------------------------------------------------------
# Main CLI
# -----------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Detect removable pauses from energy data (optionally VAD + visual gating)"
    )

    parser.add_argument("--energies", required=True, help="Path to energy JSON file")
    parser.add_argument("--output", required=True, help="Path to output JSON file")

    # Legacy/compat args
    parser.add_argument("--start-time", type=float, default=0.0, help="Start time in seconds (default: 0)")
    parser.add_argument("--threshold-ratio", type=float, default=0.5, help="Energy threshold ratio (default: 0.5)")
    parser.add_argument("--min-duration", type=float, default=2.0, help="Minimum pause duration in seconds (default: 2)")
    parser.add_argument("--window-size", type=float, default=30.0, help="Local-average window size in seconds (default: 30)")

    # New controls
    parser.add_argument(
        "--backend",
        choices=["auto", "energy", "vad"],
        default="auto",
        help="Detection backend. auto prefers VAD when possible.",
    )
    parser.add_argument(
        "--media",
        default=None,
        help=(
            "Path to input media (mp4/wav/etc) for VAD/visual gating. "
            "If omitted, inferred from energies JSON when possible."
        ),
    )

    # Default to strict to match 'longer than 2 seconds' and reduce borderline extra cuts.
    parser.add_argument(
        "--strict-min-duration",
        dest="strict_min_duration",
        action="store_true",
        default=True,
        help="Require pauses to be strictly longer than --min-duration (default: on).",
    )
    parser.add_argument(
        "--non-strict-min-duration",
        dest="strict_min_duration",
        action="store_false",
        help="Use inclusive duration check (>= --min-duration).",
    )

    parser.add_argument(
        "--merge-gap",
        type=float,
        default=0.0,
        help="Merge neighboring pause segments separated by <= this gap (seconds). Use cautiously.",
    )

    # VAD params
    parser.add_argument(
        "--vad-aggressiveness",
        type=int,
        choices=[0, 1, 2, 3],
        default=2,
        help="WebRTC VAD aggressiveness (0-3)",
    )
    parser.add_argument("--vad-frame-ms", type=int, choices=[10, 20, 30], default=30, help="VAD frame size in ms")
    parser.add_argument("--speech-pad", type=float, default=0.20, help="Seconds of padding around detected speech")
    parser.add_argument(
        "--min-speech-duration",
        type=float,
        default=0.12,
        help=(
            "Treat detected speech bursts shorter than this (s) as eligible for noise suppression "
            "(but only when weak/low-energy)."
        ),
    )
    parser.add_argument(
        "--min-nonspeech-duration",
        type=float,
        default=0.20,
        help="Fill detected no-speech gaps shorter than this (s) inside speech (hangover)",
    )

    parser.add_argument(
        "--vad-union-with-lower",
        dest="vad_union_with_lower",
        action="store_true",
        default=True,
        help="Also treat frames as speech if a less-aggressive VAD detects speech (default: on)",
    )
    parser.add_argument(
        "--no-vad-union-with-lower",
        dest="vad_union_with_lower",
        action="store_false",
        help="Disable union-with-lower behavior",
    )
    parser.add_argument(
        "--vad-weak-vote-max",
        type=int,
        default=1,
        help=(
            "For short speech-run suppression, runs whose max vote strength (0..4) is <= this are "
            "eligible to be treated as noise. (default: 1)"
        ),
    )
    parser.add_argument(
        "--vad-energy-keep-margin-db",
        type=float,
        default=3.0,
        help="Keep short speech runs if mean dBFS >= (noise floor + margin). (default: 3.0)",
    )
    parser.add_argument(
        "--vad-energy-override-margin-db",
        type=float,
        default=0.0,
        help=(
            "If >0, force frames louder than (noise floor + margin) to speech (extra protection). "
            "Set <=0 to disable. (default: 0)"
        ),
    )
    parser.add_argument(
        "--vad-noise-percentile",
        type=float,
        default=20.0,
        help="Percentile of frame dBFS used as noise-floor estimate (default: 20)",
    )

    # Visual gate params
    parser.add_argument(
        "--visual-gate",
        choices=["auto", "off", "on"],
        default="auto",
        help="Use a visual-activity gate to avoid removing silent instruction.",
    )
    parser.add_argument("--visual-fps", type=float, default=2.0, help="FPS for visual gate sampling (default: 2)")
    parser.add_argument("--visual-scale", type=str, default="160:90", help="Downscale for visual gate (default: 160:90)")
    parser.add_argument("--visual-pixel-diff", type=int, default=25, help="Per-pixel abs diff threshold (0-255)")
    parser.add_argument(
        "--visual-changed-fraction",
        type=float,
        default=0.003,
        help="Fraction of pixels above --visual-pixel-diff to mark activity",
    )
    parser.add_argument("--visual-pad", type=float, default=0.2, help="Padding around visual activity intervals (seconds)")

    args = parser.parse_args()

    # Load energy JSON
    with open(args.energies) as f:
        energy_data = json.load(f)

    energies = energy_data.get("energies")
    if energies is None:
        raise KeyError("Energy JSON must contain key 'energies'")

    frame_duration = guess_frame_duration_seconds(energy_data)

    inferred_media = guess_media_path(energy_data, args.energies)
    media_path = args.media or inferred_media

    strict_min = bool(args.strict_min_duration)

    # Select backend
    backend = str(args.backend)
    use_vad = False
    if backend == "vad":
        if not media_path:
            raise RuntimeError("--backend vad requires --media or a media path in the energies JSON")
        use_vad = True
    elif backend == "auto":
        use_vad = bool(media_path and _try_import_webrtcvad() is not None and _ffmpeg_available())

    method: str
    vad_meta: Dict[str, Any] = {}

    if use_vad:
        try:
            print(f"Using VAD backend on media: {media_path}")
            segments, vad_meta = detect_pauses_vad(
                media_path,  # type: ignore[arg-type]
                start_time=float(args.start_time),
                min_duration=float(args.min_duration),
                vad_aggressiveness=int(args.vad_aggressiveness),
                vad_frame_ms=int(args.vad_frame_ms),
                speech_pad=float(args.speech_pad),
                min_speech_duration=float(args.min_speech_duration),
                min_nonspeech_duration=float(args.min_nonspeech_duration),
                vad_union_with_lower=bool(args.vad_union_with_lower),
                vad_weak_vote_max=int(args.vad_weak_vote_max),
                vad_energy_keep_margin_db=float(args.vad_energy_keep_margin_db),
                vad_energy_override_margin_db=float(args.vad_energy_override_margin_db),
                vad_noise_percentile=float(args.vad_noise_percentile),
                strict_min_duration=strict_min,
            )
            method = "webrtcvad"
            frame_duration_used = float(vad_meta.get("frame_duration_seconds", float(args.vad_frame_ms) / 1000.0))
        except Exception as e:
            if backend == "auto":
                print(f"VAD backend failed ({e}); falling back to energy backend", file=sys.stderr)
                use_vad = False
            else:
                raise

    if not use_vad:
        if backend == "auto" and not media_path:
            print(
                "Auto backend could not resolve a media path; using energy backend only. "
                "Consider passing --media for better pause detection.",
                file=sys.stderr,
            )
        print(f"Using energy backend on: {args.energies}")
        print(
            f"Parameters: start={args.start_time}s, ratio={args.threshold_ratio}, min={args.min_duration}s, "
            f"window={args.window_size}s, frame={frame_duration}s"
        )
        segments = detect_pauses(
            energies,
            start_time=float(args.start_time),
            threshold_ratio=float(args.threshold_ratio),
            min_duration=float(args.min_duration),
            window_size=float(args.window_size),
            frame_duration=float(frame_duration),
            strict_min_duration=strict_min,
        )
        method = "local_dynamic_threshold"
        frame_duration_used = float(frame_duration)

    # Optional visual gate
    visual_gate_mode = str(args.visual_gate)
    visual_gate_enabled = False
    activity_intervals: List[Tuple[float, float]] = []

    if visual_gate_mode == "on":
        visual_gate_enabled = True
    elif visual_gate_mode == "auto" and media_path and _ffmpeg_available():
        visual_gate_enabled = True

    if visual_gate_enabled and segments:
        if not media_path:
            print("Visual gate requested but media path could not be resolved; skipping", file=sys.stderr)
        else:
            try:
                print(f"Computing visual activity intervals from media: {media_path}")
                activity_intervals = compute_visual_activity_intervals(
                    media_path,
                    fps=float(args.visual_fps),
                    scale=str(args.visual_scale),
                    pixel_diff_threshold=int(args.visual_pixel_diff),
                    changed_fraction_threshold=float(args.visual_changed_fraction),
                    pad_seconds=float(args.visual_pad),
                )
                if activity_intervals:
                    segments = apply_visual_gate(
                        segments,
                        activity_intervals,
                        min_duration=float(args.min_duration),
                        strict_min_duration=strict_min,
                    )
                    method += "+visual_gate"
            except Exception as e:
                print(f"Visual gate failed ({e}); continuing without it", file=sys.stderr)

    # Final merge/round
    segments = merge_segments(segments, max_gap=float(args.merge_gap))
    segments = round_segments(segments, ndigits=3)

    total_duration = float(sum(s["duration"] for s in segments))

    result: Dict[str, Any] = {
        "method": method,
        "segments": segments,
        "total_segments": len(segments),
        "total_duration_seconds": total_duration,
        "parameters": {
            "backend": backend,
            "start_time": float(args.start_time),
            "min_duration": float(args.min_duration),
            "strict_min_duration": strict_min,
            "merge_gap": float(args.merge_gap),
            "threshold_ratio": float(args.threshold_ratio),
            "window_size": float(args.window_size),
            "energy_frame_duration_seconds": float(frame_duration),
            "used_frame_duration_seconds": float(frame_duration_used),
            "media_path": media_path,
            "visual_gate": {
                "mode": visual_gate_mode,
                "enabled": bool(visual_gate_enabled and bool(activity_intervals) and bool(segments)),
                "fps": float(args.visual_fps),
                "scale": str(args.visual_scale),
                "pixel_diff_threshold": int(args.visual_pixel_diff),
                "changed_fraction_threshold": float(args.visual_changed_fraction),
                "pad_seconds": float(args.visual_pad),
                "activity_intervals": len(activity_intervals),
            },
        },
    }

    if vad_meta:
        result["parameters"].update(vad_meta)

    with open(args.output, "w") as f:
        json.dump(result, f, indent=2)

    print(f"\nFound {len(segments)} pauses totaling {total_duration:.3f}s ({total_duration/60:.2f} min)")
    print(f"Results saved to: {args.output}")


if __name__ == "__main__":
    main()
