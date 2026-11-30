---
name: video-processor
description: Process videos by removing specified segments and concatenating the remaining parts. Use when you need to remove pauses/openings from videos, create highlight reels, or batch process segment removals using ffmpeg filter_complex.
---

# Video Segment Processor

Processes videos by removing specified segments and concatenating the remaining parts. Handles multiple removal segments efficiently using ffmpeg's filter_complex.

## Mandatory completion checklist (verifier-aligned)

For tasks that require specific output filenames in the current workspace, do not consider the job done until the exact required artifacts exist at the exact required workspace-relative paths (for example, `./compressed_video.mp4` and `./compression_report.json`) and pass the validation checks below. Do not substitute absolute paths unless the task explicitly requires them.

## Workflow (ordered)

1. **Discover the environment and constraints (no irreversible actions)**
   - Determine the current workspace directory (`pwd`) and confirm the input video exists and is readable.
   - Inspect the task or caller contract for required output filenames and formats (do not assume `/root/...`).
   - Verify tools are available:
     - Prefer `ffmpeg` and `ffprobe`.
     - If a helper script is referenced, confirm it exists before invoking it.

2. **Load and validate removal segments (before processing video)**
   - Accept one or more JSON files containing removal segments.
   - Parse and normalize into a single list of intervals with numeric seconds.
   - Validate and repair safely:
     - Drop or reject any segment with missing fields or non-numeric values.
     - Clamp `start` and `end` to `[0, original_duration]` after you measure duration with `ffprobe`.
     - Enforce `start < end`.
     - Sort by `start`.
     - Merge only intervals that overlap or touch (keep every positive gap).
   - Decision point: if the final removal list is empty, produce a direct copy/transcode only if required by the task; otherwise keep the original as output.

3. **Measure original duration (discovery, used for clamping and reporting)**
   - Use `ffprobe` to obtain the original duration in seconds.
   - If duration cannot be determined, stop and investigate input integrity or ffprobe availability rather than guessing.

4. **Compute keep segments and build a robust ffmpeg filter**
   - Convert removal segments into keep segments (the inverse) within `[0, original_duration]`.
   - Ensure keep segments are non-empty and ordered.
   - Build `filter_complex` using `trim/setpts` for video and `atrim/asetpts` for audio, then `concat`.
   - Constraint: do not use hard-coded encoder settings unless they are verified available; prefer conservative defaults (`libx264` + `aac`) and fall back to stream copy only when cuts are not required (stream copy is generally unsafe for accurate cutting).

5. **Process the video**
   - Run ffmpeg to generate the processed output video at the required workspace-relative filename.
   - If ffmpeg fails, do not write partial outputs as final; inspect stderr, then adjust only the minimal necessary parts (inputs, filter graph, codecs).

6. **Verify the processed video is readable (execution anchor)**
   - Run `ffprobe -v error -show_streams -show_format` on the output video.
   - Require exit code 0 and at least one video stream.
   - If probing fails, treat the output as invalid and re-run processing after fixing the cause.

7. **Generate the compression report JSON (task-format)**
   - Measure compressed duration with `ffprobe`.
   - Compute:
     - `removed_duration_seconds = original_duration_seconds - compressed_duration_seconds`
     - `compression_percentage = 100 * removed_duration_seconds / original_duration_seconds` (guard against divide-by-zero)
   - Populate `segments_removed` with the final, normalized removal list actually applied.

8. **Validate outputs at the exact required paths (execution anchor)**
   - Existence and size:
     - Confirm the final artifacts exist at the required workspace-relative paths and are non-empty.
   - JSON schema and consistency:
     - Reload the JSON from disk and assert required keys and types.
     - Assert each segment has `start < end` and `abs(duration - (end - start))` is small (floating tolerance).
     - Assert segments are sorted and non-overlapping.
     - Assert `original_duration_seconds` is approximately `compressed_duration_seconds + removed_duration_seconds` within a small tolerance.

## Usage

```bash
python3 /root/.claude/skills/video-processor/scripts/process_video.py \
    --input /path/to/input.mp4 \
    --output ./compressed_video.mp4 \
    --remove-segments /path/to/segments.json
```

### Parameters

- `--input`: Path to input video file
- `--output`: Output path. When a task requires workspace outputs, prefer `./<required_name>.mp4`.
- `--remove-segments`: One or more JSON files containing segments to remove.

### Input Segment Format

```json
{
  "segments": [
    {"start": 0, "end": 600, "duration": 600},
    {"start": 610, "end": 613, "duration": 3}
  ]
}
```

## Dependencies

- ffmpeg and ffprobe
- Python 3.x (only if using helper scripts)

## Strict constraints to avoid brittle behavior

- Do not hard-code absolute output locations (for example, `/root/...`) unless the task explicitly requires them.
- Do not declare completion based on intermediate artifacts; only the required final artifacts at the required workspace-relative paths count.
- Do not tune parameters to hit a target compression percentage; remove segments only when supported by detection evidence and validated segment logic.
- If required outputs cannot be written to the workspace (permissions, missing mount), stop and diagnose rather than silently writing elsewhere.