---
name: seismic-picker-selection
description: Choose a phase picking approach (STA/LTA, template matching, deep learning)
  based on expected signal quality, available prior information, and desired precision/recall
  tradeoffs.
---

## Steps
1. Decide whether you need broad generalization without prior templates (common case): prefer deep-learning pickers (e.g., PhaseNet/EQTransformer) for high sensitivity and fast batch processing.
2. Use STA/LTA when you need a very fast, simple amplitude-based detector and can tolerate more false positives and less precise pick timing.
3. Use template matching when you have high-quality templates/picks from a prior catalog and want maximal sensitivity to very small, repeating events.
4. For deep-learning pickers in particular, expect out-of-distribution timing errors and control false positives by thresholding/peak-picking rather than forcing one pick per phase per window.

## Expected Result
A picking strategy that matches the dataset constraints and explicitly manages the sensitivity–false-positive tradeoff (e.g., deep-learning picks with confidence thresholds, optionally complemented by simpler detectors).
