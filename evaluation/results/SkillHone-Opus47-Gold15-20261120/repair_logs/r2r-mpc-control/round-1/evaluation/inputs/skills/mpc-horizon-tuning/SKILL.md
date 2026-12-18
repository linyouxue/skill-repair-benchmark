---
name: mpc-horizon-tuning
description: Choosing MPC horizon and Q/R with physically-scaled weights, and explicitly accounting for measurement noise when the state estimate is noisier than the signal it replaces.
---

# MPC Tuning for Web/Tension Control

## Order of operations

Tune in this order; skipping ahead produces tuning churn that never converges.

1. Linear model correct and matched to the plant's integrator.
2. Terminal cost from the DARE solution (see `finite-horizon-lqr`).
3. Tracking form correct (`u = u_ref - K(x - x_ref)`).
4. **Weight scaling matched to the units of the states** — below.
5. **Noise check** — below. Do this *before* blaming the cost matrices.
6. Horizon `N` for prediction only (with a terminal cost, `N` cannot fix gain
   error, so choose it last and small).

## Weight scaling: normalize before you compare

A `Q` diagonal with entries spanning several orders of magnitude is not
"emphasizing tensions" — it is weighting by unit choice. Normalize each state
by its own scale so `q_i` means "importance", not "importance × magnitude":

```python
# after linearization; T_ref, v_ref are operating-point values
q_T = q_tension_scale / np.maximum(T_ref ** 2, 1e-12)   # per-section tension
q_v = q_velocity_scale / np.maximum(v_ref ** 2, 1e-12)  # per-section velocity
Q = np.diag(np.concatenate([q_T, q_v]))
```

Then check how the scaled weights compare *across* state groups. On a typical
web line `v_ref` is ~1e-2 while `T_ref` is ~1e1, so the `1/v_ref^2` factor alone
is 1e6 — two equally "important" weights end up a million-fold apart, and the
velocity block silently dominates.

Print the realized diagonal before trusting the result:

```python
np.set_printoptions(precision=3, suppress=False)
print("T weights:", q_T)
print("v weights:", q_v)
print("dynamic range:", q_v.max() / max(q_T.min(), 1e-30))
```

A dynamic range above ~1e4 between groups means the design is being set by the
scale factors, not by intent. Prefer absolute weights for the group you do not
care about (`np.full(n, q_v_abs)` with a small positive constant) over a
badly-normalized ratio. Every entry must still be strictly positive — a zero
weight makes that state invisible to the controller and can make `Q` singular.

`R` scaling is the actuator's price. Do not start from "small R = better"; see
the noise section for what small `R` costs.

## Noise: the term that decides feasibility

Measure noise on every state is common in simulators (`state + N(0, σ²)`). Its
effect on the closed loop is set by the gain columns times `σ`:

```python
K, _ = infinite_horizon_gain(A_d, B_d, Q, R)
u_noise_rms = np.sqrt(np.sum((K * sigma_meas) ** 2, axis=1))   # per input
print("torque noise std injected by the controller:", u_noise_rms)
print("torque nominal magnitude (u_ref):", np.abs(u_ref))
```

If the injected magnitude approaches or exceeds the nominal torque, the
controller is no longer controlling the plant — it is amplifying measurement
noise into the actuators. That shows up as a persistent, noise-frequency
oscillation in the outputs that does not decay no matter how long you run, and
it is *not* fixed by more integral action.

Why web lines are especially exposed: velocity and tension live on different
physical scales, and a `1/v_ref^2` normalization inflates the velocity block.
Gains of several hundred per velocity state turn a `σ ≈ 1e-2` measurement
noise into torques of several newton-metres — enough to swing tensions by
newton-level amplitudes.

Mitigations, in order of preference:

1. **Re-scale `Q`/`R` so the noise-induced input is small vs `u_ref`.** The
   most defensible and simplest: raise `R` and drop the velocity weight
   until `u_noise_rms` is a modest fraction of the nominal input.
2. **Filter the noisy group with a first-order low-pass** (`v_f ← α v + (1-α)
   v_f` on measurements only). It trades phase lag for noise; introduce it only
   once weights are sane, and re-check settling — over-filtering re-introduces
   lag-driven oscillation.
3. **Never** "fix" noise by widening the performance metric's band, shortening
   the requirement, or dropping the noisy state from the log. The metric must
   describe the plant, not the model.

## Settling-time feasibility under noise

Settling to a fractional band of a tiny state is physically impossible when
noise on that state is larger than the band:

```
band = pct * v_ref,  noise std = sigma_v
sigma_v / band = sigma_v / (pct * v_ref)
```

With `σ = 1e-2` and `pct = 2%`: at `v_ref = 1e-2` the noise is ~50× the band; at
`v_ref = 5e-2` it is still ~10× the band. Any "all states inside the band
forever" criterion on velocities will fail or be carried entirely by luck.

Practical resolution:

- Apply the settling criterion to the **controlled quantity of interest**
  (tensions), which is what the task asks to feel stable.
- Choose the band **from the requirement's own scale**, not from each state's
  magnitude, and state the definition in the output.
- Do not extend the simulation only to find a quiet tail; a noisy closed loop
  does not get quieter with time, and the metric should not depend on `T_end`.
- Report the measured value. If the loop genuinely oscillates, fix the loop.

## Horizon selection

With a terminal cost, `N` no longer affects gain accuracy, so choose it for
prediction and cost only:

- Too short (`N < 5`): poor disturbance anticipation; the plan ignores the
  transient it is about to meet.
- Long (`N > 30`): computation grows with negligible benefit for a
  well-conditioned problem.
- For a web line at `dt = 1e-2` a mid-range `N` (roughly 8–20) is ample; the
  step response timescale, not the mode count, sets the floor.

If the task imposes a horizon range, any value in it works once the terminal
cost is correct — do not hunt for a "magic" `N`.

## Trade-offs that actually hold

| Change | Effect |
|--------|--------|
| Higher tension `Q` | Faster tension tracking, more actuator effort |
| Higher `R` | Smoother, less noise amplification, slower response |
| Higher velocity `Q` | More sensitive to velocity estimate — usually bad if that estimate is noisy |
| Longer `N` (with DARE terminal cost) | Marginal; mostly compute |
| Longer `N` (no terminal cost) | Insufficient to recover the gain; still offset |

## Validate before declaring done

```python
assert np.max(np.abs(np.linalg.eigvals(A_d - B_d @ K))) < 1.0
assert np.all(np.diag(Q) > 0) and np.all(np.diag(R) > 0)
assert np.max(u_noise_rms) < 0.5 * np.abs(u_ref).max()   # noise not dominating
```

`scripts/cost_design.py` implements the normalization, the noise-injection
estimate and these assertions.
