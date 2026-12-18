---
name: finite-horizon-lqr
description: Solving the finite-horizon LQR/MPC Riccati recursion correctly (terminal cost, gain extraction, tracking form, normalized coordinates for stiff plants) and emitting an (A, B, Q, R, K) set that is one consistent LQR problem.
---

# Finite-Horizon LQR for MPC

## Problem formulation

Minimize cost over horizon `N`:

```
J = Σ(k=0..N-1) [x_k' Q x_k + u_k' R u_k] + x_N' P_N x_N
```

The `P_N` terminal term is not optional decoration: it determines whether `K_0`
— the only gain a receding-horizon controller actually applies — is close to the
gain the horizon was supposed to produce.

## Backward Riccati recursion

```
P_N = terminal cost            # see below; NOT Q by default
for k = N-1 .. 0:
    K_k = (R + B'P_{k+1}B)^-1 B'P_{k+1}A
    P_k = Q + A'P_{k+1}(A - B K_k)
```

`P` must be reset from `P_N` on every call; a stale `P` carried between calls
re-introduces the truncation the terminal cost was meant to remove.

## Terminal cost: why `P_N = Q` is the wrong default

Starting the backward pass from `P_N = Q` says "after the horizon, state costs
nothing more", which is false for a plant that is still settling at step `N`.
The resulting `K_0` is strongly *truncated*: it under-weights the slow modes the
horizon cannot see, and the closed loop then leaves a steady-state offset even
with a perfect model and no measurement noise.

Use the infinite-horizon (DARE) solution as the terminal cost:

```python
P_inf = terminal_cost(A, B, Q, R)             # scipy DARE, iterative fallback
K, _  = infinite_horizon_gain(A, B, Q, R)
K0, _, _ = finite_horizon_gains(A, B, Q, R, N, P_terminal=P_inf)
```

With `P_N = P_inf`, `K_0` is nearly independent of `N`: the horizon then trades
only prediction and computation, not accuracy, so a short horizon is no longer a
stability or offset hazard. Size `N` for prediction quality (see
`mpc-horizon-tuning`), not for gain accuracy.

## Solve the Riccati equation in normalized coordinates

Stiff plants are the norm here: a web-line model discretized at a small `dt`
can have a state matrix with entries of order `1e3` beside entries of order
`1e-2`, and a cost-to-go spanning many orders of magnitude. In raw physical
units that conditioning can make a structured DARE solver **slow, inaccurate, or
apparently hung**, and can make an iterative fallback grind for tens of
thousands of steps. The fix is scaling, not a bigger iteration limit.

With `z = x / s` (`S = diag(s)`, typically the operating-point magnitudes) and
`w = u / su` (`SU = diag(su)`, typically the nominal input magnitudes):

| quantity | raw -> normalized | normalized -> raw |
|----------|-------------------|-------------------|
| state map | `z = x / s`, `w = u / su` | `x = S z`, `u = SU w` |
| dynamics | `A_t = S⁻¹ A S`, `B_t = S⁻¹ B SU` | `A = S A_t S⁻¹`, `B = S B_t SU⁻¹` |
| weights | `Q_t = S Q S`, `R_t = SU R SU` | `Q = S⁻¹ Q_t S⁻¹`, `R = SU⁻¹ R_t SU⁻¹` |
| cost-to-go | `P_t = S P S` | `P = S⁻¹ P_t S⁻¹` |
| gain | `K_t = SU⁻¹ K S` | `K = SU K_t S⁻¹` |

The inverse weight map is the one that gets written backwards. `Q` is **not**
`S Q_t S`; it is `S⁻¹ Q_t S⁻¹`, i.e. with the operating-point magnitude squared
in the *denominator*. A forward-scaled `Q`/`R` still produce a plausible-looking
file and a gain that is wrong by O(1) on the high-scale block — which is exactly
the block a stiff web line is most sensitive to.

```python
d = design_in_normalized_coordinates(A_d, B_d, q_t=1.0, r_t=1.0,
                                     x_scale=[T_ref, v_ref],
                                     u_scale=np.abs(u_ref), N=9)
# d["Q"], d["R"], d["K"] are the raw-coordinate equivalents; d["K_t"], ...
# are the normalized design; d["cond_raw"] vs d["cond_scaled"] shows the win.
```

Working in normalized units also makes a weight mean "importance" instead of
"importance × unit choice", which is the whole point of
`mpc-horizon-tuning`'s scaling section.

Sanity numbers from a stiff web-line model at `dt = 1e-2`: `cond(A_d)` drops
from order `1e3–1e4` to order `1`, and an otherwise identical design goes from
"solver stalls or loses accuracy" to a millisecond-scale solve.

## Emit one consistent LQR problem

The design file usually contains `A`, `B`, `Q`, `R` and `K` together. They must
describe the *same* problem: an evaluator that re-solves for the gain from your
`A, B, Q, R` must reproduce your `K`.

```python
err = lqr_consistency_error(A_d, B_d, Q, R, K)   # independent DARE inside
assert err < 1e-6, err        # or: assert_lqr_consistency(A_d, B_d, Q, R, K)
```

A mismatch is not numerically interesting; it is a bug in one of: the scaling
direction above, `K` taken from a different `Q`/`R` than the one written out, or
`K` taken from the normalized problem but reported without mapping back. Check
that first, before questioning the solver.

Also assert `max|eig(A - B K)| < 1` on exactly the `(A, B, K)` you are
reporting. It costs microseconds and catches sign errors in the applied law.

## Truncation check (cheap, do it)

```python
rel = truncation_error(A, B, Q, R, N, K0)
print(f"K_0 vs infinite-horizon LQR: {rel:.1%} apart at N={N}")
```

Interpretation, on a slow web-line model: with `P_N = Q` the relative gain error
stays large (tens of percent) across the whole allowed horizon range, and
raising `N` barely helps. With `P_N = P_inf` it is ~0 at any `N`. So if you
observe a large relative error, fix the terminal cost; do not extend the
horizon.

If you must truncate without a DARE solution (e.g. a time-varying model), treat
`rel > 0.1` as a signal that the gain you have is a *different controller* from
the one `Q`/`R` describe — expect offset.

## Tracking form: regulate the deviation, not the raw state

The recursion regulates `x → 0`. Handing it the raw state fences the plant
toward the origin once `x_ref` is non-zero:

```python
u = -K @ x                       # WRONG: drags every state toward zero
u = u_ref - K @ (x - x_ref)      # RIGHT: deviation + equilibrium input
```

`u_ref` must be the plant's own equilibrium input for `x_ref` (the simulator's
`compute_u_ref`-style helper, or the same quantity derived from the plant's
actual equations), and `x_ref` must be the reference at the *current* step, so a
setpoint change mid-run is tracked rather than fought.

Symptoms of the raw-state form: torques saturate, tensions/velocities collapse
toward zero, and the "error" looks like a huge unrecoverable offset rather than
a tuning problem. Check for it before touching costs, because no `Q`/`R` choice
fixes it.

If the reference point is not exactly an equilibrium of the plant (a boundary
that differs from the documented constant, a bias torque), the linear model also
needs an affine term — see `state-space-linearization`. Regulating against the
plant's *actual* equilibrium state and input removes the offset at the source;
`integral-action-design` is the fallback, not the first move.

## Receding-horizon loop

```
at each step k:
    x_ref_k, u_ref_k = reference(k)                # current setpoint
    u = u_ref_k + u_I - K @ (x_meas - x_ref_k)
    x_next = plant.step(u)
```

With constant `A, B, Q, R`, `K` is computed once; the receding-horizon part is
the re-evaluation of `x_ref_k`, not of `K`.

## Common mistakes

- `P_N = Q` — the truncation above.
- Reusing a mutable `P` between solves.
- Applying the gain to `x` instead of `x - x_ref`.
- Solving in raw physical units on a stiff plant, then concluding the solver is
  broken.
- Mapping normalized weights back with `S Q S` instead of `S⁻¹ Q S⁻¹`.
- Reading a gain at a different index than intended: the recursion's `K_seq[0]`
  is the last computed and the first applied — return it explicitly rather than
  leaving index order implicit.
- Sign error in the applied law: `K` from the recursion already has the
  stabilizing sign; an extra minus flips the loop to positive feedback and
  diverges immediately. Confirm with the closed-loop eigenvalues of `A - B K`.

`scripts/finite_horizon_lqr.py` implements the recursion, the DARE terminal
cost, the truncation diagnostic, the normalized-coordinate design with the
inverse mapping, the LQR consistency check and the closed-loop-spectrum check,
with self-tests for each.
