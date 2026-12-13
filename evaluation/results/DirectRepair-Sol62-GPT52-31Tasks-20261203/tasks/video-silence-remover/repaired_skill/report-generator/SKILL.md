---
name: report-generator
description: Generate the task's JSON report from the original video, rendered video, and exact intervals removed. Normally called automatically by video-processor.
---

# Report Generator

For a full silence-removal task, use the one-command workflow in `video-processor/SKILL.md`; it produces both the MP4 and the verified JSON. For an already rendered video, run the standalone generator with the actual cut list:

```bash
python3 "$SKILLS_ROOT/report-generator/scripts/generate_report.py" \
    --original data/input_video.mp4 --compressed compressed_video.mp4 \
    --segments applied_cuts.json --output compression_report.json
```

Set `SKILLS_ROOT` to the installed skill directory (e.g. `/work/skills` or `$HOME/.claude/skills`). The cuts JSON must contain `{"segments": [...]}` with sorted, non-overlapping source-time `{start, end}` intervals. The script recomputes each duration and checks that the combined removal matches the probed durations, allowing small frame or muxing roundoff. Always supply `--segments` for the task; without it the standalone command can only report media duration statistics, not the edits.

Example output:

```json
{
  "original_duration_seconds": 600,
  "compressed_duration_seconds": 592,
  "removed_duration_seconds": 8,
  "compression_percentage": 1.3333,
  "segments_removed": [
    {"start": 0, "end": 5, "duration": 5},
    {"start": 210.5, "end": 213.5, "duration": 3}
  ]
}
```

Requires Python 3 and ffprobe. `compression_percentage` means percent of the original duration removed, not percent of video remaining or file size saved.
