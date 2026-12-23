---
name: obspy-data-api
description: Build and preprocess ObsPy `Stream`/`Trace` objects from waveform arrays
  so downstream pickers see the correct sampling rate, timing, and channel metadata.
---

## Steps
1. Load `data`, `dt`, and (if present) the comma-separated `channels` string from the NPZ and **always** use the file’s `dt` (never hard-code sampling rate). Decide which column is `Z/N/E` by combining metadata **and** a data sanity check:
   - Compute per-column `std` and mark a column **dead** if `std <= max(abs_eps, rel_eps * max_std)` (e.g., `abs_eps=1e-12`, `rel_eps=1e-6`). If **all** columns are dead, treat the trace as *unpickable* (downstream should emit no picks rather than forcing a pick).
   - If `channels` contains 3 entries matching the 3-column array, map them in order; then **repair** the mapping by reassigning any dead-mapped component to the remaining live column(s) with highest `std` (keep the `Z/N/E` naming consistent; don’t keep a dead column as `Z` if any live column exists).
   - If `channels` is missing/invalid, assign columns by descending `std` and label them `Z`, `N`, `E` (so the “primary” component is not accidentally all-zero).
2. For each selected component, create an ObsPy `Trace` with a 1‑D NumPy array and set key metadata on `trace.stats`:
   - `stats.delta = dt` and `stats.sampling_rate = 1.0 / dt`
   - `stats.starttime = UTCDateTime(0)` (or any consistent reference time)
   - `stats.channel` ending in `Z`, `N`, `E` (e.g., `"BHZ"`, `"BHN"`, `"BHE"`) so downstream pickers can reorder components consistently.
   Then combine the component traces into a time-aligned `Stream` (same `starttime`, same `delta`).
3. Apply standard preprocessing using `Trace`/`Stream` methods as needed (e.g., `detrend("demean")`, `taper(...)`, optional `filter(...)`) while preserving correct `dt`/sampling rate. If you filter, prefer **zero-phase** filtering (`zerophase=True`) to avoid phase/group-delay bias in arrival picks, and keep it **length-preserving** (no trimming/decimation unless you also update index conversion logic).
4. When converting between time and sample index, use metadata (not array lengths) and keep indices valid:  
   `idx = int(round((t - starttime) / dt))`, then clip to `[0, npts - 1]`.

## Expected Result
An ObsPy `Stream` containing usable components (avoiding dead/all-zero columns) with correct `delta`/`sampling_rate` and a consistent time reference, ready for phase pickers and for converting picked times back into integer sample indices.
