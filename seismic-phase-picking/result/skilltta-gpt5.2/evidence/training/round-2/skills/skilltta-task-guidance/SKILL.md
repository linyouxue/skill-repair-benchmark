---
name: skilltta-task-guidance
---

## Goal
Given a directory of waveform trace files, robustly load each trace, preprocess, generate one-or-more candidate P/S arrival indices (or none), and write a tidy CSV with one row per pick.

## 1) Robust I/O + validation (transfer: input checks + defensive parsing)
- **Validate required fields early** (pattern: required keys / raise or skip): ensure each file provides at least `data` and `dt`.
  - If missing/invalid, **skip the file** (or emit no picks) rather than crashing the whole run.
- **Normalize types**:
  - Ensure `data` is a float `ndarray` with shape `(n_samples, n_channels)`.
  - Ensure `dt` is a scalar float; derive `fs = 1/dt`.
  - If `channels` exists, split by comma and map indices to Z/N/E-like components; otherwise fall back to simple channel ranking.
- **Handle edge cases** (pattern: empty-data fallback):
  - If `n_samples == 0` or all-NaN/all-zero, output **no picks** for that file.

## 2) Preprocessing (transfer: consistent transformations + NaN handling)
- **Demean/detrend** per channel; optionally taper a small fraction at ends.
- **Bandpass filter** in a band appropriate for arrivals (e.g., a few Hz to tens of Hz) using a stable SOS implementation.
- **Per-channel normalization** for robust thresholds:
  - Use robust scale (MAD/IQR) rather than max amplitude to reduce sensitivity to outliers.
- **Combine channels**:
  - For P picking, prefer the vertical (Z) component if identifiable; else use the channel with highest early impulsiveness.
  - For S picking, prefer horizontal energy (N/E) or combined horizontal magnitude.

## 3) Build a characteristic function (CF)
Use one or more CFs; keeping multiple candidates improves recall.
Common CFs:
- **STA/LTA ratio** on absolute amplitude or squared amplitude.
- **Envelope energy**: `env = abs(hilbert(x))`, then smooth.
- **First-difference energy**: `diff = abs(np.diff(x))` then smooth.
- **Kurtosis / higher-order statistics** (optional) to highlight impulsive onsets.

Implementation tips:
- Smooth with a moving average whose window is expressed in seconds then converted to samples: `w = int(round(win_s * fs))`.
- Convert time tolerances (e.g., 0.1 s) to indices via `tol_idx = int(round(0.1 * fs))` for any internal merging/deduping.

## 4) Picking heuristics (transfer: conditional logic + graceful degradation)
### P-pick (earlier, more impulsive)
- Compute CF on Z (or best channel).
- Estimate a **noise baseline** from an early window (e.g., first 10–20% of the trace).
- Trigger when CF exceeds `median + k * MAD` (robust threshold).
- Choose the **first stable trigger** (must remain above threshold for `hold_s` seconds).
- Refine within a small neighborhood by:
  - maximizing CF slope, or
  - minimizing Akaike Information Criterion (AIC) on a window (if implemented).

### S-pick (later, stronger on horizontals)
- Compute CF on horizontal magnitude: `sqrt(N^2 + E^2)` (or sum of channel energies if names unknown).
- Enforce **S after P** by at least `min_sep_s` (e.g., 0.3–1.0 s) if a P exists; otherwise allow global S picks.
- Use a potentially **lower threshold** (S can be emergent), but require longer stability (`hold_s` larger) and/or higher sustained energy.

### Multiple picks allowed
- Detect multiple triggers; post-process with:
  - **minimum spacing** in samples,
  - keep top-N by CF peak strength,
  - optional clustering/merging within `tol_idx`.

### When unsure
- Prefer **no pick** over a highly noisy pick for precision, but keep thresholds tuned to not destroy recall.
- Use conservative QC rules:
  - reject picks too close to start/end,
  - reject S earlier than P when P exists,
  - reject picks with low SNR (energy ratio in short post/pre windows).

## 5) Output writing (transfer: tidy tabular output + safe completion)
- Accumulate picks into a list of dict rows:
  - `{"file_name": ..., "phase": "P"|"S", "pick_idx": int}`.
- Write **one row per pick** to `/root/results.csv`.
- If a file has no picks, write **no rows** for that file (do not invent placeholders).
- Ensure CSV has exactly the required columns and stable ordering.

## 6) Debugging hooks (optional but useful)
- Add optional plotting for a few traces to verify that CF and triggers align with visible arrivals.
- Log summary stats per file (e.g., number of triggers, chosen thresholds) to tune parameters.

## 7) Reusability knobs
Keep these as parameters (not hard-coded to specific files):
- filter band (Hz), STA/LTA windows (s), threshold factor `k`, stability/hold time, noise window fraction, min P–S separation, max number of picks per phase.
