#!/usr/bin/env python3
'''silence-detector

Find an initial, non-instructional opening segment (typically dead air before the
lecture begins).

This script historically used only precomputed energy values. That approach can
mis-detect quiet speech as 'silence' and trim into the first spoken words.

To better protect speech (including quiet student replies), this script now
optionally supports a WebRTC VAD backend when a media file is available.

- Default behavior is backward compatible: if VAD is unavailable (or no media
  can be located), it falls back to the energy-threshold method.
- VAD mode is intentionally conservative (biases toward keeping a bit more audio
  rather than risking cutting into speech).

The output JSON is a dict containing a 'segments' list. Each segment has:
  {'start': 0.0, 'end': <seconds>, 'duration': <seconds>}
'''

from __future__ import annotations

import argparse
import json
import math
import os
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
    '''Legacy energy-threshold detector.

    Kept for backward compatibility with any external code importing this
    function.

    Returns:
      silence_end_index (float), analysis dict

    Historically the returned value was an index into the (optionally smoothed)
    energy array. Many pipelines treated that index as seconds when the energy
    hop was 1.0s.
    '''
    energies_arr = np.array(energies, dtype=float)

    if energies_arr.size == 0:
        return 0.0, {'initial_avg': 0.0, 'threshold': 0.0}

    initial_avg = float(np.mean(energies_arr[: min(initial_window, len(energies_arr))]))
    threshold = float(initial_avg * threshold_multiplier)

    if len(energies_arr) >= smoothing_window:
        smoothed = np.convolve(
            energies_arr,
            np.ones(smoothing_window, dtype=float) / float(smoothing_window),
            mode='valid',
        )
    else:
        smoothed = energies_arr

    silence_end_idx = 0
    for i, v in enumerate(smoothed):
        if float(v) > threshold:
            silence_end_idx = i
            break

    return float(silence_end_idx), {'initial_avg': initial_avg, 'threshold': threshold}


# ----------------------------
# Helpers
# ----------------------------

def _resolve_existing_path(path_str: str, *, base_dir: str) -> Optional[str]:
    if not path_str:
        return None

    cand = os.path.expanduser(path_str)

    if os.path.isabs(cand) and os.path.exists(cand):
        return os.path.abspath(cand)

    # Relative to current working directory
    if os.path.exists(cand):
        return os.path.abspath(cand)

    # Relative to energies JSON directory
    cand2 = os.path.join(base_dir, cand)
    if os.path.exists(cand2):
        return os.path.abspath(cand2)

    return None


def _ffprobe_duration_seconds(media_path: str, *, ffprobe_path: str = 'ffprobe') -> Optional[float]:
    cmd = [
        ffprobe_path,
        '-v',
        'error',
        '-show_entries',
        'format=duration',
        '-of',
        'default=noprint_wrappers=1:nokey=1',
        media_path,
    ]
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        text=True,
    )
    if proc.returncode != 0:
        return None
    try:
        v = float(proc.stdout.strip())
    except ValueError:
        return None
    if not math.isfinite(v) or v <= 0:
        return None
    return float(v)


def _infer_media_path_from_energy_json(
    energy_data: Dict[str, Any],
    energies_json_path: str,
    *,
    ffprobe_path: str = 'ffprobe',
) -> Optional[str]:
    '''Try to locate the source media for VAD in auto mode.

    Preference order:
      1) A path stored in the energy JSON metadata
      2) A sibling media file whose stem matches the energies JSON stem
      3) If exactly one media file exists in the same directory, use it
    '''
    base_dir = os.path.dirname(os.path.abspath(energies_json_path)) or '.'
    if not os.path.isdir(base_dir):
        return None

    # 1) Look for metadata-provided path
    for k in (
        'media',
        'media_path',
        'media_file',
        'input_media',
        'input_file',
        'source_media',
        'source_file',
        'video_path',
        'audio_path',
        'path',
    ):
        v = energy_data.get(k)
        if isinstance(v, str):
            resolved = _resolve_existing_path(v, base_dir=base_dir)
            if resolved:
                return resolved

    # 2) Guess from filename stem
    stem = os.path.splitext(os.path.basename(energies_json_path))[0]
    stems = [stem]
    suffixes = [
        '.energies',
        '_energies',
        '-energies',
        'energies',
        '.energy',
        '_energy',
        '-energy',
        'energy',
        '.rms',
        '_rms',
        '-rms',
        'rms',
        '.audio',
        '_audio',
        '-audio',
    ]
    for suf in suffixes:
        if stem.endswith(suf) and len(stem) > len(suf):
            stems.append(stem[: -len(suf)])

    seen = set()
    stems_uniq: List[str] = []
    for s in stems:
        if s and s not in seen:
            seen.add(s)
            stems_uniq.append(s)

    exts = ['.mp4', '.mkv', '.mov', '.webm', '.m4a', '.mp3', '.wav', '.flac', '.aac', '.ogg']

    candidates: List[str] = []
    for s in stems_uniq:
        for ext in exts:
            p = os.path.join(base_dir, s + ext)
            if os.path.isfile(p):
                ap = os.path.abspath(p)
                if ap not in candidates:
                    candidates.append(ap)

    # 3) If no stem match, but a single media file exists, use it
    if not candidates:
        media_files: List[str] = []
        try:
            for name in os.listdir(base_dir):
                lower = name.lower()
                if any(lower.endswith(ext) for ext in exts):
                    p = os.path.join(base_dir, name)
                    if os.path.isfile(p):
                        media_files.append(os.path.abspath(p))
        except OSError:
            return None

        if len(media_files) == 1:
            return media_files[0]
        return None

    # Optionally choose the closest match to total duration when available.
    total_seconds: Optional[float] = None
    for k in ('total_seconds', 'duration_seconds', 'duration'):
        if k in energy_data and energy_data[k] is not None:
            try:
                ts = float(energy_data[k])
            except (TypeError, ValueError):
                ts = 0.0
            if ts > 0:
                total_seconds = ts
                break

    if total_seconds is not None:
        best: Optional[str] = None
        best_diff: Optional[float] = None
        for p in candidates:
            d = _ffprobe_duration_seconds(p, ffprobe_path=ffprobe_path)
            if d is None:
                continue
            diff = abs(d - total_seconds)
            if best is None or best_diff is None or diff < best_diff:
                best = p
                best_diff = diff
        if best is not None and best_diff is not None and best_diff <= 2.0:
            return best

    return candidates[0]


def _infer_energy_step_seconds(energy_data: Dict[str, Any], energies: List[float]) -> float:
    '''Infer the time step between consecutive energy samples.'''
    for k in (
        'step_seconds',
        'hop_seconds',
        'frame_hop_seconds',
        'time_step_seconds',
        'energy_hop_seconds',
    ):
        if k in energy_data and energy_data[k] is not None:
            try:
                v = float(energy_data[k])
            except (TypeError, ValueError):
                v = 0.0
            if v > 0:
                return v

    # If explicit timestamps are present, estimate hop as median delta.
    times = energy_data.get('times')
    if isinstance(times, list) and len(times) == len(energies) and len(times) >= 2:
        diffs: List[float] = []
        for t1, t2 in zip(times, times[1:]):
            try:
                d = float(t2) - float(t1)
            except (TypeError, ValueError):
                continue
            if d > 0:
                diffs.append(d)
        if diffs:
            return float(np.median(np.array(diffs, dtype=float)))

    # Fallback: infer from total duration if present.
    total_seconds: Optional[float] = None
    for k in ('total_seconds', 'duration_seconds', 'duration'):
        if k in energy_data and energy_data[k] is not None:
            try:
                ts = float(energy_data[k])
            except (TypeError, ValueError):
                ts = 0.0
            if ts > 0:
                total_seconds = ts
                break
    if total_seconds is not None and energies:
        return float(total_seconds) / float(len(energies))

    return 1.0


def _extract_pcm_s16le(
    media_path: str,
    *,
    ffmpeg_path: str = 'ffmpeg',
    sample_rate_hz: int = 16000,
    channels: int = 1,
    max_duration_seconds: Optional[float] = None,
) -> bytes:
    '''Extract mono 16kHz signed 16-bit PCM from media using ffmpeg.'''
    cmd = [
        ffmpeg_path,
        '-nostdin',
        '-hide_banner',
        '-loglevel',
        'error',
        '-i',
        media_path,
    ]

    if max_duration_seconds is not None:
        cmd += ['-t', f'{float(max_duration_seconds):.3f}']

    cmd += [
        '-vn',
        '-ac',
        str(int(channels)),
        '-ar',
        str(int(sample_rate_hz)),
        '-f',
        's16le',
        '-',
    ]

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if proc.returncode != 0:
        err = proc.stderr.decode(errors='ignore').strip()
        raise RuntimeError(f'ffmpeg audio extraction failed (code={proc.returncode}): {err}')

    return proc.stdout


# ----------------------------
# Energy backend
# ----------------------------

def detect_initial_silence_energy(
    energies: List[float],
    *,
    step_seconds: float,
    threshold_multiplier: float,
    initial_window: float,
    smoothing_window: float,
    window_units: str,
    safety_seconds: float,
    min_initial_silence_seconds: float,
) -> Tuple[float, Dict[str, Any]]:
    '''Energy-based initial silence detector.

    window_units:
      - 'seconds': initial_window/smoothing_window are in seconds (default CLI behavior)
      - 'samples': interpret them as counts of energy samples (legacy behavior)
    '''
    energies_arr = np.array(energies, dtype=float)
    if energies_arr.size == 0:
        return 0.0, {
            'backend': 'energy_threshold',
            'energy_step_seconds': float(step_seconds) if step_seconds else None,
            'silence_end_seconds': 0.0,
            'reason': 'empty_energies',
        }

    step_seconds = float(step_seconds) if step_seconds and step_seconds > 0 else 1.0

    if window_units == 'samples':
        initial_frames = max(1, int(round(float(initial_window))))
        smoothing_frames = max(1, int(round(float(smoothing_window))))
    else:
        initial_frames = max(1, int(round(float(initial_window) / step_seconds)))
        smoothing_frames = max(1, int(round(float(smoothing_window) / step_seconds)))

    initial_avg = float(np.mean(energies_arr[: min(initial_frames, len(energies_arr))]))
    threshold = float(initial_avg * float(threshold_multiplier))

    if len(energies_arr) >= smoothing_frames:
        smoothed = np.convolve(
            energies_arr,
            np.ones(smoothing_frames, dtype=float) / float(smoothing_frames),
            mode='valid',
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
        'backend': 'energy_threshold',
        'energy_step_seconds': float(step_seconds),
        'window_units': str(window_units),
        'threshold_multiplier': float(threshold_multiplier),
        'initial_window': float(initial_window),
        'smoothing_window': float(smoothing_window),
        'initial_frames': int(initial_frames),
        'smoothing_frames': int(smoothing_frames),
        'initial_avg': float(initial_avg),
        'threshold': float(threshold),
        'first_exceed_index': int(silence_end_idx),
        'raw_silence_end_seconds': float(raw_silence_end_seconds),
        'safety_seconds': float(safety_seconds),
        'min_initial_silence_seconds': float(min_initial_silence_seconds),
        'silence_end_seconds': float(silence_end_seconds),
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
    '''Detect initial silence end time using WebRTC VAD.

    The end of initial silence is defined as (first sustained speech onset) - pre_roll.
    '''
    try:
        import webrtcvad  # type: ignore
    except Exception as e:  # noqa: BLE001
        raise RuntimeError('webrtcvad is not available; cannot use VAD backend') from e

    if frame_ms not in (10, 20, 30):
        raise ValueError('--vad-frame-ms must be one of: 10, 20, 30')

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
        raise RuntimeError('invalid frame sizing')

    n_frames = len(audio_bytes) // bytes_per_frame
    if n_frames <= 0:
        raise RuntimeError('no audio decoded (decoded PCM is empty)')

    vad = webrtcvad.Vad(int(aggressiveness))

    speech_flags: List[int] = []
    for i in range(n_frames):
        frame = audio_bytes[i * bytes_per_frame : (i + 1) * bytes_per_frame]
        try:
            speech_flags.append(1 if vad.is_speech(frame, sample_rate_hz) else 0)
        except Exception:
            # Conservative: if VAD errors for a frame, treat as speech to avoid trimming.
            speech_flags.append(1)

    window_frames = max(1, int(math.ceil(int(window_ms) / float(frame_ms))))
    required_speech = max(1, int(math.ceil(window_frames * float(speech_ratio))))

    csum = [0]
    for f in speech_flags:
        csum.append(csum[-1] + int(f))

    onset_frame: Optional[int] = None
    for start in range(0, n_frames - window_frames + 1):
        speech_count = csum[start + window_frames] - csum[start]
        if speech_count >= required_speech:
            for j in range(start, start + window_frames):
                if speech_flags[j]:
                    onset_frame = int(j)
                    break
            if onset_frame is None:
                onset_frame = int(start)
            break

    if onset_frame is None:
        analysis = {
            'backend': 'webrtcvad',
            'reason': 'no_sustained_speech_found_within_search_window',
            'sample_rate_hz': int(sample_rate_hz),
            'frame_ms': int(frame_ms),
            'aggressiveness': int(aggressiveness),
            'window_ms': int(window_ms),
            'speech_ratio': float(speech_ratio),
            'max_search_seconds': float(max_search_seconds),
            'frames_analyzed': int(n_frames),
            'speech_frames': int(sum(speech_flags)),
            'silence_end_seconds': 0.0,
        }
        return 0.0, analysis

    onset_time_seconds = float(onset_frame) * (float(frame_ms) / 1000.0)
    silence_end_seconds = max(0.0, onset_time_seconds - float(pre_roll_seconds))

    if silence_end_seconds < float(min_initial_silence_seconds):
        silence_end_seconds = 0.0

    analysis = {
        'backend': 'webrtcvad',
        'sample_rate_hz': int(sample_rate_hz),
        'frame_ms': int(frame_ms),
        'aggressiveness': int(aggressiveness),
        'window_ms': int(window_ms),
        'speech_ratio': float(speech_ratio),
        'window_frames': int(window_frames),
        'required_speech_frames': int(required_speech),
        'max_search_seconds': float(max_search_seconds),
        'frames_analyzed': int(n_frames),
        'speech_frames': int(sum(speech_flags)),
        'onset_frame': int(onset_frame),
        'onset_time_seconds': float(onset_time_seconds),
        'pre_roll_seconds': float(pre_roll_seconds),
        'min_initial_silence_seconds': float(min_initial_silence_seconds),
        'silence_end_seconds': float(silence_end_seconds),
    }

    return float(silence_end_seconds), analysis


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Detect initial silence / opening from energy data (optionally VAD)'
    )

    # Legacy interface
    parser.add_argument('--energies', required=True, help='Path to energy JSON file')
    parser.add_argument('--output', required=True, help='Path to output JSON file')
    parser.add_argument(
        '--threshold-multiplier',
        type=float,
        default=1.5,
        help='Energy threshold multiplier (default: 1.5)',
    )
    parser.add_argument(
        '--initial-window',
        type=float,
        default=60.0,
        help='Initial window for baseline, in seconds (default: 60)',
    )
    parser.add_argument(
        '--smoothing-window',
        type=float,
        default=30.0,
        help='Energy smoothing window, in seconds (default: 30)',
    )
    parser.add_argument(
        '--energy-window-units',
        choices=('seconds', 'samples'),
        default='seconds',
        help='Interpret --initial-window/--smoothing-window as seconds (default) or energy samples (legacy)',
    )

    # New options
    parser.add_argument(
        '--method',
        choices=('auto', 'energy', 'vad'),
        default='auto',
        help='Detection method: auto (prefer VAD if available), energy, or vad (default: auto)',
    )
    parser.add_argument(
        '--media',
        default=None,
        help='Path to source media (video/audio) for VAD-based opening detection',
    )
    parser.add_argument('--ffmpeg', default='ffmpeg', help='ffmpeg executable name/path (default: ffmpeg)')
    parser.add_argument('--ffprobe', default='ffprobe', help='ffprobe executable name/path (default: ffprobe)')

    # VAD parameters
    parser.add_argument('--vad-aggressiveness', type=int, default=2, help='WebRTC VAD aggressiveness 0-3 (default: 2)')
    parser.add_argument('--vad-frame-ms', type=int, default=30, help='VAD frame size in ms: 10/20/30 (default: 30)')
    parser.add_argument('--vad-window-ms', type=int, default=600, help='Window size for sustained speech detection in ms (default: 600)')
    parser.add_argument('--vad-speech-ratio', type=float, default=0.6, help='Required speech ratio in window (default: 0.6)')
    parser.add_argument('--vad-max-search-sec', type=float, default=300.0, help='Max seconds to scan for speech onset (default: 300)')

    # Safety knobs
    parser.add_argument(
        '--pre-roll-sec',
        type=float,
        default=0.15,
        help='Keep this much audio before detected speech onset (default: 0.15)',
    )
    parser.add_argument(
        '--min-initial-silence-sec',
        type=float,
        default=0.5,
        help='Do not output a cut shorter than this (default: 0.5)',
    )
    parser.add_argument(
        '--energy-safety-sec',
        type=float,
        default=0.0,
        help='Conservative margin for energy backend: subtract from detected boundary (default: 0.0)',
    )

    args = parser.parse_args()

    print(f'Detecting initial silence from: {args.energies}')
    print(f'Requested method: {args.method}')

    with open(args.energies) as f:
        energy_data = json.load(f)

    energies = energy_data.get('energies', [])
    if not isinstance(energies, list):
        energies = []

    try:
        total_seconds = float(energy_data.get('total_seconds', 0.0))
    except (TypeError, ValueError):
        total_seconds = 0.0

    step_seconds = _infer_energy_step_seconds(energy_data, energies)

    # Auto-infer media for VAD if not provided.
    media_path = args.media
    media_inferred = False
    if args.method in ('auto', 'vad') and not media_path:
        inferred = _infer_media_path_from_energy_json(
            energy_data,
            args.energies,
            ffprobe_path=args.ffprobe,
        )
        if inferred:
            media_path = inferred
            media_inferred = True
            print(f'Inferred media for VAD: {media_path}')

    analysis: Dict[str, Any] = {
        'requested_method': args.method,
        'total_seconds': float(total_seconds) if total_seconds else None,
        'energy_step_seconds': float(step_seconds),
        'media_inferred': bool(media_inferred),
    }

    silence_end_seconds: float = 0.0
    backend_used: str = 'energy_threshold'

    if args.method in ('auto', 'vad'):
        if not media_path:
            if args.method == 'vad':
                raise SystemExit('--media is required when --method vad (or it must be inferable from the energies JSON)')
        else:
            try:
                silence_end_seconds, vad_analysis = detect_initial_silence_vad(
                    media_path,
                    ffmpeg_path=args.ffmpeg,
                    aggressiveness=args.vad_aggressiveness,
                    frame_ms=args.vad_frame_ms,
                    window_ms=args.vad_window_ms,
                    speech_ratio=args.vad_speech_ratio,
                    max_search_seconds=args.vad_max_search_sec,
                    pre_roll_seconds=args.pre_roll_sec,
                    min_initial_silence_seconds=args.min_initial_silence_sec,
                )
                backend_used = 'vad_onset'
                analysis['vad'] = vad_analysis
            except Exception as e:  # noqa: BLE001
                if args.method == 'vad':
                    raise
                analysis['vad_error'] = str(e)

    if backend_used != 'vad_onset':
        silence_end_seconds, energy_analysis = detect_initial_silence_energy(
            energies,
            step_seconds=step_seconds,
            threshold_multiplier=args.threshold_multiplier,
            initial_window=args.initial_window,
            smoothing_window=args.smoothing_window,
            window_units=args.energy_window_units,
            safety_seconds=args.energy_safety_sec,
            min_initial_silence_seconds=args.min_initial_silence_sec,
        )
        backend_used = 'energy_threshold'
        analysis['energy'] = energy_analysis

    segments: List[Dict[str, float]] = []
    if silence_end_seconds > 0:
        segments.append({'start': 0.0, 'end': float(silence_end_seconds), 'duration': float(silence_end_seconds)})

    result = {
        'method': backend_used,
        'segments': segments,
        'total_segments': len(segments),
        'total_duration_seconds': float(silence_end_seconds) if silence_end_seconds > 0 else 0.0,
        'parameters': {
            'threshold_multiplier': float(args.threshold_multiplier),
            'initial_window': float(args.initial_window),
            'smoothing_window': float(args.smoothing_window),
            'energy_window_units': str(args.energy_window_units),
            'requested_method': args.method,
            'media': media_path,
            'pre_roll_seconds': float(args.pre_roll_sec),
            'min_initial_silence_seconds': float(args.min_initial_silence_sec),
            'energy_safety_seconds': float(args.energy_safety_sec),
            'vad_aggressiveness': int(args.vad_aggressiveness),
            'vad_frame_ms': int(args.vad_frame_ms),
            'vad_window_ms': int(args.vad_window_ms),
            'vad_speech_ratio': float(args.vad_speech_ratio),
            'vad_max_search_sec': float(args.vad_max_search_sec),
            'ffmpeg': args.ffmpeg,
            'ffprobe': args.ffprobe,
        },
        'analysis': analysis,
    }

    with open(args.output, 'w') as f:
        json.dump(result, f, indent=2)

    print()
    if silence_end_seconds > 0:
        print(f'Initial silence detected: {silence_end_seconds:.2f}s ({silence_end_seconds/60.0:.2f} min)')
    else:
        print('No initial silence segment detected.')
    print(f'Backend used: {backend_used}')
    print(f'Results saved to: {args.output}')


if __name__ == '__main__':
    main()
