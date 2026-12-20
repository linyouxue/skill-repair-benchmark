# Unique CUSIP counts ("number of stocks/securities held")

Use this procedure when the question asks for a **unique-security** count (e.g., "How many stocks are held?") and the available helper output only reports **row/position** counts.

## Procedure

1. Start from the same holdings table the helper uses for the quarter/accession.
2. Apply the same stock-selection filter as the helper (often `TITLEOFCLASS`).
3. Count distinct `CUSIP` values (optionally after normalizing whitespace/case).

### Runnable Python example

```python
import pandas as pd

def stock_filter(df: pd.DataFrame) -> pd.Series:
    # Placeholder: match the helper's stock-selection rule.
    return df["TITLEOFCLASS"].astype(str).str.contains("COMMON", case=False, na=False)

def unique_cusip_count(infotable: pd.DataFrame) -> int:
    stock = infotable.loc[stock_filter(infotable)].copy()
    stock["CUSIP"] = stock["CUSIP"].astype(str).str.strip().str.upper()
    return stock["CUSIP"].nunique(dropna=True)

# Example input shape
infotable = pd.DataFrame({
    "CUSIP": ["123", "123", "456"],
    "TITLEOFCLASS": ["COMMON", "COMMON", "COMMON"],
})
print(unique_cusip_count(infotable))
```

## Runtime branches

- **Branch A (duplicate CUSIPs exist):** row count > unique CUSIP count.
  - Interpretation: multiple line items for the same security; report the unique count for "stocks/securities".
- **Branch B (no duplicates):** row count == unique CUSIP count.
  - Interpretation: either metric yields the same number; still state the convention in the answer.

## Verification (with corrective action)

After computing the count:

1. Verify you applied the helper's stock filter:
   - Check that the filtered rows' `TITLEOFCLASS` values match the helper's intended stock universe.
   - **If mismatch:** inspect the helper script to copy its predicate exactly, then recompute.

2. Verify uniqueness is measured on normalized CUSIPs:
   - Ensure `CUSIP` was stripped and uppercased before `nunique()`.
   - **If mismatch:** normalize and recompute; then compare to the unnormalized result to see whether formatting differences were inflating/deflating counts.

3. Sanity-check against row count:
   - Compute `row_count = len(filtered_rows)` and confirm `unique_cusips <= row_count`.
   - **If violated:** there is a data-type/parsing error (e.g., exploded lists, wrong column); re-load the table and re-check column names before proceeding.
