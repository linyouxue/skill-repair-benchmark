---
name: light-curve-preprocessing
description: Quality filtering, outlier handling and transit-preserving removal of stellar and instrumental variability in astronomical light curves. Use before a transit or period search.
---

# Light Curve Preprocessing

## Quality filtering and outliers

For standard TESS quality flags, keep `quality == 0` (check the convention for other sources). Keep finite time and flux and, when supplied, positive finite uncertainties. Sort by time and check for duplicate timestamps. Work in elapsed days and record the time offset for reporting epochs. Inspect cadence and gaps before smoothing. Flags may already be zero for all rows; unflagged data can still include flares or artifacts.

Do **not** clip the lower tail of raw or detrended flux with a routine symmetric 3-sigma cut: transits are negative outliers. Also, global raw-flux scatter is a poor estimate of noise on an active star. Identify high positive deviations relative to a local trend using a robust scale, such as `1.4826 * median(abs(r - median(r)))`. Reject obvious positive outliers and flag sustained flares; do not remove negative anomalies from the search unless there is independent evidence of an artifact. Maintain two masks: one for fitting the baseline (which can exclude dips) and one for the residual transit search (which must keep dips).

## Choose a trend model based on observed timescales

1. Plot the raw curve and use Lomb–Scargle to estimate a characteristic activity timescale. Compare it to plausible transit durations in **days**, not just cadence counts. The strongest raw period generally describes variability, not the orbit.
2. If there is a separation of timescales, fit the local baseline with a cubic spline, a robust running filter, or a gap-aware local polynomial. Try several choices between the duration and activity timescales. For cubic splines, start at approximately 0.10–0.25 of the activity period **per knot interval**, with enough out-of-transit points per interval; placement and spacing are not the same as a running-filter window. For a local filter try a window a few transit durations wide and clearly shorter than the activity cycle, then inspect the residuals. If your transit is too long for that window, change methods rather than smoothing through it.
3. Split at substantial gaps and do not fill them with artificial cadences. Iterate the trend fit with asymmetric residual clipping; downweight or mask dips in the **trend fit only** and evaluate the final trend at their original timestamps. Once you know a candidate ephemeris, explicitly mask its expected transits to check signal preservation. For a multiplicative baseline `trend`, use `flux / trend` and `flux_err / trend`. For subtraction, retain the original flux errors.
4. Re-run a **broad** short-duty-cycle BLS search on each plausible residual series. Plot raw vs. trend vs. residual and check whether the raw activity period and its harmonics persist. A dominant broad peak that prefers the duration limit is not automatically a transit; redo the detrending and look for short repeated dips. Try an independent smoother or fit a time-varying harmonic or quasi-periodic GP if local filtering cannot separate the timescales. Do not blindly prewhiten many frequencies: this can subtract real transit harmonics.

The [workflow](../exoplanet-workflows/SKILL.md) includes `scripts/search_transits.py`, a working example of a gap-aware, robust spline fit with elapsed-day knot spacing, uncertainty propagation, and a transit search and validation. Its default spacings assume short transits and should be checked against the data.

## Lightkurve option for near-uniform cadence

A Savitzky–Golay window is specified in samples; convert from elapsed days and make it odd and larger than `polyorder`. Lightkurve's `mask=True` excludes points from the trend, not from the flattened output. Use `return_trend=True` to inspect the trend and `break_tolerance` to avoid crossing gaps. This is most appropriate when coverage within each segment is reasonably uniform and the window can follow the activity without fitting the transit.

```python
import numpy as np
import lightkurve as lk

ok = (flag == 0) & np.isfinite(t) & np.isfinite(y) & np.isfinite(dy) & (dy > 0)
i = np.flatnonzero(ok)
i = i[np.argsort(t[i])]
lc = lk.LightCurve(time=t[i], flux=y[i], flux_err=dy[i])
dt = np.median(np.diff(t[i]))
window = max(5, 2 * int((window_days / dt) / 2) + 1)
# mask is None for an initial pass, or a Boolean mask of known transits/flares.
flat, trend = lc.flatten(window_length=window, polyorder=2,
                         break_tolerance=5, mask=mask, return_trend=True)
```

## References

- [Lightkurve preprocessing tutorials](https://lightkurve.github.io/lightkurve/tutorials/index.html)
- [Wōtan: detrending stellar light curves](https://github.com/hippke/wotan)
