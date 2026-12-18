#!/usr/bin/env python3
"""Finite-horizon LQR / MPC Riccati recursion with the correctness guards.

Reusable, plant-agnostic. Every dimension and weight comes from arguments;
nothing here is specific to any one task instance.

Defects this module exists to prevent, in the order they usually appear:

1. ``P_N = Q`` truncation -- use ``terminal_cost`` (DARE solution).
2. Applying the gain to the raw state -- use ``tracking_control``.
3. Solving the Riccati equation in raw physical units on a stiff plant, where
   ill-conditioning makes the solver slow, inaccurate, or apparently hung --
   use ``design_in_normalized_coordinates``.
4. Reporting ``(A, B, Q, R, K)`` that are not one LQR problem because the
   weights were mapped back from normalized units in the wrong direction --
   check with ``lqr_consistency_error``.
"""

from __future__ import annotations

import numpy as np


def dare_iterative(A, B, Q, R, iters=50_000, tol=1e-12):
    """Steady-state Riccati solution by iteration (fallback when scipy absent).

    Convergence rate is set by the plant's slowest closed-loop mode, so this
    can need many thousands of iterations on a slow system. If it raises, the
    problem is usually the scaling rather than the iteration count: retry in
    normalized coordinates before raising ``iters``.
    """
    P = np.array(Q, dtype=float)
    for _ in range(iters):
        K = np.linalg.solve(R + B.T @ P @ B, B.T @ P @ A)
        P_next = Q + A.T @ P @ (A - B @ K)
        if np.max(np.abs(P_next - P)) < tol:
            return P_next
        P = P_next
    raise RuntimeError(
        "Riccati iteration did not converge in "
        f"{iters} iterations; try design_in_normalized_coordinates(...) "
        "before increasing iters"
    )


def terminal_cost(A, B, Q, R):
    """Infinite-horizon cost-to-go, the correct terminal cost for MPC.

    Falls back to iteration when scipy is missing *or* when the structured
    solver fails or returns something unusable, which is what a badly scaled
    problem tends to produce.
    """
    A = np.asarray(A, dtype=float)
    B = np.asarray(B, dtype=float)
    Q = np.asarray(Q, dtype=float)
    R = np.asarray(R, dtype=float)
    try:
        from scipy.linalg import solve_discrete_are

        P = solve_discrete_are(A, B, Q, R)
        if np.all(np.isfinite(P)) and np.allclose(P, P.T, rtol=1e-8, atol=0.0):
            return P
    except (ImportError, ValueError, np.linalg.LinAlgError):
        pass
    return dare_iterative(A, B, Q, R)


def gain_from_stabilising_P(A, B, R, P):
    """LQR gain for a cost-to-go matrix ``P`` (the last step of the recursion)."""
    return np.linalg.solve(R + B.T @ P @ B, B.T @ P @ A)


def infinite_horizon_gain(A, B, Q, R):
    P = terminal_cost(A, B, Q, R)
    return gain_from_stabilising_P(A, B, R, P), P


def finite_horizon_gains(A, B, Q, R, N, P_terminal=None):
    """Backward recursion. Returns ``(K_seq, P_seq, K_0)``.

    ``K_seq[k]`` is the gain applied at horizon step ``k``; ``K_seq[0]`` is the
    first control of the plan, which is what a receding-horizon loop applies.
    When ``P_terminal`` is None the truncated ``P_N = Q`` behaviour is used and
    a warning is printed, because that is almost never what the caller wants.
    """
    A = np.asarray(A, dtype=float)
    B = np.asarray(B, dtype=float)
    Q = np.asarray(Q, dtype=float)
    R = np.asarray(R, dtype=float)
    nx, nu = B.shape
    if A.shape != (nx, nx):
        raise ValueError(f"A must be {(nx, nx)}, got {A.shape}")
    if not (3 <= N):
        raise ValueError(f"horizon N must be >= 3, got {N}")

    if P_terminal is None:
        print("[warning] P_terminal=None: using truncated P_N = Q. "
              "Pass terminal_cost(...) for a non-truncated gain.")
        P = np.array(Q, dtype=float)
    else:
        P = np.array(P_terminal, dtype=float)

    K_seq = np.zeros((N, nu, nx))
    P_seq = np.zeros((N + 1, nx, nx))
    P_seq[N] = P
    for k in range(N - 1, -1, -1):
        K_seq[k] = gain_from_stabilising_P(A, B, R, P)
        P = Q + A.T @ P @ (A - B @ K_seq[k])
        P_seq[k] = P
    return K_seq, P_seq, K_seq[0]


def truncation_error(A, B, Q, R, N, K0=None):
    """Relative distance between K_0 and the infinite-horizon LQR gain."""
    if K0 is None:
        _, _, K0 = finite_horizon_gains(A, B, Q, R, N, terminal_cost(A, B, Q, R))
    K_inf, _ = infinite_horizon_gain(A, B, Q, R)
    return float(np.max(np.abs(K0 - K_inf)) / np.max(np.abs(K_inf)))


# ------------------------------------------------- normalized coordinates
#
# Raw web-line models are stiff: after Euler discretization the state matrix can
# carry entries of order 1e3 next to entries of order 1e-2, and the cost-to-go
# spans many orders of magnitude. scipy's generalized-Schur DARE can then be
# slow or simply wrong, and an iterative fallback can take tens of thousands of
# steps. Scaling the state by its operating-point magnitude and the input by its
# nominal magnitude fixes the conditioning and, as a bonus, makes a weight mean
# "importance" instead of "importance x unit choice".
#
# With  z = x / s  (x = S z, S = diag(s))  and  w = u / su  (u = SU w):
#
#     A_t = S^-1 A S            B_t = S^-1 B SU
#     Q_t = S Q S               R_t = SU R SU
#     K_t = SU^-1 K S
#
# and the inverse (normalized -> raw) mapping is
#
#     Q = S^-1 Q_t S^-1         R = SU^-1 R_t SU^-1
#     P = S^-1 P_t S^-1         K = SU K_t S^-1
#
# The inverse mapping is the one people get backwards: raw ``Q`` is *not*
# ``S Q_t S``. A wrong direction still produces a beautiful-looking file and a
# gain that is off by O(1), so verify it (``lqr_consistency_error``).


def _as_diag(v):
    v = np.asarray(v, dtype=float).ravel()
    if np.any(v == 0.0):
        raise ValueError("scale entries must be non-zero")
    return v


def normalize_model(A, B, x_scale, u_scale):
    """Return ``(A_t, B_t)`` for ``z = x/s``, ``w = u/su``."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    B = np.atleast_2d(np.asarray(B, dtype=float))
    s = _as_diag(x_scale)
    su = _as_diag(u_scale)
    nx, nu = B.shape
    if s.size != nx or su.size != nu:
        raise ValueError(f"scales must match (nx, nu) = {(nx, nu)}; "
                         f"got {s.size}, {su.size}")
    A_t = A * (1.0 / s)[:, None] * s[None, :]
    B_t = B * (1.0 / s)[:, None] * su[None, :]
    return A_t, B_t


def normalized_weights(Q, R, x_scale, u_scale):
    """``Q_t = S Q S``, ``R_t = SU R SU`` (raw -> normalized)."""
    Q = np.atleast_2d(np.asarray(Q, dtype=float))
    R = np.atleast_2d(np.asarray(R, dtype=float))
    s = _as_diag(x_scale)
    su = _as_diag(u_scale)
    return Q * s[:, None] * s[None, :], R * su[:, None] * su[None, :]


def unnormalized_weights(Q_t, R_t, x_scale, u_scale):
    """``Q = S^-1 Q_t S^-1``, ``R = SU^-1 R_t SU^-1`` (normalized -> raw)."""
    Q_t = np.atleast_2d(np.asarray(Q_t, dtype=float))
    R_t = np.atleast_2d(np.asarray(R_t, dtype=float))
    s = _as_diag(x_scale)
    su = _as_diag(u_scale)
    return Q_t * (1.0 / s)[:, None] * (1.0 / s)[None, :], \
        R_t * (1.0 / su)[:, None] * (1.0 / su)[None, :]


def unnormalized_gain(K_t, x_scale, u_scale):
    """``K = SU K_t S^-1``, so that ``u = -K x`` matches ``w = -K_t z``."""
    K_t = np.atleast_2d(np.asarray(K_t, dtype=float))
    s = _as_diag(x_scale)
    su = _as_diag(u_scale)
    return K_t * su[:, None] * (1.0 / s)[None, :]


def normalize_state(x, x_scale):
    return np.asarray(x, dtype=float) / _as_diag(x_scale)


def design_in_normalized_coordinates(A, B, q_t, r_t, x_scale, u_scale, N=None):
    """Solve the Riccati/LQR problem in normalized units and map it back.

    ``q_t`` and ``r_t`` are the weights *in normalized units* (a scalar or a
    diagonal vector). The returned dict contains the normalized problem, the
    equivalent raw-coordinate ``(Q, R, P, K)`` and, when ``N`` is given, the
    finite-horizon gain and its truncation diagnostic -- so the caller can emit
    one consistent set of matrices.
    """
    A = np.atleast_2d(np.asarray(A, dtype=float))
    B = np.atleast_2d(np.asarray(B, dtype=float))
    nx, nu = B.shape
    s = _as_diag(x_scale)
    su = _as_diag(u_scale)
    if s.size != nx or su.size != nu:
        raise ValueError(f"scales must match (nx, nu) = {(nx, nu)}")

    q = np.broadcast_to(np.asarray(q_t, dtype=float).ravel(), (nx,))
    r = np.broadcast_to(np.asarray(r_t, dtype=float).ravel(), (nu,))
    if np.any(q <= 0) or np.any(r <= 0):
        raise ValueError("every weight must be strictly positive")

    A_t, B_t = normalize_model(A, B, s, su)
    Q_t, R_t = np.diag(q), np.diag(r)

    P_t = terminal_cost(A_t, B_t, Q_t, R_t)
    K_inf_t = gain_from_stabilising_P(A_t, B_t, R_t, P_t)

    Q, R = unnormalized_weights(Q_t, R_t, s, su)
    P = P_t * (1.0 / s)[:, None] * (1.0 / s)[None, :]
    K = unnormalized_gain(K_inf_t, s, su)

    out = dict(A_t=A_t, B_t=B_t, Q_t=Q_t, R_t=R_t, P_t=P_t, K_t=K_inf_t,
               Q=Q, R=R, P=P, K=K, K_inf=K, x_scale=s, u_scale=su,
               cond_raw=float(np.linalg.cond(A)),
               cond_scaled=float(np.linalg.cond(A_t)))

    if N is not None:
        _, _, K0 = finite_horizon_gains(A_t, B_t, Q_t, R_t, N, P_terminal=P_t)
        out["K_N"] = unnormalized_gain(K0, s, su)
        out["truncation"] = float(
            np.max(np.abs(K0 - K_inf_t)) / np.max(np.abs(K_inf_t)))
        out["K"] = out["K_N"]          # the gain a receding-horizon loop applies
    return out


def lqr_consistency_error(A, B, Q, R, K, P=None):
    """Relative disagreement between ``K`` and the LQR gain for ``(A, B, Q, R)``.

    Pass ``P`` when you already have the cost-to-go; otherwise it is solved from
    scratch, and the independent solve is the stronger check.
    """
    A = np.asarray(A, dtype=float)
    B = np.asarray(B, dtype=float)
    R = np.asarray(R, dtype=float)
    K = np.asarray(K, dtype=float)
    if P is None:
        P = terminal_cost(A, B, np.asarray(Q, dtype=float), R)
    K_ref = gain_from_stabilising_P(A, B, R, np.asarray(P, dtype=float))
    denom = max(float(np.max(np.abs(K_ref))), 1e-12)
    return float(np.max(np.abs(K_ref - K)) / denom)


def assert_lqr_consistency(A, B, Q, R, K, rtol=1e-6):
    err = lqr_consistency_error(A, B, Q, R, K)
    if err > rtol:
        raise AssertionError(
            f"emitted K disagrees with the LQR gain for (A, B, Q, R): "
            f"relative error {err:.3g} > {rtol:g}. The usual cause is mapping "
            "normalized weights back with S Q S instead of S^-1 Q S^-1."
        )
    return err


# ------------------------------------------------------------- control laws


def tracking_control(K, x, x_ref, u_ref, u_integral=None):
    """Correct tracking law: regulate the deviation, add the equilibrium input."""
    x = np.asarray(x, dtype=float)
    x_ref = np.asarray(x_ref, dtype=float)
    if x.shape != x_ref.shape:
        raise ValueError(f"x and x_ref must match: {x.shape} vs {x_ref.shape}")
    u = np.asarray(u_ref, dtype=float) - K @ (x - x_ref)
    if u_integral is not None:
        u = u + u_integral
    return u


def closed_loop_spectrum(A, B, K):
    """Eigenvalues of A - B K; assert inside the unit circle for stability."""
    return np.linalg.eigvals(A - B @ K)


def check_closed_loop(A, B, K, raise_on_fail=True):
    radius = float(np.max(np.abs(closed_loop_spectrum(A, B, K))))
    if raise_on_fail and radius >= 1.0:
        raise AssertionError(
            f"closed loop unstable: max|eig(A - B K)| = {radius:.6g}. Check the "
            "sign of the applied law and whether K was built from the same "
            "(A, B) you are simulating."
        )
    return radius


if __name__ == "__main__":
    # ------------------------------------------------------------------
    # 1. Terminal cost removes the horizon truncation.
    # ------------------------------------------------------------------
    A = np.array([[0.995, 0.05], [0.0, 0.90]])
    B = np.array([[0.0], [0.05]])
    Q = np.diag([10.0, 0.5])
    R = np.diag([1.0])
    N = 9

    P_inf = terminal_cost(A, B, Q, R)
    _, _, K_trunc = finite_horizon_gains(A, B, Q, R, N, P_terminal=None)
    _, _, K_full = finite_horizon_gains(A, B, Q, R, N, P_terminal=P_inf)

    e_trunc = truncation_error(A, B, Q, R, N, K_trunc)
    e_full = truncation_error(A, B, Q, R, N, K_full)
    print(f"truncated (P_N=Q) relative gain error: {e_trunc:.2%}")
    print(f"with terminal cost                 : {e_full:.2%}")

    assert e_full < 1e-6, "terminal-cost gain should match infinite-horizon LQR"
    assert e_trunc > e_full, "P_N=Q must be measurably more truncated"

    spec = closed_loop_spectrum(A, B, K_full)
    assert np.max(np.abs(spec)) < 1.0
    assert check_closed_loop(A, B, K_full) < 1.0

    # Tracking law must reproduce u = u_ref at x = x_ref.
    u0 = tracking_control(K_full, np.array([3.0, -1.0]), np.array([3.0, -1.0]),
                          u_ref=np.array([2.0]))
    assert np.allclose(u0, [2.0]), u0

    # And it must NOT behave like the raw-state law away from the reference.
    x_ref = np.array([3.0, -1.0])
    u_ok = tracking_control(K_full, x_ref + 0.01, x_ref, u_ref=np.array([2.0]))
    u_bad = -K_full @ (x_ref + 0.01)
    assert np.max(np.abs(u_ok - u_bad)) > 1e-3

    # ------------------------------------------------------------------
    # 2. Stiff plant: normalized design reproduces the raw problem.
    #    Dimensions, parameters and weights are arbitrary.
    # ------------------------------------------------------------------
    n, dt = 3, 0.01
    EA, L, J, Rr, fb, v0 = 5e3, 1.0, 0.5, 0.1, 0.05, 0.01
    T_op = np.array([20.0, 30.0, 40.0])
    v_op = np.full(n, v0)
    nx = 2 * n
    A_c = np.zeros((nx, nx))
    B_c = np.zeros((nx, n))
    for i in range(n):
        v_prev = v_op[i - 1] if i > 0 else v0
        T_prev = T_op[i - 1] if i > 0 else 0.0
        A_c[i, i] = -v_op[i] / L
        if i > 0:
            A_c[i, i - 1] = v_prev / L
            A_c[i, n + i - 1] = -EA / L + T_prev / L
        A_c[i, n + i] = EA / L - T_op[i] / L
        A_c[n + i, i] = -Rr ** 2 / J
        if i < n - 1:
            A_c[n + i, i + 1] = Rr ** 2 / J
        A_c[n + i, n + i] = -fb / J
        B_c[n + i, i] = Rr / J
    A_d = np.eye(nx) + dt * A_c
    B_d = dt * B_c

    x_scale = np.concatenate([T_op, v_op])
    u_scale = np.full(n, 2.0)
    d = design_in_normalized_coordinates(A_d, B_d, 1.0, 1.0,
                                         x_scale, u_scale, N=N)
    print(f"cond(A): raw {d['cond_raw']:.1f} -> normalized {d['cond_scaled']:.1f}")
    assert d["cond_scaled"] < d["cond_raw"] / 100.0

    # The returned raw weights and gain must describe one LQR problem, and an
    # independent raw solve must reproduce that gain.
    err = lqr_consistency_error(A_d, B_d, d["Q"], d["R"], d["K"])
    print(f"normalized design consistency: {err:.2e}")
    assert err < 1e-9, err
    assert check_closed_loop(A_d, B_d, d["K"]) < 1.0

    # Emitting the *forward* scaling instead of the inverse is the classic bug:
    # it must be detected, not accepted.
    q = np.diag(d["Q_t"])
    r = np.diag(d["R_t"])
    Q_wrong = np.diag(q * x_scale ** 2)
    R_wrong = np.diag(r * u_scale ** 2)
    err_wrong = lqr_consistency_error(A_d, B_d, Q_wrong, R_wrong, d["K"])
    print(f"forward-scaled (wrong) weights consistency: {err_wrong:.2e}")
    assert err_wrong > 1e-2, err_wrong
    try:
        assert_lqr_consistency(A_d, B_d, Q_wrong, R_wrong, d["K"])
        raise SystemExit("wrong scaling should have been rejected")
    except AssertionError as exc:
        assert "S^-1" in str(exc)

    # The finite-horizon gain with the DARE terminal cost matches the
    # infinite-horizon gain, so N no longer buys accuracy.
    assert d["truncation"] < 1e-6, d["truncation"]

    # 3. Iterative fallback agrees with the structured solver on a small,
    #    well-scaled problem.
    P_it = dare_iterative(A, B, Q, R)
    assert np.max(np.abs(P_it - P_inf)) < 1e-6 * np.max(np.abs(P_inf))

    print("OK")
