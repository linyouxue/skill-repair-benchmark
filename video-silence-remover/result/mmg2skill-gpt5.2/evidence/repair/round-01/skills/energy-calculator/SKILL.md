---
name: energy-calculator
description: Compute an RMS-energy timeline from a WAV file to support pause/opening
  detection and to sanity-check “silence” candidates for hidden speech.
---

## Steps
1. Compute per-window RMS energy (keep `--window-seconds 1` for compatibility with the provided pause/silence detectors):
   - `python3 /root/.claude/skills/energy-calculator/scripts/calc_energy.py --audio audio.wav --output energies.json --window-seconds 1`
2. Inspect the summary stats and spot-check energy values near suspected quiet areas to understand the noise floor vs typical speech:
   - `python3 -c "import json; d=json.load(open('energies.json')); print(d['stats'])"`

## Expected Result
An `energies.json` file containing `energies` and basic stats (`min/max/mean/std`) for the full recording.
