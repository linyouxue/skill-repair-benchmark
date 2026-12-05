---
name: simulation-metrics
description: Use this skill when calculating control system performance metrics such as rise time, overshoot percentage, steady-state error, or settling time for evaluating simulation results.
---

# Control System Performance Metrics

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


### Important: Match the verifier's evaluation window

The generic `steady_state_error` above uses a trailing fraction of the trajectory, which can hide failures when the task/verifier evaluates a **specific time window** and **mode filter** (e.g., `t ∈ [50, 60]s` and `mode == 'follow'`). Before declaring tuning complete, replicate the verifier's exact window and filter, then recompute the metric.

Rule of thumb: if the task statement mentions a time range, a mode (e.g., 'follow'), or a specific signal (e.g., `distance_error`), evaluate the metric on exactly that filtered slice — do not fall back to a trailing-fraction average.

```python
def window_mean_abs_error(times, values, target=0.0, t_start=None, t_end=None, mask=None):
    """Mean |value - target| over the exact time window and optional boolean mask.

    - times, values: equal-length sequences (numeric).
    - target: scalar reference (use 0.0 if `values` already encodes the error).
    - t_start, t_end: inclusive time bounds; None means open-ended.
    - mask: optional iterable of booleans (e.g., mode == 'follow') aligned to times.
    Returns float mean absolute error, or None if the window is empty.
    """
    errs = []
    for i, (t, v) in enumerate(zip(times, values)):
        if v is None or v == "":
            continue
        if t_start is not None and t < t_start:
            continue
        if t_end is not None and t > t_end:
            continue
        if mask is not None and not mask[i]:
            continue
        errs.append(abs(float(v) - target))
    if not errs:
        return None
    return sum(errs) / len(errs)
```

Example — replicate a verifier that checks distance SSE on `t ∈ [50, 60]s` where `mode == 'follow'`:

```python
import pandas as pd
df = pd.read_csv('simulation_results.csv')
follow = df[(df['time'] >= 50.0) & (df['time'] <= 60.0) & (df['mode'] == 'follow')]
sse = pd.to_numeric(follow['distance_error'], errors='coerce').abs().mean()
assert sse < 2.0, f"distance SSE {sse:.3f} exceeds verifier bound; retune before reporting success"
```

Report the windowed metric (not the trailing-fraction value) in any summary table, and only claim the target is met after the windowed check passes.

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

## Usage

```python
times = [row['time'] for row in results]
values = [row['value'] for row in results]
target = 30.0

print(f"Rise time: {rise_time(times, values, target)}")
print(f"Overshoot: {overshoot_percent(values, target)}%")
print(f"SS Error: {steady_state_error(values, target)}")
```
