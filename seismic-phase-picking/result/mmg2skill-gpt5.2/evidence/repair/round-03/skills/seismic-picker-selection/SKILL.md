---
name: seismic-picker-selection
description: Choose a phase picking approach (STA/LTA, template matching, deep learning)
  based on expected signal quality, available prior information, and desired precision/recall
  tradeoffs.
---

## Steps
1. For broad generalization **and** tight timing tolerance (e.g., 0.1s scoring), prefer deep-learning pickers (e.g., PhaseNet/EQTransformer) for both P and S; classical methods often struggle more on S timing.
2. Use STA/LTA when you need a very fast amplitude-based detector or as a fallback, but make it numerically and data-format robust:
   - Select the component you run it on by **actual signal content** (e.g., non-zero variance), not only by channel metadata; switch components if the chosen trace is constant/near-constant.
   - Stabilize the STA/LTA computation (epsilon in denominators) and treat NaN-heavy characteristic functions as a failure that triggers a component swap or a different picker.
   - Treat STA/LTA trigger times as coarse; refine with a local onset refiner (e.g., **AIC** in a short window around the trigger) and reject refinements that land on the window boundary.
   - Use travel-time estimates only as soft priors; if diagnostics show systematic offset between predicted and observed onsets, re-center any search heuristics based on the data rather than the model.
3. Use template matching when you have high-quality templates/picks from a prior catalog and want maximal sensitivity to very small, repeating events.
4. For deep-learning pickers, manage the sensitivity–false-positive tradeoff with phase-specific thresholds, peak-picking, and small top‑k limits; keep S selection robust by avoiding hard gating to approximate travel-time predictions and by allowing limited multiple-hypothesis S output when the S probability curve is ambiguous.

## Expected Result
A picking strategy that matches the dataset constraints and explicitly manages sensitivity vs false positives, stays robust to travel-time prior error and channel/format issues (including constant traces), and achieves usable P/S timing under strict tolerance.
