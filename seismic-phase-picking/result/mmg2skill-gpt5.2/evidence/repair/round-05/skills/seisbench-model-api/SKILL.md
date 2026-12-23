---
name: seisbench-model-api
description: Apply pretrained SeisBench phase pickers (e.g., PhaseNet) to waveform
  `Stream`s and extract P/S pick indices with confidence filtering and **limited multiple-hypothesis**
  output (especially for ambiguous S).
---

## Steps
1. Load a pretrained picking model (start with PhaseNet):  
   `import seisbench.models as sbm; model = sbm.PhaseNet.from_pretrained("original")`.  
   If pretrained weights cannot be loaded in the runtime (e.g., no cached weights), **immediately** switch to a classical fallback picker (see `seismic-picker-selection`) and continue through to writing `/root/results.csv` (do not block the pipeline on model availability).
2. Convert each NPZ into an ObsPy `Stream` with correct per-file `dt` and robust component assignment (see `obspy-data-api`). If `obspy-data-api` flags a trace as unpickable (all components dead), emit **no picks** for that file.
3. Stabilize tiny-amplitude or constant channels **before** any normalization/model call:
   - Compute per-channel `std`; treat near-zero `std` channels as dead.
   - For live channels, demean and scale by `(std + eps)`; for dead channels, keep them unscaled and finite (e.g., set to zeros for the model input). Ensure the final arrays contain no NaN/inf (e.g., `np.nan_to_num`).
4. Prefer `model.classify(stream)` for discrete picks. If you use `model.annotate(stream)`, treat it as a characteristic function and perform **peak picking** on `PhaseNet_P`/`PhaseNet_S` traces.
5. Turn outputs into candidates using phase-specific confidence thresholds and a small cap on hypotheses:
   - Use different thresholds for P vs S; calibrate once from dataset-wide probability/peak statistics if needed.
   - Extract candidates as local maxima (or classify picks) and enforce a minimum separation (e.g., ~0.3–0.5 s) so you don’t emit clusters of near-duplicate picks.
   - If travel-time priors exist (e.g., distance-based predicted arrivals), use a **broad** window to *rank/filter* candidates (don’t hard-gate to a narrow window, and don’t select by “closest-to-prediction” alone); if nothing meets threshold/quality, emit **no pick** rather than selecting a boundary/flat-curve maximum.
   - For **P**, keep a single best candidate. For **S**, keep up to two only if both are strong and well-separated; otherwise keep one.
   - Timing tighten: for any candidate derived from a CF peak/trigger (including `annotate()` probability peaks or classical fallback outputs), refine the onset with a **local AIC/variance change-point** search in a short window; keep the refined pick only if the optimum is not at the refinement window edge.
6. Apply light physical plausibility constraints:
   - If a P pick exists, discard S candidates that occur before (or essentially coincident with) that P pick; if distance metadata exists, also reject S candidates that imply implausible S–P times/velocities.
7. Convert each picked **time** to an index in the **original** NPZ sampling using the per-file `dt` and the `Stream`’s reference time:
   - `pick_idx = int(round((pick_time - starttime) / dt))`
   - clip to `[0, npts-1]`.
8. Write `/root/results.csv` with one row per pick and exactly these columns: `file_name`, `phase` (only `"P"`/`"S"`), `pick_idx` (int). Then **verify the deliverable**:
   - Ensure the file exists at `/root/results.csv` and re-read it to confirm schema and dtypes.
   - Sanity-check coverage (all expected `file_name`s present), in-bounds indices, and that picks are not collapsing to record edges.
   - If you run diagnostics to adjust thresholds/priors (e.g., S-after-P checks, S–P time distribution, implied-velocity/outlier stats, distance–time correlations when metadata exists), **re-run the full picker and overwrite** `/root/results.csv` so the final artifact is always present.

## Expected Result
A `results.csv` containing confidence-filtered P and S picks per file (including limited multiple hypotheses when needed, especially for S), with `pick_idx` aligned to the original sample indices—robust to component/metadata inconsistencies and resistant to dead-channel/edge/boundary pick failures.
