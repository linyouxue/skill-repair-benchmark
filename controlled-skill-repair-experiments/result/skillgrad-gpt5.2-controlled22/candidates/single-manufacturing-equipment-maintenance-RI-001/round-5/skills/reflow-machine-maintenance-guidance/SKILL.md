---
name: reflow-machine-maintenance-guidance
description: Answer reflow equipment maintenance questions by extracting definitions and limits from a handbook and computing thermocouple/MES metrics deterministically.
---

This skill should be considered when you need to answer reflow equipment maintenance questions based on thermocouple data, MES data, defect data, and reflow technical handbooks.

## Handbook-first planning (prevent definition→algorithm mapping errors)

1. Extract *each* handbook term into an explicit algorithm choice in a config object (region/window type, metric equation, sensor-selection policy); do not silently assume an implementation.
2. For each metric, bind three decisions explicitly: **(a)** region/window definition, **(b)** metric equation, and **(c)** “representative thermocouple” selection policy derived from handbook placement guidance.
3. Treat “representative thermocouple” as a **filter/priority over `tc_location`** (e.g., named location, cold spot, largest/smallest mass). Do not reduce across all thermocouples by min/max unless the handbook explicitly frames acceptance as worst/best case across sensors.
4. Classify each region/window as one of: **temperature band**, **time window**, **zone/section window**. Prefer the handbook’s section/zone definition when present; use a temperature band only when the handbook defines the metric in that band.
5. If a region is a temperature band, decide how to handle **boundary crossings** (segments entering/leaving the band). Use interpolation rather than dropping crossing segments.
6. Confirm the ramp-rate computation method the handbook intends (max local slope vs average ΔT/Δt between defined points vs other stated equation); if unclear, run a spot-check comparing plausible implementations before finalizing outputs.
7. Treat any prompt-implied handbook numeric limit as a **blocking dependency**: if an initial search doesn’t find it, escalate retrieval before computing dependent outputs.
8. Do not generalize a handbook statement scoped to a specific alloy/paste (e.g., a eutectic “~20°C above melting” note) into a universal rule (e.g., `required_min_peak = liquidus + margin`) unless the handbook explicitly presents it as a general margin-above-liquidus rule for the alloy in question.

```python
cfg = {
  "regions": {"name": {"type": "temp_band" or "time_band" or "zone_band", "params": {}}},
  "metric_defs": {"metric": {"equation": "finite_difference" or "avg_between_points", "limit": None}},
  "representative_tc_policy": {
    "metric": {
      "mode": "named_location" or "cold_spot" or "worst_case",
      "location_priority": [],  # ordered list of allowed tc_location labels
      "fallback": "any" or "worst_case",
    }
  },
}
# Keep cfg as the single source of truth used by all computations.
```

Decision rule: if the handbook wording is descriptive/ambiguous (e.g., “generally between X–Y” or “preheat section”), do a quick diagnostic: compute the metric two ways on a small sample and pick the one that best matches handbook wording/examples; then lock it in cfg.

Read references/preheat-ramp-interpretation.md when ramp is defined over a temperature band or “preheat” is ambiguous between section vs temperature range. Skip when the handbook provides an explicit time/zone window and an explicit ramp computation rule.

Read references/handbook-threshold-retrieval-escalation.md when a prompt-implied numeric requirement (e.g., peak minimum, TAL limits, ramp limit) is missing after an initial handbook text search. Skip when all required limits are already extracted as numbers with a quoted handbook source.

Read references/representative-thermocouple-policy.md when the handbook mentions thermocouple placement guidance (cold spot, largest/smallest mass, named locations) but the computation needs a single run-level value. Skip when the handbook explicitly says to take worst/best case across all thermocouples.

Read references/peak-requirement-derivation.md when peak-temperature compliance depends on alloy/paste-specific guidance or a “margin above liquidus/melting” statement. Skip when the handbook provides an explicit universal min peak rule.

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
2. Choose the run-level “representative” thermocouple by **handbook policy** (named location / cold spot / worst case). Implement named-location policies by filtering/priority over `tc_location`, with a documented fallback only when required locations are missing.
3. Apply deterministic tie-breaks when multiple thermocouples have the same metric value (e.g., pick smallest `tc_id`).

```python

def pick_by_location_priority(rows, location_priority):
    # rows: list of dicts with keys {tc_id, tc_location, value}
    for loc in location_priority:
        cand = [r for r in rows if r.get("tc_location") == loc and r.get("value") is not None]
        if cand:
            return sorted(cand, key=lambda r: (r["tc_id"]))[0]
    return None
```

Decision rule: if the handbook provides placement guidance, treat it as a named policy; do not substitute min/max across all thermocouples unless the handbook explicitly equates that guidance to a worst/best-case reduction.

## Common Pitfalls

- Finalizing a `null` handbook threshold after a shallow text search and continuing as if compliance checks are valid (often yields empty failing lists).
- Implementing a handbook term (e.g., “preheat”, “representative thermocouple”) without first pinning it to an explicit region/window, equation, and selection policy in config.
- Temperature-band computations that drop boundary-crossing segments instead of interpolating (systematically under/over-estimating maxima/minima).
- Picking min/max across thermocouples as a default “representative” reduction even though the handbook implies a named location (cold spot / largest/smallest mass / explicit placement guidance).
- Turning a statement scoped to a specific alloy/paste into a universal numeric rule (e.g., assuming every alloy requires `liquidus + margin` without handbook support).
- Failing to spot-check a plausible alternate interpretation when the handbook language is descriptive (“generally between…”) rather than prescriptive.
