---
name: seisbench-model-api
description: Apply pretrained SeisBench phase pickers (e.g., PhaseNet) to waveform
  `Stream`s and extract **high-quality** P/S pick indices without forcing picks on
  low-confidence traces.
---

## Steps
1. Load a pretrained picking model (start with PhaseNet):  
   `import seisbench.models as sbm; model = sbm.PhaseNet.from_pretrained("original")`.
2. Convert each input trace into an ObsPy `Stream` (3 components if available) with correct `dt`/`sampling_rate` and a consistent `starttime` (see `obspy-data-api`).
3. Stabilize tiny-amplitude waveforms **before** any normalization/model call:
   - If the waveform scale is extremely small (e.g., `max(abs(x))` or `std(x)` ≲ `1e-10`), multiply by a large factor (e.g., `1e10`) so the signal is not lost to epsilons during normalization.
   - Apply your own normalization (e.g., demean + divide by per-channel std with a small epsilon) rather than relying solely on SeisBench’s internal `(x-mean)/(std+epsilon)` when values are tiny.
4. Prefer `model.classify(stream)` for discrete picks (it is designed to return pick objects rather than requiring you to read off a single global maximum from a probability curve). If you use `model.annotate(stream)`, treat it as a characteristic function and perform **peak picking** on `PhaseNet_P`/`PhaseNet_S` traces.
5. Convert model outputs into candidate picks using confidence-based selection:
   - Do **not** emit exactly one P and one S per file by default.
   - Keep picks only when the model confidence is above a threshold (calibrate thresholds by inspecting a few traces or the distribution of max probabilities across the dataset).
   - Allow multiple candidate picks per phase when multiple strong peaks exist, but cap the number per phase (e.g., keep the top-k peaks by confidence and enforce a minimum peak spacing in seconds) to avoid excessive false positives.
6. Do not choose S picks by “searching after the chosen P” as a hard rule. Extract S candidates from the S characteristic function (or S picks returned by `classify`) independently.
7. Convert each picked **time** to an index in the **original** NPZ sampling:
   - `pick_idx = int(round((pick_time - starttime) / dt))`
   - clip to `[0, npts-1]`.
   Using time-based conversion avoids silent errors when SeisBench resamples internally.
8. Write `/root/results.csv` with one row per pick and exactly these columns: `file_name`, `phase` (only `"P"`/`"S"`), `pick_idx` (int). After writing, sanity-check schema and that all `file_name`s in the CSV are valid input files; separately track that you processed every input file even if some produced zero picks.

## Expected Result
A `results.csv` containing a variable number of **confidence-filtered** P and S picks per file (including possibly none), with `pick_idx` aligned to the original sample indices—avoiding forced low-quality picks and avoiding P-dependent S-window errors.
