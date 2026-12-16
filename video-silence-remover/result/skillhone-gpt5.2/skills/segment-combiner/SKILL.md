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
python3 /skills/segment-combiner/scripts/combine_segments.py \
    --segments /path/to/segments1.json /path/to/segments2.json \
    --output /path/to/all_segments.json
```

### Parameters

- `--segments`: One or more segment JSON files to combine
- `--output`: Path to output combined segments JSON
- `--merge-gap`: Merge segments whose gap is <= this many seconds (default: 0.05). Useful when detectors produce near-adjacent cuts.
- `--min-duration`: Drop segments with duration <= this many seconds (default: 0). For tasks that say "longer than 2 seconds", set `--min-duration 2`.
- `--clamp-start` / `--clamp-end`: Clamp all cuts to a time range.
- `--round` / `--no-round`: Control rounding of boundaries in the output (default: 3 decimals).

### Input Format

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
    {"start": 0, "end": 120, "duration": 120},
    {"start": 300, "end": 305, "duration": 5}
  ],
  "total_segments": 2,
  "total_duration_seconds": 125
}
```

## Dependencies

- Python 3.11+

## Example

```bash
# Combine segments from multiple detectors
python3 /skills/segment-combiner/scripts/combine_segments.py \
    --segments initial_silence.json pauses.json \
    --output all_segments.json
```

## Notes

- Segments are normalized: sorted, overlaps merged, and `duration` recomputed from `start`/`end`.
- Compatible with `video-processor --remove-segments` input.
- Input formats accepted:
  - `{ "segments": [...] }`
  - `[...]` (a list of segments)
  - `{ "start": ..., "end": ... }` (single segment)
- For tasks with boundary tolerance scoring, prefer modest rounding (e.g., 3 decimals) and avoid splitting a single pause into multiple adjacent cuts.
