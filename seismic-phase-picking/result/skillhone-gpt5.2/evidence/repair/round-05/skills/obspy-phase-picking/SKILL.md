---
name: obspy-phase-picking
description: Practical guide for offline seismic phase picking (P/S) using classic ObsPy algorithms (AR-AIC, STA/LTA, AIC) with robust preprocessing for messy 3‑component traces.
---

# ObsPy Classical Phase Picking (P & S) — Offline-First

This skill is for **local waveform phase picking** tasks where you may *not* be able to download pretrained deep-learning weights (e.g., firewalled/no-network environments). It focuses on **robust, reproducible** picking using ObsPy’s built-in trigger/picker functions.

## Why this exists
Deep-learning pickers (e.g., SeisBench PhaseNet) can be excellent, but `from_pretrained()` often needs network access the first time. When that fails, classical pickers can still reach strong accuracy **if you**:
- preprocess consistently (demean, bandpass, normalize),
- handle data quirks (inactive channels, leading zeros),
- search in *reasonable windows* and refine onsets (AIC/AR-AIC).

## Common data quirks to guard against
These are typical in real datasets and will break naive pickers:

1. **Leading zero padding / missing early samples**
   - Some traces may contain long segments of exact (or near) zeros at the start.
   - Many pickers (especially AR/AIC methods) can fail or lock onto artifacts if you include these.

2. **Channels metadata doesn’t match the numeric array**
   - `channels` might be a single name while the stored array is still shaped `(npts, 3)`.
   - Some files have only **one non-zero** component; other columns may be exactly zero.

3. **Very small amplitudes**
   - Data may be on the order of `1e-16` (or smaller). Normalize (or temporarily scale up) to avoid numerical issues.

4. **Metadata time alignment varies**
   - If `event_time` and `start_time` exist, compute the event-origin index from them. Don’t assume the event sits at a fixed index.
   - If you trim leading samples (`trim0`), convert any metadata-derived indices into the trimmed coordinate system with `origin_idx_trim = origin_idx_raw - trim0` before using them on trimmed arrays.

## Core ObsPy functions to know
From `obspy.signal.trigger`:
- `ar_pick(Z, N, E, samp_rate, f1, f2, lta_p, sta_p, lta_s, sta_s, m_p, m_s, l_p, l_s, s_pick=True)`
  - AR-AIC + STA/LTA style picker that returns `(p_time_s, s_time_s)` **in seconds from the start of the provided arrays**.
- `classic_sta_lta(x, nsta, nlta)` / `recursive_sta_lta(x, nsta, nlta)`
- `trigger_onset(cft, on, off)`
- `aic_simple(x)`

## Recommended workflow (robust + accurate)
### 1) Choose usable components robustly
Given `data` shaped `(npts, 3)` and `channels` string:
- Compute per-column standard deviation; pick the **most energetic** column as a fallback.
- If you can map channels by suffix, prefer:
  - **Vertical** for P: last letter `Z`
  - **Horizontals** for S: last letter `N/E` (or `1/2`)
- If horizontals are missing/non-zero, use the best available component for all three inputs.

### 2) Trim leading zero-padding (keep index offset)
Before any picking, find the first sample where *any* component is non-zero above an epsilon:
- `trim0 = first index where max(|data[i,:]|) > eps`
- Work on `data_trim = data[trim0:]`, but **add `trim0` back** to any pick indices.

This single step prevents many AR/AIC failures.

### 3) Preprocess consistently
A good default for local/regional earthquake picking:
- Convert to `float64`
- Demean (and optionally detrend)
- Bandpass (e.g., `1–20 Hz`, but always clamp `fmax < 0.5*fs`)
- Normalize each component by its max absolute value (or robust scale)

### 4) Use metadata to define *search windows* (not as answers)
If `event_time` and `start_time` exist:
- Compute origin in the **original, untrimmed** coordinate system:
  - `origin_idx_raw = round((UTCDateTime(event_time) - UTCDateTime(start_time)) / dt)`
- If you trimmed leading samples (`trim0`), shift it for use on trimmed arrays:
  - `origin_idx = origin_idx_raw - trim0`
- Clamp to `[0, npts_trim-1]`.

If `distance_km` and `event_depth_km` exist, you can estimate a rough travel-time window:
- `hyp_km = sqrt(distance_km^2 + max(depth_km,0)^2)`
- Use approximate velocities (km/s), e.g. `VP ≈ 6.0`, `VS ≈ 3.5`.
- `p_pred = origin_idx + round((hyp_km/VP) / dt)`
- `s_pred = origin_idx + round((hyp_km/VS) / dt)`

Notes:
- In some datasets an `event_index` field exists but is **not** a sample index into the waveform; treat it as an identifier unless you have verified otherwise.

Then search in windows like (indices in the **trimmed** coordinate system):
- Define `origin_floor = origin_idx` (or `0` if unknown) and **never search before it**.
- P: start with `p0 = max(origin_floor, p_pred - 5s)` and `p1 = p_pred + 10s`. To avoid S energy contaminating P, you can cap the end at `s_pred - 0.1s` **only if that still leaves a usable P window**; otherwise keep a wider P window around `p_pred`.
- S: `s0 = max(origin_floor, s_pred - 3s, p_pick + 0.2s)` and `s1 = s_pred + 10s`.
- Always clamp windows to `[0, npts_trim)`.

This keeps pickers from locking onto unrelated phases and avoids physically impossible “pre-origin” picks.

### 5) Primary picker: `ar_pick` on a cropped window
`ar_pick` is often the best classical “one-call” solution **if you crop sensibly**.

Suggested pattern:
1. Crop around expected P/S (or around the event region if metadata is missing).
2. Pass **Z/N/E** arrays to `ar_pick` (replicate if you only have one component).
3. Convert returned seconds back to global indices:
   - `p_idx = trim0 + crop0 + round(p_time_s * fs)`

Parameter starting points (tune only if needed):
- `f1=1.0`, `f2=20.0`
- `lta_p=10.0`, `sta_p=0.5`
- `lta_s=20.0`, `sta_s=1.0`
- `m_p=2`, `m_s=2`
- `l_p=0.5`, `l_s=1.0`

### 6) Fallback: STA/LTA onset + AIC refinement
If `ar_pick` fails (exception/NaNs) or returns implausible picks:

**P fallback** (vertical):
1. Build a characteristic function on energy or envelope, e.g. `en = V**2`.
2. `cft = classic_sta_lta(en, nsta=int(0.2*fs), nlta=int(2.0*fs))`
3. In the P search window, find the first trigger with `trigger_onset(cft_win, on=2.0, off=1.0)`.
4. Refine with AIC on the **filtered waveform** (not on squared energy):
   - Take ±0.8–1.0 s around the onset.
   - `ref = argmin(aic_simple(V[r0:r1])) + r0`

**S fallback** (horizontal-dominant onset):
- For *detection*, horizontal energy is robust. A practical pattern is to compute the horizontal **vector amplitude** `H = sqrt(N**2 + E**2)` and run STA/LTA on `H**2`.
  - If your STA/LTA helper already squares its input internally (common), pass it `H` (not `H**2`) to avoid effectively using “energy squared”.
- For *AIC refinement*, prefer a **signed** waveform (AIC behaves poorly on always-positive envelopes). Use the most energetic horizontal component (or the best available component if horizontals are dead).
- Same STA/LTA → onset + AIC refinement, but enforce `s_pick > p_pick`.

### 7) Sanity checks
Before writing outputs:
- Ensure indices are integers and within `[0, npts-1]`.
- Ensure `P < S` when both exist.
- If a trace is essentially all zeros / constant after trimming, output **no picks** for it.

## Minimal reference implementation (copy/paste scaffold)
This is a **scaffold**, not a drop-in solution. Fill in your own IO.

```python
import math
import numpy as np
from obspy import UTCDateTime
from obspy.signal.filter import bandpass
from obspy.signal.trigger import ar_pick, classic_sta_lta, trigger_onset, aic_simple


def _safe_norm(x: np.ndarray) -> np.ndarray:
    x = np.nan_to_num(x.astype(np.float64))
    x = x - np.mean(x)
    m = float(np.max(np.abs(x)))
    return x if m <= 0 else x / (m + 1e-20)


def _trim_leading_zeros(data: np.ndarray, eps: float = 0.0) -> tuple[np.ndarray, int]:
    # eps=0.0 trims exact zeros; raise eps for near-zero padding
    mag = np.max(np.abs(data), axis=1)
    if not np.any(mag > eps):
        return data, 0
    trim0 = int(np.argmax(mag > eps))
    return data[trim0:], trim0


def _pick_component_by_window_energy(data: np.ndarray, w0: int, w1: int, prefer,
                                    channels: str, stds: np.ndarray) -> int:
    """Pick a column index for the phase in a given window.

    Strategy:
    1) If channel suffix metadata can identify a desired component (e.g., Z for P,
       N/E for S), use it if it is non-degenerate.
    2) Otherwise, pick the most energetic column *in the window*.

    This avoids selecting a "best" column based on full-trace energy, which can be
    dominated by later phases and harm S picking.
    """
    n = data.shape[0]
    w0 = max(0, int(w0))
    w1 = min(n, int(w1))
    if w1 - w0 < 10:
        return int(np.argmax(stds))

    # Map channel names to columns when possible
    ch_list = channels.split(",") if "," in channels else [channels]
    ch_to_col = {ch_list[i]: i for i in range(min(len(ch_list), data.shape[1]))}

    if prefer is not None:
        for ch, col in ch_to_col.items():
            if ch and ch[-1] in prefer and stds[col] > 0:
                return int(col)

    win_stds = data[w0:w1].std(axis=0)
    if not np.isfinite(win_stds).any():
        return int(np.argmax(stds))

    return int(np.nanargmax(win_stds))


def _pick_in_window_sta_aic(sig: np.ndarray, fs: float, w0: int, w1: int,
                           sta_s: float, lta_s: float, thr_on: float, thr_off: float,
                           refine_halfwin_s: float, center=None) -> int | None:
    n = len(sig)
    w0 = max(0, int(w0))
    w1 = min(n, int(w1))
    if w1 - w0 < 10:
        return None

    sta = max(1, int(sta_s * fs))
    lta = max(sta + 1, int(lta_s * fs))
    if n <= lta + 1:
        return None

    cft = classic_sta_lta(sig * sig, sta, lta)
    win = cft[w0:w1]
    if not np.isfinite(win).any():
        return None

    tr = trigger_onset(win, thr_on, thr_off)

    if len(tr):
        # If multiple triggers exist, prefer the one closest to an expected center.
        # This helps avoid late high-energy triggers that hurt F1.
        if center is not None and np.isfinite(center):
            best_on = None
            best_dist = None
            for on, off in tr:
                on = int(on)
                onset_i = on + w0
                dist = abs(onset_i - int(center))
                if best_dist is None or dist < best_dist:
                    best_dist = dist
                    best_on = onset_i
            onset = int(best_on)
        else:
            onset = int(tr[0, 0] + w0)
    else:
        onset = int(np.nanargmax(win) + w0)

    half = int(refine_halfwin_s * fs)
    r0 = max(0, onset - half)
    r1 = min(n, onset + half)
    if r1 - r0 < 20:
        return onset

    try:
        aic = aic_simple(sig[r0:r1])
        pick = int(np.argmin(aic) + r0)
    except Exception:
        pick = onset

    # Keep the refined pick within the requested search window.
    pick = max(w0, min(pick, w1 - 1))
    return pick


def pick_p_s(data: np.ndarray, dt: float, channels: str, meta: dict) -> tuple[int | None, int | None]:
    fs = 1.0 / float(dt)

    data = np.asarray(data)
    if data.ndim != 2 or data.shape[1] != 3:
        raise ValueError("Expected (npts, 3) waveform array")

    # Trim leading zeros/padding, but remember offset.
    data, trim0 = _trim_leading_zeros(data, eps=0.0)

    stds = data.std(axis=0)

    # If everything is dead after trimming, bail out.
    if not np.isfinite(stds).any() or float(np.max(stds)) <= 0:
        return None, None

    # --- Compute rough predicted windows (in trimmed coordinates) ---
    npts = data.shape[0]
    origin_idx = None
    if "event_time" in meta and "start_time" in meta:
        origin_idx_raw = int(round((UTCDateTime(str(meta["event_time"])) - UTCDateTime(str(meta["start_time"]))) / dt))
        origin_idx = origin_idx_raw - trim0
        origin_idx = max(0, min(npts - 1, origin_idx))

    # Defaults if metadata missing
    p_center = origin_idx if origin_idx is not None else int(0.2 * npts)
    s_center = origin_idx if origin_idx is not None else int(0.4 * npts)

    if origin_idx is not None and "distance_km" in meta and "event_depth_km" in meta:
        dist = float(meta["distance_km"])
        depth = max(0.0, float(meta["event_depth_km"]))
        hyp = math.sqrt(dist * dist + depth * depth)
        VP, VS = 6.0, 3.5
        p_center = origin_idx + int(round((hyp / VP) / dt))
        s_center = origin_idx + int(round((hyp / VS) / dt))

    origin_floor = origin_idx if origin_idx is not None else 0

    # Windows (trimmed indices). Never search before origin_floor.
    p0 = max(origin_floor, p_center - int(round(5.0 / dt)))
    p1 = p_center + int(round(10.0 / dt))
    s0 = max(origin_floor, s_center - int(round(3.0 / dt)))
    s1 = s_center + int(round(10.0 / dt))

    # Keep P search from being truncated away when S-P is small.
    p1_search = p1
    s_guard = s_center - int(round(0.1 / dt))
    if s_guard > p0 + int(round(0.5 / dt)):
        p1_search = min(p1_search, s_guard)
    if p1_search - p0 < int(round(1.5 / dt)):
        p0 = max(origin_floor, p_center - int(round(2.0 / dt)))
        p1_search = p_center + int(round(6.0 / dt))

    # Clamp windows to array bounds.
    p0 = max(0, int(p0))
    p1_search = min(npts, int(p1_search))
    s0 = max(0, int(s0))
    s1 = min(npts, int(s1))

    # --- Component selection should be window-aware ---
    # Choose vertical for P in the *P window*; horizontals for S in the *S window*.
    v_col = _pick_component_by_window_energy(data, p0, p1_search, {"Z", "3"}, channels, stds)

    # For S, prefer two horizontal-like components if possible; fall back to top-energy columns.
    # Note: Some networks use 1/2/3 suffixes; treat 1/2 as horizontals and 3 as vertical.
    h1_col = _pick_component_by_window_energy(data, s0, s1, {"N", "E", "1", "2"}, channels, stds)
    # second horizontal: pick best among remaining columns in S window
    remaining = [i for i in range(3) if i != h1_col]
    if remaining:
        s_win0 = max(0, int(s0)); s_win1 = min(npts, int(s1))
        win_stds = data[s_win0:s_win1].std(axis=0)
        win_stds = np.where(np.isfinite(win_stds), win_stds, -np.inf)
        win_stds[h1_col] = -np.inf
        h2_col = int(np.argmax(win_stds)) if np.isfinite(win_stds).any() else int(remaining[0])
    else:
        h2_col = h1_col

    V = _safe_norm(data[:, v_col])
    N = _safe_norm(data[:, h1_col])
    E = _safe_norm(data[:, h2_col])

    # Optional bandpass
    try:
        V = bandpass(V, 1.0, 20.0, df=fs, corners=4, zerophase=True)
        N = bandpass(N, 1.0, 20.0, df=fs, corners=4, zerophase=True)
        E = bandpass(E, 1.0, 20.0, df=fs, corners=4, zerophase=True)
    except Exception:
        pass

    # Primary: try ar_pick on a cropped window spanning P..S
    crop0 = max(0, min(p0, s0) - int(round(2.0 / dt)))
    crop1 = min(npts, max(p1_search, s1) + int(round(2.0 / dt)))

    p_idx = s_idx = None
    if crop1 - crop0 > int(round(5.0 / dt)):
        try:
            p_s, s_s = ar_pick(V[crop0:crop1], N[crop0:crop1], E[crop0:crop1], fs,
                               1.0, 20.0, 10.0, 0.5, 20.0, 1.0,
                               2, 2, 0.5, 1.0, s_pick=True)
            if np.isfinite(p_s):
                p_idx = trim0 + crop0 + int(round(p_s * fs))
            if np.isfinite(s_s):
                s_idx = trim0 + crop0 + int(round(s_s * fs))
        except Exception:
            pass

    # Fallback: STA/LTA + AIC
    if p_idx is None:
        p_local = _pick_in_window_sta_aic(V, fs, p0, p1_search, 0.2, 2.0, 2.0, 1.0, 0.8, center=int(p_center))
        p_idx = None if p_local is None else (trim0 + p_local)

    if s_idx is None:
        # Detection on horizontal vector amplitude (energy after squaring inside STA/LTA),
        # but refine on a signed waveform.
        H = np.sqrt(N * N + E * E)
        # Pick the most energetic horizontal for refinement; fall back to V if needed.
        if float(np.std(N)) >= float(np.std(E)) and float(np.std(N)) > 0:
            H_ref = N
        elif float(np.std(E)) > 0:
            H_ref = E
        else:
            H_ref = V

        if p_idx is not None:
            s0 = max(s0, (p_idx - trim0) + int(round(0.2 / dt)))
        s_local = _pick_in_window_sta_aic(H, fs, s0, s1, 0.3, 3.0, 2.0, 1.0, 1.0, center=int(s_center))
        # AIC refinement on signed waveform around the detected onset
        if s_local is not None:
            half = int(round(1.0 * fs))
            r0 = max(0, int(s_local) - half)
            r1 = min(len(H_ref), int(s_local) + half)
            if r1 - r0 >= 20:
                try:
                    aic = aic_simple(H_ref[r0:r1])
                    s_local = int(np.argmin(aic) + r0)
                except Exception:
                    pass

            # Keep the refined S pick inside the S search window.
            s_local = max(s0, min(int(s_local), s1 - 1))

        s_idx = None if s_local is None else (trim0 + s_local)

    # Final sanity (global indices)
    npts_raw = data.shape[0] + trim0
    if p_idx is not None:
        p_idx = max(0, min(int(p_idx), npts_raw - 1))
    if s_idx is not None:
        s_idx = max(0, min(int(s_idx), npts_raw - 1))
    if p_idx is not None and s_idx is not None and s_idx <= p_idx:
        s_idx = None

    return p_idx, s_idx
```

## Practical tips
- **Prefer fewer, higher-confidence picks** over many triggers if you are scored by F1.
- If you do output multiple picks, deduplicate picks within a short tolerance window.
- Use metadata-derived windows to keep computation fast and reduce false picks.

