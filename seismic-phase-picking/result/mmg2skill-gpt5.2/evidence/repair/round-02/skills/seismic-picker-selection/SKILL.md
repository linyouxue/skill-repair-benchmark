---
name: seismic-picker-selection
description: Choose a phase picking approach (STA/LTA, template matching, deep learning)
  based on expected signal quality, available prior information, and desired precision/recall
  tradeoffs.
---

## Steps
1. For broad generalization **and** tight timing tolerance (e.g., 0.1s scoring), prefer deep-learning pickers (e.g., PhaseNet/EQTransformer) for both P and S; classical methods often struggle more on S timing.
2. Use STA/LTA when you need a very fast amplitude-based detector or as a fallback:
   - Use component choice to target phases (often vertical-dominant for P, horizontal energy for S), and if you need tighter timing, refine coarse triggers with a local onset refiner rather than trusting STA/LTA onset alone.
   - If using travel-time estimates, treat them as **soft priors** (ranking/tie-breakers) rather than narrow windows/hard cutoffs, and consider emitting 1–2 S hypotheses when multiple triggers are plausible.
3. Use template matching when you have high-quality templates/picks from a prior catalog and want maximal sensitivity to very small, repeating events.
4. For deep-learning pickers, manage the sensitivity–false-positive tradeoff with phase-specific thresholds, peak-picking, and small top‑k limits; keep S selection robust by avoiding hard gating to approximate travel-time predictions and by allowing limited multiple-hypothesis S output when the S probability curve is ambiguous.

## Expected Result
A picking strategy that matches the dataset constraints and explicitly manages sensitivity vs false positives, while staying robust to travel-time prior error—particularly for S picks under strict timing tolerance.
