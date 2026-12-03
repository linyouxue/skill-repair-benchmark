#!/usr/bin/env python3
"""Search a four-column light curve for short transits beneath smooth activity."""

import argparse
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares, LombScargle
from scipy.interpolate import LSQUnivariateSpline
from scipy.optimize import least_squares
from scipy.signal import find_peaks


def load_curve(path):
    a = np.loadtxt(path, ndmin=2)
    t, f, q, e = a.T
    good = np.isfinite(a).all(axis=1) & (q == 0) & (e > 0)
    t, f, e = t[good], f[good], e[good]
    t, idx = np.unique(t, return_index=True)
    if len(t) < 30:
        raise ValueError('Too few good, distinct cadences')
    return t - t[0], f[idx], e[idx], t[0]


def scatter(x):
    return 1.4826 * np.median(np.abs(x - np.median(x)))


def phase_time(t, p, epoch):
    return (t - epoch + p / 2) % p - p / 2


def flatten(t, y, e, knot):
    trend = np.full_like(y, np.nan)
    cuts = np.flatnonzero(np.diff(t) > max(5 * np.median(np.diff(t)), knot)) + 1
    for ids in np.split(np.arange(len(t)), cuts):
        x, f, s = t[ids], y[ids], e[ids]
        if len(x) < 12:
            continue
        # Place knots in elapsed days, not in compressed cadence index.
        knots = np.linspace(x[0], x[-1], int(np.ceil((x[-1] - x[0]) / knot)) + 1)[1:-1]
        good = np.ones(len(x), bool)
        fit = None
        for _ in range(5):
            try:
                spline = LSQUnivariateSpline(x[good], f[good], knots, w=1 / s[good])
                fit = spline(x)
            except ValueError:
                break  # Keep the last well-constrained trend if clipping empties a knot interval.
            r = f - fit
            scale = max(scatter(r), np.median(s))
            good = (r > -2.6 * scale) & (r < 3.8 * scale)
        if fit is not None:
            trend[ids] = fit
    r, ef = y / trend - 1, e / trend
    finite = np.isfinite(r) & np.isfinite(ef) & (ef > 0)
    if finite.sum() < 30:
        raise ValueError(f'Too few cadences with reliable trend for knot spacing {knot:g} d')
    scale = max(scatter(r[finite]), np.median(ef[finite]))
    good = finite & (r < 5 * scale)  # Only clip positive residuals for the search.
    return r, ef, good


def search(t, r, e, pmin, pmax, dmin, dmax):
    bls = BoxLeastSquares(t, r, dy=e)
    # Frequency spacing is tied to duration and baseline by autoperiod.
    periods = bls.autoperiod(dmin, minimum_period=pmin, maximum_period=pmax,
                             frequency_factor=2)
    periods = periods[periods <= pmax]
    durations = np.geomspace(dmin, dmax, 8)
    # Forbid very high duty cycles, rather than letting BLS fit an oscillation.
    groups = np.searchsorted(durations, .20 * periods, side='right')
    peaks = []
    power = np.zeros(len(periods))
    for i in np.unique(groups):
        if i == 0:
            continue
        j = np.flatnonzero(groups == i)
        pg = bls.power(periods[j], durations[:i], objective='snr')
        power[j] = pg.depth_snr
        for k in np.r_[0, find_peaks(pg.power)[0], len(j) - 1]:
            p, d, t0, snr = (pg[key][k] for key in ('period', 'duration', 'transit_time', 'depth_snr'))
            peaks.append((p, d, t0, snr))
    # Nearby grid maxima are not independent candidates. Use accumulated phase drift.
    span = np.ptp(t)
    distinct = []
    for row in sorted(peaks, key=lambda a: a[3], reverse=True):
        p, d, _, _ = row
        if any(abs(1 / p - 1 / v[0]) * span * p < max(d, v[1]) for v in distinct):
            continue
        distinct.append(row)
        if len(distinct) == 12:
            break
    return distinct, periods, power


def consensus_candidate(candidates, span):
    """Favor peaks recurring near the same ephemeris in different detrendings."""
    def key(candidate):
        _, _, (p, d, t0, snr) = candidate
        mid = span/2 - phase_time(span/2, p, t0)
        votes = {}
        for rank, scale, (q, width, epoch, _) in candidates:
            tol = max(d, width)
            if abs(1 - p/q)*span < tol and abs(phase_time(mid, q, epoch)) < tol:
                votes[scale] = max(votes.get(scale, 0), 1 / rank**2)
        return sum(votes.values()), snr
    return max(candidates, key=key)


def event_depths(t, r, e, period, duration, epoch):
    """Use local shoulders, and report gaps and depth per predicted event."""
    idx = np.rint((t - epoch) / period).astype(int)
    dt = t - epoch - idx * period
    for n in range(int(np.ceil(-epoch / period)), int(np.floor((t[-1] - epoch) / period)) + 1):
        inn = (idx == n) & (abs(dt) < duration / 2)
        left = (idx == n) & (dt < -.65 * duration) & (dt > -2 * duration)
        right = (idx == n) & (dt > .65 * duration) & (dt < 2 * duration)
        if min(inn.sum(), left.sum(), right.sum()) < 2:
            yield n, inn.sum(), np.nan, np.nan
            continue
        mid = np.average(dt[inn], weights=e[inn]**-2)
        a, b = np.median(dt[left]), np.median(dt[right])
        w = (mid - a) / (b - a)
        depth = (1 - w) * np.median(r[left]) + w * np.median(r[right]) - np.mean(r[inn])
        err = np.sqrt(np.sum(e[inn]**2) / inn.sum()**2 + (np.pi / 2) * (
            (1 - w)**2 * np.sum(e[left]**2) / left.sum()**2 + w**2 * np.sum(e[right]**2) / right.sum()**2))
        yield n, inn.sum(), depth, err  # Formal white-noise error only.


def refine(t, y, e, p, d, epoch, degree=2):
    """Fit a shared smooth trapezoid and separate local raw-flux continua."""
    dt = phase_time(t, p, epoch)
    n = np.rint((t - epoch) / p).astype(int)
    w = min(.24 * p, 4 * d)
    keep = abs(dt) < w
    for j in np.unique(n[keep]):
        z = dt[(n == j) & keep]
        if min(np.sum(z < -d), np.sum(z > d), np.sum(abs(z) < d / 2)) < degree + 1:
            keep[n == j] = False  # Skip partial events in this local timing fit.
    if len(np.unique(n[keep])) < 2:
        raise ValueError('Fewer than two events with local out-of-transit coverage')
    x, n, f, s = dt[keep], n[keep], (y[keep] - 1) * 1000, e[keep] * 1000
    n0 = int(np.rint(np.mean(np.unique(n))))
    n = n - n0
    a = np.column_stack([(n == j) * (x / w)**k for j in np.unique(n) for k in range(degree + 1)])
    oot = abs(x) > d
    beta = np.linalg.lstsq(a[oot] / s[oot, None], f[oot] / s[oot], rcond=None)[0]
    offsets = np.linspace(-.4, .4, 5) * np.median(np.diff(t))

    def residual(v):
        dp, shift, duration, ingress, depth = v[:5]
        distance = abs((x - n * dp - shift)[:, None] + offsets)
        u = np.clip((duration / 2 - distance) / (duration * ingress), 0, 1)
        return (f - a @ v[5:] + depth * np.mean(u*u*(3 - 2*u), axis=1)) / s

    lim = .75 * d / max(abs(n).max(), 1)
    fit = least_squares(residual, [0, 0, 1.15*d, .18, max(.1, np.median((a @ beta - f)[abs(x) < d/2])), *beta],
                        bounds=([-lim, -.65*d, .5*d, .02, 0, *([-np.inf]*len(beta))],
                                [lim, .65*d, 2*d, .49, np.inf, *([np.inf]*len(beta))]),
                        loss='soft_l1', f_scale=1.6)
    if not fit.success or np.any(fit.active_mask[:3]):
        raise ValueError('Timing fit did not converge to an interior solution')
    dp, shift, duration = fit.x[:3]
    return p + dp, epoch - n0 * dp + shift, duration


def plot_candidate(path, t, y, series, options, p, d, t0):
    import matplotlib.pyplot as plt
    from scipy.stats import binned_statistic

    r, good = series
    ns = np.arange(int(np.ceil(-t0 / (p/2))), int(np.floor((t[-1] - t0) / (p/2))) + 1)
    ns = ns[:24]  # The table still reports all events for short-period candidates.
    fig, axs = plt.subplots(2 + int(np.ceil(len(ns) / 3)), 3, figsize=(13, 6 + len(ns)), layout='constrained')
    axs[0, 0].plot(t, y, ',', alpha=.6)
    axs[0, 0].plot(t[good], y[good]/(1 + r[good]), ',', alpha=.6)
    axs[0, 0].set_title('Raw flux and trend')
    axs[0, 1].plot(t[good], 1000*r[good], ',', alpha=.6)
    axs[0, 1].set_title('Detrended (ppt)')
    for knot, _, periods, power in options:
        axs[0, 2].plot(periods, power, label=f'{knot:.2g} d', alpha=.7)
    axs[0, 2].set_xscale('log')
    axs[0, 2].set_title('BLS depth S/N')
    axs[0, 2].legend()

    def panel(ax, x, label):
        w = min(3*d, p/4)
        m = good & (abs(x) < w)
        ax.plot(x[m], 1000*r[m], '.', ms=2, alpha=.3)
        edges = np.linspace(-w, w, 51)
        if m.any():
            med = binned_statistic(x[m], 1000*r[m], bins=edges, statistic='median').statistic
            ax.plot((edges[:-1] + edges[1:]) / 2, med, '.', ms=4)
        ax.axvspan(-d / 2, d / 2, alpha=.15)
        ax.set(xlim=(-w, w), title=label, xlabel='Time from center (d)')

    panel(axs[1, 0], phase_time(t, p, t0), 'Folded')
    panel(axs[1, 1], phase_time(t, p, t0 + p/2), 'Folded at half phase')
    axs[1, 2].set_axis_off()
    for ax, n in zip(axs[2:].flat, ns):
        panel(ax, t - (t0 + n*p/2), f'{"Transit" if n % 2 == 0 else "Half-period check"}: {t0+n*p/2:.3f} d')
    for ax in list(axs[2:].flat)[len(ns):]:
        ax.set_axis_off()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lightcurve', type=Path)
    parser.add_argument('--pmin', type=float, default=.30)
    parser.add_argument('--pmax', type=float, help='Default: half the observed baseline')
    parser.add_argument('--dmin', type=float, help='Shortest duration in days; default max(.025, 3 cadences)')
    parser.add_argument('--dmax', type=float, default=.22)
    parser.add_argument('--knots', type=float, nargs='+', help='Override the set of spline knot spacings in days')
    parser.add_argument('--select', type=float, help='After validation, select a reported candidate near this period')
    parser.add_argument('--plot', type=Path)
    parser.add_argument('--output', type=Path, help='Requires --select; writes one number rounded to 5 decimals')
    args = parser.parse_args()
    if args.select is not None and args.select <= 0:
        parser.error('Selected period must be positive')
    if args.output and args.select is None:
        parser.error('Review the candidate before writing. Use --select with --output.')
    t, y, e, offset = load_curve(args.lightcurve)
    cad = np.median(np.diff(t))
    pmax = args.pmax if args.pmax is not None else np.ptp(t) / 2
    dmin = args.dmin if args.dmin is not None else max(.025, 3 * cad)
    if not (0 < dmin <= args.dmax < pmax and 0 < args.pmin < pmax and 5*dmin < pmax):
        parser.error('Inconsistent duration and period ranges')
    freq, pow_ls = LombScargle(t, y, dy=e).autopower(minimum_frequency=2/t[-1],
                                                    maximum_frequency=max(2/t[-1], min(10, .25/cad)),
                                                    samples_per_peak=10)
    activity = 1 / freq[np.argmax(pow_ls)]
    knots = args.knots or np.unique(np.clip(activity * np.array([.10, .16, .25]), 3*dmin, max(.60, 3*dmin)))
    print(f'{len(t)} good cadences; {t[-1]:.3f} d baseline; cadence {cad:.6f} d; time offset {offset:.8f}')
    print(f'Strongest raw Lomb–Scargle period (variability diagnostic): {activity:.6f} d')
    series = []
    options = []
    candidates = []
    for knot in knots:
        if knot <= 0:
            parser.error('Knot spacings must be positive')
        try:
            r, ef, good = flatten(t, y, e, knot)
        except ValueError as exc:
            print(exc)
            continue
        rows, pp, power = search(t[good], r[good], ef[good], args.pmin, pmax, dmin, args.dmax)
        print(f'\nKnot spacing {knot:.3f} d; residual MAD sigma {1e3*scatter(r[good]):.2f} ppt')
        for rank, row in enumerate(rows[:6], start=1):
            p, d, t0, snr = row
            depths = list(event_depths(t[good], r[good], ef[good], p, d, t0))
            seen = sum(np.isfinite(s) for _, _, _, s in depths)
            positive = sum(z > 2*s for _, _, z, s in depths)
            print(f'  P={p:.6f}  T0(rel)={t0:.5f}  D={d:.4f}  S/N={snr:.1f}  supportive/covered events={positive}/{seen}')
            if positive >= 2:
                candidates.append((rank, len(series), row))
        series.append((r, ef, good))
        options.append((knot, rows, pp, power))
    if args.select is not None:
        candidates = [c for c in candidates if abs(c[2][0]-args.select)/args.select*t[-1] < c[2][1]]
    if not candidates:
        raise SystemExit('No matching candidate with two supportive events. Review bounds, activity model and coverage.')
    _, j, (p, d, t0, _) = consensus_candidate(candidates, t[-1])
    r, ef, good = series[j]
    print(f'\nCandidate near {p:.6f} d; inspect P and its aliases before accepting.')
    for label, per in [('P', p), ('P/2', p/2), ('2P', 2*p), ('2P alternate', 2*p)]:
        epoch = t0 if label != '2P alternate' else t0 + p
        dep = list(event_depths(t[good], r[good], ef[good], per, d, epoch))
        print(label, 'event depth in ppt (formal white-noise errors):',
              ', '.join(f'{epoch+n*per:.3f}d={z*1000:.2f}±{s*1000:.2f}' if np.isfinite(s)
                        else f'{epoch+n*per:.3f}d=uncovered' for n, _, z, s in dep))
    if args.plot:
        plot_candidate(args.plot, t, y, (r, good), options, p, d, t0)
    fits = []
    for degree in (2, 3):
        try:
            fit = refine(t, y, e, p, d, t0, degree)
            fits.append(fit)
            print(f'  Local degree-{degree} refined: P={fit[0]:.7f} d; T0={offset+fit[1]:.7f}; duration={fit[2]:.5f} d')
        except ValueError as exc:
            print(f'  Local degree-{degree} fit unavailable: {exc}')
    if args.output:
        if not fits:
            raise SystemExit('Could not refine the selected candidate; output not written.')
        args.output.write_text(f'{fits[0][0]:.5f}\n')


if __name__ == '__main__':
    main()
