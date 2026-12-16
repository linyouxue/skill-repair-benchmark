---
name: silence-detector
description: Detect non-instructional opening silence (pre-roll) at the start of a recording. Prefer ffmpeg silencedetect when available; fall back to energy JSON heuristics.
---

# Silence Detector

Detects **initial** (opening) silence segments. This is intended to remove non-instructional pre-roll such as setup time or title slides **when the audio track is silent**.

## Recommended approach

Use ffmpeg's `silencedetect` filter directly on the input video (or extracted audio). This avoids brittle Python dependencies and matches the environment constraints.

## Usage

### FFmpeg mode (recommended)

```bash
python3 /skills/silence-detector/scripts/detect_silence.py \
  --video /path/to/input_video.mp4 \
  --output /path/to/opening.json \
  --noise-db -45 \
  --min-duration 2
```

### Energy JSON mode (fallback)

```bash
python3 /skills/silence-detector/scripts/detect_silence.py \
  --energies /path/to/energies.json \
  --output /path/to/opening.json
```

## Parameters (common)

- `--output`: Path to output JSON file
- `--min-duration`: Minimum duration to consider as opening silence (default: 2.0). The prompt says **"longer than 2 seconds"**.
- `--round` / `--no-round`: Control rounding of boundaries (default: 3 decimals)

## Parameters (ffmpeg mode)

- `--video` / `--audio`: Input media for `silencedetect`
- `--noise-db`: Silence threshold in dB (default: -45). More negative => more conservative.
- `--start-tolerance`: Treat `silence_start <= tolerance` as starting at 0 (default: 0.15s)

## Parameters (energy mode)

- `--threshold-multiplier`: Multiplier on the baseline energy
- `--initial-window`: Seconds used to compute baseline
- `--smoothing-window`: Seconds for moving-average smoothing
- `--baseline-percentile`: Percentile of the initial window used as baseline (default: 10)
- `--baseline-max-ratio`: Only cut if baseline is sufficiently below overall median (default: 0.8)
- `--hold-seconds`: Require this many consecutive seconds above threshold to end opening

## Output format

```json
{
  "method": "ffmpeg_silencedetect",
  "segments": [
    {"start": 0.0, "end": 12.345, "duration": 12.345}
  ],
  "total_segments": 1,
  "total_duration_seconds": 12.345,
  "parameters": {"min_duration": 2.0, "noise_db": -45.0, "round": 3},
  "diagnostics": {"intervals_detected": 3}
}
```

## Notes

- Silence alone is not always safe to remove if there is visual instruction (writing, slide reveal). For non-opening pauses, consider filtering candidates with the scene-change filter:
  - `python3 /skills/pause-detector/scripts/filter_segments_by_scene.py ...`
- Output is compatible with `segment-combiner` and `video-processor`.
