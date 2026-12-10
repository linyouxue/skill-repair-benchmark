---
name: skilltta-task-guidance
---

## Reusable spreadsheet task-guidance (multi-sheet finance + volatility + lookups)

### 0) Setup & robustness checks (prevents most verifier failures)
- **Confirm file path and open workbook** from the given location.
- **Verify required sheet names exist** (e.g., `Gold price`, `Answer`, `Value`, `Volume`, `Total Reserves`). If a sheet is missing/renamed, search tabs for near-matches and adapt formulas accordingly.
- **Do not hard-code final numbers** in `Answer`; reference computed cells so changes propagate.

### 1) Time-series extraction + log returns + rolling volatility
**Goal:** copy the correct price series into the target sheet, then compute log returns and vol.

1) **Populate price series**
- Identify the gold price column (US$ per troy ounce) in the source sheet.
- Copy **dates + prices** into the `Gold price` sheet in the designated columns.
- Ensure dates are real Excel dates (not text). If needed: `=DATEVALUE(text_cell)`.

2) **Monthly log return (percentage)**
- If price is in `B` and log return goes in `C`, starting on the second observation row:
  - `C3 = LN(B3/B2)*100`
- Fill down.
- Quick check: if prices rise, returns should be mostly positive; extreme spikes suggest misaligned rows.

3) **Rolling volatility (standard deviation of returns)**
- For an *n*-month rolling vol on monthly log returns:
  - Using a fixed window ending at the current row (return in column `C`):
    - `=STDEV.S(OFFSET(C_current, -(n-1), 0, n, 1))`
- Examples (adjust row numbers to your layout):
  - **3‑month vol** (non-annualized): `=STDEV.S(OFFSET(C6,-2,0,3,1))`
  - **12‑month vol** (non-annualized): `=STDEV.S(OFFSET(C14,-11,0,12,1))`

4) **Annualization (if required in the Answer section)**
- If volatility is computed from **monthly** returns, annualize via:
  - `annualized_vol = monthly_vol * SQRT(12)`
- If the sheet asks for “3‑months annualized based on 3‑month volatility”, that usually means:
  - compute 3‑month rolling vol from monthly returns, then apply `*SQRT(12)` (unless the workbook explicitly specifies another convention).

5) **Use the latest available data point**
- When the instructions say “use the latest data”, reference the **last filled** volatility cell (or use a dynamic reference).
  - Common dynamic pattern: locate last numeric row with `MATCH(9.99E+307, range)` then `INDEX(...)`.

### 2) Country list assembly + adding missing countries + converting Volume→Value
**Goal:** build a country list for 2023 gold reserves value; if a country is only in Volume, convert using a proxy gold price.

1) **Extract countries with 2023 data in `Value`**
- Filter rows where the 2023 column is not blank/NA.
- Copy **Country** and **2023 gold reserves value** into the `Answer` STEP 2 area.
- Keep units consistent (e.g., USD bn vs USD mn). Don’t mix without converting.

2) **Find additional countries in `Volume` not present in `Value`**
- Identify countries with **2023 volume** present.
- Compare to your STEP 2 country list; add those missing.

3) **Compute proxy 2023 gold price using Jan–Sep average**
- Use the gold price series already created in `Gold price`.
- If you have modern Excel functions:
  - `=AVERAGE(FILTER(price_range,(YEAR(date_range)=2023)*(MONTH(date_range)>=1)*(MONTH(date_range)<=9)))`
- If not, manually average the Jan–Sep rows for 2023 using `AVERAGE(cell1:cell9)`.

4) **Convert Volume to Value**
- Value ≈ Volume * Price (plus any unit conversions).
- Ensure correct unit scaling:
  - If volume is in tonnes, convert to troy ounces if needed (don’t assume; check sheet labels).
  - If workbook expects a particular unit, follow that convention.

5) **Gold price exposure (near-term valuation swing)**
- Typical pattern for “exposure” in valuation-risk tables:
  - `Exposure = Gold_Reserves_Value * (relevant_volatility)`
- Use the volatility specified by the instructions (commonly the **latest 3‑month annualized** for near-term swings, unless the workbook states otherwise).
- Keep consistent percent/decimal form:
  - If vol is stored as “5” for 5%, convert to decimal with `/100` when multiplying, or store vol as decimal from the start.

### 3) Replicate into STEP 3 + fetch Total Reserves + compute RaR
**Goal:** join STEP 2 outputs with total reserves and compute RaR; drop countries without 2023 total reserves.

1) **Replicate STEP 2 results into STEP 3 table**
- Link cells (don’t retype): country, gold reserves value, and the chosen gold price volatility.

2) **Lookup 2023 Total Reserves**
- Preferred (robust) with `XLOOKUP`:
  - `=XLOOKUP(country_cell, 'Total Reserves'!country_col, 'Total Reserves'!2023_col, "")`
- Or `INDEX+MATCH`:
  - `=INDEX('Total Reserves'!2023_col, MATCH(country_cell, 'Total Reserves'!country_col, 0))`
- Wrap with `IFERROR(...,"")` if needed.

3) **Remove countries without 2023 total reserves**
- If instructed to delete rows, do so; alternatively, use a filter to keep only non-blank total reserves.

4) **Compute RaR (Risk-at-Risk) using the table inputs**
- Common construction:
  - `Gold_RaR_amount = Gold_Value * Volatility`
  - `RaR_ratio = Gold_RaR_amount / Total_Reserves`
- Use whatever exact RaR definition the workbook implies; ensure consistent units and percent vs decimal handling.

### 4) Final QA + save
- Cross-check:
  - log returns are in % (per hint: multiply by 100)
  - annualization applied only where asked
  - all lookups point to the correct 2023 column
  - no stray text values in numeric cells
- Save to the required output path: `/root/output/rar_result.xlsx`.
