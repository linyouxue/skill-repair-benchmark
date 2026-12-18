---
name: integral-action-design
description: Adding integral (offset-free) action to an MPC/LQR loop only when the residual offset is structural — after an equilibrium-consistent feedforward — with correct sign, leak, anti-windup and interaction checks against noise.
---

# Integral Action for Offset-Free Control

## Decide first whether you need it

Integral action is a targeted fix for *structural* offset — a persistent
steady-state error the feedback law cannot remove. It is not the first remedy for
"the error does not go to zero", because several other causes look identical on
a single steady-state number and each has a cheaper fix.

Try these **in order**, and only keep the integrator if the offset survives:

1. **Feedforward consistent with the plant's actual equilibrium.** Recompute the
   reference state and equilibrium input from the same boundary/constants the
   plant's integrator uses, not from a helper that assumes a different one. A
   feedforward computed at a boundary the plant does not use produces a
   constant drift; the resulting offset looks exactly like a gain problem and is
   removed completely by fixing the feedforward — an integrator would merely
   cancel it, at the cost of windup risk.
2. **Non-truncated gain** (DARE terminal cost) and **tracking form**
   (`u = u_ref - K(x - x_ref)`), see `finite-horizon-lqr`.
3. **Weights matched to units and noise** (`mpc-horizon-tuning`).

| Symptom | Real cause | Remedy |
|---------|-----------|--------|
| Multi-unit offset from the first run | truncated gain (`P_N = Q`) | terminal cost from DARE |
| Offset that scales with `u_ref` | gain applied to raw `x`, not `x - x_ref` | tracking form |
| Constant offset present even at the reference point | reference is not the plant's equilibrium | equilibrium-consistent feedforward, then affine term |
| Persistent oscillation that never decays, mean error small | measurement noise amplified by the gain | rescale `Q`/`R`, see `mpc-horizon-tuning` |
| Offset only during a setpoint step, gone afterwards | finite horizon / manoeuvre lag | not offset — let it settle |

Test before adding an integrator: run the closed loop **with measurement noise
switched off** and with a correct equilibrium. If the residual is still large,
fix the model, the feedforward or the gain; an integrator would only mask it.
If the noise-free residual is small and a noisy run shows a small bias, integral
action (carefully) may be legitimate.

## Baseline: correct DC gain is usually enough

With a non-truncated gain, the correct tracking form and an equilibrium-consistent
feedforward, the closed loop already has small steady-state error for the
modelled disturbance. Add integral action from a known-good baseline, never as
the first step, so its marginal contribution can be measured.

## Implementation

Torque-type actuator, error defined as `e = ref - measured`:

```python
u_I = gamma * u_I + c_I * dt * e          # accumulate ref - measurement
u_I = np.clip(u_I, -cap, cap)             # anti-windup
u   = u_ref + u_MPC + u_I
```

**Sign matters and is a frequent bug.** With the recursion's stabilizing `K`
and `u = u_ref - K(x - x_ref)`, the correction pushes in the direction that
*reduces* the error. The integrator must push the same way — i.e. accumulate the
error with a sign that adds to the correcting direction. A sign flip gives a
controller that chases its own error: error grows, `u_I` rails at `±cap`, and
the loop runs away (usually within a few tenths of a second).

Do not reason about the sign from the equations alone; it depends on whether
your `e` is `ref - meas` or `meas - ref`, and on the sign convention of the
dynamics (e.g. `dv/dt = ... + (R/J)u` means positive `u` raises velocity, which
*raises* one tension row and *lowers* another). Test it:

```python
# hold a small constant error and check the integral term drives u toward the
# direction that would reduce that error
u_I = np.zeros(nu)
for _ in range(50):
    u_I = gamma * u_I + c_I * dt * e_constant
# u_I must now have the same sign pattern as the controller's corrective term
```

`integral_sign_test(...)` in the script does this against the real plant step.

### Parameters

- `gamma` (leak, 0.9–0.999): `1.0` is a pure integrator and winds up; a small
  leak is safer and costs only a tiny residual offset.
- `c_I`: start small. Values in the 0.1–0.5 range are aggressive on a fast
  `dt = 1e-2` loop; try 0.01–0.1 first and increase only if the offset persists.
  Well-tuned integral action removes offset in a few tenths of a second; if it
  needs a large gain, the baseline is broken.
- `cap`: set from the actuator's real authority (a few times `|u_ref|`), not an
  arbitrary large number. A cap far above the nominal torque does nothing, and
  one well below it makes the integrator permanently saturated.

### Anti-windup

Clip the term, not just the applied input; and freeze integration while the
total input is saturated:

```python
if np.any(np.abs(u_total) >= u_limit) and np.sign(u_I) == np.sign(u_total - u_I):
    u_I = u_I_prev            # do not integrate further into saturation
else:
    u_I = gamma * u_I_prev + c_I * dt * e
```

## Interaction with the other skills

- **With truncated gains:** an integrator hides the offset but cannot restore the
  missing phase/gain margin. The loop stays fragile; long runs or larger
  setpoint steps expose it as slow oscillation (period of several seconds in
  web-line evidence), which is easy to misread as "the integrator is
  oscillating" and then detune.
- **With noise:** the integrator integrates noise. On a state whose noise is
  comparable to its signal, integral gain turns that noise into a random walk on
  the actuator. If the noise-to-signal ratio of a state is near 1, filter or
  exclude that state from the integral error, or do not integrate.
- **With a moving reference:** integrate `e` relative to the *current*
  reference, and reset or preload the integrator on a setpoint change if the
  step is large enough that the transient would otherwise wind it up.
- **With an estimator:** integrate the error of the *estimate*, not of the raw
  measurement, or the integrator re-injects the measurement noise the estimator
  was introduced to remove.

## Per-section form

```python
for i in range(n_sections):
    e_i = x_ref[i] - x[i]
    u_I[i] = gamma * u_I[i] + c_I * dt * e_i
u_I = np.clip(u_I, -cap, cap)
```

Keep one integrator per actuator whose output you want offset-free. Integrating
every state (including velocities you did not ask to track precisely) injects
noise into actuators whose tension loop already has enough authority.

## Validate

```python
# 1. noise-free run: offset should be small BEFORE integral is enabled
# 2. enable integral: offset should shrink, not oscillate
# 3. noisy run: torque log should not show growing or rail-hitting u_I
# 4. step the target: no long-period oscillation, settling should improve
```

If step 4 makes settling *worse* than step 1, the integrator is compensating a
defect that lives in the gain, the feedforward or the model. Go back to those,
and remember that the shipped artifact set must be regenerated after you turn
the integrator off again.

`scripts/integral_action.py` provides a signed, leaky, anti-windup integrator
with the sign self-test built in.
