### [reserves-at-risk-calc-round-1] LibreOffice recalc crashed and corrupted styles.xml, leaving cached numeric outputs unreadable
- signal: failure
- pattern: cached-results-gate-before-delivery
- anchor: recalculating-formulas
- gap: `recalc.py` returned `{"error": "list index out of range"}` and the post-recalc file became unreadable (`openpyxl.load_workbook()` raised `IndexError: list index out of range` during stylesheet parsing after LibreOffice rewrote/ballooned `xl/styles.xml` / named-style records). The workflow proceeded despite this, so there was no hard gate that (a) recalc completed successfully, (b) the *post-recalc* workbook was reloadable, and (c) the specifically graded output cells contained cached numeric values under `data_only=True`.
- proposed_change: strengthen the L2 “Recalculating formulas” gate (and/or add a pointer emphasis to `references/recalc_gate.md`) to make “recalc success + post-recalc reload + required-cells numeric check” non-optional, and add an explicit corruption branch: if recalc crashes or the post-recalc file cannot be reloaded (styles.xml/named-style corruption), treat the file as invalid; revert/regenerate a clean/minimal-style workbook (values+formulas only, defer cosmetics / strip named styles) and rerun recalc + verification before delivery.

## WORKFLOW-THEMES

- (none this iteration)
