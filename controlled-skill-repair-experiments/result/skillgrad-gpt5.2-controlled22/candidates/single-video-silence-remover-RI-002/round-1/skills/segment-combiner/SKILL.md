---
name: segment-combiner
description: Combine multiple segment detection results into a unified list by normalizing, sorting, clamping, and merging overlaps so downstream video processing can safely invert to keep ranges.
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

## Segment Normalization (required)

Downstream steps (especially inverting removal segments into keep segments) assume the combined removal list is **normalized**:

- Each segment has numeric `start < end`.
- Segments are sorted by `(start, end)`.
- Segments are **non-overlapping** after merge; overlaps and (optionally) touching segments are merged.
- `duration` is recomputed as `end - start` (do not trust upstream `duration`).
- If a timeline bound is known (e.g., total video duration), segments should be clamped to `[0, bound]` and empty segments dropped.

Decision rule: if you will later compute keep segments by walking removal segments in order, you must normalize first.

Read references/segment_normalization.md when combining detector outputs that may overlap/touch or extend past the valid timeline. Skip when the caller guarantees segments are already normalized and clamped.

## Dependencies

- Python 3.11+

## Example

```bash
# Combine segments from multiple detectors
python3 /root/.claude/skills/segment-combiner/scripts/combine_segments.py \
    --segments initial_silence.json pauses.json \
    --output all_segments.json
```

## Common Pitfalls

- Treating interval lists as “just sort by start”: without merge/clamp/recomputed duration, downstream inversion can create zero/negative keep windows or invalid trim ranges.
- Trusting upstream `duration`: always recompute from `start`/`end` after any adjustment.
- Mixing units (samples vs seconds): enforce one unit (seconds) at all boundaries.
