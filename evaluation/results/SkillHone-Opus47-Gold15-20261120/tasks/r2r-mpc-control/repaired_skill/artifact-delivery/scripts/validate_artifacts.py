#!/usr/bin/env python3
"""Schema and self-consistency checks for the files a task asks you to deliver.

Reusable and instance-agnostic: every length, range and tolerance is an
argument. The point is to make "did I actually ship a valid artifact set?"
answerable in one command, instead of being discovered from a failing
evaluation after the session ended.

Nothing here knows any task's numbers. The caller builds a :class:`Checker`,
adds checks for the files it was asked to produce, and calls ``report()``.
``main``-level helpers cover the three shapes that recur in control tasks:

* a parameter file (scalars, vectors, matrices with required shapes),
* a time-series log (one dict of arrays per sample, spanning a duration),
* a metrics file (scalars compared against stated targets).

It also verifies that the emitted ``(A, B, Q, R, K)`` describe *one* LQR
problem, which is the cheapest way to catch a coordinate-scaling mistake
before it silently changes the controller you think you shipped.
"""

from __future__ import annotations

import json
import math
import os
import tempfile

import numpy as np


class Checker:
    """Collect pass/fail results, print them, and summarise at the end."""

    def __init__(self, verbose=True):
        self.verbose = verbose
        self.results = []

    def add(self, name, ok, detail=""):
        ok = bool(ok)
        self.results.append((name, ok, detail))
        if self.verbose:
            mark = "PASS" if ok else "FAIL"
            print(f"[{mark}] {name}" + (f"  ({detail})" if detail else ""))
        return ok

    def require(self, name, ok, detail=""):
        """Add a check and raise immediately if it fails."""
        if not self.add(name, ok, detail):
            raise AssertionError(f"{name} failed: {detail}")
        return True

    @property
    def ok(self):
        return all(ok for _, ok, _ in self.results)

    def report(self):
        bad = [n for n, ok, _ in self.results if not ok]
        print(f"\n{len(self.results) - len(bad)}/{len(self.results)} checks passed")
        if bad:
            print("failing checks: " + ", ".join(bad))
        return not bad

    def assert_ok(self):
        if not self.report():
            raise AssertionError("artifact validation failed")


# ---------------------------------------------------------------- primitives


def load_json(path):
    """Load a JSON file, with a check-shaped error when it is missing/broken."""
    if not os.path.isfile(path):
        raise AssertionError(f"required artifact missing: {path}")
    with open(path, "r") as f:
        return json.load(f)


def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def check_scalar(c, name, value, lo=None, hi=None, integer=False):
    ok = is_number(value) and math.isfinite(float(value))
    if integer:
        ok = ok and float(value).is_integer()
    if ok and lo is not None:
        ok = value >= lo
    if ok and hi is not None:
        ok = value <= hi
    bounds = []
    if lo is not None:
        bounds.append(f">= {lo}")
    if hi is not None:
        bounds.append(f"<= {hi}")
    want = ("int" if integer else "float") + (" " + " and ".join(bounds) if bounds else " (finite)")
    return c.add(name, ok, f"got {value!r}; expected {want}")


def check_vector(c, name, value, length=None, positive=False):
    try:
        arr = np.asarray(value, dtype=float).ravel()
    except (TypeError, ValueError):
        return c.add(name, False, "not a numeric array")
    ok = arr.size > 0 and np.all(np.isfinite(arr))
    if length is not None:
        ok = ok and arr.size == int(length)
    if positive:
        ok = ok and bool(np.all(arr > 0))
    return c.add(name, ok, f"len={arr.size}" + (f" (want {length})" if length else "")
                 + (" positive" if positive else ""))


def check_matrix(c, name, value, shape):
    try:
        arr = np.asarray(value, dtype=float)
    except (TypeError, ValueError):
        return c.add(name, False, "not a numeric matrix")
    ok = arr.shape == tuple(shape) and np.all(np.isfinite(arr))
    return c.add(name, ok, f"shape={arr.shape} (want {tuple(shape)})")


def check_contains(c, name, mapping, keys):
    missing = [k for k in keys if k not in mapping]
    return c.add(name, not missing, f"missing keys: {missing}" if missing else "")


def check_timeseries(c, name, entries, item_keys, lengths, min_span=0.0,
                     time_key="time", strictly_increasing=True):
    """Validate a list of per-sample dicts (a logged trajectory).

    ``item_keys`` maps each required field to ``"scalar"`` or ``"vector"``;
    ``lengths`` gives the required vector length per field. ``min_span`` is the
    minimum ``last - first`` time the artifact must cover.
    """
    if not isinstance(entries, list) or not entries:
        return c.add(name, False, "not a non-empty list of samples")

    problems = []
    for k in item_keys:
        missing = [i for i, e in enumerate(entries) if k not in e]
        if missing:
            problems.append(f"field {k!r} missing at samples {missing[:5]}")

    times = [e.get(time_key) for e in entries]
    if not all(is_number(t) for t in times):
        problems.append("non-numeric time values")
    else:
        span = float(times[-1]) - float(times[0])
        if span < float(min_span) - 1e-9:
            problems.append(f"span {span:.4g} < required {min_span}")
        if strictly_increasing and any(b <= a for a, b in zip(times, times[1:])):
            problems.append("time is not strictly increasing")

    for k, kind in item_keys.items():
        want = lengths.get(k)
        for i, e in enumerate(entries):
            v = e.get(k)
            arr = np.asarray(v, dtype=float).ravel() if v is not None else np.array([])
            if arr.size == 0 or not np.all(np.isfinite(arr)):
                problems.append(f"field {k!r} at sample {i} is empty/non-finite")
                break
            if kind == "scalar" and arr.size != 1:
                problems.append(f"field {k!r} at sample {i} is not scalar")
                break
            if kind == "vector" and want is not None and arr.size != int(want):
                problems.append(f"field {k!r} at sample {i} has len {arr.size}, want {want}")
                break

    return c.add(name, not problems, "; ".join(problems[:4]))


def check_targets(c, name, metrics, targets, prefix=""):
    """Compare metric values against stated bounds.

    ``targets`` maps a key to ``(bound, "lt"|"gt"|"le"|"ge")``.
    """
    problems = []
    for key, (bound, op) in targets.items():
        if key not in metrics or not is_number(metrics[key]):
            problems.append(f"{key} missing/non-numeric")
            continue
        v = float(metrics[key])
        ok = {"lt": v < bound, "le": v <= bound,
              "gt": v > bound, "ge": v >= bound}[op]
        if not ok:
            problems.append(f"{key}={v:.6g} violates {op} {bound}")
    return c.add(prefix + name, not problems, "; ".join(problems))


# ------------------------------------------------------- LQR self-consistency


def _dare(A, B, Q, R):
    try:
        from scipy.linalg import solve_discrete_are
        return solve_discrete_are(A, B, Q, R)
    except ImportError:  # pragma: no cover - only without scipy
        P = np.array(Q, dtype=float)
        for _ in range(200_000):
            K = np.linalg.solve(R + B.T @ P @ B, B.T @ P @ A)
            P_next = Q + A.T @ P @ (A - B @ K)
            if np.max(np.abs(P_next - P)) < 1e-12:
                return P_next
            P = P_next
        raise RuntimeError("Riccati iteration did not converge")


def gain_from_stabilising_P(A, B, R, P):
    return np.linalg.solve(R + B.T @ P @ B, B.T @ P @ A)


def lqr_consistency_error(A, B, Q, R, K):
    """Relative disagreement between an emitted ``K`` and the LQR gain for ``(A,B,Q,R)``.

    A small value means the five matrices describe one design. A large value
    almost always means the weights were mapped between coordinate systems in
    the wrong direction, or that ``K`` came from a different ``Q``/``R`` than
    the one written to the file.
    """
    A = np.asarray(A, dtype=float)
    B = np.asarray(B, dtype=float)
    Q = np.asarray(Q, dtype=float)
    R = np.asarray(R, dtype=float)
    K = np.asarray(K, dtype=float)
    P = _dare(A, B, Q, R)
    K_ref = gain_from_stabilising_P(A, B, R, P)
    denom = max(float(np.max(np.abs(K_ref))), 1e-12)
    return float(np.max(np.abs(K_ref - K)) / denom)


def check_lqr_bundle(c, name, A, B, Q, R, K, rtol=1e-6):
    A = np.asarray(A, dtype=float)
    B = np.asarray(B, dtype=float)
    Q = np.asarray(Q, dtype=float)
    R = np.asarray(R, dtype=float)
    K = np.asarray(K, dtype=float)

    radius = float(np.max(np.abs(np.linalg.eigvals(A - B @ K))))
    ok_stable = radius < 1.0
    c.add(f"{name}: closed loop stable", ok_stable,
          f"max|eig(A-BK)| = {radius:.6g} (want < 1)")

    try:
        err = lqr_consistency_error(A, B, Q, R, K)
        c.add(f"{name}: K matches (A,B,Q,R)", err <= rtol,
              f"rel diff {err:.3g} (tol {rtol:g})")
    except Exception as exc:  # solver failure is itself a finding
        c.add(f"{name}: K matches (A,B,Q,R)", False, f"solver failed: {exc}")

    return ok_stable


# ---------------------------------------------------------------- self-test


def _demo_bundle(nx=4, nu=2, n_steps=60, dt=0.01):
    """Build a self-consistent synthetic artifact set with arbitrary numbers."""
    rng = np.random.default_rng(0)
    A = np.eye(nx) + dt * np.array([[-0.5, 0.2, 0.0, 0.0],
                                    [0.1, -0.6, 0.1, 0.0],
                                    [0.0, 0.0, -0.4, 0.3],
                                    [0.0, 0.0, 0.0, -0.7]])
    B = dt * np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [0.5, 0.0]])
    Q = np.diag([10.0, 10.0, 1.0, 1.0])
    R = np.diag([0.5, 0.5])
    P = _dare(A, B, Q, R)
    K = gain_from_stabilising_P(A, B, R, P)

    ref = rng.normal(size=nx)
    data = []
    x = np.zeros(nx)
    for k in range(n_steps):
        x = A @ x + B @ (-K @ (x - ref)) + 1e-9 * rng.normal(size=nx)
        data.append({
            "time": round(k * dt, 10),
            "tensions": [float(v) for v in x[:nx // 2]],
            "velocities": [float(v) for v in x[nx // 2:]],
            "control_inputs": [float(v) for v in -K @ (x - ref)],
            "references": [float(v) for v in ref],
        })
    params = {
        "horizon_N": 9,
        "Q_diag": [float(v) for v in np.diag(Q)],
        "R_diag": [float(v) for v in np.diag(R)],
        "K_lqr": K.tolist(),
        "A_matrix": A.tolist(),
        "B_matrix": B.tolist(),
    }
    metrics = {"steady_state_error": 0.5, "settling_time": 1.0,
               "max_tension": 45.0, "min_tension": 18.0}
    return params, {"phase": "control", "data": data}, metrics


def validate_demo(params, log, metrics, nx, nu, min_span, targets, c=None):
    """Run the full check set against an in-memory bundle."""
    c = Checker() if c is None else c
    check_contains(c, "params: required keys", params,
                   ["horizon_N", "Q_diag", "R_diag", "K_lqr",
                    "A_matrix", "B_matrix"])
    check_scalar(c, "params: horizon in range", params.get("horizon_N"),
                 lo=3, hi=30, integer=True)
    check_vector(c, "params: Q_diag", params.get("Q_diag"), nx, positive=True)
    check_vector(c, "params: R_diag", params.get("R_diag"), nu, positive=True)
    check_matrix(c, "params: K_lqr", params.get("K_lqr"), (nu, nx))
    check_matrix(c, "params: A_matrix", params.get("A_matrix"), (nx, nx))
    check_matrix(c, "params: B_matrix", params.get("B_matrix"), (nx, nu))

    if c.ok:
        check_lqr_bundle(c, "params", params["A_matrix"], params["B_matrix"],
                         np.diag(params["Q_diag"]), np.diag(params["R_diag"]),
                         params["K_lqr"])

    check_contains(c, "log: phase", log, ["phase", "data"])
    c.add("log: phase == control", log.get("phase") == "control",
          repr(log.get("phase")))
    check_timeseries(c, "log: samples", log.get("data", []),
                     item_keys={"tensions": "vector", "velocities": "vector",
                                "control_inputs": "vector",
                                "references": "vector"},
                     lengths={"tensions": nx // 2, "velocities": nx // 2,
                              "control_inputs": nu, "references": nx},
                     min_span=min_span)

    check_contains(c, "metrics: required keys", metrics, list(targets))
    check_targets(c, "metrics: targets", metrics, targets)
    check_scalar(c, "metrics: settling time finite", metrics.get("settling_time"),
                 lo=0.0)
    return c


if __name__ == "__main__":
    nx, nu, dt = 4, 2, 0.01
    params, log, metrics = _demo_bundle(nx, nu)
    targets = {"steady_state_error": (2.0, "lt"), "settling_time": (4.0, "lt"),
               "max_tension": (50.0, "lt"), "min_tension": (5.0, "gt")}

    # 1. A well-formed, self-consistent bundle passes.
    with tempfile.TemporaryDirectory() as d:
        for name, obj in (("controller_params.json", params),
                          ("control_log.json", log), ("metrics.json", metrics)):
            with open(os.path.join(d, name), "w") as f:
                json.dump(obj, f)
        for name in ("controller_params.json", "control_log.json", "metrics.json"):
            load_json(os.path.join(d, name))

    good = validate_demo(params, log, metrics, nx, nu,
                         min_span=0.5, targets=targets)
    assert good.ok, good.report()

    # 2. Missing file is caught, not silently ignored.
    try:
        load_json(os.path.join(tempfile.gettempdir(), "does_not_exist.json"))
        raise SystemExit("missing file should raise")
    except AssertionError as exc:
        assert "missing" in str(exc)

    # 3. Every individual corruption must be caught.
    bad_cases = {}

    p = json.loads(json.dumps(params)); p["Q_diag"][0] = 0.0
    bad_cases["zero weight"] = (p, log, metrics)
    p = json.loads(json.dumps(params)); p["horizon_N"] = 2
    bad_cases["horizon out of range"] = (p, log, metrics)
    p = json.loads(json.dumps(params)); p["K_lqr"][0][0] *= -1.0
    bad_cases["wrong gain sign"] = (p, log, metrics)
    p = json.loads(json.dumps(params)); p["A_matrix"][0][1] *= 2.0
    bad_cases["A inconsistent with K"] = (p, log, metrics)

    lo = json.loads(json.dumps(log))
    lo["data"] = lo["data"][:5]
    bad_cases["log too short"] = (params, lo, metrics)
    lo = json.loads(json.dumps(log))
    lo["data"][3]["references"] = lo["data"][3]["references"][:2]
    bad_cases["wrong reference length"] = (params, lo, metrics)
    lo = json.loads(json.dumps(log))
    lo["phase"] = "settle"
    bad_cases["wrong phase"] = (params, lo, metrics)

    bad_cases["metric over target"] = (
        params, log, dict(metrics, steady_state_error=3.0))

    for label, (pp, ll, mm) in bad_cases.items():
        c = validate_demo(pp, ll, mm, nx, nu, min_span=0.5, targets=targets,
                          c=Checker(verbose=False))
        assert not c.ok, f"corruption not caught: {label}"

    print(f"caught {len(bad_cases)} deliberate corruptions")
    print("OK")
