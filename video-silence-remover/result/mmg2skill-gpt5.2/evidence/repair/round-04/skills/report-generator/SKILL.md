---
name: report-generator
description: 'Generate `compression_report.json` that matches the delivered edited
  video: correct durations from ffprobe plus the exact segments removed.'
---

## Steps
1. Create the report from the original, the rendered output, and the **same merged segments file actually used to render** (e.g., `segments_merged.json` from `segment-combiner`):
   - `python3 report-generator/scripts/generate_report.py --original data/input_video.mp4 --compressed compressed_video.mp4 --segments segments_merged.json --output compression_report.json`
2. Verify durations with **separate** ffprobe calls (one filename per command) and ensure the math is consistent:
   - `ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 data/input_video.mp4`
   - `ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 compressed_video.mp4`
   - `python3 -c "import json; r=json.load(open('compression_report.json')); print('segments',len(r['segments_removed'])); print('sum_segments',round(sum(s['duration'] for s in r['segments_removed']),3)); print('removed',r['removed_duration_seconds'])"`
3. Confirm the deliverables exist in the working directory:
   - `ls -l compressed_video.mp4 compression_report.json`

## Expected Result
A valid `compression_report.json` whose durations match ffprobe and whose `segments_removed` exactly matches what was removed from `compressed_video.mp4`.
