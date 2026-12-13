---
name: exoplanet-workflows
description: Find and validate an exoplanet transit period, especially in TESS light curves dominated by fast stellar activity. Includes a runnable quality-filter, robust detrending, BLS search, alias validation and timing-refinement workflow.
---

# Exoplanet Detection Workflows

## Start here: transits hidden by strong stellar variability

**Do not refine a period until you have seen repeated, short dips.** BLS and TLS will fit broad rotation troughs when the flattening window is too long. A peak that tracks the raw Lomb–Scargle peak or its integer harmonics, prefers the longest trial duration, or looks like a continuous wave when folded is a reason to change the activity model. S/N, TLS SDE, and comparing P against 2P **on the same poorly flattened data** do not fix that problem.

### Run the supplied workflow

This entry point needs NumPy, SciPy, Astropy, and Matplotlib for plots. Use the actual path of this skill directory for `SKILL_DIR`. The input is a whitespace-delimited file (optional `#` comments): time in days, relative flux near one, quality (0 good), and flux error. No time-system conversion is needed for a period; the script subtracts the first good timestamp and reports that offset.

```bash
MPLBACKEND=Agg OPENBLAS_NUM_THREADS=1 python "$SKILL_DIR/scripts/search_transits.py" \
    /path/to/lightcurve.txt --plot /tmp/transit-review.png
```

1. **Check the raw activity and its residuals.** The script measures cadence, coverage, and a raw Lomb–Scargle timescale. It fits gap-aware, iteratively clipped cubic splines at three elapsed-time knot spacings tied to that timescale. It excludes large positive residuals from the search, not negative dips. Check the raw and detrended panels: the oscillation should largely disappear. `--knots` sets trial spacings in days if a single activity estimate does not describe the data. Use spacings longer than a transit but short enough to follow the local curvature of the oscillation. If both signals have comparable timescales, fit a time-varying harmonic or quasi-periodic baseline and mask candidate events while fitting it.
2. **Search broadly again after changing the detrending.** The script runs weighted BLS across each detrending, requiring short duty cycles and searching a duration bank. The default period range is 0.30 d to half the baseline, and the duration range is max(0.025 d, three cadences) to 0.22 d, subject to a 20% duty-cycle cap. Adjust `--pmin`, `--pmax`, `--dmin`, and `--dmax` for the data, including longer periods when two events might be present. Candidate rows report duration, epoch relative to the first good timestamp, formal depth S/N, and the number of supportive and covered events. The initial candidate is ranked by how often it occurs near the top across plausible trends, not by the largest S/N across all trials. This is a review heuristic, not a significance threshold. Formal S/N ignores correlated noise; beware of isolated artifacts or phase-aligned trends. A second algorithm on the same faulty residuals is not independent validation.
3. **Inspect morphology and coverage, not just power.** Open the plot: look for a compact, approximately symmetric dip and a flat local continuum, present in multiple separate events. Inspect the half-period check rows/panels: a half-period alias predicts additional dips between the real ones; a covered flat event is evidence against it, but a gap is not. At twice the period, check whether *both* alternating subsets contain indistinguishable dips or whether one has a different depth/shape (possible eclipsing binary). A second dip near phase 0.5 or persistent odd–even differences warrants review. If the automatic candidate is not the best-supported one, rerun with `--select PERIOD --plot ...` to review another listed candidate. For weak detections use binned folds, correlated-noise checks, and if needed TLS on the clean residuals.
4. **Fit the confirmed candidate on the original flux.** The script fits one period, epoch and finite-ingress transit shape with a separate local continuum per well-covered event. It reports fits using quadratic and cubic continua; compare them for timing stability. This limits the period bias from a box grid or from flattening across ingress and egress. If unstable, use a physical transit template and/or fit individual midpoints and regress them on integer cycle numbers (keep the cycle count through gaps). Estimate uncertainty from the timing errors and model sensitivity, not from trial grid spacing.
5. **Write only the requested value.** After validating the candidate, rerun with `--select PERIOD --output /root/period.txt` (use the requested output path). `PERIOD` is the candidate selected from the search, not a value to hardcode. The file receives the refined period in days, with exactly five digits after the decimal and no units. If a custom fit is more appropriate, format its period with `f"{period:.5f}\n"`. Requested decimal formatting does not imply five decimals of physical accuracy.

See the [preprocessing](../light-curve-preprocessing/SKILL.md), [BLS](../box-least-squares/SKILL.md), [Lomb–Scargle](../lomb-scargle-periodogram/SKILL.md), and [TLS](../transit-least-squares/SKILL.md) skills for method details.

## Multi-Planet Systems

Some systems have multiple transiting planets. Strategy:

1. Find first candidate
2. Mask out first planet's transits
3. Search remaining data for additional periods
4. Repeat until no more significant signals

See Transit Least Squares documentation for `transit_mask` function.

## Common Issues and Solutions

### Issue: No significant detection (low SDE)
**Solutions:**
- Check preprocessing - may be removing signal
- Try less aggressive outlier removal
- Check for data gaps during transits
- Signal may be too shallow for detection

### Issue: Period is 2x or 0.5x expected
**Causes:**
- Period aliasing from data gaps
- Missing alternate transits

**Solutions:**
- Check both periods manually
- Look at phase-folded light curves
- Check if one shows odd-even mismatch

### Issue: invalid or missing uncertainties
**Solution:** Supply finite positive uncertainties as the third TLS argument when available. It is optional; omitting it assumes equal weights.

### Issue: Results vary with preprocessing
**Diagnosis:**
- Compare results with different preprocessing
- Plot each preprocessing step
- Ensure you're not over-smoothing

## Expected Transit Depths

For context:
- **Hot Jupiters**: 0.01-0.03 (1-3% dip)
- **Super-Earths**: 0.001-0.003 (0.1-0.3% dip)
- **Earth-sized**: 0.0001-0.001 (0.01-0.1% dip)

Detection difficulty increases dramatically for smaller planets.

## Period Range Guidelines

Based on target characteristics:
- **Hot Jupiters**: 0.5-10 days
- **Warm planets**: 10-100 days
- **Habitable zone**:
  - Sun-like star: 200-400 days
  - M-dwarf: 10-50 days

Adjust search ranges based on mission duration and expected planet types.

## Best Practices

1. **Always include flux uncertainties** - critical for proper weighting
2. **Visualize each preprocessing step** - ensure you're improving data quality
3. **Check quality flags** - verify convention (flag=0 may mean good OR bad)
4. **Use asymmetric clipping** - remove strong positive excursions, and preserve repeated negative departures for the transit search
5. **Refine promising candidates** - narrow period search for precision
6. **Validate detections** - check SDE, SNR, phase-folded plots
7. **Consider data gaps** - may cause period aliasing
8. **Document your workflow** - reproducibility is key

## References

### Official Documentation
- [Lightkurve Tutorials](https://lightkurve.github.io/lightkurve/tutorials/index.html)
- [TLS GitHub](https://github.com/hippke/tls)
- [TLS Tutorials](https://github.com/hippke/tls/tree/master/tutorials)

### Key Papers
- Hippke & Heller (2019) - Transit Least Squares paper
- Kovács et al. (2002) - BLS algorithm

### Lightkurve Tutorial Sections
- Section 3.1: Identifying transiting exoplanet signals
- Section 2.3: Removing instrumental noise
- Section 3.2: Creating periodograms

## Dependencies

```bash
pip install numpy scipy astropy matplotlib
# Optional alternative methods:
pip install lightkurve transitleastsquares
```
