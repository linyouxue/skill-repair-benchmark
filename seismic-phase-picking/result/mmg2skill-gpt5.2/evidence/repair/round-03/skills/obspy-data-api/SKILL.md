---
name: obspy-data-api
description: Build and preprocess ObsPy `Stream`/`Trace` objects from waveform arrays
  so downstream pickers see the correct sampling rate, timing, and channel metadata.
---

## Steps
1. Load `data`, `dt`, and (if present) the comma-separated `channels` string from the NPZ and **always** use the file’s `dt` (never hard-code sampling rate). Decide which column is `Z/N/E` by combining metadata **and** a data sanity check:
   - Compute a per-column scale (e.g., `std`); treat near-zero-variance columns as unusable.
   - If `channels` contains 3 entries, map them to columns in order **but** if the mapped `Z` (or any component) is unusable, swap it with a remaining usable column (don’t trust the metadata blindly).
   - If `channels` is missing/has fewer than 3 entries/doesn’t match the 3-column array, ignore it and assign the most-variant columns to `Z`, `N`, `E` so you don’t accidentally pick on an all-zero component.
2. For each selected component, create an ObsPy `Trace` with a 1‑D NumPy array and set key metadata on `trace.stats`:
   - `stats.delta = dt` and `stats.sampling_rate = 1.0 / dt`
   - `stats.starttime = UTCDateTime(0)` (or any consistent reference time)
   - `stats.channel` ending in `Z`, `N`, `E` (e.g., `"BHZ"`, `"BHN"`, `"BHE"`) so downstream pickers can reorder components consistently.
   Then combine the component traces into a time-aligned `Stream` (same `starttime`, same `delta`).
3. Apply standard preprocessing using `Trace`/`Stream` methods as needed (e.g., `detrend("demean")`, `taper(...)`, `filter(...)`) while preserving a correct `dt`/sampling rate for later index conversion.
4. When converting between time and sample index, use metadata (not array lengths) and keep indices valid:  
   `idx = int(round((t - starttime) / dt))`, then clip to `[0, npts - 1]`.

## Expected Result
An ObsPy `Stream` containing usable components (avoiding dead/all-zero columns) with correct `delta`/`sampling_rate` and a consistent time reference, ready for phase pickers and for converting picked times back into integer sample indices.
