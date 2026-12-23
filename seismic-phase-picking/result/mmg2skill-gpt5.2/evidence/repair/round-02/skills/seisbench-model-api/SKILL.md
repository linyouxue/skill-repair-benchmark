---
name: seisbench-model-api
description: Apply pretrained SeisBench phase pickers (e.g., PhaseNet) to waveform
  `Stream`s and extract P/S pick indices with confidence filtering and **limited multiple-hypothesis**
  output (especially for ambiguous S).
---

## Steps
1. Load a pretrained picking model (start with PhaseNet):  
   `import seisbench.models as sbm; model = sbm.PhaseNet.from_pretrained("original")`.
2. Convert each input trace into an ObsPy `Stream` (3 components if available) with correct `dt`/`sampling_rate` and a consistent `starttime` (see `obspy-data-api`).
3. Stabilize tiny-amplitude waveforms **before** any normalization/model call:
   - If the waveform scale is extremely small (e.g., `max(abs(x))` or `std(x)` ≲ `1e-10`), multiply by a large factor (e.g., `1e10`) so the signal is not lost during normalization.
   - Apply your own normalization (e.g., demean + divide by per-channel std with a small epsilon) rather than relying solely on internal `(x-mean)/(std+epsilon)` when values are tiny.
4. Prefer `model.classify(stream)` for discrete picks. If you use `model.annotate(stream)`, treat it as a characteristic function and perform **peak picking** on `PhaseNet_P`/`PhaseNet_S` traces.
5. Turn model outputs into candidates using phase-specific confidence thresholds and a small cap on hypotheses:
   - Calibrate thresholds from the dataset (e.g., distribution of per-trace max P/S probabilities), and allow **different** thresholds for P vs S.
   - For **P**, aim to produce at least one reasonable hypothesis per trace (e.g., keep the highest-confidence P peak; optionally keep an additional P peak only if it is also strong and well-separated).
   - For **S**, avoid “single-shot” picking when the S curve has multiple plausible peaks: keep up to **two** S hypotheses (commonly: the earliest strong S peak and the highest-confidence S peak, if distinct and well-separated).
   - Enforce a minimum spacing between kept peaks (in seconds) and cap picks per phase (e.g., `P ≤ 2`, `S ≤ 2`) to avoid flooding false positives.
   - If you have a rough travel-time estimate, use it only to **rank/tie-break** among already-strong candidates (e.g., pick ordering), not as a hard acceptance cutoff that can drop correct S picks.
6. Apply only light physical plausibility constraints rather than tight time windows:
   - If a P pick exists, discard S candidates that occur before (or essentially coincident with) that P pick; otherwise do not “force” an S search window based on an approximate travel-time model.
7. Convert each picked **time** to an index in the **original** NPZ sampling:
   - `pick_idx = int(round((pick_time - starttime) / dt))`
   - clip to `[0, npts-1]`.
   Using time-based conversion avoids silent errors when SeisBench resamples internally.
8. Write `/root/results.csv` with one row per pick and exactly these columns: `file_name`, `phase` (only `"P"`/`"S"`), `pick_idx` (int). After writing, sanity-check schema, that all `file_name`s are valid input files, and that all indices are in-bounds; separately track coverage (e.g., missing-P and missing-S counts) across the full input set.

## Expected Result
A `results.csv` containing confidence-filtered P and S picks per file (including multiple hypotheses when needed, especially for S), with `pick_idx` aligned to the original sample indices—avoiding over-reliance on approximate travel-time priors and avoiding unnecessarily low S recall.
