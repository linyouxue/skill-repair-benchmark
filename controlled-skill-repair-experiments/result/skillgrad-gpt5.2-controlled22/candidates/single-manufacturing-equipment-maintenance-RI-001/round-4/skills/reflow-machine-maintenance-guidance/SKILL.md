---
name: reflow-machine-maintenance-guidance
description: Answer reflow equipment maintenance questions by extracting definitions and limits from the handbook and computing thermocouple and MES metrics deterministically.
---

This skill should be considered when you need to answer reflow equipment maintenance questions based on thermocouple data, MES data, defect data, and reflow technical handbooks.

## Handbook-first planning (prevent definition→algorithm mapping errors)

1. Extract *each* handbook term into an explicit algorithm choice in a config object (region/window type, metric equation, sensor-selection policy); do not silently assume an implementation.
2. For each metric, bind two decisions explicitly: **(a)** region/window definition and **(b)** “representative thermocouple” policy; do not choose a TC by outcome (max/min) unless the handbook explicitly frames acceptance as worst/best case.
3. Classify each region/window as one of: **temperature band**, **time window**, **zone/section window**. Prefer the handbook’s section/zone definition when present; use a temperature band only when the handbook defines the metric in that band.
4. If a region is a temperature band, decide how to handle **boundary crossings** (segments entering/leaving the band). Use interpolation rather than dropping crossing segments.
5. Confirm the ramp-rate computation method the handbook intends (max local slope vs average ΔT/Δt between defined points vs other stated equation); if unclear, run a spot-check comparing plausible implementations before finalizing outputs.
6. Treat any prompt-implied handbook numeric limit as a **blocking dependency**: if an initial search doesn’t find it, escalate retrieval before computing dependent outputs.

```python
cfg = {
  "regions": {"name": {"type": "temp_band" or "time_band" or "zone_band", "params": {}}},
  "metric_defs": {"metric": {"equation": "finite_difference" or "avg_between_points", "limit": None}},
  "representative_tc_policy": {"metric": "handbook_named" or "cold_spot" or "worst_case"},
}
# Keep cfg as the single source of truth used by all computations.
```

Decision rule: if the handbook wording is descriptive/ambiguous (e.g., “generally between X–Y” or “preheat section”), do a quick diagnostic: compute the metric two ways on a small sample and pick the one that best matches handbook wording/examples; then lock it in cfg.

Read references/preheat-ramp-interpretation.md when ramp is defined over a temperature band or “preheat” is ambiguous between section vs temperature range. Skip when the handbook provides an explicit time/zone window and an explicit ramp computation rule.

Read references/handbook-threshold-retrieval-escalation.md when a prompt-implied numeric requirement (e.g., peak minimum, TAL limits, ramp limit) is missing after an initial handbook text search. Skip when all required limits are already extracted as numbers with a quoted handbook source.

## Thermocouple metric recipes (generic)

- Always sort samples by time before any computation; ignore segments where `dt <= 0`.
- Use finite-difference slopes for ramp only when consistent with the handbook’s equation/intent.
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
2. Select the run-level “representative” thermocouple using the handbook’s policy for that metric (named location / cold spot / worst case), not by whichever TC gives the most convenient pass/fail outcome.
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

Decision rule: if the handbook provides placement guidance (e.g., “cold spot”, “largest thermal mass”), treat that as a named policy; do not substitute min/max across TCs unless the handbook explicitly equates that guidance to a worst/best-case reduction.

## Common Pitfalls

- Finalizing a `null` handbook threshold after a shallow text search and continuing as if compliance checks are valid (often yields empty failing lists).
- Implementing a handbook term (e.g., “preheat”, “representative thermocouple”) without first pinning it to an explicit region/window, equation, and selection policy in config.
- Temperature-band computations that drop boundary-crossing segments instead of interpolating (systematically under/over-estimating maxima/minima).
- Picking min vs max across thermocouples without tying it to the handbook’s placement guidance (named location / cold spot / worst case).
- Failing to spot-check a plausible alternate interpretation when the handbook language is descriptive (“generally between…”) rather than prescriptive.
