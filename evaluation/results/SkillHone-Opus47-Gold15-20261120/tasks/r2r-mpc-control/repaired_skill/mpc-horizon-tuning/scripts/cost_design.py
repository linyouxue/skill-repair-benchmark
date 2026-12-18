#!/usr/bin/env python3
"""Helpers for scaling LQR/MPC weights, quantifying measurement-noise gain,
and computing the metrics a controller is judged on.

Reusable and instance-agnostic: all scales, bands and windows come from
arguments. Three things this module makes explicit that ad-hoc tuning hides:

1. Whether a ``Q`` diagonal is dominated by unit choice rather than intent.
2. How much actuator noise the resulting gain injects, compared to the
   nominal control effort -- and when that noise is already small enough to
   stop tuning.
3. What "steady-state error" and "settling time" mean, computed the same way
   every time, so the number you report is the number your log supports.
"""

from __future__ import annotations

import numpy as np

# Above this ratio between the largest and smallest weight *across state
# groups*, the design is being set by units rather than by intent.
DEFAULT_DYNAMIC_RANGE_LIMIT = 1e4


def scaled_diag(scale, ref, floor=1e-12):
    """Per-state weight ``scale / ref**2``, guarded against tiny references."""
    ref = np.asarray(ref, dtype=float)
    if np.any(np.abs(ref) <= 0.0) and floor <= 0.0:
        raise ValueError("floor must be positive to handle zero references")
    return float(scale) / np.maximum(ref ** 2, floor)


def build_q(weights_by_group):
    """Concatenate per-group weight vectors into the full ``Q`` matrix."""
    diag = np.concatenate([np.asarray(w, dtype=float) for w in weights_by_group])
    if np.any(diag <= 0):
        raise ValueError("every Q entry must be strictly positive")
    return np.diag(diag)


def build_r(weights):
    """Diagonal ``R`` from a scalar or per-input vector."""
    w = np.atleast_1d(np.asarray(weights, dtype=float))
    if np.any(w <= 0):
        raise ValueError("every R entry must be strictly positive")
    return np.diag(w)


def dynamic_range(groups):
    """Max/min ratio across all weights, ignoring none (fails on non-positive)."""
    flat = np.concatenate([np.asarray(g, dtype=float) for g in groups])
    if np.any(flat <= 0):
        raise ValueError("weights must be positive")
    return float(flat.max() / flat.min())


def check_weight_balance(groups, limit=DEFAULT_DYNAMIC_RANGE_LIMIT, warn=True):
    """Report whether any state group dominates purely through scaling."""
    dr = dynamic_range(groups)
    if warn and dr > limit:
        print(f"[warning] weight dynamic range {dr:.1e} > {limit:.0e}; "
              "the design is set by units, not intent")
    return dr


def noise_injection(K, sigma_meas):
    """Per-input std of control contribution from state measurement noise.

    ``sigma_meas`` is a scalar or a per-state vector of measurement std.
    """
    K = np.atleast_2d(np.asarray(K, dtype=float))
    s = np.broadcast_to(np.asarray(sigma_meas, dtype=float), (K.shape[1],))
    return np.sqrt(np.sum((K * s[None, :]) ** 2, axis=1))


def check_noise_headroom(K, sigma_meas, u_nominal, fraction=0.5, warn=True):
    """Assert injected control noise stays a modest fraction of nominal effort."""
    inj = noise_injection(K, sigma_meas)
    u_nom = np.maximum(np.abs(np.asarray(u_nominal, dtype=float)), 1e-12)
    ratio = inj / u_nom
    worst = float(np.max(ratio))
    if warn:
        print("control noise / nominal:", np.round(ratio, 3))
    return worst, worst <= fraction


def lowpass_group(prev, measurement, indices, alpha):
    """First-order low-pass on a *group* of measurements only.

    ``v_f[k] <- alpha * v_f[k] + (1 - alpha) * v[k]`` for ``k`` in ``indices``;
    the other entries are passed through untouched. ``alpha = 1`` is a
    pass-through, ``alpha -> 0`` is heavy smoothing. Filtering trades phase lag
    for noise, so re-check settling after enabling it.

    ``prev`` is the previous filtered vector (``None`` on the first call), which
    keeps the helper stateless and easy to test.
    """
    m = np.asarray(measurement, dtype=float).ravel()
    idx = np.asarray(indices, dtype=int).ravel()
    if not 0.0 <= alpha <= 1.0:
        raise ValueError("alpha must be in [0, 1]")
    out = m.copy()
    if prev is None or alpha >= 1.0:
        return out
    prev = np.asarray(prev, dtype=float).ravel()
    if prev.size != m.size:
        raise ValueError(f"prev {prev.size} and measurement {m.size} differ")
    out[idx] = alpha * prev[idx] + (1.0 - alpha) * m[idx]
    return out


def stop_tuning_for_noise(measured_jitter, target_error, factor=3.0):
    """Decide whether noise is already harmless *relative to the requirement*.

    ``measured_jitter`` is the closed-loop excursion actually observed in a
    diagnostic run (any consistent measure: std or peak-to-peak); ``target_error``
    is the bound the task puts on the same quantity. When the jitter is well
    inside the bound, further noise work cannot change pass/fail and only spends
    time. Returns ``True`` when it is time to stop.

    The comparison is deliberately against the requirement, not against zero:
    "the state is noisy" is a diagnostic observation, not a failure.
    """
    jitter = float(np.max(np.asarray(measured_jitter, dtype=float)))
    target = float(target_error)
    if target <= 0:
        raise ValueError("target_error must be positive")
    comfortable = jitter * factor <= target
    print(f"measured jitter {jitter:.4g} vs target {target:.4g}: "
          + ("comfortably inside -- stop tuning for noise"
             if comfortable else "not yet inside -- worth reducing"))
    return comfortable


# ------------------------------------------------------------------- metrics
#
# Compute these once, in one place, from the log you are going to ship. Two
# definitions that repeatedly cause confusion:
#
# * steady-state error: mean |error| over a tail window, per channel, then
#   averaged (or maxed) across channels -- state which, and against which
#   reference (usually the configured setpoint, not the log's own last sample).
# * settling time: the first time after which *every* channel stays inside a
#   band for the rest of the log. If a channel never does, the answer is
#   infinity, not the end of the log.


def tail_mean_error(signals, references, tail_fraction=0.2, reduce="mean"):
    """Per-channel mean error over the last ``tail_fraction`` of the log.

    ``signals`` and ``references`` are ``(n_samples, n_channels)``. ``reduce``
    is ``"mean"``, ``"max"`` or ``"none"`` (return the per-channel vector).
    """
    y = np.atleast_2d(np.asarray(signals, dtype=float))
    r = np.atleast_2d(np.asarray(references, dtype=float))
    if y.shape != r.shape:
        raise ValueError(f"signals {y.shape} and references {r.shape} differ")
    n_tail = max(1, int(round(tail_fraction * y.shape[0])))
    per_channel = np.mean(y[-n_tail:] - r[-n_tail:], axis=0)
    per_channel_abs = np.abs(per_channel)
    if reduce == "none":
        return per_channel
    if reduce == "mean":
        return float(np.mean(per_channel_abs))
    if reduce == "max":
        return float(np.max(per_channel_abs))
    raise ValueError("reduce must be 'mean', 'max' or 'none'")


def settling_time(times, signals, references, band, t_start=None):
    """First time after which every channel stays within ``band``.

    ``band`` is a scalar or a per-channel vector of absolute tolerances.
    Returns ``(t_settle, per_channel_times)``. A channel that never settles
    gets ``inf``; the scalar result is the max over channels. ``t_start``
    defaults to the first sample (pass the end of the manoeuvre to measure
    settling after a step rather than from the start).
    """
    t = np.asarray(times, dtype=float).ravel()
    y = np.atleast_2d(np.asarray(signals, dtype=float))
    r = np.atleast_2d(np.asarray(references, dtype=float))
    if y.shape != r.shape:
        raise ValueError(f"signals {y.shape} and references {r.shape} differ")
    if y.shape[0] != t.size:
        raise ValueError(f"signals {y.shape} and times {t.size} differ")
    b = np.broadcast_to(np.asarray(band, dtype=float).ravel(), (y.shape[1],))
    if np.any(b <= 0):
        raise ValueError("band entries must be positive")

    inside = np.abs(y - r) <= b[None, :]
    if t_start is not None:
        if float(t_start) >= float(t[-1]):
            raise ValueError("t_start is at or past the last sample; no "
                             "samples exist to measure settling on")
        inside = inside & (t[:, None] >= float(t_start))
        # Samples before t_start cannot settle anything; treat them as inside
        # so that the search starts at the first eligible sample.
        inside[t < float(t_start)] = True

    per_channel = np.full(y.shape[1], np.inf)
    for ch in range(y.shape[1]):
        outside = np.flatnonzero(~inside[:, ch])
        if outside.size == 0:
            first = 0
        else:
            first = outside[-1] + 1
        if first < t.size:
            per_channel[ch] = float(t[first])
    return float(np.max(per_channel)), per_channel


def excursion(signals):
    """``(min, max)`` over a ``(n_samples, n_channels)`` signal log."""
    y = np.atleast_2d(np.asarray(signals, dtype=float))
    return float(np.min(y)), float(np.max(y))


def scenario_table(plant_step, evaluate, scenarios, horizon_fixed=None):
    """Run several named parameter sets and tabulate the resulting metrics.

    ``plant_step(x, u)`` advances the plant; ``evaluate(log)`` returns a dict of
    metrics for one run. Kept generic so the same harness serves any scenario
    list -- the point is to compare, not to hard-code a winning configuration.
    """
    rows = []
    for name, params in scenarios.items():
        log = evaluate(plant_step, params)
        rows.append((name, log))
        print(f"{name:<28} {log}")
    return rows


def safe_band_ratio(sigma, ref, pct):
    """Noise std expressed in units of a fractional settling band.

    Returns ``sigma / (pct * ref)`` per state. A value >= 1 means a "remain
    inside the fractional band forever" criterion is not achievable by tuning.
    """
    band = float(pct) * np.abs(np.asarray(ref, dtype=float))
    band = np.maximum(band, 1e-30)
    return float(sigma) / band


if __name__ == "__main__":
    # Self-test with arbitrary numbers; asserts only relative behaviour.
    # Scales typical of a web line: tensions of order 10-100 N, velocities of
    # order 1e-2 m/s. These are illustrative units, not any task's setpoints.
    T_ref = np.array([20.0, 40.0, 60.0])
    v_ref = np.array([1e-2, 1e-2, 1e-2])

    q_t = scaled_diag(100.0, T_ref)
    q_v_naive = scaled_diag(0.1, v_ref)          # the inflated form
    q_v_abs = np.full(3, 1e-4)                   # the sane form

    dr_naive = dynamic_range([q_t, q_v_naive])
    dr_abs = dynamic_range([q_t, q_v_abs])
    print(f"dynamic range (1/v_ref^2 form): {dr_naive:.1e}")
    print(f"dynamic range (absolute form) : {dr_abs:.1e}")
    # The naive form puts the velocity block ~5 orders above the tension block;
    # with a larger weight constant it grows by exactly that factor.
    assert dr_naive > 1e4, "v-ref normalization should inflate the range"
    q_v_bigger = scaled_diag(1.0, v_ref)
    assert dynamic_range([q_t, q_v_bigger]) > 1e5
    assert dr_naive > dr_abs, "absolute weighting must be tighter than naive"

    K = np.array([[0.5, -0.3, 0.1, 400.0, -250.0, 100.0]])
    sigma = np.array([0.01, 0.01, 0.01, 0.01, 0.01, 0.01])
    inj = noise_injection(K, sigma)
    print("injected control std:", np.round(inj, 3))
    assert inj[0] > 1.0, "large velocity gains should inject large control noise"

    worst, ok = check_noise_headroom(K, sigma, u_nominal=np.array([2.0]))
    assert not ok, "this gain should be flagged as noise-dominated"

    worst2, ok2 = check_noise_headroom(K * 0.05, sigma, u_nominal=np.array([2.0]))
    assert ok2, "scaled-down gain should pass"

    r = safe_band_ratio(0.01, v_ref, 0.02)
    print("noise vs 2% band ratio:", np.round(r, 1))
    assert np.all(r > 1.0), "small-signal state noise exceeds a fractional band"

    # ---- metric definitions ------------------------------------------------
    dt = 0.01
    t = np.arange(0.0, 5.0 + dt / 2, dt)
    target = np.array([10.0, 20.0])
    # Two channels: ch0 settles by ~0.8 s, ch1 by ~1.6 s; both have a small
    # steady offset afterwards.
    y = np.empty((t.size, 2))
    y[:, 0] = target[0] + 5.0 * np.exp(-t / 0.2) + 0.05
    y[:, 1] = target[1] - 4.0 * np.exp(-t / 0.4) - 0.10
    ref = np.tile(target, (t.size, 1))

    ts, per_ch = settling_time(t, y, ref, band=0.25)
    print(f"settling time {ts:.2f}s (per channel {np.round(per_ch, 2)})")
    assert 0.7 < ts < 2.2, ts
    assert per_ch[0] < per_ch[1]

    # Never-settling channel returns infinity, not the end of the log.
    y_bad = y.copy()
    y_bad[:, 1] = target[1] + 1.0 * np.sin(40 * t)
    ts_bad, per_bad = settling_time(t, y_bad, ref, band=0.25)
    assert np.isinf(ts_bad) and np.isinf(per_bad[1]), (ts_bad, per_bad)

    # t_start lets a post-manoeuvre window be measured on its own.
    ts_late, _ = settling_time(t, y, ref, band=0.25, t_start=3.0)
    assert ts_late < 3.1, ts_late

    # Steady-state error over the tail sees the offset, not the transient.
    sse = tail_mean_error(y, ref, tail_fraction=0.2, reduce="mean")
    sse_max = tail_mean_error(y, ref, tail_fraction=0.2, reduce="max")
    per = tail_mean_error(y, ref, tail_fraction=0.2, reduce="none")
    print(f"tail error: mean {sse:.3f}, max {sse_max:.3f}, per {np.round(per, 3)}")
    assert 0.05 < sse < 0.12 and sse_max < 0.11
    assert np.allclose(np.abs(per), [0.05, 0.10], atol=1e-3)

    lo, hi = excursion(np.array([[0.0, 5.0], [2.0, 4.0]]))
    assert (lo, hi) == (0.0, 5.0)

    # ---- measurement filtering --------------------------------------------
    rng = np.random.default_rng(0)
    clean = np.array([1.0, 2.0])
    noisy = clean + rng.normal(scale=0.1, size=10_000 * 2).reshape(-1, 2)
    filtered = None
    hist = []
    for sample in noisy:
        filtered = lowpass_group(filtered, sample, indices=[1], alpha=0.9)
        hist.append(filtered.copy())
    hist = np.array(hist)
    print(f"noise std: raw {noisy[:, 1].std():.4f}, "
          f"filtered {hist[2000:, 1].std():.4f}")
    assert hist[2000:, 1].std() < 0.5 * noisy[:, 1].std()
    # The unfiltered entry is passed through exactly.
    assert np.allclose(hist[:, 0], noisy[:, 0])
    assert np.allclose(lowpass_group(clean, clean, [0, 1], alpha=1.0), clean)
    try:
        lowpass_group(clean, np.zeros(3), [0], 0.5)
        raise SystemExit("mismatched length should raise")
    except ValueError:
        pass

    # ---- stopping rule -----------------------------------------------------
    quiet = stop_tuning_for_noise(measured_jitter=0.05, target_error=2.0)
    loud = stop_tuning_for_noise(measured_jitter=1.5, target_error=2.0)
    print(f"stop when jitter is 0.05 vs 2.0: {quiet}; 1.5 vs 2.0: {loud}")
    assert quiet and not loud

    print("OK")
