# Batch Diagnoses

## Task reserves-at-risk-calc (round 4)

LABEL: Unsupported spreadsheet functions

The produced workbook likely had many key result cells showing Excel errors (especially `#NAME?`) instead of numeric outputs for the step summaries (z‑score, volatilities, valuation exposure, and RaR). The agent’s own `recalc.py` run reported dozens of `#NAME?` cells concentrated in the “Answer” sheet, and those errors would propagate into downstream calculations (exposures and RaR), causing a large fraction of the checker’s target cells to mismatch.

From the execution trace, the agent generated the model by writing formulas with openpyxl, then relied on LibreOffice-based `recalc.py` to materialize cached values. The formulas used newer/Excel-specific function names (e.g., the standard normal inverse, sample stdev variant, and modern lookup), which LibreOffice’s XLSX calculation path did not recognize, producing `#NAME?`. Because the volatility cells and z-score cells were errors, any cell multiplying by them (exposure and RaR) also became errors. Separately, the agent initially attempted to recalc the original template file and LibreOffice corrupted its styles, making the file unloadable in openpyxl; they worked around this by rebuilding a “clean” workbook, but didn’t resolve the formula-compatibility issue.

A correct approach would have:
- Used LibreOffice-compatible/legacy equivalents for all critical functions (e.g., older normal-inverse and standard-deviation function names; avoid modern lookup functions and stick to INDEX/MATCH or VLOOKUP-style formulas that Calc reliably supports).
- Smoke-tested 2–3 representative formulas with `recalc.py` before mass-filling, then re-ran recalc and confirmed the specific answer cells were numeric (not `None`/errors) before saving the final deliverable.
- (If needed) clarified and implemented the intended volatility horizon/annualization consistently, rather than mixing horizon scaling and annualization in a way that could diverge from the prompt’s interpretation.

A reasoning/verification step was effectively skipped: the agent filled the entire workbook with formulas before confirming that the chosen functions would evaluate under the LibreOffice recalculation engine, and they proceeded even after `recalc.py` reported many formula errors instead of iterating to replace incompatible formulas and revalidate the target cells.
