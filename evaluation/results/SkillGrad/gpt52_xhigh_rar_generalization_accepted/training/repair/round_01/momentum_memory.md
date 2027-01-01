# Pattern record

### cached-results-gate-before-delivery | workflow | do not deliver formula-based workbooks until formulas are recalculated and required outputs are verified as numeric
- anchor: recalculating-formulas
- appeared_in: iter_0
- description: When a workbook is built/edited with openpyxl, formulas are written as strings and typically have no cached (evaluated) values. Any downstream checker that reloads the file with `data_only=True` (or otherwise expects materialized numbers) will see blanks/`None` unless the workbook has been recalculated and saved by a spreadsheet engine.

  In reserves-at-risk-calc (round 0), the executor populated inputs and inserted many formulas for Step 1–3 outputs, but the LibreOffice-based `recalc.py` run failed (exception: `list index out of range`, attributed in the diagnosis to LibreOffice causing style corruption that prevented openpyxl from reloading the recalculated file). The executor then regenerated and saved the workbook without any successful recalculation step and without verifying that the specific checked output cells contained numeric values, leading to blank/incorrect results.

  The core failure mode is treating “recalc + verify cached results” as best-effort instead of a hard gate before submission—especially when `recalc.py` crashes (not just returning `errors_found`) and the workflow continues anyway.
- latest_executor_action: Treat formula materialization as a blocking deliverable requirement:
  1) After writing formulas, run `python recalc.py <file.xlsx>` until it returns a successful status (not an exception) and reports zero formula errors.
  2) After recalc, reload the *final* file with `load_workbook(..., data_only=True)` and explicitly confirm the task’s required output cells contain numeric values (not formula strings/`None`/blank).
  3) If recalc fails/crashes or produces an unreadable/corrupted workbook, do **not** submit; instead, iterate on the workbook (e.g., regenerate with simpler styles, isolate/strip problematic formatting, or adjust the recalc workflow) until recalc + reload + target-cell numeric checks pass. Only consider a paste-values fallback for the specifically graded output cells if the task/verifier demonstrably requires literal values and a stable recalc path cannot be achieved.
- remedy_log:
  - iter_0 | diagnosis: executor saved a workbook containing formulas but no evaluated/cached results after `recalc.py` failed; no post-save reload (`data_only=True`) check of the required output cells was performed
            | patch: (proposed) strengthen L2 “Recalculating formulas” and/or “Common Workflow” to (a) make “recalc success + reload with data_only + check required cells are numeric” an explicit hard gate, and (b) add a short troubleshooting branch for `recalc.py` exceptions / LibreOffice-induced corruption (regenerate with minimal styling, avoid re-saving post-LO with openpyxl unless revalidated, etc.)
