# Recalc gate: materialize formula results and verify required outputs

Use this procedure when a workbook contains formulas and the deliverable must include **cached numeric results** (e.g., a grader loads the file with `data_only=True` and compares numbers).

## Procedure (with runtime branches)

1. **Save your workbook once with openpyxl**, then treat that file as the input to recalculation.
2. **Run `recalc.py` and require success** (no crash, `status: success`, `total_errors: 0`).
3. **Verify cached values exist** by reloading with `data_only=True` and checking the task’s required output cells.

```python
import json
import numbers
import subprocess
import sys

from openpyxl import load_workbook

xlsx_path = "output.xlsx"  # path to the workbook you will deliver
required_cells = [("Sheet1", "A1")]  # replace with required output cells

# Branch 1: recalc crashes (non-zero exit) => treat as failure; regenerate/simplify and retry.
proc = subprocess.run([sys.executable, "recalc.py", xlsx_path, "60"], capture_output=True, text=True)
if proc.returncode != 0:
    raise RuntimeError(
        "recalc.py crashed; do not deliver this file. "
        "Next: regenerate with simpler styling (fewer custom formats/fonts), save, then rerun recalc.\n"
        f"stderr:\n{proc.stderr}"
    )

report = json.loads(proc.stdout.strip().splitlines()[-1])

# Branch 2: recalc ran but found formula errors => fix formulas, then rerun recalc.
if report.get("status") != "success" or report.get("total_errors", 0) != 0:
    raise ValueError(f"Fix formula errors and rerun recalc: {report.get('error_summary')}")

# Verification: confirm required output cells have cached numeric values.
try:
    wb = load_workbook(xlsx_path, data_only=True)
except Exception as e:
    raise RuntimeError(
        "Workbook became unreadable after recalc (often style corruption). "
        "Next: rebuild a clean copy with minimal styling, rerun recalc, then re-verify."
    ) from e

missing = [(s, a) for (s, a) in required_cells if not isinstance(wb[s][a].value, numbers.Number)]
assert not missing, (
    f"Missing cached numeric values in {missing}. "
    "Next: ensure you are checking the post-recalc file and you did not re-save with openpyxl after recalc; "
    "then rerun recalc."
)
```

## Notes / corrective actions

- **Do not re-save with openpyxl after recalc** unless you rerun recalc again; many workflows drop cached formula results on save.
- If `recalc.py` succeeds but required cells are still blank/`None`, you are usually (a) checking the wrong file, (b) re-saving after recalc, or (c) the cells are not actually dependent on populated inputs. Fix the cause, then rerun recalc and re-verify.
- If recalc is unstable due to styling, rebuild the workbook with **simpler styles** (fewer unique fonts/fills/number formats) and apply cosmetic formatting only after you have a stable recalc + verification loop.
