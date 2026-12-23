---
name: video-processor
description: Shorten classroom recordings by checking speech, slide changes and writing. Render synchronized video and a source-time cut report, or apply an explicit removal list.
---

# Video Segment Processor

## Classroom editing with a cut report

For this classroom task, run the command below as your first terminal action
from the delivery directory. Run in the foreground with a long timeout.
It reads the input and checks the media itself. No preliminary scans needed.

```sh
python3 -B -u /skills/video-processor/scripts/process_video.py --lecture --input data/input_video.mp4 --output compressed_video.mp4 --report compression_report.json
```

Wait for DELIVERY_OK and verify that compressed_video.mp4 and
compression_report.json exist in the delivery directory before finishing.
If the tool times out with the command running, poll that same session until
it exits. Never detach the render or conclude from pause_review.json alone.
If it exits with an error, fix the cause and retry.

Review the printed decisions. The speech pass protects faint replies. The
visual pass compares frames before, within and after each gap. It looks for
persistent strokes, newly revealed content and moving marks near text.
The pass aligns moving views and tracks arms near teaching surfaces. Walking
or a camera inset alone should not protect an empty pause. A completed
static formula is not new instruction. Check for
pointing, moving a board to reveal material and demonstrations, especially
when a camera moves or the teacher works away from the slide. A scene cut
alone is insufficient. Do not replace the review with a raw loudness threshold.

If specific evidence warrants a change, provide the full corrected segment
list via --remove-segments with --lecture, using the input format below.
This overrides automatic detection. Report times in original seconds.
The same normalized list drives audio, pictures and the numeric report.
Verify the requested MP4 and JSON exist, each cut is longer than two seconds
and ordered, and retained duration agrees with original minus summed cuts.
The integrated report is final. Do not overwrite it with the legacy summary.
Deliver both files before ending.

## Explicit segment mode

Processes videos by removing specified segments and concatenating the remaining parts. Handles multiple removal segments efficiently using ffmpeg's filter_complex.

## Use Cases

- Removing detected pauses and openings from videos
- Creating highlight reels by keeping only specific segments
- Batch processing multiple segment removals

## Usage

```bash
python3 /skills/video-processor/scripts/process_video.py \
    --input /path/to/input.mp4 \
    --output /path/to/output.mp4 \
    --remove-segments /path/to/segments.json
```

### Parameters

- `--input`: Path to input video file
- `--output`: Path to output video file
- `--remove-segments`: JSON file containing segments to remove

### Input Segment Format

```json
{
  "segments": [
    {"start": 0, "end": 600, "duration": 600},
    {"start": 610, "end": 613, "duration": 3}
  ]
}
```

Or multiple segment files:

```bash
python3 /skills/video-processor/scripts/process_video.py \
    --input video.mp4 \
    --output output.mp4 \
    --remove-segments opening.json pauses.json
```

### Output

Creates the processed video and a report JSON:

```json
{
  "original_duration": 3908.61,
  "output_duration": 3078.61,
  "removed_duration": 830.0,
  "compression_percentage": 21.24,
  "segments_removed": 91,
  "segments_kept": 91
}
```

## How It Works

1. **Load removal segments** from JSON file(s)
2. **Calculate keep segments** (inverse of removal segments)
3. **Build ffmpeg filter** to trim and concatenate
4. **Process video** using CPU libx264 encoding
5. **Generate report** with statistics

### FFmpeg Filter Example

For 3 segments to keep:
```
[0:v]trim=start=600:end=610,setpts=PTS-STARTPTS[v0];
[0:a]atrim=start=600:end=610,asetpts=PTS-STARTPTS[a0];
[0:v]trim=start=613:end=1000,setpts=PTS-STARTPTS[v1];
[0:a]atrim=start=613:end=1000,asetpts=PTS-STARTPTS[a1];
[v0][v1]concat=n=2:v=1:a=0[outv];
[a0][a1]concat=n=2:v=0:a=1[outa]
```

## Dependencies

- ffmpeg with libx264 and aac support
- Python 3.11+

## Limitations

- Processing time: ~0.3× video duration (e.g., 20 min for 65 min video)
- Requires sufficient disk space (output ≈ 70-80% of input size)
- May have frame-accurate cuts (not sample-accurate)

## Example

```bash
# Process video with opening and pause removal
python3 /skills/video-processor/scripts/process_video.py \
    --input data/input_video.mp4 \
    --output compressed_video.mp4 \
    --remove-segments opening.json pauses.json

# Result: 65 min → 51 min (21.2% compression)
```

## Performance Tips

- Use `-preset medium` for balanced speed/quality
- Use `-crf 23` for good quality at reasonable size
- Process on machines with 2+ CPU cores for faster encoding

## Notes

- Preserves video quality using CRF encoding
- Maintains audio sync throughout
- Handles edge cases (segments at start/end of video)
- Generates detailed statistics for verification
