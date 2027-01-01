# Batch Diagnoses

## Task reserves-at-risk-calc (round 0)

LABEL: Formulas left unevaluated

The cell comparison shows that many of the required numeric outputs (the “Step 1” summary numbers and the downstream “Step 2/3” quantitative results like reserve values/exposure/total reserves/RaR) did not match the expected values and appear blank/incorrect in the saved file. This is consistent with the workbook containing formulas in those target cells but no computed (cached) results.

From the trace, the agent used `openpyxl` to populate inputs and write Excel formulas throughout the workbook (log returns, rolling volatilities, lookup formulas, exposure, and RaR). They then attempted to run the provided LibreOffice-based `recalc.py` to materialize values, but `recalc.py` failed with `list index out of range` (openpyxl could not reload the recalculated file due to style corruption after LibreOffice touched it). Instead of resolving recalculation, the agent regenerated the workbook and saved it *without* any successful recalculation step. That leaves formula cells with no cached results, which commonly read back as `None`/blank under `data_only=True`, causing verification failures.

The correct approach would have been to ensure the final workbook contains evaluated values in the checked cells—either by:
- Successfully recalculating with a spreadsheet engine and saving (so formula cells have cached results), then verifying by reloading with `data_only=True` and confirming the target cells are numbers; or
- Writing the computed numbers directly into the target output cells (or paste-values workflow) if the verifier expects literal values rather than formulas.

A key skipped safety step: after recalculation failed, the agent still finalized and saved the output without validating that the specific target cells contained computed numeric values (not just formula strings). A simple “reload + check target cells’ values” verification would have immediately revealed the missing results and prevented submission of an unevaluated workbook.
