---
name: energy-calculator
description: Compute an RMS-energy timeline from a WAV file to support pause/opening
  detection and to sanity-check “silence” candidates for hidden speech.
---

## Steps
1. Compute per-window RMS energy (keep `--window-seconds 1` for compatibility with the provided pause/silence detectors):
   - `python3 energy-calculator/scripts/calc_energy.py --audio audio.wav --output energies.json --window-seconds 1`
2. Inspect the summary stats (and confirm the energy timeline spans the full recording):
   - `python3 -c "import json; d=json.load(open('energies.json')); print('total_seconds', d['total_seconds']); print(d['stats'])"`

## Expected Result
An `energies.json` file containing `energies` and basic stats (`min/max/mean/std`) for the full recording.
