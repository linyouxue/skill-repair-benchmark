---
name: simulation-metrics
description: Use this skill when calculating control system performance metrics such as rise time, overshoot percentage, steady-state error, settling time, minimum separation, or time-to-collision statistics for evaluating simulation results and scoring candidate gains.
---

# Control System Performance Metrics

## Rule Zero: Evaluate a Metric Where It Is Defined

Most wrong "PASS" and wrong "FAIL" verdicts come from measuring over the wrong span of the trace,
not from the arithmetic. Before computing anything, decide the evaluation window and write it down:

- **Speed metrics** are only meaningful while the ego is actually trying to reach the set speed —
  i.e. the stretch with no lead vehicle, or before the lead becomes relevant. Averaging the speed
  error over segments where a slower lead legitimately holds the ego below the setpoint measures
  the scenario, not the controller.
- **Distance metrics** are only meaningful while the ego is genuinely following: the lead is present,
  the ego is not speed-limited by the setpoint, and the follower loop has had time to settle. A lead
  that accelerates away faster than the setpoint, or that brakes hard enough to trigger emergency
  mode, produces a large gap error that no gains can remove; including it makes every gain look
  identical and the search "fail".
- **Safety metrics** (minimum distance, minimum TTC) are evaluated over the whole horizon, including
  transients and emergency braking, because that is exactly where they matter.

State the window in the report next to the number ("steady-state distance error over 40-70 s of
sustained following"), and use the same window when scoring gains offline so a run cannot pass the
report while failing the search.

## Rise Time

Time for system to go from 10% to 90% of target value.

```python
def rise_time(times, values, target):
    """Calculate rise time (10% to 90% of target)."""
    t10 = t90 = None

    for t, v in zip(times, values):
        if t10 is None and v >= 0.1 * target:
            t10 = t
        if t90 is None and v >= 0.9 * target:
            t90 = t
            break

    if t10 is not None and t90 is not None:
        return t90 - t10
    return None
```

When the initial value is itself above 10% of target, the 10% crossing is the first sample — the
metric then effectively reports "time to 90%", which is still the conventional reading. If the plant
is acceleration-limited, the rise time is dominated by the ramp, so a very clean value (e.g. exactly
90% of the theoretical ramp duration) is a sign the controller was saturated the whole way, not that
it is fast.

## Overshoot

How much response exceeds target, as percentage.

```python
def overshoot_percent(values, target):
    """Calculate overshoot percentage."""
    max_val = max(values)
    if max_val <= target:
        return 0.0
    return ((max_val - target) / target) * 100
```

Compute it over the same window as the rise time; a global maximum that includes a later
re-acceleration event after the lead disappears is not an overshoot of the initial step.

## Steady-State Error

Difference between target and final settled value.

```python
def steady_state_error(values, target, final_fraction=0.1):
    """Calculate steady-state error using final portion of data."""
    n = len(values)
    start = int(n * (1 - final_fraction))
    final_avg = sum(values[start:]) / len(values[start:])
    return abs(target - final_avg)
```

For a signal with several regimes, "the final portion" is rarely steady. Prefer an explicit window,
and for a tracking error mean the signed error over that window so opposing deviations cannot cancel:

```python
def ss_error_in_window(times, errors, start, end):
    window = [e for t, e in zip(times, errors) if start <= t <= end and e is not None]
    return abs(sum(window) / len(window)) if window else None
```

## Minimum Separation and TTC

Safety targets such as "minimum distance > X m" are minima over the simulated gap, not over the
safe-distance target:

```python
def minimum_gap(rows, distance_key='distance'):
    gaps = [r[distance_key] for r in rows if r[distance_key] is not None]
    return min(gaps) if gaps else None
```

Never let missing/blank values coerce into the minimum: `min()` over a list containing `None` raises,
and treating a blank as `0` reports a collision that never happened. Filter first (see the
`csv-processing` skill for the same problem on load).

## Settling Time

Time to stay within tolerance band of target.

```python
def settling_time(times, values, target, tolerance=0.02):
    """Time to settle within tolerance of target."""
    band = target * tolerance
    lower, upper = target - band, target + band

    settled_at = None
    for t, v in zip(times, values):
        if v < lower or v > upper:
            settled_at = None
        elif settled_at is None:
            settled_at = t

    return settled_at
```

With a tolerance band this tight, floating-point noise in an integrating plant can make a value
oscillate across the boundary forever and return `None`. If the trace is numerically converged, floor
the band at a small absolute epsilon before concluding the system never settles.

## Scoring Candidate Gains Offline

Use a key that is *defined* for every run, rather than extrema over unstable lists:

```python
def score_key(metrics, targets):
    """Lower is better. Counts violated targets, then sums normalised error."""
    violations = 0
    penalty = 0.0
    for name, (good_direction, limit) in targets.items():
        value = metrics.get(name)
        if value is None:
            violations += len(targets)
            continue
        err = (value - limit) if good_direction == 'max' else (limit - value)
        if err > 0:
            violations += 1
            penalty += err / max(abs(limit), 1e-9)
    return violations, penalty
```

Tuple comparison of `(violations, penalty, secondary_metric)` ranks feasible solutions first and then
prefers the least-bad margins, so a search never returns a "best" that violates a hard limit only
because nothing better existed. Record the full metric dict for every candidate so a bad winner can
be explained afterwards.

Other pitfalls when scoring many runs:

- **State leaks between runs.** Controllers, integrators, and gap state must be reconstructed per
  run; reusing an object across candidates makes later candidates inherit earlier history and the
  scores lose meaning.
- **Scoring the transients.** Score on the settled window (above); score safety on the whole run.
- **A score that is identical across a whole sweep** means the metric is insensitive to the parameter
  or the window is dominated by something unrelated - stop sweeping and inspect the trace.

## Usage

```python
times = [row['time'] for row in results]
values = [row['value'] for row in results]
target = 30.0

print(f"Rise time: {rise_time(times, values, target)}")
print(f"Overshoot: {overshoot_percent(values, target)}%")
print(f"SS Error: {steady_state_error(values, target)}")
```

## Supporting Files

- `reference/metrics.py` — the functions above plus window helpers and a constraint-counting score
  key, with no scenario numbers baked in.
