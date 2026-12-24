---
name: video-processor
description: Remove specified segments from a video and concatenate the remaining
  parts with synced audio/video using ffmpeg filter_complex.
---

## Steps
1. From the project root, confirm inputs exist and validate `segments_merged.json` against the **actual** input duration:
   - Confirm tools/data are visible: `ls -1`
   - Confirm required files exist: `ls -l data/input_video.mp4 segments_merged.json`
   - Get the real duration (do not assume “~10 minutes”):  
     `ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 data/input_video.mp4`
   - Sanity-check segments are in-bounds and non-overlapping:  
     `python3 - <<'PY'\nimport json, subprocess\nvid='data/input_video.mp4'\ndur=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','default=nw=1:nk=1',vid]).decode().strip())\nsegs=json.load(open('segments_merged.json'))['segments']\nassert all(0<=s['start']<s['end']<=dur for s in segs)\nassert all(segs[i]['end']<=segs[i+1]['start'] for i in range(len(segs)-1))\nprint('ok duration',round(dur,3),'segments',len(segs))\nPY`
2. Render the edited video (preferred: bundled processor, which reads duration via ffprobe and builds a valid concat graph):
   - `python3 video-processor/scripts/process_video.py --input data/input_video.mp4 --output compressed_video.mp4 --remove-segments segments_merged.json`  
   If you hand-write a filtergraph instead, ensure concat inputs are valid (for `concat=v=1:a=1`, inputs must be interleaved `[v0][a0][v1][a1]...`, not “all video then all audio”).
3. Spot-check the result and produce the required deliverables (do not stop after making only segment JSONs):
   - `ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 compressed_video.mp4`
   - `ffplay -autoexit -ss <join_time-1> -t 3 compressed_video.mp4`
   - `python3 report-generator/scripts/generate_report.py --original data/input_video.mp4 --compressed compressed_video.mp4 --segments segments_merged.json --output compression_report.json`
   - `ls -l compressed_video.mp4 compression_report.json`

## Expected Result
A `compressed_video.mp4` with only the intended non-instructional segments removed (original order/speed preserved), plus a matching `compression_report.json` in the working directory ready for submission.
