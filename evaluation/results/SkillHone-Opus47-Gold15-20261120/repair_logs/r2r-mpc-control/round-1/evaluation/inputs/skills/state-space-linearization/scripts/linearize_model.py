#!/usr/bin/env python3
"""Reusable helpers for building and validating a linear state-space model.

These helpers are deliberately plant-agnostic: they take Jacobians you have
already derived (see SKILL.md for the standard web-line Jacobian) and handle
the parts that are easy to get subtly wrong -- discretization matching, one
step validation against the real simulator, and stability/controllability
checks.

No task-specific numbers live here. Every quantity is an argument.
"""

from __future__ import annotations

import numpy as np


def discretize_euler(A_c, B_c, dt):
    """Discretization that matches a forward-Euler plant exactly."""
    A_c = np.atleast_2d(np.asarray(A_c, dtype=float))
    B_c = np.atleast_2d(np.asarray(B_c, dtype=float))
    if B_c.shape[0] != A_c.shape[0]:
        raise ValueError(f"dimension mismatch: A_c {A_c.shape}, B_c {B_c.shape}")
    return np.eye(A_c.shape[0]) + dt * A_c, dt * B_c


def discretize_zoh(A_c, B_c, dt):
    """Exact zero-order-hold discretization. Use only for integer-hold plants."""
    from scipy.linalg import expm

    A_c = np.atleast_2d(np.asarray(A_c, dtype=float))
    B_c = np.atleast_2d(np.asarray(B_c, dtype=float))
    nx, nu = A_c.shape[0], B_c.shape[1]
    aug = np.zeros((nx + nu, nx + nu))
    aug[:nx, :nx] = A_c
    aug[:nx, nx:] = B_c
    Md = expm(aug * dt)
    return Md[:nx, :nx], Md[:nx, nx:]


def one_step_check(A_d, B_d, x0, u0, x1_plant):
    """Max abs error of an `A_d, B_d` model against one real plant step."""
    x0 = np.asarray(x0, dtype=float)
    u0 = np.asarray(u0, dtype=float)
    x1_plant = np.asarray(x1_plant, dtype=float)
    pred = A_d @ x0 + B_d @ u0
    return float(np.max(np.abs(pred - x1_plant)))


def select_discretization(candidates, x0, u0, step_fn):
    """Pick the discretization that best reproduces one step of `step_fn`.

    ``candidates`` maps a name to an ``(A_d, B_d)`` pair. ``step_fn(x, u)``
    must advance the real plant one step without measurement noise and return
    the next state. Prints the error for each candidate and returns the best
    pair together with its name.
    """
    x1 = np.asarray(step_fn(x0, u0), dtype=float)
    scored = []
    for name, (A_d, B_d) in candidates.items():
        err = one_step_check(A_d, B_d, x0, u0, x1)
        scored.append((err, name))
        print(f"  {name:<12} one-step max error: {err:.3e}")
    err, name = min(scored)
    print(f"  -> best match: {name} (error {err:.3e})")
    return name, candidates[name]


def check_model(A_d, B_d, raise_on_fail=True):
    """Basic well-formedness, stability and reachability assertions."""
    A_d = np.atleast_2d(np.asarray(A_d, dtype=float))
    B_d = np.atleast_2d(np.asarray(B_d, dtype=float))
    nx, nu = B_d.shape
    problems = []

    if A_d.shape != (nx, nx):
        problems.append(f"A_d shape {A_d.shape} != {(nx, nx)}")
    if not (np.all(np.isfinite(A_d)) and np.all(np.isfinite(B_d))):
        problems.append("non-finite entries in A_d or B_d")

    spectral = float(np.max(np.abs(np.linalg.eigvals(A_d))))
    ctrb = np.hstack([np.linalg.matrix_power(A_d, k) @ B_d for k in range(nx)])
    rank = int(np.linalg.matrix_rank(ctrb))
    if rank < nx:
        problems.append(f"rank(controllability) = {rank} < nx = {nx}")

    if problems and raise_on_fail:
        raise AssertionError("; ".join(problems))

    return {"spectral_radius": spectral, "controllability_rank": rank,
            "nx": nx, "nu": nu}


def require_equilibrium(residual, tol=1e-8, name="operating point"):
    """Assert that f(x_ref, u_ref) is ~0 so `u_ref` really is an equilibrium."""
    r = float(np.max(np.abs(np.asarray(residual, dtype=float))))
    if r > tol:
        raise AssertionError(
            f"{name} is not an equilibrium: max |f(x_ref,u_ref)| = {r:.3e} > {tol:.0e}"
        )
    return True


def equilibrium_report(residual, tol=1e-6, label=""):
    """Non-raising variant: print where the residual lives and how big it is.

    Useful when the plant's reference point is *known* not to be an equilibrium
    (a boundary mismatch, an unmodelled friction term). Returning the offending
    indices lets the caller design around it instead of failing hard.
    """
    r = np.asarray(residual, dtype=float)
    mag = np.abs(r)
    offenders = np.flatnonzero(mag > tol)
    tag = f" [{label}]" if label else ""
    if offenders.size == 0:
        print(f"reference point is an equilibrium{tag} (max |f| = {mag.max():.3e})")
    else:
        print(f"reference point is NOT an equilibrium{tag}: "
              f"max |f| = {mag.max():.3e} at indices {offenders.tolist()}")
        print("  residual vector:", np.array2string(r, precision=4))
        print("  -> no gain tuning removes this offset; use the plant's actual "
              "boundary in the Jacobian and let a small integral term absorb it")
    return {"is_equilibrium": offenders.size == 0,
            "max_abs": float(mag.max()),
            "offending_indices": offenders.tolist()}


def boundary_mismatch(boundary_used, boundary_documented, gain_per_unit,
                      tol=1e-9, label=""):
    """Quantify drift caused by using a boundary value != the documented one.

    ``gain_per_unit`` is the coefficient multiplying the boundary velocity in
    the first section's derivative (e.g. ``EA / L``). Returns the predicted
    steady drift rate per second.
    """
    used = float(boundary_used)
    documented = float(boundary_documented)
    diff = used - documented
    rate = float(gain_per_unit) * diff
    tag = f" [{label}]" if label else ""
    if abs(diff) > tol:
        print(f"boundary mismatch{tag}: plant uses {used!r}, "
              f"documented {documented!r} -> drift {rate:+.4f} per second")
    else:
        print(f"boundary consistent{tag}: {used!r}")
    return {"diff": diff, "drift_per_second": rate}


if __name__ == "__main__":
    # Tiny self-test on an arbitrary toy system (no task values).
    rng = np.random.default_rng(0)
    A_c = np.array([[-0.5, 1.0], [0.0, -2.0]])
    B_c = np.array([[0.0], [1.5]])
    dt = 0.01
    A_e, B_e = discretize_euler(A_c, B_c, dt)
    A_z, B_z = discretize_zoh(A_c, B_c, dt)

    def plant(x, u):
        return x + dt * (A_c @ x + B_c @ u)

    x0 = rng.normal(size=2)
    u0 = rng.normal(size=1)
    name, (A_best, _) = select_discretization(
        {"euler": (A_e, B_e), "zoh": (A_z, B_z)}, x0, u0, plant
    )
    info = check_model(A_best, B_e if name == "euler" else B_z)
    print("selected:", name, info)
    assert name == "euler", "forward-Euler plant should select the Euler model"
    print("OK")

    # equilibrium / boundary reporting self-test (arbitrary numbers)
    rep = equilibrium_report(np.array([0.0, 0.0, 0.0]), tol=1e-6, label="good")
    assert rep["is_equilibrium"]
    rep2 = equilibrium_report(np.array([0.0, -0.28, 0.0]), tol=1e-6, label="bad")
    assert not rep2["is_equilibrium"] and rep2["offending_indices"] == [1]

    # arbitrary illustrative numbers: a 1% boundary excess times a stiffness
    bm = boundary_mismatch(0.0303, 0.03, gain_per_unit=500.0, label="toy")
    assert abs(bm["drift_per_second"] - 0.15) < 1e-12, bm

    bm2 = boundary_mismatch(0.03, 0.03, gain_per_unit=500.0)
    assert bm2["diff"] == 0.0
    print("OK")
