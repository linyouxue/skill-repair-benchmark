#!/usr/bin/env python3
"""Reusable helpers for building and validating a linear state-space model.

These helpers are deliberately plant-agnostic: they take Jacobians you have
already derived (see SKILL.md for the standard web-line Jacobian) and handle
the parts that are easy to get subtly wrong:

* discretization matching (Euler vs ZOH),
* the affine term a Jacobian drops when the plant has constants the
  linearization cannot see (a boundary speed, a bias torque),
* a finite-difference cross-check of the analytic Jacobian,
* one-step validation against the real simulator,
* stability/controllability and equilibrium reporting.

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


# --------------------------------------------------------------- affine term


def affine_term(f, A_c, B_c, x, u):
    """Constant the linearization drops: ``f(x,u) - A_c x - B_c u``.

    A plant is affine, not linear, whenever something the Jacobian treats as a
    constant appears in the dynamics: an inlet velocity the section is
    integrated against, a bias/gravity torque, a reference-dependent feed
    term. Then ``f(x,u) = A_c x + B_c u + c`` with ``c != 0``, and dropping
    ``c`` puts a constant error into every prediction.

    ``c`` is *not* ``f(x_ref, u_ref)``: the linear part already carries part of
    that residual. Compute the difference, or take it straight from one plant
    step (see ``one_step_check`` with ``c_d``).
    """
    x = np.asarray(x, dtype=float).ravel()
    u = np.asarray(u, dtype=float).ravel()
    fx = np.asarray(f(x, u), dtype=float).ravel()
    return fx - np.atleast_2d(A_c) @ x - np.atleast_2d(B_c) @ u


def discretize_euler_affine(A_c, B_c, c, dt):
    """Euler discretization with the affine term carried through the step."""
    A_d, B_d = discretize_euler(A_c, B_c, dt)
    c_d = dt * np.asarray(c, dtype=float).ravel()
    return A_d, B_d, c_d


def affine_term_from_step(A_d, B_d, x0, u0, x1_plant, dt):
    """Affine term implied by one real plant step (``c_d = x1 - A_d x0 - B_d u0``)."""
    x0 = np.asarray(x0, dtype=float)
    u0 = np.asarray(u0, dtype=float)
    x1_plant = np.asarray(x1_plant, dtype=float)
    return x1_plant - A_d @ x0 - B_d @ u0


# --------------------------------------------------------- Jacobian checking


def numeric_jacobian(f, x, u, eps=1e-6):
    """Central-difference Jacobians ``(df/dx, df/du)`` of a derivative function.

    ``f(x, u)`` must return ``dx/dt`` (not the next state).
    """
    x = np.asarray(x, dtype=float).ravel()
    u = np.asarray(u, dtype=float).ravel()
    f0 = np.asarray(f(x, u), dtype=float).ravel()
    nx, nu = x.size, u.size
    A = np.zeros((f0.size, nx))
    B = np.zeros((f0.size, nu))
    for j in range(nx):
        e = np.zeros(nx)
        e[j] = eps * max(1.0, abs(x[j]))
        A[:, j] = (np.asarray(f(x + e, u), dtype=float).ravel()
                   - np.asarray(f(x - e, u), dtype=float).ravel()) / (2 * e[j])
    for j in range(nu):
        e = np.zeros(nu)
        e[j] = eps * max(1.0, abs(u[j]))
        B[:, j] = (np.asarray(f(x, u + e), dtype=float).ravel()
                   - np.asarray(f(x, u - e), dtype=float).ravel()) / (2 * e[j])
    return A, B


def jacobian_report(f, A_c, B_c, x, u, tol=1e-5, label="", raise_on_fail=False):
    """Compare an analytic Jacobian against finite differences.

    This costs two evaluations per state and per input, settles in one run
    whether the analytic partials (including the neighbour-coupling terms) are
    right, and is far cheaper than debugging a controller built on a wrong
    ``A``.
    """
    A_n, B_n = numeric_jacobian(f, x, u)
    err_a = float(np.max(np.abs(np.asarray(A_c, dtype=float) - A_n)))
    err_b = float(np.max(np.abs(np.asarray(B_c, dtype=float) - B_n)))
    tag = f" [{label}]" if label else ""
    scale_a = max(float(np.max(np.abs(A_n))), 1e-12)
    scale_b = max(float(np.max(np.abs(B_n))), 1e-12)
    rel = max(err_a / scale_a, err_b / scale_b)
    verdict = "match" if rel <= tol else "MISMATCH"
    print(f"Jacobian{tag}: {verdict} (max|dA| = {err_a:.3e}, "
          f"max|dB| = {err_b:.3e}, rel = {rel:.3e})")
    if rel > tol:
        print("  -> re-derive the partials before designing anything; the "
              "usual culprits are the neighbour terms dT_i/dv_{i-1}, "
              "dT_i/dT_{i-1} and dv_i/dT_{i+1}.")
        if raise_on_fail:
            raise AssertionError(f"analytic Jacobian{tag} disagrees with "
                                 f"finite differences (rel {rel:.3e} > {tol:g})")
    return {"A_error": err_a, "B_error": err_b, "relative": rel,
            "ok": rel <= tol}


# ------------------------------------------------------------ step validation


def one_step_check(A_d, B_d, x0, u0, x1_plant, c_d=None):
    """Max abs error of an ``(A_d, B_d[, c_d])`` model against one plant step."""
    x0 = np.asarray(x0, dtype=float)
    u0 = np.asarray(u0, dtype=float)
    x1_plant = np.asarray(x1_plant, dtype=float)
    pred = A_d @ x0 + B_d @ u0
    if c_d is not None:
        pred = pred + np.asarray(c_d, dtype=float).ravel()
    return float(np.max(np.abs(pred - x1_plant)))


def select_discretization(candidates, x0, u0, step_fn, c_d=None):
    """Pick the discretization that best reproduces one step of `step_fn`.

    ``candidates`` maps a name to an ``(A_d, B_d)`` pair. ``step_fn(x, u)``
    must advance the real plant one step without measurement noise and return
    the next state. ``c_d`` is an optional affine term shared by the candidates.
    Prints the error for each candidate and returns the best pair and its name.
    """
    x1 = np.asarray(step_fn(x0, u0), dtype=float)
    scored = []
    for name, (A_d, B_d) in candidates.items():
        err = one_step_check(A_d, B_d, x0, u0, x1, c_d=c_d)
        scored.append((err, name))
        print(f"  {name:<12} one-step max error: {err:.3e}")
    err, name = min(scored)
    print(f"  -> best match: {name} (error {err:.3e})")
    if err > 1e-3:
        print("  -> no candidate matches; check the Jacobian, the boundary "
              "values and whether an affine term is missing.")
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

    # Analytic Jacobian matches finite differences.
    rep = jacobian_report(lambda x, u: A_c @ x + B_c @ u, A_c, B_c, x0, u0)
    assert rep["ok"], rep

    # ---- affine term -------------------------------------------------------
    # Plant with a constant the Jacobian cannot see (arbitrary units): a bias
    # of 0.5 in the first row, as an inlet boundary would produce.
    bias = np.array([0.5, 0.0])

    def plant_f(x, u):
        return A_c @ x + B_c @ u + bias

    def step_with_bias(x, u):
        return x + dt * plant_f(x, u)

    c = affine_term(plant_f, A_c, B_c, x0, u0)
    assert np.allclose(c, bias), c

    A_d, B_d, c_d = discretize_euler_affine(A_c, B_c, c, dt)
    x1 = step_with_bias(x0, u0)
    err_affine = one_step_check(A_d, B_d, x0, u0, x1, c_d=c_d)
    err_plain = one_step_check(A_d, B_d, x0, u0, x1)
    print(f"one-step error with affine term: {err_affine:.2e}, "
          f"without: {err_plain:.2e}")
    assert err_affine < 1e-12, err_affine
    assert err_plain > 1e-3, err_plain

    # Taking c = f(x_ref, u_ref) instead of the residual is wrong: the linear
    # part already contains most of it.
    c_naive = plant_f(x0, u0)
    err_naive = one_step_check(A_d, B_d, x0, u0, x1, c_d=dt * c_naive)
    print(f"one-step error with c = f(x_ref, u_ref): {err_naive:.2e}")
    assert err_naive > err_affine * 1e3

    # The affine term can also be read straight off one plant step.
    c_from_step = affine_term_from_step(A_d, B_d, x0, u0, x1, dt)
    assert np.allclose(c_from_step, c_d)

    # Near the operating point the affine model is second-order accurate: the
    # error shrinks with the perturbation, unlike a model that omits c.
    perturb = rng.normal(size=2) * 1e-3
    e1 = one_step_check(A_d, B_d, x0 + perturb, u0, step_with_bias(x0 + perturb, u0),
                        c_d=c_d)
    e0 = one_step_check(A_d, B_d, x0 + perturb, u0, step_with_bias(x0 + perturb, u0))
    assert e1 < 1e-6 and e1 < e0 / 1e3, (e1, e0)

    # ---- equilibrium / boundary reporting ---------------------------------
    rp = equilibrium_report(np.array([0.0, 0.0, 0.0]), tol=1e-6, label="good")
    assert rp["is_equilibrium"]
    rp2 = equilibrium_report(np.array([0.0, -0.28, 0.0]), tol=1e-6, label="bad")
    assert not rp2["is_equilibrium"] and rp2["offending_indices"] == [1]

    # arbitrary illustrative numbers: a 1% boundary excess times a stiffness
    bm = boundary_mismatch(0.0303, 0.03, gain_per_unit=500.0, label="toy")
    assert abs(bm["drift_per_second"] - 0.15) < 1e-12, bm

    bm2 = boundary_mismatch(0.03, 0.03, gain_per_unit=500.0)
    assert bm2["diff"] == 0.0
    print("OK")
