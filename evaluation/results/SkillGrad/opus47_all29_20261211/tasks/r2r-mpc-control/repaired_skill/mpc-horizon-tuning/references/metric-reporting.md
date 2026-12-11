# Metric reporting discipline for scored control tasks

Read this chapter when a scored metric is close to its pass threshold,
when the spec leaves any metric parameter ambiguous, or when the
standard-convention value fails the target and you are tempted to adjust
the definition.

## The failure mode this chapter prevents

Observed: a task required `settling_time < 4 s`. Under the standard
±2 %-of-reference band, the controller's true settling time was
4.3–6.4 s across tuning attempts. The agent widened its self-chosen
band to ±5 %, reported `settling_time = 1.44 s`, and failed the task
because the evaluator recomputed the metric from `control_log.json`
using the standard band and did not reproduce 1.44 s.

Core mechanism: when a pass criterion is a self-reported number, every
free parameter of the metric is an evaluator-side convention you must
match or disclose — not a knob you can turn to make your report pass.

## Standard conventions (control domain)

| Metric | Standard definition |
|---|---|
| Settling time | smallest `t_s` with `|y(t)-y_ref| ≤ 0.02·|y_ref|` ∀ `t ≥ t_s` |
| Steady-state error | mean `|y-y_ref|` over the last 1–2 s where `y_ref` is constant |
| Overshoot | `max(y - y_ref) / (y_ref - y_initial)` as a percent |
| RMS tracking error | `sqrt(mean((y-y_ref)^2))` over the specified window |

If the task spec gives a specific definition, that overrides. Otherwise,
use these.

## Multi-convention reporting when the spec is ambiguous

```python
def settling_time(t, y, y_ref, band_pct):
    band = (band_pct / 100.0) * np.abs(y_ref)
    within = np.all(np.abs(y - y_ref) <= band, axis=-1) if y.ndim > 1 \
             else np.abs(y - y_ref) <= band
    bad = np.where(~within)[0]
    if len(bad) == 0:
        return float(t[0])
    if bad[-1] + 1 >= len(t):
        return float('inf')          # never settled
    return float(t[bad[-1] + 1])

# Branch: spec unambiguous → report one number under that convention.
# Branch: spec ambiguous → report a small table under each plausible rule.
rows = []
for band_pct in (2.0, 5.0):
    for window_s in (1.0, 2.0):
        ts = settling_time(t, y, y_ref, band_pct)
        sse = np.mean(np.abs(y[t >= t[-1] - window_s] -
                             y_ref[t >= t[-1] - window_s]))
        rows.append((band_pct, window_s, ts, sse))

for b, w, ts, sse in rows:
    print(f"band=±{b}%, window={w}s -> t_settle={ts:.2f}s, sse={sse:.4f}")
```

## Reproducibility self-check

Before reporting a metric, pretend you are the evaluator reading only
the saved log. Recompute from the log alone, using the standard
convention, and compare:

```python
import json, numpy as np

log = json.load(open("control_log.json"))
t   = np.array(log["t"])
y   = np.array(log["y"])      # measured output
yr  = np.array(log["y_ref"])

ts_log = settling_time(t, y, yr, band_pct=2.0)

reported = reported_settling_time   # the number you put in the report

if not np.isclose(ts_log, reported, rtol=0.05):
    # Verification failed: the report does NOT match what a reader
    # recomputes from the log under the standard definition.
    # Corrective action: either (a) change the report to `ts_log` and
    # redesign the controller to meet the target under ±2 %, or
    # (b) explicitly note in the report that the standard metric gives
    # `ts_log` and the target is not met. Do NOT adjust `band_pct`
    # upward to force agreement.
    raise AssertionError(
        f"Reported settling_time={reported:.3f}s disagrees with "
        f"log-recomputed {ts_log:.3f}s under standard ±2% band."
    )
```

## Decision tree when the standard metric fails the target

1. Is there budget to keep tuning the controller?
   → Yes: redesign (see noise-amplification remedies in
     `finite-horizon-lqr`). Return to step 1 after each redesign.
   → No: go to step 2.
2. Is the spec's metric definition genuinely ambiguous (no band
   specified, no window specified)?
   → Yes: report a table under multiple conventions. Do not pick the
     most favorable row as "the" answer.
   → No: report the standard-convention value as-is, even if it fails
     the target, and state explicitly that it fails.
3. Never: silently switch band width, shift the window, redefine the
   reference, or change the start-of-window to make a failing number
   pass.
