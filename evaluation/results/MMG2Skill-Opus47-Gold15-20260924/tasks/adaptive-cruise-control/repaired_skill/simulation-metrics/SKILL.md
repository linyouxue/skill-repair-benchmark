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
## Distance Steady-State Error
A distance SSE must be measured where following is physically possible — i.e. where the ego can actually hold the headway gap. Two things ruin a naive whole-run number:
1. Rows with no lead vehicle (cruise) have no distance error at all; they must be excluded, not counted as zero.
2. When the recorded lead is *faster than the set speed*, the gap grows unboundedly by construction. No PID can track it; averaging over those rows measures the disturbance, not the controller.
Restrict the metric to rows where the lead is present *and* the ego is not speed-limited by the lead — e.g. `lead_speed < set_speed - 1`. Report the window explicitly:
```python
mask = df['distance'].notna() & (df['lead_speed'] < set_speed - 1.0)
dist_sse = df.loc[mask, 'distance_error'].abs().mean()
print(f"Distance SSE over {mask.sum()} steady-follow rows: {dist_sse:.3f}")
```
State the restriction in `acc_report.md` (window definition and row count) rather than presenting the number as a whole-run SSE.
## Minimum Distance
Report `min(distance)` over rows where the lead exists — this is a safety constraint, so include the transient and emergency segments even though the SSE excludes them.
## Usage
```python
times = [row['time'] for row in results]
values = [row['value'] for row in results]
target = 30.0
print(f"Rise time: {rise_time(times, values, target)}")
print(f"Overshoot: {overshoot_percent(values, target)}%")
print(f"SS Error: {steady_state_error(values, target)}")
```
## Compute Metrics From the Produced Artifact
After `simulation.py` writes `simulation_results.csv`, recompute every reported metric by reading that CSV back — not from in-memory tuning state. This catches column-order, rounding, and blank-field mistakes and guarantees the report describes the file actually delivered.
