---
name: audio-extractor
description: Extract mono 16 kHz PCM WAV audio from a video so it can be analyzed
  for energy/silence patterns.
---

## Steps
1. Extract the full-track audio to WAV:
   - `python3 /root/.claude/skills/audio-extractor/scripts/extract_audio.py --video data/input_video.mp4 --output audio.wav`
2. If you only need a short region for debugging a suspected cut, limit duration:
   - `python3 .../extract_audio.py --video data/input_video.mp4 --duration 120 --output audio_2min.wav`
3. Verify the extracted audio is readable and in the expected format (mono, 16 kHz):
   - `ffprobe -v error -show_entries stream=codec_name,sample_rate,channels -of default=nw=1 audio.wav`

## Expected Result
A WAV file (PCM s16le, 16 kHz, mono) that downstream scripts (`energy-calculator`, pause/opening detection) can load without errors.
