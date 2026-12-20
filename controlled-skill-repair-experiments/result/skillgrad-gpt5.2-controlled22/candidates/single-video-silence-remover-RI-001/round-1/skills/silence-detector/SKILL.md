---
name: silence-detector
description: Detect initial silence segments in audio/video using energy-based analysis. Use when you need to find low-energy periods at the start of recordings (title slides, setup time, pre-roll silence).
---

# Silence Detector

Detects initial silence segments by analyzing pre-computed energy data. Finds the transition point from low-energy silence to higher-energy content.

## Timebase contract (read before using)

- The input `energies` is a **per-second** series where index `t` corresponds to the interval **[t, t+1) seconds** in the original audio/video.
- Every emitted segment time (`start`, `end`, `duration`) is in **original seconds** on that same timeline.
- If you smooth/aggregate energies before converting indices back into seconds, you must either:
  - use a **length-preserving** smoothing method where smoothed index `t` still refers to original second `t`, **or**
  - explicitly compensate indices by the window alignment offset and document the chosen semantics (trailing vs centered).

Read references/timebase-and-smoothing.md when you smooth a time series and then emit timestamps from its indices. Skip when you do no smoothing/aggregation before timestamp conversion.

## Usage

```bash
python3 /root/.claude/skills/silence-detector/scripts/detect_silence.py \
    --energies /path/to/energies.json \
    --output /path/to/silence.json
```

### Parameters

- `--energies`: Path to energy JSON file (from energy-calculator)
- `--output`: Path to output JSON file
- `--threshold-multiplier`: Energy threshold multiplier (default: 1.5)
- `--initial-window`: Seconds for baseline calculation (default: 60)
- `--smoothing-window`: Moving average window in seconds (default: 30)

### Output Format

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

## How It Works

1. Load pre-computed energy data
2. Calculate baseline from first N seconds (likely silent)
3. Apply **length-preserving** smoothing aligned to original seconds
4. Find the first second where smoothed energy exceeds baseline × multiplier

## Dependencies

- Python 3.11+
- numpy

## Example

```bash
# Detect initial silence from energy data
python3 /root/.claude/skills/silence-detector/scripts/detect_silence.py \
    --energies energies.json \
    --threshold-multiplier 1.5 \
    --output silence.json

# Result: Initial silence detected and saved to silence.json
```

## Parameters Tuning

| Parameter | Lower Value | Higher Value |
|-----------|-------------|--------------|
| threshold_multiplier | More sensitive | More conservative |
| initial_window | Shorter baseline | Longer baseline |
| smoothing_window | Less smoothing | More smoothing |

## Notes

- Requires energy data from energy-calculator skill
- Works best when initial period has distinctly lower energy
- Returns empty segments list if no clear transition found
- Run the documented defaults first. Change thresholds only when signal or visual evidence contradicts that candidate, never merely to match a desired compression total
- Output format compatible with segment-combiner
