---
name: audio-extractor
description: Extract mono 16 kHz PCM WAV audio from a video so it can be analyzed
  for energy/silence patterns.
---

## Steps
1. From the project root (where `data/` and `audio-extractor/` exist), extract the full-track audio to WAV (mono, 16 kHz PCM):
   - Using the bundled helper script (preferred):  
     `python3 audio-extractor/scripts/extract_audio.py --video data/input_video.mp4 --output audio.wav`
   - Equivalent direct ffmpeg fallback:  
     `ffmpeg -y -i data/input_video.mp4 -vn -c:a pcm_s16le -ar 16000 -ac 1 audio.wav`
2. If you only need a short region for debugging a suspected cut, limit duration:
   - `python3 audio-extractor/scripts/extract_audio.py --video data/input_video.mp4 --duration 120 --output audio_2min.wav`
3. Verify the extracted audio is readable and in the expected format (mono, 16 kHz):
   - `ffprobe -v error -show_entries stream=codec_name,sample_rate,channels -of default=nw=1 audio.wav`

## Expected Result
A WAV file (PCM s16le, 16 kHz, mono) that downstream scripts (`energy-calculator`, pause/opening detection) can load without errors.
