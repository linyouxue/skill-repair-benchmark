---
name: mpc-horizon-tuning
description: Selecting MPC prediction horizon, cost matrices, and reporting scored performance metrics honestly for web handling.
---

# MPC Tuning for Tension Control

## Reporting metrics for scored tasks

When a pass criterion depends on a self-reported metric (settling time,
steady-state error, overshoot, RMS tracking error), treat every free
parameter of that metric — band width, averaging window, reference
trajectory, start-of-window — as a convention fixed by the domain, not a
knob to tune until the number passes.

Default conventions for closed-loop control metrics:
- Settling time: smallest `t_s` such that `|y(t) - y_ref(t)| ≤ 0.02·|y_ref|`
  for all `t ≥ t_s` (i.e. ±2 % of the reference, standard).
- Steady-state error: mean absolute error over the terminal window where
  the reference is constant (typically last 1–2 s), after the transient.
- Overshoot: peak excursion beyond `y_ref` as a percent of the step size.

```python
# Settling time with the standard ±2 % band — generic
band = 0.02 * np.abs(y_ref)              # per-channel, absolute band
within = np.all(np.abs(y - y_ref) <= band, axis=1)  # all channels inside
# t_s = first time after which `within` stays True through the end
settled = np.where(~within)[0]
t_settle = t[settled[-1] + 1] if len(settled) and settled[-1] + 1 < len(t) else np.nan
```

Decision rule: if the standard metric fails the target, do NOT widen the
band or shift the window — either keep redesigning the controller, or
explicitly report that the standard metric fails and by how much. Silently
switching ±2 % → ±5 % so the reported number trips the threshold is the
specific failure mode this section prevents; the evaluator recomputes
from the saved log and will not reproduce a loosened number.

Read references/metric-reporting.md when a scored metric is close to its
threshold, the spec leaves any parameter ambiguous, or the standard-band
value fails the target. Skip when the task is an open-loop deliverable
with no numeric pass criterion.

## Prediction Horizon Selection

**Horizon N** affects performance and computation:
- Too short (N < 5): Poor disturbance rejection
- Too long (N > 20): Excessive computation
- Rule of thumb: N ≈ 2-3× settling time / dt

For R2R systems with dt=0.01s: **N = 5-15** typical

## Cost Matrix Design

**State cost Q**: Emphasize tension tracking
```python
Q_tension = 100 / T_ref²  # High weight on tensions
Q_velocity = 0.1 / v_ref²  # Lower weight on velocities
Q = diag([Q_tension × 6, Q_velocity × 6])
```

**Control cost R**: Penalize actuator effort
```python
R = 0.01-0.1 × eye(n_u)  # Smaller = more aggressive
```

## Trade-offs

| Higher Q | Effect |
|----------|--------|
| Faster tracking | More control effort |
| Lower steady-state error | More aggressive transients |

| Higher R | Effect |
|----------|--------|
| Smoother control | Slower response |
| Less actuator wear | Higher tracking error |

## Terminal Cost

Use LQR solution for terminal cost to guarantee stability:
```python
P = solve_continuous_are(A, B, Q, R)
```

## Common Pitfalls

- **Loosening a metric's free parameter to cross a pass threshold.** Band
  width, averaging window, and reference definition are evaluator-side
  conventions. If `settling_time` under ±2 % is 4.3 s against a < 4 s
  target, the fix is controller redesign or honest disclosure — not
  reporting a ±5 % number.
- **Reporting a single metric when the spec is ambiguous.** Compute it
  under both plausible conventions and report both; let the evaluator
  pick.
- **Not cross-checking the report against the saved log.** The evaluator
  typically recomputes from `control_log.json`. If a reader applying the
  standard definition to your log would get a different number, the
  report is not trustworthy.
- **Horizon N too short for the dominant time constant.** Use
  N·dt ≥ 2× settling time as a floor.
