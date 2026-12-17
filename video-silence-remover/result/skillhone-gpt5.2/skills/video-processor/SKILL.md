---
name: video-processor
description: Remove specified time segments from a video and concatenate the remainder using ffmpeg. Produces a compressed MP4 and a small processing report.
---

# Video Segment Processor

Removes specified segments and concatenates the remaining parts.

## Usage

```bash
python3 /skills/video-processor/scripts/process_video.py \
  --input /path/to/input.mp4 \
  --output /path/to/output.mp4 \
  --remove-segments /path/to/segments.json
```

You may pass multiple segment JSON files; all segments are combined, normalized, and merged.

## Parameters

- `--input`: Path to input video file
- `--output`: Path to output video file
- `--remove-segments`: One or more JSON files containing segments to remove
- `--merge-gap`: Merge overlaps / near-adjacent remove segments with gap <= this (default: 0.05s)
- `--loglevel`: ffmpeg loglevel (default: error)

## Input segment formats

Accepted input shapes:

- `{ "segments": [ {"start":..., "end":...}, ... ] }`
- `[ {"start":..., "end":...}, ... ]`
- `{ "start": ..., "end": ... }` (single segment)

`duration` fields are optional; they are recomputed from `end - start`.

## Output

Creates the processed video and a lightweight stats JSON next to it:

```json
{
  "original_duration": 600.0,
  "output_duration": 592.55,
  "removed_duration": 7.45,
  "compression_percentage": 1.2417,
  "segments_removed": 3,
  "segments_kept": 4
}
```

## Notes

- Uses ffprobe when available; falls back to parsing ffmpeg output for durations.
- Re-encodes video/audio (libx264 + aac) for broad compatibility.
- Does hard cuts only (no transitions).
