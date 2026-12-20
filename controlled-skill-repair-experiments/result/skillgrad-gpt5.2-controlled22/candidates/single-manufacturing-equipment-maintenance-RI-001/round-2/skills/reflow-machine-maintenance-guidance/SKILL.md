---
name: reflow-machine-maintenance-guidance
description: Answer reflow equipment maintenance questions by extracting definitions and limits from the handbook and computing thermocouple and MES metrics deterministically.
---

This skill should be considered when you need to answer reflow equipment maintenance questions based on thermocouple data, MES data, defect data, and reflow technical handbooks.

## Handbook-first planning (prevent definition→algorithm mapping errors)

1. Extract *each* handbook term into an explicit algorithm choice in a config object (region/window type, metric equation, sensor-selection policy); do not silently assume an implementation.
2. Classify each region/window as one of: **temperature band**, **time window**, **zone/section window**. Prefer the handbook’s section/zone definition when present; use a temperature band only when the handbook defines the metric in that band.
3. If a region is a temperature band, decide how to handle **boundary crossings** (segments entering/leaving the band). Use interpolation rather than dropping crossing segments.
4. Bind “representative thermocouple” to the handbook’s placement guidance for the *specific metric* (cold spot vs worst-case heating rate), and define deterministic tie-breaks.

```python
cfg = {
  "preheat_region": {"type": "temp_band" or "time_band" or "zone_band", "params": {}},
  "metric_defs": {"ramp": {"limit": None, "equation": "finite_difference"}},
  "representative_tc_policy": {"ramp": "handbook_named"},
}
# Keep cfg as the single source of truth used by all computations.
```

Decision rule: if the handbook wording is ambiguous (e.g., “generally between X–Y” vs “the preheat section”), run a small spot-check comparing two plausible implementations and pick the one that matches the handbook intent.

Read references/preheat-ramp-interpretation.md when ramp is defined over a temperature band or “preheat” is ambiguous between section vs temperature range. Skip when the handbook provides an explicit time/zone window and an explicit ramp computation rule.

## Thermocouple metric recipes (generic)

- Always sort samples by time before any computation; ignore segments where `dt <= 0`.
- Use finite-difference slopes for ramp unless the handbook specifies a different equation.
- Use linear interpolation for any “time above/below threshold” metric.

```python
import numpy as np

def iter_segments(df_one_tc):
    g = df_one_tc.sort_values("time_s")
    t = g["time_s"].to_numpy(float)
    y = g["temp_c"].to_numpy(float)
    for i in range(1, len(g)):
        t0, t1 = t[i-1], t[i]
        y0, y1 = y[i-1], y[i]
        if t1 > t0:
            yield t0, t1, y0, y1

def slope(y0, y1, t0, t1):
    return (y1 - y0) / (t1 - t0)
```

## Run-level reduction across thermocouples (representative sensor)

1. Compute the metric per thermocouple first.
2. Select the run-level “representative” thermocouple using the handbook’s policy for that metric (e.g., cold spot → minimum peak/TAL; heating-rate risk → maximum ramp).
3. Apply deterministic tie-breaks when multiple thermocouples have the same metric value (e.g., pick smallest `tc_id`).

```python
def pick_representative(items, mode="max"):
    # items: list of (tc_id, value) with value not None
    if not items:
        return None, None
    if mode == "max":
        return sorted(items, key=lambda x: (-x[1], x[0]))[0]
    return sorted(items, key=lambda x: (x[1], x[0]))[0]
```

Decision rule: do not default to worst-case across thermocouples unless the handbook explicitly frames the metric as a limiting/worst-case measurement.

## Common Pitfalls

- Implementing a handbook term (e.g., “preheat”, “representative thermocouple”) without first pinning it to an explicit region/window and selection policy in config.
- Temperature-band computations that drop boundary-crossing segments instead of interpolating (systematically under/over-estimating maxima/minima).
- Picking min vs max across thermocouples without tying it to the handbook’s “cold spot” vs “worst case” guidance.
- Failing to spot-check a plausible alternate interpretation when the handbook language is descriptive (“generally between…”) rather than prescriptive.
