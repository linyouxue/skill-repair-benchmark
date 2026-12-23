---
name: seisbench-model-api
description: Apply pretrained SeisBench phase pickers (e.g., PhaseNet) to waveform
  `Stream`s and extract P/S pick indices with confidence filtering and **limited multiple-hypothesis**
  output (especially for ambiguous S).
---

## Steps
1. Load a pretrained picking model (start with PhaseNet):  
   `import seisbench.models as sbm; model = sbm.PhaseNet.from_pretrained("original")`.  
   If pretrained weights cannot be loaded in the runtime (e.g., no cached weights), switch to a classical fallback picker (see `seismic-picker-selection`) instead of blocking the pipeline.
2. Convert each NPZ into an ObsPy `Stream` with correct per-file `dt` and robust component assignment (see `obspy-data-api`), so the model doesn’t receive an all-zero “Z” trace due to inconsistent `channels` metadata.
3. Stabilize tiny-amplitude waveforms **before** any normalization/model call:
   - Compute per-channel `std`; treat channels with near-zero `std` as dead (don’t “normalize” them into huge/NaN values).
   - For live channels, demean and scale by `(std + eps)` (or equivalent) so extremely small numeric scales don’t collapse during later processing.
4. Prefer `model.classify(stream)` for discrete picks. If you use `model.annotate(stream)`, treat it as a characteristic function and perform **peak picking** on `PhaseNet_P`/`PhaseNet_S` traces.
5. Turn model outputs into candidates using phase-specific confidence thresholds and a small cap on hypotheses, with basic quality controls:
   - Calibrate thresholds from the dataset (e.g., per-trace max P/S probability distributions) and allow different thresholds for P vs S.
   - Reject candidates too close to the start/end of the record (edge-margin in seconds/samples) so you don’t emit boundary artifacts.
   - For **P**, keep the highest-confidence peak (optionally a second only if also strong and well-separated). For **S**, keep up to two hypotheses when there are multiple plausible peaks.
   - If you have rough travel-time estimates, use them only to rank/tie-break among already-strong candidates (don’t hard-gate on a narrow predicted window when timing may be systematically offset).
   - Optional timing tighten: refine a selected pick with a **local AIC onset** search in a small window around the candidate; keep the refined pick only if the AIC optimum is not at the refinement window edge.
6. Apply light physical plausibility constraints:
   - If a P pick exists, discard S candidates that occur before (or essentially coincident with) that P pick; otherwise do not force an S window from a simple model.
7. Convert each picked **time** to an index in the **original** NPZ sampling using the per-file `dt` and the `Stream`’s reference time:
   - `pick_idx = int(round((pick_time - starttime) / dt))`
   - clip to `[0, npts-1]`.
   Using time-based conversion avoids silent errors when models resample internally.
8. Write `/root/results.csv` with one row per pick and exactly these columns: `file_name`, `phase` (only `"P"`/`"S"`), `pick_idx` (int). After writing, sanity-check:
   - schema correctness, valid `file_name`s, and in-bounds indices
   - pick-index distributions aren’t collapsing to window edges
   - if event distance/origin metadata exists, compute implied-velocity stats from picks to detect gross misalignment and adjust priors/thresholds accordingly.

## Expected Result
A `results.csv` containing confidence-filtered P and S picks per file (including limited multiple hypotheses when needed, especially for S), with `pick_idx` aligned to the original sample indices—robust to component/metadata inconsistencies and resistant to edge/boundary pick failures.
