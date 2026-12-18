---
name: mpc-horizon-tuning
description: Choosing MPC horizon and Q/R with physically-scaled weights, defining the performance metrics exactly, and deciding when measurement noise is already harmless relative to the requirement (so tuning can stop).
---

# MPC Tuning for Web/Tension Control

## Order of operations

Tune in this order; skipping ahead produces tuning churn that never converges.

1. Linear model correct and matched to the plant's integrator, affine term
   included (`state-space-linearization`).
2. Solve in normalized coordinates, terminal cost from the DARE solution
   (`finite-horizon-lqr`).
3. Tracking form correct: `u = u_ref - K(x - x_ref)`, with `u_ref` the plant's
   actual equilibrium input for the reference.
4. Weight scaling matched to the units of the states — below.
5. Noise check — below. Do this *before* blaming the cost matrices.
6. Horizon `N` for prediction only (with a terminal cost, `N` cannot fix gain
   error, so choose it last and small).

**After step 3, you already have a shippable design.** Write the artifact set
now (`artifact-delivery`) and improve it in place. Every later step must leave
the deliverables regenerable.

## Weight scaling: normalize before you compare

A `Q` diagonal with entries spanning several orders of magnitude is usually not
"emphasizing tensions" — it is weighting by unit choice. The cleanest fix is to
design in normalized coordinates, where a weight is dimensionless and means
"importance":

```python
# z = x / x_scale, w = u / u_scale; x_scale from the operating point
nx, nu = B_d.shape
q_t = np.concatenate([np.full(nx // 2, q_tension), np.full(nx // 2, q_velocity)])
r_t = np.full(nu, r_input)
d = design_in_normalized_coordinates(A_d, B_d, q_t, r_t,
                                     x_scale=x_scale, u_scale=u_scale, N=N)
Q, R, K = d["Q"], d["R"], d["K"]        # the raw-coordinate equivalents
```

If you instead build `Q` directly in raw units, print the realized diagonal and
the dynamic range before trusting it:

```python
print("T weights:", q_T)
print("v weights:", q_v)
print("dynamic range:", max(q_T.max(), q_v.max()) / min(q_T.min(), q_v.min()))
```

On a typical web line the reference velocity is of order `1e-2` while tension is
of order `1e1`, so a `scale / ref**2` normalization puts the velocity block about
six orders of magnitude above the tension block. A group-to-group dynamic range
above ~`1e4` means the design is being set by the scale factors, not by intent.
Prefer absolute weights for the group you do not care about over a
badly-normalized ratio. Every entry must be strictly positive: a zero weight
makes that state invisible and can make `Q` singular.

`R` is the actuator's price. Do not start from "small `R` = better"; see the
noise section for what small `R` costs.

## Noise: measure the injection, then decide whether it matters

Many simulators measure every state with noise (`state + N(0, σ²)`). The closed
loop turns that into actuator noise through the gain columns:

```python
sigma_meas = np.full(nx, sensor_sigma)        # per-state measurement std
inj = noise_injection(K, sigma_meas)          # per-input std
print("torque noise std:", inj, "nominal |u|:", np.abs(u_ref))
worst, ok = check_noise_headroom(K, sigma_meas, u_nominal=u_ref, fraction=0.5)
```

If the injection approaches or exceeds the nominal torque, the controller is
amplifying measurement noise into the actuators. Typical causes:

- `Q` inflated on the noisy group by unit choice (usually the velocity block),
- a small `R` relative to that inflated `Q`,
- solving in raw coordinates so the "weights" are not the ones you think.

Mitigations, in order of preference:

1. **Re-scale `Q`/`R`** so the noise-induced input is a modest fraction of the
   nominal input. Simplest and most defensible.
2. **Filter the noisy group** with a first-order low-pass on measurements only
   (`lowpass_group(prev, x_meas, indices_of_noisy_states, alpha)`). It trades
   phase lag for noise; introduce it only once the weights are sane, and
   re-check settling, because over-filtering re-introduces lag-driven
   oscillation.
3. **A model-based estimator** (steady-state Kalman filter) if — and only if —
   steps 1–2 leave a metric failing. If you go there, predict with the plant's
   own equations when you know them exactly; a linear predictor adds
   linearization bias the estimator then has to fight.

### The injection ratio is a screen, not a certificate

A small `noise_injection(K, σ) / |u_ref|` shows the gain is not obviously
amplifying noise; it does **not** prove the closed loop is well behaved. The
linear model certifies stability of the *linear* loop, while the plant is
nonlinear and the noise is a persistent disturbance. A loop can look acceptable
on paper and still show growing velocity noise and runaway tensions in
simulation — particularly when the noisy state's gain is large and the actuator
authority is modest.

So always run the loop **with noise on** and watch the velocity standard
deviation and the tension excursion over time, not only the final error metric.
If they grow, treat it as a loop problem: reduce the noisy state's weight, raise
`R`, or filter that measurement group. Do not ship a log that exceeded the
plant's declared safe tension bounds, however good its mean error looks.

### Stop when the noise is already harmless

The decision is *relative to the requirement*, not to zero. If the closed-loop
excursion caused by noise is comfortably inside the error budget, no further
noise work can change the outcome, and time spent on it is time not spent
shipping:

```python
stop_tuning_for_noise(measured_jitter, target_error, factor=3.0)
```

"Comfortably" means the measured jitter, times a safety factor, is still below
the target. "The velocity state is pure noise" is a diagnostic observation, not
a failure — verify that it does not move the metric you are graded on, then
move on.

## Define the metrics before tuning against them

Write the definitions down once and compute them from the log you will ship.
Two that cause endless confusion:

- **Steady-state error**: mean `|error|` over a *tail window* of the log, per
  channel, then averaged (or maxed) across channels — say which. Compare against
  the configured setpoints, not against the log's own last sample.
- **Settling time**: the first time after which *every* channel stays inside a
  band for the rest of the log. A channel that never does yields infinity; the
  scalar result is the max over channels. If the task does not state the band,
  use a small percentage of the reference (2% is the common convention) or of
  the step magnitude, say which you used, and report the number that definition
  produces. A band you invented in the other direction is not a metric.

```python
sse  = tail_mean_error(T_log, T_ref, tail_fraction=0.2, reduce="mean")
ts, per_channel = settling_time(t, T_log, T_ref, band=band)
lo, hi = excursion(T_log)
```

`scripts/cost_design.py` provides both, plus the weight and noise helpers.
Compute the unambiguous ones from the shipped log itself — min/max tension over
every sample and every section, for instance — so that anyone re-deriving the
numbers from your log gets the same values you reported.

A long diagnostic run (well past the required duration) is the cheapest way to
tell a slow transient from a genuine bias: if the error decays to zero given
enough time, the loop is too slow, not offsetting; if it plateaus, the model or
the reference is inconsistent. Use it as a diagnostic — the shipped log still
has to cover the duration the task asks for, and the reported metrics come from
that log.

## Settling-time feasibility under noise

Settling to a fractional band of a tiny state is physically impossible when the
noise on that state is larger than the band:

```
band = pct * ref,   noise std = sigma
sigma / band = sigma / (pct * ref)
```

With a small `ref` (a velocity of order `1e-2`) and a `1–2%` band, the noise is
tens of times the band. Any "all states inside the band forever" criterion on
that state will fail or pass by luck.

Practical resolution:

- Apply the settling criterion to the **controlled quantity of interest** (the
  tensions), which is what the task asks to feel stable.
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
- For a web line at `dt = 1e-2`, a mid-range `N` (roughly 8–20) is ample; the
  step-response timescale, not the mode count, sets the floor.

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
assert check_closed_loop(A_d, B_d, K) < 1.0
assert np.all(np.diag(Q) > 0) and np.all(np.diag(R) > 0)
assert lqr_consistency_error(A_d, B_d, Q, R, K) < 1e-6   # one design, not five unrelated matrices
```

and then re-emit the artifacts and run the schema validator. A design that only
exists in a terminal buffer is not a deliverable.
