# Recalc gate: materialize formula results and verify required outputs

Use this procedure when a workbook contains formulas and the deliverable must include **cached numeric results** (e.g., a grader loads the file with `data_only=True` and compares numbers).

## Procedure (with runtime branches)

1. **Save your workbook once with openpyxl**, and keep a *pre-recalc copy* so you can revert if recalculation corrupts the file.
2. **Run `recalc.py` and require success** (no crash, `status: success`, `total_errors: 0`).
3. **Verify the post-recalc file is reloadable** (normal load and `data_only=True`) and that required output cells have cached numeric values.

```python
import json
import numbers
import subprocess
import sys

from openpyxl import load_workbook

xlsx_path = "output.xlsx"  # path to the workbook you will deliver
required_cells = [("Sheet1", "A1")]  # replace with required output cells

proc = subprocess.run([sys.executable, "recalc.py", xlsx_path, "60"], capture_output=True, text=True)

# Branch 1: recalc crashes (non-zero exit) OR returns an exception payload => do not deliver.
if proc.returncode != 0:
    raise RuntimeError(
        "recalc.py crashed; do not deliver this file. "
        "Next: revert to the pre-recalc copy, regenerate with minimal styling (values+formulas only), then rerun recalc.\n"
        f"stderr:\n{proc.stderr}"
    )

try:
    report = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception as e:
    raise RuntimeError(
        "Could not parse recalc.py JSON output; treat this as a recalc failure. "
        "Next: rerun recalc with a longer timeout; if it persists, regenerate a clean/minimal-style workbook and retry."
    ) from e

if report.get("error"):
    raise RuntimeError(
        f"recalc.py reported an internal error: {report['error']}. "
        "Next: revert/regenerate a clean/minimal-style workbook and rerun recalc."
    )

# Branch 2: recalc ran but found formula errors => fix formulas, then rerun recalc.
if report.get("status") != "success" or report.get("total_errors", 0) != 0:
    raise ValueError(f"Fix formula errors and rerun recalc: {report.get('error_summary')}")

# Branch 3: workbook became unreadable after recalc (often style/named-style corruption).
try:
    load_workbook(xlsx_path, data_only=False)
    wb_values = load_workbook(xlsx_path, data_only=True)
except Exception as e:
    raise RuntimeError(
        "Workbook became unreadable after recalc. Do not deliver. "
        "Next: rebuild a clean copy with minimal styling (avoid named styles/complex formats), rerun recalc, then re-verify."
    ) from e

# Verification: confirm required output cells have cached numeric values.
missing = [(s, a) for (s, a) in required_cells if not isinstance(wb_values[s][a].value, numbers.Number)]
assert not missing, (
    f"Missing cached numeric values in {missing}. Next: confirm you are checking the post-recalc file, "
    "avoid re-saving with openpyxl after recalc, and ensure the inputs feeding these cells are populated; then rerun recalc."
)
```

## Notes / corrective actions

- **Do not re-save with openpyxl after recalc** unless you rerun recalc again; many workflows drop cached formula results on save.
- If `recalc.py` succeeds but required cells are still blank/`None`, you are usually (a) checking the wrong file, (b) re-saving after recalc, or (c) the cells are not actually dependent on populated inputs. Fix the cause, then rerun recalc and re-verify.
- If recalc is unstable due to styling, rebuild the workbook with **simpler styles** (fewer unique fonts/fills/number formats) and apply cosmetic formatting only after you have a stable recalc + verification loop.
