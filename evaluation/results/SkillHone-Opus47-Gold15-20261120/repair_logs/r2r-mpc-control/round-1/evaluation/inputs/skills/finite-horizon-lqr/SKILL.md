---
name: finite-horizon-lqr
description: Solving the finite-horizon LQR/MPC Riccati recursion correctly (terminal cost, gain extraction, tracking form) and warning when the horizon is too short for the backward pass to converge.
---

# Finite-Horizon LQR for MPC

## Problem Formulation

Minimize cost over horizon `N`:

```
J = Σ(k=0..N-1) [x_k' Q x_k + u_k' R u_k] + x_N' P_N x_N
```

The `P_N` terminal term is not optional decoration. In the recursion below it
determines whether `K_0` — the only gain a receding-horizon controller actually
applies — is close to the gain the horizon was supposed to produce.

## Backward Riccati Recursion

```
P_N = terminal cost            # see "Terminal cost" below; NOT Q by default
for k = N-1 .. 0:
    K_k = (R + B'P_{k+1}B)^-1 B'P_{k+1}A
    P_k = Q + A'P_{k+1}(A - B K_k)
```

`P` must be reset from `P_N` on every call; a stale `P` carried between calls
re-introduces the same truncation the terminal cost was meant to remove.

## Terminal cost: why `P_N = Q` is the wrong default

The backward pass propagates information backwards one step at a time.
Starting from `P_N = Q` says "after the horizon, state costs nothing more",
which is false for a plant that is still settling at step `N`. The resulting
`K_0` is a strongly *truncated* gain: it under-weights the slow modes that the
horizon cannot see, and the closed loop then leaves a steady-state offset even
with a perfect model and no measurement noise.

Use the infinite-horizon (DARE) solution as the terminal cost:

```python
from scipy.linalg import solve_discrete_are
P_inf = solve_discrete_are(A, B, Q, R)      # steady-state Riccati solution
K, _ = finite_horizon_lqr(A, B, Q, R, N, P_terminal=P_inf)
```

With `P_N = P_inf` the recursion converges to the infinite-horizon LQR gain and
`K_0` becomes nearly independent of `N` — which is the *desired* behaviour: the
horizon then trades only prediction and computation, not accuracy. A horizon
that is short relative to the plant's slowest mode is no longer a stability or
offset hazard.

If `scipy` is unavailable, iterate the DARE to convergence yourself:

```python
P = Q.copy()
for _ in range(10_000):
    K = np.linalg.solve(R + B.T @ P @ B, B.T @ P @ A)
    P_next = Q + A.T @ P @ (A - B @ K)
    if np.max(np.abs(P_next - P)) < 1e-12:
        P = P_next
        break
    P = P_next
```

## Truncation check (do this, it is cheap)

Quantify how far the horizon has truncated the gain:

```python
K_inf = np.linalg.solve(R + B.T @ P_inf @ B, B.T @ P_inf @ A)
rel = np.max(np.abs(K_0 - K_inf)) / np.max(np.abs(K_inf))
print(f"K_0 vs infinite-horizon LQR: {rel:.1%} apart at N={N}")
```

Interpretation, calibrated against a slow web-line model at `dt = 0.01`:

| Horizon `N` | Rel. gain error, `P_N = Q` | Rel. gain error, `P_N = P_inf` |
|-------------|----------------------------|--------------------------------|
| 3           | ~99%                       | ~0%                            |
| 5           | ~98%                       | ~0%                            |
| 9           | ~91%                       | ~0%                            |
| 15          | ~74%                       | ~0%                            |
| 30          | ~29%                       | ~0%                            |

Two conclusions:

1. Without a terminal cost, *no* horizon in a typical allowed range produces the
   intended gain — raising `N` to the maximum barely helps.
2. With `P_N = P_inf`, `N` is free to be small. If your horizon must stay in a
   bounded range, size it for prediction quality, not for gain accuracy.

If you must truncate without a DARE solution (e.g. a time-varying model), a
clear signal is `rel > 0.1`; treat any gain produced under that condition as a
different controller from the one `Q`/`R` describe, and expect offset.

## Tracking form: regulate the deviation, not the raw state

The recursion regulates `x → 0`. Handing it the raw state means the controller
fences the plant toward the origin:

```python
# WRONG once x_ref is non-zero: drags every state toward zero
u = -K_0 @ x

# RIGHT: regulate the deviation from the current reference
dx = x - x_ref
du = -K_0 @ dx
u = u_ref + du
```

`u_ref` must be the plant's own equilibrium input for `x_ref` (the
`compute_u_ref(x_ref)`-style helper in the simulator), and `x_ref` must be the
reference at the *current* step, so a setpoint change mid-run is tracked rather
than fought.

Symptoms of the raw-state form, for a plant running near a non-zero operating
point: torques saturate, tensions/positions collapse toward zero, and the
"error" looks like a huge unrecoverable offset rather than a tuning problem.
Check for it before tuning costs, because no `Q`/`R` choice fixes it.

## Receding-horizon loop

```
at each step k:
    x_ref_k, u_ref_k = reference(k)                # current setpoint
    K = first-step gain from recursion (constant if Q,R,A,B are constant)
    u = u_ref_k + u_I - K @ (x_measured - x_ref_k)
    x_next = plant.step(u)
```

Because `A, B, Q, R` are constant here, `K_0` only needs computing once; the
receding-horizon part is the re-evaluation of `x_ref_k`, not of `K`.

## Common mistakes

- `P_N = Q` — the truncation described above.
- Reusing a mutable `P` between solves.
- Applying the gain to `x` instead of `x - x_ref` (see tracking form).
- Reading a gain stored at a different index than intended: the recursion's
  `K[:, :, 0]` is the *last* computed, i.e. the first applied — return it
  explicitly rather than leaving index order implicit.
- Sign error in the applied law: `u_0 = -K_0 x`, and `K` from the recursion is
  already positive-definite-signed; adding an extra minus flips the loop to
  positive feedback and diverges immediately. Confirm by checking that the
  closed-loop eigenvalues of `A - B K` sit inside the unit circle.

`scripts/finite_horizon_lqr.py` provides a tested implementation of the
recursion, the DARE terminal cost, the truncation diagnostic and a
closed-loop-spectrum check.
