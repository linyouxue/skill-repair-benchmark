---
name: reflow-profile-compliance-toolkit
description: Deterministic handbook-grounded retrieval and thermocouple computations for reflow profile compliance with strict JSON deliverables, stable sensor selection, and conservative missing-data handling.
---

## Plan before you compute

1. **Declare the deliverables contract first**: list every output file, its exact path, top-level JSON type, required keys, and any fixed vocab (e.g., status strings).
2. **Run a tooling readiness gate for any external dependency** (PDF extractors, CLI tools): verify availability and terminal invocation constraints; choose a fallback before writing downstream code.
3. **Extract a compact handbook config** (limits, windows, definitions) and treat it as the single source of truth for computations.
4. **Reconcile handbook terms to computed metrics** before enforcing compliance (definition, threshold basis, and whether values are limits vs typical guidance).
5. **Compute per-run, per-thermocouple metrics** (ramp, TAL, peak) deterministically (sorted samples; interpolation when needed).
6. **Aggregate to run-level answers using question intent** (worst-case vs best-case) with deterministic tie-breaks.
7. **Validate schemas + sorting + rounding + null rules** before writing to `/app/output/`.

## Tooling readiness gate (external tools, single-command terminals)

Before relying on any non-Python executable (e.g., `pdftotext`) or doing installs:

- Run a minimal readiness check (`which <tool>` and/or `<tool> --version`).
- Use **one terminal call per command**; do not chain commands with `&&`, `;`, pipes, or heredocs unless the environment explicitly supports it.
- If the tool is missing/unusable, switch immediately to a pure-Python fallback and verify that the extracted text contains the needed handbook limits/definitions before computing anything.

```python
import shutil
import subprocess

def have_cli(name: str) -> bool:
    return shutil.which(name) is not None

def cli_version(name: str) -> str | None:
    if not have_cli(name):
        return None
    try:
        out = subprocess.check_output([name, "--version"], stderr=subprocess.STDOUT, text=True)
        return out.splitlines()[0].strip() if out else ""
    except Exception:
        return ""

# Decision rule: if CLI dependency is missing or cannot run, use a Python PDF/text extraction fallback.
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

## Handbook “where to look” checklist

Search the handbook for these common sections/tables:
- Thermal profile overview: defines “preheat”, “soak”, “reflow”, “cooling”.
- Ramp rate guidance: “ramp”, “slope”, “°C/s”, “C/s”.
- Liquidus & wetting time: “liquidus”, “time above liquidus”, “TAL”, “wetting”.
- Peak temperature guidance: “peak”, “minimum peak”, “margin above liquidus”.
- Conveyor / dwell feasibility: “conveyor speed”, “dwell time”, “heated length”, “zone length”, “time-in-oven”.
- Thermocouple placement: “cold spot”, “worst case”, “representative sensor”.

Goal: extract a compact config object from the handbook and use it for all computations:

```python
cfg = {
  "preheat_region": {...},   # temp_band / zone_band / time_band
  "ramp_limit_c_per_s": ...,

  "tal_threshold_c": ...,
  "tal_min_s": ...,
  "tal_max_s": ...,

  "peak_margin_c": ...,
  "min_peak_c": ...,

  "conveyor_rule": {...},
}
```

Decision rule: if the handbook provides multiple applicable constraints, implement all and enforce the strictest constraint (document the choice).

## Metric-definition reconciliation (TAL vs wetting time)

Before judging compliance, confirm that your computed metric matches the handbook’s compliance definition:
- Match the **metric name** (e.g., “TAL” vs “wetting time”) to the handbook’s definition.
- Match the **threshold basis** (liquidus vs melting point vs liquidus+offset) to the dataset field you plan to use.
- Confirm the min/max window is an **allowable limit** (enforceable) rather than typical guidance.

```python
# Minimal example of a “single source of truth” mapping you can validate before computing statuses.
metric_cfg = {
    "metric": "TAL",
    "threshold_basis": "liquidus",  # or "melting_point" / "liquidus_plus_offset"
    "threshold_c": None,
    "min_s": None,
    "max_s": None,
    "is_typical_guidance": False,
}

# Decision rule: if is_typical_guidance is True or min_s/max_s are missing,
# do not silently label runs compliant/non-compliant; go back and extract the allowable-limit table/section.
```

Read references/handbook_metric_mapping.md when the prompt asks for compliance to a handbook “allowable limit” and handbook/MES terminology does not align (TAL vs wetting time; melting point vs liquidus). Skip when the prompt itself provides an explicit metric definition and exact numeric limits.

## Thermocouple metric computation (deterministic)

Always sort samples by time; ignore segments where `dt <= 0`.

```python
import numpy as np

def time_above_threshold_s(df_tc, thr):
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
            total += (t1 - t0)
            continue
        crosses = (y0 <= thr < y1) or (y1 <= thr < y0)
        if crosses and (y1 != y0):
            frac = (thr - y0) / (y1 - y0)
            tcross = t0 + frac * (t1 - t0)
            total += (t1 - tcross) if (y0 <= thr and y1 > thr) else (tcross - t0)
    return total
```

## Thermocouple selection rules by question (IMPORTANT)

Use deterministic tie-breaks (smallest `tc_id` lexicographically) whenever values are equal.

- **Q01 (max ramp during preheat):** select the thermocouple with the **maximum** computed ramp.
- **Q02 (TAL):** default to the **worst-case / cold-spot** interpretation: select the thermocouple with the **minimum TAL** (shortest time above threshold). If the handbook explicitly defines a different representative-sensor rule for TAL, follow the handbook.
- **Q03 (peak requirement):** select the thermocouple with the **minimum peak temperature** (coldest peak).

Read references/thermocouple_selection_by_question.md when the task has multiple thermocouples per run and questions imply “worst case / cold spot / representative sensor”. Skip when the prompt already specifies an exact sensor or aggregation.

## Output construction guardrails

```python
import math

def r2(x):
    if x is None:
        return None
    x = float(x)
    if math.isnan(x) or math.isinf(x):
        return None
    return float(round(x, 2))
```

Decision rule: if a required metric is `null`, do not claim “pass/compliant” unless the prompt explicitly allows an “unknown” status.

## Common pitfalls

- Treating “exploration” as completion: failing to write and verify all required output files under `/app/output/`.
- Starting a dependency-backed pipeline (PDF extraction, CLI tools) without a **readiness check** and fallback, leading to early failure and non-delivery.
- Enforcing compliance using a handbook value that is only **typical guidance**, or applying a limit to a metric with a different formal definition (TAL vs wetting time; melting point vs liquidus).
- Using a generic min/max heuristic without mapping it to **question intent** (e.g., TAL should usually use the worst-case cold-spot sensor → minimum TAL).
- Treating missing thermocouple data as implicitly passing; default to conservative failure when the question asks for a minimum requirement check.

## Sanity checks before writing outputs

- All required files exist with exact names under `/app/output/`.
- Each JSON matches the required top-level type and includes required keys.
- Arrays are sorted; dict keys are in ascending lexicographic order.
- All floats are rounded to 2 decimals; no NaN/Inf appears (use `null`).
- Handbook/spec text extraction succeeded (you can quote/point to the limits you encoded in config).
- TAL uses the intended definition/threshold basis from the handbook config (not a guessed synonym).
- TAL uses the intended thermocouple selection rule (worst-case vs representative) per handbook.
- Minimum-requirement checks mark runs with no thermocouple data as failing when applicable.
