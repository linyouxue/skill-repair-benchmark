---
name: report-generator
description: Generate the required compression_report.json after producing compressed_video.mp4. Uses ffprobe when available; falls back to parsing ffmpeg output.
---

# Report Generator

Generates `compression_report.json` in the schema required by the task.

## Usage

```bash
python3 /skills/report-generator/scripts/generate_report.py \
  --original /path/to/original.mp4 \
  --compressed /path/to/compressed.mp4 \
  --segments /path/to/segments_removed.json \
  --output /path/to/compression_report.json
```

### Parameters

- `--original`: Path to original video file
- `--compressed`: Path to compressed video file
- `--segments`: Path to segments JSON (optional, for exact removed duration)
- `--output`: Path to output report JSON
- `--round`: Round decimals for numeric fields (default: 3)

### Output format

```json
{
  "original_duration_seconds": 600.0,
  "compressed_duration_seconds": 592.55,
  "removed_duration_seconds": 7.45,
  "compression_percentage": 1.24,
  "segments_removed": [
    {"start": 420.406, "end": 422.855, "duration": 2.449}
  ]
}
```

## Notes

- The report must match the delivered media timeline.
- If `--segments` is provided, removed duration is computed from the segment list.
- Uses ffprobe when available; otherwise parses ffmpeg output (requires ffmpeg on PATH).
