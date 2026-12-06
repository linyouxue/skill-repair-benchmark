---
name: reflow-machine-maintenance-guidance
description: Guidance for answering reflow equipment maintenance questions using thermocouple, MES, and handbook-defined limits with cross-validation.
---

# Reflow Machine Maintenance Guidance

## Workflow: retrieve → compute → cross-validate

1. Identify which inputs govern each answer (handbook limits vs. MES metadata vs. thermocouple traces) and write down the required outputs before calculating.
2. Extract the smallest set of numeric limits/regions/windows from the handbook into a structured config object.
3. Compute run-level metrics deterministically (sorted samples, stable tie-breaks, interpolation for threshold timing).
4. Cross-validate the computed results against both the handbook constraints and visible dataset coverage (every required ID represented; outputs sorted as requested).

```python
cfg = {"limits": {}, "regions": {}, "windows": {}, "margins": {}, "rules": {}}
# fill cfg from handbook, then use cfg consistently for all computations
```

Decision rule: when multiple handbook constraints apply, implement all and enforce the strictest (and comment the choice).

## Operation: compute ramp rate, TAL, peak, and feasibility metrics

Use finite differences for ramp, segment interpolation for time-above-threshold, and worst-case thermocouple selection aligned to the requirement (upper-bound vs. minimum/window).

```python
def segment_slope(dt, dT):
    return None if dt <= 0 else dT / dt

# worst-case selection: upper-bound requirement -> max metric; minimum/window -> min metric
chosen = sorted(metrics, key=lambda x: (-x["metric"], x["tc_id"]))[0]
```

Read references/reflow_profile_compliance.md when you must implement end-to-end reflow profile compliance outputs from CSV/PDF inputs.
Skip when the task is purely narrative maintenance guidance without dataset-backed computations.

## Common Pitfalls

- Treating handbook extraction/tool probing as completion instead of producing the requested deliverables.
- Using unstable ordering or missing tie-breaks when collapsing multiple thermocouples to a run-level result.
- Using point-counting instead of interpolation for time-above-threshold metrics.
