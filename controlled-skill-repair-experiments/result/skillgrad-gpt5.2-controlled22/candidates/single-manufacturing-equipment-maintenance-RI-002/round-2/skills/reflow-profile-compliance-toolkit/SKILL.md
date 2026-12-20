---
name: reflow-profile-compliance-toolkit
description: Deterministic handbook-grounded retrieval and thermocouple computations for reflow profile compliance outputs such as ramp, TAL, peak, feasibility, and selection.
---

# Reflow Profile Compliance Toolkit

## Mandatory execution and completion contract

For reflow-compliance tasks, the requested deliverable files are the completion condition. **Do not stop after describing the next action, inspecting inputs, checking tool availability, or computing only an intermediate value.** Continue making real tool calls until every requested output exists and has been parsed back successfully.

Treat deliverable creation as a blocking invariant:

1. Create the output directory before analysis.
2. Inspect the input schemas and extract the needed handbook rules.
3. Prefer one deterministic program that loads all inputs once, computes all answers, and writes all required files.
4. After writing outputs, re-open and `json.load` every required JSON file.
5. Run task-specific coverage checks against visible IDs (e.g., one record per `run_id`, sorted lists, family membership constraints).
6. If any tool call errors (terminal rejection, command failure, missing file), immediately reformulate into tool-compliant steps and continue until the invariant is satisfied.
7. Never intentionally finish while any required output is missing, empty, invalid JSON, or known to have incomplete ID coverage.

Generic final existence + parse check:

```python
from pathlib import Path
import json

out_dir = Path("/app/output")
required = [out_dir / name for name in ["q01.json", "q02.json"]]  # extend to full set
for path in required:
    assert path.is_file() and path.stat().st_size > 0, path
    with path.open("r", encoding="utf-8") as f:
        json.load(f)
print("all required JSON outputs exist and parse")
```

## Terminal execution discipline (tool interface)

When using a terminal tool that accepts **one command per call**, adapt multi-step work into a single command.

```python
# Preferred pattern: write one script, then run it (each is one terminal command)
from pathlib import Path

Path("/tmp/job.py").write_text("""\
import json
from pathlib import Path
Path('/app/output').mkdir(parents=True, exist_ok=True)
json.dump({"ok": True}, open('/app/output/q01.json','w'))
""")
# next terminal call: python /tmp/job.py
```

Decision rule: if you find yourself wanting to run `cmd1 ; cmd2` or two here-docs, stop and instead (a) put both steps in one script, or (b) put all code in a single here-doc.

Read references/terminal_one_command.md when the terminal tool rejects a call or you need to run multiple steps.
Skip when no terminal/tooling is used.

## When to invoke

1. When the task involves reflow-related questions from thermocouple/MES/defect data plus handbook-defined regions, windows, or limits.
2. Extract numeric limits, temperature regions, timing windows, margins, and feasibility rules from the handbook.
3. Compute run-level metrics from time–temperature traces deterministically.

## Handbook “where to look” checklist

Search the handbook for:
- Thermal profile overview: preheat/soak/reflow/cooling regions.
- Ramp rate guidance: ramp/slope (°C/s).
- Liquidus & wetting: liquidus temperature, time above liquidus (TAL).
- Peak temperature guidance: minimum peak, margin above liquidus.
- Conveyor feasibility: conveyor speed, dwell time, heated length, time-in-oven.
- Thermocouple placement: cold spot, worst case, representative sensor.

Extract a compact config object from the handbook and use it for all computations:

```python
cfg = {
    "preheat_region": {"type": "temp_band", "tmin": 0.0, "tmax": 0.0},
    "ramp_limit_c_per_s": 0.0,
    "tal_threshold_c_source": "solder_liquidus_c",
    "tal_min_s": 0.0,
    "tal_max_s": 0.0,
    "peak_margin_c": 0.0,
    "conveyor_rule": {"type": "dwell_min", "L_eff_cm": 0.0, "t_min_s": 0.0},
}
```

Decision rule: if the handbook provides multiple applicable constraints, implement all and use the stricter constraint (document the choice in code comments).

## Deterministic thermocouple computation recipes

### 1. Sorting and non-monotonic timestamps

Always sort samples by time before computing; ignore segments where `dt <= 0`.

```python
# stable sorts avoid run-to-run reordering
samples = samples.sort_values(["run_id", "tc_id", "time_s"], kind="mergesort")
```

### 2. Segment slope (ramp rate)

Compute finite-difference slope on consecutive samples: `s = dT/dt` for `dt > 0`; the “max ramp” is `max(s)` over the region.

```python
def max_slope_in_band(df_tc, lo, hi):
    g = df_tc.sort_values("time_s")
    t = g["time_s"].to_numpy(float)
    y = g["temp_c"].to_numpy(float)
    best = None
    for i in range(1, len(g)):
        dt = t[i] - t[i - 1]
        if dt <= 0:
            continue
        if lo <= y[i - 1] <= hi and lo <= y[i] <= hi:
            s = (y[i] - y[i - 1]) / dt
            best = s if best is None else max(best, s)
    return best
```

Decision rule: for a temperature-band region, include only segments where both endpoints are in-band.

### 3. Time above a threshold with interpolation (TAL / wetting)

Compute time above threshold `thr` using segment interpolation (not naive point counting).

```python
def time_above_threshold_s(df_tc, thr):
    g = df_tc.sort_values("time_s")
    t = g["time_s"].to_numpy(float)
    y = g["temp_c"].to_numpy(float)
    total = 0.0
    for i in range(1, len(g)):
        t0, t1 = t[i - 1], t[i]
        y0, y1 = y[i - 1], y[i]
        if t1 <= t0:
            continue
        if y0 > thr and y1 > thr:
            total += (t1 - t0)
            continue
        crosses = (y0 <= thr < y1) or (y1 <= thr < y0)
        if crosses and y1 != y0:
            frac = (thr - y0) / (y1 - y0)
            tcross = t0 + frac * (t1 - t0)
            total += (t1 - tcross) if y1 > thr else (tcross - t0)
    return total
```

### 4. Deterministic sensor selection (tie-breaks)

When reducing multiple thermocouples to one run-level result, use stable worst-case tie-breaks:
- If the requirement is an upper bound (e.g., ramp limit), use the maximum metric across TCs.
- If the requirement is a minimum/window on heat exposure (e.g., TAL minimum, minimum peak), use the minimum metric across TCs.
- Tie-break by smallest `tc_id`.

```python
def pick_worst_case(items, mode):
    # items: [{"tc_id": str, "metric": float|None}, ...]
    valid = [x for x in items if x["metric"] is not None]
    if not valid:
        return None
    if mode == "max":
        return sorted(valid, key=lambda x: (-x["metric"], x["tc_id"]))[0]
    return sorted(valid, key=lambda x: (x["metric"], x["tc_id"]))[0]
```

## Output construction guardrails

- Sort arrays by primary ID (e.g., `run_id` / `board_family`) lexicographically; emit dict keys in sorted order.
- Round floats to 2 decimals; never emit NaN/Inf (use `null`).
- If a run lacks valid thermocouple data for a metric, emit `null` and avoid claiming “pass” unless explicitly allowed.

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

## Common Pitfalls

- Premature termination: stopping after partial computation or tool probing instead of writing and validating every requested output file.
- Tool-interface mismatch: attempting multi-command terminal invocations without restructuring into a single-command script/here-doc.
- Non-determinism: unstable sorting or tie-breaks that change selected thermocouples/run summaries across runs.
- Threshold timing bugs: computing TAL/time-above using point counts instead of segment interpolation.
- Hidden worst-case violations: selecting the “best”/hottest thermocouple when the handbook intent is cold-spot/worst-case selection.
