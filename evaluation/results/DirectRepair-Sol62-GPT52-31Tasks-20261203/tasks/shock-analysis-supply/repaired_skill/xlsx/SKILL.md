---
name: xlsx
description: "Comprehensive spreadsheet creation, editing, and analysis with support for formulas, formatting, data analysis, and visualization. When Claude needs to work with spreadsheets (.xlsx, .xlsm, .csv, .tsv, etc) for: (1) Creating new spreadsheets with formulas and formatting, (2) Reading or analyzing data, (3) Modify existing spreadsheets while preserving formulas, (4) Data analysis and visualization in spreadsheets, or (5) Recalculating formulas"
license: Proprietary. LICENSE.txt has complete terms
---

# Choose the workflow before touching the workbook

- **Honor the user's tool constraints first.** For “Excel only / no Python,” use Excel for import, edits, calculation, Solver, and checks. Do not run pandas, openpyxl, or `recalc.py` for that task. If you have Excel but not the requested browser MCP, use the official Excel/CSV download or Excel Data → Get Data where permitted; disclose the substitution. If desktop Excel is unavailable, see the no-Python Calc fallback below; it is not Microsoft Excel or Excel Solver. Use it if a compatible spreadsheet tool is acceptable, and say which tool was used. Do not claim execution in an unavailable tool.
- **External sources + projection template:** locate the input, inspect the bounded task ranges (headers, units, years, sample populated cells), and map the output formulas and dependencies in one pass. Check source releases/keys against existing metadata before fetching. Try the requested interface, then a targeted official download, then an exact-vintage public mirror if needed. Avoid repeated full-workbook scans and unbounded endpoint guessing. Checkpoint source blocks and formula blocks as they become ready; reserve time to recalculate and reopen the output. If a necessary input is missing, deliver the verified parts and formula structure with affected outputs blank and a visible status identifying the missing input. Never substitute made-up inputs for a source.
- **Georgia / PWT / IMF WEO / ECB / Cobb–Douglas investment shocks:** use [GEORGIA_SUPPLY.md](GEORGIA_SUPPLY.md) immediately. It has the template map, relevant official downloads and alternate paths, unit reconciliation, HP Solver and exact worksheet minimizer, projection formulas, and handoff checks.
- For other tasks, Python examples below are **optional** when permitted. Always calculate model results with formulas in the workbook, not in external code. Prefer the actual spreadsheet application for templates with features a round-trip may strip (macros, pivot tables, slicers, external connections, etc.).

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
- **Blue text (RGB: 0,0,255)**: Hardcoded inputs, and numbers users will change for scenarios
- **Black text (RGB: 0,0,0)**: ALL formulas and calculations
- **Green text (RGB: 0,128,0)**: Links pulling from other worksheets within same workbook
- **Red text (RGB: 255,0,0)**: External links to other files
- **Yellow background (RGB: 255,255,0)**: Key assumptions needing attention or cells that need to be updated

### Number Formatting Standards

#### Required Format Rules
- **Years**: Display without thousands separators (e.g., "2024" not "2,024"); keep numeric years when needed by formulas, joins, or charts
- **Currency**: Use $#,##0 format; ALWAYS specify units in headers ("Revenue ($mm)")
- **Zeros**: Use number formatting to make all zeros "-", including percentages (e.g., "$#,##0;($#,##0);-")
- **Percentages**: Default to 0.0% format (one decimal)
- **Multiples**: Format as 0.0x for valuation multiples (EV/EBITDA, P/E)
- **Negative numbers**: Use parentheses (123) not minus -123

### Formula Construction Rules

#### Assumptions Placement
- Place ALL assumptions (growth rates, margins, multiples, etc.) in separate assumption cells
- Use cell references instead of hardcoded values in formulas
- Example: Use =B5*(1+$B$6) instead of =B5*1.05

#### Formula Error Prevention
- Verify all cell references are correct
- Check for off-by-one errors in ranges
- Ensure consistent formulas across all projection periods
- Test with edge cases (zero values, negative numbers)
- Verify no unintended circular references

#### Documentation Requirements for Hardcodes
- Comment or in cells beside (if end of table). Format: "Source: [System/Document], [Date], [Specific Reference], [URL if applicable]"
- Examples:
  - "Source: Company 10-K, FY2024, Page 45, Revenue Note, [SEC EDGAR URL]"
  - "Source: Company 10-Q, Q2 2025, Exhibit 99.1, [SEC EDGAR URL]"
  - "Source: Bloomberg Terminal, 8/15/2025, AAPL US Equity"
  - "Source: FactSet, 8/20/2025, Consensus Estimates Screen"

# XLSX creation, editing, and analysis

## Overview

A user may ask you to create, edit, or analyze the contents of an .xlsx file. You have different tools and workflows available for different tasks.

## Important Requirements

**Use an installed spreadsheet engine.** Prefer native Excel and its recalc/save for Excel-only work. When an Excel-compatible workflow is permitted, `sheetctl.sh` uses LibreOffice Calc's own XLSX importer, formula engine and exporter (no Python). If Python is allowed, `recalc.py` is an optional wrapper for XLSX recalc and cache verification. Detect availability before relying on any of these tools.

## No-Python compatible fallback: edit and validate with Calc

Use this only if Calc is an acceptable substitute. `[skill-dir]/sheetctl.sh` (POSIX shell on Linux with `soffice`, `timeout`, `realpath` and standard utilities) runs a trusted application Basic macro in an isolated temporary profile. It loads the input with workbook macro execution and automatic document updates disabled; model values are calculated by Calc, not the shell. It preserves sheet names and edits the specified cells in place in the copy; as with any XLSX round-trip, confirm preservation of workbook features and formatting.

```bash
# Bounded reads of the existing workbook or a public source downloaded locally
./sheetctl.sh sheets template.xlsx
./sheetctl.sh dump template.xlsx Production A1:P75
./sheetctl.sh dump ecb.csv - A1:AZ29    # '-' selects the first sheet

# Supply UTF-8 TSV: sheet, A1 address/range, kind, payload. No header.
# “N” = numeric input; “S” = literal text; “F” = formula; “P” = format; “X” = clear.
printf 'Production\tB3\tF\t=AVERAGE(\x27CFC data\x27.E22:E29)\n' > edits.tsv
./sheetctl.sh apply template.xlsx output.xlsx edits.tsv
./sheetctl.sh dump output.xlsx Production A1:P75
./sheetctl.sh check output.xlsx
```

The `printf` example uses Bash; the helper itself uses `/bin/sh`. Formulas in the manifest use Calc separators (`;`) and cross-sheet notation (`=PWT.B14`); on save Calc translates them to Excel formula syntax. Use an absolute reference for constants. One manifest per workbook phase lets you batch source data and entire formula ranges (expand the reference pattern by row with shell text generation if necessary; no outside calculation). In desktop Excel, fill formulas across/down instead. Import arbitrary `.csv` or `.tsv` into a separate source workbook; the helper assumes UTF-8 and standard quoting, so choose the correct import encoding first for other inputs. For large inputs, extract a bounded range in a single pass or use Excel's filter. `apply` stages and replaces the output only on successful save and no formula errors. Zero errors is not proof of completion: check positive inputs, formula counts and coverage. `check` recomputes while `dump` reads evaluated values. An XLSX-only cache audit is available via `recalc.py` if Python is permitted. Use Excel for macros, add-ins, native Solver models, or fidelity-sensitive work. Soffice startup/import can take time; batch edits and adjust `SHEETCTL_TIMEOUT` if needed.

## Reading and analyzing data

### Data analysis with pandas
For data analysis, visualization, and basic operations, use **pandas** which provides powerful data manipulation capabilities:

```python
import pandas as pd

# Read Excel
df = pd.read_excel('file.xlsx')  # Default: first sheet
all_sheets = pd.read_excel('file.xlsx', sheet_name=None)  # All sheets as dict

# Analyze
df.head()      # Preview data
df.info()      # Column info
df.describe()  # Statistics

# Write Excel
df.to_excel('output.xlsx', index=False)
```

## Excel File Workflows

## CRITICAL: Use Formulas, Not Hardcoded Values

**Always use Excel formulas instead of calculating values in Python and hardcoding them.** This ensures the spreadsheet remains dynamic and updateable.

### ❌ WRONG - Hardcoding Calculated Values
```python
# Bad: Calculating in Python and hardcoding result
total = df['Sales'].sum()
sheet['B10'] = total  # Hardcodes 5000

# Bad: Computing growth rate in Python
growth = (df.iloc[-1]['Revenue'] - df.iloc[0]['Revenue']) / df.iloc[0]['Revenue']
sheet['C5'] = growth  # Hardcodes 0.15

# Bad: Python calculation for average
avg = sum(values) / len(values)
sheet['D20'] = avg  # Hardcodes 42.5
```

### ✅ CORRECT - Using Excel Formulas
```python
# Good: Let Excel calculate the sum
sheet['B10'] = '=SUM(B2:B9)'

# Good: Growth rate as Excel formula
sheet['C5'] = '=(C4-C2)/C2'

# Good: Average using Excel function
sheet['D20'] = '=AVERAGE(D2:D19)'
```

This applies to ALL calculations - totals, percentages, ratios, differences, etc. The spreadsheet should be able to recalculate when source data changes.

## Common Workflow
1. **Choose tool**: Excel when required; otherwise pandas for data and openpyxl for formulas/formatting only if code is allowed
2. **Create/Load**: Create new workbook or load existing file
3. **Modify**: Add/edit data, formulas, and formatting
4. **Save**: Write to file
5. **Recalculate formulas (required)**: Open, recalculate and save in Excel, use the Calc fallback, or (if Python is allowed) run `python3 recalc.py output.xlsx`.
6. **Verify and fix any errors**:
   - The script returns JSON with error details
   - If `status` is `errors_found`, check `error_summary` for specific error types and locations
   - Fix the identified errors and recalculate again
   - Common errors to fix:
     - `#REF!`: Invalid cell references
     - `#DIV/0!`: Division by zero
     - `#VALUE!`: Wrong data type in formula
     - `#NAME?`: Unrecognized formula name

### Creating new Excel files

```python
# Using openpyxl for formulas and formatting
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

wb = Workbook()
sheet = wb.active

# Add data
sheet['A1'] = 'Hello'
sheet['B1'] = 'World'
sheet.append(['Row', 'of', 'data'])

# Add formula
sheet['B2'] = '=SUM(A1:A10)'

# Formatting
sheet['A1'].font = Font(bold=True, color='FF0000')
sheet['A1'].fill = PatternFill('solid', start_color='FFFF00')
sheet['A1'].alignment = Alignment(horizontal='center')

# Column width
sheet.column_dimensions['A'].width = 20

wb.save('output.xlsx')
```

### Editing existing Excel files

```python
# Using openpyxl to preserve formulas and formatting
from openpyxl import load_workbook

# Load existing file
wb = load_workbook('existing.xlsx')
sheet = wb.active  # or wb['SheetName'] for specific sheet

# Working with multiple sheets
for sheet_name in wb.sheetnames:
    sheet = wb[sheet_name]
    print(f"Sheet: {sheet_name}")

# Modify cells
sheet['A1'] = 'New Value'
sheet.insert_rows(2)  # Insert row at position 2
sheet.delete_cols(3)  # Delete column 3

# Add new sheet
new_sheet = wb.create_sheet('NewSheet')
new_sheet['A1'] = 'Data'

wb.save('modified.xlsx')
```

## Recalculating formulas

Excel files created or modified by openpyxl contain formulas but usually lack evaluated caches. If Python and Calc are permitted, use `python3 recalc.py <excel_file> [timeout_seconds]`. It recalculates into a temporary XLSX with the bundled Calc helper, validates persisted formula caches and fails on formula errors. On success it replaces the specified file. Verify the number of formulas, fill coverage and model-specific sanity checks; an unchanged workbook with zero formulas cannot pass a formula-based task. Do not use this script for Excel-only / no-Python work.

## Formula Verification Checklist

Quick checks to ensure formulas work correctly:

### Essential Verification
- [ ] **Test 2-3 sample references**: Verify they pull correct values before building full model
- [ ] **Column mapping**: Confirm Excel columns match (e.g., column 64 = BL, not BK)
- [ ] **Row offset**: Remember Excel rows are 1-indexed (DataFrame row 5 = Excel row 6)

### Common Pitfalls
- [ ] **NaN handling**: Check for null values with `pd.notna()`
- [ ] **Far-right columns**: FY data often in columns 50+
- [ ] **Multiple matches**: Search all occurrences, not just first
- [ ] **Division by zero**: Check denominators before using `/` in formulas (#DIV/0!)
- [ ] **Wrong references**: Verify all cell references point to intended cells (#REF!)
- [ ] **Cross-sheet references**: Use correct format (Sheet1!A1) for linking sheets

### Formula Testing Strategy
- [ ] **Start small**: Test formulas on 2-3 cells before applying broadly
- [ ] **Verify dependencies**: Check all cells referenced in formulas exist
- [ ] **Test edge cases**: Include zero, negative, and very large values

### Interpreting recalc.py Output
The script returns JSON with error details:
```json
{
  "status": "success",           // or "errors_found"
  "total_errors": 0,              // Total error count
  "total_formulas": 42,           // Number of formulas in file
  "error_summary": {              // Only present if errors found
    "#REF!": {
      "count": 2,
      "locations": ["Sheet1!B5", "Sheet1!C10"]
    }
  }
}
```

## Best Practices

### Library Selection
- **pandas**: Best for data analysis, bulk operations, and simple data export
- **openpyxl**: Best for complex formatting, formulas, and Excel-specific features

### Working with openpyxl
- Cell indices are 1-based (row=1, column=1 refers to cell A1)
- Use `data_only=True` to read calculated values: `load_workbook('file.xlsx', data_only=True)`
- **Warning**: If opened with `data_only=True` and saved, formulas are replaced with values and permanently lost
- For large files: Use `read_only=True` for reading or `write_only=True` for writing
- Formulas are preserved but not evaluated - use recalc.py to update values

### Working with pandas
- Specify data types to avoid inference issues: `pd.read_excel('file.xlsx', dtype={'id': str})`
- For large files, read specific columns: `pd.read_excel('file.xlsx', usecols=['A', 'C', 'E'])`
- Handle dates properly: `pd.read_excel('file.xlsx', parse_dates=['date_column'])`

## Code Style Guidelines
**IMPORTANT**: When generating Python code for Excel operations:
- Write minimal, concise Python code without unnecessary comments
- Avoid verbose variable names and redundant operations
- Avoid unnecessary print statements

**For Excel files themselves**:
- Add comments to cells with complex formulas or important assumptions
- Document data sources for hardcoded values
- Include notes for key calculations and model sections
