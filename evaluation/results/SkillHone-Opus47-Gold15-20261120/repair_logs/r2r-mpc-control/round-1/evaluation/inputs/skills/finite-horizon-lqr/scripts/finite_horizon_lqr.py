#!/usr/bin/env python3
"""Finite-horizon LQR / MPC Riccati recursion with the correctness guards.

Reusable, plant-agnostic. Every dimension and weight comes from arguments;
nothing here is specific to any one task instance.

The two defects this module exists to prevent:

1. ``P_N = Q`` truncation -- use ``terminal_cost`` (DARE solution).
2. Applying the gain to the raw state -- use ``tracking_control``.
"""

from __future__ import annotations

import numpy as np


def dare_iterative(A, B, Q, R, iters=100_000, tol=1e-12):
    """Steady-state Riccati solution by iteration (fallback when scipy absent)."""
    P = np.array(Q, dtype=float)
    I = np.eye(A.shape[0])
    for _ in range(iters):
        K = np.linalg.solve(R + B.T @ P @ B, B.T @ P @ A)
        P_next = Q + A.T @ P @ (A - B @ K)
        if np.max(np.abs(P_next - P)) < tol:
            return P_next
        P = P_next
    raise RuntimeError("Riccati iteration did not converge; increase iters")


def terminal_cost(A, B, Q, R):
    """Infinite-horizon cost-to-go, the correct terminal cost for MPC."""
    try:
        from scipy.linalg import solve_discrete_are

        return solve_discrete_are(A, B, Q, R)
    except ImportError:  # pragma: no cover - exercised only without scipy
        return dare_iterative(A, B, Q, R)


def infinite_horizon_gain(A, B, Q, R):
    P = terminal_cost(A, B, Q, R)
    return np.linalg.solve(R + B.T @ P @ B, B.T @ P @ A), P


def finite_horizon_gains(A, B, Q, R, N, P_terminal=None):
    """Backward recursion. Returns (K_seq, P_seq, K_0).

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
        K_seq[k] = np.linalg.solve(R + B.T @ P @ B, B.T @ P @ A)
        P = Q + A.T @ P @ (A - B @ K_seq[k])
        P_seq[k] = P
    return K_seq, P_seq, K_seq[0]


def truncation_error(A, B, Q, R, N, K0=None):
    """Relative distance between K_0 and the infinite-horizon LQR gain."""
    if K0 is None:
        _, _, K0 = finite_horizon_gains(A, B, Q, R, N, terminal_cost(A, B, Q, R))
    K_inf, _ = infinite_horizon_gain(A, B, Q, R)
    return float(np.max(np.abs(K0 - K_inf)) / np.max(np.abs(K_inf)))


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


if __name__ == "__main__":
    rng = np.random.default_rng(1)
    # Second-order plant with a slow and a fast mode (arbitrary values).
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

    # Tracking law must reproduce u = u_ref at x = x_ref.
    u0 = tracking_control(K_full, np.array([3.0, -1.0]), np.array([3.0, -1.0]),
                          u_ref=np.array([2.0]))
    assert np.allclose(u0, [2.0]), u0

    # And it must NOT behave like the raw-state law away from the reference.
    x_ref = np.array([3.0, -1.0])
    u_ok = tracking_control(K_full, x_ref + 0.01, x_ref, u_ref=np.array([2.0]))
    u_bad = -K_full @ (x_ref + 0.01)
    assert np.max(np.abs(u_ok - u_bad)) > 1e-3
    print("OK")
