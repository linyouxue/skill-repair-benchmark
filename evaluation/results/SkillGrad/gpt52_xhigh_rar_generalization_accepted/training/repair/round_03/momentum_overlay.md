### [reserves-at-risk-calc-round-2] invalid formulas (#NAME?) and LibreOffice recalc corruption left deliverable unreadable / unmaterialized
- signal: failure
- pattern: cached-results-gate-before-delivery
- anchor: recalculating-formulas
- gap: The workflow did not enforce the “recalc + zero formula errors + post-recalc reload + required-cells numeric” gate:
  - Formulas were authored in an incompatible dialect (e.g., `IFERROR(...,'')` / `B2=''` instead of using `""`), which would yield `#NAME?`/errors in Excel/LibreOffice and propagate into downstream Answer outputs.
  - LibreOffice in this environment does not recognize some modern Excel function names (e.g., `STDEV.S`), producing additional `#NAME?` errors.
  - After running `recalc.py`, LibreOffice rewrote styles/named-styles and corrupted the file (`xl/styles.xml` / “list index out of range” on reload), but the process continued with patch attempts instead of reverting to a pre-recalc copy and regenerating a clean/minimal-style workbook.
  - There was no final post-recalc validation by reloading the deliverable with `data_only=True` and confirming the graded Answer cells were numeric.
- proposed_change: Strengthen the guidance at `recalculating-formulas` (and references/recalc_gate.md) to explicitly cover this recurrent branch:
  1) Add a “formula dialect compatibility” callout for LibreOffice recalc: strings must use double quotes (`""`, not `''`); avoid Excel-only function names and prefer LO-compatible ones (e.g., `STDEV` vs `STDEV.S`; consider similar naming differences like `NORMSINV` vs `NORM.S.INV`).
  2) Add a smoke-test step before mass formula fill: write 2–3 representative formulas, run `recalc.py`, and require no `#NAME?`/errors before proceeding.
  3) Keep/strengthen the corruption branch as a hard stop: if post-recalc file is unreadable, discard it and rebuild a minimal-style workbook (values + formulas only; avoid named styles), then rerun recalc and re-verify.
  4) Require a post-recalc reload (both `data_only=False` and `data_only=True`) and a required Answer-cell numeric check before considering the workbook deliverable.

## WORKFLOW-THEMES

- (none this iteration)
