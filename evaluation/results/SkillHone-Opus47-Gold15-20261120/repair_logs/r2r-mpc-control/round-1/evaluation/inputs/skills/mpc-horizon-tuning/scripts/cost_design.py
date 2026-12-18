#!/usr/bin/env python3
"""Helpers for scaling LQR/MPC weights and quantifying measurement-noise gain.

Reusable and instance-agnostic. All scales come from arguments.

Two things this module makes explicit that ad-hoc tuning hides:

1. Whether a ``Q`` diagonal is dominated by unit choice rather than intent.
2. How much actuator noise the resulting gain injects, compared to the
   nominal control effort.
"""

from __future__ import annotations

import numpy as np

# Above this ratio between the largest and smallest weight *across state
# groups*, the design is being set by units rather than by intent.
DEFAULT_DYNAMIC_RANGE_LIMIT = 1e4


def scaled_diag(scale, ref, floor=1e-12):
    """Per-state weight ``scale / ref**2``, guarded against tiny references.

    ``ref`` is the operating-point magnitude of the state (its natural unit).
    """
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
    print("OK")
