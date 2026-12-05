# Equity universe + sanity checks for 13F INFOTABLE (avoid brittle TITLEOFCLASS filters)

Use this chapter when any “stocks held” / top-k ranking / quarter-over-quarter change computation yields **0** or an implausibly small result, or when you are tempted to define equities as `TITLEOFCLASS == "Stock"`.

## Goal

Define a **robust common-equity-like universe** and prevent silent over-filtering by validating how the quarter encodes equity classes.

## Procedure (with runtime branches)

```python
import pandas as pd


def normalize_series(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.upper()


def equity_like_universe(infotable: pd.DataFrame) -> pd.DataFrame:
    """Default: share positions, exclude options/derivatives when possible."""
    df = infotable.copy()

    # Branch A: exclude options when PUTCALL exists
    if "PUTCALL" in df.columns:
        df = df[df["PUTCALL"].isna()]

    # Branch B: keep share positions when share-type exists
    if "SSHPRNAMTTYPE" in df.columns:
        df = df[df["SSHPRNAMTTYPE"].eq("SH")]

    return df


def titleofclass_allowlist_from_data(infotable: pd.DataFrame, *, keep_prefixes=("COM", "CL ")) -> list[str]:
    """Conservative allowlist derived from observed values; tune per dataset."""
    if "TITLEOFCLASS" not in infotable.columns:
        return []
    vals = normalize_series(infotable["TITLEOFCLASS"]).value_counts(dropna=False)
    observed = [v for v in vals.index.tolist() if v and v != "NAN"]
    allow = [v for v in observed if any(v.startswith(p) for p in keep_prefixes)]
    return allow


# Load
# infotable = pd.read_csv(..., sep="\t", dtype=str)

base_rows = len(infotable)
print({"infotable_rows": base_rows, "cols": list(infotable.columns)})

# Step 1: robust universe
stocks = equity_like_universe(infotable)
print({"rows_after_equity_like_filter": len(stocks)})

# Step 2: inspect encoding (do this before using TITLEOFCLASS)
if "TITLEOFCLASS" in infotable.columns:
    top = normalize_series(infotable["TITLEOFCLASS"]).value_counts().head(15)
    print("top TITLEOFCLASS:")
    print(top)

# Step 3: optional TITLEOFCLASS allowlist (only after inspection)
allow = titleofclass_allowlist_from_data(infotable)
if allow:
    tc = normalize_series(infotable["TITLEOFCLASS"])
    refined = infotable[tc.isin(allow)]
    print({"rows_after_titleofclass_allowlist": len(refined), "allowlist_size": len(allow)})
else:
    refined = None
```

## Runtime branches (how to choose)

### Branch 1 — Robust filter yields plausible counts
Use `PUTCALL is null` (exclude options) + `SSHPRNAMTTYPE == "SH"` (shares) as your default “stocks held” universe.

**Verification:**
- `rows_after_equity_like_filter` should be non-zero for known large filers.
- If you later group by accession and get 0 rows for a specific accession, the accession filter (not the stock filter) is likely wrong.

**If verification fails:** go to Branch 2.

### Branch 2 — Robust filter yields 0 / tiny counts
This usually indicates one of:
- the quarter uses different option coding (PUTCALL not null in unexpected ways),
- share-type is missing or encoded differently,
- you loaded the wrong table/quarter file.

**Corrective action:**
1. Print `infotable.head()` and `infotable.dtypes` (string vs numeric parsing).
2. Check column presence and spelling; if `PUTCALL`/`SSHPRNAMTTYPE` are absent, fall back to a `TITLEOFCLASS` allowlist derived from **observed** values.
3. Confirm you are reading `/<quarter>/INFOTABLE.tsv` (not an unscoped path).

**Verification:** re-run counts after each correction; stop once the universe is plausible.

## Final pre-write check (prevent “0 stocks” artifacts)

Before writing any answer derived from “stocks held” or from deltas over that universe:
1. Log the filter predicates you used (columns + conditions).
2. Record the row count after each filter stage.

If the final count is 0 (or top-k list empty) for a large manager:
- **Do not write answers yet.** Re-check the filter stages; first inspect `TITLEOFCLASS` distribution and ensure you are not using a brittle equality check.
