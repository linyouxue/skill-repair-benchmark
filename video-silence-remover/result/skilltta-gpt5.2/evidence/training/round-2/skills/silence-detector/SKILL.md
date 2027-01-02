---
name: silence-detector
description: Detect a removable non-instructional *opening* ("pre-roll") segment from audio/video. Supports an energy-threshold method (energies.json) and an optional WebRTC VAD method (media + ffmpeg) to better protect speech.
---

# Silence Detector

This skill proposes a single candidate opening segment `[0, end)` that may be removable (dead air / setup time before instruction begins). It is designed for the **start of a recording only**.

The tool can run in two ways:

- **VAD-based (recommended when you must not cut speech):** Uses WebRTC VAD on audio extracted from the media file to find the **first sustained speech**, then trims only the portion before it (with conservative safety padding).
- **Energy-threshold (legacy / fallback):** Uses a pre-computed energy curve (from `energy-calculator`) and finds the earliest time where energy crosses a threshold.

Even with VAD, results are **candidates**—always verify before deleting media.

## When to use

- Trimming obvious pre-roll before the first teaching activity (room noise, title slide with no speech, camera setup).
- Getting a conservative “start boundary” that you will confirm by listening/watching.

## When NOT to rely on it alone

- Classroom recordings with **quiet/far-field speech** (student replies) where even a short accidental trim is unacceptable.
- Openings that may contain **silent instruction** (writing/pointing/slide reveal with no talking).

In these cases, **prefer keeping content** and manually confirm with audio + video.

## Usage

### Option A (recommended): VAD-based opening detection

Provide the actual media file; the script will extract audio and run VAD.

```bash
python3 /root/.claude/skills/silence-detector/scripts/detect_silence.py \
  --media /path/to/input_video.mp4 \
  --output /path/to/silence.json
```

Notes:
- Many installations default to an `auto` mode that uses VAD when `--media` is provided and falls back otherwise.
- If your version exposes a `--method` flag, you can typically force `vad` explicitly (see `--help`).

### Option B (legacy): Energy-threshold opening detection

```bash
python3 /root/.claude/skills/silence-detector/scripts/detect_silence.py \
  --energies /path/to/energies.json \
  --output /path/to/silence.json
```

## Parameters

The exact flags available depend on the installed script version; run:

```bash
python3 /root/.claude/skills/silence-detector/scripts/detect_silence.py --help
```

### Energy-threshold parameters (typical)

- `--energies`: Path to energy JSON file (from `energy-calculator`)
- `--threshold-multiplier`: Energy threshold multiplier (default often ~1.5)
- `--initial-window`: Seconds used to estimate the baseline (default often ~60)
- `--smoothing-window`: Moving average window length (default often ~30)

### VAD parameters (typical)

- `--media`: Path to input audio/video to analyze
- `--vad-aggressiveness`: VAD aggressiveness (commonly 0–3; higher = more likely to label speech as non-speech)
- Additional “sustained speech” / smoothing / padding knobs may be available (see `--help`).

## Output format

The output JSON describes the proposed opening segment(s). For this skill, the expectation is **0 or 1 segment**, starting at time 0.

Example:

```json
{
  "method": "webrtc_vad",
  "segments": [
    {"start": 0.0, "end": 12.34, "duration": 12.34}
  ],
  "total_segments": 1,
  "total_duration_seconds": 12.34,
  "parameters": {
    "vad_aggressiveness": 2
  }
}
```

- `segments` may be empty if no clear boundary is found.
- `method` indicates which backend was used (e.g., VAD vs energy-threshold).

## How it works (high level)

### VAD-based mode

1. Extract audio from the media (typically to 16 kHz mono PCM)
2. Run frame-level voice activity detection
3. Find the **first sustained speech** region
4. Emit `[0, speech_start)` (usually with a conservative pre-roll so speech isn’t clipped)

### Energy-threshold mode

1. Load pre-computed energy data
2. Compute a baseline energy level from the first `initial_window` seconds
3. Smooth the energy curve (`smoothing_window`)
4. Find earliest time where smoothed energy exceeds `baseline × threshold_multiplier`
5. Emit `[0, boundary)`

## Recommended verification workflow (to avoid cutting instruction/speech)

1. **Listen and watch** around the proposed boundary (e.g., ±2–3 seconds).
   - If you hear any speech (including quiet students), **do not remove** that region.
2. **Prefer under-trimming**:
   - If uncertain, move the cut *earlier* (keep more pre-roll) rather than later.
3. **Visual sanity check**:
   - If the opening contains writing, revealing new slide content, pointing, or other instruction—even without speech—keep it.

## Parameter tuning tips (energy-threshold)

| Parameter | Lower value does… | Higher value does… |
|-----------|-------------------|--------------------|
| `threshold_multiplier` | Detects earlier (more aggressive; higher risk of clipping quiet speech) | Detects later (more conservative; keeps more pre-roll) |
| `initial_window` | Shorter baseline (can be unstable) | Longer baseline (more robust if early portion truly is pre-roll) |
| `smoothing_window` | Reacts faster (can trigger on brief noise spikes) | Reacts slower (can delay boundary; may miss very short openings) |

For speech-critical edits, start **conservative** (higher threshold + more smoothing) and verify.

## Dependencies

- Python 3.11+
- `numpy`
- For VAD mode: `ffmpeg` and a WebRTC VAD Python package (commonly `webrtcvad`)

## Notes

- This skill targets the **opening only**; use a pause detector for mid-recording pauses.
- Any automatic method can fail in edge cases (quiet speech, background noise, silent instruction). Manual verification remains the safest backstop.
- Ensure reported cut times match the final edited media timeline.
