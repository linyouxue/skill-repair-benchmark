---
name: silence-detector
description: Detect a candidate non-instructional opening segment at the start of
  a recording using energy cues, then confirm by audiovisual review before cutting.
---

## Steps
1. Ensure `energies.json` exists for the full recording (via `energy-calculator`).
2. Run the initial-silence detector to produce a **candidate** opening-removal segment:
   - `python3 /root/.claude/skills/silence-detector/scripts/detect_silence.py --energies energies.json --output silence.json`
3. Review the beginning of the video and the proposed boundary with both video and audio (ffplay and/or frame sampling), then edit `silence.json` to remove only clearly non-instructional setup/title time.

## Expected Result
A `silence.json` file containing a 0→end opening segment only when that interval is truly non-instructional (timestamps are seconds from the original start).
