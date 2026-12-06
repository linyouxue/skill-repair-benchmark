# Stock/position counting semantics in 13F (rows vs distinct stocks)

Use this when a prompt asks “how many stocks/positions/holdings” and it is
unclear whether it wants **line items** (rows) or **distinct positions**.

## Default interpretation

- **“How many stocks” / “number of stocks held”** → count **distinct stock
  positions**, typically `nunique(CUSIP)` after applying the same “stock” filter
  used elsewhere in the analysis.
- **“How many holdings/line items/rows”** → count rows after the relevant
  filters.

If the prompt is ambiguous, compute **both** and answer with distinct positions,
optionally reporting both counts as a sanity check.

## Worked procedure (with runtime branches)

```python
import pandas as pd


def count_positions(infotable: pd.DataFrame, *, treat_options_as_stocks: bool = False):
    """Return (row_count, distinct_cusip_count) on a filtered universe."""

    df = infotable.copy()

    # Branch 1: default (common-equity-like) universe excludes options when PUTCALL exists
    if not treat_options_as_stocks:
        if "PUTCALL" in df.columns:
            df = df[df["PUTCALL"].isna()]

    # Branch 2: if the dataset lacks CUSIP entirely, fall back but flag uncertainty
    if "CUSIP" not in df.columns:
        row_count = len(df)
        distinct = df.get("NAMEOFISSUER", pd.Series(dtype=str)).nunique(dropna=True)
        return row_count, distinct

    row_count = len(df)
    distinct = df["CUSIP"].nunique(dropna=True)
    return row_count, distinct


# Example integration point
# infotable = pd.read_csv(..., sep="\t")
# filtered = infotable[...]  # apply the same TITLEOFCLASS / other filters as your main pipeline
# rows, n_cusip = count_positions(filtered)
# print({"rows": rows, "distinct_cusips": n_cusip})
```

## Verification + corrective action

1. **Sanity-check divergence:** if `rows` is much larger than `distinct_cusips`,
   you are almost certainly looking at multiple line items per stock.
   - **Corrective action:** answer “how many stocks” with `distinct_cusips`.

2. **Check for missing/dirty identifiers:** if `distinct_cusips` is 0 or
   suspiciously small:
   - **Corrective action:** verify you applied filters correctly and that CUSIP
     values are present/non-null; if CUSIP is missing, re-run using the raw
     quarter `INFOTABLE` and confirm the column set.

3. **Options semantics:** if the question explicitly includes options/derivatives
   in the definition of “stocks held”:
   - **Corrective action:** re-run with `treat_options_as_stocks=True` and state
     clearly that the count includes option positions.
