---
name: audio-extractor
description: Extract mono 16 kHz PCM WAV audio from a video so it can be analyzed
  for energy/silence patterns.
---

## Steps
1. In the project root, locate the input video, note the exact duration, then extract full-track audio to `audio.wav` (mono, 16 kHz PCM):
   - Confirm the input exists: `ls -1 data/` (should include `input_video.mp4`)
   - Probe duration (save this number for later cut boundaries):  
     `ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 data/input_video.mp4`
   - Extract audio (preferred helper script):  
     `python3 audio-extractor/scripts/extract_audio.py --video data/input_video.mp4 --output audio.wav`
   - Equivalent direct ffmpeg fallback:  
     `ffmpeg -y -i data/input_video.mp4 -vn -c:a pcm_s16le -ar 16000 -ac 1 audio.wav`
2. If you only need a short region for debugging a suspected cut, limit duration:
   - `python3 audio-extractor/scripts/extract_audio.py --video data/input_video.mp4 --duration 120 --output audio_2min.wav`
3. Verify the extracted audio is readable and in the expected format (mono, 16 kHz):
   - `ffprobe -v error -show_entries stream=codec_name,sample_rate,channels -of default=nw=1 audio.wav`

## Expected Result
A WAV file (`audio.wav`, PCM s16le, 16 kHz, mono) ready for downstream energy/silence analysis, plus you have the true input duration from ffprobe for later timestamped edits.
