# Recalc gate: materialize formula results and verify required outputs

Use this procedure when a workbook contains formulas and the deliverable must include **cached numeric results** (e.g., a grader loads the file with `data_only=True` and compares numbers).

## LibreOffice/Calc compatibility notes (common `#NAME?` causes)

- **Treat any `#NAME?` as a hard stop.** In this environment it usually means LibreOffice/Calc cannot interpret a function name or formula dialect you wrote; fix the formula text and rerun recalc before you propagate or deliver.
- **String literals** in formulas must use double quotes (`""`), not two single quotes (`''`). (Single quotes are valid for *sheet names* like `'My Sheet'!A1`—this rule is only about string literals.)
- Some **modern Excel functions / new names for old functions** may not be recognized by LibreOffice’s headless recalculation here. Prefer Calc-safe/legacy equivalents and verify via smoke test:
  - `STDEV.S(...)` → `STDEV(...)` (sample stdev)
  - `STDEV.P(...)` → `STDEVP(...)` (population stdev)
  - `NORM.S.INV(p)` → `NORMSINV(p)` (standard normal inverse)
  - `NORM.INV(p, mean, stdev)` → `NORMINV(p, mean, stdev)`
  - `XLOOKUP(...)` → `VLOOKUP(...)` or `INDEX(MATCH())`
- If a problematic function is only used to produce a **constant** (e.g., a fixed quantile), consider placing that constant in a clearly documented assumption/input cell and referencing it, rather than relying on a function Calc cannot evaluate.
- Before mass-filling a new formula pattern, do a **smoke test**: put it in 2–3 representative cells, run this gate (with those cells listed in `required_cells`), and require zero errors before you propagate it across the sheet.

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
summary = report.get("error_summary") or {}
if report.get("status") != "success" or report.get("total_errors", 0) != 0:
    if "#NAME?" in summary:
        raise ValueError(
            "Found #NAME? errors. Treat this as a Calc-compatibility hard stop.\n"
            "Next: rewrite formulas to use Calc-safe equivalents, then rerun the smoke test + full recalc gate.\n"
            "Common shims: STDEV.S->STDEV, STDEV.P->STDEVP, NORM.S.INV->NORMSINV, NORM.INV->NORMINV, XLOOKUP->VLOOKUP/INDEX(MATCH()).\n"
            f"Details: {summary.get('#NAME?')}"
        )
    raise ValueError(f"Fix formula errors and rerun recalc: {summary}")

# Branch 3: workbook became unreadable after recalc (often style/named-style corruption).
try:
    load_workbook(xlsx_path, data_only=False)
    wb_values = load_workbook(xlsx_path, data_only=True)
except Exception as e:
    raise RuntimeError(
        "Workbook became unreadable after recalc. Do not deliver. "
        "Next: discard this post-recalc file, revert to the pre-recalc copy, rebuild a clean/minimal-style workbook "
        "(avoid named styles/complex formats), rerun recalc, then re-verify."
    ) from e

# Verification: confirm required output cells have cached numeric values.
missing = [(s, a) for (s, a) in required_cells if not isinstance(wb_values[s][a].value, numbers.Number)]
assert not missing, (
    f"Missing cached numeric values in {missing}. Next: confirm you are checking the post-recalc file, "
    "avoid re-saving with openpyxl after recalc, and ensure the inputs feeding these cells are populated; then rerun recalc."
)
```

## If LibreOffice corrupts the file: rebuild a minimal workbook (values + formulas only)

Use this when `recalc.py` reports success (or partial success) but the output file becomes unreadable to openpyxl (often due to `xl/styles.xml` / named-style expansion).

- **Branch A (preferred when a template must be preserved):** start from a fresh copy of the original template and reapply only the necessary value/formula edits, minimizing new styles/named styles; then rerun the gate.
- **Branch B (fallback):** rebuild a clean workbook that copies only cell values/formulas (no styles), then rerun the gate.

```python
from openpyxl import Workbook, load_workbook

src_path = "pre_recalc.xlsx"  # your saved pre-recalc copy
clean_path = "clean_minimal.xlsx"

wb_src = load_workbook(src_path, data_only=False)
wb_dst = Workbook()

# Remove the default sheet created by Workbook() if it's not needed.
wb_dst.remove(wb_dst.active)

for name in wb_src.sheetnames:
    ws_src = wb_src[name]
    ws_dst = wb_dst.create_sheet(title=name)

    for row in ws_src.iter_rows():
        for c in row:
            if c.value is None:
                continue
            ws_dst.cell(row=c.row, column=c.col_idx, value=c.value)

wb_dst.save(clean_path)

# Verification: ensure the rebuilt file is readable; if not, the source copy is not actually clean.
try:
    load_workbook(clean_path, data_only=False)
except Exception as e:
    raise RuntimeError(
        "Rebuilt workbook is still unreadable. Next: ensure src_path points to the pre-recalc file (not the corrupted post-recalc file) "
        "and strip more features (charts, images, conditional formats) by rebuilding from a fresh template."
    ) from e
```

## Notes / corrective actions

- **Do not re-save with openpyxl after recalc** unless you rerun recalc again; many workflows drop cached formula results on save.
- If `recalc.py` succeeds but required cells are still blank/`None`, you are usually (a) checking the wrong file, (b) re-saving after recalc, or (c) the cells are not actually dependent on populated inputs. Fix the cause, then rerun recalc and re-verify.
- If recalc is unstable due to styling, rebuild the workbook with **simpler styles** (fewer unique fonts/fills/number formats) and apply cosmetic formatting only after you have a stable recalc + verification loop.
