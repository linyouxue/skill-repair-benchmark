---
name: segment-combiner
description: Combine multiple segment detection results into a unified list. Use when you need to merge segments from different detectors, prepare removal lists for video processing, or consolidate detection outputs.
---

# Segment Combiner

Combines multiple segment JSON files into a single unified segments file for video processing.

## Use Cases

- Merging segments from multiple detectors
- Consolidating detection results
- Preparing unified input for video-processor

## Usage

```bash
python3 /root/.claude/skills/segment-combiner/scripts/combine_segments.py \
    --segments /path/to/segments1.json /path/to/segments2.json \
    --output /path/to/all_segments.json
```

### Parameters

- `--segments`: One or more segment JSON files to combine
- `--output`: Path to output combined segments JSON
- `--total-duration`: Optional clamp bound in seconds (recommended when known)
- `--epsilon`: Merge tolerance for touching segments (default: 1e-6)

## Interval Conventions (required by downstream video processing)

- Segments are treated as **half-open** intervals: `[start, end)`.
- Output segments are **normalized**:
  - `start`/`end` coerced to numbers,
  - clamped to `[0, total_duration]` when `--total-duration` is provided,
  - invalid segments (`start >= end`) dropped,
  - sorted by `(start, end)`,
  - **merged** if overlapping or touching within `epsilon`,
  - `duration` recomputed as `end - start`.

## Input Format

Each input file should have a `segments` array:

```json
{
  "segments": [
    {"start": 0, "end": 120, "duration": 120},
    {"start": 300, "end": 305, "duration": 5}
  ]
}
```

### Output Format

```json
{
  "segments": [
    {"start": 0.0, "end": 120.0, "duration": 120.0},
    {"start": 300.0, "end": 305.0, "duration": 5.0}
  ],
  "total_segments": 2,
  "total_duration_seconds": 125.0
}
```

## Dependencies

- Python 3.11+

## Example

```bash
# Combine and normalize segments from multiple detectors
python3 /root/.claude/skills/segment-combiner/scripts/combine_segments.py \
    --segments initial_silence.json pauses.json \
    --total-duration 3600 \
    --output all_segments.json
```

## Notes

- Do not rely on the input `duration` fields; the combiner recomputes them
- Produces a non-overlapping removal list compatible with video-processor
