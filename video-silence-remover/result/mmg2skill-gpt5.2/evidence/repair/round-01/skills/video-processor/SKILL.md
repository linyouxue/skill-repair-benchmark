---
name: video-processor
description: Remove specified segments from a video and concatenate the remaining
  parts with synced audio/video using ffmpeg filter_complex.
---

## Steps
1. Ensure removal segments are finalized: sorted, non-overlapping, correct `duration=end-start`, and timestamps are in original-video seconds.
2. Render the edited video by trimming/concatenating keep intervals (audio + video):
   - `python3 /root/.claude/skills/video-processor/scripts/process_video.py --input data/input_video.mp4 --output compressed_video.mp4 --remove-segments silence.json pauses_final.json`
3. Verify the output duration and spot-check several join points (especially any borderline “silent” intervals) to confirm no instructional visuals or quiet replies were removed and A/V stays in sync.

## Expected Result
A `compressed_video.mp4` with only the intended non-instructional segments removed (original order/speed preserved), ready for `report-generator` to produce the final `compression_report.json`.
