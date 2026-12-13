---
name: video-processor
description: Complete a teaching-video silence-removal task in one command. Detect a noisy opening and long pauses, render the remaining audio and video, and write the matching compression_report.json. Also supports editing from explicit cut intervals.
---

# Video Silence Remover

## Full task: run this first

From the workspace that contains `data/input_video.mp4`, execute this with the shell tool:

```bash
runner=/work/skills/video-processor/scripts/process_video.py
[ -f "$runner" ] || runner="$HOME/.claude/skills/video-processor/scripts/process_video.py"
[ -f "$runner" ] || runner="$HOME/.agents/skills/video-processor/scripts/process_video.py"
python3 "$runner" --input data/input_video.mp4 \
  --output compressed_video.mp4 --report compression_report.json
```

If the skills are installed elsewhere, use the actual path to `video-processor/scripts/process_video.py`. Keep the task skill directories together; the runner finds its sibling scripts relative to itself. To process another file or workspace, pass the appropriate paths. `--report` defaults to `compression_report.json` alongside the rendered video.

Allow the command to finish (or poll it if the shell returns before the render finishes). This is the complete workflow; do not stop after extracting audio, detecting cuts, or printing a proposed command. Before returning to the user, check that both files exist at the requested paths, the command succeeded, and the video has both streams:

```bash
test -s compressed_video.mp4 && test -s compression_report.json &&
  ffprobe -v error -show_entries stream=codec_type:format=duration -of json compressed_video.mp4 &&
  cat compression_report.json
```

## How the default edit is chosen

1. Analyze the first audio track in mono at 16 kHz and compute one-second RMS bins.
2. Estimate the end of the noisy opening with `silence-detector`. Noise in the opening need not be literal digital silence.
3. Run `pause-detector` **after** the opening, using a 30-second local mean, an RMS threshold of 0.5 times that mean, and at least 2 consecutive low-energy seconds. Keep shorter gaps and higher-energy material.
4. Bound the cuts to the input duration, sort them, and merge overlaps or touching intervals. Use the same interval list to remove frames, trim the original audio, and write the report. The renderer encodes a new H.264/AAC MP4; it does not round cuts to source keyframes.
5. Probe the rendered duration and check it against the sum of the applied cuts before publishing the outputs. Intermediate files are cleaned up automatically.

These are signal-based estimates, not a transcript. If the opening boundary looks ambiguous, inspect or listen around it for the start of teaching; a static slide alone does not imply a pause. Avoid cutting words or meaningful visual instruction. Use `--opening-end SECONDS` to override only the opening boundary while still detecting pauses (`0` skips the dedicated opening detector). For finer review or tuning, the sibling detection skills can also run separately and output editable JSON.

## Explicit cuts instead of automatic detection

```bash
python3 "$runner" --input data/input_video.mp4 --output compressed_video.mp4 \
  --report compression_report.json --remove-segments opening.json pauses.json
```

Each file may contain `{"segments": [{"start": 0, "end": 5.2}, {"start": 30.4, "end": 33}]}`. Times are in seconds on the **original** media timeline, as half-open `[start, end)` intervals. Durations in the input JSON are not needed. The runner applies these cuts instead of detecting new ones, and reports the normalized intervals it actually applied.

## Requirements

Python 3, NumPy and SciPy for automatic detection, and FFmpeg/ffprobe with libx264 and AAC support. Use the real source file with video and audio. Processing time depends on resolution, codec, and available CPU; a moderate-resolution 10-minute lecture should finish well within the task budget.
