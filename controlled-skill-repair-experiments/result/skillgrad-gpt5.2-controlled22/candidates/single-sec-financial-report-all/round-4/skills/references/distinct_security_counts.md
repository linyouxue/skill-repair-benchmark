# Distinct security counts vs line items (13F INFOTABLE)

Use this chapter when a script reports "number of holdings" or "number of stocks" from 13F infotables.

## Why this matters

13F INFOTABLEs can contain multiple rows per security (CUSIP). Counting rows overstates "how many securities" are held.

## Procedure (with runtime branches)

```python
import pandas as pd


def summarize_holdings(df: pd.DataFrame, *, allowed_title_classes: list[str]):
    df = df.copy()
    df["VALUE"] = df["VALUE"].astype(float)

    # Normalize
    putcall = df.get("PUTCALL", "").fillna("").astype(str).str.strip()
    toc = df["TITLEOFCLASS"].fillna("").astype(str).str.lower().str.strip()

    # Branch A: common equity (exclude options)
    is_equity = (putcall == "") & toc.isin([t.lower() for t in allowed_title_classes])
    equity = df[is_equity]

    # Branch B: if caller wants "all positions" regardless of options
    # (e.g., tasks explicitly about options), switch to:
    # equity = df

    line_items = len(equity)
    distinct_cusips = equity["CUSIP"].nunique(dropna=True)
    aum = equity["VALUE"].sum()

    return {
        "line_items": line_items,
        "distinct_cusips": distinct_cusips,
        "aum": aum,
    }


# Example usage:
# stats = summarize_holdings(infotable, allowed_title_classes=[...])
# print(stats)
```

## Verification

- If a report prints both numbers, ensure they are labeled differently ("line items" vs "distinct securities").
- If `distinct_cusips > line_items`, your filters are wrong (CUSIP normalization/NA handling).

If verification fails:
- Re-check that you filtered options correctly (`PUTCALL` empty for equities).
- Normalize CUSIP strings (strip, upper) before counting.
