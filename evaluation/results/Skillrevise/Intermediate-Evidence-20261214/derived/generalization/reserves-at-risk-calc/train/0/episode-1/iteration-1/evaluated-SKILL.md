---
name: xlsx
description: "Comprehensive spreadsheet creation, editing, and analysis with support for formulas, formatting, data analysis, and visualization. When Claude needs to work with spreadsheets (.xlsx, .xlsm, .csv, .tsv, etc) for: (1) Creating new spreadsheets with formulas and formatting, (2) Reading or analyzing data, (3) Modify existing spreadsheets while preserving formulas, (4) Data analysis and visualization in spreadsheets, or (5) Recalculating formulas"
license: Proprietary. LICENSE.txt has complete terms
---

# Requirements for Outputs

## All Excel files

### Zero Formula Errors
- Every Excel model MUST be delivered with ZERO formula errors (#REF!, #DIV/0!, #VALUE!, #N/A, #NAME?)

### Preserve Existing Templates (when updating templates)
- Study and EXACTLY match existing format, style, and conventions when modifying files
- Never impose standardized formatting on files with established patterns
- Existing template conventions ALWAYS override these guidelines

## Financial models

### Color Coding Standards
Unless otherwise stated by the user or existing template

#### Industry-Standard Color Conventions
- Blue text (RGB: 0,0,255): Hardcoded inputs, and numbers users will change for scenarios
- Black text (RGB: 0,0,0): ALL formulas and calculations
- Green text (RGB: 0,128,0): Links pulling from other worksheets within same workbook
- Red text (RGB: 255,0,0): External links to other files
- Yellow background (RGB: 255,255,0): Key assumptions needing attention or cells that need to be updated

### Number Formatting Standards

#### Required Format Rules
- Years: Format as text strings (e.g., "2024" not "2,024")
- Currency: Use $#,##0 format; ALWAYS specify units in headers ("Revenue ($mm)")
- Zeros: Use number formatting to make all zeros "-", including percentages (e.g., "$#,##0;($#,##0);-")
- Percentages: Default to 0.0% format (one decimal)
- Multiples: Format as 0.0x for valuation multiples (EV/EBITDA, P/E)
- Negative numbers: Use parentheses (123) not minus -123

### Formula Construction Rules

#### Assumptions Placement
- Place ALL assumptions (growth rates, margins, multiples, etc.) in separate assumption cells
- Use cell references instead of hardcoded values in formulas

#### Formula Error Prevention
- Verify all cell references are correct
- Ensure consistent formulas across ranges
- Verify no unintended circular references

#### Documentation Requirements for Hardcodes
- Only hardcode values if the task explicitly requires constants (or if a required Excel function is provably unavailable after verification).
- If hardcoding is permitted/required, document the constant in-sheet adjacent to the input cell.

# XLSX creation, editing, and analysis

## Overview

A user may ask you to create, edit, or analyze the contents of an .xlsx file. You have different tools and workflows available for different tasks.

## Important Requirements

### Formula evaluation and verifier alignment (MANDATORY GATE)
If you write or change formulas that a verifier will grade by value, you MUST run a deterministic recalculation + error scan and confirm key graded cells evaluate to numeric values. Do not claim completion without this gate.

## Reading and analyzing data

### Data analysis with pandas
Use pandas for read-only analysis. Do not compute graded numeric outputs in Python and paste values unless the task explicitly allows it.

## CRITICAL: Use Formulas, Not Hardcoded Values
Always prefer Excel formulas and cell references. Do not replace formulas with constants unless the task explicitly allows constants or you have verified the target calculation engine cannot evaluate the required function.

## Common Workflow (checkpointed)

### Checkpoint 0: Preflight inputs and environment (no edits yet)
1. Confirm input workbook path(s) exist and are readable.
2. Open the workbook you intend to edit and list sheet names.
3. Hard precondition: if the task references specific sheets (e.g., "Gold price", "Answer", "Value", "Volume", "Total Reserves"), the workbook you edit MUST contain them.
   - If the instructed workbook does not contain required sheets, STOP and resolve the mismatch (ask for the correct template path or search within the provided data directory and report what you found). Do not silently switch to an unstated template.

Execution anchor (place here):
- Action: print/inspect wb.sheetnames for the target workbook.
- Evidence: required sheet names are present before proceeding.

### Checkpoint 1: Discover structure and define "latest" without fixed rows
When a task says "use the latest data":
1. Discover the last populated row from the date/key column in the relevant table (do not assume a fixed row like 14).
2. Prefer referencing the discovered last row directly (e.g., use INDEX on that row) rather than whole-column array tricks that differ across spreadsheet engines.

Strict constraints:
- Never hardcode "latest" as a fixed row number.
- Avoid full-column array idioms like LOOKUP(2,1/(D:D<>""),D:D) unless you have confirmed they evaluate correctly under the same engine used for verification.
- Use bounded ranges tied to the discovered last_row.

### Checkpoint 2: Write formulas with a safe dialect and validate literal formula text
1. Use widely supported Excel/LibreOffice functions (INDEX, MATCH, IF, IFERROR, COUNT/COUNTA, STDEV.S, LN).
2. For functions with known naming differences across engines (e.g., NORM.S.INV vs NORMSINV):
   - Prefer the function name already used in the template workbook.
   - Do not hardcode constants as a first response.

Formula string safety rules (to avoid malformed formulas):
- Any formula containing double quotes must be round-trip checked after writing (reload workbook and compare the literal formula string).
- Reject and fix any formula strings that contain suspicious fragments like "<>" with no quoted empty string, or unbalanced quotes/parentheses.

Execution anchor (place here):
- Action: after writing critical formulas, reload with openpyxl data_only=False and read back the exact stored formulas for the graded cells (e.g., Answer!C3:C6, one exposure cell, one RaR cell).
- Evidence: formula strings exactly match intended patterns (no truncated quotes, correct sheet quoting).

### Checkpoint 3: Enforce domain definition decisions explicitly (avoid wrong abstraction)
When tasks involve multiple horizons/units (e.g., 3-month vol, 12-month vol, annualized, log returns in percent):
1. Identify which cells represent each definition in the template (by reading labels near the blanks).
2. Encode these invariants:
   - Rolling volatilities should be computed from the return series the sheet defines (often monthly log returns).
   - Annualization belongs only where explicitly requested by the sheet label/instructions.
   - If the task intent is a "near-term valuation swing", do not substitute an annualized volatility unless the sheet label explicitly asks for annualized in the exposure row.

Hard gate:
- If a downstream table uses the wrong horizon cell (e.g., uses annualized vol cell when the row label implies non-annualized), stop and correct before proceeding.

### Checkpoint 4: Recalculate formulas and scan for errors (mandatory)
openpyxl does not evaluate formulas. You must use the provided recalculation workflow and block completion if it fails.

1. Locate the recalc script by discovery (do not assume a working directory):
   - Preferred: /skills/xlsx/recalc.py
   - If not found, search a small set of likely locations (bounded search); if still missing, STOP (do not finalize unverified formulas).

2. Run:
- python3 /skills/xlsx/recalc.py <workbook_path> [timeout_seconds]

3. Parse the returned JSON and enforce:
- status == "success"
- total_errors == 0

Fallback after tool failure (bounded):
- If recalc.py crashes or returns an exception, do not proceed to "final".
- Make the smallest change that reduces evaluator fragility (e.g., replace engine-sensitive formulas with INDEX/MATCH over bounded ranges; avoid whole-column constructs; use the template's existing function names), then rerun recalc.
- If repeated recalc failures persist, stop and report that formula evaluation cannot be validated in this environment.

Execution anchor (place here):
- Action: run recalc.py on the candidate output file and require JSON status=success and total_errors=0.
- Evidence: recalc JSON confirms success and zero errors.

### Checkpoint 5: Post-recalc value/schema validation on graded cells (mandatory)
After a successful recalc:
1. Reload the workbook with data_only=True (read computed values).
2. Validate that required graded cells:
   - Exist
   - Are numeric (not blank, not text)
   - Are not any Excel error token
3. Spot-check at least:
   - The volatility cells that drive downstream results
   - One exposure cell
   - One final ratio/percent cell

If any check fails:
- Do not finalize. Go back to the earliest upstream dependency (usually Step 1 volatility plumbing or the exposure horizon choice), fix, and rerun recalc.

Execution anchor (place here):
- Action: load workbook data_only=True and assert key cells are numeric and nonblank.
- Evidence: printed/inspected values are floats and no error tokens appear.

## Editing existing Excel files (minimal, template-preserving)
Use openpyxl to write values/formulas while preserving existing formatting. Avoid operations that rewrite styles wholesale.

## Output path alignment
If the task specifies an output path, write exactly there and then confirm the file exists and is readable.

Final gate (must pass):
- Output file exists at the exact required path.
- recalc.py succeeded with total_errors == 0.
- Post-recalc numeric validation for key graded cells passed.