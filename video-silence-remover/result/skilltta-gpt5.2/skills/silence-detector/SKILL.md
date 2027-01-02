---
name: silence-detector
description: Propose removable low-energy *opening* segments ("pre-roll") from audio/video by analyzing an energy time-series. Energy-only heuristic; validate with speech/visual checks before cutting.
---

# Silence Detector

This skill proposes an initial “silence / setup” segment at the start of a recording by analyzing a pre-computed energy curve (from `energy-calculator`). It is intended for trimming obvious pre-roll (e.g., dead air, room noise while the recording starts, title slide with no speech).

**Important:** This detector is **not a voice activity detector (VAD)**. Quiet speech (including distant/soft speakers), low microphone gain, or student replies can look like “silence” in an energy curve. Treat results as **candidates** and confirm before deleting media.

## When to use

- Trim a clearly low-energy opening before the first sustained speech or instruction.
- Generate a rough start boundary that you will verify by listening/watching.

## When NOT to rely on it alone

- Lecture/classroom recordings with quiet speakers, distant students, or strong background noise (HVAC, projector fans).
- Any scenario where removing even a fraction of a second of speech is unacceptable.

In these cases, cross-check with a VAD (e.g., WebRTC VAD) and/or visual activity (slide changes, writing) and **err on keeping content**.

## Usage

```bash
python3 /root/.claude/skills/silence-detector/scripts/detect_silence.py \
  --energies /path/to/energies.json \
  --output /path/to/silence.json
```

### Parameters

- `--energies`: Path to energy JSON file (from `energy-calculator`)
- `--output`: Path to output JSON file
- `--threshold-multiplier`: Energy threshold multiplier (default: 1.5)
- `--initial-window`: Seconds used to estimate the baseline (default: 60)
- `--smoothing-window`: Moving average window length (default: 30)

## Output format

```json
{
  "method": "energy_threshold",
  "segments": [
    {"start": 0, "end": 120, "duration": 120}
  ],
  "total_segments": 1,
  "total_duration_seconds": 120,
  "parameters": {
    "threshold_multiplier": 1.5,
    "initial_window": 60,
    "smoothing_window": 30
  }
}
```

- `segments` will be empty if no clear low-to-high energy transition is found.
- This skill is designed for the **opening only**; it does not detect pauses in the middle of a recording.

## How it works

1. Load pre-computed energy data
2. Compute a baseline energy level from the first `initial_window` seconds (assumed mostly non-speech)
3. Smooth the energy curve with a moving average (`smoothing_window`)
4. Find the earliest time where the smoothed energy exceeds `baseline × threshold_multiplier`
5. Emit a single segment `[0, boundary)` as the candidate opening to remove

## Recommended verification workflow (to avoid cutting speech)

1. **Listen around the proposed boundary** (e.g., ±2–3 seconds). If you hear any speech, do not remove that region.
2. **Be conservative with the cut point**:
   - If the boundary is close to speech onset, shift the cut *earlier* (keep more pre-roll) rather than later.
3. **Optional: validate with VAD**:
   - Extract audio to 16 kHz mono WAV and run a VAD to confirm there is no speech in `[0, end)`.
   - If VAD and energy disagree, prefer the safer choice (keep content).
4. **Optional: quick visual check**:
   - Even without speech, if the opening contains clear instructional activity (writing, revealing new slide content), keep it.

## Parameter tuning tips

| Parameter | Lower value does… | Higher value does… |
|-----------|-------------------|--------------------|
| `threshold_multiplier` | Detects earlier (more aggressive trimming; higher risk of clipping quiet speech) | Detects later (more conservative; keeps more pre-roll) |
| `initial_window` | Uses a shorter baseline (can be unstable) | Uses longer baseline (more robust if early portion truly is pre-roll) |
| `smoothing_window` | Reacts faster (can trigger on brief noise spikes) | Reacts slower (can delay boundary; may miss short openings) |

A safer starting point for speech-critical edits is usually a **higher** `threshold_multiplier` and **more** smoothing, followed by manual/VAD confirmation.

## Dependencies

- Python 3.11+
- numpy

## Notes

- Requires energy data from `energy-calculator`.
- Energy-only methods can confuse:
  - quiet speech with silence
  - background noise with speech
- Always ensure reported cut times match the final media timeline.
