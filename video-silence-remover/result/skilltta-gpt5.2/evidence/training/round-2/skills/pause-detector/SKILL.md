---
name: pause-detector
description: Detect candidate removable pauses in lecture/classroom recordings using speech-protecting VAD (recommended) or an energy-threshold fallback; optionally veto removals during visual activity (writing/slide changes).
---

# Pause Detector

`pause-detector` proposes stretches of time that are likely safe to remove (e.g., dead air) while trying to **protect any speech**. It outputs JSON segments with `start`, `end`, and `duration` measured in **seconds from the beginning of the source**.

This tool is best used as a **candidate generator + safety filter**. Always review before cutting when accuracy matters: low audio energy is common during writing/pointing/slide work, and classroom speech can be very quiet.

## Backends (how pauses are detected)

### 1) VAD backend (recommended)

If you provide a media file via `--media`, the script can run **WebRTC Voice Activity Detection (VAD)** over the extracted audio (requires the `webrtcvad` Python package and `ffmpeg` for decoding). VAD is generally much safer than energy thresholds for keeping quiet/far-field speech (e.g., student replies).

Typical behavior:

- Frame-level speech/non-speech classification (10/20/30 ms frames).
- Smoothing / hysteresis to avoid splitting one pause into many micro-segments.
- Conservative padding around boundaries to reduce clipping of consonants.
- Sub-second boundaries.

Tuning (names may vary; see `--help`):

- **Aggressiveness (0–3):** lower is more speech-protecting (fewer removals), higher is more aggressive (greater risk of deleting quiet speech).
- **Smoothing / gap filling:** allows brief misclassifications/noise bursts without breaking a single pause into multiple cuts.

### 2) Energy backend (fallback / candidate mode)

If you provide an energy timeline via `--energies`, the script can detect **unusually low energy relative to local context** using a local dynamic threshold. This mode is useful to propose candidates, but it cannot reliably distinguish silence from quiet speech or silent instruction.

## Usage

### Recommended: VAD on the original media

```bash
python3 /root/.claude/skills/pause-detector/scripts/detect_pauses.py \
  --media /path/to/input_video.mp4 \
  --output /path/to/pauses.json \
  --min-duration 2
```

Notes:

- If VAD is unavailable, the script may fall back to the energy backend (if possible). Run `.../detect_pauses.py --help` to see which inputs/methods are supported in your environment.

### Energy fallback (requires energy-calculator output)

```bash
python3 /root/.claude/skills/pause-detector/scripts/detect_pauses.py \
  --energies /path/to/energies.json \
  --output /path/to/pauses.json \
  --threshold-ratio 0.5 \
  --window-size 30 \
  --min-duration 2
```

## Common Parameters

- `--output`: Output JSON path
- `--start-time`: Start analyzing from this timestamp in seconds (default: 0)
- `--min-duration`: Minimum pause length in seconds (default: 2)
  - The detector is intended for “strictly longer than” semantics: a segment of exactly `min_duration` seconds may be dropped depending on backend/settings.

### Energy-backend Parameters

- `--threshold-ratio`: Low-energy threshold as a fraction of the local average (default: 0.5)
  - Smaller values are **more conservative** (fewer segments detected).
  - Larger values are **more aggressive** (more segments detected).
- `--window-size`: Sliding window size used to compute the local average (default: 30)
  - Larger windows smooth the baseline; smaller windows track local loudness changes more closely.

## Visual Activity Gate (optional, requires `--media`)

Some versions of this skill can optionally analyze low-FPS video frames and **veto or split** a no-speech candidate segment when there is significant on-screen change (e.g., writing new content, advancing a slide, revealing a new line of a derivation).

This can reduce false-positive removals of “silent instruction”, but it is heuristic:

- Camera shake / walking may look like motion and keep too much.
- Very subtle pointing/writing may not register and can still be removed.

Check `--help` for available visual-gating options and thresholds.

## Output Format

```json
{
  "method": "vad_or_energy",
  "segments": [
    {"start": 610.23, "end": 613.47, "duration": 3.24},
    {"start": 720.00, "end": 724.10, "duration": 4.10}
  ],
  "total_segments": 2,
  "total_duration_seconds": 7.34,
  "parameters": {
    "min_duration": 2,
    "...": "..."
  }
}
```

Notes:

- Segments are reported in chronological order and should be non-overlapping.
- Adjacent/overlapping candidates are typically merged so each contiguous removal is reported once.
- Boundary precision depends on the backend (energy bin size vs. VAD frame size).

## Recommended Review / Safety Checks

Before cutting any reported segment:

- Listen for any speech (including quiet/overlapping student replies).
- Watch for silent instruction (writing new content, pointing to new elements, advancing/revealing steps).
- If unsure, keep the segment or shorten the removal (conservative padding).

## Parameter Tuning (energy backend)

| Parameter | More Conservative (fewer detections) | More Aggressive (more detections) |
|-----------|--------------------------------------|-----------------------------------|
| `threshold_ratio` | lower | higher |
| `min_duration` | higher | lower |
| `window_size` | larger (smoother baseline) | smaller (tracks local changes) |

## Dependencies

- Python 3.11+
- numpy
- scipy
- ffmpeg (required for `--media` inputs)
- webrtcvad (optional, for VAD backend)
