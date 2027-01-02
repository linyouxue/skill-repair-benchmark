# Pattern record

### cached-results-gate-before-delivery | workflow | do not deliver formula-based workbooks until formulas are recalculated and required outputs are verified as numeric
- anchor: recalculating-formulas
- appeared_in: iter_0, iter_1, iter_2, iter_4
- description: When a workbook is built/edited with openpyxl, formulas are written as strings and typically have no cached (evaluated) values. Any downstream checker that reloads the file with `data_only=True` (or otherwise expects materialized numbers) will see blanks/`None` unless the workbook has been recalculated and saved by a spreadsheet engine.

  This becomes more failure-prone when the recalculation engine (LibreOffice via `recalc.py`) crashes, finds formula errors, or rewrites the workbook into an unreadable/corrupted state (often via `xl/styles.xml` / named-style expansion). In those cases, “formulas exist” is not sufficient: the deliverable must also be *reloadable* by the same libraries/verifier path and must expose numeric cached values in the specifically graded cells.

  Recurring mechanisms across iterations include:
  - Treating recalc as best-effort: continuing after `recalc.py` reports errors or crashes instead of stopping, fixing/regenerating, and rerunning.
  - Not performing a post-recalc reload (`data_only=False` and `data_only=True`) and target-cell numeric check.
  - LibreOffice formula-dialect mismatches that create `#NAME?` cascades under `recalc.py` (e.g., writing empty strings as `''` instead of `""`, or using function names unsupported by LibreOffice in this environment such as `STDEV.S` instead of `STDEV`; similar issues can apply to other Excel-vs-LO naming differences like `NORM.S.INV`/`NORM.INV` and modern lookup functions like `XLOOKUP`).
  - LibreOffice-induced corruption (style/named-style explosion) that makes the post-recalc workbook unreadable to openpyxl; attempting incremental “patch” saves on top of the corrupted file instead of reverting to the pre-recalc copy and rebuilding a minimal-style workbook.

  Concrete examples:
  - In reserves-at-risk-calc (round 0 / iter_0), the executor inserted many formulas but `recalc.py` failed (exception) and the workflow continued without any successful recalculation or `data_only=True` target-cell verification, leading to blank/incorrect graded outputs.
  - In reserves-at-risk-calc (round 1 / iter_1), `recalc.py` returned `{"error": "list index out of range"}` and the post-recalc workbook could not be loaded by openpyxl (`IndexError: list index out of range` during stylesheet parsing after LibreOffice rewrote/ballooned `xl/styles.xml`). The workflow still left the final output in a corrupted/unverifiable state instead of regenerating a clean, recalc-safe file and re-running the gate checks.
  - In reserves-at-risk-calc (round 2 / iter_2), the workbook would contain widespread `#NAME?`/blank outputs because formulas were authored in an incompatible dialect (notably `''` for empty string and `STDEV.S`), and LibreOffice recalc again produced a corrupted/unreadable deliverable; the workflow did not hard-stop on “formula errors or unreadable after recalc” and did not verify required Answer cells as numeric post-recalc.
  - In reserves-at-risk-calc (round 4 / iter_4), `recalc.py` reported dozens of `#NAME?` cells concentrated in the Answer sheet because the workbook used Excel-specific/newer function names (standard-normal inverse, sample-stdev variant, modern lookup). Those errors propagated into downstream exposure and RaR calculations; the workflow did not iterate to replace incompatible functions and revalidate that the graded Answer cells were numeric with `total_errors: 0`.
- latest_executor_action: Treat formula materialization as a blocking deliverable requirement:
  1) Before mass-filling formulas, do a **smoke test**: write 2–3 representative formulas (covering every new/“fancy” function family you plan to use), run `recalc.py`, and confirm they compute (no `#NAME?`), so you catch formula-dialect/function-name issues early.
  2) After the final openpyxl save, keep a pre-recalc copy, then run `python recalc.py <file.xlsx>` and require: process exit code 0 (no crash), JSON `status: success`, and `total_errors: 0`.
  3) Immediately after recalc, verify the *same* post-recalc file is readable: reload once normally (`load_workbook(...)`) and once with `data_only=True`.
  4) With `data_only=True`, explicitly confirm the task’s required/graded output cells contain numeric values (not formula strings/`None`/blank).
  5) If recalc crashes OR reports any formula errors OR the post-recalc workbook is unreadable/corrupted (e.g., stylesheet/named-style issues), do **not** submit. Revert to the pre-recalc workbook and regenerate a clean/recalc-safe copy (strip or avoid complex styling/named styles; rebuild a minimal workbook with values+formulas only; postpone cosmetic formatting), then rerun recalc and re-verify.
  6) When `#NAME?` appears, assume a **LibreOffice compatibility** problem until proven otherwise:
     - String literals use double quotes (`""`, not `''`).
     - Prefer Calc-safe/legacy equivalents for critical stats/lookups (examples: `STDEV` vs `STDEV.S`; `NORMSINV`/`NORMINV` vs `NORM.S.INV`/`NORM.INV`; `VLOOKUP` or `INDEX(MATCH())` vs `XLOOKUP`).
     - If no compatible function exists for a constant (e.g., a fixed confidence z-score), consider a documented numeric constant as a last resort.
     After rewriting, rerun the smoke test + full recalc gate.
  7) Avoid re-saving with openpyxl after recalc unless you plan to rerun recalc again.

  Only consider a paste-values fallback for the specifically graded output cells if the task/verifier demonstrably requires literal values and a stable recalc path cannot be achieved.
- remedy_log:
  - iter_0 | diagnosis: executor saved a workbook containing formulas but no evaluated/cached results after `recalc.py` failed; no post-save reload (`data_only=True`) check of the required output cells was performed
            | patch: (proposed) strengthen L2 “Recalculating formulas” and/or “Common Workflow” to (a) make “recalc success + reload with data_only + check required cells are numeric” an explicit hard gate, and (b) add a short troubleshooting branch for `recalc.py` exceptions / LibreOffice-induced corruption (regenerate with minimal styling, avoid re-saving post-LO with openpyxl unless revalidated, etc.)
  - iter_1 | diagnosis: `recalc.py` crashed (`{"error":"list index out of range"}`) and LibreOffice rewrote/ballooned `xl/styles.xml`, producing a workbook that openpyxl could not reload (stylesheet parsing `IndexError`); workflow still did not gate delivery on “recalc success + file reloadable + required cells numeric”
            | patch: (proposed) extend the recalc gate text to explicitly treat “post-recalc file unreadable (styles.xml/named-style corruption)” as a first-class failure branch with a concrete corrective action: regenerate a clean/minimal-style workbook (or a values+formulas-only rebuild) and rerun recalc + `data_only` target-cell checks before delivery
  - iter_2 | diagnosis: workbook contained formula-dialect incompatibilities that would produce `#NAME?`/blank results under LibreOffice recalc (notably `''` for empty strings and `STDEV.S`), and the post-recalc workbook again became unreadable; executor did not hard-stop on recalc errors/corruption or verify required Answer cells as numeric post-recalc
            | patch: (proposed) update L2 “Recalculating formulas” (and/or references/recalc_gate.md) to add an explicit “LibreOffice formula compatibility” note (double quotes for strings; LO-compatible function names like `STDEV`), plus a small preflight/smoke-test step (recalc after 2–3 representative formulas) to catch `#NAME?` early; keep the existing corruption branch: discard corrupted post-recalc files and rebuild a minimal-style workbook before rerunning recalc
  - iter_4 | diagnosis: `recalc.py` reported dozens of `#NAME?` errors in key Answer cells because formulas used unsupported Excel-specific/newer functions (e.g., standard-normal inverse, `STDEV.S`, modern lookup); workflow proceeded without rewriting formulas to Calc-compatible equivalents and rerunning the recalc + “required cells numeric” gate
            | patch: (proposed) extend L2 “Recalculating formulas” AND references/recalc_gate.md with a compact “function-compatibility shim” note: list known risky functions (e.g., `NORM.S.INV`/`NORM.INV`, `STDEV.S`, `XLOOKUP`) and preferred replacements (`NORMSINV`/`NORMINV` or documented constant z-scores; `STDEV`; `VLOOKUP`/`INDEX(MATCH())`); explicitly require a 2–3 cell smoke test for every new function family before mass-fill, and treat any `#NAME?` as a hard stop until replaced and revalidated

### horizon-unit-alignment-sanity-check | workflow | prevent scale errors by aligning time-horizon (annualized vs period) and unit (percent vs decimal) assumptions in financial formulas
- anchor: financial-models
- appeared_in: iter_3
- description: Some financial tasks provide multiple versions of the same metric at different horizons/units (e.g., a “recent 3‑month volatility” and an “annualized volatility” derived from it). If the executor selects the wrong horizon (or mixes percent/decimal conventions), downstream outputs can be systematically mis-scaled while still being internally consistent and free of Excel formula errors.

  In reserves-at-risk-calc (round 3 / iter_3), the intermediate gold-price series and Step 1 summary statistics matched expectations, but the country-level “valuation exposure (95% shock)” and downstream RaR percentages were consistently too large because the executor used the Step 1 **annualized** 3‑month volatility in the shock/exposure formula even though the task hint framed the result as a **near-term valuation swing**. The executor did run recalculation and confirmed cells were numeric, but skipped the unit/horizon sanity check that would have caught the mismatch.
- latest_executor_action: Before mass-filling or finalizing a financial formula that applies a rate/volatility/shock:
  1) Identify the intended interpretation/horizon from the prompt (e.g., “near-term”, “3‑month”, “annual”, “monthly”).
  2) For each candidate input series, explicitly note its horizon and unit (annualized vs non-annualized; percent vs decimal).
  3) Convert to a single consistent convention (e.g., volatility as a decimal for multiplication).
  4) If you need a horizon conversion, apply it explicitly (e.g., volatility scaling by √time), rather than swapping in an annualized figure by default.
  5) Do a back-of-envelope spot check on 1–2 representative rows: compute exposure using both plausible volatility inputs and confirm which magnitude matches the prompt’s interpretation before you propagate the formula across all countries.
- remedy_log:
  - iter_3 | diagnosis: executor built exposure/RaR formulas using the Step 1 “annualized” 3‑month volatility, producing systematically too-large “valuation exposure (95% shock)” and RaR% values; no explicit check was performed to ensure the volatility horizon matched the prompt’s “near-term” interpretation (a 1-country manual comparison to the non-annualized 3‑month vol would have revealed the mismatch)
            | patch: (proposed) add an explicit “units & horizon sanity-check” rule to L2 ## Financial models (or a small new H2 section): require (a) selecting the metric version that matches the prompt’s horizon, (b) explicit horizon scaling if conversion is needed (don’t substitute annualized numbers implicitly), and (c) a 1–2 row back-of-envelope magnitude check before propagating formulas; optionally add a short L3 checklist in a new references/horizon_unit_check.md
