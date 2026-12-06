# Representative thermocouple selection (handbook-grounded)

Use this procedure when the task asks for a single “representative” thermocouple for a run (often TAL / wetting time / peak compliance) and the handbook mentions thermocouple placement, cold spot, or worst-case logic.

## Algorithm

### Inputs
- `tc_metrics`: per-run, per-thermocouple table that already contains the computed metric of interest (e.g., `tal_s`, `peak_c`).
- `metric_name`: the column to reduce (string).
- `objective`: either `"min"` (conservative cold/worst-case) or `"max"`.
- `placement_rule`: extracted from handbook, possibly empty.
- optional `tc_metadata`: any available mapping from `tc_id` → location/description.

### Step 1 — Try handbook-specified placement
If `placement_rule` identifies a specific location/sensor and you can map it to a `tc_id`:
- choose that `tc_id` for the run.

Otherwise, continue to Step 2.

### Step 2 — Conservative fallback by metric
Choose by objective with deterministic tie-breaks:
- if `objective == "min"`: pick the smallest `metric_name` value (ignore nulls); tie-break by smallest `tc_id`.
- if `objective == "max"`: pick the largest `metric_name` value (ignore nulls); tie-break by smallest `tc_id`.

If all values are null for the run:
- representative tc is `null` and the run-level metric is `null`.

### Step 3 — Verification (must pass)
After selecting representative `tc_id` for each run:
1. Verify determinism: re-run selection after sorting input rows differently; selected `tc_id` must not change.
2. Verify conservatism when `objective == "min"`: selected value equals the minimum non-null value for that run.

If any verification fails:
- print the failing run(s), the candidate values, and fix the implementation to ignore nulls and apply the stated tie-break.

## Runnable Python sketch

```python
import pandas as pd

def select_representative_tc(tc_metrics: pd.DataFrame,
                             metric_name: str,
                             objective: str = "min",
                             forced_tc_by_run: dict | None = None):
    forced_tc_by_run = forced_tc_by_run or {}

    out_rows = []
    for run_id, g in tc_metrics.groupby("run_id", sort=False):
        if run_id in forced_tc_by_run:
            tc_id = forced_tc_by_run[run_id]
            val = g.loc[g["tc_id"].astype(str) == str(tc_id), metric_name]
            val = None if val.empty else val.iloc[0]
            out_rows.append({"run_id": str(run_id), "tc_id": str(tc_id), metric_name: val})
            continue

        gg = g[["tc_id", metric_name]].copy()
        gg["tc_id"] = gg["tc_id"].astype(str)
        gg = gg.dropna(subset=[metric_name])
        if gg.empty:
            out_rows.append({"run_id": str(run_id), "tc_id": None, metric_name: None})
            continue

        if objective == "min":
            gg = gg.sort_values([metric_name, "tc_id"], ascending=[True, True], kind="mergesort")
        elif objective == "max":
            gg = gg.sort_values([metric_name, "tc_id"], ascending=[False, True], kind="mergesort")
        else:
            raise ValueError("objective must be 'min' or 'max'")

        pick = gg.iloc[0]
        out_rows.append({"run_id": str(run_id), "tc_id": pick["tc_id"], metric_name: float(pick[metric_name])})

    return pd.DataFrame(out_rows).sort_values(["run_id"], kind="mergesort")

# --- runtime branch demo ---
# Branch A: forced handbook placement for some runs
# Branch B: fallback min/max selection

# --- verification ---
def verify_min_selection(tc_metrics: pd.DataFrame, selected: pd.DataFrame, metric_name: str):
    for run_id, g in tc_metrics.groupby("run_id"):
        vals = g[metric_name].dropna().tolist()
        sel = selected.loc[selected["run_id"] == str(run_id), metric_name]
        sel_val = None if sel.empty else sel.iloc[0]
        if not vals:
            if sel_val is not None:
                return False, run_id
        else:
            if sel_val != min(vals):
                return False, run_id
    return True, None
```

## What to write down in outputs/comments
- The extracted handbook rule (quote/section).
- Whether selection used a forced placement or fallback worst-case.
- The objective (min/max) and tie-break.
