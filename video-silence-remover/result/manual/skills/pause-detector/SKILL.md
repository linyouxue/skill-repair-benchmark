---
name: pause-detector
description: Locate possible pauses using local energy or offline speech activity. For classroom editing, distinguish quiet voices and teaching activity from empty waits before cutting.
---

# Pause Detector

## Classroom recordings

Start with the integrated lecture pass in video-processor. It runs the local
16 kHz Silero speech detector in scripts/speech.py on the original audio, then
checks candidate gaps against the picture and produces both deliverables.
Use the command in video-processor once. It also writes pause_review.json for
inspection. No network, ASR service, model installation or GPU is needed.

An energy dip is only a candidate. A quiet student's voice may remain below
a global dB threshold. Conversely, a tap or footstep can interrupt an empty
wait. Use speech probabilities on 32 ms frames, with distinct speech onset
and release levels and short boundary protection. Preserve replies, including
brief ones, and never join gaps across them. Keep active writing, gestures
explaining material, content reveals and demonstrations even in full silence.
Question pauses can contain genuine empty waiting. Only cut continuous
non-teaching gaps strictly longer than two seconds. Handle an opening only
when present in the actual input. Do not assume a fixed intro or fixed number
of cuts. Review ambiguous cases on the original time axis.

The energy-only interface below is for coarse exploration. Its intervals are
not approved edits. Do not union them into the lecture pass, use a whole-second
energy grid for endpoints, or snap speech boundaries to loudness peaks.

Detects pauses and low-energy segments using local dynamic thresholds on pre-computed energy data. Unlike global threshold methods, this compares energy to surrounding context, avoiding false positives when speaker volume varies.

## Use Cases

- Detecting natural pauses in lectures
- Finding board-writing silences
- Identifying breaks between sections

## Usage

```bash
python3 /skills/pause-detector/scripts/detect_pauses.py \
    --energies /path/to/energies.json \
    --output /path/to/pauses.json
```

### Parameters

- `--energies`: Path to energy JSON file (from energy-calculator)
- `--output`: Path to output JSON file
- `--start-time`: Start analyzing from this second (default: 0)
- `--threshold-ratio`: Ratio of local average for low energy (default: 0.5)
- `--min-duration`: Minimum pause duration in seconds (default: 2)
- `--window-size`: Local average window size (default: 30)

### Output Format

```json
{
  "method": "local_dynamic_threshold",
  "segments": [
    {"start": 610, "end": 613, "duration": 3},
    {"start": 720, "end": 724, "duration": 4}
  ],
  "total_segments": 11,
  "total_duration_seconds": 28,
  "parameters": {
    "threshold_ratio": 0.5,
    "window_size": 30,
    "min_duration": 2
  }
}
```

## How It Works

1. Load pre-computed energy data
2. Calculate local average using sliding window
3. Mark windows where energy < local_avg × threshold_ratio
4. Group consecutive low-energy windows and convert their indices to seconds using window_seconds
5. Filter segments by minimum duration

## Dependencies

- Python 3.11+
- numpy
- scipy

## Example

```bash
# Detect pauses after opening (start at 221s)
python3 /skills/pause-detector/scripts/detect_pauses.py \
    --energies energies.json \
    --start-time 221 \
    --output pauses.json

# Result: Found 11 pauses totaling 28 seconds
```

## Parameters Tuning

| Parameter | Lower Value | Higher Value |
|-----------|-------------|--------------|
| `threshold_ratio` | Fewer windows marked low | More windows marked low |
| `min_duration` | Shorter pauses | Longer pauses only |
| `window_size` | Local context | Broader context |

## Notes

- Requires energy data from energy-calculator skill
- Use --start-time to skip detected opening
- Local threshold adapts to varying speaker volume
