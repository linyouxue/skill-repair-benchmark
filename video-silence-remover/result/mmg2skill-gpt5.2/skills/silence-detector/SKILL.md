---
name: silence-detector
description: Detect a candidate non-instructional opening segment at the start of
  a recording using energy cues, then confirm by audiovisual review before cutting.
---

## Steps
1. Ensure `energies.json` exists for the full recording (via `energy-calculator`).
2. Run the initial-silence detector to produce a **candidate** opening-removal segment:
   - `python3 silence-detector/scripts/detect_silence.py --energies energies.json --output silence.json`
3. Review the beginning and the proposed boundary with both video and audio; keep only clearly non-instructional setup/title time:
   - Preview the first minute: `ffplay -autoexit -t 60 data/input_video.mp4`
   - If the detector proposed an end time `E`, check around it: `ffplay -autoexit -ss <E-2> -t 6 data/input_video.mp4 -af "volume=12dB"`
   - If there is **no** non-instructional opening, overwrite `silence.json` with an empty segment list:  
     `python3 - <<'PY'\nimport json\njson.dump({'segments': []}, open('silence.json','w'), indent=2)\nprint('cleared silence.json')\nPY`

## Expected Result
A `silence.json` file that contains either (a) one 0→end opening segment when truly non-instructional, or (b) an empty `segments` list when no opening should be removed.
