---
name: pause-detector
description: Propose candidate pauses using audio signals, then refine them into a
  safe removal list by cross-checking energy and reviewing both video and audio (never
  cut from audio-only detection).
---

## Steps
1. Generate **candidate** low-activity intervals (do not treat either output as the final cut list):
   - RMS-based candidates:  
     `python3 /root/.claude/skills/pause-detector/scripts/detect_pauses.py --energies energies.json --output pauses_rms.json --min-duration 2`
   - Precise silence-boundary candidates (often better timestamps):  
     `ffmpeg -i data/input_video.mp4 -af "silencedetect=noise=-35dB:d=2" -f null - 2>&1 | tee silencedetect.log`
2. If using `silencedetect.log`, parse it into a segments JSON on disk:
   - `python3 - <<'PY'\nimport re, json\nsegs=[]\nfor line in open('silencedetect.log'):\n    m=re.search(r'silence_end: ([0-9.]+) \\| silence_duration: ([0-9.]+)', line)\n    if m:\n        end=float(m.group(1)); dur=float(m.group(2))\n        segs.append({'start': round(end-dur,3), 'end': round(end,3), 'duration': round(dur,3)})\njson.dump({'segments':segs}, open('pauses_silence.json','w'), indent=2)\nprint('segments', len(segs))\nPY`
3. Use `energies.json` as a **speech guardrail**: flag any candidate interval that shows noticeable RMS spikes (often quiet student replies / low-level talk) and default those to “keep” unless audiovisual review confirms they are empty.
4. For every candidate you might remove, **review both picture and sound** with padding (≈1s on each side):
   - `ffplay -autoexit -ss <start-1> -t <duration+2> data/input_video.mp4 -af "volume=8dB"`
   - If playback isn’t practical, extract a few representative frames (start/mid/end) and check for writing/slide changes/pointing:  
     `ffmpeg -ss <t> -i data/input_video.mp4 -frames:v 1 frame_<t>.jpg -y`
   Keep the interval only if there is **no instructional activity** (writing/revealing/pointing/demonstration) and **no speech** (including quiet students).
5. Merge any overlapping/adjacent removals so each contiguous cut is reported once, and save the final removal list as `pauses_final.json` (with `start`, `end`, `duration=end-start`, original-video timestamps).

## Expected Result
A `pauses_final.json` file containing a conservative, instruction-safe list of pause segments to remove, validated by both audio and video review.
