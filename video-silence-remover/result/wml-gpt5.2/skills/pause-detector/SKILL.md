---
name: pause-detector
description: Detect removable pauses from energy data with optional speech (VAD) and visual-activity (motion) safeguards. Use for lecture/classroom shortening where quiet replies and silent teaching activity must be preserved.
---

# Pause Detector

Detects candidate pause segments from pre-computed energy data and (optionally) validates them with:

- **Speech safeguard (recommended):** WebRTC VAD over the underlying audio to avoid cutting quiet replies.
- **Visual-activity safeguard (recommended for classrooms):** a lightweight **motion check** over the video so silent instructional activity (writing, pointing, revealing material) is less likely to be removed.

Without `--audio`/`--video`, the tool falls back to energy-only detection.

## Use Cases

- Detecting **removable dead-air pauses** in lectures
- Avoiding false cuts during **quiet student answers** (use `--audio`)
- Avoiding false cuts during **silent teaching activity** like writing/revealing content (use `--video`)

## Usage

### Energy-only (legacy)

```bash
python3 /root/.claude/skills/pause-detector/scripts/detect_pauses.py \
    --energies /path/to/energies.json \
    --min-duration 2 \
    --output /path/to/pauses.json
```

### Recommended for classroom recordings (speech + visual safeguards)

```bash
python3 /root/.claude/skills/pause-detector/scripts/detect_pauses.py \
    --energies /path/to/energies.json \
    --audio /path/to/audio.wav \
    --video /path/to/input_video.mp4 \
    --min-duration 2 \
    --output /path/to/pauses.json
```

## Parameters

Core:

- `--energies`: Path to energy JSON file (from energy-calculator)
- `--output`: Path to output JSON file
- `--start-time`: Start analyzing from this time in seconds (default: 0)
- `--threshold-ratio`: Low-energy threshold relative to local average (default: 0.5)
- `--min-duration`: Minimum pause duration in seconds (default: 2)
- `--window-size`: Local averaging window size in **seconds** (default: 30)

Canonicalization / sensitivity:

- `--merge-gap`: Merge pauses separated by ≤ this gap (seconds) to reduce fragmentation (default: 0.20)
- `--adaptive-floor-quantile`: Sets a global **minimum** energy threshold floor using this quantile (default: 0.10). Set `<0` to disable.
- `--adaptive-floor-multiplier`: Multiplier applied to the adaptive floor energy (default: 1.0)

Safeguards:

- `--method`: `auto` (default), `energy`, or `vad`
- `--audio`: Optional audio path for VAD safeguard (if omitted, will use `audio_path` from `energies.json` when present)
- `--video`: Optional video path for motion safeguard

VAD settings:

- `--vad-mode`: 0–3 aggressiveness (default: 1)
- `--vad-frame-ms`: 10/20/30 ms frames (default: 30)
- `--vad-pad`: Seconds of padding around detected speech to avoid cutting too close (default: 0.20)
- `--max-energy-quantile`: (VAD mode) additionally allow pauses when mean energy is below this quantile (default: 0.35). Set `<0` to disable.

Motion settings:

- `--motion-fps`: FPS to sample for motion estimation (default: 2.0)
- `--motion-threshold`: Reject cutting if motion is above this threshold (default: 2.0)

## Output Format

```json
{
  "method": "vad",
  "segments": [
    {"start": 610.12, "end": 613.48, "duration": 3.36},
    {"start": 720.00, "end": 724.02, "duration": 4.02}
  ],
  "total_segments": 2,
  "total_duration_seconds": 7.38,
  "parameters": {
    "threshold_ratio": 0.5,
    "window_size": 30,
    "min_duration": 2
  }
}
```

## Dependencies

- Python 3.11+
- numpy
- scipy
- (optional) webrtcvad
- (optional) ffmpeg (for video motion gating)

## Notes

- For lecture editing tasks, **always prefer using `--audio` and `--video`** to reduce extra/false cuts.
- Output segments are normalized (sorted/merged) and use **sub-second** boundaries when VAD is enabled.
