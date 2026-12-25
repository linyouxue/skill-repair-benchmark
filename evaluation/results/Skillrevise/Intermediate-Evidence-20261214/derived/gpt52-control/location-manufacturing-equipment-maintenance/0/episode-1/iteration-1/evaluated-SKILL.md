json
{
  "verifier_contract": {
    "required_output_paths": [
      "/app/output/q01.json",
      "/app/output/q02.json",
      "/app/output/q03.json",
      "/app/output/q04.json",
      "/app/output/q05.json"
    ],
    "required_schemas": [
      {
        "path": "/app/output/q01.json",
        "format": "json",
        "schema_notes": "Object with keys: ramp_rate_limit_c_per_s (number|null), violating_runs (array of string), max_ramp_by_run (object keyed by run_id -> {tc_id: string|null, max_preheat_ramp_c_per_s: number|null})."
      },
      {
        "path": "/app/output/q02.json",
        "format": "json",
        "schema_notes": "Array of objects each with keys: run_id (string), tc_id (string), tal_s (number|null), required_min_tal_s (number|null), required_max_tal_s (number|null), status (string: compliant|non-compliant). Sorted by run_id."
      },
      {
        "path": "/app/output/q03.json",
        "format": "json",
        "schema_notes": "Object with keys: failing_runs (array of string), min_peak_by_run (object keyed by run_id -> {tc_id: string|null, peak_temp_c: number|null, required_min_peak_c: number|null})."
      },
      {
        "path": "/app/output/q04.json",
        "format": "json",
        "schema_notes": "Array of objects each with keys: run_id (string), required_min_speed_cm_min (number|null), actual_speed_cm_min (number|null), meets (boolean). Sorted by run_id."
      },
      {
        "path": "/app/output/q05.json",
        "format": "json",
        "schema_notes": "Array of objects each with keys: board_family (string), best_run_id (string|null), runner_up_run_ids (array of string). Sorted by board_family."
      }
    ],
    "numeric_thresholds": [
      "Round floats to 2 decimals. Use null when necessary. Never output NaN/Inf."
    ],
    "pass_fail_assertions": [
      "Outputs must be written to the exact required paths under /app/output.",
      "Do not hallucinate handbook-derived definitions/limits; if not extractable, emit nulls and mark non-compliant where required by the task (e.g., missing TC data implies failing for peak requirement).",
      "Sort arrays by run_id / board_family ascending."
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "Handbook parsing step failed because pdftotext was not available."
    ],
    "actual_behavior": "Workflow assumed an external PDF-to-text tool (pdftotext) / unspecified RAG step; when unavailable, the procedure had no dependency-free fallback and the agent moved toward installing tools rather than extracting constraints.",
    "likely_cause": "Environment mismatch plus verification gap: the skill did not force a preflight tool/import check and did not define a guaranteed-available PDF extraction path with explicit checkpoints and schema validation before computing/writing outputs.",
    "failure_type": {
      "primary": "environment",
      "secondary_tags": [
        "verification_gap",
        "wrong_abstraction_level",
        "false_certainty"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "Deterministic sorting of thermocouple samples by run_id, tc_id, time_s.",
      "Finite-difference slope definition for ramp rate with dt>0 guard.",
      "Linear interpolation approach for time-above-threshold metrics.",
      "2-decimal rounding helper and NaN/Inf to null handling guidance."
    ],
    "successful_choices_to_keep": [
      "Stable tie-breaks using tc_id for deterministic selection.",
      "Use null for missing/invalid metric segments.",
      "Ignore non-monotonic timestamp segments (dt <= 0)."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt; no repeated failure across consecutive attempts.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Preflight: list /app/data, assert required input files exist, and attempt handbook.pdf text extraction via Python imports (pypdf then pdfplumber) with a page-count and keyword-coverage check.",
      "evidence": "Directory listing shows handbook.pdf and required CSVs; Python extraction returns non-empty text length and finds at least one keyword among: preheat, ramp, liquidus, TAL, peak, conveyor.",
      "placement": "At the start, before computing cfg or any metrics."
    },
    {
      "action": "Post-write validation: load each produced JSON from /app/output and validate required keys/types, sorted order, float rounding, and absence of NaN/Inf.",
      "evidence": "JSON reload succeeds; schema checks pass; sortedness checks pass; rounding check passes for all floats.",
      "placement": "Immediately after writing q01-q05 artifacts and before claiming completion."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Makes the procedure executable in the sandbox by removing reliance on missing system tools, adds explicit checkpoints for handbook constraint extraction, and adds output schema/path validation to prevent silent format/path failures.",
    "expected_failed_assertions_reduced": [
      "Missing output artifacts at /app/output/*.json",
      "Hallucinated or missing handbook constraints without detection",
      "Malformed JSON schema / wrong types / unsorted arrays"
    ],
    "preserve_risk": "low"
  }
}
```

```markdown
---
name: reflow-profile-compliance-toolkit
description: Deterministic handbook-grounded retrieval and thermocouple computations for reflow profile compliance outputs such as ramp, TAL, peak, feasibility, and selection.
---



When to invoke:
1. Whenever the task involves reflow related questions from thermocouple data, MES data or defect data and handbook-defined regions/windows/limits.
2. Extract numeric limits / temperature regions / timing windows / margins / feasibility rules from handbook.pdf.
3. Compute run-level metrics from time-temperature thermocouple traces in a deterministic way.

This skill is designed to make the agent:
- retrieve the right definitions from the handbook, and
- compute metrics with predictable tie-breaks and interpolation.



Handbook "where to look" checklist

Search the handbook for these common sections/tables:
- Thermal profile overview: defines "preheat", "soak", "reflow", "cooling".
- Ramp rate guidance: "ramp", "slope", "C/s", "degC/s".
- Liquidus and wetting time: "liquidus", "time above liquidus", "TAL", "wetting".
- Peak temperature guidance: "peak", "minimum peak", "margin above liquidus".
- Conveyor / dwell feasibility: "conveyor speed", "dwell time", "heated length", "zone length", "time-in-oven".
- Thermocouple placement: "cold spot", "worst case", "representative sensor".

Goal: extract a compact config object from the handbook and use it for all computations:

```python
cfg = {
  # preheat definition and region for ramp calculation
  # region can be one of:
  # {"type":"temp_band", "tmin":..., "tmax":...}
  # {"type":"time_band", "t_start_s":..., "t_end_s":...}
  # {"type":"zone_band", "zones":[...]}  # only if zone labeling exists in data
  "preheat_region": None,

  "ramp_limit_c_per_s": None,

  # TAL definition: time above liquidus within a specified measurement window if defined
  "liquidus_c": None,            # from handbook or from data column if present and explicitly allowed
  "tal_min_s": None,
  "tal_max_s": None,
  "tal_window": None,            # None or {"type":"profile_region", ...} or {"type":"time_band", ...} if handbook specifies

  # peak requirement
  "required_min_peak_c": None,   # direct from handbook, OR liquidus + margin when explicitly defined
  "peak_margin_c": None,         # only if handbook specifies margin-above-liquidus

  # thermocouple selection rule
  # {"objective":"coldest", "metric":"peak_temp_c"} or {"objective":"worst_case", "metric":"tal_s"} etc
  "representative_tc_rule": None,

  # conveyor feasibility
  "conveyor_rule": None,         # e.g., {"type":"min_dwell", "L_eff_cm":..., "t_min_s":...}
}
```

Strict rule: do not invent cfg values. If any required handbook-derived field cannot be extracted with evidence, keep it as None and propagate nulls in outputs rather than guessing.



Environment-grounded preflight and handbook extraction (no system installs)

Preflight checkpoints (must pass before any metric claims):
1. Input files exist and are readable.
2. Handbook text extraction succeeds using Python libraries available in the environment (do not call external binaries; do not install packages).
3. Extracted cfg fields needed by the requested questions are present; otherwise compute what you can and emit null where you cannot.

Execution anchor (place at start):
- Action: list data directory, verify expected files, attempt handbook text extraction via Python imports with fallback.
- Evidence: non-empty extracted text and keyword hits.

Suggested implementation pattern:

```python
import os, re

DATA_DIR = "/app/data"
OUT_DIR  = "/app/output"

required_inputs = ["handbook.pdf", "mes_log.csv", "test_defects.csv", "thermocouples.csv"]
missing = [p for p in required_inputs if not os.path.exists(os.path.join(DATA_DIR, p))]
if missing:
    raise FileNotFoundError("Missing inputs: " + ", ".join(missing))

pdf_path = os.path.join(DATA_DIR, "handbook.pdf")

def extract_pdf_text(pdf_path):
    # Try pypdf first, then pdfplumber. Do not shell out to system tools.
    text = ""
    try:
        from pypdf import PdfReader
        r = PdfReader(pdf_path)
        parts = []
        for page in r.pages:
            parts.append(page.extract_text() or "")
        text = "\n".join(parts)
        if len(text.strip()) > 0:
            return text, "pypdf"
    except Exception:
        pass
    try:
        import pdfplumber
        parts = []
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                parts.append(page.extract_text() or "")
        text = "\n".join(parts)
        if len(text.strip()) > 0:
            return text, "pdfplumber"
    except Exception:
        pass
    return "", None

handbook_text, extractor = extract_pdf_text(pdf_path)
if not handbook_text.strip():
    # Cannot ground limits/definitions. Continue only if task allows null outputs.
    extractor = None

# Minimal keyword coverage check to avoid false certainty.
kw = ["preheat", "ramp", "liquidus", "tal", "peak", "conveyor"]
hits = {k: (re.search(r"\b" + re.escape(k) + r"\b", handbook_text, re.IGNORECASE) is not None) for k in kw}
```

If extractor is None or all hits are False, treat handbook extraction as failed and do not claim any handbook-derived numeric limits. Emit nulls for those limits and mark compliance conservatively (see per-question rules below).



Handbook parsing to cfg: discovery-first, then structured extraction

Do not hard-code page numbers. Use discovery:
1. Identify candidate paragraphs/tables by searching handbook_text for section keywords ("preheat", "ramp rate", "TAL", "liquidus", "peak temperature", "conveyor speed").
2. For each needed field, extract the numeric value and unit with a regex anchored to nearby keywords.
3. Record evidence: store the matched snippet (short substring) and parsed unit for debugging (in code comments or transient logs), but do not add extra fields to required JSON outputs.

Required fields by question:
- Q01 needs: definition of preheat region + ramp equation + ramp limit.
- Q02 needs: liquidus temperature (or where to obtain it if present in input data) + TAL definition and TAL min/max + TAL window.
- Q03 needs: peak requirement (direct min peak or min margin above liquidus).
- Q04 needs: geometry/dwell and allowable conveyor speed rule.

If multiple constraints exist, select the strictest only when you can compare them unambiguously (same units). Otherwise keep ambiguous fields as None and output nulls for derived requirements that depend on them.



Deterministic thermocouple computation recipes

1. Sorting and de-dup rules
Always sort samples by time before any computation:
```python
df_tc = df_tc.sort_values(["run_id","tc_id","time_s"], kind="mergesort")
```
Ignore segments where dt <= 0 (non-monotonic timestamps).

2. Segment slope (ramp rate)
Finite-difference slope on consecutive samples:
- s_i = (T_i - T_{i-1}) / (t_i - t_{i-1}) for dt > 0
- the max ramp is max(s_i) over the region.

Region filtering patterns:
- Temperature band region: only include segments where both endpoints satisfy tmin <= T <= tmax.
- Zone band region: filter by zone_id in zones (only if zone_id exists in the CSV and cfg uses it).
- Time band region: filter by t_start_s <= time_s <= t_end_s.

Robust implementation (temperature-band example):
```python
def max_slope_in_temp_band(df_tc, tmin, tmax):
    g = df_tc.sort_values("time_s")
    t = g["time_s"].to_numpy(dtype=float)
    y = g["temp_c"].to_numpy(dtype=float)
    best = None
    for i in range(1, len(g)):
        dt = t[i] - t[i-1]
        if dt <= 0:
            continue
        if (tmin <= y[i-1] <= tmax) and (tmin <= y[i] <= tmax):
            s = (y[i] - y[i-1]) / dt
            best = s if best is None else max(best, s)
    return best  # None if no valid segments
```

3. Time above threshold with linear interpolation
For wetting/TAL-type metrics, compute time above a threshold thr using segment interpolation:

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

If the handbook defines TAL over a specific window (for example, within reflow), apply the window first (time-band or region) then compute time_above_threshold over the filtered samples. If the window cannot be implemented from available columns, leave tal_s as None.

4. Deterministic sensor selection with handbook rule

Do not assume "max" or "min" is representative unless the handbook states it. Implement selection as:
- If handbook states "use cold spot / lowest temperature location": choose the thermocouple that minimizes the relevant temperature-based metric (peak temp, or TAL, depending on what is being evaluated) with tie-break by smallest tc_id.
- If handbook states "worst case for overheating": choose the thermocouple that maximizes the relevant metric with tie-break by smallest tc_id.
- If handbook is ambiguous or silent: do not pick a single representative thermocouple; instead:
  - compute per-tc values,
  - apply compliance as: compliant only if all thermocouples meet requirement; otherwise non-compliant,
  - and when an output schema requires a single tc_id, choose the one that is most conservative for compliance (the one that would fail first), with tie-break by smallest tc_id.

Conservative mapping by question if handbook does not specify:
- Ramp (Q01): use maximum ramp (worst case) across thermocouples.
- TAL (Q02): use minimum TAL (worst case for insufficient wetting time).
- Peak (Q03): use minimum peak (cold spot).

5. Peak and margin
Per TC:
- peak_tc = max(temp_c)
Run-level coldest behavior:
- min_peak_run = min(peak_tc) (tie by tc_id)
Requirement:
- If handbook provides required_min_peak_c directly, use it.
- Else if handbook provides liquidus_c and peak_margin_c with a clear "peak >= liquidus + margin" rule, compute required_min_peak_c = liquidus_c + peak_margin_c.
- Else required_min_peak_c = None and compliance cannot be asserted from handbook; treat as failing only if the task explicitly requires fail-on-missing-requirement (otherwise output null requirement and omit from failing list).

Task-specific strict requirement noted by prompt:
- If a run has no thermocouple data, it is failing for peak requirement (Q03).

6. Conveyor feasibility (rule object approach)
Handbooks vary. Represent the rule as a structured object and compute required_min_speed_cm_min if possible.

Common patterns:
- Minimum dwell time across effective heated length:
  - Given: effective heated length L_eff_cm, minimum dwell t_min_s
  - speed_min_cm_min = (L_eff_cm / t_min_s) * 60

If parameters are missing, output:
- required_min_speed_cm_min = None
- meets = False (cannot prove feasible)



Output construction guardrails

1. Sorting
- Lists: sort by primary ID (run_id / board_family) lexicographically.
- Dicts keyed by ID: emit in sorted key order.

2. Rounding and NaNs
- Round floats to 2 decimals.
- Never emit NaN/Inf; use null.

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

3. Missing thermocouple data
If a run has no TC records (or no valid segments for a metric), set numeric outputs to null, and avoid claiming pass unless explicitly allowed by the task.



Deliverable and completion conditions (must be verifier-visible)

Write the required artifacts to the exact paths:
- /app/output/q01.json
- /app/output/q02.json
- /app/output/q03.json
- /app/output/q04.json
- /app/output/q05.json

Environment grounding constraint:
- Do not write to alternate directories.
- Do not assume external binaries for PDF extraction.
- Do not proceed past handbook-dependent computations unless cfg fields required for that computation are extracted (otherwise emit nulls and conservative compliance results).



Post-write schema validation (mandatory)

Execution anchor (place after writing all outputs):
- Action: reload each JSON from /app/output and validate schema, types, sortedness, and numeric hygiene.
- Evidence: validation passes without exceptions.

Validation checks to implement:
- q01.json: has keys ramp_rate_limit_c_per_s, violating_runs, max_ramp_by_run; violating_runs is list of strings; max_ramp_by_run values have tc_id and max_preheat_ramp_c_per_s; all floats are 2dp (or integer-like after rounding).
- q02.json: is a list; each item has required keys; status is exactly "compliant" or "non-compliant"; sorted by run_id.
- q03.json: has keys failing_runs, min_peak_by_run; if a run lacks TC data, it appears in failing_runs and has null metric fields.
- q04.json: list sorted by run_id; meets is boolean; numeric fields are number or null.
- q05.json: list sorted by board_family; runner_up_run_ids is a list (possibly empty); no duplicate run_ids within best+runner_ups per board_family.

If a schema check fails, fix the construction and rewrite before finishing.



## Minimal end-to-end scaffold

```python
import os, json, math
import pandas as pd

DATA_DIR = "/app/data"
OUT_DIR  = "/app/output"
os.makedirs(OUT_DIR, exist_ok=True)

runs = pd.read_csv(os.path.join(DATA_DIR, "mes_log.csv"))
tc   = pd.read_csv(os.path.join(DATA_DIR, "thermocouples.csv"))

runs["run_id"] = runs["run_id"].astype(str)
tc["run_id"]   = tc["run_id"].astype(str)
tc["tc_id"]    = tc["tc_id"].astype(str)

runs = runs.sort_values(["run_id"], kind="mergesort")
tc   = tc.sort_values(["run_id","tc_id","time_s"], kind="mergesort")

# 1) Preflight + extract handbook_text (dependency-free) + parse cfg with evidence checks
cfg = {...}  # fields remain None if not extractable

# 2) Compute per-run metrics deterministically with stable tie-breaks and interpolation
# 3) Build JSON objects with sorted IDs and 2dp rounding
# 4) Write outputs into /app/output
# 5) Reload and validate output schemas and sortedness before completion
```