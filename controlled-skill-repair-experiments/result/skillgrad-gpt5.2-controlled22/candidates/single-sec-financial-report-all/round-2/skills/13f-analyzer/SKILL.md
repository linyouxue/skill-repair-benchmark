---
name: 13f-analyzer
description: Analyze SEC 13F quarters to summarize fund holdings, AUM, and quarter-over-quarter position changes.
---

## Workflow: choose a quarter-scoped data root and enforce it everywhere

1. Inspect the on-disk layout and pick one convention (e.g., `{data_root}/{quarter}/COVERPAGE.tsv` and `{data_root}/{quarter}/INFOTABLE.tsv`).
2. Make `quarter` an explicit CLI argument (or explicit function parameter) for every script that reads quarter-specific data.
3. Refuse to run if a quarter-scoped file is required but missing; do not silently fall back to a different quarter.

Read references/quarter_scoped_paths.md when adding or reviewing a script that reads 13F TSVs.
Skip when the script only consumes an already-loaded DataFrame passed in by the caller.

## Workflow: pick the source-of-truth before computing metrics

1. For each requested output, classify it as **filing-level fund detail** (cover/summary/fund-details) vs **holdings-derived** (infotable aggregation).
2. If the prompt says to “obtain fund details” (or explicitly mentions AUM), default to filing-level fields; treat holdings sums as a proxy only when the task explicitly defines it that way.
3. Before writing outputs, do a semantic/unit sanity check (e.g., VALUE is often “market value of 13F holdings” and may be in $000, which is not the same concept as manager AUM).

Read references/fund_level_metrics_vs_holdings.md when AUM or reported counts are requested for an accession/quarter.
Skip when the question is explicitly about composition of the 13F holdings table (e.g., top holdings, sector mix).

## Single-quarter fund summary (counts + AUM)

When reporting "how many holdings" clarify whether you mean (a) line items (rows) or (b) distinct securities. Prefer reported filing/summary fields when the question asks for fund details (AUM, number of holdings). If you must compute from the infotable, define and label the metric as “13F holdings market value” (not AUM) unless the task explicitly equates them.

```python
import pandas as pd

df = pd.read_csv(infotable_path, sep="\t", dtype=str)
df["VALUE"] = df["VALUE"].astype(float)

putcall = df["PUTCALL"].fillna("").str.strip()
toc = df["TITLEOFCLASS"].fillna("").str.lower().str.strip()

is_equity = (putcall == "") & toc.isin(allowed_title_classes)
stock = df[is_equity]

line_items = len(stock)
unique_stocks = stock["CUSIP"].nunique()
holdings_mkt_value = stock["VALUE"].sum()
```

Decision rule: If output text says "number of holdings/stocks", default to `nunique(CUSIP)`; only use row counts when explicitly labeled "line items".

Read references/distinct_security_counts.md when summary counts disagree with later groupby/aggregation logic.
Skip when you are not asked to report counts.

## Cross-quarter change tables (top buys / top sells)

For quarter-over-quarter comparisons, aggregate to the security level first (e.g., sum VALUE per CUSIP), then compute signed change. Select top buys/sells using the sign of the change; handle baseline=0 separately instead of forcing a denominator.

```python
import pandas as pd

cur = cur_by_cusip.rename(columns={"VALUE": "VALUE_cur"})
base = base_by_cusip.rename(columns={"VALUE": "VALUE_base"})
merged = cur.merge(base, on="CUSIP", how="outer").fillna({"VALUE_cur": 0.0, "VALUE_base": 0.0})

merged["ABS_CHANGE"] = merged["VALUE_cur"] - merged["VALUE_base"]
merged["PCT_CHANGE"] = merged["ABS_CHANGE"] / merged["VALUE_base"].where(merged["VALUE_base"] > 0)

top_buys = merged[merged["ABS_CHANGE"] > 0].sort_values("ABS_CHANGE", ascending=False).head(k)
top_sells = merged[merged["ABS_CHANGE"] < 0].sort_values("ABS_CHANGE", ascending=True).head(k)
```

Decision rule: If you see `replace(0, 1)` for percent change, treat it as a bug; use NA/inf buckets ("new" / "sold") instead.

Read references/top_buys_sells.md when you need to report "new positions" vs "increases" and "full sells" vs "decreases".
Skip when you only need a single signed-change table without rankings.

## Equity filtering (TITLEOFCLASS + exclude options)

Prefer a rule that excludes options (PUT/CALL) and uses a vetted set of equity title-class tokens. When using a whitelist, ensure the literal list is not malformed (e.g., missing commas causing string concatenation).

```python
allowed_title_classes = ["com", "common stock", "class a", "cl a"]

# Exclude options; normalize strings; then filter
putcall = df["PUTCALL"].fillna("").str.strip()
toc = df["TITLEOFCLASS"].fillna("").str.lower().str.strip()

is_common_equity = (putcall == "") & toc.isin(allowed_title_classes)
filtered = df[is_common_equity]
```

Decision rule: If a whitelist is maintained in code, add a small sanity check (non-empty, no suspicious long concatenated tokens).

Read references/equity_filter_integrity.md when filtering produces unexpectedly empty results or obviously wrong inclusions.
Skip when the task is explicitly about options (PUT/CALL).

## Common Pitfalls

- Mixing quarter-aware and quarter-unaware paths (hardcoded quarters, ignored `--quarter`) silently reads the wrong data.
- Treating holdings-derived totals (e.g., sum of infotable VALUE) as fund-level AUM without verifying the dataset’s fund-detail field and units.
- Conflating line items (rows) with distinct securities (unique CUSIPs) when reporting "number of holdings".
- Brittle top-sells selection (e.g., `tail()` after sorting) and percent-change hacks (`replace(0, 1)`) that mis-handle new or fully sold positions.
- Malformed whitelist literals (missing commas) that change filter semantics via string concatenation.
