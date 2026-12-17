---
name: pause-detector
description: Detect candidate pause/silence segments to remove. Prefer ffmpeg silencedetect on the video/audio; fall back to energy JSON local-threshold detection. Optionally filter candidates using scene-change detection to avoid cutting through quiet visual instruction.
---

# Pause Detector

Detects pauses/silent intervals **after** the opening.

This task type is tricky: a quiet interval can still contain instruction (writing on the board, revealing slide content). Use this detector to **propose** candidates, then be conservative and/or apply optional visual filters.

## Usage

### FFmpeg mode (recommended)

```bash
python3 /skills/pause-detector/scripts/detect_pauses.py \
  --video /path/to/input_video.mp4 \
  --output /path/to/pauses.json \
  --noise-db -45 \
  --min-duration 2 \
  --start-time 0
```

### Energy JSON mode (fallback)

```bash
python3 /skills/pause-detector/scripts/detect_pauses.py \
  --energies /path/to/energies.json \
  --output /path/to/pauses.json \
  --threshold-ratio 0.5 \
  --min-duration 2
```

Note: if the energy JSON was computed on only a slice of the audio, include
`analysis_start_seconds` in that JSON; the detector will offset detected pauses
back into the original timeline.

## Parameters (common)

- `--output`: Output JSON path
- `--start-time`: Skip analysis before this time (seconds)
- `--min-duration`: Minimum pause duration in seconds (default: 2.0). Prompt says **"longer than 2 seconds"**.
- `--merge-gap`: Merge segments separated by <= this gap (default: 0.05s)
- `--clamp-end`: Optional clamp on end times
- `--round` / `--no-round`: Control rounding of boundaries (default: 3 decimals)

## Parameters (ffmpeg mode)

- `--video` / `--audio`: Input media path
- `--noise-db`: Silence threshold in dB for `silencedetect` (default: -45). More negative => more conservative.

## Parameters (energy mode)

- `--threshold-ratio`: Low energy threshold relative to local average
- `--window-seconds`: Energy window used when computing energies (default: 1.0)
- `--local-window-seconds`: Local averaging window for dynamic threshold (default: 30.0)

## Scene-change filtering (optional but recommended)

When audio-based detection produces too many **extra cuts**, filter out pauses that overlap visual changes (e.g., slide transitions). This is conservative: if scene detection fails, the script leaves segments unchanged.

```bash
python3 /skills/pause-detector/scripts/filter_segments_by_scene.py \
  --video /path/to/input_video.mp4 \
  --segments /path/to/pauses.json \
  --output /path/to/pauses_scene_filtered.json \
  --scene-threshold 0.25 \
  --scene-pad 0.35
```

Tips:
- Increase `--scene-threshold` to detect fewer scene changes (less filtering).
- If you expect slow slide transitions, increase `--scene-pad` slightly.

## Notes

- Output format is compatible with `segment-combiner` and `video-processor`.
- For scoring with endpoint tolerance, avoid splitting a single pause into multiple adjacent cuts; merge nearby segments and round boundaries consistently.
