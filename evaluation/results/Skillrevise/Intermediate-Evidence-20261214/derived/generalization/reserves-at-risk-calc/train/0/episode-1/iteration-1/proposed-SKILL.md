---
name: xlsx
description: "Comprehensive spreadsheet creation, editing, and analysis with support for formulas, formatting, data analysis, and visualization. When Claude needs to work with spreadsheets (.xlsx, .xlsm, .csv, .tsv, etc) for: (1) Creating new spreadsheets with formulas and formatting, (2) Reading or analyzing data, (3) Modify existing spreadsheets while preserving formulas, (4) Data analysis and visualization in spreadsheets, or (5) Recalculating formulas"
license: Proprietary. LICENSE.txt has complete terms
---

# Requirements for Outputs

## All Excel files

### Zero Formula Errors
- Every Excel model MUST be delivered with ZERO formula errors (#REF!, #DIV/0!, #VALUE!, #N/A, #NAME?) in all graded/output cells.

### Preserve Existing Templates (when updating templates)
- Study and EXACTLY match existing format, style, and conventions when modifying files.
- Never impose standardized formatting on files with established patterns.
- Existing template conventions ALWAYS override these guidelines.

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
pandas is optional. Only use it after confirming it is available (import succeeds). Default to openpyxl-only inspection.

## CRITICAL: Use Formulas, Not Hardcoded Values
Always prefer Excel formulas and cell references. Do not replace formulas with constants unless the task explicitly allows constants or you have verified the target calculation engine cannot evaluate the required function.

## Common Workflow (checkpointed)

### Checkpoint 0: Preflight inputs and environment (no edits yet)
1. Confirm the instructed input workbook path(s) exist and are readable.
2. Open the workbook you intend to edit and list sheet names.
3. Hard precondition: if the task references specific sheets (e.g., "Gold price", "Answer", "Value", "Volume", "Total Reserves"), the workbook you edit MUST contain them.
   - If required sheets are missing: STOP and resolve the mismatch (search within the provided data directory for the correct template workbook; do not silently switch to a different file without confirming it contains the required sheets and matches the task's intent).

Execution anchor (place here):
- Action: inspect wb.sheetnames for the target workbook.
- Evidence: required sheet names are present before proceeding.

Strict constraints:
- Do not proceed with edits on a workbook that does not contain the required sheets.
- Do not validate a temporary copy and then submit a different file.

### Checkpoint 1: Discover structure (tables, last row, and date keys) before formulas
When a task says "use the latest data" or "Jan-Sep average":
1. Identify the date/key column used by the table (often column A with labels like YYYYMn).
2. Find the last populated row by scanning that date/key column for the last nonblank cell (do not assume a fixed row).
3. Record:
   - last_row index
   - last_date_label (text)
4. For a specific period (e.g., Jan-Sep of a year), locate the rows by matching the date labels (e.g., 2023M1 and 2023M9) rather than using fixed row slices.

Strict constraints:
- Never hardcode "latest" as a fixed row number (e.g., do not write formulas that reference D14/E14).
- Avoid "MATCH(\"zzz\", ...)" and other engine-sensitive sentinel hacks for dates unless you have confirmed it behaves correctly on the date-label format in this workbook.
- Avoid fixed row windows like B6:B14 for Jan-Sep. Match on date labels.

Execution anchor (place here):
- Action: scan the date/key column and print/record (last_date_label, last_row).
- Evidence: last_row is derived from actual nonblank cells and reused consistently.

### Checkpoint 2: Bind definitions to sheet labels (prevent wrong horizon/units)
Before writing any downstream formulas, map each required Answer output to its labeled definition by reading the labels adjacent to the blanks:
1. Identify which Answer cells correspond to:
   - z-score
   - 3-month volatility (non-annualized)
   - 3-month volatility annualized
   - 12-month volatility
2. Identify which volatility the "exposure" row intends to use:
   - If the row label indicates a near-term swing, prefer the non-annualized short-horizon volatility cell.
   - If the row label explicitly says annualized, use the annualized volatility cell.
   - Do not guess: if ambiguous, inspect the template's existing formulas or neighboring notes to see which cell it expects (e.g., whether it references the 3m vol cell or the annualized cell).
3. Percent conventions:
   - If the cell is formatted as a percent (number_format contains "%"), write formulas as fractions (0 to 1) and do NOT multiply by 100.
   - If the cell is not percent-formatted but the label says "in percent", you may multiply by 100, but only if the template uses numeric percent-points elsewhere.
   - Never both: do not multiply by 100 and also format as percent without verifying that is the template convention.

Hard gates (must hold before proceeding):
- Exposure formulas must reference the intended volatility cell (as determined from labels/template), not a convenient one.
- RaR formulas must match the percent convention inferred from the cell formatting/template.

### Checkpoint 3: Write formulas using a stable, template-aligned dialect
1. Prefer the function names already used in the template workbook.
   - If the workbook uses NORMSINV, use NORMSINV (do not switch to NORM.S.INV).
   - If the workbook uses STDEV.S, use STDEV.S; if it uses STDEV, use STDEV.
2. If you must support mixed engines (Excel vs LibreOffice), use a bounded IFERROR fallback only when necessary, for example:
   - z-score: =IFERROR(NORM.S.INV(0.95),NORMSINV(0.95))
   - volatility: prefer the template's function; do not introduce a new variant across the sheet unless required for evaluation.

Formula string safety rules:
- Never embed a formula fragment that includes a leading "=" inside another formula.
- After writing formulas, reload the workbook (data_only=False) and read back the literal formula strings for critical cells to ensure they are not truncated and contain no nested "=".

Execution anchor (place here):
- Action: read back stored formulas for key graded cells (Step1 cells, one exposure cell, one RaR cell).
- Evidence: formulas (a) contain no fixed-row literals for latest, (b) reference the intended volatility cell for exposure, (c) match percent convention for RaR (no accidental *100).

### Checkpoint 4: Recalculate formulas and scan for errors (mandatory)
openpyxl does not evaluate formulas. You must use the provided recalculation workflow and block completion if it fails.

1. Locate the recalc script by discovery:
   - Preferred: /skills/xlsx/recalc.py
   - If not found: STOP (do not finalize unverified formulas).
2. Run recalc on the exact file you will submit:
   - python3 /skills/xlsx/recalc.py <workbook_path> [timeout_seconds]
3. Enforce:
   - status == "success"
   - total_errors == 0

Bounded fallback after tool failure (one retry max):
- If recalc fails due to function-name errors (#NAME?) or obvious engine incompatibility:
  1. Inspect which function names are already used in the template workbook and align to them (do not invent a third dialect).
  2. Replace only the minimal set of incompatible functions in the cells you changed.
  3. Rerun recalc once.
- If recalc still fails (exception, cannot parse workbook, or repeated failures): STOP and report that formula evaluation cannot be validated in this environment. Do not claim completion and do not patch system tooling.

Execution anchor (place here):
- Action: run recalc.py on /root/output/rar_result.xlsx and require JSON status=success and total_errors=0.
- Evidence: recalc JSON confirms success and zero errors.

### Checkpoint 5: Post-recalc value/schema validation on graded cells (mandatory)
After a successful recalc:
1. Reload the workbook with data_only=True (read computed values).
2. Validate that required graded cells:
   - Exist
   - Are numeric (not blank, not text)
   - Are not any Excel error token
3. Validate internal consistency checks that do not require hard-coded expected values:
   - Annualization relation: the annualized 3-month volatility cell equals the non-annualized 3-month volatility cell times SQRT(12) (within normal spreadsheet precision) IF the labels indicate that is the intended annualization.
   - Exposure dependency: each exposure cell must be proportional to its gold value cell and the single z-score cell and the chosen volatility cell (check by comparing formula references and by confirming nonzero values change when inputs change).
   - RaR scaling: if RaR cells are percent-formatted, confirm formulas do not multiply by 100; if not percent-formatted and label says percent, confirm the template uses numeric percent-points consistently.

If any check fails:
- Do not finalize. Go back to the earliest upstream dependency (usually latest-row selection, horizon selection for exposure, or percent convention), fix, and rerun recalc.

Execution anchor (place here):
- Action: load workbook data_only=True and assert key graded cells are numeric and nonblank; then confirm annualization and percent-convention consistency.
- Evidence: observed numeric values and consistency checks pass.

## Editing existing Excel files (minimal, template-preserving)
Use openpyxl to write values/formulas while preserving existing formatting. Avoid operations that rewrite styles wholesale.

## Output path alignment
If the task specifies an output path, write exactly there and then confirm the file exists and is readable.

Final gate (must pass):
- Output file exists at the exact required path.
- The exact output file was recalculated with recalc.py and returned status=success and total_errors == 0.
- Post-recalc numeric validation for key graded cells passed (including horizon/unit consistency checks).