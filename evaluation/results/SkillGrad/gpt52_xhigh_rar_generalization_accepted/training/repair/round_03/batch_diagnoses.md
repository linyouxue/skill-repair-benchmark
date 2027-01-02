# Batch Diagnoses

## Task reserves-at-risk-calc (round 2)

LABEL: Invalid formulas and corrupted output

The output workbook likely failed in two ways that would show up in a cell-by-cell check: (1) many calculated cells (gold log returns/volatilities and the downstream “Answer” outputs like exposure and RaR) would evaluate to Excel errors or blanks instead of the expected numeric results, and (2) after attempting recalculation, the produced file became unreadable to openpyxl (and any verifier using it), so target cells could not be reliably extracted/validated.

From the trace, the agent’s approach was:
- Load `/root/data/test-rar.xlsx` with openpyxl, paste prices from `/root/data/gold-prices.xlsx` into the “Gold price” sheet, and write formulas for log returns and rolling volatilities.
- Populate the “Answer” sheet with formulas linking to those volatility cells, plus country/value tables and exposure/RaR formulas.
- Run `/skills/xlsx/recalc.py` (LibreOffice headless recalculation) on the deliverable.

This led to incorrect output because:
- The agent wrote Excel formulas using **single quotes to represent empty strings** (e.g., `B2=''`, `IFERROR(...,'')`). In Excel/Calc formulas, strings must be in **double quotes** (`""`). Using `''` typically produces `#NAME?` or other errors, propagating into all downstream calculations.
- The volatility formulas used **`STDEV.S`**, which LibreOffice’s Excel-compatibility layer in this environment does **not** recognize (it returns `#NAME?`; the legacy compatible function is `STDEV`). So even with correct quoting, volatility cells would not compute under the recalculation tool.
- Running LibreOffice recalculation on the styled template caused **style/named-style explosion** (`xl/styles.xml`) and invalid style references, producing `IndexError: list index out of range` when reloading with openpyxl. The agent observed this (“list index out of range”) but continued with patch attempts instead of regenerating a clean workbook, leaving the deliverable in a broken state.

A correct approach would have been:
- Use valid Excel formula syntax (double quotes for strings) and LibreOffice-compatible function names (`STDEV`, `NORMSINV` instead of `NORM.S.INV`, etc.).
- Follow the skill’s “recalc gate” guidance: **save a pre-recalc copy**, run recalc only after final save, and if LibreOffice corrupts the workbook, **discard it and regenerate a minimal-style workbook** (values + formulas only) before recalculating again.
- After recalculation, explicitly verify: reload the post-recalc file with openpyxl (`data_only=True` and `False`), confirm required “Answer” cells are numeric, and confirm zero formula errors.

A key skipped reasoning/verification step was not validating the formula language/syntax and recalculation compatibility before mass-filling formulas, and not performing the final “post-save/post-recalc target-cell check” before considering the workbook complete. This would have caught the `''` quoting issue and the LibreOffice incompatibilities (and the style corruption) early enough to switch to a safe workflow.
