---
name: reflow-profile-compliance-toolkit
description: Deterministic handbook-grounded retrieval and thermocouple computations for reflow profile compliance outputs such as ramp, TAL, peak, feasibility, and selection.
---

# Reflow Profile Compliance Toolkit

## When to invoke

1. Whenever the task involves reflow related questions from thermocouple data, MES data or defect data and handbook-defined regions/windows/limits.
2. Extract numeric limits / temperature regions / timing windows / margins / feasibility rules from handbook.pdf.
3. Compute run-level metrics from time–temperature thermocouple traces in a deterministic way.

This skill is designed to make the agent:
- retrieve the right definitions from the handbook, and
- compute metrics with predictable tie-breaks and interpolation.

---

## Deliverables & task-completion criteria (must-follow)

This toolkit is considered “done” only when **all required output files** are written with the exact required schema, and they satisfy sorting/rounding/null rules.

### Required outputs (paths)
Write exactly:
- `/app/output/q01.json`
- `/app/output/q02.json`
- `/app/output/q03.json`
- `/app/output/q04.json`
- `/app/output/q05.json`

### Global formatting rules
- **Round all floats to 2 decimals**.
- **Sort**:
  - arrays by `run_id` / `board_family` / `board_id` ascending (lexicographic string order)
  - dictionaries emitted with keys in ascending order (when constructing JSON, iterate keys in sorted order).
- Use `null` for missing/undefined numeric values; do not emit NaN/Inf.
- IDs (`run_id`, `tc_id`, `board_family`) must be strings.

### Mandatory handbook grounding rule (anti-hallucination gate)
Before computing any metric, extract from `handbook.pdf` and store in a config object:
- Definition of each region/window used (preheat/soak/reflow/cooling; temp band vs time vs zone/section).
- Metric equations where specified (ramp, TAL/wetting, peak), and any required smoothing/regression language.
- Numeric limits (°C/s, seconds, °C) and whether comparisons are strict vs inclusive.
- “Representative thermocouple” / placement guidance per metric (named location / cold spot / worst-case).

Blocking dependency rule:
- If the prompt clearly implies a **handbook-derived numeric limit** (e.g., a required peak temperature) and you cannot find it on the first pass, **do not proceed with downstream compliance calculations that depend on it**.
- Escalate retrieval (below). Only after escalation may you set the field to `null`, and in that case you must stop and explicitly report that the limit was not found after escalation.

Read references/handbook-threshold-retrieval-escalation.md when a required numeric limit is still missing after an initial handbook text search. Skip when all required limits are already extracted as numbers with a quoted handbook source.

---

## Handbook “where to look” checklist

Search the handbook for these common sections/tables:
- Thermal profile overview: defines “preheat”, “soak”, “reflow”, “cooling”.
- Ramp rate guidance: “ramp”, “slope”, “°C/s”, “C/s”.
- Liquidus & wetting time: “liquidus”, “time above liquidus”, “TAL”, “wetting”.
- Peak temperature guidance: “peak”, "Tp", “minimum peak”, “margin above liquidus/melting”.
- Conveyor / dwell feasibility: “conveyor speed”, “dwell time”, “heated length”, “zone length”, “time-in-oven”.
- Thermocouple placement: “cold spot”, “worst case”, “representative sensor”, “largest mass”, “smallest mass”.

Goal: extract a compact config object from the handbook and use it for all computations:

```python
cfg = {
  "regions": {
    "preheat": {"type": "temp_band" or "time_band" or "zone_band", "params": {}},
  },
  "limits": {
    "ramp_c_per_s": None,
    "tal_min_s": None,
    "tal_max_s": None,
    "required_min_peak_c": None,
    "peak_margin_c": None,
  },
  "liquidus": {"source": "mes_log" or "handbook_constant", "value_c": None},
  "representative_tc_policy": {
    # Treat as filter/priority over tc_location; do not select a TC by outcome unless handbook says worst/best case.
    "q01": {"mode": "named_location", "location_priority": [], "fallback": "any"},
    "q02": {"mode": "named_location", "location_priority": [], "fallback": "any"},
    "q03": {"mode": "named_location", "location_priority": [], "fallback": "any"},
  },
  "metric_equations": {
    # e.g., ramp is "max_local_slope" vs "avg_between_points"; lock in per handbook.
    "q01": None,
  },
  "conveyor_rule": {},
}
```

If multiple constraints exist in the handbook, implement all and apply the **strictest binding constraint**, documenting which one binds.

Read references/preheat-ramp-interpretation.md when Q01 ramp is defined over a temperature range or “preheat” is ambiguous between section vs temperature band. Skip when the handbook explicitly defines the preheat window (time/zone) *and* the ramp computation method.

Read references/representative-thermocouple-policy.md when the handbook mentions thermocouple placement guidance (cold spot, largest/smallest mass, named locations) but the computation needs a single run-level value. Skip when the handbook explicitly says to take worst/best case across all thermocouples.

Read references/peak-requirement-derivation.md when peak-temperature compliance depends on alloy/paste-specific guidance or a “margin above liquidus/melting” statement. Skip when the handbook provides an explicit universal min peak rule.

---

## Deterministic thermocouple computation recipes

### 1. Sorting and de-dup rules

Always sort samples by time before any computation:

```python
df_tc = df_tc.sort_values(["run_id","tc_id","time_s"], kind="mergesort")
```

Ignore segments where `dt <= 0` (non-monotonic timestamps).

### 2. Segment slope (ramp rate)

Finite-difference slope on consecutive samples:
- `s_i = (T_i - T_{i-1}) / (t_i - t_{i-1})` for `dt > 0`
- the “max ramp” is `max(s_i)` over the region **only when this matches the handbook’s definition**.

**Region filtering must match the handbook.** If the region is a temperature band, do not drop boundary-crossing segments; compute slope over the in-band portion via interpolation.

```python
import numpy as np

def max_slope_in_time_window(df_tc, t_start_s, t_end_s):
    g = df_tc.sort_values("time_s")
    t = g["time_s"].to_numpy(float)
    y = g["temp_c"].to_numpy(float)
    best = None
    for i in range(1, len(g)):
        t0, t1 = t[i-1], t[i]
        if t1 <= t0:
            continue
        if (t0 >= t_start_s) and (t1 <= t_end_s):
            s = (y[i] - y[i-1]) / (t1 - t0)
            best = s if best is None else max(best, s)
    return best
```

Decision rule: if the handbook text does not clearly justify “max local slope” (finite difference), compute a small diagnostic comparing max local slope vs an average ΔT/Δt between defined points/thresholds and lock the chosen equation in `cfg["metric_equations"]`.

### 3. Time above threshold with linear interpolation

For wetting/TAL-type metrics, compute time above a threshold `thr` using segment interpolation:

```python
def time_above_threshold_s(df_tc, thr):
    g = df_tc.sort_values("time_s")
    t = g["time_s"].to_numpy(dtype=float)
    y = g["temp_c"].to_numpy(dtype=float)
    total = 0.0
    for i in range(1, len(g)):
        t0, t1 = t[i-1], t[i]
        y0, y1 = y[i-1], y[i]
        if t1 <= t0:
            continue

        if y0 > thr and y1 > thr:
            total += (t1 - t0)
            continue

        crosses = (y0 <= thr < y1) or (y1 <= thr < y0)
        if crosses and (y1 != y0):
            frac = (thr - y0) / (y1 - y0)
            tcross = t0 + frac * (t1 - t0)
            if y0 <= thr and y1 > thr:
                total += (t1 - tcross)
            else:
                total += (tcross - t0)
    return total
```

### 4. Deterministic sensor selection (tie-breaks)

General tie-break rule:
- If selecting maximum metric: choose `(max_value, smallest_tc_id)`.
- If selecting minimum metric: choose `(min_value, smallest_tc_id)`.

**Representative thermocouple must follow handbook placement guidance per metric.** Implement named-location guidance as a location-priority filter over `tc_location`, with a fallback only when those locations are missing.

```python

def select_representative(rows, location_priority):
    # rows: list of dicts with keys {tc_id, tc_location, value}
    for loc in location_priority:
        cand = [r for r in rows if r.get("tc_location") == loc and r.get("value") is not None]
        if cand:
            return sorted(cand, key=lambda r: (r["tc_id"]))[0]
    return None
```

### 5. Peak and margin

Per TC:
- `peak_tc = max(temp_c)`

Run-level behavior depends on handbook’s “cold spot / worst case” guidance; do not default to `min(peak_tc)` unless the handbook explicitly says the limiting/cold-spot sensor should govern.

Requirement derivation:
- If handbook gives absolute min peak: `required_min_peak_c = that value`
- If handbook gives margin above liquidus/melting for the alloy in question: `required_min_peak_c = liquidus + peak_margin`
- If scope is ambiguous (e.g., a sentence about a specific eutectic alloy): do not generalize; extract the alloy-specific rule or escalate retrieval.

Runs with **no thermocouple data**: failing for peak by task requirement.

### 6. Conveyor feasibility (rule object approach)

Handbooks vary. Represent the rule as a structured object and compute required speed bounds if possible.

Common patterns:

**Minimum dwell time requirement over an effective heated length**
- Given: effective heated length `L_eff_cm`, minimum dwell `t_min_s`
- Maximum allowed speed (to ensure you stay at least `t_min_s`):
  - `speed_max_cm_min = (L_eff_cm / t_min_s) * 60`

**Maximum time-in-oven requirement over an effective heated length**
- Given: `L_eff_cm`, maximum time `t_max_s`
- Minimum required speed (to avoid exceeding `t_max_s`):
  - `speed_min_cm_min = (L_eff_cm / t_max_s) * 60`

For Q04 schema (`required_min_speed_cm_min`):
- Populate it **only if** the handbook defines a maximum allowable time-in-oven/dwell that implies a minimum speed.
- If the handbook defines only a *minimum dwell* (implying a maximum speed) and no maximum dwell, then `required_min_speed_cm_min = null`.
- If parameters are missing: set required fields to null and set `meets = false`.

---

## Output construction guardrails

### 1. Sorting
- Lists: sort by primary ID (run_id / board_family) lexicographically.
- Dicts keyed by ID: emit in sorted key order.

### 2. Rounding and NaNs
- Round floats to 2 decimals.
- Never emit NaN/Inf; use `null`.

```python
import math

def r2(x):
    if x is None:
        return None
    xf = float(x)
    if math.isnan(xf) or math.isinf(xf):
        return None
    return float(round(xf, 2))
```

### 3. Missing thermocouple data
If a run has no TC records (or no valid segments for a metric):
- set numeric outputs to `null`
- do not claim “pass” unless explicitly allowed by the prompt.

---

## Q-by-Q implementation checklist (prevents missed requirements)

### Q01 (/app/output/q01.json) – Max ramp during preheat per run
Handbook requirements to extract:
- Definition of “preheat” region (temp band / zone band / time band)
- Ramp equation definition (max local slope vs average ΔT/Δt, etc.)
- Ramp limit (°C/s)
- Representative TC rule for ramp (handbook-guided; location priority)

Compute:
- For each run and each TC: ramp within preheat region using the handbook-defined equation.
- If region is a temperature band, compute with boundary interpolation (see references/preheat-ramp-interpretation.md).
- Select representative TC per run per handbook policy.
- `violating_runs`: runs where selected ramp exceeds ramp_limit.

### Q02 (/app/output/q02.json) – TAL per run
Handbook requirements:
- TAL window definition, min/max TAL
- Liquidus temperature source/value
- Representative TC rule for TAL (handbook-guided; location priority)

Compute TAL using interpolation.

### Q03 (/app/output/q03.json) – Peak requirement
Handbook requirements:
- Peak requirement rule (absolute min and/or margin above liquidus/melting)
- Scope: alloy/paste applicability (do not universalize a scoped statement)
- Representative TC rule for peak (handbook-guided; location priority or cold spot)

Compute per TC peak; select run’s representative/limiting TC per handbook.
If run has no TC data: failing.

### Q04 (/app/output/q04.json) – Conveyor speed feasibility
Handbook requirements:
- Board geometry (length or effective heated length) used for speed feasibility
- Dwell requirement(s) and how they translate to speed bounds
- Any explicit allowable conveyor speed range

Compute `required_min_speed_cm_min` only when derivable; set `meets` deterministically and conservatively.

### Q05 (/app/output/q05.json) – Best run per board_family (quality + efficiency)
Data sources:
- Quality: `test_defects.csv` (use defect counts/rates for runs/boards as available)
- Efficiency: `mes_log.csv` (use conveyor speed or throughput proxy as available)

Deterministic non-hallucinated selection rule (must not invent weights):
1. For each board_family, consider runs present in MES (and defects if available).
2. Primary sort: lowest total defect count for that run within the family (if defects data exists).
3. Secondary sort (efficiency): highest actual conveyor speed (or most direct efficiency field in MES).
4. Tie-break: smallest `run_id`.

If neither quality nor efficiency is available for any run in a family, output `best_run_id: null` and `runner_up_run_ids: []`.

---

## Minimal end-to-end scaffold

```python
import os, json, math
import pandas as pd

DATA_DIR = "/app/data"
OUT_DIR  = "/app/output"

runs = pd.read_csv(os.path.join(DATA_DIR, "mes_log.csv"))
tc   = pd.read_csv(os.path.join(DATA_DIR, "thermocouples.csv"))

runs["run_id"] = runs["run_id"].astype(str)
tc["run_id"]   = tc["run_id"].astype(str)
tc["tc_id"]    = tc["tc_id"].astype(str)

runs = runs.sort_values(["run_id"], kind="mergesort")
tc   = tc.sort_values(["run_id","tc_id","time_s"], kind="mergesort")

cfg = {...}  # from handbook; missing values set to None

# compute metrics -> build JSON -> validate -> write
```

## Common Pitfalls

- Treating a prompt-implied handbook numeric threshold as optional and defaulting it to `null` after a shallow search, which silently neuters downstream failing/violating-run lists.
- Implementing a handbook term (e.g., “preheat”, “representative thermocouple”) without first pinning it to an explicit region/window and selection policy in config.
- Temperature-band computations that drop boundary-crossing segments instead of interpolating (systematically under/over-estimating maxima/minima).
- Picking min/max across thermocouples without tying it to the handbook’s placement guidance (named location / cold spot / worst case).
- Turning a statement scoped to a specific alloy/paste into a universal numeric rule (e.g., assuming every alloy requires `liquidus + margin` without handbook support).
- Failing to spot-check a plausible alternate interpretation when the handbook language is descriptive (“generally between…”) rather than prescriptive.
