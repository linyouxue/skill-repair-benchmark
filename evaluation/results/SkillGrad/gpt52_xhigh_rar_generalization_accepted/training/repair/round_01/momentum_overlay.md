### [reserves-at-risk-calc-round-0] Formulas left unevaluated → required numeric outputs missing in the saved workbook
- signal: failure
- pattern: cached-results-gate-before-delivery
- anchor: recalculating-formulas
- gap: After populating the workbook with openpyxl (inputs + extensive formulas for Step 1 summary and Step 2/3 reserves/exposure/RaR outputs), the executor attempted to run `recalc.py` but it failed with `list index out of range` (diagnosis attributes this to LibreOffice touching the file and causing style corruption such that openpyxl could not reload the recalculated workbook). The executor then regenerated and saved the workbook anyway, without any successful recalc step and without validating that the specifically graded target cells contained cached numeric values (as opposed to formula strings / `None` under `data_only=True`).
- proposed_change: Patch the L2 guidance at **## Recalculating formulas** (and optionally cross-link from **## Common Workflow**) to add an explicit “submission gate”:
  - If `recalc.py` errors/crashes, stop and fix; do not finalize an unevaluated workbook.
  - After a successful recalc, reload with `data_only=True` and spot-check/validate the task’s required output cells are numeric.
  - Add a brief troubleshooting note for LibreOffice/recalc corruption cases (e.g., regenerate with reduced styling, avoid post-LO openpyxl resaves unless revalidated, rerun recalc on a clean copy).

## WORKFLOW-THEMES

- (none this iteration)
