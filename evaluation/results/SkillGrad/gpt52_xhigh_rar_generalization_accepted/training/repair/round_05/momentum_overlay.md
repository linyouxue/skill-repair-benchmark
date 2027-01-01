### [reserves-at-risk-calc-round-4] LibreOffice recalc produced `#NAME?` due to unsupported function names; workflow did not hard-stop on zero-errors gate
- signal: failure
- pattern: cached-results-gate-before-delivery
- anchor: recalculating-formulas
- gap: The executor mass-filled formulas that relied on Excel-specific/newer functions (standard-normal inverse, `STDEV.S`, modern lookup), but did not smoke-test those functions under `recalc.py` before propagating. After `recalc.py` reported dozens of `#NAME?` errors in the Answer sheet, the workflow continued, leaving key intermediate cells (z-score/volatility) as errors and cascading `#NAME?` into exposure and RaR outputs.
- proposed_change: Update L2 **Recalculating formulas** AND `references/recalc_gate.md` to make the `#NAME?` branch more concrete: (a) treat any `#NAME?` as a Calc-compatibility hard stop, (b) include specific “safe replacement” guidance (e.g., `NORMSINV`/`NORMINV` or documented constant z-scores instead of `NORM.S.INV`; `STDEV` instead of `STDEV.S`; `VLOOKUP`/`INDEX(MATCH())` instead of `XLOOKUP`), and (c) require a 2–3 cell smoke test for every new function family before mass fill.

## WORKFLOW-THEMES

- (none this iteration)
