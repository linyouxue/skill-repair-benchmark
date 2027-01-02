# Batch Diagnoses

## Task reserves-at-risk-calc (round 1)

LABEL: Workbook corruption after recalculation

The produced file likely only matched the “easy” targets (copied raw inputs like the gold prices and the country-name labels), while many checked numeric outputs (log-return/volatility outputs and the downstream exposure/RaR numbers in the answer tables) did not match. The run wrote formulas into those cells but failed to deliver stable, readable, recalculated results, so the verifier could not consistently obtain the expected numeric values.

From the trace, the agent’s approach was:
- Load the template workbook, paste the gold price series into the data column, and write Excel formulas for log returns and rolling volatilities.
- Populate the answer tables largely via INDEX+MATCH formulas (and some direct text for country names).
- Run the provided LibreOffice-based `recalc.py` to materialize formula values.

The failure mechanism is visible in the recalc attempts: `recalc.py` returned `{"error": "list index out of range"}` and subsequent `openpyxl.load_workbook()` calls on the output file threw `IndexError: list index out of range` during stylesheet parsing. The agent then confirmed that LibreOffice rewrote `xl/styles.xml` (ballooning it and introducing problematic named-style records). In other words: the recalculation step corrupted the workbook’s style metadata in a way that openpyxl (and likely the verifier) could not reliably load/read, so the calculated cells were effectively unusable even if the formulas were present.

A correct approach would have been:
- Still write the required Excel formulas, but avoid producing an xlsx that becomes unreadable after recalculation. Practically, that means either:
  - Recalculate without triggering LibreOffice to rewrite/expand the template’s named styles (e.g., recalc a simplified/“clean” copy with minimal styles), or
  - Rebuild a minimal workbook (values + formulas only) and then recalc that, or
  - If the verifier accepts formulas directly, skip LibreOffice recalc entirely and validate the formulas/cell placement instead.
- After the final save, explicitly verify the specific target cells the grader checks by reloading the workbook (or extracting via the same mechanism the verifier uses) and confirming they contain numeric values rather than blanks/formula strings/errors.

A key skipped prevention step: the agent did not gate delivery on a successful recalc + post-recalc validation. They ran `recalc.py`, saw it failed, but the workflow still left the final output in the corrupted/unverifiable state instead of reverting to the pre-recalc workbook or generating a clean recalculation-safe file and then checking the required answer cells before finalizing.
