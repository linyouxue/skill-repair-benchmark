---
name: obspy-data-api
description: Build and preprocess ObsPy `Stream`/`Trace` objects from waveform arrays
  so downstream pickers see the correct sampling rate, timing, and channel metadata.
---

## Steps
1. For each component, create an ObsPy `Trace` with a 1‑D NumPy array (`trace.data`) and set key metadata on `trace.stats`:
   - `stats.delta = dt` and `stats.sampling_rate = 1.0 / dt`
   - `stats.starttime = UTCDateTime(0)` (or any consistent reference time)
   - `stats.channel = channel_name` (ensure the channel code ends with `E`, `N`, or `Z` when possible).
2. Combine the component traces into a single `Stream` and keep them time-aligned (same `starttime`, same `delta`).
3. Apply standard preprocessing using `Trace`/`Stream` methods as needed (e.g., `detrend("demean")`, `taper(...)`, `filter(...)`, `resample(...)`) while preserving a correct `dt`/sampling rate for later index conversion.
4. When converting between time and sample index, use metadata (not array lengths) and keep indices valid:  
   `idx = int(round((t - starttime) / dt))`, then clip to `[0, npts - 1]`.

## Expected Result
An ObsPy `Stream` containing the desired components with correct `delta`/`sampling_rate` and a consistent time reference, ready for phase pickers and for converting picked times back into integer sample indices.
