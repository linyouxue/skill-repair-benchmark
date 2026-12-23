---
name: seismic-picker-selection
description: Choose a phase picking approach (STA/LTA, template matching, deep learning)
  based on expected signal quality, available prior information, and desired precision/recall
  tradeoffs.
---

## Steps
1. For broad generalization **and** tight timing tolerance (e.g., 0.1s scoring), prefer deep-learning pickers (e.g., PhaseNet/EQTransformer) for both P and S; classical methods often struggle more on S timing.
2. Use STA/LTA when you need a very fast amplitude-based detector or as a fallback, but make it numerically and data-quality robust and avoid “forced” picks:
   - Select the component you run it on by **actual signal content** (non-zero variance), not only channel metadata; for P prefer a vertical-like component, for S prefer horizontal magnitude/energy.
   - Preprocess for picking (demean/detrend; optional bandpass) without shifting timing; if you filter, use **zero-phase** filtering to avoid systematic pick delays.
   - Use `trigger_onset`-style detection to produce a **set** of candidate onsets (not just one). For strict timing, use **short STA windows** (P: ~0.05–0.1 s; S: ~0.1–0.2 s) with longer LTAs, and keep thresholds conservative enough to avoid triggering on pure noise.
   - If travel-time priors exist, use them only to define a **broad** search region and to break ties; do not hard-gate S to a narrow window or choose solely by “nearest to predicted time”. If small prior changes cause large candidate swaps, widen the window and/or allow limited multiple-hypothesis output for S rather than locking onto one brittle choice.
   - Treat STA/LTA trigger onsets as coarse; **refine** each chosen candidate with a local onset refiner (e.g., **AIC/variance change point**) in a short window around the candidate and reject refinements that land on the refinement-window boundary.
   - If no valid trigger is found, don’t fall back to a raw CF `argmax`; instead broaden the window once and either (a) run the same AIC/change-point refiner over that window with a minimum-SNR check, or (b) emit **no pick**.
   - If metadata supports it, use a quick dataset-wide diagnostic pass (S-after-P checks, S–P time distribution, implied-velocity/outlier stats, and distance–time correlations when available) to re-center windows/thresholds—then do a final pass that actually writes results.
3. Use template matching when you have high-quality templates/picks from a prior catalog and want maximal sensitivity to very small, repeating events.
4. For deep-learning pickers, manage the sensitivity–false-positive tradeoff with phase-specific thresholds, peak-picking, and small top‑k limits; keep S selection robust by anchoring it after P with loose physics/metadata priors (not a brittle fixed VS) and by allowing limited multiple-hypothesis S output only when truly ambiguous.

## Expected Result
A picking strategy that matches the dataset constraints, stays robust to dead/constant channels and NaN trigger functions, avoids arbitrary fallback picks that create extreme outliers, and achieves usable P/S timing under strict tolerance—while still producing the required final `/root/results.csv` artifact.
