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
   - **Do not run** STA/LTA on near-constant traces; if you do compute a characteristic function, replace non-finite values and treat NaN-heavy/flat CFs as a failure that triggers a component swap or “no pick” (classic STA/LTA can produce NaNs on constant inputs).
   - Use `trigger_onset`-style detection and pick an onset within a **broad** search window (if you have distance/travel-time priors, center a window generously; for S ensure the window starts sufficiently after P to avoid locking onto P coda). If no valid trigger is found in-window, broaden once; if still none, emit **no pick** rather than falling back to `argmax` over the whole record.
   - Treat STA/LTA trigger times as coarse; refine with a local onset refiner (e.g., **AIC** in a short window around the trigger) and reject refinements that land on the refinement-window boundary.
   - If metadata supports it, use a quick dataset-wide diagnostic pass (pick distributions, predicted-vs-picked offsets, robust implied-velocity estimates from confident picks) to re-center search windows—then do a final pass that actually writes results.
3. Use template matching when you have high-quality templates/picks from a prior catalog and want maximal sensitivity to very small, repeating events.
4. For deep-learning pickers, manage the sensitivity–false-positive tradeoff with phase-specific thresholds, peak-picking, and small top‑k limits; keep S selection robust by anchoring it after P with loose physics/metadata priors (not a brittle fixed VS) and by allowing limited multiple-hypothesis S output only when truly ambiguous.

## Expected Result
A picking strategy that matches the dataset constraints, stays robust to dead/constant channels and NaN trigger functions, avoids arbitrary fallback picks that create extreme outliers, and achieves usable P/S timing under strict tolerance—while still producing the required final `/root/results.csv` artifact.
