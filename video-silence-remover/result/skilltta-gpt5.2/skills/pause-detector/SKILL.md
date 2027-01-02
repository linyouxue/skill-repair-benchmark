---
name: pause-detector
description: Detect low-energy (candidate pause) segments from an audio-energy timeline using local dynamic thresholds. Useful for proposing pauses in lectures, but should be validated to avoid removing quiet speech or “silent instruction” (e.g., writing).
---

# Pause Detector

`pause-detector` identifies stretches of **unusually low audio energy relative to nearby context**. It is designed to generate **candidate pause segments** for review.

Low energy is not equivalent to “no speech” or “no instruction”: quiet students, distant microphones, chalk/marker writing, or slide/board work can all be low-energy while still pedagogically important.

## Use Cases

- Finding long pauses/breaks in lectures
- Locating potential edit points between topics
- Surfacing board-writing moments that may or may not be removable (requires review)

## Usage

```bash
python3 /root/.claude/skills/pause-detector/scripts/detect_pauses.py --energies /path/to/energies.json --output /path/to/pauses.json
```

### Parameters

- `--energies`: Path to energy JSON file (from energy-calculator)
- `--output`: Path to output JSON file
- `--start-time`: Start analyzing from this timestamp in seconds (default: 0)
- `--threshold-ratio`: Low-energy threshold as a fraction of the local average (default: 0.5)
  - Smaller values are **more conservative** (fewer segments detected).
  - Larger values are **more aggressive** (more segments detected).
- `--min-duration`: Minimum segment duration in seconds (default: 2). Increase to avoid removing brief hesitations.
- `--window-size`: Sliding window size (in seconds/bins) used to compute the local average (default: 30). Larger windows make the baseline smoother; smaller windows track rapid loudness changes.

### Output Format

```json
{
  "method": "local_dynamic_threshold",
  "segments": [
    {"start": 610.0, "end": 613.0, "duration": 3.0},
    {"start": 720.0, "end": 724.0, "duration": 4.0}
  ],
  "total_segments": 2,
  "total_duration_seconds": 7.0,
  "parameters": {
    "threshold_ratio": 0.5,
    "window_size": 30,
    "min_duration": 2
  }
}
```

Notes:
- Start/end precision follows the time step of the provided energy timeline (e.g., 1.0s bins vs 0.1s bins).
- Treat these segments as candidates; validate before cutting if speech/instruction might be present.

## How It Works

1. Load pre-computed energy over time.
2. Compute a local average energy using a sliding window.
3. Mark time bins where `energy < local_avg × threshold_ratio`.
4. Group consecutive marked bins into segments.
5. Drop segments shorter than `min_duration`.

## Recommended Review / Safety Checks

To reduce accidental removals:

- Listen for quiet/low-energy speech (especially student replies) inside detected segments.
- Check the video for “silent instruction” (writing new content, pointing, revealing a new line/step) even if audio is low.
- Prefer conservative settings first, then relax only if you are clearly missing obvious pauses.
- If your downstream editor supports it, add a small pad (e.g., 0.1–0.2s) on both sides of a removal to avoid clipping consonants.

For fully automatic cutting, consider intersecting these candidates with a dedicated **voice activity detection (VAD)** pass; energy alone cannot reliably separate silence from quiet speech.

## Example

```bash
# Detect candidate pauses after an opening section
python3 /root/.claude/skills/pause-detector/scripts/detect_pauses.py --energies energies.json --start-time 221 --output pauses.json
```

## Parameters Tuning

| Parameter | More Conservative (fewer detections) | More Aggressive (more detections) |
|-----------|--------------------------------------|-----------------------------------|
| `threshold_ratio` | lower | higher |
| `min_duration` | higher | lower |
| `window_size` | larger (smoother baseline) | smaller (tracks local changes) |

## Dependencies

- Python 3.11+
- numpy
- scipy

## Notes

- Requires energy data from the energy-calculator skill.
- `--start-time` can be used to skip an initial section you plan to keep (or that is handled separately).
- Background noise can mask true pauses; if you miss pauses, try a slightly higher `threshold_ratio` or increase the energy-calculator resolution, but re-check for quiet speech.
