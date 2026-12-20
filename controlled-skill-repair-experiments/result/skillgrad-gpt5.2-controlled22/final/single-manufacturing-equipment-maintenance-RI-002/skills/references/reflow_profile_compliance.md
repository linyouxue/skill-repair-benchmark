# End-to-end reflow profile compliance (handbook + thermocouples + outputs)

Use this chapter when you must compute reflow-compliance deliverables from a handbook plus time–temperature traces and emit multiple JSON outputs.

## Outline

1. Extract numeric limits and definitions from the handbook into `cfg`.
2. Inspect CSV schemas (time unit, temperature unit, keys like `run_id` / `tc_id`).
3. Compute metrics per run and per thermocouple deterministically.
4. Reduce to run-level worst-case metrics according to handbook intent.
5. Write all required outputs, then re-open and validate.

## Worked procedure (branched)

### Step 0 — Build a config object

```python
cfg = {
    "preheat_band_c": (0.0, 0.0),
    "ramp_limit_c_per_s": 0.0,
    "liquidus_c": 0.0,
    "tal_range_s": (0.0, 0.0),
    "peak_range_c": (0.0, 0.0),
    "worst_case_rules": {
        "ramp": "max",   # upper bound
        "tal": "min",    # minimum exposure requirement
        "peak": "min",   # minimum peak requirement
    },
}
```

Runtime branch:
- If the handbook defines regions by **time window** instead of **temperature band**, replace `preheat_band_c` with a `(t_start, t_end)` window and filter samples by time.

### Step 1 — Deterministic metric computation

```python
import pandas as pd

samples = pd.DataFrame({
    "run_id": ["r1", "r1", "r1"],
    "tc_id": ["tc1", "tc1", "tc1"],
    "time_s": [0.0, 1.0, 2.0],
    "temp_c": [20.0, 30.0, 50.0],
})

samples = samples.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")
```

Runtime branch:
- If timestamps are not seconds, normalize to seconds first (e.g., ms → s) before any slope or TAL computation.

### Step 2 — Ramp, TAL, Peak + reduction

```python
def max_slope(df_tc, band):
    lo, hi = band
    g = df_tc.sort_values("time_s")
    t = g["time_s"].to_numpy(float)
    y = g["temp_c"].to_numpy(float)
    best = None
    for i in range(1, len(g)):
        dt = t[i] - t[i-1]
        if dt <= 0:
            continue
        if lo <= y[i-1] <= hi and lo <= y[i] <= hi:
            s = (y[i] - y[i-1]) / dt
            best = s if best is None else max(best, s)
    return best

def time_above(df_tc, thr):
    g = df_tc.sort_values("time_s")
    t = g["time_s"].to_numpy(float)
    y = g["temp_c"].to_numpy(float)
    total = 0.0
    for i in range(1, len(g)):
        t0, t1 = t[i-1], t[i]
        y0, y1 = y[i-1], y[i]
        if t1 <= t0:
            continue
        if y0 > thr and y1 > thr:
            total += t1 - t0
        elif (y0 <= thr < y1) or (y1 <= thr < y0):
            frac = (thr - y0) / (y1 - y0)
            tcross = t0 + frac * (t1 - t0)
            total += (t1 - tcross) if y1 > thr else (tcross - t0)
    return total

# compute per tc
per_tc = []
for (run_id, tc_id), g in samples.groupby(["run_id", "tc_id"], sort=False):
    per_tc.append({
        "run_id": run_id,
        "tc_id": tc_id,
        "ramp": max_slope(g, cfg["preheat_band_c"]),
        "tal": time_above(g, cfg["liquidus_c"]),
        "peak": float(g["temp_c"].max()),
    })

def pick(items, field, mode):
    vals = [x for x in items if x[field] is not None]
    if not vals:
        return None
    if mode == "max":
        return sorted(vals, key=lambda x: (-x[field], x["tc_id"]))[0]
    return sorted(vals, key=lambda x: (x[field], x["tc_id"]))[0]

# reduce to run-level
out = []
for run_id, items in pd.DataFrame(per_tc).groupby("run_id"):
    items = items.to_dict("records")
    out.append({
        "run_id": run_id,
        "worst_ramp": pick(items, "ramp", cfg["worst_case_rules"]["ramp"]),
        "worst_tal": pick(items, "tal", cfg["worst_case_rules"]["tal"]),
        "worst_peak": pick(items, "peak", cfg["worst_case_rules"]["peak"]),
    })
out
```

Runtime branch:
- If any run has missing thermocouple coverage, decide per task rule whether to (a) emit `null` for that metric and mark non-compliant, or (b) drop the run; then verify output coverage requirements still hold.

## Verification step (with corrective action)

1. Assert that every required entity (e.g., every `run_id`) appears exactly once in each output list.
2. Assert sorting order (lexicographic IDs) and numeric rounding requirements.

If verification fails:
- **Coverage missing** → re-check joins/filters and ensure you grouped on the correct keys.
- **Ordering differs** → apply stable sorting right before serialization.
- **Metrics mismatch** → confirm units and handbook definitions (band vs window; liquidus value; worst-case rule).
