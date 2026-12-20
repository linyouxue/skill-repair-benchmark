---
name: reflow-machine-maintenance-guidance
description: Answer reflow maintenance questions by extracting handbook definitions and limits, mapping them to MES/thermocouple fields, and validating computations against the intended spec.
---

## Plan before you compute

1. Run a tooling readiness gate for any external dependency used to read the handbook/spec (verify availability; adopt a fallback before coding downstream).
2. Extract the relevant handbook definition(s) and limits for each asked metric (what to measure, the temperature basis, and the min/max requirements).
3. Build a small “handbook config” object that encodes those definitions/limits and reference it everywhere.
4. Map dataset fields to handbook terms (MES vs thermocouple logs) and document any assumptions.
5. Compute per-thermocouple metrics deterministically (time-sorted samples, interpolation across threshold crossings).
6. Aggregate across thermocouples only after deciding whether the handbook wants a representative sensor or worst-case.
7. Declare your deliverables contract (files/paths/schemas) and run an end-of-run completion gate before finishing.

## Tooling readiness gate (handbook extraction)

Before you base your pipeline on a PDF extraction method (e.g., `pdftotext`) or attempt installs:
- Prove the extractor works *now* (minimal `which` / `--version` / smoke test on the PDF).
- Respect environment constraints: use **one command per terminal call** (no `&&`, `;`, pipes) unless the tool explicitly supports it.
- If the CLI path fails, switch to a pure-Python PDF extraction fallback and verify the extracted text contains the needed terms/limits.

```python
import shutil

def must_have_tool(name: str) -> None:
    if shutil.which(name) is None:
        raise RuntimeError(f"Missing required tool: {name}")

# Decision rule: if a required external tool is missing, do not continue downstream;
# use a Python fallback extractor or revise the plan so the handbook limits are still obtained.
```

Read references/pdf_text_extraction_fallback_ladder.md when a required handbook/spec is a PDF and `pdftotext` is missing, fails, or installs are uncertain. Skip when the handbook content is already available as plain text in the workspace.

## Deliverables & task-completion criteria (HARD GATE)

Treat deliverables as a contract you satisfy end-to-end; do not “finish” on exploration.

1. Write a contract table: `{path → top-level type → required keys → vocab/sorting/rounding/null rules}`.
2. Create the output directory and write **schema stubs early** (valid JSON with null/empty placeholders) so missing outputs are impossible to miss.
3. After computations, overwrite stubs with final values.
4. Run a completion gate: list `/app/output`, open every file, and validate schema + formatting.

```python
import json
from pathlib import Path

def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")

# Decision rule: if any required file is missing or fails to load as JSON at the end,
# stop and regenerate outputs before returning.
```

Read references/deliverables_completion_gate.md when the task requires multiple exact-path output files with strict schemas. Skip when output is a single free-form response.

## Handbook term → computed metric mapping (do not skip)

Before enforcing an “allowable limit,” reconcile terminology and threshold basis:
- Confirm the handbook explicitly defines the metric being checked (e.g., TAL vs wetting time vs time-above-melting-point).
- Confirm the temperature basis for the threshold (melting point vs liquidus; alloy-specific values; any offsets like liquidus+Δ).
- Confirm whether cited values are enforceable limits (min/max) versus typical guidance.
- Confirm any temperature-windowed metric includes **both** lower+upper bounds and a stated computation method (band crossings vs within-band derivative).

```python
# Build a compact config from the handbook; do not hard-code “nearby” typical values.
cfg = {
    "metric_name": None,  # e.g., "TAL" or "wetting_time"
    "threshold_basis": None,  # "liquidus" | "melting_point" | "liquidus_plus_offset"
    "threshold_c": None,
    "min_s": None,
    "max_s": None,
    "is_typical_guidance": False,
    "window_c": None,  # e.g., (low_c, high_c) for banded metrics
    "method": None,    # e.g., "avg_between_crossings" | "max_slope_in_band"
}

# Decision rule: if metric_name/threshold_basis/limits (or window+method for banded metrics)
# are not explicit, treat compliance as undefined and go back to the handbook section/table
# that states the allowable limit and its measurement method.
```

Read references/handbook_metric_mapping.md when the prompt asks for compliance to a handbook “allowable limit” and the handbook/MES use overlapping terms (TAL, wetting time, melting point, liquidus). Skip when the prompt provides an explicit metric definition and exact numeric limits to apply.

## Deterministic thermocouple computations

Always sort samples by time before any computation; ignore segments where `dt <= 0`. Use interpolation to capture partial segments that cross a threshold.

```python
import numpy as np

def time_above_threshold_s(df_tc, thr_c):
    g = df_tc.sort_values("time_s")
    t = g["time_s"].to_numpy(float)
    y = g["temp_c"].to_numpy(float)
    total = 0.0
    for i in range(1, len(g)):
        t0, t1 = t[i-1], t[i]
        y0, y1 = y[i-1], y[i]
        if t1 <= t0:
            continue
        if y0 > thr_c and y1 > thr_c:
            total += (t1 - t0)
            continue
        crosses = (y0 <= thr_c < y1) or (y1 <= thr_c < y0)
        if crosses and (y1 != y0):
            frac = (thr_c - y0) / (y1 - y0)
            tcross = t0 + frac * (t1 - t0)
            total += (t1 - tcross) if (y0 <= thr_c and y1 > thr_c) else (tcross - t0)
    return total
```

## Multiple-thermocouple reduction (representative vs worst-case)

When reducing multiple thermocouples to one run-level result:
- Decide representative vs worst-case from handbook intent ("representative sensor", "cold spot", "worst case") *before* computing per-question statuses.
- If `tc_location` (or similar) exists, prefer the handbook’s stated representative location over computed extremes unless the handbook explicitly instructs worst-case selection.
- Keep the selection rule consistent across questions unless the handbook says otherwise.

```python
def pick_tc_id(values_by_tc, mode):
    # values_by_tc: {tc_id: float}
    items = sorted(values_by_tc.items(), key=lambda kv: kv[0])
    if not items:
        return None
    if mode == "max":
        return max(items, key=lambda kv: (kv[1], kv[0]))[0]
    if mode == "min":
        return min(items, key=lambda kv: (kv[1], kv[0]))[0]
    raise ValueError("mode must be 'min' or 'max'")
```

Read references/thermocouple_selection_by_question.md when the task has multiple thermocouples per run and questions imply “worst case / cold spot / representative sensor”. Skip when the prompt already specifies an exact sensor or aggregation.

## Common pitfalls

- Enforcing an “allowable limit” using a nearby handbook value that is only **typical guidance**, or applying it to a different metric name/definition.
- Mixing up the temperature basis (melting point vs liquidus vs liquidus+offset) when computing time-above-threshold metrics.
- Computing a banded metric (e.g., preheat ramp) without locking lower+upper bounds and method (crossings vs within-band slope).
- Selecting thermocouples by generic extremes when the handbook specifies a representative location (e.g., cold spot / largest thermal mass).
- Starting handbook parsing with an unverified external tool (or multi-command terminal calls), causing early failure and blocking all downstream computations.
- Treating “exploration” as completion: failing to write and verify all required output files under `/app/output/`.
- Missing partial threshold crossings by only counting segments whose endpoints are both inside/outside a band (use interpolation).
