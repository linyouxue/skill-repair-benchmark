---
name: lecture-trimmer
description: End-to-end lecture trimming pipeline: detect openings + pauses, optionally filter visually, remove segments, render compressed_video.mp4, and generate compression_report.json.
---

# Lecture Trimmer (end-to-end pipeline)

Run this single script to produce the two required deliverables:

- `compressed_video.mp4`
- `compression_report.json`

It wires together the other skills (`silence-detector`, `pause-detector`, `segment-combiner`, `video-processor`, `report-generator`) and writes intermediates to a work directory.

## Usage

```bash
python3 /skills/lecture-trimmer/scripts/trim_lecture.py \
  --input data/input_video.mp4 \
  --output-video compressed_video.mp4 \
  --output-report compression_report.json
```

## Options

- `--min-duration`: remove pauses strictly longer than this many seconds (default: 2.0)
- `--noise-db`: `silencedetect` threshold in dB (default: -45)
- `--pause-backend`: pause detection backend (default: `smart`)
- `--keep-opening`: never remove an opening even if detected
- `--scene-filter`: drop pause candidates that overlap slide/scene changes
- `--scene-threshold`, `--scene-pad`: tune the scene filter
- `--workdir`: where to store intermediate JSON files

## Notes / gotchas

- Audio-only detection can still coincide with visual instruction (writing, pointing, slide reveals). When in doubt, enable `--scene-filter` and/or spot-check candidates.
- Prefer running this script directly instead of manually chaining many shell snippets; it reduces command-formatting errors in agent environments.
